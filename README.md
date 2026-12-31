# Signet One site

Static single-page hardware guide, firmware overview, SSH-agent bridge guide and
browser flasher for **Signet One**, an ESP32-S3 hardware signer. No framework, no
CDN and no external fonts or images: all shipped assets are local.

This is the `esp32_site` (`webpage`) repository, with remote `origin` set to
`git@github.com:signet-mobile-key/webpage.git` and deployed to GitHub Pages.
Companion repositories are `case` (enclosure/CAD and Blender web renders),
`firmware` (ESP-IDF firmware), `hardware` (custom PCB and hardware-specific
case variant) and `signet-companion` (host SSH-agent bridge and macOS askpass
app).

## Source-only repository

Only source, scripts, tests, configuration and workflows are tracked. Generated
outputs are rebuilt or downloaded and are ignored by Git:

| Ignored path | Generated from |
|---|---|
| `_site/` | Staged site output used for local preview, CI and GitHub Pages (contains rendered `index.html`, `assets/`, `firmware/`, `vendor/`) |
| `assets/` | Optional local fallback copied from `../esp32_case/renders/web` or the `case` release bundle |
| `firmware/` | Optional local fallback copied from `../esp32_firmware/dist` or the `firmware` release |
| `vendor/esp-web-tools/` | Optional local fallback for the pinned `esp-web-tools` npm package (`dist/`, `LICENSE`, `package.json`) |
| `.cache/` | Downloaded pinned dependency cache |

`config/releases.json` is the source of truth for the pinned reproducible build
dependencies: firmware/case repository + release tag + asset names, and the
`esp-web-tools` npm URL/version/SHA-256.

## Build and validate

### Local mode (default)

Local mode keeps the offline/sibling-repository workflow and writes a clean,
ignored `_site/` staging directory with rendered firmware values for local
preview:

```bash
make site                     # bash scripts/site_build.sh --mode local
make check                    # unit tests + config validation + site check (when _site artifacts exist)
make test                     # unit tests + config validation only (no generated artifacts needed)
make validate-config          # validate config/releases.json
```

Local mode defaults:

- Firmware: runs `../esp32_firmware/scripts/fw_build.sh` and copies
  `manifest.json` and `signet_one-*.bin` (merged browser and app-only OTA
  images) from `../esp32_firmware/dist/`.
- Case renders: copies the required WebP/WebM/MP4 files from
  `../esp32_case/renders/web/` into `_site/assets/`.
- ESP Web Tools: reuses an installed pinned copy in `vendor/esp-web-tools/`;
  if missing, downloads the pinned npm tarball into `.cache/`, verifies its
  SHA-256, and installs `dist/`, `LICENSE` and `package.json` into
  `_site/vendor/esp-web-tools/`.

Local overrides:

| Variable | Effect |
|---|---|
| `SIGNET_FIRMWARE_REPO`, `SIGNET_FIRMWARE_DIST` | Sibling firmware checkout or prebuilt `dist/` directory |
| `SIGNET_SKIP_FIRMWARE=1` | Validate/copy existing `firmware/` without rebuilding or replacing it |
| `SIGNET_SKIP_FIRMWARE_BUILD=1` | Copy from `SIGNET_FIRMWARE_DIST` without running sibling `fw_build.sh` |
| `SIGNET_CASE_REPO`, `SIGNET_CASE_RENDERS` | Sibling case checkout or `renders/web` directory |
| `SIGNET_ASSETS_DIR` | Ready-to-use site `assets/` directory (site filenames already applied) |
| `SIGNET_SYNC_CASE_ASSETS=0` | Keep existing generated `assets/` without syncing |
| `SIGNET_ESP_WEB_TOOLS_DIR` | Extracted/local `esp-web-tools` package directory (contains `dist/`) |
| `SIGNET_OFFLINE=1` | Fail instead of downloading if the pinned tarball is not cached |
| `SIGNET_OUTPUT_DIR` | Alternate staging output directory (must be a separate directory, not the repo root) |

Legacy `MIRA_*` aliases remain accepted for the corresponding firmware/case
variables. `make check` validates the assembled site when `_site/assets/`,
`_site/firmware/manifest.json` and `_site/vendor/esp-web-tools/dist/` are
present and otherwise prints a clear skip message; run `make site` first for a
full site check.

