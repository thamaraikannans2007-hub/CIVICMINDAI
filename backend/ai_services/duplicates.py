"""Semantic duplicate detection.

Pipeline: embed the complaint -> nearest neighbours from the vector store
(pgvector on PostgreSQL, in-process cosine otherwise) -> combine text similarity
with category agreement and geographic proximity -> persist reviewable
suggestions. Citizen submissions are never merged or deleted.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.utils import timezone

from ai_services.models import DuplicateSuggestion
from ai_services.vector_store import VectorStore
from core.constants import ComplaintStatus
from core.utils import haversine_m

logger = logging.getLogger("civicmind.ai")

#: Documented scoring weights for the candidate score (similarity dominates).
TEXT_WEIGHT = 0.70
CATEGORY_WEIGHT = 0.20
GEO_WEIGHT = 0.10
MAX_GEO_RADIUS_M = None  # filled from settings at call time


def _geo_score(complaint, candidate) -> tuple[float | None, float | None]:
    if None in (complaint.latitude, complaint.longitude, candidate.latitude, candidate.longitude):
        return None, None
    distance = haversine_m(
        complaint.latitude, complaint.longitude, candidate.latitude, candidate.longitude
    )
    radius = settings.AI_DUPLICATE_GEO_RADIUS_M
    if distance <= radius:
        return 1.0 - (distance / radius), distance
    if distance <= radius * 3:
        return max(0.0, 0.5 - (distance - radius) / (radius * 4)), distance
    return 0.0, distance


class DuplicateService:
    def __init__(self):
        self.store = VectorStore()

    def index(self, complaint) -> None:
        """Create/refresh the complaint embedding."""
        from ai_services.text import build_document

        text = build_document(complaint.title, complaint.description)
        self.store.index_complaint(complaint, text)

    def candidates(self, complaint, *, limit: int = 8) -> list[dict]:
        from ai_services.models import ComplaintEmbedding

        embedding = ComplaintEmbedding.objects.filter(complaint=complaint).first()
        if embedding is None:
            self.index(complaint)
            embedding = ComplaintEmbedding.objects.filter(complaint=complaint).first()
        if embedding is None:
            return []

        neighbours = self.store.nearest(embedding.vector, exclude_id=complaint.pk, limit=limit * 3)
        from complaints.models import Complaint

        pool = {
            item.pk: item
            for item in Complaint.objects.filter(pk__in=[pk for pk, _ in neighbours]).exclude(
                status=ComplaintStatus.REJECTED
            )
        }

        results = []
        for candidate_id, similarity in neighbours:
            candidate = pool.get(candidate_id)
            if candidate is None:
                continue
            category_match = candidate.category == complaint.category
            geo_score, distance = _geo_score(complaint, candidate)
            score = TEXT_WEIGHT * similarity + CATEGORY_WEIGHT * (1.0 if category_match else 0.0)
            if geo_score is not None:
                score += GEO_WEIGHT * geo_score
            else:
                # No coordinates: redistribute the geo weight onto text similarity.
                score = (TEXT_WEIGHT + GEO_WEIGHT) * similarity + CATEGORY_WEIGHT * (
                    1.0 if category_match else 0.0
                )
            results.append(
                {
                    "complaint_id": candidate.complaint_id,
                    "pk": candidate.pk,
                    "title": candidate.title,
                    "category": candidate.category,
                    "status": candidate.status,
                    "similarity": round(float(similarity), 4),
                    "category_match": category_match,
                    "distance_m": None if distance is None else round(distance, 1),
                    "combined_score": round(float(score), 4),
                    "created_at": candidate.created_at.isoformat(),
                }
            )
        results.sort(key=lambda item: item["combined_score"], reverse=True)
        return results[:limit]

    def detect_and_store(self, complaint, *, threshold: float | None = None) -> list[DuplicateSuggestion]:
        threshold = settings.AI_DUPLICATE_SIMILARITY_THRESHOLD if threshold is None else threshold
        suggestions = []
        for item in self.candidates(complaint):
            if item["combined_score"] < threshold:
                continue
            suggestion, created = DuplicateSuggestion.objects.update_or_create(
                complaint=complaint,
                candidate_id=item["pk"],
                defaults={
                    "similarity": item["similarity"],
                    "category_match": item["category_match"],
                    "distance_m": item["distance_m"],
                    "combined_score": item["combined_score"],
                },
            )
            suggestions.append(suggestion)
            if created:
                logger.info(
                    "Duplicate candidate %s ~ %s score=%.2f",
                    complaint.complaint_id,
                    item["complaint_id"],
                    item["combined_score"],
                )
        return suggestions

    def review(self, suggestion: DuplicateSuggestion, *, status: str, reviewer, note: str = ""):
        suggestion.status = status
        suggestion.reviewed_by = reviewer
        suggestion.reviewed_at = timezone.now()
        suggestion.note = note[:255]
        suggestion.save(update_fields=["status", "reviewed_by", "reviewed_at", "note", "updated_at"])
        if status == DuplicateSuggestion.Status.CONFIRMED:
            complaint = suggestion.complaint
            complaint.duplicate_of_id = suggestion.candidate_id
            complaint.duplicate_similarity = suggestion.similarity
            complaint.save(update_fields=["duplicate_of", "duplicate_similarity", "updated_at"])
        return suggestion

    def backfill(self, *, limit: int | None = None) -> int:
        """Index every complaint that has no embedding yet (management command)."""
        from complaints.models import Complaint
        from ai_services.models import ComplaintEmbedding

        indexed = ComplaintEmbedding.objects.values_list("complaint_id", flat=True)
        queryset = Complaint.objects.exclude(pk__in=indexed).order_by("created_at")
        if limit:
            queryset = queryset[:limit]
        count = 0
        for complaint in queryset.iterator():
            self.index(complaint)
            count += 1
        return count
