"""Orchestration of all AI steps for a complaint."""

from __future__ import annotations

import logging
import time

from django.db import transaction
from django.utils import timezone

from ai_services.classifier import CategoryClassifierService
from ai_services.duplicates import DuplicateService
from ai_services.models import AIPrediction
from ai_services.priority import PriorityService
from ai_services.routing import DepartmentRouterService
from ai_services.summarizer import SummarizerService
from assignments.models import RoutingHistory
from audit_logs.services import record_audit
from complaints import services as complaint_services
from core.constants import ComplaintStatus, NotificationType
from departments.models import Department
from notifications import services as notification_service

logger = logging.getLogger("civicmind.ai")


class ComplaintAIService:
    """Runs classification, summarisation, routing, priority, duplicates, in order."""

    @classmethod
    def process(cls, complaint, *, request=None) -> dict:
        started = time.perf_counter()
        results: dict = {"complaint_id": complaint.complaint_id}

        try:
            classification = CategoryClassifierService.instance().predict(
                complaint.title, complaint.description
            )
        except Exception as exc:  # noqa: BLE001 - model may not be trained yet
            logger.exception("Classification failed for %s", complaint.complaint_id)
            complaint.ai_error = f"classification: {exc}"
            complaint.save(update_fields=["ai_error", "updated_at"])
            cls._mark_needs_manual_routing(complaint, exc)
            return {"complaint_id": complaint.complaint_id, "error": str(exc), "partial": True}

        summary = SummarizerService.summarize(complaint.title, complaint.description)

        try:
            routing = DepartmentRouterService.instance().recommend(
                complaint.title,
                complaint.description,
                category=classification["category"],
                category_confidence=classification["confidence"],
                category_probabilities=classification["probabilities"],
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Routing failed for %s", complaint.complaint_id)
            routing = {
                "recommended_department": "MUNICIPAL_CORPORATION",
                "confidence": 0.0,
                "fallback": True,
                "fallback_reason": f"Router unavailable: {exc}",
                "ranking": [],
                "signals": {},
                "model_version": "unavailable",
            }

        try:
            priority = PriorityService.instance().predict(
                complaint.title, complaint.description, classification["category"]
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Priority prediction failed for %s", complaint.complaint_id)
            priority = {
                "priority": complaint.priority,
                "confidence": None,
                "probabilities": {},
                "explanation": {},
                "signals": {},
                "model_version": "unavailable",
                "error": str(exc),
            }

        results.update(
            {"classification": classification, "summary": summary, "routing": routing, "priority": priority}
        )

        with transaction.atomic():
            if not classification["unknown"]:
                complaint.category = classification["category"]
                complaint.category_source = "AI"
            complaint.ai_category = classification["category"]
            complaint.ai_category_confidence = classification["confidence"]
            complaint.ai_summary = summary["summary"]
            complaint.ai_priority = priority["priority"]
            complaint.ai_priority_confidence = priority["confidence"]
            complaint.ai_priority_explanation = {
                "explanation": priority.get("explanation", {}),
                "probabilities": priority.get("probabilities", {}),
                "signals": priority.get("signals", {}),
                "model_version": priority.get("model_version", ""),
            }
            complaint.priority = priority["priority"]
            complaint.ai_processed_at = timezone.now()
            complaint.ai_model_versions = {
                "category": classification["model_version"],
                "department": routing.get("model_version", ""),
                "priority": priority.get("model_version", ""),
                "summary": summary["method"],
                "embedding": __import__("ai_services.embeddings", fromlist=["EmbeddingService"])
                .EmbeddingService.instance()
                .backend,
            }
            complaint.ai_error = ""
            complaint.recommended_department = Department.resolve(routing["recommended_department"])
            complaint.routing_confidence = routing["confidence"]
            complaint.routing_source = "AI_ROUTING"
            complaint.save()

            elapsed = int((time.perf_counter() - started) * 1000)
            AIPrediction.objects.create(
                complaint=complaint,
                kind=AIPrediction.Kind.CLASSIFICATION,
                label=classification["category"],
                confidence=classification["confidence"],
                payload=classification,
                model_version=classification["model_version"],
                duration_ms=elapsed,
            )
            AIPrediction.objects.create(
                complaint=complaint,
                kind=AIPrediction.Kind.SUMMARY,
                label=summary["method"],
                confidence=None,
                payload=summary,
                model_version=summary["method"],
                duration_ms=0,
            )
            AIPrediction.objects.create(
                complaint=complaint,
                kind=AIPrediction.Kind.ROUTING,
                label=routing["recommended_department"],
                confidence=routing["confidence"],
                payload=routing,
                model_version=routing.get("model_version", ""),
                duration_ms=0,
            )
            AIPrediction.objects.create(
                complaint=complaint,
                kind=AIPrediction.Kind.PRIORITY,
                label=priority["priority"],
                confidence=priority.get("confidence"),
                payload=priority,
                model_version=priority.get("model_version", ""),
                duration_ms=0,
            )
            RoutingHistory.objects.create(
                complaint=complaint,
                recommended_code=routing["recommended_department"],
                confidence=routing["confidence"],
                applied=True,
                model_version=routing.get("model_version", ""),
                signals=routing.get("signals", {}),
                note=routing.get("fallback_reason", ""),
            )

            if complaint.status == ComplaintStatus.SUBMITTED:
                complaint_services.transition(
                    complaint,
                    ComplaintStatus.AI_PROCESSED,
                    actor=None,
                    note="AI classification, summary, routing and priority completed.",
                    notify=False,
                    request=request,
                )
            department = complaint.recommended_department
            complaint_services.assign_department(
                complaint,
                department,
                actor=None,
                source="AI_ROUTING",
                confidence=routing["confidence"],
                reason=routing.get("fallback_reason") or "AI department routing",
                request=request,
            )

        # ---- semantic duplicate detection (own transaction, can be slow) ---- #
        try:
            duplicate_service = DuplicateService()
            duplicate_service.index(complaint)
            suggestions = duplicate_service.detect_and_store(complaint)
            results["duplicates"] = [
                {
                    "complaint_id": suggestion.candidate.complaint_id,
                    "similarity": suggestion.similarity,
                    "combined_score": suggestion.combined_score,
                }
                for suggestion in suggestions
            ]
            AIPrediction.objects.create(
                complaint=complaint,
                kind=AIPrediction.Kind.DUPLICATE,
                label=f"{len(suggestions)} candidate(s)",
                confidence=suggestions[0].combined_score if suggestions else 0.0,
                payload={"candidates": results["duplicates"]},
                model_version="embedding-cosine-v1",
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Duplicate detection failed for %s", complaint.complaint_id)
            results["duplicates_error"] = str(exc)

        record_audit(
            request,
            "AI_PROCESSED",
            user=getattr(request, "user", None),
            entity_type="Complaint",
            entity_id=complaint.complaint_id,
            metadata={
                "category": classification["category"],
                "category_confidence": classification["confidence"],
                "priority": priority["priority"],
                "department": routing["recommended_department"],
            },
        )

        if complaint.priority in ("CRITICAL", "HIGH"):
            notification_service.notify_citizen(
                complaint,
                NotificationType.COMPLAINT_SUBMITTED,
                f"{complaint.complaint_id} is marked {complaint.get_priority_display()} priority",
                "Your complaint has been prioritised for quick action based on the reported risk.",
            )
            if complaint.department:
                notification_service.notify_department(
                    complaint.department,
                    NotificationType.CRITICAL_COMPLAINT,
                    f"{complaint.get_priority_display()} priority: {complaint.complaint_id}",
                    complaint.title,
                    complaint=complaint,
                )
            notification_service.notify_super_admins(
                NotificationType.CRITICAL_COMPLAINT,
                f"{complaint.get_priority_display()} priority complaint {complaint.complaint_id}",
                complaint.title,
                complaint=complaint,
            )

        results["duration_ms"] = int((time.perf_counter() - started) * 1000)
        logger.info(
            "AI processed %s in %sms category=%s priority=%s dept=%s",
            complaint.complaint_id,
            results["duration_ms"],
            classification["category"],
            priority["priority"],
            routing["recommended_department"],
        )
        return results

    @classmethod
    def _mark_needs_manual_routing(cls, complaint, exc) -> None:
        """Never fake an AI result: leave a clear manual-routing signal instead."""
        try:
            if complaint.status == ComplaintStatus.SUBMITTED:
                complaint_services.transition(
                    complaint,
                    ComplaintStatus.AI_PROCESSED,
                    actor=None,
                    note=f"AI processing unavailable ({exc}); manual routing required.",
                    notify=False,
                )
            notification_service.notify_super_admins(
                NotificationType.STATUS_CHANGED,
                f"Manual routing required: {complaint.complaint_id}",
                f"AI services could not process this complaint: {exc}",
                complaint=complaint,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Could not flag %s for manual routing", complaint.complaint_id)
