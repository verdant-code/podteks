from django.core.management.base import BaseCommand

from podteks.services.transcription import get_model


class Command(BaseCommand):
    help = "Load the configured faster-whisper model once as a deployment health check."

    def handle(self, *args, **options):
        get_model()
        self.stdout.write(self.style.SUCCESS("Transcription model loaded successfully."))
