#!/usr/bin/env bash
# Run gitleaks with a PATH that works for GUI/stop-hook environments
# (Homebrew is often missing from Cursor.app's login PATH).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export PATH="/opt/homebrew/bin:/usr/local/bin:${PATH:-/usr/bin:/bin}"

if ! command -v gitleaks >/dev/null 2>&1; then
  echo "gitleaks not found on PATH=$PATH" >&2
  exit 127
fi

# Scan the repo tree; .gitleaks.toml allowlists build/venv artifacts.
exec gitleaks detect --source "$ROOT" --no-git -v
