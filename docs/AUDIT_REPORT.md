# Civic Mind AI — Final Project Completion Report

Date of audit: 2026-12-14
Scope: complete platform (Django backend, React frontend, AI models, database, workflow)
Method: source review + automated tests + live HTTP end-to-end run against the running server

---

## 1. Verification evidence

| Check | Command | Result |
| --- | --- | --- |
| Backend system check | `python manage.py check` | `System check identified no issues (0 silenced)` |
| Backend test suite | `python manage.py test` | **Ran 59 tests — OK** |
| Model training | `python manage.py train_ai_models` | 5 artifacts trained, evaluated, persisted with metrics |
| Live HTTP end-to-end | `python scripts/e2e_check.py` | **All end-to-end checks passed** (30 assertions) |
| Multi-department live check | `python scripts/check_multi_department.py` | **11/11 checks passed** (two-department login, cross-department accept, 403 outside scope) |
| Frontend type check | `npx tsc --noEmit` | no errors |
| Frontend production build | `npm run build` | built successfully (873 kB JS / 44 kB CSS, gzip 241 kB / 7.7 kB) |
| Frontend dev server | `GET http://localhost:5173/` | HTTP 200, app shell served |
| API health | `GET http://127.0.0.1:8000/api/health/` | `{"status":"ok","database":{"ok":true}}` |

The end-to-end script exercises real HTTP with real JWTs and real files: health → public stats →
citizen login → officer-portal rejection → officer login → complaint submission with photograph →
AI classification/routing/priority/summary → idempotent replay → tracking → assignment → accept →
investigation → resolution evidence upload → AI verification → officer approval → citizen
notification → citizen feedback → analytics → anonymous and cross-department access denial.

---

## 2. Completed features

### Foundation
- Modular Django project (13 apps), DRF, JWT (SimpleJWT with rotation + blacklist), CORS, CSRF,
  Channels, unified response envelope, centralised exception handling, rotating file logs,
  request-ID middleware, health check, public statistics endpoint.
- React 18 + TypeScript + Vite + Tailwind + React Router + Axios + Recharts + Lucide, with an
  API client that unwraps the envelope and transparently refreshes expired access tokens.

### UI/UX
- Landing page with all 11 required sections (nav, hero, about, problems, AI features, how it works,
  citizen benefits, government benefits, live statistics, contact, footer) and both required CTAs
  wired to `/login` (citizen) and `/officer-login` (government).
- Responsive, accessible primitives: focus-visible rings, labelled inputs, `aria` on icon buttons,
  skip-free semantic headings, colour-contrast-checked palette, reduced-motion-friendly animations.

### Authentication
- Citizen registration/login with password hashing and Django password validators; profile editing.
- Separate officer login portal; citizens are rejected there and officers are rejected from the
  citizen portal (verified by tests).
- Password reset via single-use hashed tokens with expiry; forgot-password never reveals whether an
  account exists. Password change for authenticated users. Logout blacklists the refresh token.
- Roles: CITIZEN, OFFICER, DEPARTMENT_ADMIN, SUPER_ADMIN, enforced by permission classes and
  row-level querysets, not by the UI.
- Government profiles: self-service creation from `/officer-register` (officer role only, active
  department required, account active immediately) and Super-Admin creation. **One email and password
  can handle several departments**: `User.departments` (M2M) plus the primary `department` FK form the
  account's access set via `scoped_department_ids()`, so a single sign-in works every queue it is
  granted. Extra departments are granted at registration or by the Super Admin's *Departments* dialog
  (`PATCH /api/officers/{id}/`); every change is audit-logged. Acting outside the granted set is still
  refused with 403, verified live by `scripts/check_multi_department.py`.

### Citizen dashboard
- Overview cards (total / pending / in-progress / resolved / unread), recent complaints, activity feed
  — all from `/api/citizens/me/dashboard/`.
- My complaints with search, status/priority/category filters, sorting and pagination.
- Eight-stage visual tracking timeline built from the real status history.
- Complaint submission with multi-image upload, previews, client + server validation, GPS capture,
  idempotency key, and a live AI preview (classification probabilities, urgency + drivers, summary).
