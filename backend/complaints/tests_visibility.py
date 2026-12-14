"""Regression tests: a citizen complaint must show up in the government officer portal.

The bug: a complaint submitted from the citizen portal was routed by the AI to the
department that owns the problem, but officers could only ever *see* complaints that
belonged to their own department — so the officer a user happened to log in as saw an
empty portal and concluded the complaint had not been recorded.
"""

from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from complaints.models import Complaint
from core.constants import ComplaintStatus, DepartmentCode
from departments.models import Department


class OfficerComplaintVisibilityTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.road = Department.objects.create(
            code=DepartmentCode.ROAD_MAINTENANCE, name="Road Maintenance"
        )
        cls.electricity = Department.objects.create(
            code=DepartmentCode.ELECTRICITY, name="Electricity"
        )
        cls.citizen = User.objects.create_citizen(
            email="reporter@example.com", password="StrongPass!234", full_name="Reporter"
        )
        cls.road_officer = User.objects.create_officer(
            email="road.officer@civicmind.gov",
            password="StrongPass!234",
            full_name="Road Officer",
            department=cls.road,
        )
        cls.electricity_officer = User.objects.create_officer(
            email="power.officer@civicmind.gov",
            password="StrongPass!234",
            full_name="Power Officer",
            department=cls.electricity,
        )

    def make_routed_complaint(self, department, title="Deep pothole near the school gate"):
        return Complaint.objects.create(
            citizen=self.citizen,
            title=title,
            description="A large pothole is blocking the school gate and children have fallen.",
            category="ROAD_AND_POTHOLE",
            location_text="School gate",
            address="12 Gandhi Street",
            department=department,
            status=ComplaintStatus.DEPARTMENT_ASSIGNED,
        )

    def listed_codes(self, user):
        self.client.force_authenticate(user)
        response = self.client.get(reverse("complaints:complaint-list"), {"page_size": 50})
        self.assertEqual(response.status_code, 200, response.data)
        return [item["complaint_id"] for item in response.data["data"]]

    def test_complaint_appears_in_the_portal_of_an_officer_from_another_department(self):
        complaint = self.make_routed_complaint(self.road)
        self.assertIn(
            complaint.complaint_id,
            self.listed_codes(self.electricity_officer),
            "A complaint submitted by a citizen must be visible in the officer portal.",
        )

    def test_complaint_appears_in_the_portal_of_the_owning_department(self):
        complaint = self.make_routed_complaint(self.road)
        self.assertIn(complaint.complaint_id, self.listed_codes(self.road_officer))

    def test_visibility_does_not_grant_action_outside_the_department(self):
        complaint = self.make_routed_complaint(self.road)
        self.client.force_authenticate(self.electricity_officer)
        response = self.client.post(reverse("complaints:complaint-accept", args=[complaint.pk]))
        self.assertEqual(
            response.status_code,
            403,
            "An officer must never be able to action another department's complaint.",
        )
        complaint.refresh_from_db()
        self.assertEqual(complaint.status, ComplaintStatus.DEPARTMENT_ASSIGNED)
        self.assertIsNone(complaint.assigned_officer_id)
