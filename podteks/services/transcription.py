import time
from functools import lru_cache

from django.conf import settings


@lru_cache(maxsize=1)
def get_model():
    from faster_whisper import WhisperModel

    return WhisperModel(
        settings.WHISPER_MODEL,
        device=settings.WHISPER_DEVICE,
        compute_type=settings.WHISPER_COMPUTE_TYPE,
        download_root="/app/var/models",
    )


def transcribe_audio(path: str, language: str | None = None) -> dict:
    started = time.monotonic()
    model = get_model()
    segments, info = model.transcribe(
        path,
        language=language or settings.WHISPER_LANGUAGE,
        beam_size=settings.WHISPER_BEAM_SIZE,
        vad_filter=settings.WHISPER_VAD_FILTER,
        condition_on_previous_text=False,
    )
    parsed = []
    text_parts = []
    for segment in segments:
        text = segment.text.strip()
        if not text:
            continue
        item = {"start": round(float(segment.start), 3), "end": round(float(segment.end), 3), "text": text}
        parsed.append(item)
        text_parts.append(text)
    warnings = []
    if not parsed:
        warnings.append("no_speech")
    if info.duration and info.duration < 60:
        warnings.append("unexpectedly_short_audio")
    return {
        "language": info.language or "",
        "probability": float(info.language_probability or 0),
        "text": " ".join(text_parts),
        "segments": parsed,
        "warnings": warnings,
        "model": settings.WHISPER_MODEL,
        "compute_type": settings.WHISPER_COMPUTE_TYPE,
        "duration_seconds": round(time.monotonic() - started, 3),
    }
