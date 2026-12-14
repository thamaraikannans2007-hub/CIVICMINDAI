"""End-to-end resolution workflow and AI image verification tests."""

import io

import cv2
import numpy as np
from PIL import Image
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from ai_services.services import ComplaintAIService
from complaints.models import Complaint, ComplaintImage
from core.constants import ComplaintStatus, DepartmentCode, ImageKind, Role, VerificationStatus
from departments.models import Department
from image_verification import synthetic
from image_verification.vision import FEATURE_NAMES
from image_verification.models import ResolutionEvidence, VerificationRun
from notifications.models import Notification


def png_bytes(array: np.ndarray) -> bytes:
    success, buffer = cv2.imencode(".png", cv2.cvtColor(array, cv2.COLOR_RGB2BGR))
    assert success
    return buffer.tobytes()


def flat_png(colour=(120, 120, 120), size=(640, 480)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, format="PNG")
    return buffer.getvalue()


class ResolutionWorkflowTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.department = Department.objects.create(code=DepartmentCode.SANITATION, name="Sanitation")
        cls.citizen = User.objects.create_citizen(
            email="wf-citizen@example.com", password="StrongPass!234", full_name="WF Citizen"
        )
        cls.officer = User.objects.create_officer(
            email="wf-officer@civicmind.gov",
            password="StrongPass!234",
            full_name="WF Officer",
            department=cls.department,
        )
        cls.admin = User.objects.create_superuser(
            email="wf-admin@civicmind.gov", password="StrongPass!234", full_name="WF Admin"
        )

    def setUp(self):
        self.complaint = Complaint.objects.create(
            citizen=self.citizen,
            title="Garbage dumped near the community hall",
            description=(
                "Garbage has accumulated in front of the community hall for five days. "
                "The smell is unbearable and 30 families are affected."
            ),
            category="GARBAGE_MANAGEMENT",
            location_text="Community hall",
            address="8 Lake view colony",
            latitude=13.0678,
            longitude=80.2750,
        )
        self.complaint.record_status(ComplaintStatus.SUBMITTED, actor=self.citizen)
        ComplaintAIService.process(self.complaint)
        self.complaint.refresh_from_db()

        before, _ = synthetic.make_pair("GARBAGE_MANAGEMENT", resolved=False, seed=11)
        ComplaintImage.objects.create(
            complaint=self.complaint,
            kind=ImageKind.CITIZEN,
            image=SimpleUploadedFile("before.png", png_bytes(before), content_type="image/png"),
            uploaded_by=self.citizen,
        )
        self.client.force_authenticate(self.officer)

    def _advance_to_investigation(self):
        if self.complaint.assigned_officer_id is None:
            self.client.force_authenticate(self.admin)
            self.client.post(
                reverse("complaints:complaint-reassign", args=[self.complaint.pk]),
                {"officer": self.officer.id},
                format="json",
            )
        self.client.force_authenticate(self.officer)
        self.client.post(reverse("complaints:complaint-accept", args=[self.complaint.pk]))
        self.client.post(reverse("complaints:complaint-investigate", args=[self.complaint.pk]))
        self.complaint.refresh_from_db()

    def _upload_evidence(self, resolved=True):
        _, after = synthetic.make_pair("GARBAGE_MANAGEMENT", resolved=resolved, seed=11)
        evidence = SimpleUploadedFile("after.png", png_bytes(after), content_type="image/png")
        return self.client.post(
            reverse("image_verification:submit-evidence", args=[self.complaint.pk]),
            {
                "resolution_description": "The waste was removed and the area was disinfected by the sanitation crew.",
                "images": [evidence],
            },
            format="multipart",
        )

    def test_ai_processing_assigned_department_and_priority(self):
        self.complaint.refresh_from_db()
        self.assertEqual(self.complaint.status, ComplaintStatus.DEPARTMENT_ASSIGNED)
        self.assertEqual(self.complaint.category, "GARBAGE_MANAGEMENT")
        self.assertTrue(self.complaint.ai_summary)
        self.assertIsNotNone(self.complaint.ai_priority_confidence)
        self.assertEqual(self.complaint.department.code, DepartmentCode.SANITATION)

    def test_evidence_is_mandatory_for_this_category(self):
        self._advance_to_investigation()
        response = self.client.post(
            reverse("image_verification:submit-evidence", args=[self.complaint.pk]),
            {"resolution_description": "Cleaned the area completely with a team of five workers."},
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("images", str(response.data))

    def test_approval_blocked_without_ai_verification(self):
        self._advance_to_investigation()
        self._upload_evidence()
        self.complaint.refresh_from_db()
        self.assertEqual(self.complaint.status, ComplaintStatus.RESOLUTION_SUBMITTED)
        response = self.client.post(
            reverse("complaints:complaint-approve", args=[self.complaint.pk]), {"note": "ok"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("verification", str(response.data).lower())

    def test_full_resolution_flow_completes_and_notifies_citizen(self):
        self._advance_to_investigation()
        evidence_response = self._upload_evidence(resolved=True)
        self.assertEqual(evidence_response.status_code, 201, evidence_response.data)
        self.assertTrue(ResolutionEvidence.objects.filter(complaint=self.complaint).exists())

        run_response = self.client.post(reverse("image_verification:run", args=[self.complaint.pk]))
        self.assertEqual(run_response.status_code, 201, run_response.data)
        run_data = run_response.data["data"]
        self.assertIn(run_data["status"], VerificationStatus.values)
        self.assertTrue(0.0 <= run_data["confidence"] <= 1.0)
        self.assertTrue(run_data["issue_before"])
        self.assertTrue(run_data["issue_after"])
        self.assertTrue(run_data["explanation"])
        self.assertIn("requires_human_review", run_data)

        self.complaint.refresh_from_db()
        self.assertEqual(self.complaint.status, ComplaintStatus.AI_VERIFIED)

        decision = self.client.post(
            reverse("image_verification:decision", args=[self.complaint.pk]),
            {"decision": "APPROVE", "note": "Verified on site"},
            format="json",
        )
        if run_data["status"] == VerificationStatus.NOT_RESOLVED:
            self.assertEqual(decision.status_code, 400, decision.data)
        else:
            self.assertEqual(decision.status_code, 200, decision.data)
            self.complaint.refresh_from_db()
            self.assertEqual(self.complaint.status, ComplaintStatus.COMPLETED)
            self.assertEqual(self.complaint.approved_by_id, self.officer.id)
            self.assertIsNotNone(self.complaint.completed_at)
            self.assertTrue(
                Notification.objects.filter(
                    recipient=self.citizen, notification_type="COMPLAINT_COMPLETED"
                ).exists()
            )

    def test_requesting_additional_work_moves_status_back(self):
        self._advance_to_investigation()
        self._upload_evidence(resolved=False)
        self.client.post(reverse("image_verification:run", args=[self.complaint.pk]))
        response = self.client.post(
            reverse("image_verification:decision", args=[self.complaint.pk]),
            {"decision": "ADDITIONAL_WORK", "note": "Waste still visible near the gate"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.complaint.refresh_from_db()
        self.assertEqual(self.complaint.status, ComplaintStatus.ADDITIONAL_WORK_REQUESTED)

    def test_verification_records_are_preserved(self):
        self._advance_to_investigation()
        self._upload_evidence()
        self.client.post(reverse("image_verification:run", args=[self.complaint.pk]))
        run = VerificationRun.objects.filter(complaint=self.complaint).first()
        self.assertIsNotNone(run)
        self.assertIn("ssim", run.metrics)
        self.assertIn("clutter_before", run.metrics)
        self.assertTrue(run.model_version)
        self.assertTrue(run.before_image and run.after_image)

    def test_citizen_sees_resolution_evidence_and_can_confirm(self):
        self._advance_to_investigation()
        self._upload_evidence()
        self.client.post(reverse("image_verification:run", args=[self.complaint.pk]))

        # The synthetic pair is not always conclusive; this test targets the
        # citizen experience, so pin the outcome to an approvable verification.
        run = VerificationRun.objects.filter(complaint=self.complaint).first()
        if run.status in (VerificationStatus.NOT_RESOLVED, VerificationStatus.REQUIRES_REVIEW):
            run.status = VerificationStatus.LIKELY_RESOLVED
            run.confidence = 0.81
            run.save(update_fields=["status", "confidence", "updated_at"])

        approve = self.client.post(
            reverse("image_verification:decision", args=[self.complaint.pk]),
            {"decision": "APPROVE", "note": "ok"},
            format="json",
        )
        self.assertEqual(approve.status_code, 200, approve.data)
        self.complaint.refresh_from_db()
        self.assertEqual(self.complaint.status, ComplaintStatus.COMPLETED)


        self.client.force_authenticate(self.citizen)
        detail = self.client.get(reverse("complaints:complaint-detail", args=[self.complaint.pk]))
        self.assertEqual(detail.status_code, 200)
        data = detail.data["data"]
        self.assertTrue(data["verification_runs"])
        self.assertTrue(data["resolution_submissions"])
        self.assertTrue(data["resolution_description"])

        feedback = self.client.post(
            reverse("complaints:complaint-feedback", args=[self.complaint.pk]),
            {"satisfied": False, "message": "Waste has come back near the gate", "reopen": True},
            format="json",
        )
        self.assertEqual(feedback.status_code, 201, feedback.data)
        self.complaint.refresh_from_db()
        self.assertEqual(self.complaint.status, ComplaintStatus.INVESTIGATION)
        self.assertEqual(self.complaint.reopened_count, 1)

    def test_verification_model_endpoint_is_restricted_to_staff(self):
        self.client.force_authenticate(self.citizen)
        self.assertEqual(self.client.get(reverse("image_verification:model")).status_code, 403)
        self.client.force_authenticate(self.officer)
        response = self.client.get(reverse("image_verification:model"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("bands", response.data["data"])


class VisionMetricTests(APITestCase):
    """Direct checks on the comparison metrics (no HTTP layer)."""

    def _compare(self, resolved: bool):
        import tempfile
        from pathlib import Path

        from image_verification.vision import compare, load_image

        before, after = synthetic.make_pair("GARBAGE_MANAGEMENT", resolved=resolved, seed=5)
        with tempfile.TemporaryDirectory() as temp_dir:
            before_path, after_path = synthetic.write_pair(Path(temp_dir), "pair", before, after)
            return compare(load_image(before_path), load_image(after_path))

    def test_cleaned_scene_reduces_clutter(self):
        resolved = self._compare(resolved=True)
        unresolved = self._compare(resolved=False)
        self.assertGreater(resolved.clutter_before - resolved.clutter_after, 0.0)
        self.assertGreater(
            resolved.clutter_before - resolved.clutter_after,
            unresolved.clutter_before - unresolved.clutter_after,
        )

    def test_repaired_scene_has_low_defect_persistence(self):
        resolved = self._compare(resolved=True)
        unresolved = self._compare(resolved=False)
        self.assertGreater(resolved.defect_area_before, 0.01)
        self.assertLess(resolved.defect_persistence, 0.25)
        self.assertGreater(unresolved.defect_persistence, 0.5)

    def test_calibrated_model_separates_repaired_from_unrepaired(self):
        from image_verification.calibration import VerificationCalibrator

        calibrator = VerificationCalibrator.instance()
        self.assertTrue(calibrator.ready, "run: python manage.py train_ai_models")
        resolved_probability = calibrator.probability(self._compare(resolved=True).feature_vector())
        unresolved_probability = calibrator.probability(self._compare(resolved=False).feature_vector())
        self.assertGreater(resolved_probability, 0.6)
        self.assertLess(unresolved_probability, 0.4)

    def test_metrics_are_bounded(self):
        metrics = self._compare(resolved=True)
        for value in (
            metrics.ssim,
            metrics.histogram_correlation,
            metrics.clutter_before,
            metrics.clutter_after,
            metrics.change_magnitude,
        ):
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0)
        self.assertEqual(len(metrics.feature_vector()), 13)
        self.assertEqual(len(FEATURE_NAMES), 13)
