#!/bin/sh
# One container, two processes, for hosts without a separate worker service.
(while true; do
    python worker.py
    echo "worker exited, restarting in 5 seconds" >&2
    sleep 5
done) &

# One web process, because wsgi.py migrates and seeds at startup.
exec gunicorn wsgi:app --bind "0.0.0.0:${PORT:-8000}" --workers 1 --threads 8 --timeout 180
