"""Supabase Storage backend for private complaint evidence.

Design notes
------------
* The ``civic-evidence`` bucket stays **private**. Nothing is ever served from a
  public URL: Django asks Supabase for a short-lived signed URL every time an
  authorised user needs to look at a photograph.
* Only the server holds ``SUPABASE_SERVICE_ROLE_KEY``. It is read from the
  environment here and is never written to an API response, a template or the
  frontend bundle.
* The client speaks the Supabase Storage REST API over ``urllib`` from the
  standard library, so production needs no extra dependency.
* Every failure is raised as a typed :class:`EvidenceStorageError` so callers
  (serializers, upload views, the verification pipeline) can respond with a
  clear message instead of a 500.
"""

from __future__ import annotations

import json
import logging
import mimetypes
import os
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import Storage

logger = logging.getLogger("civicmind.storage")

#: How long a signed URL stays valid (seconds).
DEFAULT_SIGNED_URL_TTL = 3600
#: Cached signed URLs are dropped this many seconds before they actually expire,
#: so a URL handed to the browser is never already dead on arrival.
SIGNED_URL_SAFETY_MARGIN = 60
#: Request timeout for Supabase calls (seconds).
REQUEST_TIMEOUT = 20.0


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #
class EvidenceStorageError(Exception):
    """Base class for every evidence storage failure."""


class EvidenceUploadError(EvidenceStorageError):
    """The object could not be written to the bucket."""


class EvidenceNotFound(EvidenceStorageError):
    """The object does not exist in the bucket."""


class EvidencePermissionError(EvidenceStorageError):
    """Supabase rejected the credentials or the bucket policy."""


class EvidenceNetworkError(EvidenceStorageError):
    """Supabase could not be reached (DNS, timeout, connection reset)."""


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
def supabase_config() -> dict:
    """Return the Supabase settings, or an empty dict when not configured."""
    url = (getattr(settings, "SUPABASE_URL", "") or "").strip().rstrip("/")
    key = (getattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "") or "").strip()
    bucket = (getattr(settings, "SUPABASE_STORAGE_BUCKET", "") or "").strip()
    if not (url and key and bucket):
        return {}
    return {"url": url, "service_role_key": key, "bucket": bucket}


def supabase_configured() -> bool:
    return bool(supabase_config())


