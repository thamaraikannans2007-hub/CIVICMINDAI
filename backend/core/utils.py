"""Small shared helpers (hashing, geo maths, sanitising, request metadata)."""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata

CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
WHITESPACE = re.compile(r"\s+")


def sha256_file(django_file, chunk_size: int = 65536) -> str:
    """Return the SHA-256 of an uploaded file without consuming its handle."""
    digest = hashlib.sha256()
    position = django_file.tell() if hasattr(django_file, "tell") else 0
    if hasattr(django_file, "seek"):
        django_file.seek(0)
    for chunk in iter(lambda: django_file.read(chunk_size), b""):
        digest.update(chunk if isinstance(chunk, bytes) else chunk.encode())
    if hasattr(django_file, "seek"):
        django_file.seek(position)
    return digest.hexdigest()


def normalise_text(value: str) -> str:
    """Unicode-normalise, strip control characters and collapse whitespace."""
    if not value:
        return ""
    value = unicodedata.normalize("NFKC", value)
    value = CONTROL_CHARS.sub(" ", value)
    return WHITESPACE.sub(" ", value).strip()


def haversine_m(lat1, lon1, lat2, lon2) -> float:
    """Great-circle distance in metres."""
    if None in (lat1, lon1, lat2, lon2):
        return float("inf")
    radius = 6371000.0
    phi1, phi2 = math.radians(float(lat1)), math.radians(float(lat2))
    d_phi = phi2 - phi1
    d_lambda = math.radians(float(lon2) - float(lon1))
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def client_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "") or ""


def mask_email(email: str) -> str:
    if not email or "@" not in email:
        return email
    name, domain = email.split("@", 1)
    visible = name[:2] if len(name) > 2 else name[:1]
    return f"{visible}{'*' * max(1, len(name) - len(visible))}@{domain}"


def percentage(part: float, whole: float, digits: int = 1) -> float:
    if not whole:
        return 0.0
    return round(part * 100.0 / whole, digits)
