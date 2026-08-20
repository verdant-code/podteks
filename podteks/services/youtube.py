import os
import re
import subprocess
from dataclasses import dataclass
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from django.conf import settings


ALLOWED_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be"}
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


class YouTubeValidationError(ValueError):
    pass


@dataclass(frozen=True)
class YouTubeTarget:
    url: str
    video_id: str | None = None
    playlist_id: str | None = None
    channel_id: str | None = None


def normalize_youtube_url(raw_url: str) -> YouTubeTarget:
    if not isinstance(raw_url, str) or len(raw_url) > 1000:
        raise YouTubeValidationError("URL YouTube tidak valid.")
    parsed = urlparse(raw_url.strip())
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in ALLOWED_HOSTS:
        raise YouTubeValidationError("Hanya URL YouTube yang diperbolehkan.")
    if parsed.username or parsed.password or parsed.port:
        raise YouTubeValidationError("URL dengan kredensial atau port tidak diperbolehkan.")
    query = parse_qs(parsed.query)
    video_id = None
    playlist_id = query.get("list", [None])[0]
    channel_id = None
    if parsed.hostname.endswith("youtu.be"):
        candidate = parsed.path.strip("/").split("/")[0]
        if candidate:
            video_id = candidate
    elif parsed.path == "/watch":
        video_id = query.get("v", [None])[0]
    elif parsed.path.startswith("/shorts/") or parsed.path.startswith("/live/"):
        video_id = parsed.path.split("/")[2] if len(parsed.path.split("/")) > 2 else None
    elif parsed.path.startswith("/channel/"):
        channel_id = parsed.path.split("/")[2] if len(parsed.path.split("/")) > 2 else None
    elif parsed.path.startswith("/playlist"):
        playlist_id = query.get("list", [None])[0]
    elif parsed.path.startswith("/@") or parsed.path.startswith("/c/") or parsed.path.startswith("/user/"):
        channel_id = parsed.path.strip("/")
    if video_id and not VIDEO_ID_RE.fullmatch(video_id):
        raise YouTubeValidationError("ID video YouTube tidak valid.")
    if not video_id and not playlist_id and not channel_id:
        raise YouTubeValidationError("URL harus menunjuk ke video, playlist, atau channel YouTube.")
    clean_query = {}
    if video_id:
        clean_query["v"] = video_id
    if playlist_id:
        clean_query["list"] = playlist_id
    clean_path = "/watch" if video_id else (parsed.path.rstrip("/") or "/")
    if channel_id and parsed.path.startswith("/channel/"):
        clean_path = f"/channel/{channel_id}"
    elif channel_id and parsed.path.startswith(("/@", "/c/", "/user/")):
        clean_path = parsed.path.rstrip("/")
    normalized = urlunparse(("https", "www.youtube.com", clean_path, "", urlencode(clean_query), ""))
    return YouTubeTarget(normalized, video_id=video_id, playlist_id=playlist_id, channel_id=channel_id)


def _safe_ydl_options(*, flat: bool = False, player_client: str | None = None) -> dict:
    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": not flat,
        "extract_flat": flat,
        "socket_timeout": 20,
        "retries": 2,
        "fragment_retries": 2,
        "nocheckcertificate": False,
        "cachedir": False,
    }
    if player_client:
        # YouTube currently applies PO Token enforcement to some clients.
        # These clients are documented by yt-dlp as not requiring one for
        # ordinary public-video downloads.
        options["extractor_args"] = {"youtube": {"player_client": [player_client]}}
    return options


def fetch_metadata(target: YouTubeTarget) -> dict:
    import yt_dlp

    options = _safe_ydl_options()
    options["skip_download"] = True
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(target.url, download=False, process=False)
    if not info or not info.get("id"):
        raise YouTubeValidationError("Metadata video tidak tersedia.")
    return {
        "video_id": info["id"],
        "canonical_url": f"https://www.youtube.com/watch?v={info['id']}",
        "title": (info.get("title") or "").strip()[:500],
        "description": (info.get("description") or "")[:100000],
        "channel_name": (info.get("channel") or info.get("uploader") or "").strip()[:200],
        "channel_url": (info.get("channel_url") or info.get("uploader_url") or "")[:500],
        "thumbnail": (info.get("thumbnail") or "")[:1000],
        "duration": int(info["duration"]) if info.get("duration") else None,
        "published_at": info.get("timestamp") or info.get("release_timestamp"),
        "language": info.get("language") or "",
    }


def search_youtube(keyword: str, max_results: int = 10) -> list[YouTubeTarget]:
    import yt_dlp

    keyword = " ".join((keyword or "").split())
    if not keyword or len(keyword) > 200:
        raise YouTubeValidationError("Keyword pencarian YouTube tidak valid.")
    max_results = max(1, min(int(max_results), 50))
    options = _safe_ydl_options(flat=True)
    options.update({"skip_download": True, "playlistend": max_results})
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(f"ytsearch{max_results}:{keyword}", download=False)
    targets = []
    for entry in (info or {}).get("entries") or []:
        video_id = (entry or {}).get("id")
        if video_id and VIDEO_ID_RE.fullmatch(video_id):
            targets.append(YouTubeTarget(f"https://www.youtube.com/watch?v={video_id}", video_id=video_id))
    return targets


def download_audio(target: YouTubeTarget, output_template: str) -> str:
    """Download audio with PO-token-safe YouTube clients and a fallback."""
    import yt_dlp

    last_error = None
    for player_client in ("tv", "web_embedded"):
        options = _safe_ydl_options(player_client=player_client)
        options.update({
            "format": "bestaudio/best",
            "outtmpl": output_template,
            "overwrites": True,
            "noplaylist": True,
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "128"}],
        })
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(target.url, download=True)
                filename = ydl.prepare_filename(info)
        except yt_dlp.utils.DownloadError as exc:
            last_error = exc
            # YouTube varies the error text between client/attestation
            # failures (for example 403 and "page needs to be reloaded").
            # The documented fallback client is worth trying for all of them.
            continue
        mp3_path = filename.rsplit(".", 1)[0] + ".mp3"
        if mp3_path and os.path.isfile(mp3_path):
            return mp3_path
        last_error = RuntimeError("Audio output tidak ditemukan.")
    raise last_error or RuntimeError("Audio output tidak ditemukan.")


def validate_audio_limits(path: str) -> None:
    import os

    if os.path.getsize(path) > settings.MAX_AUDIO_FILE_BYTES:
        raise ValueError("Ukuran audio melebihi batas konfigurasi.")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    duration = float(result.stdout.strip() or 0)
    if duration <= 0 or duration > settings.MAX_AUDIO_DURATION_SECONDS:
        raise ValueError("Durasi audio berada di luar batas konfigurasi.")