# --------------------------------------------------------------------------- #
# REST client
# --------------------------------------------------------------------------- #
class SupabaseStorageClient:
    """Minimal Supabase Storage client using the service role key."""

    def __init__(self, url: str, service_role_key: str, bucket: str, *, timeout: float = REQUEST_TIMEOUT):
        self.url = url.rstrip("/")
        self.service_role_key = service_role_key
        self.bucket = bucket
        self.timeout = timeout

    # -- transport -------------------------------------------------------- #
    def _request(self, method: str, path: str, *, body: bytes | None = None,
                 headers: dict | None = None, query: dict | None = None):
        """Perform one Storage API call. Returns ``(status, payload)``."""
        target = f"{self.url}/storage/v1{path}"
        if query:
            target = f"{target}?{urllib.parse.urlencode(query)}"
        request = urllib.request.Request(target, data=body, method=method)
        request.add_header("Authorization", f"Bearer {self.service_role_key}")
        request.add_header("apikey", self.service_role_key)
        for key, value in (headers or {}).items():
            request.add_header(key, value)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            payload = exc.read() or b""
            detail = payload.decode("utf-8", "replace")[:400]
            if exc.code in (401, 403):
                raise EvidencePermissionError(
                    f"Supabase Storage refused the request ({exc.code}). Check "
                    f"SUPABASE_SERVICE_ROLE_KEY and the bucket policy. {detail}"
                ) from exc
            if exc.code == 404:
                raise EvidenceNotFound(detail or "Object not found in Supabase Storage.") from exc
            raise EvidenceStorageError(f"Supabase Storage error {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise EvidenceNetworkError(f"Could not reach Supabase Storage: {exc}") from exc

    # -- object operations ------------------------------------------------ #
    def upload(self, path: str, data: bytes, content_type: str = "", *, upsert: bool = False) -> None:
        try:
            self._request(
                "POST",
                f"/object/{self.bucket}/{_quote(path)}",
                body=data,
                headers={
                    "Content-Type": content_type or "application/octet-stream",
                    "x-upsert": "true" if upsert else "false",
                    "Cache-Control": "max-age=3600",
                },
            )
        except EvidenceStorageError as exc:
            if isinstance(exc, EvidencePermissionError):
                raise
            raise EvidenceUploadError(f"Could not upload {path}: {exc}") from exc

    def download(self, path: str) -> bytes:
        _, payload = self._request("GET", f"/object/{self.bucket}/{_quote(path)}")
        return payload

    def create_signed_url(self, path: str, expires_in: int) -> str:
        """Ask Supabase for a temporary URL that anyone holding it may open."""
        _, payload = self._request(
            "POST",
            f"/object/sign/{self.bucket}/{_quote(path)}",
            body=json.dumps({"expiresIn": int(expires_in)}).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            data = json.loads(payload.decode("utf-8") or "{}")
        except ValueError as exc:
            raise EvidenceStorageError("Supabase returned an unreadable signed-URL response.") from exc
        signed = data.get("signedURL") or data.get("signedUrl") or data.get("signed_url")
        if not signed:
            raise EvidenceStorageError("Supabase did not return a signed URL for the object.")
        if signed.startswith("http://") or signed.startswith("https://"):
            return signed
        if signed.startswith("/"):
            return f"{self.url}/storage/v1{signed}"
        return f"{self.url}/storage/v1/{signed.lstrip('/')}"

    def delete(self, path: str) -> None:
        try:
            self._request("DELETE", f"/object/{self.bucket}/{_quote(path)}")
        except EvidenceNotFound:
            # Deleting an object that is already gone is not an error.
            return

    def exists(self, path: str) -> bool:
        try:
            self._request("HEAD", f"/object/{self.bucket}/{_quote(path)}")
            return True
        except EvidenceNotFound:
            return False
        except EvidenceStorageError:
            return self._exists_via_list(path)

    def _exists_via_list(self, path: str) -> bool:
        """Fallback for deployments that answer HEAD with 405."""
        directory, _, filename = path.rpartition("/")
        try:
            _, payload = self._request(
                "POST",
                f"/object/list/{self.bucket}",
                body=json.dumps({"prefix": directory, "limit": 100, "search": filename}).encode(),
                headers={"Content-Type": "application/json"},
            )
            entries = json.loads(payload.decode("utf-8") or "[]")
        except (EvidenceStorageError, ValueError):
            return False
        if not isinstance(entries, list):
            return False
        return any(isinstance(entry, dict) and entry.get("name") == filename for entry in entries)


def _quote(path: str) -> str:
    """Percent-encode an object path, keeping the ``/`` separators."""
    return urllib.parse.quote(path.lstrip("/"), safe="/")


# --------------------------------------------------------------------------- #
# Django storage backend
# --------------------------------------------------------------------------- #
class SupabaseEvidenceBackend(Storage):
    """Django ``Storage`` implementation backed by a private Supabase bucket."""

    def __init__(self, client: SupabaseStorageClient | None = None, *, signed_url_ttl: int | None = None):
        config = supabase_config()
        if client is None:
            if not config:
                raise EvidenceStorageError(
                    "Supabase Storage is not configured. Set SUPABASE_URL, "
                    "SUPABASE_SERVICE_ROLE_KEY and SUPABASE_STORAGE_BUCKET."
                )
            client = SupabaseStorageClient(
                config["url"], config["service_role_key"], config["bucket"]
            )
        self.client = client
        self.signed_url_ttl = int(
            signed_url_ttl
            if signed_url_ttl is not None
            else getattr(settings, "EVIDENCE_SIGNED_URL_TTL", DEFAULT_SIGNED_URL_TTL)
        )

    # -- Django Storage API ----------------------------------------------- #
    def _save(self, name: str, content) -> str:
        data = content.read() if hasattr(content, "read") else bytes(content)
        if not data:
            raise EvidenceUploadError("The photograph is empty and was not stored.")
        content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
        self.client.upload(name, data, content_type)
        return name

    def _open(self, name: str, mode: str = "rb"):
        if "w" in mode or "a" in mode or "+" in mode:
            raise NotImplementedError("Supabase Storage objects are write-once.")
        data = self.client.download(name)
        return ContentFile(data, name=os.path.basename(name))

    def url(self, name: str) -> str:
        """Return a temporary signed URL for a private object."""
        if not name:
            raise EvidenceNotFound("This evidence record has no stored file.")
        cache_key = self._cache_key(name)
        cached = cache.get(cache_key)
        if cached:
            return cached
        signed = self.client.create_signed_url(name, self.signed_url_ttl)
        cache.set(cache_key, signed, max(self.signed_url_ttl - SIGNED_URL_SAFETY_MARGIN, 30))
        return signed

    def exists(self, name: str) -> bool:
        return self.client.exists(name)

    def size(self, name: str) -> int:
        return len(self.client.download(name))

    def delete(self, name: str) -> None:
        self.client.delete(name)

    def path(self, name: str):
        raise NotImplementedError(
            "Evidence lives in Supabase Storage, which has no local filesystem path. "
            "Read it through the storage API instead of FileField.path."
        )

    # -- helpers ---------------------------------------------------------- #
    @staticmethod
    def _cache_key(name: str) -> str:
        return f"evidence:signed:{settings.SUPABASE_STORAGE_BUCKET}:{name}"

    def invalidate_signed_url(self, name: str) -> None:
        """Forget a cached signed URL (used after a delete or a failed load)."""
        cache.delete(self._cache_key(name))

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<SupabaseEvidenceBackend bucket={self.client.bucket}>"
