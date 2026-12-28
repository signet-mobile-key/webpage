---
name: signet-site-release-contract
description: Use when updating pinned firmware, case, or esp-web-tools versions/assets in the website, or changing release download/validation logic in esp32_site.
---

# Signet site release contract

## Overview

`config/releases.json` pins every external artifact the site ships. The build
downloads public GitHub release assets directly (no token) and rejects missing
or mismatched layouts before deployment.

## Workflow

1. Confirm the owning repository published a public release with the exact
   tag and assets. Expected current contract:
   - firmware: `manifest.json` (with top-level `ota` naming the app-only
     image), merged `signet_one-<version>.bin`, and app-only
     `signet_one-<version>-ota.bin` within the `0x1F0000` app slot
   - case: `signet-one-case-web.tar.gz`, `web-manifest.json`
   - case archive: exact 15 paths at archive root matching
     `scripts/site_artifacts.py` `RENDER_MAP`
2. Update `config/releases.json`; keep the existing schema and repository
   coordinates. For a new `esp-web-tools` version, update `version`, `url`,
   and the verified `sha256`.
3. If names/layouts actually changed, update `scripts/site_artifacts.py`,
   `scripts/check_site.py`, and both test files in the same change. Do not
   weaken validation to make a release fit; fix the release contract instead.
4. Validate:

   ```bash
   make validate-config
   make test
   # When network/releases are available:
   SIGNET_OUTPUT_DIR=/tmp/signet-site-ci bash scripts/site_build.sh --mode ci
   python3 scripts/check_site.py /tmp/signet-site-ci --config config/releases.json
   ```

5. Check `git status`: `_site/`, `assets/`, `firmware/`, `vendor/`, `dist/`,
   `.cache/` must remain untracked/ignored.

## Guardrails

- Downloads must use direct public release URLs; never add tokens, GitHub API
  secrets, or private credentials.
- Keep HTTPS-only redirect handling and checksum verification for pinned
  npm tarballs.
- Never commit generated binaries, media, vendored packages, or absolute local
  paths.
- Coordinate version bumps with the owning `firmware`/`case` release workflow
  and update the website only after the release assets exist.
- Repository history/remotes are SHA-256; do not rewrite or push backup refs.
