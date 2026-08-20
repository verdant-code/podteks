from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils.text import slugify


class Category(models.Model):
    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    seo_title = models.CharField(max_length=160, blank=True)
    seo_description = models.CharField(max_length=320, blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("category-detail", kwargs={"slug": self.slug})


class DiscoveryRule(models.Model):
    keyword = models.CharField(max_length=200, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="discovery_rules")
    lookback_days = models.PositiveIntegerField(default=7)
    min_duration_seconds = models.PositiveIntegerField(default=1800)
    max_results_per_poll = models.PositiveIntegerField(default=10)
    is_active = models.BooleanField(default=True)
    last_successful_check = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["keyword"]

    def __str__(self):
        return f"{self.keyword} → {self.category}"


class Source(models.Model):
    class SourceType(models.TextChoices):
        CHANNEL = "channel", "Channel"
        PLAYLIST = "playlist", "Playlist"
        VIDEO = "video", "Individual video"

    source_type = models.CharField(max_length=20, choices=SourceType.choices)
    url = models.URLField(max_length=500)
    canonical_identifier = models.CharField(max_length=120, blank=True, db_index=True)
    display_name = models.CharField(max_length=200)
    channel_url = models.URLField(max_length=500, blank=True)
    default_category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="sources")
    expected_language = models.CharField(max_length=20, default="id")
    is_active = models.BooleanField(default=True)
    polling_interval_minutes = models.PositiveIntegerField(default=45)
    processing_rules = models.JSONField(default=dict, blank=True)
    last_successful_check = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_name"]

    def __str__(self):
        return self.display_name


class Episode(models.Model):
    class ProcessingState(models.TextChoices):
        DISCOVERED = "discovered", "Discovered"
        METADATA_READY = "metadata_ready", "Metadata ready"
        QUEUED = "queued", "Queued"
        DOWNLOADING = "downloading", "Downloading"
        TRANSCRIBING = "transcribing", "Transcribing"
        SUMMARIZING = "summarizing", "Summarizing"
        REVIEW_REQUIRED = "review_required", "Review required"
        SUMMARY_CONFIGURATION_REQUIRED = "summary_configuration_required", "Summary configuration required"
        PUBLISHED = "published", "Published"
        RETRY_WAIT = "retry_wait", "Retry waiting"
        FAILED = "failed", "Failed"
        REJECTED = "rejected", "Rejected"
        ARCHIVED = "archived", "Archived"

    class EditorialState(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_REVIEW = "in_review", "In review"
        PUBLISHED = "published", "Published"
        REJECTED = "rejected", "Rejected"
        ARCHIVED = "archived", "Archived"

    youtube_video_id = models.CharField(max_length=32, unique=True)
    canonical_url = models.URLField(max_length=500)
    source = models.ForeignKey(Source, on_delete=models.PROTECT, related_name="episodes", null=True, blank=True)
    discovery_rule = models.ForeignKey(DiscoveryRule, on_delete=models.SET_NULL, related_name="episodes", null=True, blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="episodes")
    original_title = models.CharField(max_length=500)
    original_description = models.TextField(blank=True)
    channel_name = models.CharField(max_length=200, blank=True)
    thumbnail_url = models.URLField(max_length=1000, blank=True)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    slug = models.SlugField(max_length=560, unique=True)
    processing_state = models.CharField(max_length=40, choices=ProcessingState.choices, default=ProcessingState.DISCOVERED, db_index=True)
    language = models.CharField(max_length=20, blank=True)
    transcription_metadata = models.JSONField(default=dict, blank=True)
    editorial_state = models.CharField(max_length=20, choices=EditorialState.choices, default=EditorialState.DRAFT, db_index=True)
    failure_code = models.CharField(max_length=80, blank=True)
    failure_summary = models.CharField(max_length=500, blank=True)
    attempt_count = models.PositiveIntegerField(default=0)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    manual_priority = models.BooleanField(default=False)
    reprocess_requested = models.BooleanField(default=False)
    do_not_process = models.BooleanField(default=False)
    published_timestamp = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-published_timestamp", "-created_at"]
        indexes = [
            models.Index(fields=["processing_state", "editorial_state"]),
            models.Index(fields=["-published_timestamp"]),
        ]

    def __str__(self):
        return self.original_title

    def get_absolute_url(self):
        return reverse("episode-detail", kwargs={"slug": self.slug})

    def get_share_url(self):
        """Return a compact, stable public URL used for sharing this episode."""
        if self.pk is None:
            raise ValueError("An episode must be saved before it can be shared.")
        return reverse("episode-share", kwargs={"code": self._share_code()})

    def _share_code(self):
        alphabet = "0123456789abcdefghijklmnopqrstuvwxyz"
        value = self.pk
        digits = []
        while value:
            value, remainder = divmod(value, 36)
            digits.append(alphabet[remainder])
        return "".join(reversed(digits)) or "0"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.original_title)[:500] or "episode"
            self.slug = f"{base}-{self.youtube_video_id}"
        super().save(*args, **kwargs)

    def clean(self):
        if self.editorial_state == self.EditorialState.PUBLISHED and self.processing_state != self.ProcessingState.PUBLISHED:
            raise ValidationError("Episode must finish processing before publication.")


