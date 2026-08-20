import logging
import os
import shutil
import socket
import time
from datetime import timedelta
from pathlib import Path

from celery import shared_task
from django.conf import settings
from django.db import models, transaction
from django.utils.dateparse import parse_datetime
from django.utils import timezone

from podteks.models import DiscoveryRule, Episode, JobRun, SocialShare, Source, Transcript, Summary
from podteks.services.buffer import BufferError, build_post_text, create_queued_post
from podteks.services.discovery import matches_language, matches_rule
from podteks.services.ingestion import create_episode_from_metadata
from podteks.services.state import transition
from podteks.services.summarization import SummaryConfigurationRequired, summarize
from podteks.services.transcription import transcribe_audio
from podteks.services.youtube import download_audio, fetch_metadata, normalize_youtube_url, search_youtube, validate_audio_limits

logger = logging.getLogger(__name__)


def _safe_error(exc: Exception) -> str:
    text = str(exc).replace("\n", " ")
    return text[:500] or exc.__class__.__name__


def _processing_window_is_open(now=None) -> bool:
    """Return whether a new resource-intensive job may start in local time."""
    start = settings.PROCESSING_WINDOW_START_HOUR
    end = settings.PROCESSING_WINDOW_END_HOUR
    if not 0 <= start <= 23 or not 0 <= end <= 24:
        raise ValueError("Processing window hours must be within 0..24.")
    if start == end:
        return True
    hour = timezone.localtime(now or timezone.now()).hour
    return start <= hour < end if start < end else hour >= start or hour < end


def _next_processing_window_start(now=None):
    current = timezone.localtime(now or timezone.now())
    start = settings.PROCESSING_WINDOW_START_HOUR
    end = settings.PROCESSING_WINDOW_END_HOUR
    if start == end or _processing_window_is_open(current):
        return current
    candidate = current.replace(hour=start, minute=0, second=0, microsecond=0)
    if start < end or current.hour >= end:
        if candidate <= current:
            candidate += timedelta(days=1)
    return candidate


def _defer_until_processing_window(task, *task_args) -> bool:
    if _processing_window_is_open():
        return False
    run_at = _next_processing_window_start()
    # Persist the ETA as well as scheduling the Celery message.  The stale-job
    # recovery runs more frequently than the processing window and must not
    # mistake an intentionally deferred episode for an abandoned worker job.
    episode_id = task_args[0]
    Episode.objects.filter(pk=episode_id).update(next_retry_at=run_at, updated_at=timezone.now())
    task.apply_async(args=list(task_args), eta=run_at)
    logger.info("Deferred episode id=%s until %s.", episode_id, run_at.isoformat())
    return True


def _job_start(job_type, *, episode=None, source=None):
    job = JobRun.objects.create(
        job_type=job_type,
        episode=episode,
        source=source,
        state=JobRun.State.RUNNING,
        started_at=timezone.now(),
        worker_identity=f"{socket.gethostname()}:{os.getpid()}",
        attempt_number=(episode.attempt_count + 1 if episode else 1),
    )
    return job, time.monotonic()


def _job_finish(job, started, *, success=True, error=None, retryable=False):
    job.state = JobRun.State.SUCCEEDED if success else JobRun.State.FAILED
    job.ended_at = timezone.now()
    job.duration_seconds = round(time.monotonic() - started, 3)
    job.retryable = retryable
    if error:
        job.error_class = error.__class__.__name__
        job.log_excerpt = _safe_error(error)
    job.save(update_fields=["state", "ended_at", "duration_seconds", "retryable", "error_class", "log_excerpt"])


def _episode_metadata(episode: Episode) -> dict:
    return {
        "video_id": episode.youtube_video_id,
        "canonical_url": episode.canonical_url,
        "title": episode.original_title,
        "description": episode.original_description,
        "channel_name": episode.channel_name,
        "duration": episode.duration_seconds,
        "published_at": episode.published_at.isoformat() if episode.published_at else None,
        "language": episode.language,
    }


