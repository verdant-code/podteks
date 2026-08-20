from unittest.mock import patch
from datetime import datetime, timedelta

import pytest
from django.utils import timezone

from podteks.models import Category, Episode, JobRun, Transcript
from podteks.tasks import _defer_until_processing_window, _processing_window_is_open, _publication_capacity_remaining, _recover_failed_episode, _recover_stale_processing, process_episode, retry_summary


@pytest.mark.django_db
def test_failed_episode_is_requeued_before_discovery():
    category = Category.objects.get(slug="entertainment")
    episode = Episode.objects.create(
        youtube_video_id="retry000001",
        canonical_url="https://www.youtube.com/watch?v=retry000001",
        category=category,
        original_title="Episode retry",
        processing_state=Episode.ProcessingState.FAILED,
        attempt_count=1,
        failure_code="temporary_error",
    )
    with patch("podteks.tasks.process_episode.delay") as delay:
        assert _recover_failed_episode() is True
    episode.refresh_from_db()
    assert episode.processing_state == Episode.ProcessingState.QUEUED
    assert episode.reprocess_requested is True
    delay.assert_called_once_with(episode.pk)


@pytest.mark.django_db
def test_failed_episode_stops_after_three_automatic_retries():
    category = Category.objects.get(slug="entertainment")
    episode = Episode.objects.create(
        youtube_video_id="retry000002",
        canonical_url="https://www.youtube.com/watch?v=retry000002",
        category=category,
        original_title="Episode retry exhausted",
        processing_state=Episode.ProcessingState.FAILED,
        attempt_count=4,
        reprocess_requested=True,
        failure_code="temporary_error",
    )
    assert _recover_failed_episode() is False
    episode.refresh_from_db()
    assert episode.processing_state == Episode.ProcessingState.FAILED
    assert episode.failure_code == "retry_exhausted"
    assert episode.reprocess_requested is False


@pytest.mark.django_db
def test_daily_target_counts_published_not_terminal_failures():
    category = Category.objects.get(slug="entertainment")
    for index, state in enumerate((Episode.ProcessingState.FAILED, Episode.ProcessingState.REJECTED)):
        Episode.objects.create(
            youtube_video_id=f"capacityfail{index:02d}",
            canonical_url=f"https://www.youtube.com/watch?v=capacityfail{index:02d}",
            category=category,
            original_title=f"Terminal candidate {index}",
            processing_state=state,
        )
    Episode.objects.create(
        youtube_video_id="capacityactive",
        canonical_url="https://www.youtube.com/watch?v=capacityactive",
        category=category,
        original_title="Active candidate",
        processing_state=Episode.ProcessingState.QUEUED,
    )

    with patch("podteks.tasks.settings.DAILY_PUBLISH_TARGET", 5):
        assert _publication_capacity_remaining() == 4


@pytest.mark.django_db
def test_redelivered_episode_stops_when_attempt_limit_is_reached():
    category = Category.objects.get(slug="entertainment")
    episode = Episode.objects.create(
        youtube_video_id="retry000003",
        canonical_url="https://www.youtube.com/watch?v=retry000003",
        category=category,
        original_title="Episode redelivery exhausted",
        processing_state=Episode.ProcessingState.TRANSCRIBING,
        attempt_count=4,
        reprocess_requested=True,
        failure_code="worker_recovered",
    )

    result = process_episode.apply(args=[episode.pk]).get()

    episode.refresh_from_db()
    assert result == "retry_exhausted"
    assert episode.processing_state == Episode.ProcessingState.FAILED
    assert episode.failure_code == "retry_exhausted"
    assert episode.reprocess_requested is False


@pytest.mark.django_db
def test_terminal_episode_is_not_deferred_to_next_processing_window():
    category = Category.objects.get(slug="entertainment")
    episode = Episode.objects.create(
        youtube_video_id="retry000008",
        canonical_url="https://www.youtube.com/watch?v=retry000008",
        category=category,
        original_title="Episode sudah ditolak",
        processing_state=Episode.ProcessingState.REJECTED,
        editorial_state=Episode.EditorialState.REJECTED,
        next_retry_at=timezone.now() + timedelta(hours=8),
    )

    with patch("podteks.tasks._defer_until_processing_window") as defer:
        assert process_episode.apply(args=[episode.pk]).get() == "skipped"

    defer.assert_not_called()
    episode.refresh_from_db()
    assert episode.next_retry_at is None


