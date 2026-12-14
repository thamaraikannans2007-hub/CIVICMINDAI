"""Create the pgvector extension, vector table and ANN index (PostgreSQL only)."""

from __future__ import annotations

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ai_services.vector_store import ensure_pgvector_schema


class Command(BaseCommand):
    help = "Enable pgvector and create the complaint_vectors table + ivfflat index."

    def handle(self, *args, **options):
        if not settings.PGVECTOR_ENABLED:
            raise CommandError(
                "pgvector requires PostgreSQL. Set DB_ENGINE=postgres and the DB_* variables first."
            )
        ensure_pgvector_schema()
        self.stdout.write(self.style.SUCCESS("pgvector schema is ready."))
