# Signet One site

Static single-page hardware guide, firmware overview, SSH-agent bridge guide and
browser flasher for **Signet One** — *Your key, on the move.* No framework, no
CDN and no external fonts or images: all assets are local.

This is the `esp32_site` repository, with remote `origin` set to
`git@github.com:signet-mobile-key/webpage.git` and assumed to be hosted on
GitHub Pages. Companion repositories are `esp32_case` (enclosure/CAD),
`esp32_firmware` (ESP-IDF firmware) and the separate
`signet-mobile-key/bridge` project (self-contained host SSH-agent bridge and
minimal macOS askpass glyph window).

## Build and validate

From this repository root:

```bash
bash scripts/site_build.sh    # builds/copies firmware artifacts + validates site
make site                     # same
make check                    # validate existing generated artifacts + tests
```

By default `site_build.sh` runs `../esp32_firmware/scripts/fw_build.sh`,
copies `manifest.json` and `signet_one-*.bin` from `../esp32_firmware/dist/`
into `firmware/`, and refreshes product renders and motion loops from
`../esp32_case/renders/web/` if that sibling checkout exists. Override sibling
locations with `SIGNET_FIRMWARE_REPO`, `SIGNET_FIRMWARE_DIST`,
`SIGNET_CASE_REPO`, or set `SIGNET_SKIP_FIRMWARE=1` to validate existing
generated artifacts without rebuilding or replacing them. Sync of case render
assets can be disabled with `SIGNET_SYNC_CASE_ASSETS=0`.

The generated `firmware/` directory is ignored and never committed; deployment
must build or provide those artifacts.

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
| `index.html` | Single-page guide: hardware build, wiring, firmware, SSH-agent bridge install, flash, status |
| `styles.css` | Self-contained Graphite Blueprint styling: cool graphite/blueprint palette, technical typography, ruler/grid motifs, inline line-art styling and reduced-motion-aware motion |
| `app.js` | Mobile navigation, active-section nav state, scroll reveal, simulated round-display glyphs and command copy helper |
| `assets/` | Local Blender product renders (WebP stills) and motion loops with posters: hero turntable, part and detail shots, and the optional exploded view |
| `firmware/` | Generated merged image and ESP Web Tools manifest (ignored; created by build/deploy) |
| `scripts/` | Site assembly, validation and checker unit tests |
| `vendor/esp-web-tools/` | Vendored `esp-web-tools` 10.5.2 browser bundle used by `<esp-web-install-button>` |

## Media slots

Product media is local-only and sized for the Graphite Blueprint layout:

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
The hardware instructions are derived from the CAD/tests, the flasher is built,
firmware host tests pass, and dual-slot OTA and rollback were validated on
the bench target. Physical print/fit/electrical/RF tests, YubiKey USB-C OTG touch
flows and the native macOS askpass runtime remain pending. The page states these
limits explicitly rather than claiming they are verified.
