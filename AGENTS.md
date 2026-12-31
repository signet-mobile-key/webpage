# AGENTS.md — Signet One website (`webpage`)

## Purpose

Static single-page Signet One site and browser flasher: hardware/build guide,
firmware overview, companion/SSH-agent guide, and ESP Web Tools flasher.
No framework, CDN, external fonts, external images, or runtime third-party URLs.

## Repository boundaries

- Owns: `index.html`, `styles.css`, `app.js`, `config/releases.json`, build and
  validation scripts under `scripts/`, tests, and the GitHub Pages workflow.
- Consumes public release assets from `signet-mobile-key/firmware` and
  `signet-mobile-key/case`; it does not own firmware source, CAD/Blender source,
  PCB hardware, or the host companion.
- Source-only: `_site/`, `assets/`, `firmware/`, `vendor/`, `dist/`, and
  `.cache/` are generated/downloaded and ignored by Git. Never commit them or
  personal paths.

## Key files

| Path | Role |
| --- | --- |
| `index.html` | Page template; placeholders are rendered from `config/releases.json` |
| `styles.css`, `app.js` | Local styling, navigation, scroll/glyph behavior |
| `config/releases.json` | Pinned firmware/case releases and `esp-web-tools` URL/version/SHA-256 |
| `scripts/site_build.sh` | Local/CI staging build (`--mode local|ci`) |
| `scripts/site_artifacts.py` | Config validation, public-release download, checksum verification, 15-file render mapping |
| `scripts/check_site.py` | Site, manifest, local-asset, and ESP Web Tools module checks |
| `.github/workflows/pages.yml` | Test, build CI staging, upload, deploy GitHub Pages |
| `.github/dependabot.yml` | Weekly Actions/Python dependency updates |

## Build and test

Run from the repository root:

```bash
make validate-config   # validate config/releases.json
make test              # config validation + Python unit tests; no network/generated files needed
make site-ci           # download pinned public release assets into ignored _site/
make site              # local build using sibling firmware/case checkouts or local overrides
make check             # tests + site check when _site/ artifacts are present
```

Local preview (Web Serial requires HTTPS or `localhost`):

```bash
make site
python3 -m http.server 8765 --directory _site --bind 127.0.0.1
```

CI mode downloads directly from public GitHub release URLs and needs **no token
or repository secret**:

- firmware `v0.3.2`: `manifest.json` (whose top-level `ota` field names the
  app-only image), merged `signet_one-0.3.2.bin`, and app-only
  `signet_one-0.3.2-ota.bin`
- case `v0.1.2`: `signet-one-case-web.tar.gz` and `web-manifest.json`
- case archive root contains exactly the 15 paths in `RENDER_MAP`.
- `esp-web-tools` 10.5.2 npm tarball is pinned by URL and SHA-256 in
  `config/releases.json`.

## Content and contract rules

- Keep all shipped media local; no external CDN/font/image dependencies.
- Preserve the content/checker contract: required IDs, phrases, manifest name,
  flasher script path, and rendered firmware version/binary values.
- Preserve the firmware release contract: manifest `version` and `ota` fields,
  merged image at offset `0` for browser flashing, and app-only OTA image at
  most `0x1F0000` bytes. A merged image is never valid as the OTA asset.
- Assembly section should stay concise text steps plus the exploded view;
  prefer plain wording (for example native Swift/macOS, not “first-class Mac”).
- Report hardware limits honestly; do not claim physical printing/fit,
  electrical/RF, YubiKey touch, or macOS askpass runtime verification that has
  not happened.
- If release tags, asset names, or bundle contents change, update
  `config/releases.json`, contract tests, and the owning component workflows
  together.

## Git and GitHub conventions

- Repository and remotes use Git **SHA-256** object format. Do not downgrade to
  SHA-1; workflows use `actions/checkout@v6`.
- Publish only reviewed `main` history; never push old backup/design refs or
  tags (`git push --all/--tags/--mirror` is forbidden).
- No secrets or credentials in the repo. The site build does not use
  `SIGNET_RELEASE_TOKEN`.
- GitHub Pages source is **GitHub Actions**. Publish matching component
  releases before deploying the site.
- Do not authenticate to GitHub, create remotes, or push unless the project
  owner explicitly asks.

## Skills

Load the relevant project skill from `.agents/skills/`:

- `signet-site-release-contract` — update pinned firmware/case/vendor releases
  and keep the download/checksum/layout contract intact.
- `signet-site-content-build` — edit site content/styles/JS, build locally or
  from releases, and verify the rendered site.