@pytest.mark.django_db
def test_recovered_summary_uses_saved_transcript_without_retranscribing():
    category = Category.objects.get(slug="entertainment")
    episode = Episode.objects.create(
        youtube_video_id="retry000004",
        canonical_url="https://www.youtube.com/watch?v=retry000004",
        category=category,
        original_title="Episode summary recovery",
        processing_state=Episode.ProcessingState.SUMMARIZING,
        attempt_count=1,
    )
    Transcript.objects.create(
        episode=episode,
        plain_text="Transkrip yang sudah tersimpan dan tidak boleh dibuat ulang.",
        segments=[],
        model_name="small",
        compute_type="int8",
    )
    orphan = JobRun.objects.create(
        episode=episode,
        job_type=JobRun.JobType.SUMMARY,
        state=JobRun.State.RUNNING,
    )

    with patch("podteks.tasks.retry_summary.run", return_value="review_required") as retry:
        assert process_episode.apply(args=[episode.pk]).get() == "review_required"

    retry.assert_called_once_with(episode.pk)
    orphan.refresh_from_db()
    assert orphan.state == JobRun.State.FAILED
    assert orphan.error_class == "WorkerInterrupted"


@pytest.mark.django_db
def test_failed_episode_with_transcript_returns_to_summary_recovery():
    category = Category.objects.get(slug="entertainment")
    episode = Episode.objects.create(
        youtube_video_id="retry000005",
        canonical_url="https://www.youtube.com/watch?v=retry000005",
        category=category,
        original_title="Episode failed summary recovery",
        processing_state=Episode.ProcessingState.FAILED,
        attempt_count=1,
        failure_code="workerlosterror",
    )
    Transcript.objects.create(
        episode=episode,
        plain_text="Transkrip yang sudah tersimpan dan tidak boleh dibuat ulang.",
        segments=[],
        model_name="small",
        compute_type="int8",
    )

    with patch("podteks.tasks.process_episode.delay") as delay:
        assert _recover_failed_episode() is True

    episode.refresh_from_db()
    assert episode.processing_state == Episode.ProcessingState.SUMMARIZING
    delay.assert_called_once_with(episode.pk)


@pytest.mark.parametrize(
    ("hour", "expected"),
    [(0, True), (11, True), (12, False), (23, False)],
)
def test_processing_window_allows_only_midnight_to_noon(hour, expected):
    with patch("podteks.tasks.settings.PROCESSING_WINDOW_START_HOUR", 0), patch("podteks.tasks.settings.PROCESSING_WINDOW_END_HOUR", 12):
        assert _processing_window_is_open(timezone.make_aware(datetime(2026, 8, 11, hour, 0))) is expected


@pytest.mark.django_db
def test_deferred_episode_is_not_marked_stale_before_its_window():
    category = Category.objects.get(slug="entertainment")
    episode = Episode.objects.create(
        youtube_video_id="retry000006",
        canonical_url="https://www.youtube.com/watch?v=retry000006",
        category=category,
        original_title="Episode tertunda",
        processing_state=Episode.ProcessingState.QUEUED,
    )
    with patch("podteks.tasks._processing_window_is_open", return_value=False), patch("podteks.tasks._next_processing_window_start", return_value=timezone.now() + timedelta(hours=10)), patch("podteks.tasks.process_episode.apply_async"):
        assert _defer_until_processing_window(process_episode, episode.pk) is True
    Episode.objects.filter(pk=episode.pk).update(updated_at=timezone.now() - timedelta(hours=3))

    _recover_stale_processing()

    episode.refresh_from_db()
    assert episode.processing_state == Episode.ProcessingState.QUEUED
    assert episode.next_retry_at > timezone.now()


@pytest.mark.django_db
def test_published_episode_summary_can_be_refreshed_without_republishing():
    category = Category.objects.get(slug="entertainment")
    published_at = timezone.now()
    episode = Episode.objects.create(
        youtube_video_id="retry000007",
        canonical_url="https://www.youtube.com/watch?v=retry000007",
        category=category,
        original_title="Episode refresh ringkasan",
        processing_state=Episode.ProcessingState.PUBLISHED,
        editorial_state=Episode.EditorialState.PUBLISHED,
        published_timestamp=published_at,
    )
    Transcript.objects.create(
        episode=episode,
        plain_text="Transkrip yang sudah tersimpan untuk pembaruan ringkasan.",
        segments=[],
        model_name="base",
        compute_type="int8",
    )

    with patch("podteks.tasks.summarize", return_value=object()), patch("podteks.tasks._store_summary") as store:
        assert retry_summary.apply(args=[episode.pk, True]).get() == "refreshed"

    store.assert_called_once()
    assert store.call_args.args[0] == episode.pk
    assert store.call_args.kwargs == {"preserve_publication": True}
    episode.refresh_from_db()
    assert episode.processing_state == Episode.ProcessingState.PUBLISHED
    assert episode.editorial_state == Episode.EditorialState.PUBLISHED
    assert episode.published_timestamp == published_at
