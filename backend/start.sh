#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p data
exec uv run --locked uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}" --workers 1
