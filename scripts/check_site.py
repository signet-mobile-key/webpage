#!/usr/bin/env python3
"""Validate the static Signet One site, firmware manifest and local assets."""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
from html.parser import HTMLParser

import site_artifacts

REQUIRED_PHRASES = [
    "signet one",
    "esp32-s3 hardware signer",
    "bill of materials",
    "printing",
    "assembly steps",
    "first-time setup",
    "tailscale",
    "headscale",
    "dual-stack",
    "ipv6-only",
    "never hold boot at power-up",
    "nvs encryption",
    "revocable",
    "not tested on hardware",
    "pending hardware tests",
    "ssh-agent bridge",
    "self-contained",
    "no system vpn",
    "ssh_auth_sock",
    "askpass",
    "verified tls",
]

REQUIRED_IDS = ["build", "wiring", "firmware", "agent", "flash", "status"]
REQUIRED_SCRIPT = "vendor/esp-web-tools/dist/web/install-button.js"
EXPECTED_MANIFEST_NAME = "Signet One"
MAX_OTA_IMAGE_BYTES = 0x1F0000
DEFAULT_CONFIG = pathlib.Path(__file__).resolve().parent.parent / "config" / "releases.json"


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.anchors: list[str] = []
        self.asset_refs: list[tuple[str, str]] = []
        self.install_button = False
        self._in_style = False
        self._styles: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {k.lower(): (v or "") for k, v in attrs}
        if "id" in values:
            self.ids.add(values["id"])
        if tag.lower() == "esp-web-install-button":
            self.install_button = True
        if tag.lower() == "a" and "href" in values:
            self.anchors.append(values["href"])
        if tag.lower() == "link" and "href" in values:
            self.asset_refs.append(("href", values["href"]))
        if "src" in values:
            self.asset_refs.append(("src", values["src"]))
        if tag.lower() == "style":
            self._in_style = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "style":
            self._in_style = False

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self._styles.append(data)


def _local_path(site_dir: pathlib.Path, ref: str) -> pathlib.Path | None:
    if ref.startswith(("#", "mailto:", "tel:", "data:", "javascript:")):
        return None
    if ref.startswith("//") or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", ref):
        return None
    clean = ref.split("#", 1)[0].split("?", 1)[0]
    if not clean:
        return None
    candidate = (site_dir / clean).resolve()
    try:
        candidate.relative_to(site_dir.resolve())
    except ValueError:
        return candidate  # triggers outside-site error
    return candidate


def _load_release_config(site_dir: pathlib.Path, repo_root: pathlib.Path | None,
                         releases_config: pathlib.Path | None) -> tuple[dict | None, str | None]:
    candidates: list[pathlib.Path] = []
    if releases_config is not None:
        candidates.append(releases_config)
    elif repo_root is not None:
        candidates.append(repo_root / "config" / "releases.json")
        candidates.append(site_dir / "config" / "releases.json")
    else:
        candidates.append(site_dir / "config" / "releases.json")
        candidates.append(DEFAULT_CONFIG)
    config_path = next((path for path in candidates if path.is_file()), None)
    if config_path is None:
        return None, f"missing release config (looked in: {', '.join(str(p) for p in candidates)})"
    try:
        return site_artifacts.load_config(config_path), None
    except site_artifacts.ArtifactError as exc:
        return None, f"invalid release config {config_path}: {exc}"


