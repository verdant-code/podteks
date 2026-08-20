import re
from datetime import datetime, timedelta, timezone as dt_timezone

from django.utils import timezone


_TURKISH_CHARACTERS = set("çğıöşüÇĞİÖŞÜ")
_MALAY_TITLE_MARKERS = (
    "keluar sekejap",
    "krisis dalaman",
    "peruntukan mp",
    "sidang khas parlimen",
    "sebenarnya dah",
)
_MALAY_TITLE_WORDS = {"dibincangkan", "parlimen", "pula", "nak", "ke", "mana", "dalaman", "peruntukan"}
_ENGLISH_TITLE_WORDS = {
    "and", "cost", "didn", "doesn", "expert", "financial", "for", "founders", "fox", "goes", "head", "him",
    "investing", "it", "money", "most", "myths", "new", "news", "on", "podcast", "rules", "season", "socialist",
    "that", "the", "unleashed", "well", "with", "you",
}


def _metadata_datetime(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return timezone.make_aware(value) if timezone.is_naive(value) else value
    return datetime.fromtimestamp(value, tz=dt_timezone.utc)


def matches_language(metadata: dict, required_language="") -> bool:
    """Reject known or unmistakably foreign candidates before audio download."""
    detected_language = str(metadata.get("language") or "").strip().lower()
    if not required_language:
        return True
    if detected_language:
        return detected_language == required_language
    if required_language != "id":
        return True

    title = str(metadata.get("title") or "").casefold()
    if any(character in title for character in _TURKISH_CHARACTERS):
        return False
    if any(marker in title for marker in _MALAY_TITLE_MARKERS):
        return False
    words = set(re.findall(r"[a-z]+", title))
    if len(words & _MALAY_TITLE_WORDS) >= 2:
        return False
    return len(words & _ENGLISH_TITLE_WORDS) < 3


def matches_rule(metadata: dict, *, lookback_days: int, min_duration_seconds: int, required_language="", now=None) -> bool:
    duration = metadata.get("duration")
    if not duration or int(duration) < min_duration_seconds:
        return False
    published_at = _metadata_datetime(metadata.get("published_at"))
    if not published_at:
        return False
    # YouTube often omits this field, so unknown candidates continue to the
    # Whisper language gate. A known non-matching language is rejected early.
    if not matches_language(metadata, required_language):
        return False
    current = now or timezone.now()
    cutoff = current - timedelta(days=lookback_days)
    return cutoff <= published_at <= current
