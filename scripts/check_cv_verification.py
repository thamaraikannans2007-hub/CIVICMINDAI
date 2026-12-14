"""Live HTTP check of the before/after CV verification, on pothole photographs.

Proves the whole officer flow against the running server:
  * a citizen submits a pothole complaint with a photograph
  * the officer accepts, investigates and uploads a *repaired* photograph
  * the CV model compares the two photographs and reports the defect is gone
  * the officer approves and the complaint is COMPLETED on the server
  * a second complaint whose "after" photograph still shows the pothole is
    reported NOT_RESOLVED and approval is refused

Run from the backend folder (server already running on 127.0.0.1:8000):
    .venv\\Scripts\\python.exe ..\\scripts\\check_cv_verification.py
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

import cv2  # noqa: E402

from image_verification import synthetic  # noqa: E402

BASE = "http://127.0.0.1:8000"
CITIZEN = ("ananya@example.com", "Civic@12345")
OFFICER = ("suresh.officer@civicmind.gov", "Civic@12345")
SUPER_ADMIN = ("superadmin@civicmind.gov", "Civic@12345")

passed = 0
failed = 0


def check(label: str, condition: bool, detail: str = "") -> None:
    global passed, failed
    if condition:
        passed += 1
        print(f"PASS  {label}")
    else:
        failed += 1
        print(f"FAIL  {label} :: {detail}")


def call(path: str, *, token: str | None = None, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        BASE + path,
        data=data,
        method="POST" if data is not None else "GET",
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


def call_multipart(path: str, *, token: str, fields: dict, files: list[tuple[str, str, bytes]]):
    boundary = f"----civicmind{int(time.time() * 1000)}"
    body = bytearray()
    for name, value in fields.items():
        body += (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
        )
    for field, filename, content in files:
        body += (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; "
            f"filename=\"{filename}\"\r\nContent-Type: image/png\r\n\r\n"
        ).encode()
        body += content + b"\r\n"
    body += f"--{boundary}--\r\n".encode()

    request = urllib.request.Request(
        BASE + path,
        data=bytes(body),
        method="POST",
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Authorization": f"Bearer {token}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


def png(image) -> bytes:
    success, buffer = cv2.imencode(".png", cv2.cvtColor(image, cv2.COLOR_RGB2BGR))
    assert success
    return buffer.tobytes()


def login(path: str, credentials: tuple[str, str]) -> str:
    status, body = call(path, payload={"email": credentials[0], "password": credentials[1]})
    check(f"login {credentials[0]}", status == 200, str(body)[:200])
    return body.get("data", {}).get("access", "")


def submit_complaint(citizen_token: str, before_png: bytes, title: str) -> int:
    status, body = call_multipart(
        "/api/complaints/",
        token=citizen_token,
        fields={
            "title": title,
            "description": (
                "There is a deep pothole in the middle of the road in front of the school. "
                "Two children fell from a bicycle last week and cars swerve into oncoming traffic."
            ),
            "category": "ROAD_AND_POTHOLE",
            "location_text": "School gate, Gandhi Street",
            "address": "12 Gandhi Street",
            "ward": "Ward 12",
        },
        files=[("images", "before.png", before_png)],
    )
    check(f"citizen submits complaint ({title})", status == 201, str(body)[:300])
    return body.get("data", {}).get("id", 0)


def run_case(
    *,
    title: str,
    citizen_token: str,
    officer_token: str,
    admin_token: str,
    officer: dict,
    before_png: bytes,
    after_png: bytes,
    expect_resolved: bool,
) -> None:
    complaint_id = submit_complaint(citizen_token, before_png, title)
    if not complaint_id:
        return

    # Route the case to the officer's own department so the action boundary is satisfied.
    status, body = call(
        f"/api/complaints/{complaint_id}/reassign/",
        token=admin_token,
        payload={
            "department": officer.get("department"),
            "officer": officer.get("id"),
            "reason": "CV verification live check",
        },
    )
    check(f"{title}: reassigned to the officer's department", status == 200, str(body)[:200])

    check(f"{title}: officer accepts", call(f"/api/complaints/{complaint_id}/accept/", token=officer_token, payload={})[0] == 200)
    check(
        f"{title}: investigation started",
        call(f"/api/complaints/{complaint_id}/investigate/", token=officer_token, payload={"note": "Site visited"})[0] == 200,
    )

    status, body = call_multipart(
        f"/api/verification/complaints/{complaint_id}/submit-evidence/",
        token=officer_token,
        fields={
            "resolution_description": (
                "The pothole was excavated, filled with bituminous mix, compacted with a roller "
                "and the surface was levelled with the surrounding road."
            )
        },
        files=[("images", "after.png", after_png)],
    )
    check(f"{title}: officer uploads the after photograph", status == 201, str(body)[:300])

    status, body = call(f"/api/verification/complaints/{complaint_id}/run/", token=officer_token, payload={})
    check(f"{title}: CV verification ran", status == 201, str(body)[:300])
    run = body.get("data", {})
    result = run.get("status", "")
    metrics = run.get("metrics", {})
    print(
        f"      -> status={result} p={run.get('confidence')} "
        f"persistence={metrics.get('defect_persistence')} "
        f"defect={metrics.get('defect_area_before')}->{metrics.get('defect_area_after')} "
        f"flags={run.get('quality_flags')}"
    )

    if expect_resolved:
        check(f"{title}: CV reports the pothole is gone", result in ("VERIFIED_RESOLVED", "LIKELY_RESOLVED"), result)
        status, body = call(
            f"/api/verification/complaints/{complaint_id}/decision/",
            token=officer_token,
            payload={"decision": "APPROVE", "note": "Verified on site"},
        )
        check(f"{title}: officer approval accepted", status == 200, str(body)[:300])
        status, body = call(f"/api/complaints/{complaint_id}/", token=citizen_token)
        check(
            f"{title}: complaint COMPLETED on the server",
            body.get("data", {}).get("status") == "COMPLETED",
            body.get("data", {}).get("status", ""),
        )
    else:
        check(f"{title}: CV reports the pothole is still there", result == "NOT_RESOLVED", result)
        status, body = call(
            f"/api/verification/complaints/{complaint_id}/decision/",
            token=officer_token,
            payload={"decision": "APPROVE", "note": "Attempting to approve an unresolved case"},
        )
        check(f"{title}: approval is refused while NOT_RESOLVED", status == 400, str(body)[:300])


def main() -> None:
    citizen_token = login("/api/auth/citizen/login/", CITIZEN)
    officer_token = login("/api/auth/officer/login/", OFFICER)
    admin_token = login("/api/auth/officer/login/", SUPER_ADMIN)

    status, body = call("/api/auth/me/", token=officer_token)
    officer = body.get("data", {})
    check("officer profile loaded", status == 200 and bool(officer.get("department")), str(body)[:200])

    before, repaired = synthetic.make_pair(
        "ROAD_AND_POTHOLE", resolved=True, seed=909, before_lighting="normal", after_lighting="shade"
    )
    _, unrepaired = synthetic.make_pair(
        "ROAD_AND_POTHOLE", resolved=False, seed=909, before_lighting="normal", after_lighting="shade"
    )

    stamp = int(time.time())
    run_case(
        title=f"Pothole repaired live check {stamp}",
        citizen_token=citizen_token,
        officer_token=officer_token,
        admin_token=admin_token,
        officer=officer,
        before_png=png(before),
        after_png=png(repaired),
        expect_resolved=True,
    )
    run_case(
        title=f"Pothole untouched live check {stamp}",
        citizen_token=citizen_token,
        officer_token=officer_token,
        admin_token=admin_token,
        officer=officer,
        before_png=png(before),
        after_png=png(unrepaired),
        expect_resolved=False,
    )

    print(f"\n{passed} passed, {failed} failed")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
