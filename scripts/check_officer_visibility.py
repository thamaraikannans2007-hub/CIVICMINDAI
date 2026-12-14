"""Live HTTP check: does a citizen complaint show up in an officer portal?

Reproduces the reported bug against the running server:
  * the complaint was routed by the AI to ROAD_MAINTENANCE
  * the officer signs in with an ELECTRICITY account
  * before the fix the list was empty; it must now contain the complaint,
    while acting on it must still be refused with 403.

Run from the backend folder:
    .venv\\Scripts\\python.exe ..\\scripts\\check_officer_visibility.py
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"
PASSWORD = "Civic@12345"


def call(path: str, *, token: str | None = None, payload: dict | None = None, method: str | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        BASE + path,
        data=data,
        method=method or ("POST" if data is not None else "GET"),
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


def login(email: str) -> str:
    status, body = call("/api/auth/officer/login/", payload={"email": email, "password": PASSWORD})
    assert status == 200, f"login failed for {email}: {status} {body}"
    return body["data"]["access"]


def main() -> int:
    results: list[tuple[str, bool, str]] = []

    token = login("fatima.officer@civicmind.gov")
    status, body = call("/api/complaints/?page_size=50", token=token)
    items = body["data"]
    by_department = {}
    for item in items:
        by_department.setdefault(item["department_name"], 0)
        by_department[item["department_name"]] += 1
    codes = {item["complaint_id"] for item in items}
    results.append(("electricity officer can list complaints", status == 200, f"{status}, {len(items)} visible {by_department}"))
    results.append(("road pothole CIV-1010 visible to electricity officer", "CIV-1010" in codes, f"visible codes: {sorted(codes)}"))

    road_case = next((item for item in items if item["complaint_id"] == "CIV-1010"), None)
    if road_case is not None:
        status, body = call(f"/api/complaints/{road_case['id']}/", token=token)
        results.append(("electricity officer can open the road case", status == 200, f"{status} {body.get('data', {}).get('status', '')}"))
        status, body = call(f"/api/complaints/{road_case['id']}/accept/", token=token, payload={})
        results.append(("electricity officer still cannot accept a road case", status == 403, f"{status} {body.get('error', {}).get('message', '')}"))

    token = login("suresh.officer@civicmind.gov")
    status, body = call("/api/complaints/?page_size=50", token=token)
    codes = {item["complaint_id"] for item in body["data"]}
    results.append(("road officer still sees the road complaint", "CIV-1010" in codes, f"{len(codes)} visible"))

    failures = 0
    for label, passed, detail in results:
        print(f"{'PASS' if passed else 'FAIL'}  {label}  [{detail}]")
        failures += 0 if passed else 1
    print(f"\n{len(results) - failures}/{len(results)} checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
