from django import forms
from django.contrib import admin, messages
from django.contrib.admin import ModelAdmin
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import path, reverse

from podteks.models import Category, DiscoveryRule, Episode, JobRun, SocialShare, Source, Summary, TelegramSubmission, Transcript
from podteks.services.ingestion import ingest_url
from podteks.tasks import enqueue_buffer_share_after_publish, enqueue_episode
from podteks.services.youtube import YouTubeValidationError, normalize_youtube_url


class VideoSubmissionForm(forms.Form):
    url = forms.URLField(label="URL video YouTube", assume_scheme="https")
    category = forms.ModelChoiceField(queryset=Category.objects.filter(is_active=True))


class SourceAdminForm(forms.ModelForm):
    class Meta:
        model = Source
        fields = "__all__"

    def clean_url(self):
        value = self.cleaned_data["url"]
        try:
            target = normalize_youtube_url(value)
        except YouTubeValidationError as exc:
            raise forms.ValidationError(str(exc)) from exc
        source_type = self.cleaned_data.get("source_type")
        if source_type == Source.SourceType.VIDEO and not target.video_id:
            raise forms.ValidationError("Individual video harus menggunakan URL video YouTube.")
        if source_type == Source.SourceType.PLAYLIST and not target.playlist_id:
            raise forms.ValidationError("Source playlist harus menggunakan URL playlist YouTube.")
        if source_type == Source.SourceType.CHANNEL and not target.channel_id:
            raise forms.ValidationError("Source channel harus menggunakan URL channel YouTube.")
        return value


@admin.register(Category)
class CategoryAdmin(ModelAdmin):
    list_display = ("name", "slug", "is_active", "display_order")
    list_editable = ("is_active", "display_order")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(DiscoveryRule)
class DiscoveryRuleAdmin(ModelAdmin):
    list_display = (
        "keyword",
        "category",
        "lookback_days",
        "min_duration_seconds",
        "max_results_per_poll",
        "is_active",
        "last_successful_check",
        "last_error",
    )
    list_filter = ("is_active", "category")
    search_fields = ("keyword",)
    readonly_fields = ("last_successful_check", "last_error", "created_at", "updated_at")


@admin.register(SocialShare)
class SocialShareAdmin(ModelAdmin):
    list_display = ("episode", "provider", "state", "channel_id", "post_id", "due_at", "updated_at")
    list_filter = ("provider", "state")
    search_fields = ("episode__original_title", "post_id", "channel_id", "error")
    readonly_fields = ("created_at", "updated_at")


@admin.register(TelegramSubmission)
class TelegramSubmissionAdmin(ModelAdmin):
    list_display = ("id", "user_id", "category", "episode", "state", "created_at")
    list_filter = ("state", "category")
    search_fields = ("video_url", "episode__original_title", "error")
    readonly_fields = ("chat_id", "user_id", "message_id", "video_url", "created_at", "updated_at")


@admin.register(Source)
class SourceAdmin(ModelAdmin):
    form = SourceAdminForm
    list_display = ("display_name", "source_type", "default_category", "is_active", "last_successful_check", "last_error")
    list_filter = ("source_type", "is_active", "default_category")
    search_fields = ("display_name", "url", "canonical_identifier")
    readonly_fields = ("last_successful_check", "last_error", "created_at", "updated_at")


