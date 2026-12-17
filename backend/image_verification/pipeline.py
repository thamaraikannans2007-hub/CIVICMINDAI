"""Before/after verification pipeline: measure, calibrate, explain, persist."""

from __future__ import annotations

import logging

from django.conf import settings
from django.db import transaction

from audit_logs.services import record_audit
from core.constants import ComplaintCategory, NotificationType, VerificationStatus
from core.storage import open_evidence_file
from core.supabase_storage import EvidenceNotFound, EvidenceStorageError
from image_verification.calibration import VerificationCalibrator
from image_verification.models import ResolutionEvidence, VerificationRun
from image_verification.vision import compare, load_image
from notifications import services as notification_service

logger = logging.getLogger("civicmind.vision")

#: Probability bands. Documented policy, applied to a *calibrated* probability.
VERIFIED_BAND = 0.93
LIKELY_BAND = 0.62
NOT_RESOLVED_BAND = 0.22
MIN_MEANINGFUL_CHANGE = 0.008
VISUAL_MODEL_VERSION = "cv-visual-v3"
BLOCKING_FLAGS = {
    "too_dark",
    "overexposed",
    "blurry",
    "low_scene_overlap",
    "identical_images",
    "no_defect_detected_before",
    "different_scene",
}

ISSUE_LABELS = {
    ComplaintCategory.GARBAGE_MANAGEMENT: ("garbage accumulation", "clean ground surface"),
    ComplaintCategory.ILLEGAL_DUMPING: ("illegally dumped waste", "cleared ground"),
    ComplaintCategory.PUBLIC_SANITATION: ("unhygienic waste build-up", "cleaned surface"),
    ComplaintCategory.ROAD_AND_POTHOLE: ("pothole / broken road surface", "intact road surface"),
    ComplaintCategory.DRAINAGE_AND_SEWAGE: ("blocked or overflowing drain", "cleared drain"),
    ComplaintCategory.STREETLIGHT: ("damaged or non-functional streetlight", "repaired streetlight"),
    ComplaintCategory.WATER_SUPPLY: ("visible water leakage / standing water", "dry, repaired surface"),
    ComplaintCategory.PUBLIC_PROPERTY_DAMAGE: ("damaged public property", "repaired public property"),
    ComplaintCategory.ELECTRICITY_INFRASTRUCTURE: ("damaged electrical infrastructure", "repaired infrastructure"),
    ComplaintCategory.OTHER_CIVIC: ("reported civic issue", "improved scene"),
}


