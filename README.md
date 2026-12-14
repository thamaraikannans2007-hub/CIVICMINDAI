# Civic Mind AI

**AI-powered civic complaint management and resolution verification.**
Citizens report civic issues; the platform classifies, summarises, prioritises, routes and de-duplicates
them with trained models, then verifies the department's completed work from before/after photographs
before a case can be closed.

Two independent portals share one lifecycle and one database:

| Portal | Audience | Entry point |
| --- | --- | --- |
| Citizen dashboard | Residents | `/login`, `/register` |
| Government admin panel | Officers, department admins, Super Admin | `/officer-login` |

---

## 1. Architecture

```
CiviMind/
├── backend/                  Django 5 + DRF + Channels
│   ├── config/               settings, URLs, ASGI/WSGI, JWT websocket auth
│   ├── core/                 response envelope, pagination, permissions, storage, health
│   ├── accounts/             unified User model, two login portals, JWT, password reset
│   ├── citizens/             citizen profile + dashboard aggregates
│   ├── officers/             officer management, roles, workload
│   ├── departments/          departments (created by Super Admin only)
│   ├── complaints/           complaint aggregate, images, history, feedback, workflow
│   ├── assignments/          assignment + routing history, workload board
│   ├── ai_services/          models, training pipeline, embeddings, vector store, API
│   ├── image_verification/   CV metrics, calibration, verification pipeline, decisions
│   ├── notifications/        persistent notifications + WebSocket consumer
│   ├── analytics/            SQL aggregation for every chart
│   └── audit_logs/           immutable audit trail
├── frontend/                 React 18 + TypeScript + Vite + Tailwind + Recharts
│   └── src/
│       ├── lib/              API client, auth context, notifications/WebSocket, types
│       ├── components/       reusable UI (badges, forms, timeline, image comparison…)
│       └── pages/            landing, auth, citizen portal, admin portal
└── scripts/                  environment check, AI smoke test, HTTP end-to-end check
```

### Request lifecycle

1. **Submit** — `POST /api/complaints/` validates input, stores originals, issues `CIV-####`,
   writes the first status-history row and applies idempotency protection.
2. **AI** — classification → extractive summary → department routing → priority prediction →
   embedding + duplicate candidates. Each output is persisted with its model version.
3. **Assign** — the complaint lands in the recommended department; an officer is assigned
   (AI/manual/self-accept). Assignment history is append-only.
4. **Resolve** — officer accepts → investigates → uploads resolution photographs + description.
5. **Verify** — OpenCV metrics + a calibrated logistic model produce a probability, a status
   (`VERIFIED_RESOLVED … REQUIRES_REVIEW`) and a written explanation.
6. **Approve** — an authorised officer reviews and approves; the citizen is notified with evidence.
7. **Feedback** — the citizen confirms satisfaction or reopens the complaint for review.

Every state change is validated against `core.constants.ALLOWED_TRANSITIONS` and written to the
status history, so the timeline in the UI is the database's own record.

---

## 2. Running locally

### Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
copy .env.example .env            # optional: defaults work out of the box
python manage.py migrate
python manage.py train_ai_models  # trains + evaluates every model, writes artifacts
python manage.py seed_demo        # departments, demo accounts, end-to-end demo complaints
python manage.py runserver 8000
```

* API: <http://127.0.0.1:8000/api/> · health: `/api/health/` · Django admin: `/admin/`
* Demo accounts (password `Civic@12345`):
  * Super Admin — `superadmin@civicmind.gov`
  * Officer — `suresh.officer@civicmind.gov`
  * Citizen — `ananya@example.com`

### Frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173  (proxies /api, /media and /ws to :8000)
```

`npm run build` performs a full type-check and production build.

### Tests

```bash
cd backend && .venv\Scripts\python.exe manage.py test     # 46 tests
cd backend && .venv\Scripts\python.exe ..\scripts\e2e_check.py   # live HTTP flow (server running)
```

---

## 3. AI models (all trained in this repository)

`python manage.py train_ai_models` trains, evaluates and persists:

| Artifact | Method | Reported metrics (current run) |
| --- | --- | --- |
| `category_classifier` | TF-IDF (word 1-2 + char 3-5) → candidate learners compared by stratified CV macro-F1 (Logistic Regression, Random Forest, Linear SVM, XGBoost); winner = Linear SVM | holdout accuracy **1.00**, macro-F1 **1.00** on 180 unseen phrasings |
| `department_classifier` | same features, labels mapped through the published routing table | holdout accuracy **1.00**, macro-F1 **1.00** |
| `priority_classifier` | TF-IDF + engineered severity signals (affected people, duration, safety/vulnerable/damage vocabulary) + category one-hot | holdout accuracy **0.50**, macro-F1 **0.48** (small 20-row holdout) |
| `embeddings` | TF-IDF → TruncatedSVD (384-d, L2-normalised); sentence-transformers used automatically if installed | dim 384 |
| `summarizer` | extractive TextRank (no generation) | mean compression **0.67**, ROUGE-L vs source **0.80**, faithfulness **1.00** |
| `verification_calibrator` | logistic regression over 10 measured CV metrics, fitted on 112 procedurally generated, ground-truth labelled scene pairs | accuracy **0.76**, ROC-AUC **0.81**, Brier **0.24** |

**Honest reading of these numbers**

* The category/department holdout shares vocabulary with training (templates differ, objects and
  locations overlap), so 100% is an upper bound, not a real-world claim.
* The priority model has only 24 hand-labelled examples per class; its holdout accuracy of 0.50 on
  20 rows is weak and noisy. The API exposes `low_confidence` and the explanation so officers can
  judge each prediction. More labelled complaints are the correct fix, not rule tuning.
