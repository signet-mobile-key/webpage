#!/usr/bin/env python3
"""Unit tests for the static site checker."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_site  # noqa: E402
import site_artifacts  # noqa: E402

VERSION = "0.3.2"
BIN_NAME = "signet_one-0.3.2.bin"
OTA_NAME = "signet_one-0.3.2-ota.bin"


def make_config(version: str = VERSION, binary: str | None = None) -> dict:
    return {
        "schema": 1,
        "site": {"firmware_version": version},
        "firmware": {
            "repository": "signet-mobile-key/firmware",
            "release": f"v{version}",
            "assets": {
                "manifest": "manifest.json",
                "binary": binary or f"signet_one-{version}.bin",
                "ota": f"signet_one-{version}-ota.bin",
            },
        },
        "case": {
            "repository": "signet-mobile-key/case",
            "release": "v0.1.2",
            "assets": {
                "web_bundle": "signet-one-case-web.tar.gz",
                "web_manifest": "web-manifest.json",
            },
        },
        "esp_web_tools": {
            "version": "10.5.2",
            "url": "https://registry.npmjs.org/esp-web-tools/-/esp-web-tools-10.5.2.tgz",
            "sha256": "35681b4f1910a95f51a592ad9701f059ff60d2902ad94df9e1ad7ee59ab6b7ca",
        },
    }


def write_config(repo: pathlib.Path, version: str = VERSION, binary: str | None = None) -> None:
    config_path = repo / "config" / "releases.json"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(make_config(version, binary)), encoding="utf-8")


def make_fixture(root: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    repo = root
    site = repo / "site"
    (site / "assets").mkdir(parents=True)
    (site / "firmware").mkdir(parents=True)
    (site / "vendor" / "esp-web-tools" / "dist" / "web").mkdir(parents=True)
    write_config(repo)
    for dest_name in site_artifacts.RENDER_MAP.values():
        (site / "assets" / dest_name).write_bytes(b"img")
    (site / "styles.css").write_text("body { color: white; }\n", encoding="utf-8")
    (site / "firmware" / BIN_NAME).write_bytes(b"\x00" * (512 * 1024 + 1))
    (site / "firmware" / OTA_NAME).write_bytes(b"\xe9" * 1024)
    manifest = {
        "name": "Signet One",
        "version": VERSION,
        "ota": OTA_NAME,
        "builds": [{
            "chipFamily": "ESP32-S3",
            "parts": [{"path": BIN_NAME, "offset": 0}],
        }],
    }
    (site / "firmware" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (site / "vendor" / "esp-web-tools" / "dist" / "web" / "install-button.js").write_text(
        'import { connect } from "./connect.js";\n', encoding="utf-8")
    (site / "vendor" / "esp-web-tools" / "dist" / "web" / "connect.js").write_text(
        "export const connect = () => {};\n", encoding="utf-8")
    html = """<!doctype html>
