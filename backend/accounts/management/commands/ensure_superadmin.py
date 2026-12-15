"""Idempotently ensure the designated bootstrap Super Admin account.

The deployment runs this after ``migrate`` and before the ASGI server starts, so
a fresh database always has a working administrator and a redeploy never
duplicates, resets or deletes existing accounts.

Credentials come from the environment only::

    BOOTSTRAP_SUPERADMIN_ENABLED=true
    BOOTSTRAP_SUPERADMIN_EMAIL=admin@example.gov
    BOOTSTRAP_SUPERADMIN_PASSWORD=<secret>
    BOOTSTRAP_SUPERADMIN_NAME=Civic Mind Super Admin   # optional
    BOOTSTRAP_SUPERADMIN_ROTATE_PASSWORD=false         # optional

Password policy: the environment value is applied when the account is created,
when the stored password does not verify it, or when it is explicitly marked for
rotation. A password that already matches is never re-hashed, so repeated runs
leave the stored hash untouched. To stop managing the password entirely (for
example after changing it in the app), clear BOOTSTRAP_SUPERADMIN_PASSWORD: the
command then enforces only the role and the flags. Passwords are never printed or
logged.
"""

from __future__ import annotations

import logging
import os

from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from accounts.models import User
from core.constants import Role

logger = logging.getLogger("civicmind.auth")

TRUE_VALUES = {"1", "true", "yes", "on"}
DEFAULT_FULL_NAME = "Civic Mind Super Admin"


def env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    return default if value is None or value == "" else value


def env_bool(name: str, default: bool = False) -> bool:
    return env(name, str(default)).strip().lower() in TRUE_VALUES


class Command(BaseCommand):
    help = "Create or repair the bootstrap Super Admin account from environment variables."

    def handle(self, *args, **options):
        if not env_bool("BOOTSTRAP_SUPERADMIN_ENABLED"):
            self.stdout.write(
                "Super Admin bootstrap is disabled (BOOTSTRAP_SUPERADMIN_ENABLED is not true)."
            )
            return

        email = env("BOOTSTRAP_SUPERADMIN_EMAIL").strip().lower()
        password = os.getenv("BOOTSTRAP_SUPERADMIN_PASSWORD") or ""
        name = env("BOOTSTRAP_SUPERADMIN_NAME", DEFAULT_FULL_NAME).strip() or DEFAULT_FULL_NAME
        rotate_password = env_bool("BOOTSTRAP_SUPERADMIN_ROTATE_PASSWORD")

        if not email:
            raise CommandError(
                "BOOTSTRAP_SUPERADMIN_EMAIL must be set when BOOTSTRAP_SUPERADMIN_ENABLED is true."
            )

        user, created = self._ensure(email=email, password=password, name=name, rotate=rotate_password)

        action = "created" if created else "repaired"
        logger.info(
            "Bootstrap Super Admin %s email=%s role=%s active=%s staff=%s superuser=%s",
            action,
            user.email,
            user.role,
            user.is_active,
            user.is_staff,
            user.is_superuser,
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Bootstrap Super Admin {action}: {user.email} "
                f"(role={user.role}, active={user.is_active}, staff={user.is_staff}, "
                f"superuser={user.is_superuser})"
            )
        )

    # ---- helpers ---------------------------------------------------------- #
    def _ensure(self, *, email: str, password: str, name: str, rotate: bool):
        with transaction.atomic():
            user = User.objects.filter(email__iexact=email).first()
            if user is not None:
                return self._repair(user, email=email, password=password, name=name, rotate=rotate), False
            return self._create(email=email, password=password, name=name), True

    def _create(self, *, email: str, password: str, name: str) -> User:
        if not password:
            raise CommandError(
                f"No account exists for {email} and BOOTSTRAP_SUPERADMIN_PASSWORD is empty, "
                "so the Super Admin cannot be created."
            )
        user = User(
            email=email,
            full_name=name,
            role=Role.SUPER_ADMIN,
            is_active=True,
            is_staff=True,
            is_superuser=True,
            officer_id=self._next_officer_id(),
            designation="System Administrator",
        )
        user.set_password(password)
        try:
            user.save()
        except IntegrityError:
            # Another deploy worker created it first; repair that row instead of
            # creating a duplicate administrator.
            existing = User.objects.filter(email__iexact=email).first()
            if existing is None:
                raise
            return self._repair(existing, email=email, password=password, name=name, rotate=False)
        return user

    def _repair(self, user: User, *, email: str, password: str, name: str, rotate: bool) -> User:
        changed: list[str] = []

        if user.email != email:
            # Only the designated address is touched, and it matched case-insensitively.
            user.email = email
            changed.append("email")
        if user.role != Role.SUPER_ADMIN:
            user.role = Role.SUPER_ADMIN
            changed.append("role")
        if not user.is_active:
            user.is_active = True
            changed.append("is_active")
        if not user.is_staff:
            user.is_staff = True
            changed.append("is_staff")
        if not user.is_superuser:
            user.is_superuser = True
            changed.append("is_superuser")
        if not user.officer_id:
            user.officer_id = self._next_officer_id()
            changed.append("officer_id")
        if name and user.full_name != name and user.full_name.strip() in ("", DEFAULT_FULL_NAME):
            # Replace only a blank or placeholder name; never rename a real one.
            user.full_name = name
            changed.append("full_name")

        if password and (rotate or not user.check_password(password)):
            user.set_password(password)
            changed.append("password")

        if changed:
            user.save()
            logger.info(
                "Bootstrap Super Admin updated email=%s fields=%s", user.email, ",".join(changed)
            )
        elif not password:
            logger.warning(
                "Bootstrap Super Admin exists but BOOTSTRAP_SUPERADMIN_PASSWORD is empty; "
                "the stored password was left untouched (email=%s).",
                user.email,
            )
        else:
            logger.info("Bootstrap Super Admin already correct email=%s", user.email)
        return user

    @staticmethod
    def _next_officer_id() -> str:
        from accounts.serializers import generate_officer_id

        return generate_officer_id(Role.SUPER_ADMIN)