* Verification is calibrated on synthetic scene pairs because no labelled real pairs ship with the
  project. Re-calibrate on your own before/after photographs before production use
  (`image_verification/calibration.py`).

No prediction anywhere in the codebase is hardcoded: every number returned by the API comes from a
fitted model artifact, and every artifact's metrics are stored in `ModelArtifactRecord` and exposed at
`GET /api/ai/metrics/` and in the government analytics panel.

### Duplicate detection

`embed → nearest neighbours → score` where the score blends text similarity (0.70), category
agreement (0.20) and geographic proximity (0.10). On PostgreSQL with `pgvector` the search uses the
`complaint_vectors` table and an ivfflat index (`python manage.py setup_pgvector`); otherwise an
in-process cosine scan over stored vectors is used. Citizen submissions are never merged — only
reviewable suggestions are created.

### Image verification

1. Decode, EXIF-orient, resize, CLAHE illumination normalisation.
2. ORB keypoints + RANSAC homography attempt geometric alignment (different camera angles).
3. Measure SSIM, colour-histogram correlation, debris-like clutter (adaptive, lighting-invariant),
   edge density, change magnitude, alignment quality, water/bright-region ratios.
4. Map the 10-dimension feature vector through the calibrated logistic model → probability.
5. Apply the documented bands (0.93 / 0.62 / 0.22), flag unassessable photographs
   (`too_dark`, `blurry`, `low_scene_overlap`, `identical_images`) and require human review whenever
   the result is not in the highest band.
6. Persist the run with metrics, explanation and model version. **AI never closes a complaint**:
   `approve_resolution` refuses to run without a verification and refuses a `NOT_RESOLVED` result.

Optional VLM: if `VLM_API_URL` and `VLM_API_KEY` are set, the pipeline reports `vlm_configured` and
can be extended to attach a language description; without credentials no fabricated text is produced.

---

## 4. API surface (envelope: `{success, data, meta}`)

| Area | Endpoints |
| --- | --- |
| Auth | `POST /api/auth/citizen/register/`, `/citizen/login/`, `/officer/login/`, `/refresh/`, `/logout/`, `/password/forgot/`, `/password/reset/`, `/password/change/`, `GET/PATCH /api/auth/me/` |
| Complaints | `GET/POST /api/complaints/`, `GET /api/complaints/{id}/`, `/tracking/`, `/stats/`, `/recent-activity/`, `POST /{id}/images/`, `/{id}/feedback/`, `/{id}/accept/`, `/{id}/investigate/`, `/{id}/remarks/`, `/{id}/request-work/`, `/{id}/approve/`, `/{id}/reject/`, `/{id}/reassign/`, `/{id}/rerun-ai/`, `GET /{id}/duplicates/`, `POST /{id}/duplicates/review/` |
| Verification | `POST /api/verification/complaints/{id}/submit-evidence/`, `/run/`, `/decision/`, `GET /complaints/{id}/`, `GET /model/` |
| AI | `POST /api/ai/classify/`, `/summarize/`, `/route/`, `/priority/`, `/duplicates/`, `GET /metrics/` |
| Notifications | `GET /api/notifications/`, `/unread-count/`, `POST /{id}/read/`, `/read-all/`, WS `/ws/notifications/?token=…` |
| Administration | `/api/departments/`, `/api/officers/`, `/api/assignments/`, `/workload/`, `/api/audit-logs/` |
| Analytics | `/api/analytics/overview/`, `/departments/`, `/categories/`, `/priorities/`, `/trends/`, `/verification/`, `/officers/`, `/geo/`, `/monthly-report/` |
| Public | `GET /api/health/`, `/api/public/stats/`, `GET /api/` |

---

## 5. Security model

* JWT access/refresh with rotation and blacklisting; refresh handled transparently by the SPA.
* Two separate login endpoints; a citizen token is rejected by the officer portal and vice versa.
* Row-level scoping: citizens see only their own complaints, officers only their department's cases,
  department admins only their department, Super Admin everything.
* Only Super Admin can create departments, register officers or grant administrative roles; audit
  logs are Super-Admin-only and append-only.
* Upload validation: extension allow-list, size limit, real image decode, dimension bounds, content
  hash; files are stored with random names under `media/evidence/YYYY/MM/DD/`.
* Throttling on auth and AI endpoints; uniform error envelope that never leaks stack traces.
* Production hardening (HSTS, secure cookies, SSL redirect, proxy header) switches on when
  `DJANGO_DEBUG=False`.

---

## 6. Known limitations

1. **Priority model needs data.** 24 labelled examples per class is not enough for a reliable
   4-class urgency model; expect ~50% accuracy on new phrasing. Feed real resolved complaints into
   `ai_services/data/priority_corpus.py` and retrain.
2. **Verification calibration is synthetic.** The CV metrics are real and lighting/angle aware, but
   the probability calibrator has only seen procedurally generated scenes. Real labelled pairs must
   replace `image_verification/synthetic.py` before relying on the confidence bands.
3. **Category accuracy is optimistic** because the holdout shares vocabulary with training.
4. **SQLite is the local default.** PostgreSQL + pgvector is configured and used automatically when
   `DB_ENGINE=postgres`; the pgvector index must be created with `setup_pgvector`.
5. **Summaries are extractive**, so they cannot add the "requires immediate municipal cleaning" style
   conclusion. This is deliberate: an extractive summary can never invent a fact.
6. **No email delivery in development** — the console email backend prints reset links; configure
   `EMAIL_BACKEND` for real mail.
#   k a n n a n  
 