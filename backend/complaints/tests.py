"""Citizen submission, tracking, isolation and government case-management tests."""

import io

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from complaints.models import Complaint, ComplaintImage
from core.constants import ComplaintStatus, DepartmentCode, ImageKind, Role
from departments.models import Department
from notifications.models import Notification


def make_image(name="photo.png", colour=(120, 120, 120), size=(640, 480)) -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, format="PNG")
    buffer.seek(0)
    return SimpleUploadedFile(name, buffer.read(), content_type="image/png")


class ComplaintFlowTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.road = Department.objects.create(code=DepartmentCode.ROAD_MAINTENANCE, name="Road Maintenance")
        cls.sanitation = Department.objects.create(code=DepartmentCode.SANITATION, name="Sanitation")
        cls.citizen = User.objects.create_citizen(
            email="flow@example.com", password="StrongPass!234", full_name="Flow Citizen", ward="Ward 3"
        )
        cls.other_citizen = User.objects.create_citizen(
            email="other@example.com", password="StrongPass!234", full_name="Other Citizen"
        )
        cls.officer = User.objects.create_officer(
            email="road.officer@civicmind.gov",
            password="StrongPass!234",
            full_name="Road Officer",
            department=cls.road,
            designation="Engineer",
        )
        cls.other_officer = User.objects.create_officer(
            email="sanitation.officer@civicmind.gov",
            password="StrongPass!234",
            full_name="Sanitation Officer",
            department=cls.sanitation,
        )
        cls.admin = User.objects.create_superuser(
            email="admin@civicmind.gov", password="StrongPass!234", full_name="Super Admin"
        )

    def setUp(self):
        self.client.force_authenticate(self.citizen)

    def submit(self, **overrides):
        payload = {
            "title": "Deep pothole near the school gate",
            "description": "There is a huge pothole in front of the school and two children fell yesterday.",
            "category": "ROAD_AND_POTHOLE",
            "location_text": "School gate, Gandhi Street",
            "address": "12 Gandhi Street",
            "ward": "Ward 3",
            "landmark": "Near the primary school",
        }
        payload.update(overrides)
        return self.client.post(reverse("complaints:complaint-list"), payload, format="json")

    def test_submission_runs_ai_and_routes_department(self):
        response = self.submit()
        self.assertEqual(response.status_code, 201, response.data)
        data = response.data["data"]
        self.assertTrue(data["complaint_id"].startswith("CIV-"))
        self.assertEqual(data["status"], ComplaintStatus.DEPARTMENT_ASSIGNED)
        self.assertTrue(data["ai_summary"])
        self.assertIsNotNone(data["ai_category_confidence"])
        self.assertIn(data["priority"], ["LOW", "MEDIUM", "HIGH", "CRITICAL"])
        self.assertIsNotNone(data["department"])
        self.assertTrue(Notification.objects.filter(recipient=self.citizen).exists())

    def test_submission_with_photo_and_document(self):
        image = make_image()
        response = self.client.post(
            reverse("complaints:complaint-list"),
            {
                "title": "Garbage piling near the bus stop",
                "description": "Waste is lying near the bus stop for four days and the smell is terrible.",
                "category": "GARBAGE_MANAGEMENT",
                "location_text": "Bus stop",
                "address": "Main road",
                "images": [image],
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 201, response.data)
        complaint = Complaint.objects.get(complaint_id=response.data["data"]["complaint_id"])
        self.assertEqual(complaint.images.count(), 1)
        image_row = complaint.images.first()
        self.assertEqual(image_row.kind, ImageKind.CITIZEN)
        self.assertTrue(image_row.sha256)
        self.assertEqual((image_row.width, image_row.height), (640, 480))

    def test_idempotency_key_prevents_duplicate_submission(self):
        headers = {"HTTP_X_IDEMPOTENCY_KEY": "submit-once-123"}
        first = self.client.post(reverse("complaints:complaint-list"), {
            "title": "Streetlight not working in our lane",
            "description": "The streetlight has not worked for two weeks and the lane is dark at night.",
            "category": "STREETLIGHT",
            "location_text": "Rose street",
            "address": "22 Rose street",
        }, format="json", **headers)
        second = self.client.post(reverse("complaints:complaint-list"), {
            "title": "Streetlight not working in our lane",
            "description": "The streetlight has not worked for two weeks and the lane is dark at night.",
            "category": "STREETLIGHT",
            "location_text": "Rose street",
            "address": "22 Rose street",
        }, format="json", **headers)
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["data"]["complaint_id"], second.data["data"]["complaint_id"])
        self.assertEqual(Complaint.objects.filter(citizen=self.citizen).count(), 1)

    def test_validation_rejects_short_description(self):
        response = self.submit(description="broken")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "validation_error")

    def test_invalid_image_upload_is_rejected(self):
        bogus = SimpleUploadedFile("malware.png", b"not-an-image", content_type="image/png")
        response = self.client.post(
            reverse("complaints:complaint-list"),
            {
                "title": "Broken footpath near the market",
                "description": "The footpath tiles are broken and people trip every day near the market.",
                "category": "PUBLIC_PROPERTY_DAMAGE",
                "location_text": "Market",
                "address": "Market road",
                "images": [bogus],
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("images", response.data["error"].get("details", {}))

    def test_oversized_image_is_rejected(self):
        from django.test import override_settings

        with override_settings(MAX_UPLOAD_SIZE_MB=1):
            big = SimpleUploadedFile("big.png", b"\x89PNG\r\n\x1a\n" + b"0" * (2 * 1024 * 1024), content_type="image/png")
            response = self.client.post(
                reverse("complaints:complaint-list"),
                {
                    "title": "Broken bench in the park",
                    "description": "The park bench is broken and unusable for the residents nearby.",
                    "category": "PUBLIC_PROPERTY_DAMAGE",
                    "location_text": "Park",
                    "address": "Park road",
                    "images": [big],
                },
                format="multipart",
            )
            self.assertEqual(response.status_code, 400)

    def test_tracking_timeline_has_eight_stages(self):
        complaint_id = self.submit().data["data"]["id"]
        response = self.client.get(reverse("complaints:complaint-tracking", args=[complaint_id]))
        self.assertEqual(response.status_code, 200)
        stages = response.data["data"]["stages"]
        self.assertEqual(len(stages), 8)
        self.assertEqual(stages[0]["key"], ComplaintStatus.SUBMITTED)
        self.assertEqual(stages[0]["state"], "completed")
        self.assertEqual(stages[-1]["key"], ComplaintStatus.COMPLETED)

    def test_citizen_cannot_read_another_citizens_complaint(self):
        complaint_id = self.submit().data["data"]["id"]
        self.client.force_authenticate(self.other_citizen)
        response = self.client.get(reverse("complaints:complaint-detail", args=[complaint_id]))
        self.assertEqual(response.status_code, 404)
        listing = self.client.get(reverse("complaints:complaint-list"))
        self.assertEqual(listing.data["meta"]["pagination"]["count"], 0)

    def test_citizen_cannot_use_government_actions(self):
        complaint_id = self.submit().data["data"]["id"]
        response = self.client.post(reverse("complaints:complaint-accept", args=[complaint_id]))
        self.assertIn(response.status_code, (403, 404))

    def test_anonymous_access_is_blocked(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(reverse("complaints:complaint-list")).status_code, 401)

    def test_officer_can_read_but_not_action_another_departments_complaint(self):
        # Read-only visibility: a complaint submitted by a citizen must be visible in
        # the officer portal even when AI routing sent it to a different department.
        complaint_id = self.submit().data["data"]["id"]
        self.client.force_authenticate(self.other_officer)
        self.assertEqual(self.client.get(reverse("complaints:complaint-detail", args=[complaint_id])).status_code, 200)
        listing = self.client.get(reverse("complaints:complaint-list"))
        self.assertEqual(listing.data["meta"]["pagination"]["count"], 1)

        # Acting on another department's case is still refused.
        denied = self.client.post(reverse("complaints:complaint-accept", args=[complaint_id]))
        self.assertEqual(denied.status_code, 403)

        self.client.force_authenticate(self.officer)
        self.assertEqual(self.client.get(reverse("complaints:complaint-detail", args=[complaint_id])).status_code, 200)

    def test_assignment_workflow_accept_and_investigate(self):
        complaint_id = self.submit().data["data"]["id"]
        self.client.force_authenticate(self.admin)
        assign = self.client.post(
            reverse("complaints:complaint-reassign", args=[complaint_id]),
            {"officer": self.officer.id, "department": self.road.id, "reason": "Nearest engineer"},
            format="json",
        )
        self.assertEqual(assign.status_code, 200, assign.data)

        self.client.force_authenticate(self.officer)
        accepted = self.client.post(reverse("complaints:complaint-accept", args=[complaint_id]))
        self.assertEqual(accepted.status_code, 200, accepted.data)
        self.assertEqual(accepted.data["data"]["status"], ComplaintStatus.ACCEPTED)

        investigated = self.client.post(reverse("complaints:complaint-investigate", args=[complaint_id]), {"note": "Site visited"}, format="json")
        self.assertEqual(investigated.status_code, 200)
        self.assertEqual(investigated.data["data"]["status"], ComplaintStatus.INVESTIGATION)

        remark = self.client.post(reverse("complaints:complaint-add-remark", args=[complaint_id]), {"body": "Crew assigned"}, format="json")
        self.assertEqual(remark.status_code, 201)

    def test_multi_department_officer_can_act_on_each_of_their_departments(self):
        # One login, two departments: the officer may work on either queue.
        multi = User.objects.create_officer(
            email="multi.officer@civicmind.gov",
            password="StrongPass!234",
            full_name="Multi Officer",
            department=self.road,
        )
        multi.departments.set([self.road, self.sanitation])

        complaint_id = self.submit().data["data"]["id"]
        self.client.force_authenticate(self.admin)
        reassign = self.client.post(
            reverse("complaints:complaint-reassign", args=[complaint_id]),
            {"department": self.sanitation.id, "officer": multi.id, "reason": "Multi-department crew"},
            format="json",
        )
        self.assertEqual(reassign.status_code, 200, reassign.data)

        self.client.force_authenticate(multi)
        accepted = self.client.post(reverse("complaints:complaint-accept", args=[complaint_id]))
        self.assertEqual(accepted.status_code, 200, accepted.data)
        self.assertEqual(accepted.data["data"]["status"], ComplaintStatus.ACCEPTED)

    def test_officer_cannot_accept_other_departments_complaint(self):
        complaint_id = self.submit().data["data"]["id"]
        self.client.force_authenticate(self.other_officer)
        response = self.client.post(reverse("complaints:complaint-accept", args=[complaint_id]))
        self.assertIn(response.status_code, (403, 404))

    def test_super_admin_sees_everything(self):
        self.submit()
        self.client.force_authenticate(self.admin)
        listing = self.client.get(reverse("complaints:complaint-list"))
        self.assertEqual(listing.data["meta"]["pagination"]["count"], 1)

    def test_stats_endpoint_reflects_database(self):
        self.submit()
        response = self.client.get(reverse("complaints:complaint-stats"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["total"], 1)

    def test_filtering_and_search(self):
        complaint_id = self.submit().data["data"]["id"]
        response = self.client.get(reverse("complaints:complaint-list"), {"search": "pothole"})
        self.assertEqual(response.data["meta"]["pagination"]["count"], 1)

        priority = Complaint.objects.get(pk=complaint_id).priority
        other_priority = "LOW" if priority != "LOW" else "MEDIUM"
        matching = self.client.get(reverse("complaints:complaint-list"), {"priority": priority})
        self.assertEqual(matching.data["meta"]["pagination"]["count"], 1)
        non_matching = self.client.get(reverse("complaints:complaint-list"), {"priority": other_priority})
        self.assertEqual(non_matching.data["meta"]["pagination"]["count"], 0)


    def test_feedback_requires_completed_complaint(self):
        complaint_id = self.submit().data["data"]["id"]
        response = self.client.post(
            reverse("complaints:complaint-feedback", args=[complaint_id]),
            {"satisfied": True, "message": "Thanks"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
