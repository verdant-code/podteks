from datetime import datetime, timezone as dt_timezone

from django.db import transaction
from django.utils import timezone

from podteks.models import Category, Episode, Source
from podteks.services.state import transition
from podteks.services.youtube import fetch_metadata, normalize_youtube_url


def _published_datetime(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return timezone.make_aware(value) if timezone.is_naive(value) else value
    return datetime.fromtimestamp(value, tz=dt_timezone.utc)


@transaction.atomic
def create_episode_from_metadata(
    metadata: dict,
    *,
    source: Source | None = None,
    discovery_rule=None,
    category: Category | None = None,
) -> Episode:
    episode, created = Episode.objects.select_for_update().get_or_create(
        youtube_video_id=metadata["video_id"],
        defaults={
            "canonical_url": metadata["canonical_url"],
            "source": source,
            "discovery_rule": discovery_rule,
            "category": category or (source.default_category if source else Category.objects.filter(is_active=True).first()),
            "original_title": metadata["title"] or metadata["video_id"],
            "original_description": metadata.get("description", ""),
            "channel_name": metadata.get("channel_name", ""),
            "thumbnail_url": metadata.get("thumbnail", ""),
            "duration_seconds": metadata.get("duration"),
            "published_at": _published_datetime(metadata.get("published_at")),
            "language": metadata.get("language", ""),
        },
    )
    if not created:
        changed = []
        for field, value in {
            "original_title": metadata.get("title") or episode.original_title,
            "original_description": metadata.get("description", episode.original_description),
            "channel_name": metadata.get("channel_name", episode.channel_name),
            "thumbnail_url": metadata.get("thumbnail", episode.thumbnail_url),
            "duration_seconds": metadata.get("duration", episode.duration_seconds),
        }.items():
            if value and getattr(episode, field) != value:
                setattr(episode, field, value)
                changed.append(field)
        if source and episode.source_id != source.id:
            episode.source = source
            changed.append("source")
        if discovery_rule and episode.discovery_rule_id != discovery_rule.id:
            episode.discovery_rule = discovery_rule
            changed.append("discovery_rule")
        if changed:
            episode.save(update_fields=[*changed, "updated_at"])
    if episode.processing_state == Episode.ProcessingState.DISCOVERED:
        transition(episode, Episode.ProcessingState.METADATA_READY)
    return episode


def ingest_url(url: str, *, source: Source | None = None, category: Category | None = None) -> Episode:
    target = normalize_youtube_url(url)
    if not target.video_id:
        raise ValueError("Immediate processing membutuhkan URL video individual.")
    return create_episode_from_metadata(fetch_metadata(target), source=source, category=category)