<html><head><link rel="stylesheet" href="styles.css"><script src="app.js" defer></script></head>
<body>
<nav><a href="#build">Build</a><a href="#wiring">Wiring</a><a href="#firmware">Firmware</a><a href="#agent">Agent</a><a href="#flash">Flash</a><a href="#status">Status</a></nav>
<main>
<section id="build"><h2>Hardware build</h2><img src="assets/hero.webp" alt="hero"><p>Signet One — ESP32-S3 hardware signer. Bill of materials and printing and assembly steps.</p></section>
<section id="wiring"><h2>Wiring</h2></section>
<section id="firmware"><h2>Firmware</h2><p>First-time setup. Tailscale and Headscale dual-stack and IPv6-only. Never hold BOOT at power-up. NVS encryption, revocable key. Not tested on hardware.</p></section>
<section id="agent"><h2>SSH agent</h2><p>The SSH-agent bridge is self-contained with no system VPN. SSH_AUTH_SOCK and askpass use verified TLS.</p></section>
<section id="flash"><h2>Flash</h2><esp-web-install-button manifest="firmware/manifest.json"></esp-web-install-button><p>v0.3.2</p><code>firmware/signet_one-0.3.2.bin</code></section>
<section id="status"><h2>Status</h2><p>Pending hardware tests.</p></section>
</main>
<script type="module" src="vendor/esp-web-tools/dist/web/install-button.js"></script>
<script src="app.js" defer></script>
</body></html>
"""
    (site / "index.html").write_text(html, encoding="utf-8")
    (site / "app.js").write_text("// local ui helpers\n", encoding="utf-8")
    return site, repo


def edit_manifest(site: pathlib.Path, **changes: object) -> None:
    path = site / "firmware" / "manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data.update(changes)
    path.write_text(json.dumps(data), encoding="utf-8")


class CheckSiteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.site, self.repo = make_fixture(self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def assert_fails(self, needle: str) -> None:
        errors = check_site.check_site(self.site, self.repo)
        self.assertTrue(errors, "expected site check to fail")
        self.assertTrue(any(needle.lower() in e.lower() for e in errors),
                        f"expected {needle!r} in {errors}")

    def test_fixture_passes(self) -> None:
        self.assertEqual(check_site.check_site(self.site, self.repo), [])

    def test_missing_manifest(self) -> None:
        (self.site / "firmware" / "manifest.json").unlink()
        self.assert_fails("missing firmware/manifest.json")

    def test_wrong_chip_family(self) -> None:
        edit_manifest(self.site, builds=[{
            "chipFamily": "ESP32", "parts": [{"path": BIN_NAME, "offset": 0}]}])
        self.assert_fails("chipFamily must be ESP32-S3")

    def test_nonzero_part_offset(self) -> None:
        edit_manifest(self.site, builds=[{
            "chipFamily": "ESP32-S3", "parts": [{"path": BIN_NAME, "offset": 0x10000}]}])
        self.assert_fails("offset must be 0")

    def test_missing_binary(self) -> None:
        (self.site / "firmware" / BIN_NAME).unlink()
        self.assert_fails("missing firmware binary")

    def test_missing_image(self) -> None:
        (self.site / "assets" / "hero.webp").unlink()
        self.assert_fails("missing asset: assets/hero.webp")

    def test_missing_required_render_asset(self) -> None:
        (self.site / "assets" / "exploded-poster.webp").unlink()
        self.assert_fails("missing required render asset: assets/exploded-poster.webp")

    def test_missing_release_config(self) -> None:
        (self.repo / "config" / "releases.json").unlink()
        self.assert_fails("missing release config")

    def test_wrong_manifest_name(self) -> None:
        edit_manifest(self.site, name="OTHER ONE")
        self.assert_fails("manifest name must be Signet One")

    def test_wrong_manifest_version(self) -> None:
        edit_manifest(self.site, version="9.9.9")
        self.assert_fails("manifest version must be 0.3.2")

    def test_wrong_binary_name(self) -> None:
        edit_manifest(self.site, builds=[{
            "chipFamily": "ESP32-S3", "parts": [{"path": "other_one-0.3.2.bin", "offset": 0}]}])
        self.assert_fails("manifest part path must be signet_one-0.3.2.bin")

    def test_missing_ota_image(self) -> None:
        (self.site / "firmware" / OTA_NAME).unlink()
        self.assert_fails("missing OTA firmware image: signet_one-0.3.2-ota.bin")

    def test_wrong_manifest_ota(self) -> None:
        edit_manifest(self.site, ota="other-ota.bin")
        self.assert_fails("manifest ota must be signet_one-0.3.2-ota.bin")

    def test_merged_flash_image_as_ota_is_rejected(self) -> None:
        (self.site / "firmware" / OTA_NAME).write_bytes(
            (self.site / "firmware" / BIN_NAME).read_bytes())
        self.assert_fails("app-only image, not the merged flash image")

    def test_oversized_ota_image_is_rejected(self) -> None:
        with (self.site / "firmware" / OTA_NAME).open("wb") as handle:
            handle.truncate(check_site.MAX_OTA_IMAGE_BYTES + 1)
        self.assert_fails("exceeds app slot maximum")

    def test_version_not_shown_on_page(self) -> None:
        html = (self.site / "index.html").read_text(encoding="utf-8")
        html = html.replace("v0.3.2", "v9.9.9")
        (self.site / "index.html").write_text(html, encoding="utf-8")
        self.assert_fails("page does not show firmware version")

    def test_nonexistent_anchor(self) -> None:
        html = (self.site / "index.html").read_text(encoding="utf-8")
        html = html.replace('href="#status"', 'href="#status-missing"')
        (self.site / "index.html").write_text(html, encoding="utf-8")
        self.assert_fails("no matching id")

    def test_external_asset(self) -> None:
        html = (self.site / "index.html").read_text(encoding="utf-8")
        html = html.replace('src="assets/hero.webp"', 'src="https://cdn.example.com/hero.webp"')
        (self.site / "index.html").write_text(html, encoding="utf-8")
        self.assert_fails("external asset not allowed")

    def test_missing_required_phrase(self) -> None:
        html = (self.site / "index.html").read_text(encoding="utf-8")
        html = html.replace("revocable", "temporary")
        (self.site / "index.html").write_text(html, encoding="utf-8")
        self.assert_fails("missing required content phrase")

    def test_small_binary(self) -> None:
        (self.site / "firmware" / BIN_NAME).write_bytes(b"\x00" * 100)
        self.assert_fails("too small")

    def test_forbidden_workspace_path(self) -> None:
        (self.site / "app.js").write_text('// /workspace/secret\n', encoding="utf-8")
        self.assert_fails("forbidden build/secret text")

    def test_firmware_values_driven_by_config(self) -> None:
        version = "0.3.0"
        binary = f"signet_one-{version}.bin"
        ota_name = f"signet_one-{version}-ota.bin"
        write_config(self.repo, version=version, binary=binary)
        (self.site / "firmware" / BIN_NAME).rename(self.site / "firmware" / binary)
        (self.site / "firmware" / OTA_NAME).rename(self.site / "firmware" / ota_name)
        edit_manifest(self.site, version=version, ota=ota_name, builds=[{
            "chipFamily": "ESP32-S3", "parts": [{"path": binary, "offset": 0}]}])
        html = (self.site / "index.html").read_text(encoding="utf-8")
        html = html.replace("v0.3.2", f"v{version}").replace(BIN_NAME, binary)
        (self.site / "index.html").write_text(html, encoding="utf-8")
        self.assertEqual(check_site.check_site(self.site, self.repo), [])

    def test_old_version_rejected_when_config_changes(self) -> None:
        write_config(self.repo, version="0.3.0")
        self.assert_fails("manifest version must be 0.3.0")

    def test_page_must_reference_configured_binary(self) -> None:
        html = (self.site / "index.html").read_text(encoding="utf-8")
        html = html.replace(BIN_NAME, "different.bin")
        (self.site / "index.html").write_text(html, encoding="utf-8")
        self.assert_fails("page does not show firmware binary")

    def test_web_manifest_missing_paths_rejected(self) -> None:
        (self.site / "web-manifest.json").write_text(
            json.dumps({"files": ["renders/web/hero.webp"]}), encoding="utf-8")
        self.assert_fails("case web-manifest.json missing required render paths")

    def test_valid_web_manifest_accepted(self) -> None:
        manifest = {
            "archive": {"file": "signet-one-case-web.tar.gz"},
            "files": [{"path": path} for path in site_artifacts.RENDER_MAP],
        }
        (self.site / "web-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(check_site.check_site(self.site, self.repo), [])

    def test_web_manifest_wrong_archive_name_rejected(self) -> None:
        manifest = {
            "archive": {"file": "wrong-case-web.tar.gz"},
            "files": [{"path": path} for path in site_artifacts.RENDER_MAP],
        }
        (self.site / "web-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.assert_fails("archive.file must be 'signet-one-case-web.tar.gz'")

    def test_invalid_release_config_rejected(self) -> None:
        config = make_config()
        config["case"]["assets"]["web_bundle"] = "wrong.tar.gz"
        (self.repo / "config" / "releases.json").write_text(json.dumps(config), encoding="utf-8")
        self.assert_fails("invalid release config")

    def test_index_template_has_no_hardcoded_version_or_binary(self) -> None:
        template = (pathlib.Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")
        self.assertIn("{{FIRMWARE_VERSION}}", template)
        self.assertIn("{{FIRMWARE_BINARY}}", template)
        self.assertNotIn(VERSION, template)
        self.assertNotIn("signet_one-", template)


if __name__ == "__main__":
    unittest.main()
