#!/usr/bin/env bash
# Build/copy firmware artifacts, refresh optional case previews, and validate site.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CASE_REPO="${MIRA_CASE_REPO:-$ROOT/../esp32_case}"
FW_REPO="${MIRA_FIRMWARE_REPO:-$ROOT/../esp32_firmware}"
DIST="${MIRA_FIRMWARE_DIST:-$FW_REPO/dist}"

if [ "${MIRA_SKIP_FIRMWARE:-0}" != "1" ]; then
  bash "$FW_REPO/scripts/fw_build.sh"
fi

if [ -f "$DIST/manifest.json" ]; then
  rm -rf "$ROOT/firmware"
  mkdir -p "$ROOT/firmware"
  cp "$DIST/manifest.json" "$ROOT/firmware/"
  cp "$DIST"/mira_one-*.bin "$ROOT/firmware/"
elif [ "${MIRA_SKIP_FIRMWARE:-0}" = "1" ] && [ -f "$ROOT/firmware/manifest.json" ]; then
  echo "Using existing generated site firmware artifacts (MIRA_SKIP_FIRMWARE=1)"
else
  echo "ERROR: missing firmware artifacts in $DIST; build esp32_firmware or set MIRA_FIRMWARE_DIST" >&2
  exit 1
fi

if [ "${MIRA_SYNC_CASE_ASSETS:-1}" = "1" ] && [ -d "$CASE_REPO/images" ]; then
  for name in hero front back exploded; do
    cp "$CASE_REPO/images/$name.png" "$ROOT/assets/$name.png"
  done
fi

python3 "$ROOT/scripts/check_site.py" "$ROOT"
python3 "$ROOT/scripts/test_check_site.py" -q