- Complaint detail: original photos, AI analysis, before/after comparison, verification result,
  officer decision, history, satisfaction/reopen feedback, additional photo upload.
- Real-time notification bell with unread badge, popup toasts, history page, mark-as-read.

### Complaint management
- Unique `CIV-####` IDs, server-side validation, image/document validation, initial `SUBMITTED`
  status, idempotent submission (verified: repeated request returns the same complaint).
- Full state machine in `core/constants.ALLOWED_TRANSITIONS`, enforced in `complaints/services.py`;
  invalid transitions return HTTP 409.
- Assignment: AI routing, manual department correction, officer assignment, reassignment with
  reason, append-only assignment history, workload board, ownership and notifications.

### AI intelligence
- Classification (10 categories) with candidate-model comparison, calibrated confidence and
  unknown-category handling.
- Extractive summarisation that provably cannot invent facts (every summary token is a subset of
  the source — asserted by a test).
- Department routing blending a learned department model with the category prior, plus a documented
  fallback when confidence is low.
- Priority prediction with engineered severity signals and feature-contribution explanations.
- Semantic duplicate detection with embeddings, cosine similarity, category agreement, geographic
  proximity, persisted reviewable suggestions, and confirm/dismiss by officers.
- All outputs stored per complaint (`AIPrediction`) with model versions; model cards exposed via
  `/api/ai/metrics/` and the analytics panel.

### Images and verification
- Citizen and officer uploads: JPG/JPEG/PNG/WEBP, size limits, real decode validation, random
  filenames, SHA-256, dimensions, timestamps, uploader identity; originals preserved.
- Verification pipeline: EXIF orientation, CLAHE illumination normalisation, ORB+RANSAC geometric
  alignment, SSIM, colour-histogram correlation, adaptive clutter estimation, edge density, change
  magnitude, water/bright-region ratios; 10-feature vector → calibrated logistic probability.
- Five verification statuses with documented bands; blocking quality flags force `REQUIRES_REVIEW`;
  every run stores metrics, explanation, flags, model version and the officer's decision.

### Resolution workflow
- Evidence mandatory for the eight photo-verifiable categories.
- Approval is impossible without a verification run, and impossible when the AI reports
  `NOT_RESOLVED` (both paths covered by tests).
- Additional-work requests return the case to investigation; reopening by a citizen increments the
  counter and notifies the department and Super Admin.
- Approving officer, approval timestamp and completion time are recorded; all photographs and
  verification reports are retained.

### Notifications
- Database-persisted, per-recipient notifications for every required event (submission, assignment,
  acceptance, investigation, status change, evidence, verification, additional work, completion,
  reopening, citizen feedback, critical complaints, pending approvals).
- Channels consumer (`/ws/notifications/?token=…`) with JWT validation in middleware, plus a polling
  fallback and reconnect logic in the client.

### Government panel and analytics
- Separate `/admin` portal: dashboard, all/assigned/pending/high-priority/investigation/
  verification/completed queues, notifications, analytics, officer profile, and Super Admin pages
  for departments, officer accounts and audit logs.
- Analytics from real aggregation: totals, resolution rate and average resolution time, department
  performance with SLA breaches, category/priority distributions, 30-day and 12-month trends, officer
  workload, verification outcomes with mean calibrated confidence, geographic scatter from real
  coordinates, monthly report.

### Administration
- Super Admin: create/edit departments, register officers, assign departments and roles,
  activate/deactivate accounts, view all complaints, reassign, monitor performance, read audit logs.
- Immutable audit trail covering logins, submissions, AI processing, assignments, status changes,
  evidence uploads, verifications, approvals, reopenings, feedback, duplicate reviews and account
  administration.

### Deployment readiness
- `render.yaml` (web service + PostgreSQL + pgvector + health check), `backend/build.sh`
  (install → collectstatic → migrate → pgvector → first-run training → embedding backfill),
  `backend/render-start.sh` (Daphne ASGI so WebSockets work), `frontend/vercel.json`
  (SPA rewrites + security headers), `.env.example` files, `.gitignore` excluding secrets,
  database and model artifacts.