### CI mode (pinned release artifacts)

CI mode downloads pinned release artifacts from the public component
repositories and assembles a clean `_site/` staging directory; it does not need
component source toolchains or GitHub tokens:

```bash
bash scripts/site_build.sh --mode ci
# or, with SIGNET_BUILD_MODE=ci in the environment:
make site-ci
```

Release assets are downloaded directly from the public GitHub release URLs
(`https://github.com/<owner>/<repo>/releases/download/<tag>/<asset>`), so no
GitHub API token or repository secret is required.

Expected pinned release assets (see `config/releases.json`):

- `signet-mobile-key/firmware` release `v0.3.2` from the firmware
  `.github/workflows/release.yml` workflow: `manifest.json` (its top-level
  `ota` field names `signet_one-0.3.2-ota.bin`), merged browser image
  `signet_one-0.3.2.bin` at offset `0`, and app-only OTA image
  `signet_one-0.3.2-ota.bin` within the `0x1F0000` app slot. The browser
  flasher uses the merged image; the OTA image is pinned and staged to verify
  the full release contract used by device and companion OTA updates.
- `signet-mobile-key/case` release `v0.1.2`:
  - `signet-one-case-web.tar.gz` containing exactly these 15 render paths at
    the archive root:
    `hero.webp`, `part_front_shell.webp`, `part_back_cover_interior.webp`,
    `closeup_display.webp`, `closeup_usb.webp`, `closeup_battery.webp`,
    `part_esp32.webp`, `part_screws.webp`, `rear_34.webp`,
    `loops/turntable.webm`, `loops/turntable.mp4`,
    `loops/turntable_poster.webp`, `loops/exploded.webm`,
    `loops/exploded.mp4`, `loops/exploded_poster.webp`.
  - `web-manifest.json` listing all 15 paths in `files[].path` and naming
    `signet-one-case-web.tar.gz` in `archive.file`; the build rejects missing
    paths, archive layout/name mismatches and invalid JSON.
- `esp-web-tools` `10.5.2` npm tarball, verified against the pinned SHA-256.

The checked-in configuration, site checker and tests enforce these exact asset
names and layouts. If a future release changes tags, filenames or bundle
contents, update `config/releases.json` and the contract tests together with
the component release workflows before enabling the Pages workflow.

### Local preview

The flasher uses Web Serial, which browsers only expose on HTTPS or
`localhost`. A plain HTTP server on a LAN address will show the checker's
"needs HTTPS" message rather than the install button.

```bash
make site
python3 -m http.server 8765 --directory _site --bind 127.0.0.1
# open http://localhost:8765/
```

Use desktop Chrome or Edge. Firefox and Safari do not support Web Serial. The
page also documents the manual `esptool` fallback for offset `0x0` using the
merged image.

## Files

| File | Purpose |
|---|---|
| `index.html` | Source template for the single-page guide (firmware version/binary placeholders are rendered from `config/releases.json`) |
| `styles.css` | Self-contained Graphite Blueprint styling with responsive/reduced-motion support |
| `app.js` | Mobile navigation, active-section nav state, scroll reveal, simulated round-display glyphs and command copy helper |
| `scripts/check_site.py` | Validator for HTML links, local assets, firmware manifest, ESP Web Tools module graph and shipped text |
| `scripts/test_check_site.py` | Unit tests for the site checker |
| `scripts/site_build.sh` | Local/CI build orchestration and validation |
| `scripts/site_artifacts.py` | Pinned dependency/release downloader, checksum verifier and case render mapper |
| `scripts/test_site_artifacts.py` | Unit tests for artifact mapping, checksum and configuration handling |
| `config/releases.json` | Pinned firmware/case release coordinates and `esp-web-tools` URL/SHA-256 |
| `.github/workflows/pages.yml` | Builds with CI mode, runs checks, uploads Pages artifact and deploys via official GitHub Pages Actions |
| `.github/dependabot.yml` | Weekly GitHub Actions and Python dependency update PRs |
| `requirements-dev.txt` | Placeholder for future pinned Python build/check dependencies (standard library today) |
| `assets/`, `firmware/`, `vendor/` | Generated/downloaded at build time (ignored) |

