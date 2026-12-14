"""Seed departments, staff accounts and a realistic set of complaints.

Every seeded complaint goes through the real workflow (AI processing, routing,
assignment, evidence, verification) so the dashboards show genuine data.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import cv2
from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from ai_services.services import ComplaintAIService
from complaints import services as workflow
from complaints.models import Complaint, ComplaintImage
from core.constants import ComplaintCategory, DepartmentCode, ImageKind, Role
from departments.models import Department
from image_verification import synthetic
from image_verification.models import ResolutionEvidence
from image_verification.pipeline import VerificationService

DEPARTMENTS = {
    DepartmentCode.MUNICIPAL_CORPORATION: "Municipal Corporation",
    DepartmentCode.ROAD_MAINTENANCE: "Road Maintenance Department",
    DepartmentCode.WATER_SUPPLY: "Water Supply Department",
    DepartmentCode.SANITATION: "Sanitation Department",
    DepartmentCode.ELECTRICITY: "Electricity Department",
    DepartmentCode.DRAINAGE: "Drainage Department",
    DepartmentCode.PUBLIC_HEALTH: "Public Health Department",
}

CITIZENS = [
    ("Ananya Sharma", "ananya@example.com", "Chennai", "Ward 12", "12 Gandhi Street"),
    ("Rahul Verma", "rahul@example.com", "Chennai", "Ward 7", "45 Nehru Road"),
    ("Meera Iyer", "meera@example.com", "Chennai", "Ward 4", "8 Lake View Colony"),
]

OFFICERS = [
    ("Suresh Kumar", "suresh.officer@civicmind.gov", DepartmentCode.ROAD_MAINTENANCE, "Assistant Engineer"),
    ("Priya Raman", "priya.officer@civicmind.gov", DepartmentCode.SANITATION, "Sanitary Inspector"),
    ("Arjun Nair", "arjun.officer@civicmind.gov", DepartmentCode.DRAINAGE, "Junior Engineer"),
    ("Fatima Sheikh", "fatima.officer@civicmind.gov", DepartmentCode.ELECTRICITY, "Section Officer"),
    ("Vikram Rao", "vikram.officer@civicmind.gov", DepartmentCode.WATER_SUPPLY, "Assistant Engineer"),
]

SAMPLE_COMPLAINTS = [
    (
        "Deep pothole near the school gate",
        "There is a huge pothole right in front of the primary school entrance. Two children on a bicycle "
        "fell yesterday and one has a knee injury. During rain the hole fills with water and vehicles swerve "
        "into the wrong lane. Around 60 families use this road every morning.",
        ComplaintCategory.ROAD_AND_POTHOLE,
        "School gate, Gandhi Street",
        "12 Gandhi Street, near the primary school",
        "Ward 12",
        13.0827,
        80.2707,
    ),
    (
        "Garbage not collected for five days",
        "Garbage has not been collected from our lane for five days. The community bin is overflowing and "
        "waste is spread across the footpath. The smell is unbearable and stray dogs are tearing the bags. "
        "About 30 families live in this lane.",
        ComplaintCategory.GARBAGE_MANAGEMENT,
        "Community bin, Lake View Colony",
        "8 Lake View Colony, second cross street",
        "Ward 4",
        13.0678,
        80.2750,
    ),
    (
        "Sewage overflowing on the road",
        "The storm water drain in front of our building is blocked and sewage is overflowing onto the road. "
        "Children walk through it to reach the bus stop. There is a strong smell and mosquitoes have increased. "
        "Please clear the drain urgently.",
        ComplaintCategory.DRAINAGE_AND_SEWAGE,
        "Nehru Road, opposite bus stop",
        "45 Nehru Road, ground floor block",
        "Ward 7",
        13.0500,
        80.2825,
    ),
    (
        "Street light not working for two weeks",
        "The street light in front of our house has not been working for two weeks. The lane is completely dark "
        "after 7 pm and women are afraid to walk. There was a chain snatching attempt last Friday.",
        ComplaintCategory.STREETLIGHT,
        "Rose Street corner",
        "22 Rose Street",
        "Ward 7",
        13.0512,
        80.2810,
    ),
    (
        "Live wire hanging over the footpath",
        "A live electric wire is hanging low over the footpath after the storm. It is touching the compound wall "
        "and children are walking right under it. This is extremely dangerous and needs immediate attention.",
        ComplaintCategory.ELECTRICITY_INFRASTRUCTURE,
        "Market Road, near the temple",
        "3 Market Road",
        "Ward 12",
        13.0801,
        80.2740,
    ),
    (
        "No water supply for two days",
        "Our street has had no water supply for two days. Around 25 families are buying cans from private tankers. "
        "The pipeline was dug up for repair work last week and the valve was never reopened.",
        ComplaintCategory.WATER_SUPPLY,
        "Gandhi Street main line",
        "12 Gandhi Street, block B",
        "Ward 12",
        13.0829,
        80.2712,
    ),
]


class Command(BaseCommand):
    help = "Create departments, demo accounts and end-to-end demo complaints."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete demo complaints and accounts first.")
        parser.add_argument("--password", default="Civic@12345", help="Password for every demo account.")

    def handle(self, *args, **options):
        password = options["password"]
        if options["reset"]:
            self._reset()

        departments = self._departments()
        admin = self._super_admin(password, departments)
        officers = self._officers(password, departments)
        citizens = self._citizens(password)

        self._complaints(citizens, officers, departments)

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write(
            f"  Super Admin : {admin.email} / {password}\n"
            f"  Officer     : {officers[0].email} / {password}\n"
            f"  Citizen     : {citizens[0].email} / {password}"
        )

    # ---- helpers ---------------------------------------------------------- #
    def _reset(self):
        Complaint.objects.all().delete()
        User.objects.filter(email__in=[c[1] for c in CITIZENS] + [o[1] for o in OFFICERS]).delete()
        self.stdout.write("Removed previous demo complaints and accounts.")

    def _departments(self) -> dict:
        departments = {}
        for code, name in DEPARTMENTS.items():
            department, _ = Department.objects.get_or_create(
                code=code,
                defaults={
                    "name": name,
                    "description": f"{name} handles the corresponding civic complaints.",
                    "contact_email": f"{code.lower()}@civicmind.gov",
                    "contact_phone": "+91 44 4000 1000",
                    "head_name": "Municipal Commissioner",
                },
            )
            departments[code] = department
        return departments

    def _super_admin(self, password, departments):
        admin, created = User.objects.get_or_create(
            email="superadmin@civicmind.gov",
            defaults={
                "full_name": "Civic Mind Super Admin",
                "role": Role.SUPER_ADMIN,
                "is_staff": True,
                "is_superuser": True,
                "designation": "System Administrator",
                "officer_id": "SADM-0001",
                "is_active": True,
            },
        )
        if created:
            admin.set_password(password)
            admin.save()
        return admin

    def _officers(self, password, departments) -> list:
        created_officers = []
        for index, (name, email, code, designation) in enumerate(OFFICERS, start=1):
            officer, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": name,
                    "role": Role.OFFICER,
                    "department": departments[code],
                    "designation": designation,
                    "officer_id": f"OFC-{index:04d}",
                    "contact_phone": "+91 90000 0000" + str(index),
                    "is_active": True,
                },
            )
            if created:
                officer.set_password(password)
                officer.save()
            created_officers.append(officer)

        # One department administrator for the sanitation department.
        dept_admin, created = User.objects.get_or_create(
            email="sanitation.admin@civicmind.gov",
            defaults={
                "full_name": "Deepa Menon",
                "role": Role.DEPARTMENT_ADMIN,
                "department": departments[DepartmentCode.SANITATION],
                "designation": "Department Administrator",
                "officer_id": "DADM-0001",
                "is_active": True,
            },
        )
        if created:
            dept_admin.set_password(password)
            dept_admin.save()
        return created_officers

    def _citizens(self, password) -> list:
        citizens = []
        for name, email, city, ward, address in CITIZENS:
            citizen, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": name,
                    "role": Role.CITIZEN,
                    "city": city,
                    "ward": ward,
                    "address": address,
                    "mobile": "+91 98840 1111" + str(len(citizens)),
                },
            )
            if created:
                citizen.set_password(password)
                citizen.save()
            citizens.append(citizen)
        return citizens

    def _complaints(self, citizens, officers, departments):
        from ai_services.classifier import CategoryClassifierService

        if not CategoryClassifierService.instance().ready:
            self.stdout.write(
                self.style.WARNING(
                    "AI models are not trained; complaints will be created without AI routing.\n"
                    "Run: python manage.py train_ai_models"
                )
            )

        for index, sample in enumerate(SAMPLE_COMPLAINTS):
            title, description, category, location, address, ward, latitude, longitude = sample
            if Complaint.objects.filter(title=title).exists():
                continue
            citizen = citizens[index % len(citizens)]
            complaint = Complaint.objects.create(
                citizen=citizen,
                title=title,
                description=description,
                category=category,
                category_source="CITIZEN",
                location_text=location,
                address=address,
                ward=ward,
                latitude=latitude,
                longitude=longitude,
                incident_at=timezone.now() - timezone.timedelta(days=index),
            )
            complaint.record_status("SUBMITTED", actor=citizen, note="Demo complaint submitted.")
            self._attach_citizen_photo(complaint, category)

            if CategoryClassifierService.instance().ready:
                ComplaintAIService.process(complaint)
                complaint.refresh_from_db()

            self._advance_demo(complaint, officers, departments)

    def _attach_citizen_photo(self, complaint, category):
        before, _after = synthetic.make_pair(
            category, resolved=False, seed=abs(hash(complaint.title)) % 10000
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "before.png"
            cv2.imwrite(str(path), cv2.cvtColor(before, cv2.COLOR_RGB2BGR))
            with open(path, "rb") as handle:
                image = ComplaintImage(
                    complaint=complaint,
                    kind=ImageKind.CITIZEN,
                    uploaded_by=complaint.citizen,
                    caption="Original complaint photograph",
                    content_type="image/png",
                )
                image.image.save("citizen.png", File(handle), save=True)

    def _advance_demo(self, complaint, officers, departments):
        """Move the first few complaints further along the real lifecycle."""
        from ai_services.classifier import CategoryClassifierService

        if not CategoryClassifierService.instance().ready:
            return

        department = complaint.department
        if department is None:
            return
        officer = next((o for o in officers if o.department_id == department.id), None)
        if officer is None:
            return

        if complaint.pk % 3 == 0:
            workflow.assign_officer(complaint, officer, reason="Demo assignment")
            workflow.accept_complaint(complaint, officer=officer)
            workflow.start_investigation(complaint, officer=officer, note="Site inspected.")
            workflow.add_remark(complaint, officer=officer, body="Crew scheduled for tomorrow morning.")

        if complaint.pk % 2 == 0:
            before, after = synthetic.make_pair(
                complaint.category, resolved=True, seed=abs(hash(complaint.title)) % 10000
            )
            images = []
            with tempfile.TemporaryDirectory() as temp_dir:
                path = Path(temp_dir) / "after.png"
                cv2.imwrite(str(path), cv2.cvtColor(after, cv2.COLOR_RGB2BGR))
                with open(path, "rb") as handle:
                    image = ComplaintImage(
                        complaint=complaint,
                        kind=ImageKind.RESOLUTION,
                        uploaded_by=officer,
                        caption="Completed work",
                        content_type="image/png",
                    )
                    image.image.save("resolution.png", File(handle), save=True)
                    images.append(image)

            if complaint.status in ("INVESTIGATION",):
                evidence = ResolutionEvidence.objects.create(
                    complaint=complaint,
                    officer=officer,
                    description="The reported issue has been cleared and the site cleaned.",
                )
                evidence.images.set(images)
                workflow.submit_resolution(
                    complaint,
                    officer=officer,
                    description="The reported issue has been cleared and the site cleaned.",
                    images=images,
                )
                try:
                    run = VerificationService.verify(complaint, evidence=evidence)
                    if complaint.status == "RESOLUTION_SUBMITTED":
                        workflow.transition(
                            complaint,
                            "AI_VERIFIED",
                            actor=officer,
                            note=f"AI verification: {run.get_status_display()} ({run.confidence:.0%}).",
                            notify=False,
                        )
                    if run.status in ("LIKELY_RESOLVED", "VERIFIED_RESOLVED"):
                        workflow.approve_resolution(
                            complaint, officer=officer, note="Verified on site by the officer."
                        )
                except Exception as exc:  # noqa: BLE001
                    self.stdout.write(self.style.WARNING(f"Verification skipped: {exc}"))
