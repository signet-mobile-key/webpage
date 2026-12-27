#!/usr/bin/env python3
"""Unit tests for pinned artifact fetching, validation and release contracts."""
from __future__ import annotations

import hashlib
import io
import json
import os
import pathlib
import sys
import tarfile
import tempfile
import unittest
import urllib.request
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import site_artifacts  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO_ROOT / "config" / "releases.json"

EXPECTED_RENDERS = (
    "hero.webp",
    "part_front_shell.webp",
    "part_back_cover_interior.webp",
    "closeup_display.webp",
    "closeup_usb.webp",
    "closeup_battery.webp",
    "part_esp32.webp",
    "part_screws.webp",
    "rear_34.webp",
    "loops/turntable.webm",
    "loops/turntable.mp4",
    "loops/turntable_poster.webp",
    "loops/exploded.webm",
    "loops/exploded.mp4",
    "loops/exploded_poster.webp",
)


def make_tarball(path: pathlib.Path, files: dict[str, bytes]) -> None:
    with tarfile.open(path, "w:gz") as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))


def case_manifest(archive_name: str = "signet-one-case-web.tar.gz",
                  paths: tuple[str, ...] | list[str] = EXPECTED_RENDERS) -> dict:
    return {
        "schemaVersion": 1,
        "component": "case",
        "archive": {"file": archive_name},
        "files": [{"path": path, "size": 1} for path in paths],
    }


def authorization_values(request: urllib.request.Request) -> list[str]:
    items = list(request.headers.items()) + list(request.unredirected_hdrs.items())
    return [value for key, value in items if key.lower() == "authorization"]


class ConfigTests(unittest.TestCase):
    def test_checked_in_config_matches_release_contract(self) -> None:
        config = site_artifacts.load_config(CONFIG_PATH)
        self.assertEqual(tuple(site_artifacts.RENDER_MAP), EXPECTED_RENDERS)
        self.assertEqual(len(site_artifacts.RENDER_MAP), 15)
        self.assertEqual(site_artifacts.RENDER_MAP["part_front_shell.webp"],
                         "part-front-shell.webp")
        self.assertEqual(site_artifacts.RENDER_MAP["loops/exploded_poster.webp"],
                         "exploded-poster.webp")
        self.assertEqual(config["site"]["firmware_version"], "0.1.0")
        self.assertEqual(config["firmware"], {
            "repository": "signet-mobile-key/firmware",
            "release": "v0.1.0",
            "assets": {"manifest": "manifest.json", "binary": "signet_one-0.1.0.bin"},
        })
        self.assertEqual(config["case"], {
            "repository": "signet-mobile-key/case",
            "release": "v0.1.0",
            "assets": {
                "web_bundle": "signet-one-case-web.tar.gz",
                "web_manifest": "web-manifest.json",
            },
        })
        self.assertEqual(config["esp_web_tools"]["version"], "10.5.2")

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

    def test_rejects_release_contract_mismatches(self) -> None:
        mutations = [
            (("firmware", "release"), "v9.9.9", "firmware.release"),
            (("firmware", "assets", "manifest"), "other.json", "firmware.assets.manifest"),
            (("firmware", "assets", "binary"), "signet_one-9.9.9.bin", "firmware.assets.binary"),
            (("case", "assets", "web_bundle"), "case-web.tar.gz", "case.assets.web_bundle"),
            (("case", "assets", "web_manifest"), "manifest.json", "case.assets.web_manifest"),
        ]
        for path, value, expected_error in mutations:
            with self.subTest(path=path):
                config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                target = config
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                    site_artifacts.validate_config(config)
                self.assertIn(expected_error, str(ctx.exception))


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

    def test_install_case_bundle_accepts_archive_root_layout(self) -> None:
        files = {source: source.encode("utf-8") for source in EXPECTED_RENDERS}
        bundle = self.root / "bundle.tar.gz"
        make_tarball(bundle, files)
        assets = self.root / "assets"
        site_artifacts.install_case_bundle(bundle, assets)
        self.assertEqual((assets / "exploded-poster.webp").read_bytes(), b"loops/exploded_poster.webp")
        self.assertEqual((assets / "rear-34.webp").read_bytes(), b"rear_34.webp")
        self.assertEqual(set(path.name for path in assets.iterdir()),
                         set(site_artifacts.RENDER_MAP.values()))

    def test_install_case_bundle_rejects_nested_layout(self) -> None:
        files = {f"renders/web/{source}": source.encode("utf-8")
                 for source in EXPECTED_RENDERS}
        bundle = self.root / "bundle.tar.gz"
        make_tarball(bundle, files)
        with self.assertRaises(site_artifacts.ArtifactError) as ctx:
            site_artifacts.install_case_bundle(bundle, self.root / "assets")
        self.assertIn("missing required renders at archive root", str(ctx.exception))
        self.assertIn("hero.webp", str(ctx.exception))

    def test_install_case_bundle_reports_missing(self) -> None:
        bundle = self.root / "bundle.tar.gz"
        make_tarball(bundle, {"hero.webp": b"hero"})
        with self.assertRaises(site_artifacts.ArtifactError) as ctx:
            site_artifacts.install_case_bundle(bundle, self.root / "assets")
        self.assertIn("part_front_shell.webp", str(ctx.exception))

    def test_case_manifest_requires_exact_paths_and_archive_name(self) -> None:
        site_artifacts.validate_case_web_manifest(
            case_manifest(), expected_archive="signet-one-case-web.tar.gz")
        mismatched = case_manifest(paths=[path if path != "hero.webp" else "renamed.webp"
                                          for path in EXPECTED_RENDERS])
        with self.assertRaises(site_artifacts.ArtifactError) as ctx:
            site_artifacts.validate_case_web_manifest(mismatched)
        self.assertIn("missing required render paths: hero.webp", str(ctx.exception))
        with self.assertRaises(site_artifacts.ArtifactError) as ctx:
            site_artifacts.validate_case_web_manifest(
                case_manifest("other-case-web.tar.gz"),
                expected_archive="signet-one-case-web.tar.gz")
        self.assertIn("archive.file must be", str(ctx.exception))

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


class RedirectHardeningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.handler = site_artifacts._HttpsOnlyRedirectHandler()
        self.request = urllib.request.Request(
            "https://api.github.com/repos/signet-mobile-key/firmware/releases/tags/v0.1.0",
            headers={"Authorization": "Bearer secret-token"},
        )

    def test_same_host_redirect_keeps_authorization(self) -> None:
        redirected = self.handler.redirect_request(
            self.request, None, 302, "Found", {},
            "https://api.github.com/repos/signet-mobile-key/firmware/assets/1",
        )
        self.assertEqual(authorization_values(redirected), ["Bearer secret-token"])

    def test_cross_host_redirect_strips_authorization(self) -> None:
        redirected = self.handler.redirect_request(
            self.request, None, 302, "Found", {},
            "https://objects.githubusercontent.com/signed-download",
        )
        self.assertEqual(authorization_values(redirected), [])
        self.assertEqual(redirected.full_url, "https://objects.githubusercontent.com/signed-download")

    def test_non_https_redirect_is_rejected(self) -> None:
        for target in ("http://objects.githubusercontent.com/file",
                       "ftp://objects.githubusercontent.com/file"):
            with self.subTest(target=target):
                with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                    self.handler.redirect_request(
                        self.request, None, 302, "Found", {}, target)
                self.assertIn("non-HTTPS redirect", str(ctx.exception))

    def test_download_rejects_non_https_initial_url(self) -> None:
        with self.assertRaises(site_artifacts.ArtifactError) as ctx:
            site_artifacts._download("http://example.invalid/file", pathlib.Path("unused"))
        self.assertIn("non-HTTPS download URL", str(ctx.exception))


class FetchReleaseAssetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.dest = self.root / "asset.bin"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_requires_token(self) -> None:
        with self.assertRaises(site_artifacts.ArtifactError) as ctx:
            site_artifacts.fetch_release_asset(
                "signet-mobile-key/firmware", "v0.1.0", "manifest.json", self.dest, "")
        self.assertIn("requires a token", str(ctx.exception))

    def test_success_uses_expected_api_and_download_headers(self) -> None:
        release_data = {"assets": [{
            "name": "signet_one-0.1.0.bin",
            "url": "https://api.github.com/repos/signet-mobile-key/firmware/assets/42",
        }]}

        def fake_download(url: str, dest: pathlib.Path, headers: dict[str, str] | None = None) -> None:
            dest.write_bytes(b"firmware-bytes")

        with mock.patch.object(site_artifacts, "_get_json", return_value=release_data) as get_json, \
             mock.patch.object(site_artifacts, "_download", side_effect=fake_download) as download:
            site_artifacts.fetch_release_asset(
                "signet-mobile-key/firmware", "v0.1.0",
                "signet_one-0.1.0.bin", self.dest, "secret-token")

        self.assertEqual(self.dest.read_bytes(), b"firmware-bytes")
        self.assertEqual(
            get_json.call_args.args[0],
            "https://api.github.com/repos/signet-mobile-key/firmware/releases/tags/v0.1.0",
        )
        api_headers = get_json.call_args.args[1]
        self.assertEqual(api_headers["Authorization"], "Bearer secret-token")
        self.assertEqual(api_headers["Accept"], "application/vnd.github+json")
        self.assertEqual(
            download.call_args.args[0],
            "https://api.github.com/repos/signet-mobile-key/firmware/assets/42",
        )
        download_headers = download.call_args.kwargs["headers"]
        self.assertEqual(download_headers["Authorization"], "Bearer secret-token")
        self.assertEqual(download_headers["Accept"], "application/octet-stream")

    def test_api_error_is_wrapped(self) -> None:
        with mock.patch.object(site_artifacts, "_get_json",
                               side_effect=site_artifacts.ArtifactError("request failed with HTTP 404")):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_release_asset(
                    "signet-mobile-key/firmware", "v0.1.0", "manifest.json",
                    self.dest, "secret-token")
        message = str(ctx.exception)
        self.assertIn("could not read release signet-mobile-key/firmware@v0.1.0", message)
        self.assertIn("HTTP 404", message)
        self.assertNotIn("secret-token", message)

    def test_missing_asset_lists_available_names(self) -> None:
        release_data = {"assets": [{"name": "manifest.json"}]}
        with mock.patch.object(site_artifacts, "_get_json", return_value=release_data):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_release_asset(
                    "signet-mobile-key/firmware", "v0.1.0", "signet_one-0.1.0.bin",
                    self.dest, "secret-token")
        message = str(ctx.exception)
        self.assertIn("has no asset 'signet_one-0.1.0.bin'", message)
        self.assertIn("available: manifest.json", message)
        self.assertNotIn("secret-token", message)

    def test_release_without_asset_list_is_rejected(self) -> None:
        with mock.patch.object(site_artifacts, "_get_json", return_value={"tag_name": "v0.1.0"}):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_release_asset(
                    "signet-mobile-key/case", "v0.1.0", "web-manifest.json",
                    self.dest, "secret-token")
        self.assertIn("has no asset list", str(ctx.exception))

    def test_non_https_download_url_is_rejected(self) -> None:
        release_data = {"assets": [{
            "name": "manifest.json",
            "url": "http://api.github.com/repos/signet-mobile-key/firmware/assets/1",
        }]}
        with mock.patch.object(site_artifacts, "_get_json", return_value=release_data):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_release_asset(
                    "signet-mobile-key/firmware", "v0.1.0", "manifest.json",
                    self.dest, "secret-token")
        self.assertIn("no https download URL", str(ctx.exception))

    def test_non_https_api_base_is_rejected(self) -> None:
        with self.assertRaises(site_artifacts.ArtifactError) as ctx:
            site_artifacts.fetch_release_asset(
                "signet-mobile-key/firmware", "v0.1.0", "manifest.json",
                self.dest, "secret-token", api_base="http://api.github.com")
        self.assertIn("refusing non-HTTPS URL", str(ctx.exception))

    def test_empty_download_is_rejected(self) -> None:
        release_data = {"assets": [{
            "name": "manifest.json",
            "url": "https://api.github.com/repos/signet-mobile-key/firmware/assets/1",
        }]}

        def fake_download(url: str, dest: pathlib.Path, headers: dict[str, str] | None = None) -> None:
            dest.write_bytes(b"")

        with mock.patch.object(site_artifacts, "_get_json", return_value=release_data), \
             mock.patch.object(site_artifacts, "_download", side_effect=fake_download) as download:
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_release_asset(
                    "signet-mobile-key/firmware", "v0.1.0", "manifest.json",
                    self.dest, "secret-token")
        self.assertIn("downloaded release asset is empty", str(ctx.exception))
        self.assertEqual(download.call_count, 1)


class MockedReleaseFetchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.config = site_artifacts.load_config(CONFIG_PATH)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _firmware_manifest(self, version: str = "0.1.0",
                           binary: str = "signet_one-0.1.0.bin") -> dict:
        return {
            "name": "Signet One",
            "version": version,
            "builds": [{
                "chipFamily": "ESP32-S3",
                "parts": [{"path": binary, "offset": 0}],
            }],
        }

    def test_fetch_firmware_success_uses_pinned_assets(self) -> None:
        calls: list[tuple[str, str, str]] = []
        manifest = self._firmware_manifest()

        def fake_fetch(repo: str, release: str, asset_name: str, dest: pathlib.Path,
                       token: str, api_base: str = "https://api.github.com") -> None:
            calls.append((repo, release, asset_name))
            if asset_name == "manifest.json":
                dest.write_text(json.dumps(manifest), encoding="utf-8")
            elif asset_name == "signet_one-0.1.0.bin":
                dest.write_bytes(b"firmware")
            else:
                self.fail(f"unexpected asset {asset_name}")

        out = self.root / "firmware"
        with mock.patch.dict(os.environ, {"SIGNET_RELEASE_TOKEN": "test-token"}), \
             mock.patch.object(site_artifacts, "fetch_release_asset", side_effect=fake_fetch):
            site_artifacts.fetch_firmware(self.config, out)

        self.assertEqual(calls, [
            ("signet-mobile-key/firmware", "v0.1.0", "manifest.json"),
            ("signet-mobile-key/firmware", "v0.1.0", "signet_one-0.1.0.bin"),
        ])
        self.assertTrue((out / "manifest.json").is_file())
        self.assertEqual((out / "signet_one-0.1.0.bin").read_bytes(), b"firmware")

    def test_fetch_firmware_requires_token(self) -> None:
        with mock.patch.dict(os.environ, {"SIGNET_RELEASE_TOKEN": ""}):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_firmware(self.config, self.root / "firmware")
        self.assertIn("SIGNET_RELEASE_TOKEN is not set", str(ctx.exception))

    def test_fetch_firmware_rejects_wrong_manifest_version(self) -> None:
        manifest = self._firmware_manifest(version="9.9.9")

        def fake_fetch(repo: str, release: str, asset_name: str, dest: pathlib.Path,
                       token: str, api_base: str = "https://api.github.com") -> None:
            if asset_name.endswith(".json"):
                dest.write_text(json.dumps(manifest), encoding="utf-8")
            else:
                dest.write_bytes(b"firmware")

        with mock.patch.dict(os.environ, {"SIGNET_RELEASE_TOKEN": "test-token"}), \
             mock.patch.object(site_artifacts, "fetch_release_asset", side_effect=fake_fetch):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_firmware(self.config, self.root / "firmware")
        self.assertIn("does not match pinned '0.1.0'", str(ctx.exception))

    def test_fetch_firmware_rejects_manifest_without_pinned_binary(self) -> None:
        manifest = self._firmware_manifest(binary="other.bin")

        def fake_fetch(repo: str, release: str, asset_name: str, dest: pathlib.Path,
                       token: str, api_base: str = "https://api.github.com") -> None:
            if asset_name.endswith(".json"):
                dest.write_text(json.dumps(manifest), encoding="utf-8")
            else:
                dest.write_bytes(b"firmware")

        with mock.patch.dict(os.environ, {"SIGNET_RELEASE_TOKEN": "test-token"}), \
             mock.patch.object(site_artifacts, "fetch_release_asset", side_effect=fake_fetch):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_firmware(self.config, self.root / "firmware")
        self.assertIn("does not reference pinned binary 'signet_one-0.1.0.bin'",
                      str(ctx.exception))

    def test_fetch_firmware_rejects_invalid_manifest_json(self) -> None:
        def fake_fetch(repo: str, release: str, asset_name: str, dest: pathlib.Path,
                       token: str, api_base: str = "https://api.github.com") -> None:
            if asset_name.endswith(".json"):
                dest.write_text("{not-json", encoding="utf-8")
            else:
                dest.write_bytes(b"firmware")

        with mock.patch.dict(os.environ, {"SIGNET_RELEASE_TOKEN": "test-token"}), \
             mock.patch.object(site_artifacts, "fetch_release_asset", side_effect=fake_fetch):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_firmware(self.config, self.root / "firmware")
        self.assertIn("not valid JSON", str(ctx.exception))

    def test_fetch_case_success_uses_pinned_assets_and_manifest_contract(self) -> None:
        calls: list[tuple[str, str, str]] = []

        def fake_fetch(repo: str, release: str, asset_name: str, dest: pathlib.Path,
                       token: str, api_base: str = "https://api.github.com") -> None:
            calls.append((repo, release, asset_name))
            if asset_name == "signet-one-case-web.tar.gz":
                make_tarball(dest, {source: ("payload:" + source).encode("utf-8")
                                    for source in EXPECTED_RENDERS})
            elif asset_name == "web-manifest.json":
                dest.write_text(json.dumps(case_manifest()), encoding="utf-8")
            else:
                self.fail(f"unexpected asset {asset_name}")

        out = self.root / "site"
        with mock.patch.dict(os.environ, {"SIGNET_RELEASE_TOKEN": "test-token"}), \
             mock.patch.object(site_artifacts, "fetch_release_asset", side_effect=fake_fetch):
            site_artifacts.fetch_case(self.config, out)

        self.assertEqual(calls, [
            ("signet-mobile-key/case", "v0.1.0", "signet-one-case-web.tar.gz"),
            ("signet-mobile-key/case", "v0.1.0", "web-manifest.json"),
        ])
        for source, dest_name in site_artifacts.RENDER_MAP.items():
            self.assertEqual((out / "assets" / dest_name).read_bytes(),
                             ("payload:" + source).encode("utf-8"))
        self.assertTrue((out / "web-manifest.json").is_file())

    def test_fetch_case_requires_token(self) -> None:
        with mock.patch.dict(os.environ, {"SIGNET_RELEASE_TOKEN": ""}):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_case(self.config, self.root / "site")
        self.assertIn("SIGNET_RELEASE_TOKEN is not set", str(ctx.exception))

    def test_fetch_case_rejects_manifest_missing_required_path(self) -> None:
        manifest = case_manifest(paths=EXPECTED_RENDERS[:-1])

        def fake_fetch(repo: str, release: str, asset_name: str, dest: pathlib.Path,
                       token: str, api_base: str = "https://api.github.com") -> None:
            if asset_name.endswith(".tar.gz"):
                make_tarball(dest, {source: b"x" for source in EXPECTED_RENDERS})
            else:
                dest.write_text(json.dumps(manifest), encoding="utf-8")

        out = self.root / "site"
        with mock.patch.dict(os.environ, {"SIGNET_RELEASE_TOKEN": "test-token"}), \
             mock.patch.object(site_artifacts, "fetch_release_asset", side_effect=fake_fetch):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_case(self.config, out)
        self.assertIn("missing required render paths: loops/exploded_poster.webp",
                      str(ctx.exception))
        self.assertFalse((out / "assets").exists())

    def test_fetch_case_rejects_manifest_archive_name_mismatch(self) -> None:
        manifest = case_manifest(archive_name="wrong-case-web.tar.gz")

        def fake_fetch(repo: str, release: str, asset_name: str, dest: pathlib.Path,
                       token: str, api_base: str = "https://api.github.com") -> None:
            if asset_name.endswith(".tar.gz"):
                make_tarball(dest, {source: b"x" for source in EXPECTED_RENDERS})
            else:
                dest.write_text(json.dumps(manifest), encoding="utf-8")

        with mock.patch.dict(os.environ, {"SIGNET_RELEASE_TOKEN": "test-token"}), \
             mock.patch.object(site_artifacts, "fetch_release_asset", side_effect=fake_fetch):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_case(self.config, self.root / "site")
        self.assertIn("archive.file must be 'signet-one-case-web.tar.gz'", str(ctx.exception))

    def test_fetch_case_rejects_bundle_layout_mismatch(self) -> None:
        def fake_fetch(repo: str, release: str, asset_name: str, dest: pathlib.Path,
                       token: str, api_base: str = "https://api.github.com") -> None:
            if asset_name.endswith(".tar.gz"):
                make_tarball(dest, {f"renders/web/{source}": b"x"
                                    for source in EXPECTED_RENDERS})
            else:
                dest.write_text(json.dumps(case_manifest()), encoding="utf-8")

        with mock.patch.dict(os.environ, {"SIGNET_RELEASE_TOKEN": "test-token"}), \
             mock.patch.object(site_artifacts, "fetch_release_asset", side_effect=fake_fetch):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_case(self.config, self.root / "site")
        self.assertIn("missing required renders at archive root", str(ctx.exception))

    def test_fetch_case_rejects_invalid_manifest_json(self) -> None:
        def fake_fetch(repo: str, release: str, asset_name: str, dest: pathlib.Path,
                       token: str, api_base: str = "https://api.github.com") -> None:
            if asset_name.endswith(".tar.gz"):
                make_tarball(dest, {source: b"x" for source in EXPECTED_RENDERS})
            else:
                dest.write_text("not json", encoding="utf-8")

        with mock.patch.dict(os.environ, {"SIGNET_RELEASE_TOKEN": "test-token"}), \
             mock.patch.object(site_artifacts, "fetch_release_asset", side_effect=fake_fetch):
            with self.assertRaises(site_artifacts.ArtifactError) as ctx:
                site_artifacts.fetch_case(self.config, self.root / "site")
        self.assertIn("not valid JSON", str(ctx.exception))


class RenderIndexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_render_index_replaces_values_from_config(self) -> None:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        config["site"]["firmware_version"] = "9.8.7"
        config["firmware"]["release"] = "v9.8.7"
        config["firmware"]["assets"]["binary"] = "signet_one-9.8.7.bin"
        template = self.root / "index.html"
        template.write_text("<p>v{{FIRMWARE_VERSION}}</p><code>{{FIRMWARE_BINARY}}</code>",
                            encoding="utf-8")
        dest = self.root / "_site" / "index.html"
        site_artifacts.render_index(config, template, dest)
        rendered = dest.read_text(encoding="utf-8")
        self.assertIn("v9.8.7", rendered)
        self.assertIn("signet_one-9.8.7.bin", rendered)
        self.assertNotIn("{{FIRMWARE_", rendered)

    def test_render_index_requires_placeholders(self) -> None:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        template = self.root / "index.html"
        template.write_text("<p>v{{FIRMWARE_VERSION}}</p>", encoding="utf-8")
        with self.assertRaises(site_artifacts.ArtifactError) as ctx:
            site_artifacts.render_index(config, template, self.root / "_site" / "index.html")
        self.assertIn("missing placeholder {{FIRMWARE_BINARY}}", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