class Transcript(models.Model):
    episode = models.OneToOneField(Episode, on_delete=models.CASCADE, related_name="transcript")
    detected_language = models.CharField(max_length=20, blank=True)
    plain_text = models.TextField()
    segments = models.JSONField(default=list)
    raw_model_output = models.JSONField(default=dict, blank=True)
    model_name = models.CharField(max_length=100)
    compute_type = models.CharField(max_length=40)
    processing_duration_seconds = models.FloatField(null=True, blank=True)
    generated_at = models.DateTimeField(auto_now=True)
    quality_warnings = models.JSONField(default=list, blank=True)

    def __str__(self):
        return f"Transcript: {self.episode}"


class Summary(models.Model):
    episode = models.OneToOneField(Episode, on_delete=models.CASCADE, related_name="summary")
    headline = models.CharField(max_length=300)
    deck = models.CharField(max_length=500)
    overview = models.TextField()
    key_takeaways = models.JSONField(default=list)
    chapters = models.JSONField(default=list)
    important_claims = models.JSONField(default=list)
    caveats = models.JSONField(default=list)
    tags = models.JSONField(default=list)
    provider = models.CharField(max_length=100, blank=True)
    model = models.CharField(max_length=160, blank=True)
    prompt_version = models.CharField(max_length=100, blank=True)
    editor_edited = models.BooleanField(default=False)
    editor_notes = models.TextField(blank=True)
    generated_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.headline


class SocialShare(models.Model):
    class Provider(models.TextChoices):
        BUFFER = "buffer", "Buffer"

    class State(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    episode = models.OneToOneField(Episode, on_delete=models.CASCADE, related_name="social_share")
    provider = models.CharField(max_length=30, choices=Provider.choices, default=Provider.BUFFER)
    channel_id = models.CharField(max_length=200, blank=True)
    post_id = models.CharField(max_length=200, blank=True)
    due_at = models.DateTimeField(null=True, blank=True)
    state = models.CharField(max_length=20, choices=State.choices, default=State.QUEUED)
    text = models.TextField(blank=True)
    error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.provider} / {self.state} / {self.episode}"


class TelegramSubmission(models.Model):
    class State(models.TextChoices):
        WAITING_CATEGORY = "waiting_category", "Waiting for category"
        QUEUED = "queued", "Queued"
        FAILED = "failed", "Failed"

    chat_id = models.BigIntegerField()
    user_id = models.BigIntegerField()
    message_id = models.BigIntegerField()
    video_url = models.URLField(max_length=500)
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, related_name="telegram_submissions")
    episode = models.ForeignKey(Episode, on_delete=models.SET_NULL, null=True, blank=True, related_name="telegram_submissions")
    state = models.CharField(max_length=30, choices=State.choices, default=State.WAITING_CATEGORY)
    error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["chat_id", "message_id"], name="podteks_tg_chat_message_unique")]
        ordering = ["-created_at"]


class TelegramBotCursor(models.Model):
    last_update_id = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)


class JobRun(models.Model):
    class JobType(models.TextChoices):
        DISCOVERY = "discovery", "Discovery"
        METADATA = "metadata", "Metadata"
        DOWNLOAD = "download", "Download"
        TRANSCRIPTION = "transcription", "Transcription"
        SUMMARY = "summary", "Summary"
        CLEANUP = "cleanup", "Cleanup"

    class State(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    job_type = models.CharField(max_length=30, choices=JobType.choices)
    episode = models.ForeignKey(Episode, on_delete=models.CASCADE, related_name="job_runs", null=True, blank=True)
    source = models.ForeignKey(Source, on_delete=models.CASCADE, related_name="job_runs", null=True, blank=True)
    state = models.CharField(max_length=20, choices=State.choices, default=State.QUEUED)
    attempt_number = models.PositiveIntegerField(default=1)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    duration_seconds = models.FloatField(null=True, blank=True)
    worker_identity = models.CharField(max_length=160, blank=True)
    log_excerpt = models.TextField(blank=True)
    error_class = models.CharField(max_length=160, blank=True)
    retryable = models.BooleanField(default=False)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.job_type} / {self.state}"