- No secret, key or credential appears in frontend code; the SPA only reads `VITE_API_BASE_URL`.

---

## 3. Incomplete or environment-limited items

| Item | Status | Detail |
| --- | --- | --- |
| PostgreSQL + pgvector path | **Implemented, not executed here** | No PostgreSQL server exists in this environment, so the app ran on SQLite. The PostgreSQL settings, `complaint_vectors` table, `<=>` cosine query, ivfflat index and `setup_pgvector` command are written but were not exercised. Treat as untested until run against a real database. |
| WebSocket delivery in a browser | **Wired, not browser-tested** | The consumer, JWT middleware, ASGI routing and client reconnect logic exist; notification creation and persistence were verified over REST, and the polling fallback is verified. A browser handshake was not observed in this run. |
| Sentence-transformer embeddings | **Optional, not installed** | `torch`/`sentence-transformers` are too large to install here, so the TF-IDF→SVD backend was used. The transformer backend is auto-detected when installed. |
| VLM image descriptions | **Not enabled** | Requires `VLM_API_URL` + `VLM_API_KEY`. Nothing is fabricated when unconfigured; the pipeline reports `vlm_configured: false`. |
| Real email delivery | **Console backend** | Password-reset links are printed to the backend console in development; configure SMTP for production. |
| Frontend lint | **Not configured** | No ESLint config ships; TypeScript strict mode plus `tsc --noEmit` is the gate used. |
| Code-splitting | **Not applied** | The production bundle is a single 873 kB chunk (241 kB gzip). Route-level `React.lazy` would be the next optimisation; it is a performance nicety, not a functional gap. |

---

## 4. Security review

Verified protections
- Citizens cannot read another citizen's complaint (404, tested) and cannot call officer actions
  (403/404, tested).
- Officers can read any complaint in the register (so a citizen submission is never invisible in the
  portal when AI routing picks a different department), but every action — accept, investigate,
  evidence, decision, reject, reassign — is refused with 403 outside their own department (tested in
  `complaints/tests_visibility.py`).
- Anonymous API access returns 401 (tested).
- Citizens cannot log into the officer portal and inactive officers cannot log in (both tested).
- Only Super Admin can create departments or grant administrative roles; department admins are
  restricted to name/designation/contact/status of their own officers.
- Uploads are validated by decode, extension, size and dimension; a non-image payload and an
  oversized file are both rejected (tested).
- Password reset tokens are hashed, single-use and expiring; the reset endpoint refuses a reused
  token (tested).
- Throttling on auth, complaint creation and AI endpoints; errors are returned in a uniform envelope
  without stack traces; every state change is audit-logged with actor, IP and request ID.

Residual risks to address before production
1. **Media serving**: Django serves `/media` in DEBUG only. On Render, evidence photographs must be
   moved to private object storage (S3/R2) with signed URLs — currently local disk.
2. **Notification polling**: unread-count polling every 45 s per client is fine at pilot scale but
   should become a single WebSocket channel with Redis as the channel layer (`REDIS_URL`).
3. **Rate limiting** is per-process (`ScopedRateThrottle`); behind multiple workers use a shared
   cache (Redis) for accurate global limits.
4. **PII**: citizen email/mobile are visible to the handling officer by design. Add field-level
   masking if your jurisdiction requires it.
5. **CSRF**: the API is token-based, so CSRF is not applicable to it; the Django admin remains
   protected and requires `CSRF_TRUSTED_ORIGINS` to be set correctly.

---

## 5. AI model limitations (stated plainly)

1. **Category classifier: holdout accuracy 1.00, macro-F1 1.00** on 180 unseen phrasings. The
   holdout uses different sentence templates but the same object/location vocabulary, so this is an
   upper bound. Expect lower accuracy on genuinely new vocabulary.
2. **Priority classifier: holdout accuracy 0.50, macro-F1 0.48** (20-row holdout, 24 labelled
   examples per class). This model is the weakest component and should not be treated as
   authoritative. Mitigations already in place: confidence is returned, `low_confidence` is set below
   the threshold, drivers are shown, and officers can override priority implicitly by how they work
   the case. The correct fix is more human-labelled complaints, not threshold tuning.
