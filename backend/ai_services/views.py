"""AI prediction APIs (also used by the frontend live previews)."""

from __future__ import annotations

import logging

from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from ai_services.classifier import CategoryClassifierService
from ai_services.duplicates import DuplicateService
from ai_services.embeddings import EmbeddingService
from ai_services.models import ModelArtifactRecord
from ai_services.priority import PriorityService
from ai_services.routing import DepartmentRouterService
from ai_services.serializers import (
    ClassifyRequestSerializer,
    DuplicateRequestSerializer,
    PriorityRequestSerializer,
    RouteRequestSerializer,
    TextInputSerializer,
)
from ai_services.summarizer import SummarizerService
from complaints.models import Complaint
from core.constants import ComplaintCategory, Role
from core.responses import error, ok

logger = logging.getLogger("civicmind.ai")


class _AIServiceView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "ai"

    def handle_ai_error(self, exc: Exception):
        logger.exception("AI endpoint failed")
        return error(
            f"AI service unavailable: {exc}",
            code="ai_unavailable",
            status_code=503,
        )


class ClassifyView(_AIServiceView):
    def post(self, request):
        serializer = ClassifyRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = CategoryClassifierService.instance().predict(
                serializer.validated_data["title"], serializer.validated_data["description"]
            )
        except Exception as exc:  # noqa: BLE001
            return self.handle_ai_error(exc)
        return ok(result)


class SummarizeView(_AIServiceView):
    def post(self, request):
        serializer = TextInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = SummarizerService.summarize(
            serializer.validated_data["title"], serializer.validated_data["description"]
        )
        result["quality"] = SummarizerService.estimate_quality(
            serializer.validated_data["description"], result["summary"]
        )
        return ok(result)


class RouteView(_AIServiceView):
    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        title = serializer.validated_data["title"]
        description = serializer.validated_data["description"]
        category = serializer.validated_data.get("category") or ""
        confidence = 1.0 if category else 0.0
        probabilities = {category: 1.0} if category else {}
        if not category:
            try:
                classification = CategoryClassifierService.instance().predict(title, description)
                category = classification["category"]
                confidence = classification["confidence"]
                probabilities = classification["probabilities"]
            except Exception as exc:  # noqa: BLE001
                return self.handle_ai_error(exc)
        try:
            result = DepartmentRouterService.instance().recommend(
                title,
                description,
                category=category,
                category_confidence=confidence,
                category_probabilities=probabilities,
            )
        except Exception as exc:  # noqa: BLE001
            return self.handle_ai_error(exc)
        return ok({"category": category, **result})


class PriorityView(_AIServiceView):
    def post(self, request):
        serializer = PriorityRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        title = serializer.validated_data["title"]
        description = serializer.validated_data["description"]
        category = serializer.validated_data.get("category") or ""
        if not category:
            try:
                category = CategoryClassifierService.instance().predict(title, description)["category"]
            except Exception as exc:  # noqa: BLE001
                return self.handle_ai_error(exc)
        try:
            result = PriorityService.instance().predict(title, description, category)
        except Exception as exc:  # noqa: BLE001
            return self.handle_ai_error(exc)
        return ok({"category": category, **result})


class DuplicatesView(_AIServiceView):
    def post(self, request):
        serializer = DuplicateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        service = DuplicateService()

        complaint = None
        if data.get("complaint"):
            complaint = Complaint.objects.filter(pk=data["complaint"]).first()
            if complaint is None:
                return error("Complaint not found.", code="not_found", status_code=404)
            if request.user.role == Role.CITIZEN and complaint.citizen_id != request.user.id:
                return error("You can only check your own complaints.", code="permission_denied", status_code=403)
            try:
                service.index(complaint)
            except Exception as exc:  # noqa: BLE001
                return self.handle_ai_error(exc)
        else:
            from ai_services.text import build_document

            embedding_service = EmbeddingService.instance()
            if not embedding_service.ready:
                return self.handle_ai_error(
                    RuntimeError("Embedding model is not trained. Run: python manage.py train_ai_models")
                )
            from ai_services.models import ComplaintEmbedding
            from ai_services.vector_store import VectorStore

            vector = embedding_service.embed_one(build_document(data["title"], data["description"]))
            neighbours = VectorStore().nearest(vector, limit=data["limit"])
            pool = {item.pk: item for item in Complaint.objects.filter(pk__in=[pk for pk, _ in neighbours])}
            results = []
            for candidate_id, similarity in neighbours:
                candidate = pool.get(candidate_id)
                if candidate is None:
                    continue
                results.append(
                    {
                        "complaint_id": candidate.complaint_id,
                        "pk": candidate.pk,
                        "title": candidate.title,
                        "category": candidate.category,
                        "status": candidate.status,
                        "similarity": round(float(similarity), 4),
                        "category_match": candidate.category
                        == (data.get("category") or ComplaintCategory.OTHER_CIVIC),
                        "combined_score": round(float(similarity), 4),
                    }
                )
            return ok({"candidates": results, "threshold": __import__("django.conf", fromlist=["settings"]).settings.AI_DUPLICATE_SIMILARITY_THRESHOLD})

        candidates = service.candidates(complaint, limit=data["limit"])
        return ok(
            {
                "complaint_id": complaint.complaint_id,
                "candidates": candidates,
                "threshold": __import__("django.conf", fromlist=["settings"]).settings.AI_DUPLICATE_SIMILARITY_THRESHOLD,
            }
        )


class ModelMetricsView(_AIServiceView):
    def get(self, request):
        records = {
            record.name: {
                "version": record.version,
                "algorithm": record.algorithm,
                "metrics": record.metrics,
                "train_size": record.training_size,
                "holdout_size": record.holdout_size,
                "trained_at": record.trained_at,
                "notes": record.notes,
            }
            for record in ModelArtifactRecord.objects.all()
        }
        return ok(
            {
                "artifacts": records,
                "runtime": {
                    "category": CategoryClassifierService.instance().metrics(),
                    "department": DepartmentRouterService.instance().metrics(),
                    "priority": PriorityService.instance().metrics(),
                    "embeddings": EmbeddingService.instance().describe(),
                },
            }
        )
