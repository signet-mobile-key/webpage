#!/usr/bin/env bash
# Build/copy firmware artifacts, refresh optional case previews, and validate site.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CASE_REPO="${SIGNET_CASE_REPO:-${MIRA_CASE_REPO:-$ROOT/../esp32_case}}"
FW_REPO="${SIGNET_FIRMWARE_REPO:-${MIRA_FIRMWARE_REPO:-$ROOT/../esp32_firmware}}"
DIST="${SIGNET_FIRMWARE_DIST:-${MIRA_FIRMWARE_DIST:-$FW_REPO/dist}}"
SKIP_FIRMWARE="${SIGNET_SKIP_FIRMWARE:-${MIRA_SKIP_FIRMWARE:-0}}"
SYNC_CASE_ASSETS="${SIGNET_SYNC_CASE_ASSETS:-${MIRA_SYNC_CASE_ASSETS:-1}}"

if [ "$SKIP_FIRMWARE" != "1" ]; then
  bash "$FW_REPO/scripts/fw_build.sh"
fi

if [ "$SKIP_FIRMWARE" = "1" ]; then
  if [ ! -f "$ROOT/firmware/manifest.json" ]; then
    echo "ERROR: SIGNET_SKIP_FIRMWARE=1 but $ROOT/firmware/manifest.json is missing" >&2
    exit 1
  fi
  echo "Using existing generated site firmware artifacts (SIGNET_SKIP_FIRMWARE=1)"
else
  if [ ! -f "$DIST/manifest.json" ]; then
    echo "ERROR: missing firmware manifest in $DIST; build esp32_firmware or set SIGNET_FIRMWARE_DIST" >&2
    exit 1
  fi
  if ! compgen -G "$DIST/signet_one-*.bin" > /dev/null; then
    echo "ERROR: missing signet_one-*.bin in $DIST; build esp32_firmware or set SIGNET_FIRMWARE_DIST" >&2
    exit 1
  fi
  rm -rf "$ROOT/firmware"
  mkdir -p "$ROOT/firmware"
  cp "$DIST/manifest.json" "$ROOT/firmware/"
  cp "$DIST"/signet_one-*.bin "$ROOT/firmware/"
fi

if [ "$SYNC_CASE_ASSETS" = "1" ] && [ -d "$CASE_REPO/images" ]; then
  for name in hero front back exploded; do
    cp "$CASE_REPO/images/$name.png" "$ROOT/assets/$name.png"
  done
fi

python3 "$ROOT/scripts/check_site.py" "$ROOT"
python3 "$ROOT/scripts/test_check_site.py" -q
