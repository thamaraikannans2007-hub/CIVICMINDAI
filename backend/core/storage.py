"""Secure storage for complaint evidence photographs."""

from __future__ import annotations

import hashlib
import logging
import os
import uuid

from django.core.files.storage import FileSystemStorage
from django.utils import timezone

logger = logging.getLogger("civicmind")


class SecureEvidenceStorage(FileSystemStorage):
    """Content-hashed, non-guessable filenames for citizen/officer evidence.

    Original pixels are preserved (never re-encoded here); only the filename is
    randomised so one citizen cannot enumerate another citizen's photographs.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def _secure_name(self, name: str) -> str:
        _, ext = os.path.splitext(name)
        ext = ext.lower() or ".bin"
        stamp = timezone.now().strftime("%Y/%m/%d")
        token = uuid.uuid4().hex
        return f"evidence/{stamp}/{token}{ext}"

    def get_available_name(self, name, max_length=None):
        return self._secure_name(name)

    def save(self, name, content, max_length=None):
        digest = hashlib.sha256()
        position = content.tell() if hasattr(content, "tell") else 0
        if hasattr(content, "seek"):
            content.seek(0)
        for chunk in iter(lambda: content.read(65536), b""):
            digest.update(chunk if isinstance(chunk, bytes) else chunk.encode())
        if hasattr(content, "seek"):
            content.seek(position)
        saved = super().save(name, content, max_length)
        logger.info("Stored evidence %s sha256=%s", saved, digest.hexdigest())
        return saved
