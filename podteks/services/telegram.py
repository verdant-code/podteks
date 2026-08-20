import logging
import re

import requests
from django.conf import settings
from django.db import IntegrityError, transaction

from podteks.models import Category, TelegramSubmission
from podteks.services.ingestion import ingest_url
from podteks.services.youtube import YouTubeValidationError, normalize_youtube_url
from podteks.tasks import enqueue_episode

logger = logging.getLogger(__name__)


class TelegramError(RuntimeError):
    pass


class TelegramAPI:
    def _request(self, method, payload=None, *, timeout=35):
        if not settings.TELEGRAM_BOT_TOKEN:
            raise TelegramError("TELEGRAM_BOT_TOKEN is not configured.")
        try:
            response = requests.post(
                f"{settings.TELEGRAM_API_URL}/bot{settings.TELEGRAM_BOT_TOKEN}/{method}",
                json=payload or {},
                timeout=timeout,
            )
            response.raise_for_status()
            body = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise TelegramError(f"Telegram request failed: {exc}") from exc
        if not body.get("ok"):
            raise TelegramError(body.get("description", "Telegram API request failed."))
        return body.get("result")

    def get_updates(self, offset):
        return self._request("getUpdates", {"offset": offset, "timeout": 25, "allowed_updates": ["message", "callback_query"]}, timeout=35)

    def send_message(self, chat_id, text, *, reply_markup=None):
        payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return self._request("sendMessage", payload)

    def answer_callback(self, callback_id, text=""):
        return self._request("answerCallbackQuery", {"callback_query_id": callback_id, "text": text})


def _allowed(user_id) -> bool:
    return bool(settings.TELEGRAM_ALLOWED_USER_IDS) and user_id in settings.TELEGRAM_ALLOWED_USER_IDS


def _extract_video_url(text: str) -> str | None:
    for candidate in re.findall(r"https?://[^\s<>]+", text or ""):
        candidate = candidate.rstrip(".,!?;:)")
        try:
            target = normalize_youtube_url(candidate)
        except YouTubeValidationError:
            continue
        if target.video_id:
            return target.url
    return None


def _category_keyboard(submission_id):
    categories = Category.objects.filter(is_active=True).order_by("display_order", "name")
    return {
        "inline_keyboard": [
            [{"text": category.name, "callback_data": f"tgcat:{submission_id}:{category.pk}"}]
            for category in categories
        ]
    }


def _handle_message(api: TelegramAPI, message: dict) -> None:
    chat_id = message["chat"]["id"]
    user_id = message.get("from", {}).get("id")
    if not _allowed(user_id):
        api.send_message(chat_id, "Maaf, Anda tidak diizinkan menggunakan bot ini.")
        return
    text = message.get("text", "")
    if text.startswith("/start") or text.startswith("/help"):
        api.send_message(chat_id, "Kirim link video YouTube podcast, lalu pilih kategorinya.")
        return
    video_url = _extract_video_url(text)
    if not video_url:
        api.send_message(chat_id, "Kirim satu link video YouTube yang valid, lalu saya akan meminta kategori.")
        return
    try:
        submission, created = TelegramSubmission.objects.get_or_create(
            chat_id=chat_id,
            message_id=message["message_id"],
            defaults={"user_id": user_id, "video_url": video_url},
        )
    except IntegrityError:
        return
    if not created:
        return
    api.send_message(chat_id, "Pilih kategori untuk podcast ini:", reply_markup=_category_keyboard(submission.pk))


def _handle_callback(api: TelegramAPI, callback: dict) -> None:
    callback_id = callback["id"]
    message = callback.get("message") or {}
    chat_id = message.get("chat", {}).get("id")
    user_id = callback.get("from", {}).get("id")
    if not _allowed(user_id):
        api.answer_callback(callback_id, "Tidak diizinkan.")
        return
    match = re.fullmatch(r"tgcat:(\d+):(\d+)", callback.get("data", ""))
    if not match:
        api.answer_callback(callback_id, "Pilihan tidak valid.")
        return
    submission_id, category_id = map(int, match.groups())
    with transaction.atomic():
        submission = TelegramSubmission.objects.select_for_update().filter(pk=submission_id, chat_id=chat_id, user_id=user_id).first()
        category = Category.objects.filter(pk=category_id, is_active=True).first()
        if not submission or not category:
            api.answer_callback(callback_id, "Pilihan tidak tersedia.")
            return
        if submission.state != TelegramSubmission.State.WAITING_CATEGORY:
            api.answer_callback(callback_id, "Link ini sudah diproses.")
            return
        try:
            episode = ingest_url(submission.video_url, category=category)
        except Exception as exc:
            submission.state = TelegramSubmission.State.FAILED
            submission.error = str(exc)[:500]
            submission.save(update_fields=["state", "error", "updated_at"])
            api.answer_callback(callback_id, "Link tidak dapat diproses.")
            api.send_message(chat_id, "Link tidak dapat dimasukkan. Periksa apakah video YouTube dapat diakses.")
            return
        submission.category = category
        submission.episode = episode
        submission.state = TelegramSubmission.State.QUEUED
        submission.save(update_fields=["category", "episode", "state", "updated_at"])
        transaction.on_commit(lambda: enqueue_episode.delay(episode.pk))
    api.answer_callback(callback_id, "Masuk antrean.")
    api.send_message(chat_id, f"Siap. Podcast masuk kategori {category.name} dan dijadwalkan untuk diproses.")


def handle_update(api: TelegramAPI, update: dict) -> None:
    if "message" in update:
        _handle_message(api, update["message"])
    elif "callback_query" in update:
        _handle_callback(api, update["callback_query"])
