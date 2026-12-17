"""Supabase Storage tests: upload, retrieval, signed URLs, authorisation, AI.

No network is used. ``SupabaseStorageClient._request`` is replaced with an
in-memory bucket, so the real storage code (naming, signing, caching, error
mapping) is exercised end to end.
"""

from __future__ import annotations

import io
import json
import tempfile
import urllib.parse
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
from PIL import Image
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from ai_services.services import ComplaintAIService
from complaints.models import Complaint, ComplaintImage
from core.constants import (
    ComplaintStatus,
    DepartmentCode,
    ImageKind,
    NotificationType,
    Role,
)
from core.evidence import user_can_view_evidence
from core.supabase_storage import (
    EvidenceNetworkError,
    EvidenceNotFound,
    EvidencePermissionError,
    EvidenceStorageError,
    SupabaseStorageClient,
)
from departments.models import Department
from image_verification import synthetic
from image_verification.models import ResolutionEvidence, VerificationRun
from image_verification.serializers import ComplaintImageSerializer
from image_verification.pipeline import VerificationService
from notifications.models import Notification

SUPABASE_URL = "https://project.supabase.co"
SERVICE_KEY = "service-role-key-for-tests"
BUCKET = "civic-evidence"
TEST_PASSWORD = "Storage-Pass-1"

