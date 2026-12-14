"""End-to-end HTTP integration check against a running Civic Mind AI API.

Usage: python scripts/e2e_check.py [base_url]
"""

from __future__ import annotations

import json
import mimetypes
import os
import sys
import uuid
from pathlib import Path
from urllib import error, request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
PASSWORD = "Civic@12345"


def call(method, path, *, token=None, payload=None, raw=None, content_type="application/json"):
    url = f"{BASE}{path}"
    data = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else None)
    req = request.Request(url, data=data, method=method)
    req.add_header("Content-Type", content_type)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with request.urlopen(req, timeout=120) as response:
            body = response.read().decode()
            return response.status, json.loads(body) if body else {}
    except error.HTTPError as exc:
        body = exc.read().decode()
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"raw": body}


def multipart(fields: dict, files: list[tuple[str, Path]]) -> tuple[bytes, str]:
    boundary = f"----civicmind{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode())
    for field_name, path in files:
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        chunks.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field_name}\"; filename=\"{path.name}\"\r\n"
            f"Content-Type: {content_type}\r\n\r\n".encode()
        )
        chunks.append(path.read_bytes())
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def check(label, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {label}{f' :: {detail}' if detail else ''}")
    if not condition:
        raise SystemExit(1)


def main():
    # 0. health + public stats
    status, body = call("GET", "/api/health/")
    check("health endpoint", status == 200 and body["data"]["status"] == "ok")
    status, body = call("GET", "/api/public/stats/")
    check("public statistics", status == 200 and "total_complaints" in body["data"], str(body["data"]))

    # 1. citizen login
    status, body = call("POST", "/api/auth/citizen/login/", payload={"email": "ananya@example.com", "password": PASSWORD})
    check("citizen login", status == 200, str(body)[:160])
    citizen_token = body["data"]["access"]
    check("citizen role", body["data"]["user"]["role"] == "CITIZEN")

    # 2. citizen cannot use the officer portal
    status, body = call("POST", "/api/auth/officer/login/", payload={"email": "ananya@example.com", "password": PASSWORD})
    check("citizen blocked from officer portal", status == 400)

    # 3. officer login
    status, body = call("POST", "/api/auth/officer/login/", payload={"email": "suresh.officer@civicmind.gov", "password": PASSWORD})
    check("officer login", status == 200, str(body)[:160])
    officer_token = body["data"]["access"]

    # 4. submit a complaint through the real API (with a citizen photograph)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django

    django.setup()
    from image_verification import synthetic

    import tempfile

    before, after = synthetic.make_pair("ROAD_AND_POTHOLE", resolved=True, seed=321)
    media_dir = tempfile.mkdtemp()
    synthetic.write_pair(Path(media_dir), "pair", before, after)
    before_path = Path(media_dir) / "pair_before.png"
    after_path = Path(media_dir) / "pair_after.png"

    key = f"e2e-{uuid.uuid4().hex[:12]}"
    payload = {
        "title": "Large pothole near the bus depot",
        "description": (
            "There is a large pothole on the approach road to the bus depot. Two buses had to stop suddenly "
            "and around 40 commuters are affected every morning."
        ),
        "category": "ROAD_AND_POTHOLE",
        "location_text": "Bus depot approach road",
        "address": "Depot road, ward 9",
        "ward": "Ward 9",
        "latitude": "13.0842",
        "longitude": "80.2711",
    }
    raw, content_type = multipart(payload, [("images", before_path)])
    req = request.Request(f"{BASE}/api/complaints/", data=raw, method="POST")
    req.add_header("Content-Type", content_type)
    req.add_header("Authorization", f"Bearer {citizen_token}")
    req.add_header("X-Idempotency-Key", key)
    with request.urlopen(req, timeout=120) as response:
        created = json.loads(response.read().decode())["data"]
    complaint_id = created["id"]
    check("complaint submitted", bool(created["complaint_id"]), created["complaint_id"])
    check("citizen photograph stored", len(created["images"]) == 1, f"{len(created['images'])} image(s)")
    check("AI classified the complaint", created["ai_category"] == "ROAD_AND_POTHOLE", created["ai_category"])
    check("AI routed the department", created["department_name"] is not None, str(created["department_name"]))
    check("priority predicted", created["priority"] in ("LOW", "MEDIUM", "HIGH", "CRITICAL"), created["priority"])
    check("summary generated", bool(created["ai_summary"]), created["ai_summary"][:80])

    # 5. idempotent replay returns the same complaint
    raw, content_type = multipart(payload, [])
    req = request.Request(f"{BASE}/api/complaints/", data=raw, method="POST")
    req.add_header("Content-Type", content_type)
    req.add_header("Authorization", f"Bearer {citizen_token}")
    req.add_header("X-Idempotency-Key", key)
    with request.urlopen(req, timeout=120) as response:
        replay = json.loads(response.read().decode())["data"]
    check("idempotency prevents duplicates", replay["complaint_id"] == created["complaint_id"])

    # 6. tracking timeline
    status, body = call("GET", f"/api/complaints/{complaint_id}/tracking/", token=citizen_token)
    check("tracking timeline", status == 200 and len(body["data"]["stages"]) == 8)

    # 7. citizen isolation
    status, body = call("GET", f"/api/complaints/{complaint_id}/", token=officer_token)
    check("officer can read the routed complaint", status == 200)

    # 8. assign the officer and run the workflow
    status, body = call("POST", "/api/auth/officer/login/", payload={"email": "superadmin@civicmind.gov", "password": PASSWORD})
    admin_token = body["data"]["access"]
    officers = call("GET", "/api/officers/?page_size=50", token=admin_token)[1]["data"]
    road_officer = next(o for o in officers if o["email"] == "suresh.officer@civicmind.gov")
    status, body = call(
        "POST",
        f"/api/complaints/{complaint_id}/reassign/",
        token=admin_token,
        payload={"officer": road_officer["id"], "reason": "E2E assignment"},
    )
    check("officer assigned", status == 200 and body["data"]["assigned_officer"]["id"] == road_officer["id"])

    status, body = call("POST", f"/api/complaints/{complaint_id}/accept/", token=officer_token)
    check("officer accepted", status == 200 and body["data"]["status"] == "ACCEPTED")
    status, body = call("POST", f"/api/complaints/{complaint_id}/investigate/", token=officer_token, payload={"note": "Site inspected"})
    check("investigation started", status == 200 and body["data"]["status"] == "INVESTIGATION")

    # 9. resolution evidence (real synthetic before/after images)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django

    django.setup()
    from image_verification import synthetic

    import tempfile

    before, after = synthetic.make_pair("ROAD_AND_POTHOLE", resolved=True, seed=321)
    with tempfile.TemporaryDirectory() as tmp:
        after_path = Path(tmp) / "after.png"
        synthetic.write_pair(Path(tmp), "pair", before, after)
        generated_after = Path(tmp) / "pair_after.png"
        generated_after.rename(after_path)

        raw, content_type = multipart(
            {"resolution_description": "The pothole was filled with asphalt and the road surface was levelled and compacted."},
            [("images", after_path)],
        )
        status, body = call(
            "POST",
            f"/api/verification/complaints/{complaint_id}/submit-evidence/",
            token=officer_token,
            raw=raw,
            content_type=content_type,
        )
        check("resolution evidence uploaded", status == 201, str(body)[:200])

    # 10. AI verification
    status, body = call("POST", f"/api/verification/complaints/{complaint_id}/run/", token=officer_token)
    check("AI verification executed", status == 201, str(body)[:200])
    run = body["data"]
    check("verification status is valid", run["status"] in ("VERIFIED_RESOLVED", "LIKELY_RESOLVED", "NOT_RESOLVED", "INCONCLUSIVE", "REQUIRES_REVIEW"), run["status"])
    check("verification confidence bounded", 0.0 <= run["confidence"] <= 1.0, str(run["confidence"]))
    check("verification explains itself", bool(run["explanation"]) and bool(run["visual_comparison"]))
    print("        verification:", run["status"], f"p={run['confidence']:.2f}", "| requires review:", run["requires_human_review"])

    # 11. officer decision (approve unless the AI reported NOT_RESOLVED)
    if run["status"] == "NOT_RESOLVED":
        status, body = call(
            "POST",
            f"/api/verification/complaints/{complaint_id}/decision/",
            token=officer_token,
            payload={"decision": "ADDITIONAL_WORK", "note": "Issue still visible, rework required."},
        )
        check("not-resolved verification blocks approval", status == 200 and body["data"]["complaint_status"] == "ADDITIONAL_WORK_REQUESTED")
        print("[SKIP] approval step (AI reported NOT_RESOLVED for this sample)")
    else:
        status, body = call(
            "POST",
            f"/api/verification/complaints/{complaint_id}/decision/",
            token=officer_token,
            payload={"decision": "APPROVE", "note": "Verified on site"},
        )
        check("resolution approved", status == 200 and body["data"]["complaint_status"] == "COMPLETED", str(body)[:200])

        # 12. citizen notification + feedback
        status, body = call("GET", "/api/notifications/?page_size=5", token=citizen_token)
        check("citizen notified", status == 200 and body["data"], f"{len(body['data'])} notifications")
        status, body = call("GET", f"/api/complaints/{complaint_id}/", token=citizen_token)
        detail = body["data"]
        check("resolution visible to citizen", bool(detail["resolution_description"]) and bool(detail["verification_runs"]))
        status, body = call(
            "POST",
            f"/api/complaints/{complaint_id}/feedback/",
            token=citizen_token,
            payload={"satisfied": True, "message": "Road is repaired, thank you."},
        )
        check("citizen feedback recorded", status == 201, str(body)[:160])

    # 13. analytics reflect the database
    status, body = call("GET", "/api/analytics/overview/", token=admin_token)
    check("analytics overview", status == 200 and body["data"]["total"] > 0, str(body["data"]["total"]))
    status, body = call("GET", "/api/analytics/trends/", token=admin_token)
    check("analytics trends", status == 200 and "daily" in body["data"])

    # 14. security: cross-department access and anonymous access
    status, body = call("GET", f"/api/complaints/{complaint_id}/", token=None)
    check("anonymous access blocked", status == 401)
    status, body = call(
        "POST",
        "/api/auth/officer/login/",
        payload={"email": "priya.officer@civicmind.gov", "password": PASSWORD},
    )
    other_officer_token = body["data"]["access"]
    status, body = call("GET", f"/api/complaints/{complaint_id}/", token=other_officer_token)
    check("cross-department access blocked", status == 404, str(status))

    print("\nAll end-to-end checks passed.")


if __name__ == "__main__":
    main()
