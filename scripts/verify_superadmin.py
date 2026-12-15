"""End-to-end check of ensure_superadmin against the configured database.

Creates the designated bootstrap account, proves the government portal accepts it,
re-runs the command to prove idempotency, then removes the scratch account so the
developer's database is left exactly as it was.
"""

from __future__ import annotations

import io
import json
import os
import sys
from unittest import mock

import django

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.core.management import call_command  # noqa: E402
from django.db import connection  # noqa: E402
from django.test import Client  # noqa: E402

from accounts.models import User  # noqa: E402
from core.constants import Role  # noqa: E402

EMAIL = "verify.bootstrap.superadmin@civicmind.gov"
PASSWORD = "Verify-Boot$trap-1"
ROTATED = "Verify-Boot$trap-2"
URL = "/api/auth/officer/login/"

checks: list[tuple[bool, str]] = []


def check(ok: bool, label: str) -> None:
    checks.append((ok, label))
    print(("PASS " if ok else "FAIL ") + label)


def run(**env) -> str:
    values = {
        "BOOTSTRAP_SUPERADMIN_ENABLED": env.get("enabled", "true"),
        "BOOTSTRAP_SUPERADMIN_EMAIL": env.get("email", EMAIL),
        "BOOTSTRAP_SUPERADMIN_PASSWORD": env.get("password", PASSWORD),
        "BOOTSTRAP_SUPERADMIN_ROTATE_PASSWORD": env.get("rotate", "false"),
        "BOOTSTRAP_SUPERADMIN_NAME": env.get("name", ""),
    }
    out = io.StringIO()
    with mock.patch.dict(os.environ, values, clear=False):
        call_command("ensure_superadmin", stdout=out)
    return out.getvalue()


def login(email: str, password: str) -> tuple[int, dict]:
    client = Client()
    response = client.post(URL, data=json.dumps({"email": email, "password": password}), content_type="application/json")
    return response.status_code, response.json()


def main() -> None:
    print("database:", connection.vendor, "|", os.environ.get("DB_ENGINE", "sqlite"))
    User.objects.filter(email=EMAIL).delete()

    try:
        output = run()
        user = User.objects.filter(email=EMAIL).first()
        check(user is not None, "fresh run creates the account")
        check(user.role == Role.SUPER_ADMIN, "role is SUPER_ADMIN")
        check(user.is_active and user.is_staff and user.is_superuser, "is_active / is_staff / is_superuser are True")
        check(user.check_password(PASSWORD), "set_password produced a verifiable hash")
        check(not user.password.startswith(PASSWORD), "password is stored hashed")
        check(PASSWORD not in output, "command output never contains the password")
        print("   output:", output.strip())

        status, body = login(EMAIL, PASSWORD)
        check(status == 200, f"government portal accepts the Super Admin (HTTP {status})")
        data = body.get("data") or {}
        check((data.get("user") or {}).get("role") == "SUPER_ADMIN", "login response reports role SUPER_ADMIN")
        check(bool(data.get("access")) and bool(data.get("refresh")), "JWT access + refresh returned")

        status, _ = login(EMAIL, "wrong-password")
        check(status == 400, "wrong password is still rejected (no auth bypass)")

        first_hash = User.objects.get(email=EMAIL).password
        run()
        check(User.objects.filter(email=EMAIL).count() == 1, "second run creates no duplicate")
        check(User.objects.get(email=EMAIL).password == first_hash, "second run does not re-hash the password")

        run(password=ROTATED)
        check(login(EMAIL, ROTATED)[0] == 200, "rotated environment password signs in")
        check(login(EMAIL, PASSWORD)[0] == 400, "previous password stops working after rotation")
    finally:
        User.objects.filter(email=EMAIL).delete()
        print("cleaned up:", not User.objects.filter(email=EMAIL).exists())

    failed = [label for ok, label in checks if not ok]
    print()
    print(f"{len(checks) - len(failed)}/{len(checks)} checks passed")
    if failed:
        for label in failed:
            print("  FAILED:", label)
        sys.exit(1)


if __name__ == "__main__":
    main()
