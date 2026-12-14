"""Upload validation for complaint photographs and supporting documents."""

from __future__ import annotations

import os

from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

from core.utils import sha256_file

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_DIMENSION = 12000
MIN_DIMENSION = 120


def validate_upload(file, *, allow_document: bool = False) -> dict:
    """Validate extension, size and real image content. Returns metadata."""
    if file is None:
        raise ValidationError("No file was uploaded.")
    if file.size == 0:
        raise ValidationError("The uploaded file is empty.")
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if file.size > max_bytes:
        raise ValidationError(
            f"File is too large ({file.size / 1024 / 1024:.1f} MB). "
            f"Maximum allowed is {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    extension = os.path.splitext(file.name)[1].lower().lstrip(".")
    allowed = set(settings.ALLOWED_IMAGE_EXTENSIONS)
    if allow_document:
        allowed |= set(settings.ALLOWED_DOCUMENT_EXTENSIONS)
    if extension not in allowed:
        raise ValidationError(
            f"Unsupported file type '.{extension}'. Allowed: {', '.join(sorted(allowed))}."
        )

    if extension in settings.ALLOWED_DOCUMENT_EXTENSIONS:
        header = file.read(5)
        file.seek(0)
        if header != b"%PDF-":
            raise ValidationError("The uploaded document is not a valid PDF.")
        return {
            "sha256": sha256_file(file),
            "size_bytes": file.size,
            "content_type": "application/pdf",
            "width": None,
            "height": None,
            "extension": extension,
        }

    try:
        with Image.open(file) as image:
            image.verify()
        file.seek(0)
        with Image.open(file) as image:
            width, height = image.size
            image_format = image.format
            if image_format not in ALLOWED_IMAGE_FORMATS:
                raise ValidationError(
                    f"Unsupported image format {image_format}. Use JPG, JPEG, PNG or WEBP."
                )
            if width < MIN_DIMENSION or height < MIN_DIMENSION:
                raise ValidationError(
                    f"Image resolution is too small ({width}x{height}). Minimum is {MIN_DIMENSION}px."
                )
            if width > MAX_DIMENSION or height > MAX_DIMENSION:
                raise ValidationError(f"Image resolution is too large ({width}x{height}).")
    except UnidentifiedImageError as exc:
        raise ValidationError("The uploaded file is not a readable image.") from exc
    except ValidationError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ValidationError(f"Image validation failed: {exc}") from exc
    finally:
        file.seek(0)

    return {
        "sha256": sha256_file(file),
        "size_bytes": file.size,
        "content_type": getattr(file, "content_type", "") or f"image/{extension}",
        "width": width,
        "height": height,
        "extension": extension,
    }
