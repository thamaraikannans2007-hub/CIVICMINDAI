#!/usr/bin/env bash
# Render start command: ASGI server (HTTP + WebSocket notifications).
set -o errexit

exec daphne -b 0.0.0.0 -p "${PORT:-8000}" config.asgi:application
