#!/usr/bin/env bash
# Container entrypoint.
#
# 1. Runs Django migrations unless SKIP_MIGRATE=true (beat doesn't need them
#    since the schedule is in-memory; only the worker mounts the SQLite volume).
# 2. Exec's whatever command was passed (CMD or `docker compose run … <cmd>`),
#    so signals reach the actual process and shutdowns are clean.

set -euo pipefail

if [ "${SKIP_MIGRATE:-false}" != "true" ]; then
    echo ">> Applying database migrations…"
    python manage.py migrate --noinput
fi

echo ">> Exec: $*"
exec "$@"
