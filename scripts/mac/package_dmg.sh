#!/usr/bin/env bash
# pi Manager - Build distributable .dmg (macOS)
# Usage: ./scripts/mac/package_dmg.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

APP_PATH="dist/pi-Manager.app"
DMG_DIR="dist/dmg"
DMG_NAME="pi-Manager"
DMG_OUT="$PROJECT_ROOT/dist/${DMG_NAME}.dmg"

echo "=========================================="
echo "  pi Manager - Build .dmg (macOS)"
echo "=========================================="
echo

# ── Check .app exists ──
if [ ! -d "$APP_PATH" ]; then
  echo "[ERROR] $APP_PATH not found. Run package.sh first:"
  echo "  ./scripts/mac/package.sh"
  exit 1
fi
echo "[1/5] Found .app: $APP_PATH"
echo

# ── Version ──
VERSION="$(defaults read "$(pwd)/$APP_PATH/Contents/Info" CFBundleShortVersionString 2>/dev/null || echo "1.0.0")"
echo "[2/5] Version: $VERSION"
echo

# ── Build staging folder with Applications symlink ──
echo "[3/5] Staging..."
rm -rf "$DMG_DIR"
mkdir -p "$DMG_DIR"
cp -R "$APP_PATH" "$DMG_DIR/"
ln -sf /Applications "$DMG_DIR/Applications"
echo "  Staged: $DMG_DIR"
echo

# ── Create DMG ──
echo "[4/5] Creating DMG..."
rm -f "$DMG_OUT"

# Create temporary read-write image
TMP_DMG="$DMG_DIR/tmp.dmg"
hdiutil create -volname "$DMG_NAME" -srcfolder "$DMG_DIR" -ov -format UDRW "$TMP_DMG" >/dev/null

# Convert to compressed read-only
hdiutil convert "$TMP_DMG" -format UDZO -o "$DMG_OUT" >/dev/null
rm -f "$TMP_DMG"

echo "[5/5] Done"
echo "Output: $DMG_OUT"
echo
echo "DMG size: $(du -sh "$DMG_OUT" | cut -f1)"
echo
echo "To open:"
echo "  open $DMG_OUT"
