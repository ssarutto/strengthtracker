#!/usr/bin/env bash
set -euo pipefail
python manage.py migrate --noinput
python manage.py collectstatic --noinput
python manage.py runworker &
worker_pid=$!
gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-10000}" --workers 2 --timeout 120 --access-logfile - &
server_pid=$!
trap 'kill "$worker_pid" "$server_pid" 2>/dev/null || true' INT TERM
set +e
wait -n "$worker_pid" "$server_pid"
status=$?
kill "$worker_pid" "$server_pid" 2>/dev/null || true
wait "$worker_pid" "$server_pid" 2>/dev/null || true
exit "$status"
