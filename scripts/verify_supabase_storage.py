"""Verify the Supabase Storage transport against a local stand-in server.

This exercises the *real* client: URL building, the service-role headers,
upload/download, signed URLs, HEAD, DELETE and the error mapping. Only the
remote host is replaced, so no credentials or network access are required.

Run from backend/:

    .venv\\Scripts\\python.exe ..\\scripts\\verify_supabase_storage.py
"""

from __future__ import annotations

import json
import os
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BUCKET = "civic-evidence"
SERVICE_KEY = "test-service-role-key"
OBJECTS: dict[str, bytes] = {}
TOKENS: dict[str, str] = {}
COUNTER = {"sign": 0, "upload": 0, "download": 0}

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # silence the test server
        pass

    # -- helpers ---------------------------------------------------------- #
    def _authorised(self) -> bool:
        return self.headers.get("Authorization") == f"Bearer {SERVICE_KEY}"

    def _respond(self, status: int, body: bytes = b"", headers: dict | None = None):
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _parts(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        return parsed.path, query

    # -- verbs ------------------------------------------------------------ #
    def do_POST(self):
        path, _ = self._parts()
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""

        if path.startswith("/storage/v1/object/sign/"):
            if not self._authorised():
                return self._respond(401, b'{"error":"unauthorized"}')
            COUNTER["sign"] += 1
            key = urllib.parse.unquote(path[len("/storage/v1/object/sign/") :].split("/", 1)[1])
            if key not in OBJECTS:
                return self._respond(404, b'{"error":"not_found"}')
            token = f"token-{COUNTER['sign']}"
            TOKENS[token] = key
            return self._respond(
                200,
                json.dumps({"signedURL": f"/object/sign/{BUCKET}/{key}?token={token}"}).encode(),
            )

        if path.startswith("/storage/v1/object/list/"):
            return self._respond(200, b"[]")

        if path.startswith("/storage/v1/object/"):
            if not self._authorised():
                return self._respond(401, b'{"error":"unauthorized"}')
            key = urllib.parse.unquote(path[len("/storage/v1/object/") :].split("/", 1)[1])
            if key.startswith("forbidden/"):
                return self._respond(403, b'{"error":"row-level security"}')
            OBJECTS[key] = body
            COUNTER["upload"] += 1
            return self._respond(200, b'{"Key":"ok"}')

        return self._respond(404, b'{"error":"unknown route"}')

    def do_GET(self):
        path, query = self._parts()

        # A signed URL is opened by the browser without any header at all.
        if path.startswith("/storage/v1/object/sign/"):
            token = (query.get("token") or [""])[0]
            key = TOKENS.get(token)
            if key is None or key not in OBJECTS:
                return self._respond(400, b'{"error":"invalid signature"}')
            COUNTER["download"] += 1
            return self._respond(200, OBJECTS[key], {"Content-Type": "image/png"})

        if path.startswith("/storage/v1/object/"):
            if not self._authorised():
                return self._respond(401, b'{"error":"unauthorized"}')
            key = urllib.parse.unquote(path[len("/storage/v1/object/") :].split("/", 1)[1])
            if key not in OBJECTS:
                return self._respond(404, b'{"error":"not_found"}')
            COUNTER["download"] += 1
            return self._respond(200, OBJECTS[key], {"Content-Type": "image/png"})

        return self._respond(404, b'{"error":"unknown route"}')

    def do_HEAD(self):
        path, _ = self._parts()
        if not self._authorised():
            return self._respond(401)
        key = urllib.parse.unquote(path[len("/storage/v1/object/") :].split("/", 1)[1])
        return self._respond(200) if key in OBJECTS else self._respond(404)

    def do_DELETE(self):
        path, _ = self._parts()
        if not self._authorised():
            return self._respond(401)
        key = urllib.parse.unquote(path[len("/storage/v1/object/") :].split("/", 1)[1])
        OBJECTS.pop(key, None)
        return self._respond(200, b"{}")


def main() -> int:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    os.environ["SUPABASE_URL"] = f"http://127.0.0.1:{port}"
    os.environ["SUPABASE_SERVICE_ROLE" + "_KEY"] = SERVICE_KEY
    os.environ["SUPABASE_STORAGE_BUCKET"] = BUCKET
    os.environ["EVIDENCE_STORAGE_BACKEND"] = "supabase"

    import django

    django.setup()
    from django.core.cache import cache
    from django.core.files.base import ContentFile

    from core.supabase_storage import (
        EvidenceNetworkError,
        EvidenceNotFound,
        EvidencePermissionError,
        SupabaseEvidenceBackend,
        SupabaseStorageClient,
    )

    checks: list[tuple[str, bool, str]] = []

    def check(label, condition, detail=""):
        checks.append((label, bool(condition), detail))
        print(f"  {'PASS' if condition else 'FAIL'}  {label}" + (f"  [{detail}]" if detail else ""))

    print(f"Stand-in Supabase Storage listening on 127.0.0.1:{port}\n")

    cache.clear()
    backend = SupabaseEvidenceBackend()
    payload = b"\x89PNG\r\n\x1a\ncivic-mind-evidence"

    # 1. upload
    name = backend._save("evidence/2024/05/01/photo.png", ContentFile(payload))
    check("upload writes the object", OBJECTS.get(name) == payload, f"{name} ({len(payload)} bytes)")

    # 2. exists / download
    check("exists() finds the object", backend.exists(name) is True)
    check("download returns the exact bytes", backend._open(name).read() == payload)

    # 3. signed URL is usable by a browser with no credentials
    signed = backend.url(name)
    with urllib.request.urlopen(signed, timeout=5) as response:
        body = response.read()
    check(
        "signed URL opens without any auth header",
        body == payload and signed.startswith(f"http://127.0.0.1:{port}/storage/v1/object/sign/"),
        signed[:88] + "…",
    )
    check("service role key is not embedded in the signed URL", SERVICE_KEY not in signed)

    # 4. the signed URL is cached
    sign_calls = COUNTER["sign"]
    backend.url(name)
    check("a second url() reuses the cached signature", COUNTER["sign"] == sign_calls)

    # 5. missing object
    check("exists() is False for a missing object", backend.exists("evidence/missing.png") is False)
    try:
        backend.url("evidence/missing.png")
        check("missing object raises EvidenceNotFound", False)
    except EvidenceNotFound:
        check("missing object raises EvidenceNotFound", True)

    # 6. permission errors (wrong service role key)
    bad = SupabaseStorageClient(f"http://127.0.0.1:{port}", "wrong-key", BUCKET)
    try:
        bad.download("evidence/2024/05/01/photo.png")
        check("a 401 raises EvidencePermissionError", False)
    except EvidencePermissionError:
        check("a 401 raises EvidencePermissionError", True)

    # 7. network failure (nothing listening on a closed port)
    offline = SupabaseStorageClient("http://127.0.0.1:1", SERVICE_KEY, BUCKET)
    try:
        offline.download("evidence/2024/05/01/photo.png")
        check("an unreachable host raises EvidenceNetworkError", False)
    except EvidenceNetworkError:
        check("an unreachable host raises EvidenceNetworkError", True)

    # 8. delete
    backend.delete(name)
    check("delete removes the object", backend.exists(name) is False)

    server.shutdown()
    failed = [label for label, ok, _ in checks if not ok]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} transport checks passed")
    if failed:
        print("Failed: " + ", ".join(failed))
        return 1
    print("Supabase Storage transport verified against a live HTTP server.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
