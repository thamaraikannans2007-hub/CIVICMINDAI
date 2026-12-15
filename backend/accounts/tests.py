"""Authentication, role separation and password-reset tests."""

import io
import os
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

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


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class BootstrapSuperAdminCommandTests(APITestCase):
    """``manage.py ensure_superadmin`` must be idempotent and deployment safe."""

    EMAIL = "admin.bootstrap@civicmind.gov"
    PASSWORD = "Boot$trap-Pass-1"

    def setUp(self):
        cache.clear()

    # ---- helpers ---------------------------------------------------------- #
    def _environment(self, *, enabled=True, email=None, password=None, rotate=False, name=""):
        return mock.patch.dict(
            os.environ,
            {
                "BOOTSTRAP_SUPERADMIN_ENABLED": "true" if enabled else "false",
                "BOOTSTRAP_SUPERADMIN_EMAIL": self.EMAIL if email is None else email,
                "BOOTSTRAP_SUPERADMIN_PASSWORD": self.PASSWORD if password is None else password,
                "BOOTSTRAP_SUPERADMIN_ROTATE_PASSWORD": "true" if rotate else "false",
                "BOOTSTRAP_SUPERADMIN_NAME": name,
            },
            clear=False,
        )

    def _run(self, **options) -> str:
        output = io.StringIO()
        with self._environment(**options):
            call_command("ensure_superadmin", stdout=output)
        return output.getvalue()

    def _login(self, email: str, password: str):
        return self.client.post(
            reverse("accounts:officer-login"), {"email": email, "password": password}, format="json"
        )

    # ---- 1. fresh database ------------------------------------------------ #
    def test_fresh_database_creates_super_admin(self):
        output = self._run()
        user = User.objects.get(email=self.EMAIL)
        self.assertEqual(user.role, Role.SUPER_ADMIN)
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.officer_id.startswith("SADM-"))
        self.assertTrue(user.check_password(self.PASSWORD))
        self.assertNotEqual(user.password, self.PASSWORD)
        self.assertTrue(user.password.startswith("pbkdf2_"), "the password must be hashed")
        self.assertIn("created", output)
        self.assertNotIn(self.PASSWORD, output, "the command must never print the password")

    # ---- 2. no duplicates ------------------------------------------------- #
    def test_existing_super_admin_is_not_duplicated_or_rehashed(self):
        self._run()
        first_hash = User.objects.get(email=self.EMAIL).password

        output = self._run()

        self.assertEqual(User.objects.filter(email=self.EMAIL).count(), 1)
        user = User.objects.get(email=self.EMAIL)
        self.assertEqual(user.password, first_hash, "an unchanged password must not be re-hashed")
        self.assertTrue(user.check_password(self.PASSWORD))
        self.assertIn("repaired", output)
        self.assertNotIn(self.PASSWORD, output)

    def test_concurrent_duplicate_cannot_be_created(self):
        # A pre-existing row for the designated address is repaired, never duplicated.
        User.objects.create_officer(
            email=self.EMAIL,
            password="Other-Pass-99",
            full_name="Placeholder",
            department=Department.objects.create(code="SANITATION", name="Sanitation"),
        )
        self._run()
        self.assertEqual(User.objects.filter(email=self.EMAIL).count(), 1)

    # ---- 3. wrong role, scoped to the designated account ------------------ #
    def test_wrong_role_is_corrected_only_for_the_designated_account(self):
        sanitation = Department.objects.create(code="SANITATION", name="Sanitation")
        designated = User.objects.create_officer(
            email=self.EMAIL,
            password="Other-Pass-99",
            full_name="Existing Officer",
            department=sanitation,
        )
        unrelated = User.objects.create_officer(
            email="untouched.officer@civicmind.gov",
            password="Other-Pass-99",
            full_name="Untouched Officer",
            department=sanitation,
        )
        unrelated_hash = unrelated.password

        self._run()

        designated.refresh_from_db()
        unrelated.refresh_from_db()
        self.assertEqual(designated.role, Role.SUPER_ADMIN)
        self.assertTrue(designated.is_staff and designated.is_superuser and designated.is_active)
        self.assertTrue(designated.check_password(self.PASSWORD))

        self.assertEqual(unrelated.role, Role.OFFICER)
        self.assertFalse(unrelated.is_staff)
        self.assertFalse(unrelated.is_superuser)
        self.assertEqual(unrelated.password, unrelated_hash, "unrelated accounts must not be touched")
        self.assertTrue(unrelated.check_password("Other-Pass-99"))

    # ---- disabled / misconfigured ---------------------------------------- #
    def test_disabled_bootstrap_does_nothing(self):
        output = self._run(enabled=False)
        self.assertFalse(User.objects.filter(email=self.EMAIL).exists())
        self.assertIn("disabled", output)

    def test_missing_email_is_a_clear_failure(self):
        with self.assertRaises(CommandError):
            self._run(email="")

    def test_missing_password_cannot_create_an_account(self):
        with self.assertRaises(CommandError):
            self._run(password="")
        self.assertFalse(User.objects.filter(email=self.EMAIL).exists())

    def test_existing_account_is_repaired_without_a_password(self):
        user = User.objects.create_superuser(
            email=self.EMAIL, password="Placeholder-Pass-1", full_name="Existing Admin"
        )
        user.set_unusable_password()
        user.is_active = False
        user.role = Role.CITIZEN
        user.save()

        self._run(password="")

        user.refresh_from_db()
        self.assertEqual(user.role, Role.SUPER_ADMIN)
        self.assertTrue(user.is_active and user.is_staff and user.is_superuser)
        self.assertFalse(user.has_usable_password(), "no password in the environment means no change")

    # ---- 4-7. every government role can sign in --------------------------- #
    def test_super_admin_login_succeeds_with_role_claims(self):
        self._run()
        response = self._login(self.EMAIL, self.PASSWORD)
        self.assertEqual(response.status_code, 200, response.data)
        payload = response.data["data"]
        self.assertEqual(payload["user"]["role"], Role.SUPER_ADMIN)
        self.assertTrue(payload["access"] and payload["refresh"])
        claims = AccessToken(payload["access"])
        self.assertEqual(claims["role"], Role.SUPER_ADMIN)
        self.assertEqual(claims["email"], self.EMAIL)

    def test_department_admin_and_officer_login_succeed(self):
        sanitation = Department.objects.create(code="SANITATION", name="Sanitation")
        User.objects.create_officer(
            email="dept.admin@civicmind.gov",
            password="Dept-Admin-Pass-1",
            full_name="Department Admin",
            department=sanitation,
            role=Role.DEPARTMENT_ADMIN,
        )
        User.objects.create_officer(
            email="field.officer@civicmind.gov",
            password="Field-Officer-Pass-1",
            full_name="Field Officer",
            department=sanitation,
        )

        admin_response = self._login("dept.admin@civicmind.gov", "Dept-Admin-Pass-1")
        self.assertEqual(admin_response.status_code, 200, admin_response.data)
        self.assertEqual(admin_response.data["data"]["user"]["role"], Role.DEPARTMENT_ADMIN)

        officer_response = self._login("field.officer@civicmind.gov", "Field-Officer-Pass-1")
        self.assertEqual(officer_response.status_code, 200, officer_response.data)
        self.assertEqual(officer_response.data["data"]["user"]["role"], Role.OFFICER)

    def test_wrong_password_still_fails_after_bootstrap(self):
        self._run()
        response = self._login(self.EMAIL, "not-the-password")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Incorrect email or password", str(response.data))

    # ---- 8-10. persistence, password change, redeploy --------------------- #
    def test_rotating_the_environment_password_updates_the_login(self):
        self._run()
        self._run(password="Rotated-Boot-Pass-2")

        self.assertEqual(self._login(self.EMAIL, "Rotated-Boot-Pass-2").status_code, 200)
        self.assertEqual(self._login(self.EMAIL, self.PASSWORD).status_code, 400)

    def test_in_app_password_change_survives_a_redeploy_without_bootstrap_password(self):
        self._run()
        user = User.objects.get(email=self.EMAIL)
        self.client.force_authenticate(user)
        changed = self.client.post(
            reverse("accounts:password-change"),
            {"current_password": self.PASSWORD, "new_password": "Chosen-By-Admin-9"},
            format="json",
        )
        self.assertEqual(changed.status_code, 200, changed.data)

        # Redeploy: the bootstrap secret has been cleared, so only flags are enforced.
        self._run(password="")

        self.assertEqual(self._login(self.EMAIL, "Chosen-By-Admin-9").status_code, 200)
        self.assertEqual(self._login(self.EMAIL, self.PASSWORD).status_code, 400)

    def test_redeploy_keeps_existing_citizens_and_officers(self):
        sanitation = Department.objects.create(code="SANITATION", name="Sanitation")
        citizen = User.objects.create_citizen(
            email="kept.citizen@example.com", password="Citizen-Pass-1", full_name="Kept Citizen"
        )
        officer = User.objects.create_officer(
            email="kept.officer@civicmind.gov",
            password="Officer-Pass-1",
            full_name="Kept Officer",
            department=sanitation,
        )

        self._run()
        self._run()

        citizen.refresh_from_db()
        officer.refresh_from_db()
        self.assertEqual(citizen.role, Role.CITIZEN)
        self.assertTrue(citizen.check_password("Citizen-Pass-1"))
        self.assertEqual(officer.role, Role.OFFICER)
        self.assertTrue(officer.check_password("Officer-Pass-1"))
        self.assertTrue(self._login("kept.officer@civicmind.gov", "Officer-Pass-1").status_code == 200)
