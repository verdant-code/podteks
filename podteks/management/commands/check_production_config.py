from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Validate the minimum production configuration without printing secrets."

    def add_arguments(self, parser):
        parser.add_argument("--allow-missing-summary", action="store_true")

    def handle(self, *args, **options):
        errors = []
        if settings.DEBUG:
            errors.append("DJANGO_DEBUG must be false")
        if len(settings.SECRET_KEY) < 50 or settings.SECRET_KEY == "unsafe-development-key":
            errors.append("DJANGO_SECRET_KEY must be a long random value")
        if not settings.ALLOWED_HOSTS or "*" in settings.ALLOWED_HOSTS:
            errors.append("DJANGO_ALLOWED_HOSTS must be explicit")
        if not settings.PUBLIC_SITE_URL.startswith("https://"):
            errors.append("PODTEKS_SITE_URL must use https in production")
        if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
            errors.append("DATABASE_URL must use PostgreSQL in production")
        if settings.SUMMARY_PROVIDER not in {"", "none", "disabled"} and not settings.SUMMARY_ENDPOINT:
            errors.append("SUMMARY_ENDPOINT is required for the selected provider")
        if settings.BUFFER_ENABLED and not settings.BUFFER_API_KEY:
            errors.append("BUFFER_API_KEY is required when BUFFER_ENABLED=true")
        if not options["allow_missing_summary"] and settings.SUMMARY_PROVIDER in {"", "none", "disabled"}:
            self.stdout.write(self.style.WARNING("Summary provider is not configured; episodes will remain non-publishable."))
        if errors:
            raise CommandError("; ".join(errors))
        self.stdout.write(self.style.SUCCESS("Production configuration is valid."))
