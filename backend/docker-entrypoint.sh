#!/bin/sh
# A DATABASE_URL of localhost points at the container, not the machine running
# Postgres. host.docker.internal is the host from inside Docker.
if [ -n "$DATABASE_URL" ]; then
  DATABASE_URL=$(printf '%s' "$DATABASE_URL" | sed \
    -e 's/@localhost:/@host.docker.internal:/' \
    -e 's/@127\.0\.0\.1:/@host.docker.internal:/')
  export DATABASE_URL
fi
exec uvicorn app.merged_main:app --host 0.0.0.0 --port 8000