SUPABASE_STORAGES = {
    "default": {"BACKEND": "core.storage.SecureEvidenceStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


# --------------------------------------------------------------------------- #
# In-memory stand-in for the Supabase Storage REST API
# --------------------------------------------------------------------------- #
class FakeSupabaseBucket:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}
        self.sign_calls = 0
        self.mode: str | None = None  # None | "permission" | "network"

    # -- the transport the real client calls ------------------------------ #
    def request(self, client, method, path, *, body=None, headers=None, query=None):
        if self.mode == "permission":
            raise EvidencePermissionError(
                "Supabase Storage refused the request (403). Check SUPABASE_SERVICE_ROLE_KEY."
            )
        if self.mode == "network":
            raise EvidenceNetworkError("Could not reach Supabase Storage: timed out")

        if method == "POST" and path.startswith("/object/sign/"):
            self.sign_calls += 1
            bucket, _, key = path[len("/object/sign/"):].partition("/")
            key = urllib.parse.unquote(key)
            if key not in self.objects:
                raise EvidenceNotFound("Object not found")
            token = f"token-{self.sign_calls}"
            return 200, json.dumps(
                {"signedURL": f"/object/sign/{bucket}/{key}?token={token}"}
            ).encode()

        if method == "POST" and path.startswith("/object/list/"):
            payload = json.loads(body.decode() or "{}")
            prefix = payload.get("prefix") or ""
            names = [
                {"name": key.rsplit("/", 1)[-1]}
                for key in self.objects
                if key.rsplit("/", 1)[0] == prefix
            ]
            return 200, json.dumps(names).encode()

        if method == "HEAD":
            key = self._key(path)
            if key not in self.objects:
                raise EvidenceNotFound("Object not found")
            return 200, b""

        if method == "GET":
            key = self._key(path)
            if key not in self.objects:
                raise EvidenceNotFound("Object not found")
            return 200, self.objects[key]

        if method == "POST":
            key = self._key(path)
            self.objects[key] = body or b""
            self.content_types[key] = (headers or {}).get("Content-Type", "")
            return 200, b"{}"

        if method == "DELETE":
            self.objects.pop(self._key(path), None)
            return 200, b""

        raise AssertionError(f"Unexpected Supabase call: {method} {path}")

    @staticmethod
    def _key(path: str) -> str:
        _, _, remainder = path[len("/object/"):].partition("/")
        return urllib.parse.unquote(remainder)


class StubRequest:
    """Minimal request object for serializer-level assertions."""

    def __init__(self, user):
        self.user = user

    def build_absolute_uri(self, location):
        return location


def png_bytes(array: np.ndarray) -> bytes:
    success, buffer = cv2.imencode(".png", cv2.cvtColor(array, cv2.COLOR_RGB2BGR))
    assert success
    return buffer.tobytes()


def flat_png(colour=(120, 120, 120), size=(640, 480)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, format="PNG")
    return buffer.getvalue()


@override_settings(
    SUPABASE_URL=SUPABASE_URL,
    SUPABASE_SERVICE_ROLE_KEY=SERVICE_KEY,
    SUPABASE_STORAGE_BUCKET=BUCKET,
    EVIDENCE_STORAGE_BACKEND="supabase",
    EVIDENCE_SIGNED_URL_TTL=3600,
    STORAGES=SUPABASE_STORAGES,
    ALLOWED_HOSTS=["testserver", "localhost"],
)
class SupabaseEvidenceTestCase(APITestCase):
    """Shared fixture: a fake bucket wired into the real storage backend."""

    def setUp(self):
        cache.clear()
        self.bucket = FakeSupabaseBucket()
        patcher = mock.patch.object(
            SupabaseStorageClient,
            "_request",
            autospec=True,
            side_effect=self.bucket.request,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        self.department = Department.objects.create(
            code=DepartmentCode.SANITATION, name="Sanitation"
        )
        self.other_department = Department.objects.create(
            code=DepartmentCode.ROAD_MAINTENANCE, name="Road Maintenance"
        )
        self.citizen = User.objects.create_citizen(
            email="storage.citizen@example.com", password=TEST_PASSWORD, full_name="Storage Citizen"
        )
        self.other_citizen = User.objects.create_citizen(
            email="storage.other@example.com", password=TEST_PASSWORD, full_name="Other Citizen"
        )
        self.officer = User.objects.create_officer(
            email="storage.officer@civicmind.gov",
            password=TEST_PASSWORD,
            full_name="Storage Officer",
            department=self.department,
        )
        self.other_officer = User.objects.create_officer(
            email="storage.roads@civicmind.gov",
            password=TEST_PASSWORD,
            full_name="Roads Officer",
            department=self.other_department,
        )
        self.admin = User.objects.create_superuser(
            email="storage.admin@civicmind.gov",
            password=TEST_PASSWORD,
            full_name="Storage Admin",
        )

    # -- helpers ---------------------------------------------------------- #
    def submit_complaint(self, *, with_image=True):
        self.client.force_authenticate(self.citizen)
        payload = {
            "title": "Garbage dumped behind the market",
            "description": (
                "Waste has been dumped behind the vegetable market for a week and "
                "it is blocking the walkway used by school children."
            ),
            "category": "GARBAGE_MANAGEMENT",
            "location_text": "Market back lane",
            "address": "4 Market Road",
            "ward": "Ward 5",
        }
        if with_image:
            payload["images"] = [
                SimpleUploadedFile("before.png", flat_png(), content_type="image/png")
            ]
        response = self.client.post(
            reverse("complaints:complaint-list"), payload, format="multipart"
        )
        self.assertEqual(response.status_code, 201, response.data)
        return Complaint.objects.get(complaint_id=response.data["data"]["complaint_id"])

    def make_complaint(self):
        complaint = Complaint.objects.create(
            citizen=self.citizen,
            title="Garbage near the community hall",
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
        complaint.record_status(ComplaintStatus.SUBMITTED, actor=self.citizen)
        ComplaintAIService.process(complaint)
        complaint.refresh_from_db()
        return complaint

    # ---- 1. upload ------------------------------------------------------- #
    def test_citizen_upload_is_stored_in_the_private_bucket(self):
        complaint = self.submit_complaint()

        image = complaint.images.get()
        self.assertEqual(len(self.bucket.objects), 1)
        stored_name = next(iter(self.bucket.objects))
        self.assertTrue(stored_name.startswith("evidence/"))
        self.assertTrue(stored_name.endswith(".png"))
        self.assertEqual(image.image.name, stored_name)
        self.assertEqual(self.bucket.content_types[stored_name], "image/png")
        self.assertTrue(image.sha256)

    def test_multipart_upload_survives_the_remote_backend(self):
        complaint = self.submit_complaint()
        self.client.force_authenticate(self.citizen)
        response = self.client.post(
            reverse("complaints:complaint-images", args=[complaint.pk]),
            {"images": [SimpleUploadedFile("more.png", flat_png((90, 90, 90)), content_type="image/png")]},
            format="multipart",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(len(self.bucket.objects), 2)
        self.assertTrue(response.data["data"][0]["url"].startswith(SUPABASE_URL))

    # ---- 2. retrieval and signed URLs ------------------------------------ #
    def test_serialized_url_is_a_signed_supabase_url(self):
        complaint = self.submit_complaint()
        response = self.client.get(reverse("complaints:complaint-detail", args=[complaint.pk]))

        url = response.data["data"]["images"][0]["url"]
        self.assertTrue(url.startswith(f"{SUPABASE_URL}/storage/v1/object/sign/{BUCKET}/"))
        self.assertIn("token=", url)
        self.assertNotIn(SERVICE_KEY, url)

    def test_thumbnail_uses_the_same_signed_url(self):
        self.submit_complaint()
        self.client.force_authenticate(self.citizen)
        response = self.client.get(reverse("complaints:complaint-list"))
        self.assertTrue(response.data["data"][0]["thumbnail"].startswith(SUPABASE_URL))

    def test_signed_urls_are_cached_and_regenerated_after_expiry(self):
        complaint = self.submit_complaint()
        first = self.client.get(reverse("complaints:complaint-detail", args=[complaint.pk]))
        first_url = first.data["data"]["images"][0]["url"]
        self.assertEqual(self.bucket.sign_calls, 1)

        self.client.get(reverse("complaints:complaint-detail", args=[complaint.pk]))
        self.assertEqual(self.bucket.sign_calls, 1, "a cached signed URL must not be re-signed")
        cache.clear()  # the cached URL reached its TTL
        second = self.client.get(reverse("complaints:complaint-detail", args=[complaint.pk]))
        self.assertEqual(self.bucket.sign_calls, 2)
        self.assertNotEqual(second.data["data"]["images"][0]["url"], first_url)

    def test_service_role_key_is_never_exposed_to_the_client(self):
        complaint = self.submit_complaint()
        response = self.client.get(reverse("complaints:complaint-detail", args=[complaint.pk]))
        self.assertNotIn(SERVICE_KEY, json.dumps(response.data, default=str))

    def test_authenticated_content_endpoint_reads_private_image(self):
        complaint = self.submit_complaint()
        image = complaint.images.get()
        self.client.force_authenticate(self.citizen)

        response = self.client.get(reverse("evidence-image-content", args=[image.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response.content, next(iter(self.bucket.objects.values())))

    def test_content_endpoint_rejects_anonymous_and_unrelated_citizen(self):
        complaint = self.submit_complaint()
        image = complaint.images.get()
        url = reverse("evidence-image-content", args=[image.pk])

        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(url).status_code, 401)

        self.client.force_authenticate(self.other_citizen)
        self.assertEqual(self.client.get(url).status_code, 403)

    # ---- 3. authorisation ------------------------------------------------ #
    def test_citizens_only_receive_urls_for_their_own_evidence(self):
        complaint = self.submit_complaint()
        image = complaint.images.get()

        owner = ComplaintImageSerializer(image, context={"request": StubRequest(self.citizen)}).data
        stranger = ComplaintImageSerializer(
            image, context={"request": StubRequest(self.other_citizen)}
        ).data

        self.assertTrue(owner["url"])
        self.assertIsNone(stranger["url"])
        self.assertFalse(user_can_view_evidence(self.other_citizen, complaint))

    def test_assigned_officer_and_super_admin_receive_urls(self):
        complaint = self.submit_complaint()
        complaint.assigned_officer = self.officer
        complaint.department = self.department
        complaint.save(update_fields=["assigned_officer", "department", "updated_at"])
        image = complaint.images.get()

        for user in (self.officer, self.admin):
            data = ComplaintImageSerializer(image, context={"request": StubRequest(user)}).data
            self.assertIsNotNone(data["url"], f"{user.role} should receive a signed URL")

    def test_officer_from_another_department_receives_no_url(self):
        complaint = self.submit_complaint()
        complaint.department = self.department
        complaint.save(update_fields=["department", "updated_at"])
        image = complaint.images.get()

        data = ComplaintImageSerializer(
            image, context={"request": StubRequest(self.other_officer)}
        ).data

        self.assertIsNone(data["url"])
        self.assertFalse(user_can_view_evidence(self.other_officer, complaint))

    # ---- 4. error handling ----------------------------------------------- #
    def test_missing_object_returns_no_url_instead_of_raising(self):
        complaint = self.submit_complaint()
        image = complaint.images.get()
        self.bucket.objects.clear()
        cache.clear()

        data = ComplaintImageSerializer(image, context={"request": StubRequest(self.citizen)}).data

        self.assertIsNone(data["url"])

    def test_storage_permission_error_degrades_to_no_url(self):
        complaint = self.submit_complaint()
        image = complaint.images.get()
        cache.clear()
        self.bucket.mode = "permission"

        data = ComplaintImageSerializer(image, context={"request": StubRequest(self.citizen)}).data

        self.assertIsNone(data["url"])

    def test_network_failure_degrades_to_no_url(self):
        complaint = self.submit_complaint()
        image = complaint.images.get()
        cache.clear()
        self.bucket.mode = "network"

        data = ComplaintImageSerializer(image, context={"request": StubRequest(self.citizen)}).data

        self.assertIsNone(data["url"])

    def test_failed_upload_returns_400_and_persists_nothing(self):
        self.bucket.mode = "network"
        self.client.force_authenticate(self.citizen)
        response = self.client.post(
            reverse("complaints:complaint-list"),
            {
                "title": "Garbage dumped behind the market",
                "description": (
                    "Waste has been dumped behind the vegetable market for a week and "
                    "it is blocking the walkway used by school children."
                ),
                "category": "GARBAGE_MANAGEMENT",
                "location_text": "Market back lane",
                "address": "4 Market Road",
                "images": [SimpleUploadedFile("before.png", flat_png(), content_type="image/png")],
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("could not be stored", str(response.data).lower())
        self.assertEqual(Complaint.objects.count(), 0, "the complaint must roll back with its photos")
        self.assertEqual(ComplaintImage.objects.count(), 0)
        self.assertEqual(self.bucket.objects, {})

    def test_permission_error_during_upload_is_reported_as_400(self):
        self.bucket.mode = "permission"
        self.client.force_authenticate(self.citizen)
        response = self.client.post(
            reverse("complaints:complaint-list"),
            {
                "title": "Garbage dumped behind the market",
                "description": (
                    "Waste has been dumped behind the vegetable market for a week and "
                    "it is blocking the walkway used by school children."
                ),
                "category": "GARBAGE_MANAGEMENT",
                "location_text": "Market back lane",
                "address": "4 Market Road",
                "images": [SimpleUploadedFile("before.png", flat_png(), content_type="image/png")],
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("SUPABASE_SERVICE_ROLE_KEY", str(response.data))

    # ---- 5. AI verification over Supabase objects ------------------------ #
    def test_ai_verification_downloads_both_photographs_from_supabase(self):
        complaint = self.make_complaint()
        before, after = synthetic.make_pair("GARBAGE_MANAGEMENT", resolved=True, seed=11)
        ComplaintImage.objects.create(
            complaint=complaint,
            kind=ImageKind.CITIZEN,
            image=SimpleUploadedFile("before.png", png_bytes(before), content_type="image/png"),
            uploaded_by=self.citizen,
        )

        self.client.force_authenticate(self.admin)
        self.client.post(
            reverse("complaints:complaint-reassign", args=[complaint.pk]),
            {"officer": self.officer.id},
            format="json",
        )
        self.client.force_authenticate(self.officer)
        self.client.post(reverse("complaints:complaint-accept", args=[complaint.pk]))
        self.client.post(reverse("complaints:complaint-investigate", args=[complaint.pk]))
        complaint.refresh_from_db()

        evidence = self.client.post(
            reverse("image_verification:submit-evidence", args=[complaint.pk]),
            {
                "resolution_description": "The waste was removed and the area was disinfected by the crew.",
                "images": [
                    SimpleUploadedFile("after.png", png_bytes(after), content_type="image/png")
                ],
            },
            format="multipart",
        )
        self.assertEqual(evidence.status_code, 201, evidence.data)
        self.assertEqual(len(self.bucket.objects), 2, "both photographs must be in Supabase")

        # The government admin panel sees both photographs as signed URLs.
        self.client.force_authenticate(self.admin)
        admin_view = self.client.get(reverse("complaints:complaint-detail", args=[complaint.pk]))
        self.assertEqual(admin_view.status_code, 200, admin_view.data)
        admin_images = admin_view.data["data"]["images"]
        self.assertEqual(len(admin_images), 2)
        for image in admin_images:
            self.assertTrue(image["url"].startswith(SUPABASE_URL))

        # The citizen dashboard sees the same evidence.
        self.client.force_authenticate(self.citizen)
        citizen_view = self.client.get(reverse("complaints:complaint-detail", args=[complaint.pk]))
        self.assertEqual(citizen_view.status_code, 200, citizen_view.data)
        self.assertTrue(citizen_view.data["data"]["images"][0]["url"].startswith(SUPABASE_URL))

        self.client.force_authenticate(self.officer)
        run_response = self.client.post(reverse("image_verification:run", args=[complaint.pk]))
        self.assertEqual(run_response.status_code, 201, run_response.data)

        run = VerificationRun.objects.get(complaint=complaint)
        self.assertTrue(run.metrics, "the CV model must have produced metrics")
        self.assertGreater(run.confidence, 0.0)
        # Both photographs were downloaded from the private bucket and signed for the UI.
        self.assertTrue(run_response.data["data"]["before_image_url"].startswith(SUPABASE_URL))
        self.assertTrue(run_response.data["data"]["after_image_url"].startswith(SUPABASE_URL))

        complaint.refresh_from_db()
        self.assertEqual(complaint.status, ComplaintStatus.AI_VERIFIED)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.citizen,
                notification_type=NotificationType.AI_VERIFICATION_COMPLETED,
            ).exists()
        )

    def test_verification_reports_a_missing_object_clearly(self):
        complaint = self.make_complaint()
        before, after = synthetic.make_pair("GARBAGE_MANAGEMENT", resolved=True, seed=3)
        before_image = ComplaintImage.objects.create(
            complaint=complaint,
            kind=ImageKind.CITIZEN,
            image=SimpleUploadedFile("before.png", png_bytes(before), content_type="image/png"),
            uploaded_by=self.citizen,
        )
        after_image = ComplaintImage.objects.create(
            complaint=complaint,
            kind=ImageKind.RESOLUTION,
            image=SimpleUploadedFile("after.png", png_bytes(after), content_type="image/png"),
            uploaded_by=self.officer,
        )
        evidence = ResolutionEvidence.objects.create(
            complaint=complaint, officer=self.officer, description="Cleared the site completely."
        )
        evidence.images.set([after_image])
        self.bucket.objects.pop(before_image.image.name)

        with self.assertRaisesMessage(ValueError, "before photograph is unavailable"):
            VerificationService.verify(complaint, evidence=evidence)

    # ---- 6. local -> Supabase migration ---------------------------------- #
    def test_migration_uploads_local_files_and_keeps_them_by_default(self):
        media_root = tempfile.mkdtemp()
        complaint = self.make_complaint()
        legacy_name = "evidence/2024/01/01/legacy.png"

        with override_settings(MEDIA_ROOT=media_root):
            local_file = Path(media_root) / legacy_name
            local_file.parent.mkdir(parents=True, exist_ok=True)
            local_file.write_bytes(flat_png())
            image = ComplaintImage.objects.create(
                complaint=complaint,
                kind=ImageKind.CITIZEN,
                image=legacy_name,
                uploaded_by=self.citizen,
                content_type="image/png",
            )

            call_command("migrate_evidence_to_supabase", stdout=io.StringIO())

            self.assertIn(legacy_name, self.bucket.objects)
            self.assertTrue(local_file.is_file(), "local evidence must never be deleted silently")
            self.assertTrue(ComplaintImage.objects.filter(pk=image.pk).exists())

            call_command("migrate_evidence_to_supabase", "--delete-local", stdout=io.StringIO())

            self.assertFalse(local_file.is_file())
            self.assertTrue(
                ComplaintImage.objects.filter(pk=image.pk).exists(),
                "the database row and its relationship must survive the migration",
            )

    def test_migration_dry_run_writes_nothing(self):
        media_root = tempfile.mkdtemp()
        complaint = self.make_complaint()
        legacy_name = "evidence/2024/02/02/legacy.png"

        with override_settings(MEDIA_ROOT=media_root):
            local_file = Path(media_root) / legacy_name
            local_file.parent.mkdir(parents=True, exist_ok=True)
            local_file.write_bytes(flat_png())
            ComplaintImage.objects.create(
                complaint=complaint,
                kind=ImageKind.CITIZEN,
                image=legacy_name,
                uploaded_by=self.citizen,
            )

            call_command("migrate_evidence_to_supabase", "--dry-run", stdout=io.StringIO())

            self.assertEqual(self.bucket.objects, {})
            self.assertTrue(local_file.is_file())


# --------------------------------------------------------------------------- #
# Development / test fallback: no Supabase credentials configured
# --------------------------------------------------------------------------- #
@override_settings(
    SUPABASE_URL="",
    SUPABASE_SERVICE_ROLE_KEY="",
    SUPABASE_STORAGE_BUCKET=BUCKET,
    EVIDENCE_STORAGE_BACKEND="auto",
    STORAGES=SUPABASE_STORAGES,
    ALLOWED_HOSTS=["testserver", "localhost"],
)
class LocalFilesystemFallbackTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.media_root = tempfile.mkdtemp()
        override = override_settings(MEDIA_ROOT=self.media_root)
        override.enable()
        self.addCleanup(override.disable)
        self.citizen = User.objects.create_citizen(
            email="fallback@example.com", password=TEST_PASSWORD, full_name="Fallback Citizen"
        )

    def test_local_filesystem_is_used_when_supabase_is_not_configured(self):
        self.client.force_authenticate(self.citizen)
        response = self.client.post(
            reverse("complaints:complaint-list"),
            {
                "title": "Broken streetlight outside the school",
                "description": (
                    "The streetlight outside the school has been dark for two weeks and "
                    "children walk home in the dark every evening."
                ),
                "category": "STREETLIGHT",
                "location_text": "School gate",
                "address": "12 Gandhi Street",
                "images": [SimpleUploadedFile("photo.png", flat_png(), content_type="image/png")],
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 201, response.data)

        image = ComplaintImage.objects.get()
        self.assertTrue((Path(self.media_root) / image.image.name).is_file())
        self.assertTrue(response.data["data"]["images"][0]["url"].startswith("http://testserver/media/"))