def enqueue_buffer_share_after_publish(episode_id: int) -> None:
    """Queue a non-blocking Buffer share once the publication is committed."""
    if not settings.BUFFER_ENABLED:
        return

    def enqueue() -> None:
        try:
            share_episode_to_buffer.delay(episode_id)
        except Exception:
            logger.exception("Could not enqueue Buffer share for episode id=%s", episode_id)

    transaction.on_commit(enqueue)


def _store_summary(episode_id: int, summary_result, *, preserve_publication: bool = False) -> None:
    Summary.objects.update_or_create(
        episode_id=episode_id,
        defaults={
            "headline": summary_result.payload.headline,
            "deck": summary_result.payload.deck,
            "overview": summary_result.payload.overview,
            "key_takeaways": [item.model_dump() for item in summary_result.payload.key_takeaways],
            "chapters": [item.model_dump() for item in summary_result.payload.chapters],
            "important_claims": [item.model_dump() for item in summary_result.payload.important_claims],
            "caveats": summary_result.payload.caveats,
            "tags": summary_result.payload.tags,
            "provider": summary_result.provider,
            "model": summary_result.model,
            "prompt_version": summary_result.prompt_version,
        },
    )
    if preserve_publication:
        # Refreshing legacy copy must not change a live episode's publication
        # date, state, or create a second social share.
        Episode.objects.filter(pk=episode_id).update(
            failure_code="",
            failure_summary="",
            reprocess_requested=False,
            next_retry_at=None,
        )
        return

    episode_updates = {
        "processing_state": Episode.ProcessingState.REVIEW_REQUIRED,
        "editorial_state": Episode.EditorialState.IN_REVIEW,
        "published_timestamp": None,
        "failure_code": "",
        "failure_summary": "",
        "reprocess_requested": False,
        "next_retry_at": None,
    }
    if not settings.REQUIRE_MANUAL_REVIEW:
        episode_updates.update(
            processing_state=Episode.ProcessingState.PUBLISHED,
            editorial_state=Episode.EditorialState.PUBLISHED,
            published_timestamp=timezone.now(),
        )
    Episode.objects.filter(pk=episode_id).update(**episode_updates)
    if not settings.REQUIRE_MANUAL_REVIEW:
        enqueue_buffer_share_after_publish(episode_id)


@shared_task(bind=True, max_retries=3)
def share_episode_to_buffer(self, episode_id: int):
    if not settings.BUFFER_ENABLED:
        return "disabled"
    episode = Episode.objects.select_related("summary").get(pk=episode_id)
    if episode.processing_state != Episode.ProcessingState.PUBLISHED or not hasattr(episode, "summary"):
        return "not-published"
    share, _ = SocialShare.objects.get_or_create(
        episode=episode,
        defaults={"provider": SocialShare.Provider.BUFFER, "state": SocialShare.State.QUEUED},
    )
    if share.state == SocialShare.State.SENT:
        return "already-sent"
    text = build_post_text(episode)
    share.state = SocialShare.State.SENDING
    share.text = text
    share.error = ""
    share.save(update_fields=["state", "text", "error", "updated_at"])
    try:
        channel_id, post = create_queued_post(text)
    except BufferError as exc:
        share.state = SocialShare.State.FAILED
        share.error = str(exc)[:500]
        share.save(update_fields=["state", "error", "updated_at"])
        if exc.retryable and self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=60 * (self.request.retries + 1))
        logger.error("Buffer share failed for episode id=%s: %s", episode_id, exc)
        return "failed"
    share.state = SocialShare.State.SENT
    share.channel_id = channel_id
    share.post_id = post.get("id", "")
    due_at = post.get("dueAt")
    share.due_at = parse_datetime(due_at) if isinstance(due_at, str) else due_at
    share.save(update_fields=["state", "channel_id", "post_id", "due_at", "updated_at"])
    return "sent"


def _has_active_automatic_retry() -> bool:
    return Episode.objects.filter(
        reprocess_requested=True,
        processing_state__in={
            Episode.ProcessingState.QUEUED,
            Episode.ProcessingState.DOWNLOADING,
            Episode.ProcessingState.TRANSCRIBING,
            Episode.ProcessingState.SUMMARIZING,
        },
    ).exists()


