"""Authentication, role separation and password-reset tests."""

from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import PasswordResetToken, User
from core.constants import Role
from departments.models import Department


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class CitizenAuthTests(APITestCase):
    def test_registration_creates_citizen_with_hashed_password(self):
        response = self.client.post(
            reverse("accounts:citizen-register"),
            {
                "full_name": "Test Citizen",
                "email": "Test@Example.com",
                "mobile": "+91 98765 43210",
                "password": "StrongPass!234",
                "password_confirm": "StrongPass!234",
                "address": "1 Test Street",
                "city": "Chennai",
                "ward": "Ward 1",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data["success"])
        user = User.objects.get(email="test@example.com")
        self.assertEqual(user.role, Role.CITIZEN)
        self.assertNotEqual(user.password, "StrongPass!234")
        self.assertTrue(user.check_password("StrongPass!234"))
        self.assertIn("access", response.data["data"])

    def test_duplicate_email_rejected(self):
        User.objects.create_citizen(email="dup@example.com", password="StrongPass!234", full_name="Dup User")
        response = self.client.post(
            reverse("accounts:citizen-register"),
            {
                "full_name": "Another User",
                "email": "dup@example.com",
                "password": "StrongPass!234",
                "password_confirm": "StrongPass!234",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["success"])
        self.assertEqual(response.data["error"]["code"], "validation_error")

    def test_login_and_wrong_password(self):
        User.objects.create_citizen(email="login@example.com", password="StrongPass!234", full_name="Login User")
        ok_response = self.client.post(
            reverse("accounts:citizen-login"),
            {"email": "login@example.com", "password": "StrongPass!234"},
            format="json",
        )
        self.assertEqual(ok_response.status_code, 200, ok_response.data)
        self.assertEqual(ok_response.data["data"]["user"]["role"], Role.CITIZEN)

        bad_response = self.client.post(
            reverse("accounts:citizen-login"),
            {"email": "login@example.com", "password": "wrong-password"},
            format="json",
        )
        self.assertEqual(bad_response.status_code, 400)
        self.assertIn("Incorrect email or password", str(bad_response.data))

    def test_citizen_cannot_use_officer_portal(self):
        User.objects.create_citizen(email="citizen@example.com", password="StrongPass!234", full_name="Citizen")
        response = self.client.post(
            reverse("accounts:officer-login"),
            {"email": "citizen@example.com", "password": "StrongPass!234"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("not available for your account type", str(response.data))

    def test_inactive_officer_cannot_login(self):
        department = Department.objects.create(code="SANITATION", name="Sanitation Department")
        User.objects.create_officer(
            email="inactive@civicmind.gov",
            password="StrongPass!234",
            full_name="Inactive Officer",
            department=department,
            is_active=False,
        )
        response = self.client.post(
            reverse("accounts:officer-login"),
            {"email": "inactive@civicmind.gov", "password": "StrongPass!234"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("inactive", str(response.data).lower())

    def test_password_reset_flow(self):
        user = User.objects.create_citizen(
            email="reset@example.com", password="StrongPass!234", full_name="Reset User"
        )
        response = self.client.post(
            reverse("accounts:password-forgot"), {"email": "reset@example.com"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        record = PasswordResetToken.objects.get(user=user)
        self.assertIsNone(record.used_at)

        # The raw token is only in the email; simulate what the user would use.
        raw_token = self._extract_token(mail.outbox[0].body)
        reset = self.client.post(
            reverse("accounts:password-reset"),
            {"token": raw_token, "new_password": "BrandNewPass!99"},
            format="json",
        )
        self.assertEqual(reset.status_code, 200, reset.data)
        user.refresh_from_db()
        self.assertTrue(user.check_password("BrandNewPass!99"))

        # Tokens are single use.
        again = self.client.post(
            reverse("accounts:password-reset"),
            {"token": raw_token, "new_password": "AnotherPass!77"},
            format="json",
        )
        self.assertEqual(again.status_code, 400)

    def test_forgot_password_does_not_leak_account_existence(self):
        response = self.client.post(
            reverse("accounts:password-forgot"), {"email": "nobody@example.com"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("If an account exists", response.data["data"]["detail"])

    @staticmethod
    def _extract_token(body: str) -> str:
        for line in body.splitlines():
            if "token=" in line:
                return line.split("token=")[1].strip()
        raise AssertionError("No token found in the reset email")


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class OfficerSelfRegistrationTests(APITestCase):
    """Self-service government profile creation from the officer login page."""

    def setUp(self):
        cache.clear()
        self.department = Department.objects.create(code="SANITATION", name="Sanitation Department")
        self.payload = {
            "full_name": "Ravi Kumar",
            "email": "Ravi.Officer@civicmind.gov",
            "mobile": "+91 98765 43210",
            "department": self.department.id,
            "designation": "Field Officer",
            "contact_phone": "",
            "password": "StrongPass!234",
            "password_confirm": "StrongPass!234",
        }

    def test_self_registration_creates_active_officer_who_can_sign_in(self):
        response = self.client.post(reverse("accounts:officer-register"), self.payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data["success"])
        user = User.objects.get(email="ravi.officer@civicmind.gov")
        self.assertEqual(user.role, Role.OFFICER)
        self.assertEqual(user.department, self.department)
        self.assertTrue(user.is_active)
        self.assertTrue(user.officer_id.startswith("OFC-"))
        self.assertTrue(user.check_password("StrongPass!234"))
        self.assertIn("access", response.data["data"])

        # The new profile can use the government portal immediately.
        login = self.client.post(
            reverse("accounts:officer-login"),
            {"email": "ravi.officer@civicmind.gov", "password": "StrongPass!234"},
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)
        self.assertEqual(login.data["data"]["user"]["department"], self.department.id)

    def test_administrative_roles_cannot_be_self_granted(self):
        payload = {**self.payload, "role": Role.SUPER_ADMIN, "is_active": False}
        response = self.client.post(reverse("accounts:officer-register"), payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(email="ravi.officer@civicmind.gov")
        self.assertEqual(user.role, Role.OFFICER)
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_unknown_or_inactive_department_rejected(self):
        unknown = self.client.post(
            reverse("accounts:officer-register"), {**self.payload, "department": 999999}, format="json"
        )
        self.assertEqual(unknown.status_code, 400)
        self.assertIn("department", str(unknown.data))

        self.department.is_active = False
        self.department.save(update_fields=["is_active"])
        inactive = self.client.post(reverse("accounts:officer-register"), self.payload, format="json")
        self.assertEqual(inactive.status_code, 400)
        self.assertIn("department", str(inactive.data))
        self.assertFalse(User.objects.filter(email="ravi.officer@civicmind.gov").exists())

    def test_duplicate_email_and_password_mismatch_rejected(self):
        User.objects.create_citizen(
            email="ravi.officer@civicmind.gov", password="StrongPass!234", full_name="Existing User"
        )
        duplicate = self.client.post(reverse("accounts:officer-register"), self.payload, format="json")
        self.assertEqual(duplicate.status_code, 400)
        self.assertIn("already exists", str(duplicate.data))

        mismatch = self.client.post(
            reverse("accounts:officer-register"),
            {**self.payload, "email": "other@civicmind.gov", "password_confirm": "DifferentPass!99"},
            format="json",
        )
        self.assertEqual(mismatch.status_code, 400)
        self.assertIn("Passwords do not match", str(mismatch.data))
        self.assertFalse(User.objects.filter(email="other@civicmind.gov").exists())

    @override_settings(ALLOW_OFFICER_SELF_REGISTRATION=False)
    def test_closed_registration_is_rejected(self):
        response = self.client.post(reverse("accounts:officer-register"), self.payload, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["error"]["code"], "registration_disabled")
        self.assertFalse(User.objects.filter(email="ravi.officer@civicmind.gov").exists())

    def test_options_endpoint_is_public_and_lists_active_departments(self):
        Department.objects.create(code="ROAD_MAINTENANCE", name="Road Maintenance", is_active=False)
        response = self.client.get(reverse("accounts:officer-register-options"))
        self.assertEqual(response.status_code, 200, response.data)
        data = response.data["data"]
        self.assertTrue(data["self_registration_enabled"])
        self.assertEqual([item["name"] for item in data["departments"]], ["Sanitation Department"])


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class MultiDepartmentAccountTests(APITestCase):
    """One government email and password can handle several departments."""

    def setUp(self):
        cache.clear()
        self.roads = Department.objects.create(code="ROAD_MAINTENANCE", name="Road Maintenance Department")
        self.water = Department.objects.create(code="WATER_SUPPLY", name="Water Supply Department")
        self.sanitation = Department.objects.create(code="SANITATION", name="Sanitation Department")

    def register(self, **overrides):
        payload = {
            "full_name": "Multi Department Officer",
            "email": "multi@civicmind.gov",
            "department": self.roads.id,
            "departments": [self.roads.id, self.water.id],
            "designation": "Field Officer",
            "password": "StrongPass!234",
            "password_confirm": "StrongPass!234",
        }
        payload.update(overrides)
        return self.client.post(reverse("accounts:officer-register"), payload, format="json")

    def test_registration_stores_every_selected_department(self):
        response = self.register()
        self.assertEqual(response.status_code, 201, response.data)

        user = User.objects.get(email="multi@civicmind.gov")
        self.assertEqual(set(user.scoped_department_ids()), {self.roads.id, self.water.id})
        self.assertTrue(user.can_access_department(self.water.id))
        self.assertFalse(user.can_access_department(self.sanitation.id))

        self.assertEqual(response.data["data"]["user"]["department"], self.roads.id)
        self.assertEqual(
            set(response.data["data"]["user"]["departments"]), {self.roads.id, self.water.id}
        )

        # The same email and password opens both departments in one session.
        self.client.force_authenticate(None)
        login = self.client.post(
            reverse("accounts:officer-login"),
            {"email": "multi@civicmind.gov", "password": "StrongPass!234"},
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)
        self.assertEqual(
            set(login.data["data"]["user"]["department_names"]),
            {"Road Maintenance Department", "Water Supply Department"},
        )

    def test_inactive_department_cannot_be_added(self):
        self.water.is_active = False
        self.water.save(update_fields=["is_active"])
        response = self.register(email="bad@civicmind.gov")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(email="bad@civicmind.gov").exists())

    def test_primary_department_alone_still_works(self):
        response = self.register(email="single@civicmind.gov", departments=[])
        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(email="single@civicmind.gov")
        self.assertEqual(user.scoped_department_ids(), [self.roads.id])
