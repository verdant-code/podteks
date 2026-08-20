from django.test import override_settings
import pytest
from unittest.mock import patch

from podteks.models import Category, Episode, Summary
from podteks.services.summarization import Chapter, Claim, SummaryPayload, SummaryResult, Takeaway
from podteks.tasks import _store_summary


def _summary_result():
    payload = SummaryPayload(
        headline="Judul ringkasan episode yang tervalidasi",
        deck="Ringkasan singkat episode untuk pembaca PodTeks.",
        overview="Ini adalah ringkasan panjang yang cukup untuk memenuhi batas validasi dan menjelaskan konteks episode secara netral.",
        key_takeaways=[Takeaway(text=f"Poin penting episode nomor {index}", timestamp=float(index)) for index in range(1, 6)],
        chapters=[Chapter(title="Pembukaan episode", timestamp=1)],
        important_claims=[Claim(claim="Klaim utama yang disebutkan narasumber", attribution="Narasumber", timestamp=2)],
        caveats=["Perlu membaca sumber asli untuk konteks lengkap."],
        tags=["podcast", "indonesia"],
    )
    return SummaryResult(payload, "test", "test-model", "test-v1")


@pytest.mark.django_db
@override_settings(REQUIRE_MANUAL_REVIEW=False)
def test_validated_summary_auto_publishes():
    category = Category.objects.get(slug="entertainment")
    episode = Episode.objects.create(
        youtube_video_id="autopub0001",
        canonical_url="https://www.youtube.com/watch?v=autopub0001",
        category=category,
        original_title="Episode auto publish",
        processing_state=Episode.ProcessingState.SUMMARIZING,
    )
    _store_summary(episode.pk, _summary_result())
    episode.refresh_from_db()
    assert episode.processing_state == Episode.ProcessingState.PUBLISHED
    assert episode.editorial_state == Episode.EditorialState.PUBLISHED
    assert episode.published_timestamp is not None
    assert Summary.objects.filter(episode=episode).exists()


@pytest.mark.django_db(transaction=True)
@override_settings(REQUIRE_MANUAL_REVIEW=False, BUFFER_ENABLED=True)
def test_auto_publishing_queues_a_buffer_share_after_commit():
    category = Category.objects.get(slug="entertainment")
    episode = Episode.objects.create(
        youtube_video_id="autobuffer001",
        canonical_url="https://www.youtube.com/watch?v=autobuffer001",
        category=category,
        original_title="Episode auto Buffer",
        processing_state=Episode.ProcessingState.SUMMARIZING,
    )
    with patch("podteks.tasks.share_episode_to_buffer.delay") as delay:
        _store_summary(episode.pk, _summary_result())

    delay.assert_called_once_with(episode.pk)
