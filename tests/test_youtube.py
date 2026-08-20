import pytest

from podteks.services.youtube import YouTubeValidationError, _safe_ydl_options, normalize_youtube_url


def test_normalize_watch_url():
    target = normalize_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ&si=secret-tracking-value")
    assert target.video_id == "dQw4w9WgXcQ"
    assert target.url == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def test_normalize_short_url():
    target = normalize_youtube_url("https://youtu.be/dQw4w9WgXcQ?t=20")
    assert target.video_id == "dQw4w9WgXcQ"
    assert target.url == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def test_playlist_and_channel_are_not_treated_as_video():
    playlist = normalize_youtube_url("https://www.youtube.com/playlist?list=PL123456")
    channel = normalize_youtube_url("https://www.youtube.com/channel/UC123456")
    assert playlist.playlist_id == "PL123456"
    assert channel.channel_id == "UC123456"


@pytest.mark.parametrize("value", ["file:///tmp/a", "https://example.com/watch?v=dQw4w9WgXcQ", "https://user:pass@youtube.com/watch?v=dQw4w9WgXcQ", "https://youtube.com/watch?v=bad"])
def test_rejects_untrusted_url(value):
    with pytest.raises(YouTubeValidationError):
        normalize_youtube_url(value)


def test_youtube_download_options_pin_a_po_token_safe_client():
    assert _safe_ydl_options(player_client="tv")["extractor_args"] == {"youtube": {"player_client": ["tv"]}}
