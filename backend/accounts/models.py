"""Unified account model with role based access control."""

from __future__ import annotations

import secrets

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

from core.constants import Role
from core.models import TimeStampedModel

MOBILE_VALIDATOR = RegexValidator(
    r"^[0-9+\-\s()]{7,20}$", "Enter a valid mobile number (7-20 digits, may include +, -, spaces)."
)


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.full_clean(exclude=["password"])
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("role", Role.CITIZEN)
        return self._create(email, password, **extra)

    def create_citizen(self, email, password=None, **extra):
        extra["role"] = Role.CITIZEN
        return self._create(email, password, **extra)

    def create_officer(self, email, password=None, **extra):
        extra.setdefault("role", Role.OFFICER)
        if extra["role"] == Role.CITIZEN:
            raise ValueError("Government accounts cannot use the citizen role.")
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.update(role=Role.SUPER_ADMIN, is_staff=True, is_superuser=True, is_active=True)
        return self._create(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    """Citizens and government officers share one table but never one portal."""

    email = models.EmailField(unique=True, db_index=True)
    full_name = models.CharField(max_length=150)
    mobile = models.CharField(max_length=20, validators=[MOBILE_VALIDATOR], blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CITIZEN, db_index=True)

    # citizen profile
    address = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100, blank=True, db_index=True)
    ward = models.CharField(max_length=50, blank=True)

    # government profile
    department = models.ForeignKey(
        "departments.Department",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="officers",
    )
    #: Every department this account works for. One government login can cover
    #: several departments; ``department`` above stays the primary one.
    departments = models.ManyToManyField(
        "departments.Department",
        blank=True,
        related_name="staff_members",
        help_text="Additional departments this government account can work on.",
    )
    officer_id = models.CharField(max_length=30, blank=True, db_index=True)
    designation = models.CharField(max_length=120, blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)

    is_active = models.BooleanField(default=True, db_index=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = ["full_name"]

    class Meta:
        ordering = ["-date_joined"]
        indexes = [
            models.Index(fields=["role", "is_active"]),
            models.Index(fields=["department", "role"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["officer_id"],
                condition=models.Q(officer_id__gt=""),
                name="unique_non_empty_officer_id",
            ),
            models.CheckConstraint(
                condition=models.Q(role="CITIZEN") | models.Q(department__isnull=False) | models.Q(role="SUPER_ADMIN"),
                name="government_accounts_need_department",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.full_name} <{self.email}> ({self.role})"

    def save(self, *args, **kwargs):
        self.email = self.email.lower().strip()
        if self.role == Role.CITIZEN:
            self.department = None
            self.officer_id = ""
        super().save(*args, **kwargs)
        if self.role == Role.CITIZEN and self.departments.exists():
            self.departments.clear()

    # ---- role helpers ---------------------------------------------------- #
    @property
    def is_citizen(self) -> bool:
        return self.role == Role.CITIZEN

    @property
    def is_government(self) -> bool:
        return self.role in (Role.OFFICER, Role.DEPARTMENT_ADMIN, Role.SUPER_ADMIN)

    @property
    def is_super_admin(self) -> bool:
        return self.role == Role.SUPER_ADMIN

    @property
    def is_department_admin(self) -> bool:
        return self.role in (Role.DEPARTMENT_ADMIN, Role.SUPER_ADMIN)

    @property
    def display_name(self) -> str:
        return self.full_name or self.email.split("@")[0]

    def can_access_department(self, department_id) -> bool:
        if self.role == Role.SUPER_ADMIN:
            return True
        if department_id is None:
            # Unassigned cases stay visible to every government account.
            return True
        return int(department_id) in self.scoped_department_ids()

    def scoped_department_ids(self) -> list[int]:
        """Every department id this account may work on (primary + additional)."""
        ids: set[int] = set()
        if self.pk:
            ids.update(self.departments.values_list("id", flat=True))
        if self.department_id:
            ids.add(self.department_id)
        return sorted(ids)

    def all_departments(self):
        """The account's departments as a queryset-friendly list (primary first)."""
        if not self.pk:
            return []
        rows = {department.id: department for department in self.departments.all()}
        if self.department_id and self.department_id not in rows and self.department:
            rows[self.department_id] = self.department
        return sorted(rows.values(), key=lambda department: department.name)


class PasswordResetToken(TimeStampedModel):
    """Single-use, expiring password reset tokens (hashed at rest)."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reset_tokens")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    requested_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @staticmethod
    def hash_token(raw_token: str) -> str:
        import hashlib

        return hashlib.sha256(raw_token.encode()).hexdigest()

    @classmethod
    def issue(cls, user, *, ip=None, ttl_seconds=3600):
        raw = secrets.token_urlsafe(32)
        return raw, cls.objects.create(
            user=user,
            token_hash=cls.hash_token(raw),
            expires_at=timezone.now() + timezone.timedelta(seconds=ttl_seconds),
            requested_ip=ip,
        )

    @property
    def is_valid(self) -> bool:
        return self.used_at is None and self.expires_at > timezone.now()
