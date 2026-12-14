"""Live HTTP check for government self-registration.

Run with the API listening on 127.0.0.1:8000:

    cd backend && .venv\\Scripts\\python.exe ..\\scripts\\check_officer_register.py

Verifies the real endpoints end to end: options -> register -> me -> login -> duplicate.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
import uuid

BASE = "http://127.0.0.1:8000"
failures: list[str] = []


def call(method: str, path: str, body: dict | None = None, token: str | None = None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, json.loads(response.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


def check(label: str, condition: bool, detail: str = "") -> None:
    print(f"{'PASS' if condition else 'FAIL'}  {label}{(' :: ' + detail) if detail and not condition else ''}")
    if not condition:
        failures.append(label)


email = f"selfreg.{uuid.uuid4().hex[:8]}@civicmind.gov"
password = "StrongPass!234"

# 1. Public options endpoint (no auth) feeds the department dropdown.
status, body = call("GET", "/api/auth/officer/register-options/")
check("options endpoint is public", status == 200, f"status={status} body={str(body)[:160]}")
options = body.get("data", {})
check("self registration is enabled", options.get("self_registration_enabled") is True, str(options)[:160])
departments = options.get("departments", [])
check("active departments are listed", len(departments) > 0, str(options)[:160])
department_id = departments[0]["id"] if departments else 0
department_name = departments[0]["name"] if departments else ""

# 2. Create a government profile.
payload = {
    "full_name": "Live Check Officer",
    "email": email,
    "mobile": "+91 98765 43210",
    "department": department_id,
    "designation": "Field Officer",
    "password": password,
    "password_confirm": password,
}
status, body = call("POST", "/api/auth/officer/register/", payload)
check("registration returns 201", status == 201, f"status={status} body={str(body)[:200]}")
created = body.get("data", {})
user = created.get("user", {})
access = created.get("access", "")
check("account is an active OFFICER", user.get("role") == "OFFICER" and user.get("is_active") is True, str(user)[:200])
check("officer id was generated", str(user.get("officer_id", "")).startswith("OFC-"), str(user)[:200])
check("department was attached", user.get("department_name") == department_name, str(user)[:200])
check("access token returned", bool(access), str(created)[:120])

# 3. The new profile can use the authenticated portal API straight away.
status, body = call("GET", "/api/auth/me/", token=access)
check("me endpoint accepts the new token", status == 200 and body.get("data", {}).get("role") == "OFFICER", str(body)[:160])
status, body = call("GET", "/api/analytics/overview/", token=access)
check("officer can open the government dashboard data", status == 200, f"status={status} body={str(body)[:160]}")

# 4. The same credentials work on the officer login portal.
status, body = call("POST", "/api/auth/officer/login/", {"email": email, "password": password})
check("new profile signs in through the officer portal", status == 200, f"status={status} body={str(body)[:200]}")

# 5. The email cannot be reused.
status, body = call("POST", "/api/auth/officer/register/", payload)
check("duplicate email is rejected", status == 400, f"status={status} body={str(body)[:160]}")

print()
if failures:
    print(f"{len(failures)} check(s) failed: {', '.join(failures)}")
    sys.exit(1)
print("All government self-registration checks passed.")
