from django.core.management.base import BaseCommand, CommandError

from podteks.services.ingestion import ingest_url
from podteks.tasks import enqueue_episode


class Command(BaseCommand):
    help = "Ingest one explicitly user-approved public YouTube video and optionally queue it."

    def add_arguments(self, parser):
        parser.add_argument("url")
        parser.add_argument("--category", required=True, help="Category slug")
        parser.add_argument("--enqueue", action="store_true")

    def handle(self, *args, **options):
        from podteks.models import Category

        category = Category.objects.filter(slug=options["category"], is_active=True).first()
        if not category:
            raise CommandError("Active category not found")
        episode = ingest_url(options["url"], category=category)
        self.stdout.write(self.style.SUCCESS(f"Episode {episode.pk} ingested in state {episode.processing_state}."))
        if options["enqueue"]:
            enqueue_episode.delay(episode.pk)
            self.stdout.write(self.style.SUCCESS("Episode queued."))
