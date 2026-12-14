"""Backfill embeddings for complaints created before the model was trained."""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from ai_services.duplicates import DuplicateService
from ai_services.embeddings import EmbeddingService


class Command(BaseCommand):
    help = "Generate embeddings (and duplicate suggestions) for existing complaints."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=None)
        parser.add_argument(
            "--detect-duplicates", action="store_true", help="Also create duplicate suggestions."
        )

    def handle(self, *args, **options):
        service = EmbeddingService.instance()
        if not service.ready:
            raise CommandError("The embedding model is not trained. Run: python manage.py train_ai_models")
        duplicates = DuplicateService()
        count = duplicates.backfill(limit=options["limit"])
        self.stdout.write(self.style.SUCCESS(f"Indexed {count} complaint(s) with {service.backend}."))

        if options["detect_duplicates"]:
            from complaints.models import Complaint

            total = 0
            for complaint in Complaint.objects.filter(embedding__isnull=False):
                total += len(duplicates.detect_and_store(complaint))
            self.stdout.write(self.style.SUCCESS(f"Stored {total} duplicate suggestion(s)."))
