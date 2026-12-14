"""Vector store: pgvector when PostgreSQL is available, in-process cosine otherwise."""

from __future__ import annotations

import hashlib
import logging

import numpy as np
from django.conf import settings
from django.db import connection

from ai_services.embeddings import EmbeddingService
from ai_services.models import ComplaintEmbedding

logger = logging.getLogger("civicmind.ai")

PGVECTOR_TABLE = "complaint_vectors"


def _text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class VectorStore:
    """Stores one vector per complaint and answers nearest-neighbour queries."""

    def __init__(self):
        self.service = EmbeddingService.instance()

    # ---- write path ------------------------------------------------------- #
    def index_complaint(self, complaint, text: str) -> ComplaintEmbedding:
        vector = self.service.embed_one(text)
        embedding, _ = ComplaintEmbedding.objects.update_or_create(
            complaint=complaint,
            defaults={
                "vector": vector,
                "dim": len(vector),
                "backend": self.service.backend,
                "text_hash": _text_hash(text),
            },
        )
        if settings.PGVECTOR_ENABLED:
            self._upsert_pgvector(complaint.pk, vector)
        return embedding

    def _upsert_pgvector(self, complaint_id: int, vector: list[float]) -> None:
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    INSERT INTO {PGVECTOR_TABLE} (complaint_id, embedding)
                    VALUES (%s, %s::vector)
                    ON CONFLICT (complaint_id)
                    DO UPDATE SET embedding = EXCLUDED.embedding
                    """,
                    [complaint_id, _vector_literal(vector)],
                )
        except Exception:  # noqa: BLE001 - pgvector setup is optional at runtime
            logger.warning("pgvector upsert failed; falling back to JSON embeddings", exc_info=True)

    # ---- read path -------------------------------------------------------- #
    def nearest(self, vector: list[float], *, exclude_id=None, limit: int = 10) -> list[tuple[int, float]]:
        """Return [(complaint_id, cosine_similarity)] ordered by similarity desc."""
        if settings.PGVECTOR_ENABLED:
            rows = self._nearest_pgvector(vector, exclude_id=exclude_id, limit=limit)
            if rows:
                return rows
        return self._nearest_python(vector, exclude_id=exclude_id, limit=limit)

    def _nearest_pgvector(self, vector, *, exclude_id, limit) -> list[tuple[int, float]]:
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT complaint_id, 1 - (embedding <=> %s::vector) AS similarity
                    FROM {PGVECTOR_TABLE}
                    WHERE (%s IS NULL OR complaint_id <> %s)
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s
                    """,
                    [_vector_literal(vector), exclude_id, exclude_id, _vector_literal(vector), limit],
                )
                return [(int(row[0]), float(row[1])) for row in cursor.fetchall()]
        except Exception:  # noqa: BLE001
            logger.warning("pgvector search failed; using in-process cosine", exc_info=True)
            return []

    def _nearest_python(self, vector, *, exclude_id, limit) -> list[tuple[int, float]]:
        query = ComplaintEmbedding.objects.all().only("complaint_id", "vector")
        if exclude_id:
            query = query.exclude(complaint_id=exclude_id)
        query_vector = np.asarray(vector, dtype=np.float32)
        query_norm = float(np.linalg.norm(query_vector)) or 1.0
        scored: list[tuple[int, float]] = []
        for row in query.iterator(chunk_size=500):
            candidate = np.asarray(row.vector, dtype=np.float32)
            if candidate.size != query_vector.size:
                continue
            denominator = (float(np.linalg.norm(candidate)) or 1.0) * query_norm
            scored.append((row.complaint_id, float(np.dot(candidate, query_vector) / denominator)))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:limit]


def _vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{value:.6f}" for value in vector) + "]"


def ensure_pgvector_schema() -> bool:
    """Create the extension, the vector table and the ANN index (PostgreSQL only)."""
    if not settings.PGVECTOR_ENABLED:
        return False
    dim = settings.AI_EMBEDDING_DIM
    with connection.cursor() as cursor:
        cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
        cursor.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {PGVECTOR_TABLE} (
                complaint_id integer PRIMARY KEY,
                embedding vector({dim}) NOT NULL
            )
            """
        )
        cursor.execute(
            f"""
            CREATE INDEX IF NOT EXISTS {PGVECTOR_TABLE}_embedding_idx
            ON {PGVECTOR_TABLE} USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)
            """
        )
    logger.info("pgvector schema ready (dim=%s)", dim)
    return True