class VerificationService:
    """Runs the AI comparison for one complaint and stores the result."""

    @classmethod
    def verify(cls, complaint, *, evidence: ResolutionEvidence | None = None, request=None) -> VerificationRun:
        before_image, before = cls._load_first_available_image(
            complaint.images.filter(kind="CITIZEN").order_by("created_at"),
            missing_message=(
                "The citizen's before photograph is unavailable. Restore it from evidence storage "
                "or add a new citizen photograph before verification."
            ),
        )
        after_images = (
            complaint.images.filter(kind="RESOLUTION").order_by("-created_at")
            if evidence is None
            else evidence.images.order_by("-created_at")
        )
        after_image, after = cls._load_first_available_image(
            after_images,
            missing_message=(
                "Resolution photographs are unavailable. Restore them from evidence storage "
                "or upload the resolution evidence again before verification."
            ),
        )
        metrics = compare(before, after, category=complaint.category)

        calibrator = VerificationCalibrator.instance()
        if calibrator.ready:
            model_probability = calibrator.probability(metrics.feature_vector())
            probability = cls._combine_visual_evidence(metrics, model_probability)
            model_version = f"{VISUAL_MODEL_VERSION}+{calibrator.metadata.get('version', 'logreg')}"
            calibrated = True
        else:
            # Keep CV verification available on a fresh deploy before the
            # optional logistic calibrator has been trained.
            probability = cls._combine_visual_evidence(metrics, prior=0.5)
            model_version = VISUAL_MODEL_VERSION
            calibrated = False

        blocking = sorted(set(metrics.quality_flags) & BLOCKING_FLAGS)
        status, requires_review, rationale = cls._decide(metrics, probability, blocking)

        issue_before_label, issue_after_label = ISSUE_LABELS.get(
            complaint.category, ISSUE_LABELS[ComplaintCategory.OTHER_CIVIC]
        )
        clutter_reduction = metrics.clutter_before - metrics.clutter_after
        issue_before = cls._describe_issue(
            issue_before_label, metrics.clutter_before, metrics.edge_density_before
        )
        issue_after = cls._describe_issue(
            issue_after_label, metrics.clutter_after, metrics.edge_density_after, after=True
        )
        visual_comparison = cls._describe_change(metrics, clutter_reduction)
        explanation = cls._explain(
            status=status,
            probability=probability,
            metrics=metrics,
            blocking=blocking,
            rationale=rationale,
            model_version=model_version,
        )

        with transaction.atomic():
            run = VerificationRun.objects.create(
                complaint=complaint,
                evidence=evidence,
                before_image=before_image,
                after_image=after_image,
                status=status,
                confidence=round(probability, 4),
                resolution_probability=round(probability, 4),
                issue_before=issue_before,
                issue_after=issue_after,
                visual_comparison=visual_comparison,
                explanation=explanation,
                metrics={**metrics.as_dict(), "calibrated": calibrated},
                quality_flags=metrics.quality_flags,
                requires_human_review=requires_review,
                model_version=model_version,
            )

        record_audit(
            request,
            "AI_VERIFICATION_RUN",
            user=getattr(request, "user", None),
            entity_type="Complaint",
            entity_id=complaint.complaint_id,
            metadata={
                "status": status,
                "confidence": round(probability, 4),
                "flags": metrics.quality_flags,
                "requires_human_review": requires_review,
            },
        )
        notification_service.notify_citizen(
            complaint,
            NotificationType.AI_VERIFICATION_COMPLETED,
            f"AI verification completed for {complaint.complaint_id}",
            f"Verification result: {status.replace('_', ' ').title()}. "
            "The department will review the result before closing the complaint.",
        )
        if complaint.department:
            notification_service.notify_department(
                complaint.department,
                NotificationType.RESOLUTION_APPROVAL_PENDING,
                f"Verification ready for review: {complaint.complaint_id}",
                f"AI result: {status.replace('_', ' ').title()} "
                f"(confidence {probability:.2f}). Officer approval is required.",
                complaint=complaint,
            )
        logger.info(
            "Verification %s status=%s p=%.3f flags=%s",
            complaint.complaint_id,
            status,
            probability,
            metrics.quality_flags,
        )
        return run

    @classmethod
    def _load_first_available_image(cls, images, *, missing_message: str):
        """Load the first readable image, skipping stale files left by old deploys."""
        candidates = list(images)
        for image in candidates:
            try:
                return image, cls._load_stored_image(image.image)
            except ValueError as exc:
                logger.warning("Skipping unavailable evidence image %s: %s", image.pk, exc)
        raise ValueError(missing_message)

    # ---- evidence retrieval ------------------------------------------------ #
    @staticmethod
    def _load_stored_image(image_field):
        """Download a stored photograph on whichever backend is active.

        Evidence lives in a private Supabase bucket in production, so it is read
        through the storage API rather than ``FileField.path`` (which does not
        exist for remote objects).
        """
        try:
            with open_evidence_file(image_field) as handle:
                return load_image(handle, name=image_field.name)
        except EvidenceNotFound as exc:
            raise ValueError(
                "A stored photograph is missing from evidence storage. "
                "Upload the evidence again before running verification."
            ) from exc
        except EvidenceStorageError as exc:
            raise RuntimeError(f"Evidence storage is unavailable: {exc}") from exc
        except OSError as exc:
            # A database row can outlive its file when evidence was stored on
            # Render's ephemeral filesystem before Supabase was configured.
            # Pillow also raises OSError for an image that can no longer be
            # decoded. Surface this as a recoverable evidence problem instead
            # of returning the generic API 500 page.
            raise ValueError(
                "A stored photograph is unavailable or unreadable. "
                "Restore it from evidence storage or upload the photograph again before verification."
            ) from exc

    # ---- policy ----------------------------------------------------------- #
    @staticmethod
    def _combine_visual_evidence(metrics, prior: float) -> float:
        """Blend the learned prior with direct evidence at the reported defect."""
        before_area = metrics.defect_area_before
        after_area = metrics.defect_area_after
        area_reduction = (
            max(0.0, min(1.0, (before_area - after_area) / before_area))
            if before_area > 0.0
            else 0.0
        )
        persistence_score = max(0.0, min(1.0, 1.0 - metrics.defect_persistence))
        local_change_score = max(0.0, min(1.0, metrics.defect_change / 0.16))
        visual_score = 0.50 * persistence_score + 0.35 * area_reduction + 0.15 * local_change_score

        scene_reliability = max(0.0, min(1.0, (metrics.scene_ssim_outside - 0.30) / 0.45))
        overlap_reliability = max(0.0, min(1.0, (metrics.overlap_ratio - 0.45) / 0.45))
        reliability = scene_reliability * overlap_reliability
        visual_probability = 0.5 + (visual_score - 0.5) * reliability
        probability = 0.80 * visual_probability + 0.20 * prior

        # A clear localized repair should not be suppressed by an undersized
        # calibration set. Require stable background, real overlap, and change
        # within the original defect footprint before applying this floor.
        if (
            before_area >= 0.001
            and area_reduction >= 0.65
            and metrics.defect_persistence <= 0.25
            and metrics.defect_change >= 0.035
            and metrics.scene_ssim_outside >= 0.55
            and metrics.overlap_ratio >= 0.60
        ):
            probability = max(probability, VERIFIED_BAND)
        elif (
            before_area >= 0.001
            and area_reduction <= 0.15
            and metrics.defect_persistence >= 0.65
            and metrics.defect_change <= 0.10
            and metrics.scene_ssim_outside >= 0.55
            and metrics.overlap_ratio >= 0.60
        ):
            probability = min(probability, NOT_RESOLVED_BAND)

        return max(0.0, min(1.0, probability))

    @staticmethod
    def _decide(metrics, probability: float, blocking: list[str]) -> tuple[str, bool, str]:
        before_area = metrics.defect_area_before
        relative_reduction = (
            (before_area - metrics.defect_area_after) / before_area if before_area > 0.0 else 0.0
        )
        localized_repair_visible = (
            before_area >= 0.001
            and relative_reduction >= 0.60
            and metrics.defect_persistence <= 0.30
            and metrics.defect_change >= 0.02
        )
        if blocking:
            return (
                VerificationStatus.REQUIRES_REVIEW,
                True,
                f"The photographs cannot be compared reliably ({', '.join(blocking)}).",
            )
        if (
            probability >= VERIFIED_BAND
            and metrics.change_magnitude >= MIN_MEANINGFUL_CHANGE
            and localized_repair_visible
        ):
            return (
                VerificationStatus.VERIFIED_RESOLVED,
                False,
                "Strong visual evidence of resolution in both photographs.",
            )
        if probability >= LIKELY_BAND:
            return (
                VerificationStatus.LIKELY_RESOLVED,
                True,
                "The scene changed in the expected direction; officer confirmation required.",
            )
        if probability <= NOT_RESOLVED_BAND:
            return (
                VerificationStatus.NOT_RESOLVED,
                True,
                "The resolution photograph still shows the reported issue.",
            )
        return (
            VerificationStatus.INCONCLUSIVE,
            True,
            "The evidence is ambiguous; a human decision is required.",
        )

    # ---- narrative -------------------------------------------------------- #
    @staticmethod
    def _describe_issue(label: str, clutter: float, edge_density: float, *, after: bool = False) -> str:
        if clutter >= 0.10:
            coverage = "covering a large part of the frame"
        elif clutter >= 0.04:
            coverage = "covering a moderate part of the frame"
        elif clutter >= 0.012:
            coverage = "covering a small part of the frame"
        else:
            coverage = "not significantly visible"
        if after and clutter < 0.012:
            return f"No significant {label} detected"
        detail = "high surface detail" if edge_density > 0.12 else "limited surface detail"
        return f"{label.capitalize()} detected, {coverage} ({detail})"

    @staticmethod
    def _describe_change(metrics, clutter_reduction: float) -> str:
        parts = []
        if clutter_reduction >= 0.05:
            parts.append(f"visible reduction in issue-like area ({metrics.clutter_before:.1%} to {metrics.clutter_after:.1%})")
        elif clutter_reduction <= -0.05:
            parts.append(f"issue-like area increased ({metrics.clutter_before:.1%} to {metrics.clutter_after:.1%})")
        else:
            parts.append(f"issue-like area essentially unchanged ({metrics.clutter_before:.1%} to {metrics.clutter_after:.1%})")
        parts.append(
            f"defect persistence {metrics.defect_persistence:.0%} "
            f"(defect area {metrics.defect_area_before:.1%} -> {metrics.defect_area_after:.1%})"
        )
        parts.append(f"structural similarity {metrics.ssim:.2f}")
        parts.append(f"colour histogram correlation {metrics.histogram_correlation:.2f}")
        if metrics.alignment_inliers:
            parts.append(f"geometric alignment found with {metrics.alignment_inliers} feature matches")
        else:
            parts.append("no strong geometric alignment (different viewpoint)")
        return "; ".join(parts).capitalize() + "."

    @staticmethod
    def _explain(*, status, probability, metrics, blocking, rationale, model_version) -> str:
        lines = [
            rationale,
            f"Computer vision estimates a {probability:.0%} chance that the reported issue is resolved.",
            (
                f"Measured change: defect persistence {metrics.defect_persistence:.0%}, defect area "
                f"{metrics.defect_area_before:.1%} -> {metrics.defect_area_after:.1%}, change inside "
                f"the defect region {metrics.defect_change:.3f}, change elsewhere "
                f"{metrics.scene_change_outside_defect:.3f}, SSIM {metrics.ssim:.2f}, change magnitude "
            f"{metrics.change_magnitude:.3f}, aligned scene overlap {metrics.overlap_ratio:.0%}."
            ),
        ]
        if metrics.quality_flags:
            lines.append("Quality flags: " + ", ".join(metrics.quality_flags) + ".")
        if blocking:
            lines.append("These photographs should be re-taken with better lighting and framing.")
        lines.append(
            "AI verification never closes a complaint on its own: an authorised officer must review "
            f"this result and approve the resolution. Model: {model_version}."
        )
        return " ".join(lines)

    @staticmethod
    def describe_model() -> dict:
        calibrator = VerificationCalibrator.instance()
        return {
            "ready": calibrator.ready,
            "metadata": calibrator.metadata,
            "bands": {
                "verified_resolved_at_least": VERIFIED_BAND,
                "likely_resolved_at_least": LIKELY_BAND,
                "not_resolved_at_most": NOT_RESOLVED_BAND,
                "min_meaningful_change": MIN_MEANINGFUL_CHANGE,
                "min_local_defect_reduction_for_verified": 0.60,
                "max_local_defect_persistence_for_verified": 0.30,
            },
            "blocking_flags": sorted(BLOCKING_FLAGS),
            "vlm_configured": bool(settings.VLM_API_URL and settings.VLM_API_KEY),
            "comparison_model": VISUAL_MODEL_VERSION,
            "visual_fallback_enabled": True,
        }
