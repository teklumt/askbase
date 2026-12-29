#!/bin/sh
# Starts the API. A host that runs only this one container sets PREPARE_DATABASE=1, which
# also applies migrations and loads the demo tenant. Both are safe to repeat.
set -e
if [ "$PREPARE_DATABASE" = "1" ]; then
  alembic upgrade head
  python -m askbase.seed
fi
exec uvicorn askbase.main:app --host 0.0.0.0 --port "${PORT:-8000}"