def _recover_stale_processing() -> None:
    cutoff = timezone.now() - timedelta(minutes=settings.RETRY_STALE_MINUTES)
    active_states = {
        Episode.ProcessingState.QUEUED,
        Episode.ProcessingState.DOWNLOADING,
        Episode.ProcessingState.TRANSCRIBING,
        Episode.ProcessingState.SUMMARIZING,
    }
    stale = Episode.objects.filter(
        processing_state__in=active_states,
        updated_at__lt=cutoff,
        do_not_process=False,
    ).filter(
        models.Q(next_retry_at__isnull=True) | models.Q(next_retry_at__lte=timezone.now()),
    ).order_by("updated_at")[:50]
    for candidate in stale:
        with transaction.atomic():
            episode = Episode.objects.select_for_update().get(pk=candidate.pk)
            if (
                episode.processing_state not in active_states
                or episode.updated_at >= cutoff
                or (episode.next_retry_at and episode.next_retry_at > timezone.now())
            ):
                continue
            episode.processing_state = Episode.ProcessingState.FAILED
            episode.failure_code = "stale_processing"
            episode.failure_summary = "Worker tidak menyelesaikan proses dalam batas waktu recovery otomatis."
            episode.next_retry_at = timezone.now()
            episode.reprocess_requested = True
            episode.save(update_fields=["processing_state", "failure_code", "failure_summary", "next_retry_at", "reprocess_requested", "updated_at"])


def _recover_failed_episode() -> bool:
    _recover_stale_processing()
    if _has_active_automatic_retry():
        return True

    now = timezone.now()
    max_attempts = 1 + settings.MAX_AUTOMATIC_RETRIES
    Episode.objects.filter(
        processing_state=Episode.ProcessingState.FAILED,
        reprocess_requested=True,
        attempt_count__gte=max_attempts,
    ).update(
        failure_code="retry_exhausted",
        failure_summary=f"Tetap gagal setelah {settings.MAX_AUTOMATIC_RETRIES} kali retry otomatis.",
        reprocess_requested=False,
        next_retry_at=None,
        updated_at=now,
    )
    candidate = Episode.objects.filter(
        processing_state=Episode.ProcessingState.FAILED,
        do_not_process=False,
        attempt_count__lt=max_attempts,
    ).filter(
        models.Q(next_retry_at__isnull=True) | models.Q(next_retry_at__lte=now),
    ).order_by("-manual_priority", "created_at").first()
    if not candidate:
        return False

    with transaction.atomic():
        episode = Episode.objects.select_for_update().get(pk=candidate.pk)
        if episode.processing_state != Episode.ProcessingState.FAILED or episode.attempt_count >= max_attempts:
            return False
        # A completed transcript is durable and private. Do not spend another
        # long Whisper run when only the downstream summary needs recovery.
        next_state = (
            Episode.ProcessingState.SUMMARIZING
            if Transcript.objects.filter(episode=episode).exists()
            else Episode.ProcessingState.QUEUED
        )
        transition(episode, next_state)
        episode.reprocess_requested = True
        episode.next_retry_at = None
        episode.save(update_fields=["reprocess_requested", "next_retry_at", "updated_at"])
    process_episode.delay(episode.pk)
    return True


