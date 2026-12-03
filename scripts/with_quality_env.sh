#!/usr/bin/env bash
# Ensure a project-owned virtualenv with test/build deps, then run a command.
# Used by .engineering/quality-gates.json so checks do not depend on bare
# system Python modules (pytest/setuptools/flake8).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# GUI/stop-hook environments often lack Homebrew on PATH.
export PATH="/opt/homebrew/bin:/usr/local/bin:${PATH:-/usr/bin:/bin}"

if [[ $# -lt 1 ]]; then
  echo "usage: $0 <command> [args...]" >&2
  exit 2
fi

if command -v python3.12 >/dev/null 2>&1; then
  BOOTSTRAP_PYTHON=(python3.12)
elif command -v python3.11 >/dev/null 2>&1; then
  BOOTSTRAP_PYTHON=(python3.11)
else
  BOOTSTRAP_PYTHON=(python3)
fi

VENV="${NQL_QUALITY_VENV:-$ROOT/.venv}"
PYTHON="$VENV/bin/python"
STAMP="$VENV/.nql-quality-deps.stamp"
LOCKDIR="$VENV/.nql-quality-deps.lockdir"

hash_inputs() {
  # pyproject.toml + requirements.txt define the install surface for quality checks.
  shasum -a 256 pyproject.toml requirements.txt | shasum -a 256 | awk '{print $1}'
}

EXPECTED_HASH="$(hash_inputs)"

stamp_ok() {
  [[ -x "$PYTHON" && -f "$STAMP" && "$(cat "$STAMP")" == "$EXPECTED_HASH" ]]
}

bootstrap() {
  if [[ ! -x "$PYTHON" ]]; then
    "${BOOTSTRAP_PYTHON[@]}" -m venv "$VENV"
  fi
  "$PYTHON" -m pip install -q --upgrade pip
  # Match CI: editable package + dev extras; setuptools/wheel for setup.py builds;
  # flake8 for the lint gate.
  "$PYTHON" -m pip install -q -e ".[dev]" "setuptools>=77" wheel flake8
  printf '%s\n' "$EXPECTED_HASH" > "$STAMP"
}

if ! stamp_ok; then
  mkdir -p "$VENV"
  # Serialize bootstrap so concurrent gate/hook runs do not corrupt the venv.
  acquired=0
  for _ in $(seq 1 40); do
    if mkdir "$LOCKDIR" 2>/dev/null; then
      acquired=1
      break
    fi
    sleep 0.25
  done
  if [[ "$acquired" -ne 1 ]]; then
    echo "timed out waiting for quality-env lock at $LOCKDIR" >&2
    exit 1
  fi
  trap 'rmdir "$LOCKDIR" 2>/dev/null || true' EXIT
  if ! stamp_ok; then
    bootstrap
  fi
  rmdir "$LOCKDIR" 2>/dev/null || true
  trap - EXIT
fi

export PATH="$VENV/bin:$PATH"
exec "$@"