def check_site(site_dir: pathlib.Path, repo_root: pathlib.Path | None = None,
               releases_config: pathlib.Path | None = None) -> list[str]:
    errors: list[str] = []
    index = site_dir / "index.html"
    if not index.is_file():
        return [f"missing {index}"]

    config, config_error = _load_release_config(site_dir, repo_root, releases_config)
    if config_error:
        errors.append(config_error)
    expected_version = ""
    expected_binary = ""
    expected_ota = ""
    expected_case_bundle = ""
    if config is not None:
        expected_version = str(config["site"]["firmware_version"])
        expected_binary = str(config["firmware"]["assets"]["binary"])
        expected_ota = str(config["firmware"]["assets"]["ota"])
        expected_case_bundle = str(config["case"]["assets"]["web_bundle"])

    html_text = index.read_text(encoding="utf-8")
    lower = html_text.lower()
    parser = PageParser()
    try:
        parser.feed(html_text)
    except Exception as exc:  # pragma: no cover - malformed HTML diagnostics
        errors.append(f"could not parse index.html: {exc}")

    for required_id in REQUIRED_IDS:
        if required_id not in parser.ids:
            errors.append(f"missing section id #{required_id}")
    for phrase in REQUIRED_PHRASES:
        if phrase not in lower:
            errors.append(f"missing required content phrase: {phrase!r}")
    for anchor in parser.anchors:
        if anchor.startswith("#"):
            target = anchor[1:]
            if target and target not in parser.ids:
                errors.append(f"anchor {anchor} has no matching id")
        elif anchor.startswith(("http://", "https://")):
            errors.append(f"external link not allowed: {anchor}")
        else:
            path = _local_path(site_dir, anchor)
            if path is not None and not path.is_file():
                errors.append(f"broken link {anchor}")

    for kind, ref in parser.asset_refs:
        if ref.startswith(("http://", "https://", "//")):
            errors.append(f"external asset not allowed ({kind}): {ref}")
            continue
        path = _local_path(site_dir, ref)
        if path is None:
            if not ref.startswith(("#", "data:")):
                errors.append(f"invalid asset reference ({kind}): {ref}")
            continue
        try:
            path.relative_to(site_dir.resolve())
        except ValueError:
            errors.append(f"asset escapes site directory: {ref}")
            continue
        if not path.is_file():
            errors.append(f"missing asset: {ref}")
    if not parser.install_button:
        errors.append("missing <esp-web-install-button>")

    if not (site_dir / REQUIRED_SCRIPT).is_file():
        errors.append(f"missing vendored ESP Web Tools module: {REQUIRED_SCRIPT}")

    for dest_name in sorted(set(site_artifacts.RENDER_MAP.values())):
        rel = f"assets/{dest_name}"
        if not (site_dir / rel).is_file():
            errors.append(f"missing required render asset: {rel}")

    web_manifest_path = site_dir / "web-manifest.json"
    if web_manifest_path.is_file():
        try:
            site_artifacts.validate_case_web_manifest(
                json.loads(web_manifest_path.read_text(encoding="utf-8")),
                expected_archive=expected_case_bundle or None,
            )
        except json.JSONDecodeError as exc:
            errors.append(f"web-manifest.json is not valid JSON: {exc}")
        except site_artifacts.ArtifactError as exc:
            errors.append(str(exc))

    if expected_version and f"v{expected_version}" not in html_text:
        errors.append(f"page does not show firmware version 'v{expected_version}'")
    if expected_binary and expected_binary not in html_text:
        errors.append(f"page does not show firmware binary {expected_binary!r}")

    # CSS must not reference external assets.
    for css in sorted(site_dir.rglob("*.css")):
        css_text = css.read_text(encoding="utf-8", errors="replace")
        for match in re.finditer(r"url\(\s*['\"]?([^'\")]+)", css_text, re.I):
            ref = match.group(1).strip()
            if ref.startswith(("http://", "https://", "//")):
                errors.append(f"external CSS asset in {css.name}: {ref}")
            elif not ref.startswith("data:"):
                css_path = _local_path(css.parent, ref)
                if css_path is not None and not css_path.is_file():
                    errors.append(f"missing CSS asset in {css.name}: {ref}")

    # The vendored browser entry and everything it imports must stay local and
    # resolve to files in the site (no CDN or bare module specifiers).
    entry = site_dir / REQUIRED_SCRIPT
    if entry.is_file():
        pending = [entry]
        seen: set[pathlib.Path] = set()
        while pending:
            js = pending.pop()
            if js in seen:
                continue
            seen.add(js)
            js_text = js.read_text(encoding="utf-8", errors="replace")
            for match in re.finditer(r"""(?:from\s*|import\s*\(?\s*)["']([^"']+)["']""", js_text):
                spec = match.group(1)
                if not spec.startswith((".", "/")):
                    errors.append(f"non-relative module import in {js.relative_to(site_dir)}: {spec}")
                    continue
                target = (js.parent / spec).resolve() if spec.startswith(".") else (site_dir / spec.lstrip("/")).resolve()
                try:
                    target.relative_to(site_dir.resolve())
                except ValueError:
                    errors.append(f"module import escapes site: {spec}")
                    continue
                if target.suffix != ".js":
                    target = target.with_suffix(".js")
                if not target.is_file():
                    errors.append(f"missing module import in {js.relative_to(site_dir)}: {spec}")
                else:
                    pending.append(target)

    manifest_path = site_dir / "firmware" / "manifest.json"
    if not manifest_path.is_file():
        errors.append("missing firmware/manifest.json")
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"invalid firmware manifest JSON: {exc}")
            manifest = None
        if isinstance(manifest, dict):
            if manifest.get("name") != EXPECTED_MANIFEST_NAME:
                errors.append(f"manifest name must be {EXPECTED_MANIFEST_NAME}")
            version = str(manifest.get("version", ""))
            if not version:
                errors.append("manifest version is missing")
            elif expected_version and version != expected_version:
                errors.append(f"manifest version must be {expected_version}")
            if version and f"v{version}" not in html_text:
                errors.append(f"page does not show firmware version 'v{version}'")
            if expected_ota:
                if manifest.get("ota") != expected_ota:
                    errors.append(f"manifest ota must be {expected_ota}")
                ota_path = (manifest_path.parent / expected_ota).resolve()
                try:
                    ota_path.relative_to(site_dir.resolve())
                except ValueError:
                    errors.append(f"OTA firmware path escapes site directory: {expected_ota}")
                    ota_path = None
                if ota_path is not None:
                    if not ota_path.is_file():
                        errors.append(f"missing OTA firmware image: {expected_ota}")
                    elif ota_path.stat().st_size == 0:
                        errors.append(f"OTA firmware image is empty: {expected_ota}")
                    elif ota_path.stat().st_size > MAX_OTA_IMAGE_BYTES:
                        errors.append(
                            f"OTA firmware image {expected_ota} exceeds app slot maximum "
                            f"{MAX_OTA_IMAGE_BYTES} bytes ({ota_path.stat().st_size} bytes)"
                        )
            builds = manifest.get("builds")
            if not isinstance(builds, list) or not builds:
                errors.append("manifest has no builds")
            else:
                merged_path: pathlib.Path | None = None
                for build in builds:
                    if not isinstance(build, dict):
                        errors.append("manifest build is not an object")
                        continue
                    if build.get("chipFamily") != "ESP32-S3":
                        errors.append(f"manifest chipFamily must be ESP32-S3, got {build.get('chipFamily')!r}")
                    parts = build.get("parts")
                    if not isinstance(parts, list) or not parts:
                        errors.append("manifest build has no parts")
                        continue
                    for part in parts:
                        if not isinstance(part, dict):
                            errors.append("manifest part is not an object")
                            continue
                        offset = part.get("offset")
                        if offset != 0:
                            errors.append(f"merged image part offset must be 0, got {offset!r}")
                        rel = part.get("path")
                        if not isinstance(rel, str) or not rel:
                            errors.append("manifest part path is missing")
                            continue
                        if expected_binary and rel != expected_binary:
                            errors.append(f"manifest part path must be {expected_binary}")
                        bin_path = (manifest_path.parent / rel).resolve()
                        try:
                            bin_path.relative_to(site_dir.resolve())
                        except ValueError:
                            errors.append(f"firmware path escapes site directory: {rel}")
                            continue
                        if not bin_path.is_file():
                            errors.append(f"missing firmware binary: {rel}")
                        else:
                            merged_path = bin_path
                            if bin_path.stat().st_size < 512 * 1024:
                                errors.append(f"firmware binary looks too small: {rel} ({bin_path.stat().st_size} bytes)")
                if expected_ota:
                    ota_path = (manifest_path.parent / expected_ota).resolve()
                    if (merged_path is not None and ota_path.is_file()
                            and ota_path.stat().st_size == merged_path.stat().st_size
                            and ota_path.read_bytes() == merged_path.read_bytes()):
                        errors.append("OTA firmware image must be the app-only image, not the merged flash image")
        elif manifest is not None:
            errors.append("manifest root must be an object")

    # No workspace/build paths or obvious secret values in shipped text.
    for path in [index, *(site_dir.glob("*.css")), *(site_dir.glob("*.js"))]:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for forbidden in ("/workspace/", "/tmp/opencode", "tskey-"):
            if forbidden in text:
                errors.append(f"forbidden build/secret text {forbidden!r} in {path.name}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site_dir", nargs="?", default="_site", type=pathlib.Path)
    parser.add_argument("--config", type=pathlib.Path,
                        help="path to pinned config/releases.json (defaults to repo config)")
    args = parser.parse_args(argv)
    site_dir = args.site_dir.resolve()
    errors = check_site(site_dir, releases_config=args.config)
    if errors:
        print("Site check FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1
    print(f"Site check OK: {site_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
