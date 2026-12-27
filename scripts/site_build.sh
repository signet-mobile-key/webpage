#!/usr/bin/env bash
# Build the Signet One static site from local artifacts (default) or pinned CI releases.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT_REAL="$(cd "$ROOT" && pwd -P)"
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

if [ "$MODE" = "ci" ] && [ -z "${SIGNET_RELEASE_TOKEN:-}" ]; then
  echo "ERROR: SIGNET_RELEASE_TOKEN is required in CI mode (read-only contents access to firmware and case repositories)" >&2
  exit 1
fi

OUT="${SIGNET_OUTPUT_DIR:-$ROOT/_site}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd -P)"

if [ "$OUT" = "/" ] || [ "$OUT" = "$ROOT_REAL" ]; then
  echo "ERROR: output directory must be a staging directory, not / or the repository root" >&2
  exit 2
fi
case "$ROOT_REAL" in
  "$OUT"/*)
    echo "ERROR: output directory $OUT must not contain the repository root" >&2
    exit 2
    ;;
esac

rm -rf "$OUT"
mkdir -p "$OUT"

render_sources() {
  python3 "$ARTIFACTS" render-index "$CONFIG" "$ROOT/index.html" "$OUT/index.html"
  cp "$ROOT/styles.css" "$ROOT/app.js" "$OUT/"
}

install_ewt() {
  local vendor_dir="$1"
  if [ -n "${SIGNET_ESP_WEB_TOOLS_DIR:-}" ]; then
    python3 "$ARTIFACTS" install-esp-web-tools "$CONFIG" "$vendor_dir" \
      --local-dir "$SIGNET_ESP_WEB_TOOLS_DIR"
    return
  fi
  if [ "$MODE" = "local" ] && [ -d "$ROOT/vendor/esp-web-tools" ] && \
     python3 "$ARTIFACTS" check-esp-web-tools "$CONFIG" "$ROOT/vendor/esp-web-tools" >/dev/null 2>&1; then
    echo "Using existing pinned esp-web-tools in $ROOT/vendor/esp-web-tools"
    python3 "$ARTIFACTS" install-esp-web-tools "$CONFIG" "$vendor_dir" \
      --local-dir "$ROOT/vendor/esp-web-tools"
    return
  fi
  local args=(--cache-dir "$ROOT/.cache")
  if [ "${SIGNET_OFFLINE:-0}" = "1" ]; then
    args+=(--offline)
  fi
  python3 "$ARTIFACTS" install-esp-web-tools "$CONFIG" "$vendor_dir" "${args[@]}"
}

render_sources

if [ "$MODE" = "ci" ]; then
  python3 "$ARTIFACTS" fetch-firmware "$CONFIG" "$OUT/firmware"
  python3 "$ARTIFACTS" fetch-case "$CONFIG" "$OUT"
  install_ewt "$OUT/vendor/esp-web-tools"
else
  FW_REPO="${SIGNET_FIRMWARE_REPO:-${MIRA_FIRMWARE_REPO:-$ROOT/../esp32_firmware}}"
  DIST="${SIGNET_FIRMWARE_DIST:-${MIRA_FIRMWARE_DIST:-$FW_REPO/dist}}"
  SKIP_FIRMWARE="${SIGNET_SKIP_FIRMWARE:-${MIRA_SKIP_FIRMWARE:-0}}"
  SKIP_FIRMWARE_BUILD="${SIGNET_SKIP_FIRMWARE_BUILD:-0}"

  if [ "$SKIP_FIRMWARE" = "1" ]; then
    if [ ! -f "$ROOT/firmware/manifest.json" ]; then
      echo "ERROR: SIGNET_SKIP_FIRMWARE=1 but $ROOT/firmware/manifest.json is missing" >&2
      exit 1
    fi
    mkdir -p "$OUT/firmware"
    cp -a "$ROOT/firmware/." "$OUT/firmware/"
    echo "Using existing generated site firmware artifacts from $ROOT/firmware (SIGNET_SKIP_FIRMWARE=1)"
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
    mkdir -p "$OUT/firmware"
    cp "$DIST/manifest.json" "$OUT/firmware/"
    cp "$DIST"/signet_one-*.bin "$OUT/firmware/"
  fi

  CASE_REPO="${SIGNET_CASE_REPO:-${MIRA_CASE_REPO:-$ROOT/../esp32_case}}"
  RENDERS="${SIGNET_CASE_RENDERS:-$CASE_REPO/renders/web}"
  SYNC_CASE_ASSETS="${SIGNET_SYNC_CASE_ASSETS:-${MIRA_SYNC_CASE_ASSETS:-1}}"

  if [ -n "${SIGNET_ASSETS_DIR:-}" ]; then
    mkdir -p "$OUT/assets"
    cp -a "$SIGNET_ASSETS_DIR"/. "$OUT/assets/"
  elif [ "$SYNC_CASE_ASSETS" = "1" ] && [ -d "$RENDERS" ]; then
    python3 "$ARTIFACTS" install-case-renders "$RENDERS" "$OUT/assets"
  elif [ -d "$ROOT/assets" ] && [ -f "$ROOT/assets/hero.webp" ]; then
    mkdir -p "$OUT/assets"
    cp -a "$ROOT/assets/." "$OUT/assets/"
    echo "Using existing generated site assets from $ROOT/assets"
  else
    echo "ERROR: no case renders found at $RENDERS; set SIGNET_CASE_REPO, SIGNET_CASE_RENDERS or SIGNET_ASSETS_DIR, or build esp32_case renders" >&2
    exit 1
  fi

  install_ewt "$OUT/vendor/esp-web-tools"
fi

python3 "$ROOT/scripts/check_site.py" "$OUT" --config "$CONFIG"
python3 "$ROOT/scripts/test_check_site.py" -q
