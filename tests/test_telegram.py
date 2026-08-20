from unittest.mock import patch

import pytest
from django.test import override_settings

from podteks.models import Category, Episode, TelegramSubmission
from podteks.services.telegram import handle_update


class FakeTelegramAPI:
    def __init__(self):
        self.messages = []
        self.callbacks = []

    def send_message(self, chat_id, text, **kwargs):
        self.messages.append((chat_id, text, kwargs))

    def answer_callback(self, callback_id, text=""):
        self.callbacks.append((callback_id, text))


@pytest.mark.django_db
@override_settings(TELEGRAM_ALLOWED_USER_IDS={123})
def test_youtube_link_prompts_authorized_user_to_choose_category():
    api = FakeTelegramAPI()
    handle_update(api, {"message": {"message_id": 9, "chat": {"id": 456}, "from": {"id": 123}, "text": "https://youtu.be/abc123def45"}})

    submission = TelegramSubmission.objects.get()
    assert submission.state == TelegramSubmission.State.WAITING_CATEGORY
    assert submission.video_url == "https://www.youtube.com/watch?v=abc123def45"
    assert "Pilih kategori" in api.messages[0][1]
    assert api.messages[0][2]["reply_markup"]["inline_keyboard"]


@pytest.mark.django_db
@override_settings(TELEGRAM_ALLOWED_USER_IDS={123})
def test_category_choice_ingests_and_queues_episode(django_capture_on_commit_callbacks):
    category = Category.objects.get(slug="entertainment")
    submission = TelegramSubmission.objects.create(chat_id=456, user_id=123, message_id=9, video_url="https://www.youtube.com/watch?v=abc123def45")
    episode = Episode.objects.create(
        youtube_video_id="abc123def45",
        canonical_url=submission.video_url,
        category=category,
        original_title="Podcast dari Telegram",
        processing_state=Episode.ProcessingState.METADATA_READY,
    )
    api = FakeTelegramAPI()
    update = {"callback_query": {"id": "callback-1", "from": {"id": 123}, "data": f"tgcat:{submission.pk}:{category.pk}", "message": {"chat": {"id": 456}}}}

    with patch("podteks.services.telegram.ingest_url", return_value=episode) as ingest, patch("podteks.services.telegram.enqueue_episode.delay") as queue:
        with django_capture_on_commit_callbacks(execute=True):
            handle_update(api, update)

    ingest.assert_called_once_with(submission.video_url, category=category)
    queue.assert_called_once_with(episode.pk)
    submission.refresh_from_db()
    assert submission.state == TelegramSubmission.State.QUEUED
    assert submission.category == category
    assert submission.episode == episode
    assert api.callbacks == [("callback-1", "Masuk antrean.")]


@pytest.mark.django_db
@override_settings(TELEGRAM_ALLOWED_USER_IDS={123})
def test_unauthorized_user_cannot_create_submission():
    api = FakeTelegramAPI()
    handle_update(api, {"message": {"message_id": 9, "chat": {"id": 456}, "from": {"id": 999}, "text": "https://youtu.be/abc123def45"}})

    assert not TelegramSubmission.objects.exists()
    assert "tidak diizinkan" in api.messages[0][1]
