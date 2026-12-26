#!/bin/sh
# Wait for PostgreSQL, optionally run startup jobs, then exec the service.
set -e

python - <<'PY'
import os
import sys
import time

import psycopg

url = os.environ.get("DATABASE_URL")
if not url:
    sys.exit("DATABASE_URL is required")

for _ in range(60):
    try:
        with psycopg.connect(url, connect_timeout=2):
            break
    except Exception:  # noqa: BLE001
        time.sleep(1)
else:
    sys.exit("PostgreSQL did not become ready in time")
PY

if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
    python manage.py migrate --noinput
    python manage.py seed_roles
    python manage.py collectstatic --noinput
fi

exec "$@"
