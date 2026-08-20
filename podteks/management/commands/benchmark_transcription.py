import json
import time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Benchmark a selected faster-whisper model against a local audio file."

    def add_arguments(self, parser):
        parser.add_argument("audio", type=Path)
        parser.add_argument("--model", action="append", dest="models")

    def handle(self, *args, **options):
        audio = options["audio"]
        if not audio.is_file():
            raise CommandError(f"Audio file not found: {audio}")
        from faster_whisper import WhisperModel

        rows = []
        for model_name in options["models"] or [settings.WHISPER_MODEL]:
            started = time.monotonic()
            model = WhisperModel(model_name, device="cpu", compute_type="int8", download_root="/app/var/models")
            segments, info = model.transcribe(str(audio), vad_filter=True, beam_size=settings.WHISPER_BEAM_SIZE, condition_on_previous_text=False)
            segment_count = sum(1 for _ in segments)
            rows.append({"model": model_name, "elapsed_seconds": round(time.monotonic() - started, 3), "language": info.language, "segments": segment_count, "compute_type": "int8", "device": "cpu"})
        self.stdout.write(json.dumps(rows, ensure_ascii=False, indent=2))
