---
name: signet-site-content-build
description: Use when editing the Signet One website page, styles, JavaScript, accessibility, or building/previewing the static site in esp32_site.
---

# Signet site content and build

## Overview

The site is a self-contained static page. Source stays in `index.html`,
`styles.css`, and `app.js`; generated staging goes to ignored `_site/`.

## Workflow

1. Edit source files only. Keep `index.html` placeholders compatible with the
   renderer in `scripts/site_artifacts.py` (`render-index`).
2. Keep all media and scripts local. No CDN, external fonts/images, or runtime
   third-party URLs.
3. Preserve required page structure and claims enforced by
   `scripts/check_site.py` (section IDs, required phrases, firmware manifest
   name, ESP Web Tools module path, rendered release values).
4. For UI changes, keep responsive layout, mobile navigation, reduced-motion
   behavior, keyboard/focus accessibility, and the round display glyphs
   functional.
5. For copy changes, keep Assembly concise (steps plus exploded view), use
   plain native terminology rather than marketing jargon, and state only
   verified status; do not invent hardware/firmware test results.
6. Build and verify:

   ```bash
   make test
   # Local sibling artifacts available:
   make site && make check
   # Public release network available:
   make site-ci && make check
   ```

   Preview with `python3 -m http.server 8765 --directory _site --bind 127.0.0.1`.
   Web Serial only works on HTTPS or `localhost` in desktop Chrome/Edge.

## Guardrails

- Never commit `_site/`, downloaded `assets/`, `firmware/`, `vendor/`, or
  `.cache/`.
- Do not edit generated files to fix a checker failure; fix the source/script.
- Do not add secrets or GitHub tokens.
- Do not force-push or touch unrelated repositories unless the owner asks.
