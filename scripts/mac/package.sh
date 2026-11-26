#!/usr/bin/env bash
# pi Manager - Build .app (macOS)
# Must be run on macOS with Python 3.10+ and Homebrew.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

echo "=========================================="
echo "  pi Manager - Build .app (macOS)"
echo "=========================================="
echo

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

echo "[1/7] Python:"
$PY --version
echo

# ── Ensure tkinter is available ──
$PY -c "import tkinter" 2>/dev/null || {
  echo "[WARNING] tkinter not found. Try: brew install python-tk"
  echo "          Continuing anyway; build may fail if tkinter is missing."
  echo
}

# ── Install build dependencies ──
echo "[2/7] Install deps..."
$PY -m pip install -U pip pyinstaller customtkinter 2>&1 || true
echo

# ── Generate .icns icon (if missing) ──
echo "[3/7] Prepare icon..."
if [ ! -f "pi_manager.icns" ] && [ -f "pi_manager.ico" ]; then
  $PY scripts/mac/make_icns.py || echo "  [warn] icns generation skipped"
fi
ICON_FLAG=""
if [ -f "pi_manager.icns" ]; then
  ICON_FLAG="--icon pi_manager.icns"
fi
echo

# ── Clean old build ──
echo "[4/7] Clean old build..."
rm -rf build dist *.spec
echo

# ── Detect architecture ──
ARCH="$(uname -m)"
echo "[5/7] Architecture: $ARCH"
echo

# ── Build .app bundle (non-onefile = faster launch) ──
echo "[6/7] Building .app with PyInstaller..."
# Locate Python framework Tcl/Tk data (Python.org builds bundle them)
PY_PREFIX="$($PY -c 'import sys; print(sys.prefix)')"
TK_SCRIPTS="$PY_PREFIX/Frameworks/Tk.framework/Versions/8.6/Resources/Scripts"
TCL_SCRIPTS="$PY_PREFIX/Frameworks/Tcl.framework/Versions/8.6/Resources/Scripts"
if [ -d "$TK_SCRIPTS" ] && [ -d "$TCL_SCRIPTS" ]; then
  export TK_LIBRARY="$TK_SCRIPTS"
  export TCL_LIBRARY="$TCL_SCRIPTS"
  TKTCL_ADDDATA="--add-data $TCL_SCRIPTS:_tcl_data --add-data $TK_SCRIPTS:_tk_data"
  echo "  Tcl/Tk data: $PY_PREFIX/Frameworks"
else
  TKTCL_ADDDATA=""
  echo "  [warn] Python Tcl/Tk framework not found at $PY_PREFIX/Frameworks"
fi
$PY -m PyInstaller \
  --noconfirm \
  --clean \
  --windowed \
  --name "pi-Manager" \
  --osx-bundle-identifier "com.pi.manager" \
  $TKTCL_ADDDATA \
  $ICON_FLAG \
  main.py

echo

# Set version in Info.plist
PLIST="dist/pi-Manager.app/Contents/Info.plist"
if [ -f "$PLIST" ]; then
  /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString 1.0.0" "$PLIST" 2>/dev/null || true
  /usr/libexec/PlistBuddy -c "Set :CFBundleVersion 1" "$PLIST" 2>/dev/null || true
fi
echo
# ── Result ──
APP_PATH="dist/pi-Manager.app"
if [ -d "$APP_PATH" ]; then
  echo "[7/7] Done"
  echo "Output: $PROJECT_ROOT/$APP_PATH"
  echo
  echo "Build successful!"
  echo
  echo "If macOS blocks the app, run:"
  echo "  xattr -dr com.apple.quarantine $APP_PATH"
  echo
  echo "To open:"
  echo "  open $APP_PATH"
else
  echo "[WARNING] .app bundle not found in dist folder."
  echo "          Check the PyInstaller output above for errors."
  exit 1
fi
