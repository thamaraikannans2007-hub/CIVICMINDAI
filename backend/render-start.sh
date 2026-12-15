#!/usr/bin/env bash
# Render start command: ASGI server (HTTP + WebSocket notifications).
set -o errexit

# Ensure the designated Super Admin before serving traffic. This repeats the
# build step on purpose: it is idempotent, and it still runs when Render reuses
# a cached build or restarts the service without rebuilding. A failure here is
# logged loudly but does not stop the API from serving existing accounts.
python manage.py ensure_superadmin || echo "ERROR: ensure_superadmin failed; the bootstrap Super Admin may need attention (see log above)."

exec daphne -b 0.0.0.0 -p "${PORT:-8000}" config.asgi:application
