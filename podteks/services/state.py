from django.core.exceptions import ValidationError

from podteks.models import Episode


ALLOWED_TRANSITIONS = {
    Episode.ProcessingState.DISCOVERED: {Episode.ProcessingState.METADATA_READY, Episode.ProcessingState.REJECTED, Episode.ProcessingState.FAILED, Episode.ProcessingState.RETRY_WAIT},
    Episode.ProcessingState.METADATA_READY: {Episode.ProcessingState.QUEUED, Episode.ProcessingState.DOWNLOADING, Episode.ProcessingState.REJECTED, Episode.ProcessingState.FAILED},
    Episode.ProcessingState.QUEUED: {Episode.ProcessingState.DOWNLOADING, Episode.ProcessingState.TRANSCRIBING, Episode.ProcessingState.REJECTED, Episode.ProcessingState.FAILED},
    Episode.ProcessingState.DOWNLOADING: {Episode.ProcessingState.TRANSCRIBING, Episode.ProcessingState.RETRY_WAIT, Episode.ProcessingState.FAILED},
    Episode.ProcessingState.TRANSCRIBING: {Episode.ProcessingState.SUMMARIZING, Episode.ProcessingState.REJECTED, Episode.ProcessingState.RETRY_WAIT, Episode.ProcessingState.FAILED},
    Episode.ProcessingState.SUMMARIZING: {Episode.ProcessingState.REVIEW_REQUIRED, Episode.ProcessingState.SUMMARY_CONFIGURATION_REQUIRED, Episode.ProcessingState.RETRY_WAIT, Episode.ProcessingState.FAILED},
    Episode.ProcessingState.REVIEW_REQUIRED: {Episode.ProcessingState.PUBLISHED, Episode.ProcessingState.REJECTED, Episode.ProcessingState.ARCHIVED, Episode.ProcessingState.SUMMARIZING},
    Episode.ProcessingState.SUMMARY_CONFIGURATION_REQUIRED: {Episode.ProcessingState.SUMMARIZING, Episode.ProcessingState.DOWNLOADING, Episode.ProcessingState.REJECTED, Episode.ProcessingState.ARCHIVED},
    Episode.ProcessingState.PUBLISHED: {Episode.ProcessingState.REVIEW_REQUIRED, Episode.ProcessingState.ARCHIVED},
    Episode.ProcessingState.RETRY_WAIT: {Episode.ProcessingState.QUEUED, Episode.ProcessingState.FAILED, Episode.ProcessingState.DOWNLOADING, Episode.ProcessingState.TRANSCRIBING, Episode.ProcessingState.SUMMARIZING},
    Episode.ProcessingState.FAILED: {Episode.ProcessingState.QUEUED, Episode.ProcessingState.DOWNLOADING, Episode.ProcessingState.TRANSCRIBING, Episode.ProcessingState.SUMMARIZING, Episode.ProcessingState.REJECTED, Episode.ProcessingState.ARCHIVED},
    Episode.ProcessingState.REJECTED: {Episode.ProcessingState.QUEUED, Episode.ProcessingState.ARCHIVED},
    Episode.ProcessingState.ARCHIVED: {Episode.ProcessingState.QUEUED},
}


def transition(episode: Episode, new_state: str, *, save: bool = True) -> Episode:
    if new_state == episode.processing_state:
        return episode
    allowed = ALLOWED_TRANSITIONS.get(episode.processing_state, set())
    if new_state not in allowed:
        raise ValidationError(f"Invalid episode transition: {episode.processing_state} -> {new_state}")
    episode.processing_state = new_state
    if save:
        episode.save(update_fields=["processing_state", "updated_at"])
    return episode
