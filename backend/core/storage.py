"""Secure storage for complaint evidence photographs.

``SecureEvidenceStorage`` keeps its historical name and behaviour — content
hashed, non-guessable filenames, original pixels untouched — but the bytes now
go to **Supabase Storage** in production instead of the Render container's
ephemeral disk. On a laptop, in tests, or whenever Supabase is not configured,
it transparently falls back to the local filesystem so nothing about the
development workflow changes.
"""

from __future__ import annotations

import hashlib
import logging
import os
import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage, Storage
from django.utils import timezone

from core.supabase_storage import (
    DEFAULT_SIGNED_URL_TTL,
    EvidenceNotFound,
    EvidenceStorageError,
    SupabaseEvidenceBackend,
    supabase_configured,
)

logger = logging.getLogger("civicmind")

BACKEND_SUPABASE = "supabase"
BACKEND_FILESYSTEM = "filesystem"


def secure_evidence_name(name: str) -> str:
    """``evidence/YYYY/MM/DD/<random>.ext`` — unguessable and collision free."""
    _, ext = os.path.splitext(name or "")
    ext = ext.lower() or ".bin"
    stamp = timezone.now().strftime("%Y/%m/%d")
    return f"evidence/{stamp}/{uuid.uuid4().hex}{ext}"


def build_evidence_backend():
    """Choose the backend: Supabase when configured, the filesystem otherwise."""
    choice = str(getattr(settings, "EVIDENCE_STORAGE_BACKEND", "auto") or "auto").strip().lower()
    if choice == "filesystem":
        return FileSystemStorage()
    if choice in ("auto", "supabase"):
        if supabase_configured():
            return SupabaseEvidenceBackend(
                signed_url_ttl=int(
                    getattr(settings, "EVIDENCE_SIGNED_URL_TTL", DEFAULT_SIGNED_URL_TTL)
                )
            )
        if choice == "supabase":
            raise EvidenceStorageError(
                "EVIDENCE_STORAGE_BACKEND=supabase requires SUPABASE_URL, "
                "SUPABASE_SERVICE_ROLE_KEY and SUPABASE_STORAGE_BUCKET."
            )
    logger.info("Evidence storage: local filesystem (Supabase is not configured).")
    return FileSystemStorage()


def evidence_storage_label() -> str:
    """Human readable backend name, used by management commands and health checks."""
    choice = str(getattr(settings, "EVIDENCE_STORAGE_BACKEND", "auto") or "auto").strip().lower()
    if choice == "filesystem":
        return BACKEND_FILESYSTEM
    return BACKEND_SUPABASE if supabase_configured() else BACKEND_FILESYSTEM


def open_evidence_file(field_file):
    """Open a stored evidence file for reading on whichever backend is active."""
    if not field_file:
        raise EvidenceNotFound("This evidence record has no stored file.")
    return field_file.open("rb")


class SecureEvidenceStorage(Storage):
    """Evidence storage facade: Supabase Storage in production, filesystem locally."""

    def __init__(self, backend=None):
        self._backend = backend

    # -- backend selection ------------------------------------------------ #
    @property
    def backend(self):
        if self._backend is None:
            self._backend = build_evidence_backend()
        return self._backend

    @property
    def is_remote(self) -> bool:
        return isinstance(self.backend, SupabaseEvidenceBackend)

    # -- naming ----------------------------------------------------------- #
    def get_available_name(self, name, max_length=None):
        return secure_evidence_name(name)

    # -- writes ----------------------------------------------------------- #
    def save(self, name, content, max_length=None):
        digest = hashlib.sha256()
        position = content.tell() if hasattr(content, "tell") else 0
        if hasattr(content, "seek"):
            content.seek(0)
        for chunk in iter(lambda: content.read(65536), b""):
            digest.update(chunk if isinstance(chunk, bytes) else chunk.encode())
        if hasattr(content, "seek"):
            content.seek(0)
        saved = self._save(secure_evidence_name(name), content)
        logger.info("Stored evidence %s sha256=%s", saved, digest.hexdigest())
        return saved

    def _save(self, name, content):
        return self.backend._save(name, content)

    # -- reads ------------------------------------------------------------ #
    def _open(self, name, mode="rb"):
        return self.backend._open(name, mode)

    def url(self, name):
        return self.backend.url(name)

    def exists(self, name):
        return self.backend.exists(name)

    def size(self, name):
        return self.backend.size(name)

    def delete(self, name):
        return self.backend.delete(name)

    def path(self, name):
        return self.backend.path(name)

    def listdir(self, path):
        return self.backend.listdir(path)

    def get_modified_time(self, name):
        return self.backend.get_modified_time(name)

    # -- helpers ---------------------------------------------------------- #
    def invalidate_signed_url(self, name: str) -> None:
        if hasattr(self.backend, "invalidate_signed_url"):
            self.backend.invalidate_signed_url(name)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<SecureEvidenceStorage backend={self.backend!r}>"
