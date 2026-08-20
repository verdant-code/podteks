import pytest
from django.core.exceptions import ValidationError

from podteks.services.state import transition
from podteks.models import Category, Episode


@pytest.mark.django_db
def test_valid_episode_transition():
    category = Category.objects.get(slug="teknologi")
    episode = Episode.objects.create(
        youtube_video_id="dQw4w9WgXcQ",
        canonical_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        category=category,
        original_title="Episode uji",
    )
    transition(episode, Episode.ProcessingState.METADATA_READY)
    episode.refresh_from_db()
    assert episode.processing_state == Episode.ProcessingState.METADATA_READY


@pytest.mark.django_db
def test_invalid_episode_transition_is_rejected():
    category = Category.objects.get(slug="finance")
    episode = Episode.objects.create(
        youtube_video_id="aQw4w9WgXcQ",
        canonical_url="https://www.youtube.com/watch?v=aQw4w9WgXcQ",
        category=category,
        original_title="Episode uji",
    )
    with pytest.raises(ValidationError):
        transition(episode, Episode.ProcessingState.PUBLISHED)
