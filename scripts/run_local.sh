#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

API_HOST="${API_HOST:-0.0.0.0}"
API_PORT="${API_PORT:-8000}"
UI_PORT="${UI_PORT:-8501}"
DATABASE_URL="${DATABASE_URL:-postgresql://postgres:testing@localhost:5434/envio-dev}"
FLOWWATCH_API_URL="${FLOWWATCH_API_URL:-http://localhost:${API_PORT}}"

if [[ ! -x "03_api/.venv/bin/uvicorn" ]]; then
  echo "Missing 03_api/.venv. Create it and install 03_api/requirements.txt first." >&2
  exit 1
fi

if [[ ! -x "03_api/.venv/bin/streamlit" ]]; then
  echo "Installing UI deps into 03_api/.venv (streamlit/pandas/requests)..."
  03_api/.venv/bin/pip install -r 05_ui/requirements.txt
fi

echo "Starting FlowWatch API on :${API_PORT} (DB: ${DATABASE_URL})"
(
  cd "$ROOT_DIR"
  PYTHONPATH=03_api DATABASE_URL="$DATABASE_URL" \
    03_api/.venv/bin/uvicorn app.main:app --host "$API_HOST" --port "$API_PORT"
) &
API_PID=$!

cleanup() {
  echo "Stopping..."
  kill "$API_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

sleep 1

echo "Starting Streamlit UI on :${UI_PORT} (API: ${FLOWWATCH_API_URL})"
cd "$ROOT_DIR/05_ui"
FLOWWATCH_API_URL="$FLOWWATCH_API_URL" \
  "$ROOT_DIR/03_api/.venv/bin/streamlit" run app.py --server.port "$UI_PORT" --server.address 0.0.0.0
