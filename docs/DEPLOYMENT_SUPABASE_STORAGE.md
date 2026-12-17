# Evidence storage on Supabase

Complaint photographs used to be written to the Render container's filesystem.
Render wipes that disk on every deploy, restart and scale event, so a photograph
uploaded before a deploy returned 404 afterwards — the "images load locally but
not in production" bug.

Evidence now lives in a **private** Supabase Storage bucket. Django keeps the
database rows and file names exactly as before; only the bytes moved. Every
direct image link the API returns is a short-lived signed link created on demand
for a caller who is allowed to see that complaint. The web app loads image bytes
through an authenticated Django endpoint, which reads from Supabase on the
server and applies the same citizen and department access checks.

---

## 1. What changed

| Concern | Before | Now |
| --- | --- | --- |
| Storage backend | `FileSystemStorage` (`MEDIA_ROOT`) | Supabase Storage (`civic-evidence`) |
| URL handed to the browser | `/media/evidence/...` (public, ephemeral) | Signed Supabase link for direct opens; authenticated API fetch for app images |
| Authorisation | none (any URL worked) | checked per request, per role |
| AI verification | `FileField.path` on the local disk | downloads both objects through the storage API |
| Local development | filesystem | unchanged (filesystem) |

`SecureEvidenceStorage` keeps its name, its interface and its content-hashed,
unguessable filenames. It delegates to Supabase when credentials exist and to
the local filesystem otherwise.

## 2. Create the bucket (once)

1. Supabase dashboard → **Storage** → **New bucket**.
2. Name: `civic-evidence`.
3. **Public bucket: OFF.** The application only ever uses signed URLs; a public
   bucket would expose every citizen's photograph to anyone with a path.
4. Leave the default file-size limit (or raise it above `MAX_UPLOAD_SIZE_MB`,
   which defaults to 10 MB).

No storage policies are required: the backend talks to the bucket with the
service role key, which bypasses row-level security. That key never leaves the
server.

## 3. Environment variables

| Variable | Required | Notes |
| --- | --- | --- |
| `SUPABASE_URL` | yes | `https://<project-ref>.supabase.co` |
| `SUPABASE_SERVICE_ROLE_KEY` | yes | server only — never in the frontend bundle |
| `SUPABASE_STORAGE_BUCKET` | yes | `civic-evidence` |
| `EVIDENCE_STORAGE_BACKEND` | recommended | `supabase` in production, `auto` locally |
| `EVIDENCE_SIGNED_URL_TTL` | optional | signed-URL lifetime in seconds, default `3600` |

`EVIDENCE_STORAGE_BACKEND=supabase` makes a missing credential fail the upload
loudly (HTTP 400 with a clear message) instead of quietly writing to the
ephemeral disk again. `auto` uses Supabase as soon as it is configured.

On Render these are already declared in `render.yaml`; set the two secrets in
**Dashboard → your service → Environment** and redeploy.

Locally, copy `backend/.env.example` to `backend/.env` and leave the Supabase
values empty — development keeps using `backend/media/`.

## 4. Deploy order

1. Create the bucket (step 2).
2. Set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in Render.
3. Deploy. `build.sh` and `render-start.sh` are unchanged: migrations, the
   Super Admin bootstrap and Daphne all behave exactly as before.
4. Sign in as a citizen, submit a complaint with a photograph, then reload the
   page. The image must still load after the next deploy.

The SPA uses `GET /api/evidence/<image-id>/content/` to load thumbnails,
complaint photographs and before/after comparisons. This endpoint requires the
normal bearer token; citizens can fetch only their own complaint photos, while
staff can fetch photos for departments in their account scope. Supabase's
service role key stays on the backend.

## 5. Migrating evidence that is still on disk

Old rows point at names such as `evidence/2024/05/01/<hash>.png`. If those files
still exist on the running container, upload them:

```bash
cd backend
python manage.py migrate_evidence_to_supabase --dry-run   # report only
python manage.py migrate_evidence_to_supabase             # upload, keep local copies
python manage.py migrate_evidence_to_supabase --delete-local   # remove local copies once verified
```

The command:

* never touches the database — `ComplaintImage` rows and their complaint links
  are preserved exactly;
* skips objects that already exist in the bucket (`--overwrite` to re-upload);
* verifies every upload by downloading it again and comparing SHA-256;
* **never deletes anything** unless you pass `--delete-local`, and even then
  only after the upload verified;
* reports rows whose local file no longer matches the recorded `sha256`.

Files that are already gone (a previous deploy wiped them) cannot be recovered
by this command. Those rows keep their metadata and the API returns `url: null`
for them, which the UI renders as "Photo unavailable" rather than a broken
image.

## 6. Authorisation rules

| Caller | Evidence they receive a signed URL for |
| --- | --- |
| Citizen | their own complaints |
| Officer | complaints assigned to them, or in a department they belong to |
| Department Admin | complaints in their departments |
| Super Admin | every complaint |
| Anyone else | `null` (no URL, no request to Supabase) |

The rule lives in `core/evidence.py` (`user_can_view_evidence`) and is applied
by `ComplaintImageSerializer`, `ComplaintListSerializer.thumbnail` and
`VerificationRunSerializer`. It mirrors the queryset scoping in
`ComplaintQuerySet.for_user`.

## 7. Error behaviour

| Situation | Result |
| --- | --- |
| Upload fails (network, permission, missing bucket) | HTTP 400, "the photographs could not be stored", nothing persisted |
| Object missing from the bucket | `url: null`, warning logged, rest of the complaint still returned |
| Signed URL expired | frontend refetches the record once for a fresh URL, then shows a placeholder |
| 401/403 from Supabase | `EvidencePermissionError`, logged with the fix hint (`SUPABASE_SERVICE_ROLE_KEY`, bucket policy) |
| Supabase unreachable | `EvidenceNetworkError` after a 20 s timeout |
| Authenticated image fetch cannot reach Supabase | HTTP 503; the frontend tries the signed link fallback |
| AI verification cannot download evidence | HTTP 400 with a message telling the officer to re-upload |

## 8. Verification

```bash
cd backend
python manage.py test core.tests_evidence_storage      # 19 storage tests
python manage.py test                                  # whole backend suite
python ../scripts/verify_supabase_storage.py           # real HTTP transport, local stand-in
```

`verify_supabase_storage.py` starts a local HTTP server that speaks the Supabase
Storage API and drives the real client through upload, download, signing,
caching, HEAD, DELETE and the error paths. It needs no credentials and no
network.

## 9. Rollback

Set `EVIDENCE_STORAGE_BACKEND=filesystem` (or clear the Supabase variables).
New uploads go back to the container disk and old Supabase objects keep their
rows; nothing is destroyed. This is only a stop-gap — the ephemeral-disk bug
returns with it.
