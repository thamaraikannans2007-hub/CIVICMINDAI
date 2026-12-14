"""Live HTTP check: one government email and password across several departments.

Proves the multi-department account end to end against the running server:
  * a government profile is registered with TWO departments
  * a single sign-in returns both departments
  * a case that belongs to the officer's second department can be accepted
  * an officer outside that department is still refused (403)

Run from the backend folder:
    .venv\\Scripts\\python.exe ..\\scripts\\check_multi_department.py
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"
OFFICER_PASSWORD = "StrongPass!234"
CITIZEN = ("ananya@example.com", "Civic@12345")
SUPER_ADMIN = ("superadmin@civicmind.gov", "Civic@12345")


def call(path: str, *, token: str | None = None, payload: dict | None = None, method: str | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        BASE + path,
        data=data,
        method=method or ("POST" if data is not None else "GET"),
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


def login_officer(email: str, password: str) -> tuple[int, dict]:
    return call("/api/auth/officer/login/", payload={"email": email, "password": password})


def login_citizen() -> tuple[int, dict]:
    email, password = CITIZEN
    return call("/api/auth/citizen/login/", payload={"email": email, "password": password})


def register_officer(email: str, department: int, departments: list[int]) -> tuple[int, dict]:
    return call(
        "/api/auth/officer/register/",
        payload={
            "full_name": "Multi Department Officer",
            "email": email,
            "department": department,
            "departments": departments,
            "designation": "Field Officer",
            "password": OFFICER_PASSWORD,
            "password_confirm": OFFICER_PASSWORD,
        },
    )


def submit_complaint(token: str, title: str) -> tuple[int, dict]:
    return call(
        "/api/complaints/",
        token=token,
        payload={
            "title": title,
            "description": "Waste has been piling up beside the community bin for a week and the smell is very bad.",
            "category": "GARBAGE_MANAGEMENT",
            "location_text": "Community bin, Nehru Street",
            "address": "14 Nehru Street",
        },
    )


def main() -> int:
    results: list[tuple[str, bool, str]] = []
    stamp = int(time.time())

    # ---- 1. reference data -------------------------------------------------
    status, body = call("/api/auth/officer/register-options/")
    departments = body.get("data", {}).get("departments", []) if status == 200 else []
    by_code = {item["code"]: item["id"] for item in departments}
    results.append(("register-options lists departments", status == 200 and len(departments) >= 2, f"{status}, {len(departments)} departments"))
    roads = by_code.get("ROAD_MAINTENANCE")
    sanitation = by_code.get("SANITATION")
    if not roads or not sanitation:
        print("Cannot continue without ROAD_MAINTENANCE and SANITATION departments")
        return 1

    # ---- 2. register one profile covering two departments ------------------
    multi_email = f"multi.{stamp}@civicmind.gov"
    status, body = register_officer(multi_email, roads, [roads, sanitation])
    results.append(("register with two departments", status == 201, f"{status} {body.get('error', {}).get('message', '')}"))
    multi_id = body.get("data", {}).get("user", {}).get("id")

    # ---- 3. one sign-in returns both departments --------------------------
    status, body = login_officer(multi_email, OFFICER_PASSWORD)
    names = body.get("data", {}).get("user", {}).get("department_names", [])
    multi_token = body.get("data", {}).get("access")
    results.append(("single login returns both departments", status == 200 and len(names) == 2, f"{status}, {names}"))

    # ---- 4. a control officer for only one department ---------------------
    road_email = f"roadonly.{stamp}@civicmind.gov"
    status, _ = register_officer(road_email, roads, [roads])
    results.append(("control officer registered for roads only", status == 201, f"{status}"))
    status, body = login_officer(road_email, OFFICER_PASSWORD)
    road_token = body.get("data", {}).get("access")
    results.append(("control officer sees one department", status == 200 and len(body.get("data", {}).get("user", {}).get("department_names", [])) == 1, f"{status}"))

    # ---- 5. citizen submits a case, admin routes it to sanitation ---------
    status, body = login_citizen()
    citizen_token = body.get("data", {}).get("access")
    results.append(("citizen sign in", status == 200, f"{status}"))

    status, body = call("/api/auth/officer/login/", payload={"email": SUPER_ADMIN[0], "password": SUPER_ADMIN[1]})
    admin_token = body.get("data", {}).get("access")
    results.append(("super admin sign in", status == 200, f"{status}"))

    status, body = submit_complaint(citizen_token, f"Overflowing bin near the school {stamp}")
    complaint_id = body.get("data", {}).get("id")
    results.append(("citizen complaint submitted", status == 201, f"{status} {body.get('data', {}).get('complaint_id', '')}"))

    status, body = call(
        f"/api/complaints/{complaint_id}/reassign/",
        token=admin_token,
        payload={"department": sanitation, "officer": multi_id, "reason": "Multi-department crew"},
    )
    results.append(("case routed to sanitation", status == 200, f"{status} {body.get('error', {}).get('message', '')}"))

    # ---- 6. the same login works on its second department -----------------
    status, body = call(f"/api/complaints/{complaint_id}/accept/", token=multi_token, payload={})
    results.append(
        ("multi-department login accepts the sanitation case", status == 200, f"{status} {body.get('data', {}).get('status', '')}")
    )

    # ---- 7. a roads-only officer is still refused -------------------------
    status, body = submit_complaint(citizen_token, f"Second overflowing bin {stamp}")
    second_id = body.get("data", {}).get("id")
    call(
        f"/api/complaints/{second_id}/reassign/",
        token=admin_token,
        payload={"department": sanitation, "officer": multi_id, "reason": "Sanitation queue"},
    )
    status, body = call(f"/api/complaints/{second_id}/accept/", token=road_token, payload={})
    results.append(
        ("roads-only officer refused on a sanitation case", status == 403, f"{status} {body.get('error', {}).get('message', '')}")
    )

    failures = 0
    for label, passed, detail in results:
        print(f"{'PASS' if passed else 'FAIL'}  {label}  [{detail}]")
        failures += 0 if passed else 1
    print(f"\n{len(results) - failures}/{len(results)} checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
