#!/usr/bin/env bash
# Render build step for the Civic Mind AI backend.
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --no-input
python manage.py migrate --no-input

# Public officer registration lists active department records. Ensure the
# standard choices exist without creating demo users or complaints.
python manage.py ensure_departments

# Ensure the designated Super Admin exists (idempotent; env-driven credentials).
# Runs after migrations so the accounts table is always ready.
python manage.py ensure_superadmin

# Enable pgvector + the ANN index (PostgreSQL only, safe to re-run).
python manage.py setup_pgvector || echo "pgvector setup skipped"

# Train the models on first deploy. Artifacts are rebuilt from the repository
# corpora, so this is deterministic and takes a few minutes.
if [ ! -f "ai_services/artifacts/classifier/category_classifier.joblib" ]; then
  python manage.py train_ai_models
fi

# Index any complaints created before the embedding model existed.
python manage.py backfill_embeddings || true