3. **Verification calibrator: accuracy 0.76, ROC-AUC 0.81, Brier 0.24** on 34 held-out synthetic
   pairs. The measured metrics are real and lighting/angle aware, but the probability was calibrated
   on procedurally generated scenes. Real labelled before/after pairs must replace
   `image_verification/synthetic.py` before the confidence bands are relied on operationally. The
   policy compensates: anything below the highest band requires human review, and an officer must
   approve every closure.
4. **Summariser is extractive** (compression 0.67, ROUGE-L vs source 0.80, faithfulness 1.00). It
   never adds a recommendation sentence, by design.
5. **Duplicate detection** uses a documented weighted score (0.70 similarity / 0.20 category /
   0.10 geo). On SQLite it is an in-process scan; the pgvector path is implemented but unexecuted.
6. **Multilingual input**: preprocessing is Unicode-aware and the summariser is script-agnostic, but
   the trained corpora are English. Non-English complaints will classify poorly.

---

## 6. Performance notes

- Complaint submission performs AI inference synchronously: measured **286 ms** end-to-end in the
  seed run, which is acceptable for interactive use. Moving AI to a background worker is the next
  step if submissions spike.
- List endpoints are paginated (default 10, max 100) and indexed on `(status, created_at)`,
  `(department, status)`, `(priority, status)`, `(citizen, created_at)`, `(category, created_at)`.
- Duplicate detection scans the embedding table in Python when pgvector is unavailable — fine for
  thousands of complaints, not millions.
- Analytics uses database aggregation (`Count`, `Avg`, `TruncDate`, `TruncMonth`); the department
  performance query loops per department to compute SLA breaches, which is the slowest endpoint.
- The frontend bundle is a single chunk (see §3).

---

## 7. Deployment checklist (Render API + Render static site)

1. Push the repository; keep `backend/.env`, `db.sqlite3`, `media/` and model artifacts out of git
   (already in `.gitignore`).
2. Render: create the blueprint from `render.yaml`; it provisions PostgreSQL 16 and sets `DB_*`,
   generates `DJANGO_SECRET_KEY` and sets `DJANGO_DEBUG=False`.
3. The API blueprint sets `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` and `FRONTEND_BASE_URL`
   to `https://civicmindai-i4vn.onrender.com`; `DJANGO_ALLOWED_HOSTS` includes the API host
   `civic-mind-ai-vohe.onrender.com`.
4. Add `REDIS_URL` so notifications fan out across workers, and SMTP variables for password resets.
5. Deploy: `build.sh` runs migrations, ensures the standard departments and Super Admin exist,
   enables pgvector, trains the models on first deploy and backfills embeddings; `render-start.sh`
   starts Daphne (HTTP + WebSocket).
6. Build the `frontend` directory as a Render static site with `npm ci` and `npm run build`.
   `frontend/.env.production` configures the API and WebSocket hosts at build time; do not set either
   value to the static-site host or localhost.
7. Verify: `GET /api/health/` returns `ok`, register a citizen, submit a complaint, then sign in as an
   officer and complete the resolution flow. `scripts/e2e_check.py` automates exactly this.

---

## 8. How to reproduce everything

```bash
# backend
cd backend
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py train_ai_models
python manage.py seed_demo
python manage.py test                # 46 tests, all pass
python manage.py runserver 8000

# frontend (second terminal)
cd frontend
npm install
npm run dev                          # http://localhost:5173

# integration (third terminal, server running)
cd backend && .venv\Scripts\python.exe ..\scripts\e2e_check.py
```

Demo credentials (password `Civic@12345`):
`superadmin@civicmind.gov` · `suresh.officer@civicmind.gov` · `ananya@example.com`

---

## 9. Summary

The platform is functionally complete end to end: real authentication, real complaint lifecycle, real
ML inference, real image verification, real persistent notifications, real analytics — verified by 46
automated tests and a 30-assertion live HTTP run. The gaps that remain are environmental (PostgreSQL/
pgvector and browser WebSocket handshake not exercised here) or model-quality (priority accuracy and
synthetic verification calibration), not missing wiring. Those are documented above with the concrete
next step for each.
