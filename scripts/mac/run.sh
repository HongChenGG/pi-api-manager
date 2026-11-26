#!/usr/bin/env bash
# pi Manager - Run directly on macOS (development / temporary run)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

# ── Locate Python ──
PY=""
if command -v python3 &>/dev/null; then
  PY="python3"
elif command -v python &>/dev/null; then
  PY="python"
else
  echo "[ERROR] Python not found. Install via: brew install python python-tk"
  exit 1
fi

# ── Ensure tkinter is available ──
$PY -c "import tkinter" 2>/dev/null || {
  echo "[WARNING] tkinter not found. Try: brew install python-tk"
  echo "          Continuing anyway; the app may fail to start if tkinter is missing."
  echo
}

# ── Ensure customtkinter is installed ──
$PY -c "import customtkinter" 2>/dev/null || {
  echo "[INFO] customtkinter not found, installing..."
  $PY -m pip install -U customtkinter 2>&1 || {
    echo "[ERROR] Failed to install customtkinter"
    exit 1
  }
  echo
}

# ── Run main.py ──
exec $PY main.py
