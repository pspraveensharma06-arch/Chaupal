#!/usr/bin/env bash
# Azure App Service (Linux) startup command:  bash startup.sh
# Data (SQLite DB, uploaded photos, voice notes) lives in /home/data, which survives restarts and deploys.
set -e
mkdir -p /home/data/media
python manage.py collectstatic --noinput
python manage.py migrate --noinput
python manage.py seed
python manage.py seed_chaupal
# One worker on purpose: without Redis, live updates (WebSockets) and the cache live inside this process.
exec gunicorn raay.asgi:application -k uvicorn.workers.UvicornWorker -w 1 --bind=0.0.0.0:8000 --timeout 600
