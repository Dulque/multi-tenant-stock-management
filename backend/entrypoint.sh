#!/bin/sh
set -e

echo "Waiting for PostgreSQL..."
python - <<'EOF'
import os, socket, time
host = os.getenv("POSTGRES_HOST", "db")
port = int(os.getenv("POSTGRES_PORT", "5432"))
for _ in range(30):
    try:
        with socket.create_connection((host, port), timeout=2):
            break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit("PostgreSQL did not become ready in time.")
EOF

python manage.py migrate --noinput
python manage.py seed_demo

exec "$@"