@shared_task(bind=True, autoretry_for=(), max_retries=3)
def process_episode(self, episode_id: int):
    # A stale Celery message may arrive after an administrator or language
    # gate has rejected the episode. Do not defer a terminal item into the
    # next processing window; discard it and clear any old retry ETA first.
    terminal_episode = Episode.objects.filter(pk=episode_id).only(
        "id", "do_not_process", "processing_state"
    ).first()
    if terminal_episode is None:
        return "missing"
    if terminal_episode.do_not_process or terminal_episode.processing_state in {
        Episode.ProcessingState.PUBLISHED,
        Episode.ProcessingState.REJECTED,
        Episode.ProcessingState.ARCHIVED,
    }:
        Episode.objects.filter(pk=episode_id).update(next_retry_at=None, updated_at=timezone.now())
        return "skipped"
    if _defer_until_processing_window(process_episode, episode_id):
        return "deferred"
    with transaction.atomic():
        episode = Episode.objects.select_for_update().get(pk=episode_id)
        if episode.do_not_process or episode.processing_state in {Episode.ProcessingState.PUBLISHED, Episode.ProcessingState.REJECTED, Episode.ProcessingState.ARCHIVED}:
            return "skipped"
        max_attempts = 1 + settings.MAX_AUTOMATIC_RETRIES
        if episode.attempt_count >= max_attempts:
            episode.processing_state = Episode.ProcessingState.FAILED
            episode.failure_code = "retry_exhausted"
            episode.failure_summary = f"Tetap gagal setelah {settings.MAX_AUTOMATIC_RETRIES} kali retry otomatis."
            episode.reprocess_requested = False
            episode.next_retry_at = None
            episode.save(
                update_fields=[
                    "processing_state",
                    "failure_code",
                    "failure_summary",
                    "reprocess_requested",
                    "next_retry_at",
                    "updated_at",
                ]
            )
            return "retry_exhausted"
        resume_summary = (
            episode.processing_state
            in {Episode.ProcessingState.TRANSCRIBING, Episode.ProcessingState.SUMMARIZING}
            and Transcript.objects.filter(episode=episode).exists()
        )
        if resume_summary:
            # A worker can be terminated after the transcript is saved but
            # before it records the job result. Close that orphaned audit row
            # and resume from the durable transcript instead of retranscribing.
            JobRun.objects.filter(episode=episode, state=JobRun.State.RUNNING).update(
                state=JobRun.State.FAILED,
                ended_at=timezone.now(),
                retryable=True,
                error_class="WorkerInterrupted",
                log_excerpt="Worker stopped before this job completed; resumed from saved transcript.",
            )
            if episode.processing_state == Episode.ProcessingState.TRANSCRIBING:
                transition(episode, Episode.ProcessingState.SUMMARIZING, save=False)
            episode.failure_code = "worker_recovered"
            episode.failure_summary = "Worker sebelumnya berhenti; ringkasan dilanjutkan dari transkrip tersimpan."
        elif episode.processing_state in {
            Episode.ProcessingState.DOWNLOADING,
            Episode.ProcessingState.TRANSCRIBING,
            Episode.ProcessingState.SUMMARIZING,
        }:
            # Celery can redeliver a task after a worker process is killed. The
            # previous state is then stale and must be reset before resuming.
            episode.processing_state = Episode.ProcessingState.QUEUED
            episode.failure_code = "worker_recovered"
            episode.failure_summary = "Worker sebelumnya berhenti; episode dikembalikan ke antrean."
        if not resume_summary:
            episode.attempt_count += 1
        episode.next_retry_at = None
        episode.save(update_fields=["processing_state", "failure_code", "failure_summary", "attempt_count", "next_retry_at", "updated_at"])

    if resume_summary:
        return retry_summary.run(episode_id)

    audio_path = None
    current_job = None
    current_job_started = None
    try:
        target = normalize_youtube_url(episode.canonical_url)
        current_job, current_job_started = _job_start(JobRun.JobType.METADATA, episode=episode)
        metadata = fetch_metadata(target)
        create_episode_from_metadata(metadata, source=episode.source, category=episode.category)
        _job_finish(current_job, current_job_started)
        current_job = None

        if not matches_language(metadata, settings.REQUIRED_CONTENT_LANGUAGE):
            with transaction.atomic():
                episode = Episode.objects.select_for_update().get(pk=episode_id)
                transition(episode, Episode.ProcessingState.REJECTED, save=False)
                episode.editorial_state = Episode.EditorialState.REJECTED
                episode.failure_code = "unsupported_language_metadata"
                episode.failure_summary = "Metadata judul atau bahasa menunjukkan konten bukan bahasa Indonesia."
                episode.reprocess_requested = False
                episode.next_retry_at = None
                episode.save(update_fields=["processing_state", "editorial_state", "failure_code", "failure_summary", "reprocess_requested", "next_retry_at", "updated_at"])
            return "rejected_language_metadata"

        with transaction.atomic():
            episode = Episode.objects.select_for_update().get(pk=episode_id)
            transition(episode, Episode.ProcessingState.DOWNLOADING)

        current_job, current_job_started = _job_start(JobRun.JobType.DOWNLOAD, episode=episode)
        workdir = Path("/app/var/audio") / str(episode.id)
        workdir.mkdir(parents=True, exist_ok=True)
        audio_path = download_audio(target, str(workdir / "source.%(ext)s"))
        validate_audio_limits(audio_path)
        _job_finish(current_job, current_job_started)
        current_job = None

        with transaction.atomic():
            episode = Episode.objects.select_for_update().get(pk=episode_id)
            transition(episode, Episode.ProcessingState.TRANSCRIBING)
        current_job, current_job_started = _job_start(JobRun.JobType.TRANSCRIPTION, episode=episode)
        result = transcribe_audio(audio_path, episode.language or None)
        Transcript.objects.update_or_create(
            episode_id=episode_id,
            defaults={
                "detected_language": result["language"],
                "plain_text": result["text"],
                "segments": result["segments"],
                "raw_model_output": {"language_probability": result["probability"]},
                "model_name": result["model"],
                "compute_type": result["compute_type"],
                "processing_duration_seconds": result["duration_seconds"],
                "quality_warnings": result["warnings"],
            },
        )
        _job_finish(current_job, current_job_started)
        current_job = None

        detected_language = (result["language"] or "").lower()
        if settings.REQUIRED_CONTENT_LANGUAGE and detected_language != settings.REQUIRED_CONTENT_LANGUAGE:
            with transaction.atomic():
                episode = Episode.objects.select_for_update().get(pk=episode_id)
                transition(episode, Episode.ProcessingState.REJECTED, save=False)
                episode.editorial_state = Episode.EditorialState.REJECTED
                episode.language = detected_language
                episode.failure_code = "unsupported_language"
                episode.failure_summary = f"Bahasa terdeteksi '{detected_language or 'unknown'}'; hanya {settings.REQUIRED_CONTENT_LANGUAGE} yang diproses."
                episode.reprocess_requested = False
                episode.next_retry_at = None
                episode.save(update_fields=["processing_state", "editorial_state", "language", "failure_code", "failure_summary", "reprocess_requested", "next_retry_at", "updated_at"])
            return "rejected_language"

        with transaction.atomic():
            episode = Episode.objects.select_for_update().get(pk=episode_id)
            transition(episode, Episode.ProcessingState.SUMMARIZING)
        current_job, current_job_started = _job_start(JobRun.JobType.SUMMARY, episode=episode)
        try:
            summary_result = summarize(result["text"], result["segments"], metadata)
        except SummaryConfigurationRequired as exc:
            _job_finish(current_job, current_job_started, success=False, error=exc, retryable=False)
            current_job = None
            Episode.objects.filter(pk=episode_id).update(
                processing_state=Episode.ProcessingState.SUMMARY_CONFIGURATION_REQUIRED,
                failure_code="summary_configuration_required",
                failure_summary=_safe_error(exc),
            )
            return "summary_configuration_required"
        _store_summary(episode_id, summary_result)
        _job_finish(current_job, current_job_started)
        current_job = None
        return "review_required"
    except Exception as exc:
        logger.exception("Episode processing failed for id=%s", episode_id)
        if current_job is not None and current_job.state == JobRun.State.RUNNING:
            _job_finish(current_job, current_job_started, success=False, error=exc, retryable=True)
        Episode.objects.filter(pk=episode_id).update(
            processing_state=Episode.ProcessingState.FAILED,
            failure_code=exc.__class__.__name__.lower()[:80],
            failure_summary=_safe_error(exc),
            next_retry_at=timezone.now(),
        )
        raise
    finally:
        if audio_path:
            shutil.rmtree(Path(audio_path).parent, ignore_errors=True)


