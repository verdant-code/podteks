import logging
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from podteks.models import TelegramBotCursor
from podteks.services.telegram import TelegramAPI, TelegramError, handle_update

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Run the private Telegram intake bot using long polling."

    def handle(self, *args, **options):
        if not settings.TELEGRAM_BOT_ENABLED:
            raise CommandError("Set TELEGRAM_BOT_ENABLED=true before starting the Telegram bot.")
        if not settings.TELEGRAM_BOT_TOKEN:
            raise CommandError("TELEGRAM_BOT_TOKEN is required.")
        if not settings.TELEGRAM_ALLOWED_USER_IDS:
            raise CommandError("TELEGRAM_ALLOWED_USER_IDS must contain at least one numeric Telegram user ID.")
        api = TelegramAPI()
        cursor, _ = TelegramBotCursor.objects.get_or_create(pk=1)
        self.stdout.write(self.style.SUCCESS("Telegram intake bot started."))
        while True:
            try:
                updates = api.get_updates(cursor.last_update_id + 1)
                for update in updates:
                    update_id = update["update_id"]
                    try:
                        handle_update(api, update)
                    except Exception:
                        logger.exception("Telegram update failed: id=%s", update_id)
                    cursor.last_update_id = update_id
                    cursor.save(update_fields=["last_update_id", "updated_at"])
            except TelegramError as exc:
                logger.warning("Telegram polling failed: %s", exc)
                time.sleep(10)
