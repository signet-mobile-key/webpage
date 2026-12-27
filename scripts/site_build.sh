#!/usr/bin/env bash
# Build the Signet One static site from local artifacts (default) or pinned CI releases.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG="$ROOT/config/releases.json"
ARTIFACTS="$ROOT/scripts/site_artifacts.py"
MODE="${SIGNET_BUILD_MODE:-local}"

while [ "$#" -gt 0 ]; do
  case "$1" in
    --mode)
      MODE="${2:?--mode requires local or ci}"
      shift 2
      ;;
    --ci)
      MODE="ci"
      shift
      ;;
    --local)
      MODE="local"
      shift
      ;;
    -h|--help)
      echo "Usage: $0 [--mode local|ci] [--local|--ci]"
      echo "Local mode uses sibling repositories or local artifact overrides."
      echo "CI mode downloads pinned release artifacts and requires SIGNET_RELEASE_TOKEN."
      exit 0
      ;;
    *)
      echo "ERROR: unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

case "$MODE" in
  local|ci) ;;
  *)
    echo "ERROR: build mode must be 'local' or 'ci', got '$MODE'" >&2
    exit 2
    ;;
esac

if [ "$MODE" = "ci" ]; then
  OUT="${SIGNET_OUTPUT_DIR:-$ROOT/_site}"
else
  OUT="${SIGNET_OUTPUT_DIR:-$ROOT}"
fi

mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd -P)"
ROOT_REAL="$(cd "$ROOT" && pwd -P)"

copy_sources() {
  local file
  for file in index.html styles.css app.js; do
    if [ "$OUT/$file" = "$ROOT_REAL/$file" ]; then
      continue
    fi
    cp "$ROOT/$file" "$OUT/$file"
  done
}

install_ewt() {
  local vendor_dir="$1"
  if [ -n "${SIGNET_ESP_WEB_TOOLS_DIR:-}" ]; then
    python3 "$ARTIFACTS" install-esp-web-tools "$CONFIG" "$vendor_dir" \
      --local-dir "$SIGNET_ESP_WEB_TOOLS_DIR"
    return
  fi
  if [ "$MODE" = "local" ] && \
     python3 "$ARTIFACTS" check-esp-web-tools "$CONFIG" "$vendor_dir" >/dev/null 2>&1; then
    echo "Using existing pinned esp-web-tools in $vendor_dir"
    return
  fi
  local args=(--cache-dir "$ROOT/.cache")
  if [ "${SIGNET_OFFLINE:-0}" = "1" ]; then
    args+=(--offline)
  fi
  python3 "$ARTIFACTS" install-esp-web-tools "$CONFIG" "$vendor_dir" "${args[@]}"
}

if [ "$MODE" = "ci" ]; then
  if [ "$OUT" = "$ROOT_REAL" ]; then
    echo "ERROR: CI mode requires a separate staging directory (SIGNET_OUTPUT_DIR), not the repo root" >&2
    exit 2
  fi
  if [ -z "${SIGNET_RELEASE_TOKEN:-}" ]; then
    echo "ERROR: SIGNET_RELEASE_TOKEN is required in CI mode (read-only contents access to firmware and case repositories)" >&2
    exit 1
  fi
  rm -rf "$OUT"
  mkdir -p "$OUT"
  copy_sources
  python3 "$ARTIFACTS" fetch-firmware "$CONFIG" "$OUT/firmware"
  python3 "$ARTIFACTS" fetch-case "$CONFIG" "$OUT"
  install_ewt "$OUT/vendor/esp-web-tools"
else
  copy_sources

  FW_REPO="${SIGNET_FIRMWARE_REPO:-${MIRA_FIRMWARE_REPO:-$ROOT/../esp32_firmware}}"
  DIST="${SIGNET_FIRMWARE_DIST:-${MIRA_FIRMWARE_DIST:-$FW_REPO/dist}}"
  SKIP_FIRMWARE="${SIGNET_SKIP_FIRMWARE:-${MIRA_SKIP_FIRMWARE:-0}}"
  SKIP_FIRMWARE_BUILD="${SIGNET_SKIP_FIRMWARE_BUILD:-0}"

  if [ "$SKIP_FIRMWARE" = "1" ]; then
    if [ ! -f "$OUT/firmware/manifest.json" ]; then
      echo "ERROR: SIGNET_SKIP_FIRMWARE=1 but $OUT/firmware/manifest.json is missing" >&2
      exit 1
    fi
    echo "Using existing generated site firmware artifacts (SIGNET_SKIP_FIRMWARE=1)"
  else
    if [ "$SKIP_FIRMWARE_BUILD" != "1" ] && [ -f "$FW_REPO/scripts/fw_build.sh" ]; then
      bash "$FW_REPO/scripts/fw_build.sh"
    fi
    if [ ! -f "$DIST/manifest.json" ]; then
      echo "ERROR: missing firmware manifest in $DIST; build esp32_firmware or set SIGNET_FIRMWARE_DIST" >&2
      exit 1
    fi
    if ! compgen -G "$DIST/signet_one-*.bin" > /dev/null; then
      echo "ERROR: missing signet_one-*.bin in $DIST; build esp32_firmware or set SIGNET_FIRMWARE_DIST" >&2
      exit 1
    fi
    rm -rf "$OUT/firmware"
    mkdir -p "$OUT/firmware"
    cp "$DIST/manifest.json" "$OUT/firmware/"
    cp "$DIST"/signet_one-*.bin "$OUT/firmware/"
  fi

  CASE_REPO="${SIGNET_CASE_REPO:-${MIRA_CASE_REPO:-$ROOT/../esp32_case}}"
  RENDERS="${SIGNET_CASE_RENDERS:-$CASE_REPO/renders/web}"
  SYNC_CASE_ASSETS="${SIGNET_SYNC_CASE_ASSETS:-${MIRA_SYNC_CASE_ASSETS:-1}}"

  if [ -n "${SIGNET_ASSETS_DIR:-}" ]; then
    rm -rf "$OUT/assets"
    mkdir -p "$OUT/assets"
    cp -a "$SIGNET_ASSETS_DIR"/. "$OUT/assets/"
  elif [ "$SYNC_CASE_ASSETS" = "1" ] && [ -d "$RENDERS" ]; then
    mkdir -p "$OUT/assets"
    python3 "$ARTIFACTS" install-case-renders "$RENDERS" "$OUT/assets"
  elif [ -d "$OUT/assets" ] && [ -f "$OUT/assets/hero.webp" ]; then
    echo "Using existing generated site assets in $OUT/assets"
  else
    echo "ERROR: no case renders found at $RENDERS; set SIGNET_CASE_REPO, SIGNET_CASE_RENDERS or SIGNET_ASSETS_DIR, or build esp32_case renders" >&2
    exit 1
  fi

  install_ewt "$OUT/vendor/esp-web-tools"
fi

python3 "$ROOT/scripts/check_site.py" "$OUT"
python3 "$ROOT/scripts/test_check_site.py" -q
