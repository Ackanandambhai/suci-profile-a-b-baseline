#!/usr/bin/env bash
# Creates the project-local Python virtual environment and records the
# software environment. No system-wide installation is performed.
set -euo pipefail
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="$PROJECT_ROOT/.venv"
ENV_DIR="$PROJECT_ROOT/environment"

pick_python() {
  # A candidate must be >= 3.10 and provide venv + ensurepip (Debian/Ubuntu
  # system Pythons lack ensurepip unless python3.X-venv is installed).
  for c in "${PYTHON:-}" python3.13 python3.12 python3.14 python3 "$HOME/miniconda3/bin/python3" "$HOME/.anaconda/bin/python3" "$HOME/anaconda3/bin/python3"; do
    [ -n "$c" ] || continue
    command -v "$c" >/dev/null 2>&1 || [ -x "$c" ] || continue
    if "$c" -c 'import sys, venv, ensurepip; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
      echo "$c"; return 0
    fi
  done
  return 1
}

# Remove a virtual environment left incomplete by an earlier failed attempt.
if [ -d "$VENV" ] && ! "$VENV/bin/python" -m pip --version >/dev/null 2>&1; then
  echo "removing incomplete virtual environment .venv"
  rm -rf -- "$PROJECT_ROOT/.venv"
fi
if [ ! -x "$VENV/bin/python" ]; then
  PYBIN="$(pick_python)" || { echo "No Python >= 3.10 with venv and ensurepip was found. Either set PYTHON=/path/to/python3 or install python3-venv (system package)."; exit 1; }
  echo "creating .venv with $("$PYBIN" -V)"
  mkdir -p "$PROJECT_ROOT/logs"
  if ! "$PYBIN" -m venv "$VENV" 2>"$PROJECT_ROOT/logs/venv_error.log"; then
    sed "s|$PROJECT_ROOT|\$PROJECT_ROOT|g" "$PROJECT_ROOT/logs/venv_error.log"
    echo "venv creation failed. On Ubuntu this usually needs the system package python3-venv"
    echo "(sudo apt install python3-venv), or set PYTHON=\$HOME/miniconda3/bin/python3 and re-run."
    exit 1
  fi
fi
PY="$VENV/bin/python"
"$PY" -m pip install --quiet --upgrade pip
if ! "$PY" -m pip install --quiet -r "$ENV_DIR/requirements.lock"; then
  echo "exact lock versions unavailable for $("$PY" -V); installing compatible ranges"
  "$PY" -m pip install --quiet -r "$ENV_DIR/requirements.txt"
fi
"$PY" -m pip install --quiet -e "$PROJECT_ROOT" --no-deps
"$PY" -m pip freeze --exclude-editable > "$ENV_DIR/pip_freeze.txt"
"$PY" "$PROJECT_ROOT/benchmarks/sysinfo.py" > "$ENV_DIR/system_info.json"
echo "environment ready: $("$PY" -V); details in environment/system_info.json and environment/pip_freeze.txt"