## Media slots

Enclosure media is generated from the `case` Blender renders and sized for the
Graphite Blueprint layout:

- **Hero** — `.hero-figure` is a fixed 1:1 slot. `assets/hero.webp` is the
  eager-loaded still and no-JS/reduced-motion fallback. The turntable loop
  (`assets/turntable.webm`/`.mp4`, poster `assets/turntable-poster.webp`) fades
  in only when motion is allowed, with a pause/play button; reduced-motion
  visitors keep the still.
- **Section headings** — each `.section-glyph` is a fixed round slot (132px
  desktop, 96px mobile). The `.glyph-canvas` element can be replaced by a local
  `<img class="glyph-media">` or looping `<video class="glyph-media">`; the
  glyph script only binds canvases carrying `data-glyph`.
- **Build plates** — `.image-card img` and `.render-card img` use 4:3 frames
  for the Blender part and detail WebP renders. `.motion-plate` holds the
  optional exploded-view loop, which loads only on play and falls back to its
  poster. All media must remain local (no external URLs).

## ESP Web Tools

The full `esp-web-tools` browser bundle is not tracked. Builds fetch the pinned
`esp-web-tools` **10.5.2** npm tarball, verify its SHA-256 against
`config/releases.json`, and install its `dist/` tree plus `LICENSE` and
`package.json` into the generated `vendor/esp-web-tools/` directory. The page
loads `vendor/esp-web-tools/dist/web/install-button.js`, which uses relative
imports for its chunks; no bare npm specifiers or CDN URLs are needed at
runtime.

For an offline local build, pre-populate `.cache/esp-web-tools-10.5.2.tgz`
with the verified tarball or point `SIGNET_ESP_WEB_TOOLS_DIR` at an extracted
package directory. To update, change the pinned version, URL and SHA-256 in
`config/releases.json`, then rerun the site checker/tests.

## GitHub Pages workflow

`.github/workflows/pages.yml` runs on pushes to `main` and on manual dispatch:

1. Checks out the repository and sets up Python.
2. Validates `config/releases.json` and runs the Python unit tests.
3. Builds `_site/` in CI mode by downloading the pinned assets from the public
   `firmware` and `case` GitHub releases.
4. Configures and uploads the Pages artifact, then deploys with the official
   `actions/configure-pages`, `actions/upload-pages-artifact` and
   `actions/deploy-pages` actions.

## Remote actions for the project owner

Local preparation does not contact GitHub. After reviewing the prepared branch
`repo-structure/source-only` (history rewritten to remove generated `assets/`
media and the vendored `vendor/esp-web-tools` tree), perform these remote steps:

1. The pre-restructure history is preserved locally by `design/blender-renders`,
   `design/graphite-blueprint`, `main`, `redesign/elegant`, the backup branch
   `backup/design-blender-renders`, and tags
   `backup/pre-restructure-design-blender-renders` and
   `backup/pre-restructure-main`. Review the rewritten branch, then promote it
   to `main` and push (force-push is expected because generated artifacts were
   removed from history).
2. Ensure `firmware` and `case` are public GitHub repositories with public
   releases; no Actions token secret is needed.
3. Publish matching releases in `firmware` (currently `v0.3.2`:
   `manifest.json`, `signet_one-0.3.2.bin`, and `signet_one-0.3.2-ota.bin` from
   its release workflow) and `case` (currently `v0.1.2`:
   `signet-one-case-web.tar.gz` + `web-manifest.json`), or update
   `config/releases.json` and contract tests to the chosen tags/asset names.
4. In repository Settings → Pages, set the source to **GitHub Actions**.
5. Push to `main` or manually run the **Build and deploy GitHub Pages**
   workflow.

## Status

The site, links, manifest and ESP Web Tools module graph are checked
automatically. The hardware instructions are derived from the CAD/tests, the
flasher is built, firmware host tests pass, and dual-slot OTA and rollback were
validated on the bench target. Physical print/fit/electrical/RF tests, YubiKey
USB-C OTG touch flows and the native macOS askpass runtime remain pending. The
page states these limits explicitly rather than claiming they are verified.
