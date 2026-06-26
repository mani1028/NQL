#!/usr/bin/env bash
# Run NQL API + Vite frontend for local testing.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "Starting NQL API on http://localhost:8900 ..."
python api/main.py &
API_PID=$!

cleanup() {
  kill "$API_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

sleep 1
echo "Starting frontend on http://localhost:5173 ..."
cd frontend && npm run dev