@shared_task
def retry_summary(episode_id: int, refresh_published: bool = False):
    if _defer_until_processing_window(retry_summary, episode_id, refresh_published):
        return "deferred"
    with transaction.atomic():
        episode = Episode.objects.select_for_update().get(pk=episode_id)
        if episode.do_not_process or episode.processing_state == Episode.ProcessingState.ARCHIVED:
            return "skipped"
        if episode.processing_state == Episode.ProcessingState.PUBLISHED and not refresh_published:
            return "skipped"
        transcript = Transcript.objects.filter(episode_id=episode_id).first()
        if not transcript:
            return "no-transcript"
        if not refresh_published and episode.processing_state == Episode.ProcessingState.SUMMARY_CONFIGURATION_REQUIRED:
            transition(episode, Episode.ProcessingState.SUMMARIZING)
        if not refresh_published:
            episode.attempt_count += 1
        episode.next_retry_at = None
        update_fields = ["next_retry_at", "updated_at"]
        if not refresh_published:
            update_fields.append("attempt_count")
        episode.save(update_fields=update_fields)

    summary_job, started = _job_start(JobRun.JobType.SUMMARY, episode=episode)
    try:
        summary_result = summarize(transcript.plain_text, transcript.segments, _episode_metadata(episode))
    except SummaryConfigurationRequired as exc:
        _job_finish(summary_job, started, success=False, error=exc, retryable=False)
        if refresh_published:
            Episode.objects.filter(pk=episode_id).update(
                failure_code="summary_configuration_required",
                failure_summary=_safe_error(exc),
                reprocess_requested=False,
                next_retry_at=None,
            )
            return "summary_configuration_required"
        Episode.objects.filter(pk=episode_id).update(
            processing_state=Episode.ProcessingState.SUMMARY_CONFIGURATION_REQUIRED,
            failure_code="summary_configuration_required",
            failure_summary=_safe_error(exc),
        )
        return "summary_configuration_required"
    except Exception as exc:
        _job_finish(summary_job, started, success=False, error=exc, retryable=False)
        if refresh_published:
            Episode.objects.filter(pk=episode_id).update(
                failure_code=exc.__class__.__name__.lower()[:80],
                failure_summary=_safe_error(exc),
                reprocess_requested=False,
                next_retry_at=None,
            )
            raise
        Episode.objects.filter(pk=episode_id).update(
            processing_state=Episode.ProcessingState.FAILED,
            failure_code=exc.__class__.__name__.lower()[:80],
            failure_summary=_safe_error(exc),
        )
        raise
    _store_summary(episode_id, summary_result, preserve_publication=refresh_published)
    _job_finish(summary_job, started)
    return "refreshed" if refresh_published else "review_required"


