#!/usr/bin/env python3
"""Unit tests for pinned artifact fetching helpers."""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import site_artifacts  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO_ROOT / "config" / "releases.json"


def make_tarball(path: pathlib.Path, files: dict[str, bytes]) -> None:
    with tarfile.open(path, "w:gz") as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))


class ConfigTests(unittest.TestCase):
    def test_checked_in_config_validates(self) -> None:
        config = site_artifacts.load_config(CONFIG_PATH)
        self.assertEqual(config["esp_web_tools"]["version"], "10.5.2")
        self.assertEqual(config["firmware"]["assets"]["binary"], "signet_one-0.1.0.bin")
        self.assertEqual(config["case"]["assets"]["web_bundle"], "signet-one-case-web.tar.gz")

    def test_rejects_bad_sha256(self) -> None:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        config["esp_web_tools"]["sha256"] = "not-a-checksum"
        with self.assertRaises(site_artifacts.ArtifactError):
            site_artifacts.validate_config(config)

    def test_requires_https_esp_web_tools_url(self) -> None:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        config["esp_web_tools"]["url"] = "http://example.invalid/pkg.tgz"
        with self.assertRaises(site_artifacts.ArtifactError):
            site_artifacts.validate_config(config)


class LocalArtifactTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_install_case_renders_maps_names(self) -> None:
        renders = self.root / "renders"
        assets = self.root / "assets"
        for source in site_artifacts.RENDER_MAP:
            path = renders / source
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source.encode("utf-8"))
        site_artifacts.install_case_renders(renders, assets)
        self.assertEqual((assets / "hero.webp").read_bytes(), b"hero.webp")
        self.assertEqual((assets / "part-front-shell.webp").read_bytes(), b"part_front_shell.webp")
        self.assertEqual((assets / "turntable.webm").read_bytes(), b"loops/turntable.webm")

    def test_install_case_renders_reports_missing(self) -> None:
        renders = self.root / "renders"
        renders.mkdir()
        with self.assertRaises(site_artifacts.ArtifactError) as ctx:
            site_artifacts.install_case_renders(renders, self.root / "assets")
        self.assertIn("hero.webp", str(ctx.exception))

    def test_install_case_bundle_accepts_nested_layout(self) -> None:
        files = {f"renders/web/{source}": source.encode("utf-8")
                 for source in site_artifacts.RENDER_MAP}
        bundle = self.root / "bundle.tar.gz"
        make_tarball(bundle, files)
        assets = self.root / "assets"
        site_artifacts.install_case_bundle(bundle, assets)
        self.assertEqual((assets / "exploded-poster.webp").read_bytes(), b"loops/exploded_poster.webp")
        self.assertEqual((assets / "rear-34.webp").read_bytes(), b"rear_34.webp")

    def test_install_case_bundle_reports_missing(self) -> None:
        bundle = self.root / "bundle.tar.gz"
        make_tarball(bundle, {"renders/web/hero.webp": b"hero"})
        with self.assertRaises(site_artifacts.ArtifactError) as ctx:
            site_artifacts.install_case_bundle(bundle, self.root / "assets")
        self.assertIn("part_front_shell.webp", str(ctx.exception))

    def test_esp_web_tools_tarball_install_and_check(self) -> None:
        files = {
            "package/package.json": json.dumps({"name": "esp-web-tools", "version": "10.5.2"}).encode(),
            "package/LICENSE": b"Apache-2.0",
            "package/dist/web/install-button.js": b"export const ok = true;\n",
            "package/dist/index.js": b"export * from './web/install-button.js';\n",
        }
        tarball = self.root / "esp-web-tools-10.5.2.tgz"
        make_tarball(tarball, files)
        sha = hashlib.sha256(tarball.read_bytes()).hexdigest()
        config = site_artifacts.load_config(CONFIG_PATH)
        config["esp_web_tools"]["sha256"] = sha
        vendor = self.root / "vendor" / "esp-web-tools"
        site_artifacts.install_esp_web_tools(config, vendor, tarball=tarball)
        site_artifacts.check_esp_web_tools(config, vendor)
        self.assertTrue((vendor / "dist" / "web" / "install-button.js").is_file())
        self.assertTrue((vendor / "LICENSE").is_file())

    def test_esp_web_tools_rejects_bad_checksum(self) -> None:
        tarball = self.root / "bad.tgz"
        make_tarball(tarball, {"package/package.json": b"{}"})
        config = site_artifacts.load_config(CONFIG_PATH)
        with self.assertRaises(site_artifacts.ArtifactError):
            site_artifacts.install_esp_web_tools(config, self.root / "vendor", tarball=tarball)

    def test_offline_without_cache_fails_clearly(self) -> None:
        config = site_artifacts.load_config(CONFIG_PATH)
        with self.assertRaises(site_artifacts.ArtifactError) as ctx:
            site_artifacts.install_esp_web_tools(
                config, self.root / "vendor", cache_dir=self.root / "cache", offline=True)
        self.assertIn("offline", str(ctx.exception).lower())


if __name__ == "__main__":
    unittest.main()
