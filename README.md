# MIRA ONE site

Static single-page hardware guide, firmware overview and browser flasher for
MIRA ONE. No framework, no CDN and no external fonts or images: all assets are
local.

This is the `esp32_site` repository. Companion repositories are
`esp32_case` (enclosure/CAD) and `esp32_firmware` (ESP-IDF firmware).

## Build and validate

From this repository root:

```bash
bash scripts/site_build.sh    # builds/copies firmware artifacts + validates site
make site                     # same
make check                    # validate existing generated artifacts + tests
```

By default `site_build.sh` runs `../esp32_firmware/scripts/fw_build.sh`,
copies `manifest.json` and the merged image from `../esp32_firmware/dist/` into
`firmware/`, and refreshes preview assets from `../esp32_case/images/` if that
sibling checkout exists. Override sibling locations with
`MIRA_FIRMWARE_REPO`, `MIRA_FIRMWARE_DIST`, `MIRA_CASE_REPO`, or set
`MIRA_SKIP_FIRMWARE=1` to validate existing generated artifacts. The generated
`firmware/` directory is ignored and never committed; deployment must build or
provide those artifacts.

To validate only the existing generated files:

```bash
python3 scripts/check_site.py
python3 -m unittest scripts/test_check_site.py -v
```

## Local preview

The flasher uses Web Serial, which browsers only expose on HTTPS or
`localhost`. A plain HTTP server on a LAN address will show the checker's
"needs HTTPS" message rather than the install button.

```bash
python3 -m http.server 8765 --bind 127.0.0.1
# open http://localhost:8765/
```

Use desktop Chrome or Edge. Firefox and Safari do not support Web Serial. The
page also documents the manual `esptool` fallback for offset `0x0` using the
merged image.

## Files

| File | Purpose |
|---|---|
| `index.html` | Single-page guide: hardware build, wiring, firmware, flash, status |
| `styles.css` | Self-contained dark responsive styling and reduced-motion-aware particle motif |
| `app.js` | Mobile navigation toggle and esptool command copy helper only |
| `assets/` | Copies of the OpenSCAD preview renders (`hero`, `front`, `back`, `exploded`) |
| `firmware/` | Generated merged image and ESP Web Tools manifest (ignored; created by build/deploy) |
| `scripts/` | Site assembly, validation and checker unit tests |
| `vendor/esp-web-tools/` | Vendored `esp-web-tools` 10.5.2 browser bundle used by `<esp-web-install-button>` |

## Vendored ESP Web Tools

`vendor/esp-web-tools/` contains the published `esp-web-tools` **10.5.2**
package `dist/` tree plus its `LICENSE` (Apache-2.0) and `package.json` from
the upstream npm package. The page loads the bundled browser entry
`vendor/esp-web-tools/dist/web/install-button.js`, which uses relative imports
for its chunks; no bare npm specifiers or CDN URLs are needed at runtime.

To update, fetch the package (`npm pack esp-web-tools@10`), copy its `dist/`
directory and license into `vendor/esp-web-tools/` preserving the `dist/`
layout, verify the `web/install-button.js` entry exists, and rerun the site
checker/tests.

## Status

The site, links, manifest and vendored module graph are checked automatically.
The hardware instructions are derived from the CAD/tests and the flasher is
built, but **no physical hardware print, fit, electrical, VPN, ACME/HTTPS or
browser flashing test has been performed yet**. The page describes the normal
HTTPS config UI, MagicDNS FQDN and tailnet/same-user access controls as
compile/host-verified only and states this explicitly.