@shared_task
def enqueue_episode(episode_id: int):
    summary_only = False
    with transaction.atomic():
        episode = Episode.objects.select_for_update().get(pk=episode_id)
        previous_state = episode.processing_state
        if previous_state not in {Episode.ProcessingState.METADATA_READY, Episode.ProcessingState.FAILED, Episode.ProcessingState.RETRY_WAIT, Episode.ProcessingState.SUMMARY_CONFIGURATION_REQUIRED}:
            return "not-queueable"
        if episode.processing_state == Episode.ProcessingState.SUMMARY_CONFIGURATION_REQUIRED and Transcript.objects.filter(episode_id=episode_id).exists():
            transition(episode, Episode.ProcessingState.SUMMARIZING)
            summary_only = True
        else:
            transition(episode, Episode.ProcessingState.QUEUED)
        if not summary_only:
            episode.reprocess_requested = True
            episode.next_retry_at = None
            episode.save(update_fields=["reprocess_requested", "next_retry_at", "updated_at"])
    if summary_only:
        retry_summary.delay(episode_id)
        return "summary-queued"
    process_episode.delay(episode_id)
    return "queued"


def _publication_capacity_remaining() -> int:
    local_now = timezone.localtime()
    day_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    published = Episode.objects.filter(published_timestamp__gte=day_start).count()
    # Candidates created on a prior day can still finish today, so reserve
    # capacity for every automatic job that could publish in this window.
    # Terminal outcomes deliberately do not consume the daily target.
    active_states = {
        Episode.ProcessingState.METADATA_READY,
        Episode.ProcessingState.QUEUED,
        Episode.ProcessingState.DOWNLOADING,
        Episode.ProcessingState.TRANSCRIBING,
        Episode.ProcessingState.SUMMARIZING,
        Episode.ProcessingState.RETRY_WAIT,
    }
    active = Episode.objects.filter(processing_state__in=active_states).count()
    return max(settings.DAILY_PUBLISH_TARGET - published - active, 0)


