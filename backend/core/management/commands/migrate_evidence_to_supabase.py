"""Copy evidence that still lives on the local disk into Supabase Storage.

Run this once after the first deploy that enables Supabase, while the container
that still holds the old files is up. Database rows are never touched and local
files are never removed unless ``--delete-local`` is passed explicitly, so a
failed migration can always be re-run safely.
"""

from __future__ import annotations

import hashlib
import mimetypes
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from complaints.models import ComplaintImage
from core.storage import build_evidence_backend
from core.supabase_storage import (
    EvidenceStorageError,
    SupabaseEvidenceBackend,
    supabase_configured,
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Command(BaseCommand):
    help = "Upload locally stored complaint photographs to Supabase Storage."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be uploaded without writing to the bucket.",
        )
        parser.add_argument(
            "--overwrite",
            action="store_true",
            help="Re-upload objects that already exist in the bucket.",
        )
        parser.add_argument(
            "--delete-local",
            action="store_true",
            help=(
                "Delete the local copy ONLY after the upload has been verified. "
                "Off by default: existing evidence is never removed silently."
            ),
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Process at most N rows (0 = every row).",
        )

    def handle(self, *args, **options):
        if not supabase_configured():
            raise CommandError(
                "Supabase is not configured. Set SUPABASE_URL, "
                "SUPABASE_SERVICE_ROLE_KEY and SUPABASE_STORAGE_BUCKET first."
            )
        backend = build_evidence_backend()
        if not isinstance(backend, SupabaseEvidenceBackend):
            raise CommandError(
                "The active storage backend is not Supabase. Check EVIDENCE_STORAGE_BACKEND."
            )

        dry_run = options["dry_run"]
        overwrite = options["overwrite"]
        delete_local = options["delete_local"]
        limit = options["limit"]

        media_root = Path(settings.MEDIA_ROOT)
        queryset = ComplaintImage.objects.order_by("pk")
        if limit:
            queryset = queryset[:limit]

        uploaded = skipped_present = missing_local = failed = removed = 0
        mismatched = []

        for image in queryset.iterator():
            name = image.image.name
            if not name:
                missing_local += 1
                continue
            local_path = media_root / name
            if not local_path.is_file():
                missing_local += 1
                self.stdout.write(f"  · {image.pk}: no local file at {local_path}")
                continue

            try:
                if not overwrite and backend.exists(name):
                    skipped_present += 1
                    self.stdout.write(f"  · {image.pk}: already in the bucket ({name})")
                    if delete_local and not dry_run:
                        local_path.unlink()
                        removed += 1
                    continue

                data = local_path.read_bytes()
                digest = _sha256(data)
                if image.sha256 and image.sha256 != digest:
                    mismatched.append(image.pk)
                    self.stderr.write(
                        f"  ! {image.pk}: local file sha256 differs from the database record"
                    )

                if dry_run:
                    uploaded += 1
                    self.stdout.write(f"  + {image.pk}: would upload {name} ({len(data)} bytes)")
                    continue

                content_type = image.content_type or mimetypes.guess_type(name)[0] or "application/octet-stream"
                backend.client.upload(name, data, content_type)

                # Verify the bytes really arrived before anything is deleted.
                if _sha256(backend._open(name).read()) != digest:
                    failed += 1
                    self.stderr.write(f"  ! {image.pk}: upload verification failed for {name}")
                    continue

                uploaded += 1
                self.stdout.write(f"  + {image.pk}: uploaded {name} ({len(data)} bytes)")

                if delete_local:
                    local_path.unlink()
                    removed += 1
            except EvidenceStorageError as exc:
                failed += 1
                self.stderr.write(f"  ! {image.pk}: {exc}")

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS(f"Uploaded:        {uploaded}"))
        self.stdout.write(f"Already present: {skipped_present}")
        self.stdout.write(f"No local file:   {missing_local}")
        self.stdout.write(f"Failed:          {failed}")
        if delete_local:
            self.stdout.write(f"Local copies removed: {removed}")
        else:
            self.stdout.write("Local copies kept (pass --delete-local to remove them once verified).")
        if mismatched:
            self.stdout.write(
                self.style.WARNING(
                    "Rows whose local file no longer matches the recorded sha256: "
                    + ", ".join(str(pk) for pk in mismatched)
                )
            )
        if dry_run:
            self.stdout.write(self.style.WARNING("Dry run: nothing was written to the bucket."))


class _BytesReader:
    """Minimal file-like wrapper so ``Storage._save`` can be reused directly."""

    def __init__(self, data: bytes, *, content_type: str = ""):
        self._buffer = data
        self.content_type = content_type

    def read(self, *args):
        return self._buffer

    def seek(self, *args):
        return 0

    def tell(self):
        return 0