@admin.register(Episode)
class EpisodeAdmin(ModelAdmin):
    list_display = ("original_title", "category", "processing_state", "editorial_state", "attempt_count", "updated_at")
    list_filter = ("processing_state", "editorial_state", "category", "language")
    search_fields = ("original_title", "youtube_video_id", "channel_name", "failure_summary")
    readonly_fields = ("youtube_video_id", "canonical_url", "created_at", "updated_at", "published_timestamp")
    actions = ("retry_processing", "retranscribe", "resummarize", "archive_episodes", "publish_episodes")
    fieldsets = (
        (None, {"fields": ("original_title", "slug", "category", "source", "editorial_state", "processing_state")}),
        ("Source", {"fields": ("youtube_video_id", "canonical_url", "channel_name", "original_description", "thumbnail_url", "published_at", "duration_seconds")}),
        ("Processing", {"fields": ("language", "transcription_metadata", "failure_code", "failure_summary", "attempt_count", "next_retry_at", "manual_priority", "reprocess_requested", "do_not_process")}),
        ("Timestamps", {"fields": ("published_timestamp", "created_at", "updated_at")}),
    )

    @admin.action(description="Queue selected episodes for retry")
    def retry_processing(self, request, queryset):
        count = 0
        for episode in queryset:
            if episode.processing_state in {Episode.ProcessingState.FAILED, Episode.ProcessingState.METADATA_READY, Episode.ProcessingState.RETRY_WAIT, Episode.ProcessingState.SUMMARY_CONFIGURATION_REQUIRED}:
                enqueue_episode.delay(episode.pk)
                count += 1
        self.message_user(request, f"{count} episode masuk antrean.", messages.SUCCESS)

    @admin.action(description="Re-transcribe selected episodes")
    def retranscribe(self, request, queryset):
        queryset.update(processing_state=Episode.ProcessingState.QUEUED, reprocess_requested=True)
        for episode in queryset:
            enqueue_episode.delay(episode.pk)
        self.message_user(request, "Episode dijadwalkan untuk transkripsi ulang.", messages.SUCCESS)

    @admin.action(description="Re-summarize selected episodes")
    def resummarize(self, request, queryset):
        queryset.update(processing_state=Episode.ProcessingState.SUMMARY_CONFIGURATION_REQUIRED, reprocess_requested=True)
        for episode in queryset:
            enqueue_episode.delay(episode.pk)
        self.message_user(request, "Episode dijadwalkan untuk ringkasan ulang.", messages.SUCCESS)

    @admin.action(description="Archive selected episodes")
    def archive_episodes(self, request, queryset):
        queryset.update(processing_state=Episode.ProcessingState.ARCHIVED, editorial_state=Episode.EditorialState.ARCHIVED)

    @admin.action(description="Publish selected reviewed episodes")
    def publish_episodes(self, request, queryset):
        from django.utils import timezone

        episode_ids = list(
            queryset.filter(processing_state=Episode.ProcessingState.REVIEW_REQUIRED, summary__isnull=False).values_list("pk", flat=True)
        )
        updated = Episode.objects.filter(pk__in=episode_ids).update(
            processing_state=Episode.ProcessingState.PUBLISHED,
            editorial_state=Episode.EditorialState.PUBLISHED,
            published_timestamp=timezone.now(),
        )
        for episode_id in episode_ids:
            enqueue_buffer_share_after_publish(episode_id)
        self.message_user(request, f"{updated} episode diterbitkan.", messages.SUCCESS)

    def get_urls(self):
        urls = super().get_urls()
        custom = [path("submit-video/", self.admin_site.admin_view(self.submit_video), name="episode-submit-video")]
        return custom + urls

    def submit_video(self, request):
        if request.method == "POST":
            form = VideoSubmissionForm(request.POST)
            if form.is_valid():
                try:
                    episode = ingest_url(form.cleaned_data["url"], category=form.cleaned_data["category"])
                    self.message_user(request, f"Episode siap diproses: {episode.original_title}", messages.SUCCESS)
                    return HttpResponseRedirect(reverse("admin:podteks_episode_change", args=[episode.pk]))
                except Exception as exc:
                    form.add_error("url", str(exc)[:500])
        else:
            form = VideoSubmissionForm()
        context = {**self.admin_site.each_context(request), "opts": self.model._meta, "form": form, "title": "Submit video YouTube"}
        return TemplateResponse(request, "admin/submit-video.html", context)


@admin.register(Transcript)
class TranscriptAdmin(ModelAdmin):
    list_display = ("episode", "detected_language", "model_name", "generated_at")
    search_fields = ("episode__original_title", "plain_text")
    readonly_fields = [field.name for field in Transcript._meta.fields]


@admin.register(Summary)
class SummaryAdmin(ModelAdmin):
    list_display = ("headline", "episode", "provider", "editor_edited", "updated_at")
    search_fields = ("headline", "deck", "episode__original_title")
    list_filter = ("editor_edited", "provider")


@admin.register(JobRun)
class JobRunAdmin(ModelAdmin):
    list_display = ("job_type", "episode", "state", "retryable", "duration_seconds", "created_at")
    list_filter = ("job_type", "state", "retryable")
    search_fields = ("episode__original_title", "error_class", "log_excerpt")
    readonly_fields = [field.name for field in JobRun._meta.fields]


admin.site.site_header = "PodTeks editorial"
admin.site.site_title = "PodTeks admin"
admin.site.index_title = "Kelola publikasi PodTeks"