def _poll_discovery_rule(rule: DiscoveryRule, daily_remaining: int) -> int:
    if daily_remaining <= 0:
        return 0
    total = 0
    try:
        search_limit = min(max(rule.max_results_per_poll * 5, 50), 50)
        targets = search_youtube(rule.keyword, search_limit)
        current = timezone.now()
        queued = 0
        queue_limit = min(rule.max_results_per_poll, daily_remaining)
        for target in targets:
            if queued >= queue_limit:
                break
            if Episode.objects.filter(youtube_video_id=target.video_id).exists():
                continue
            try:
                metadata = fetch_metadata(target)
                if not matches_rule(
                    metadata,
                    lookback_days=rule.lookback_days,
                    min_duration_seconds=rule.min_duration_seconds,
                    required_language=settings.REQUIRED_CONTENT_LANGUAGE,
                    now=current,
                ):
                    continue
                episode = create_episode_from_metadata(
                    metadata,
                    discovery_rule=rule,
                    category=rule.category,
                )
                if episode.processing_state == Episode.ProcessingState.METADATA_READY:
                    enqueue_episode.delay(episode.id)
                    total += 1
                    queued += 1
            except Exception as exc:
                logger.warning("Discovery candidate failed for rule %s: %s", rule.pk, _safe_error(exc))
        DiscoveryRule.objects.filter(pk=rule.pk).update(last_successful_check=current, last_error="")
    except Exception as exc:
        DiscoveryRule.objects.filter(pk=rule.pk).update(last_error=_safe_error(exc))
    return total


@shared_task
def poll_sources():
    import yt_dlp

    # New jobs must only be created while there is time to finish them. The
    # scheduler continues polling, but starts again at the next midnight WIB.
    if not _processing_window_is_open():
        return 0
    if _recover_failed_episode():
        return 0

    total = 0
    remaining = _publication_capacity_remaining()
    if remaining <= 0:
        return 0
    for source in Source.objects.filter(is_active=True).select_related("default_category"):
        if total >= remaining:
            break
        if source.source_type == Source.SourceType.VIDEO:
            targets = [normalize_youtube_url(source.url)]
        else:
            target = normalize_youtube_url(source.url)
            with yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True, "skip_download": True, "playlistend": settings.MAX_NEW_EPISODES_PER_POLL}) as ydl:
                info = ydl.extract_info(target.url, download=False)
            entries = (info or {}).get("entries") or []
            targets = [
                normalize_youtube_url(entry.get("webpage_url") or f"https://www.youtube.com/watch?v={entry['id']}")
                for entry in entries
                if entry.get("id")
            ]
        for target in targets[: min(settings.MAX_NEW_EPISODES_PER_POLL, remaining - total)]:
            if not target.video_id:
                continue
            try:
                metadata = fetch_metadata(target)
                if not matches_language(metadata, settings.REQUIRED_CONTENT_LANGUAGE):
                    continue
                episode = create_episode_from_metadata(metadata, source=source, category=source.default_category)
                if episode.processing_state == Episode.ProcessingState.METADATA_READY:
                    enqueue_episode.delay(episode.id)
                    total += 1
            except Exception as exc:
                Source.objects.filter(pk=source.pk).update(last_error=_safe_error(exc))
        Source.objects.filter(pk=source.pk).update(last_successful_check=timezone.now(), last_error="")
    for rule in DiscoveryRule.objects.filter(is_active=True).select_related("category"):
        daily_remaining = remaining - total
        if daily_remaining <= 0:
            break
        total += _poll_discovery_rule(rule, daily_remaining)
    return total


@shared_task
def cleanup_audio():
    root = Path("/app/var/audio")
    if not root.exists():
        return 0
    threshold = time.time() - settings.TEMP_AUDIO_RETENTION_HOURS * 3600
    removed = 0
    for child in root.iterdir():
        if child.is_dir() and child.stat().st_mtime < threshold:
            shutil.rmtree(child, ignore_errors=True)
            removed += 1
    return removed
