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

VERSION = "0.1.0"
BIN_NAME = "signet_one-0.1.0.bin"


def make_fixture(root: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    repo = root
    site = repo / "site"
    (site / "assets").mkdir(parents=True)
    (site / "firmware").mkdir(parents=True)
    (site / "vendor" / "esp-web-tools" / "dist" / "web").mkdir(parents=True)
    (site / "assets" / "hero.png").write_bytes(b"img")
    (site / "styles.css").write_text("body { color: white; }\n", encoding="utf-8")
    (site / "firmware" / BIN_NAME).write_bytes(b"\x00" * (512 * 1024 + 1))
    manifest = {
        "name": "Signet One",
        "version": VERSION,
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
<section id="build"><h2>Hardware build</h2><img src="assets/hero.png" alt="hero"><p>Signet One — your key, on the move. Bill of materials and printing and assembly steps.</p></section>
<section id="wiring"><h2>Wiring</h2></section>
<section id="firmware"><h2>Firmware</h2><p>First-time setup. Tailscale and Headscale dual-stack and IPv6-only. Never hold BOOT at power-up. NVS encryption, revocable key. Not tested on hardware.</p></section>
<section id="agent"><h2>SSH agent</h2><p>The SSH-agent bridge is self-contained with no system VPN. SSH_AUTH_SOCK and askpass use verified TLS.</p></section>
<section id="flash"><h2>Flash</h2><esp-web-install-button manifest="firmware/manifest.json"></esp-web-install-button><p>v0.1.0</p></section>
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
        (self.site / "assets" / "hero.png").unlink()
        self.assert_fails("missing asset: assets/hero.png")

    def test_wrong_manifest_name(self) -> None:
        edit_manifest(self.site, name="OTHER ONE")
        self.assert_fails("manifest name must be Signet One")

    def test_wrong_manifest_version(self) -> None:
        edit_manifest(self.site, version="9.9.9")
        self.assert_fails("manifest version must be 0.1.0")

    def test_wrong_binary_name(self) -> None:
        edit_manifest(self.site, builds=[{
            "chipFamily": "ESP32-S3", "parts": [{"path": "other_one-0.1.0.bin", "offset": 0}]}])
        self.assert_fails("manifest part path must be signet_one-0.1.0.bin")

    def test_version_not_shown_on_page(self) -> None:
        html = (self.site / "index.html").read_text(encoding="utf-8")
        html = html.replace("v0.1.0", "v9.9.9")
        (self.site / "index.html").write_text(html, encoding="utf-8")
        self.assert_fails("page does not show firmware version")

    def test_nonexistent_anchor(self) -> None:
        html = (self.site / "index.html").read_text(encoding="utf-8")
        html = html.replace('href="#status"', 'href="#status-missing"')
        (self.site / "index.html").write_text(html, encoding="utf-8")
        self.assert_fails("no matching id")

    def test_external_asset(self) -> None:
        html = (self.site / "index.html").read_text(encoding="utf-8")
        html = html.replace('src="assets/hero.png"', 'src="https://cdn.example.com/hero.png"')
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


if __name__ == "__main__":
    unittest.main()
