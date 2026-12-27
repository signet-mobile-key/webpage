#!/usr/bin/env python3
"""Fetch and verify pinned build-time artifacts for the Signet One site."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request

# Map case `renders/web` source names to the stable filenames used by the site.
RENDER_MAP = {
    "hero.webp": "hero.webp",
    "part_front_shell.webp": "part-front-shell.webp",
    "part_back_cover_interior.webp": "part-back-cover-interior.webp",
    "closeup_display.webp": "closeup-display.webp",
    "closeup_usb.webp": "closeup-usb.webp",
    "closeup_battery.webp": "closeup-battery.webp",
    "part_esp32.webp": "part-esp32.webp",
    "part_screws.webp": "part-screws.webp",
    "rear_34.webp": "rear-34.webp",
    "loops/turntable.webm": "turntable.webm",
    "loops/turntable.mp4": "turntable.mp4",
    "loops/turntable_poster.webp": "turntable-poster.webp",
    "loops/exploded.webm": "exploded.webm",
    "loops/exploded.mp4": "exploded.mp4",
    "loops/exploded_poster.webp": "exploded-poster.webp",
}

USER_AGENT = "signet-webpage-build"
MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024


class ArtifactError(RuntimeError):
    """Raised when a pinned artifact cannot be validated or fetched."""


class _HttpsOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Follow only HTTPS redirects and drop Authorization when the host changes."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        parsed = urllib.parse.urlsplit(target)
        if parsed.scheme.lower() != "https":
            raise ArtifactError(f"refusing non-HTTPS redirect to {target}")
        new_request = super().redirect_request(req, fp, code, msg, headers, target)
        if new_request is None:
            return None
        old = urllib.parse.urlsplit(req.full_url)
        old_origin = ((old.hostname or "").lower(), old.port or 443)
        new_origin = ((parsed.hostname or "").lower(), parsed.port or 443)
        if old_origin != new_origin:
            _remove_header_case_insensitive(new_request, "Authorization")
        return new_request


def _remove_header_case_insensitive(request: urllib.request.Request, name: str) -> None:
    lowered = name.lower()
    for header_map in (request.headers, request.unredirected_hdrs):
        for key in list(header_map):
            if key.lower() == lowered:
                del header_map[key]


_HTTPS_OPENER = urllib.request.build_opener(_HttpsOnlyRedirectHandler())


def _open_url(request: urllib.request.Request, timeout: float):
    return _HTTPS_OPENER.open(request, timeout=timeout)


def _get_json(url: str, headers: dict[str, str], timeout: float = 60) -> object:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() != "https":
        raise ArtifactError(f"refusing non-HTTPS URL: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers})
    try:
        with _open_url(request, timeout) as response:
            return json.load(response)
    except ArtifactError:
        raise
    except urllib.error.HTTPError as exc:
        raise ArtifactError(f"request failed with HTTP {exc.code} for {url}") from None
    except urllib.error.URLError as exc:
        raise ArtifactError(f"request failed for {url}: {exc.reason}") from None
    except json.JSONDecodeError as exc:
        raise ArtifactError(f"invalid JSON response from {url}: {exc}") from None


def load_config(path: pathlib.Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ArtifactError(f"could not read config {path}: {exc}") from None
    validate_config(data)
    return data


def validate_config(data: object) -> None:
    errors: list[str] = []
    if not isinstance(data, dict):
        raise ArtifactError("config root must be an object")
    if data.get("schema") != 1:
        errors.append("schema must be 1")

    firmware_version = ""
    site = data.get("site")
    if not isinstance(site, dict):
        errors.append("site section is missing")
    else:
        firmware_version = _require_str(site, "firmware_version", "site", errors)

    firmware = data.get("firmware")
    if not isinstance(firmware, dict):
        errors.append("firmware section is missing")
    else:
        _require_str(firmware, "repository", "firmware", errors)
        release = _require_str(firmware, "release", "firmware", errors)
        if firmware_version and release and release != f"v{firmware_version}":
            errors.append(
                f"firmware.release must be 'v{firmware_version}' for firmware_version {firmware_version!r}"
            )
        assets = firmware.get("assets")
        if not isinstance(assets, dict):
            errors.append("firmware.assets must be an object")
        else:
            manifest = _require_str(assets, "manifest", "firmware.assets", errors)
            if manifest and manifest != "manifest.json":
                errors.append("firmware.assets.manifest must be 'manifest.json'")
            binary = _require_str(assets, "binary", "firmware.assets", errors)
            if firmware_version and binary:
                expected_binary = f"signet_one-{firmware_version}.bin"
                if binary != expected_binary:
                    errors.append(
                        f"firmware.assets.binary must be {expected_binary!r} for firmware_version {firmware_version!r}"
                    )

    case = data.get("case")
    if not isinstance(case, dict):
        errors.append("case section is missing")
    else:
        _require_str(case, "repository", "case", errors)
        _require_str(case, "release", "case", errors)
        assets = case.get("assets")
        if not isinstance(assets, dict):
            errors.append("case.assets must be an object")
        else:
            web_bundle = _require_str(assets, "web_bundle", "case.assets", errors)
            if web_bundle and web_bundle != "signet-one-case-web.tar.gz":
                errors.append("case.assets.web_bundle must be 'signet-one-case-web.tar.gz'")
            web_manifest = _require_str(assets, "web_manifest", "case.assets", errors)
            if web_manifest and web_manifest != "web-manifest.json":
                errors.append("case.assets.web_manifest must be 'web-manifest.json'")

    ewt = data.get("esp_web_tools")
    if not isinstance(ewt, dict):
        errors.append("esp_web_tools section is missing")
    else:
        _require_str(ewt, "version", "esp_web_tools", errors)
        url = _require_str(ewt, "url", "esp_web_tools", errors)
        if url and not url.startswith("https://"):
            errors.append("esp_web_tools.url must use https")
        sha = _require_str(ewt, "sha256", "esp_web_tools", errors)
        if sha and not re.fullmatch(r"[0-9a-f]{64}", sha):
            errors.append("esp_web_tools.sha256 must be 64 lowercase hex characters")

    if errors:
        raise ArtifactError("; ".join(errors))


def _require_str(section: dict, key: str, prefix: str, errors: list[str]) -> str:
    value = section.get(key)
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{prefix}.{key} must be a non-empty string")
        return ""
    return value


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_sha256(path: pathlib.Path, expected: str) -> None:
    actual = sha256_file(path)
    if actual != expected:
        raise ArtifactError(f"checksum mismatch for {path.name}: expected {expected}, got {actual}")


def _download(url: str, dest: pathlib.Path, headers: dict[str, str] | None = None) -> None:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() != "https":
        raise ArtifactError(f"refusing non-HTTPS download URL: {url}")
    request_headers = {"User-Agent": USER_AGENT}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, headers=request_headers)
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        with _open_url(request, 120) as response, dest.open("wb") as out:
            total = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_DOWNLOAD_BYTES:
                    raise ArtifactError(f"download too large: {url}")
                out.write(chunk)
    except ArtifactError:
        dest.unlink(missing_ok=True)
        raise
    except urllib.error.HTTPError as exc:
        dest.unlink(missing_ok=True)
        raise ArtifactError(f"download failed with HTTP {exc.code} for {url}") from None
    except urllib.error.URLError as exc:
        dest.unlink(missing_ok=True)
        raise ArtifactError(f"download failed for {url}: {exc.reason}") from None


def _normalise_member(name: str) -> str:
    parts = [part for part in pathlib.PurePosixPath(name).parts if part not in ("", ".")]
    return "/".join(parts)


def validate_case_web_manifest(data: object, expected_archive: str | None = None) -> None:
    if not isinstance(data, dict):
        raise ArtifactError("case web-manifest.json root must be an object")
    files = data.get("files")
    if not isinstance(files, list) or not files:
        raise ArtifactError("case web-manifest.json must contain a non-empty files list")

    listed: set[str] = set()
    for entry in files:
        if isinstance(entry, dict):
            path = entry.get("path")
        else:
            path = entry
        if not isinstance(path, str) or not path.strip():
            raise ArtifactError("case web-manifest.json file entry is missing a path")
        listed.add(_normalise_member(path))

    missing = [source for source in RENDER_MAP if source not in listed]
    if missing:
        raise ArtifactError(
            "case web-manifest.json missing required render paths: " + ", ".join(missing)
        )

    if expected_archive is not None:
        archive = data.get("archive")
        archive_file = archive.get("file") if isinstance(archive, dict) else None
        if archive_file != expected_archive:
            raise ArtifactError(
                f"case web-manifest.json archive.file must be {expected_archive!r}, got {archive_file!r}"
            )


def install_case_bundle(bundle: pathlib.Path, assets_dir: pathlib.Path) -> None:
    assets_dir.mkdir(parents=True, exist_ok=True)
    try:
        archive = tarfile.open(bundle, "r:*")
    except (OSError, tarfile.TarError) as exc:
        raise ArtifactError(f"could not open case web bundle {bundle}: {exc}") from None
    with archive:
        members: dict[str, tarfile.TarInfo] = {}
        duplicates: set[str] = set()
        for member in archive.getmembers():
            if not member.isfile():
                continue
            name = _normalise_member(member.name)
            if name in members:
                duplicates.add(name)
            members[name] = member
        if duplicates:
            raise ArtifactError(
                "case web bundle has duplicate paths: " + ", ".join(sorted(duplicates))
            )
        missing = [source for source in RENDER_MAP if source not in members]
        if missing:
            raise ArtifactError(
                "case web bundle missing required renders at archive root: " + ", ".join(missing)
            )
        for source, dest_name in RENDER_MAP.items():
            member = members[source]
            extracted = archive.extractfile(member)
            if extracted is None:
                raise ArtifactError(f"could not read case web bundle member: {source}")
            dest = assets_dir / dest_name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with extracted, dest.open("wb") as out:
                shutil.copyfileobj(extracted, out)


def install_case_renders(renders_dir: pathlib.Path, assets_dir: pathlib.Path) -> None:
    missing: list[str] = []
    assets_dir.mkdir(parents=True, exist_ok=True)
    for source, dest_name in RENDER_MAP.items():
        src = renders_dir / source
        if not src.is_file():
            missing.append(source)
            continue
        dest = assets_dir / dest_name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    if missing:
        raise ArtifactError(f"case renders directory {renders_dir} missing: " + ", ".join(missing))


def _safe_relative(name: str) -> pathlib.PurePosixPath:
    path = pathlib.PurePosixPath(name)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise ArtifactError(f"unsafe archive member: {name}")
    return path


def install_esp_web_tools_package(package_dir: pathlib.Path, vendor_dir: pathlib.Path) -> None:
    package_dir = package_dir.resolve()
    vendor_dir = vendor_dir.resolve()
    if package_dir == vendor_dir:
        if not (vendor_dir / "dist" / "web" / "install-button.js").is_file():
            raise ArtifactError(f"missing dist/web/install-button.js in {vendor_dir}")
        return
    dist_src = package_dir / "dist"
    if not (dist_src / "web" / "install-button.js").is_file():
        raise ArtifactError(f"esp-web-tools package missing dist/web/install-button.js: {package_dir}")
    if vendor_dir.exists():
        shutil.rmtree(vendor_dir)
    vendor_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(dist_src, vendor_dir / "dist")
    for name in ("LICENSE", "package.json", "README.md"):
        source = package_dir / name
        if source.is_file():
            shutil.copy2(source, vendor_dir / name)


def install_esp_web_tools_tarball(tarball: pathlib.Path, version: str, sha256: str,
                                  vendor_dir: pathlib.Path) -> None:
    verify_sha256(tarball, sha256)
    vendor_dir = vendor_dir.resolve()
    if vendor_dir.exists():
        shutil.rmtree(vendor_dir)
    vendor_dir.mkdir(parents=True, exist_ok=True)
    try:
        archive = tarfile.open(tarball, "r:*")
    except (OSError, tarfile.TarError) as exc:
        raise ArtifactError(f"could not open esp-web-tools tarball {tarball}: {exc}") from None
    with archive:
        for member in archive.getmembers():
            name = _normalise_member(member.name)
            if not name.startswith("package/"):
                continue
            relative = _safe_relative(name[len("package/"):])
            if not relative.parts:
                continue
            if not (relative == pathlib.PurePosixPath("dist")
                    or relative.parts[0] == "dist"
                    or str(relative) in ("LICENSE", "package.json", "README.md")):
                continue
            target = vendor_dir.joinpath(*relative.parts)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if not member.isfile():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            extracted = archive.extractfile(member)
            if extracted is None:
                continue
            with extracted, target.open("wb") as out:
                shutil.copyfileobj(extracted, out)
    installed_package = vendor_dir / "package.json"
    if not (vendor_dir / "dist" / "web" / "install-button.js").is_file():
        raise ArtifactError("esp-web-tools tarball did not contain dist/web/install-button.js")
    if not installed_package.is_file():
        raise ArtifactError("esp-web-tools tarball did not contain package.json")
    try:
        installed_version = json.loads(installed_package.read_text(encoding="utf-8")).get("version")
    except json.JSONDecodeError as exc:
        raise ArtifactError(f"invalid installed package.json: {exc}") from None
    if installed_version != version:
        raise ArtifactError(f"esp-web-tools version mismatch: expected {version}, got {installed_version}")


def check_esp_web_tools(config: dict, vendor_dir: pathlib.Path) -> None:
    version = config["esp_web_tools"]["version"]
    entry = vendor_dir / "dist" / "web" / "install-button.js"
    package = vendor_dir / "package.json"
    if not entry.is_file() or not package.is_file():
        raise ArtifactError(f"esp-web-tools is not installed in {vendor_dir}")
    try:
        installed = json.loads(package.read_text(encoding="utf-8")).get("version")
    except json.JSONDecodeError as exc:
        raise ArtifactError(f"invalid {package}: {exc}") from None
    if installed != version:
        raise ArtifactError(f"esp-web-tools version mismatch: expected {version}, got {installed}")


def install_esp_web_tools(config: dict, vendor_dir: pathlib.Path, cache_dir: pathlib.Path | None = None,
                           tarball: pathlib.Path | None = None, local_dir: pathlib.Path | None = None,
                           offline: bool = False) -> None:
    ewt = config["esp_web_tools"]
    if local_dir is not None:
        install_esp_web_tools_package(local_dir, vendor_dir)
        check_esp_web_tools(config, vendor_dir)
        return
    if tarball is not None:
        install_esp_web_tools_tarball(tarball, ewt["version"], ewt["sha256"], vendor_dir)
        return
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        tarball = cache_dir / f"esp-web-tools-{ewt['version']}.tgz"
    if tarball is not None and tarball.is_file():
        install_esp_web_tools_tarball(tarball, ewt["version"], ewt["sha256"], vendor_dir)
        return
    if offline:
        raise ArtifactError(
            f"offline mode but pinned esp-web-tools {ewt['version']} is not cached"
            + (f" in {cache_dir}" if cache_dir else "")
            + "; set SIGNET_ESP_WEB_TOOLS_DIR or populate the cache"
        )
    if tarball is None:
        temp = tempfile.TemporaryDirectory(prefix="signet-ewt-")
        tarball = pathlib.Path(temp.name) / f"esp-web-tools-{ewt['version']}.tgz"
    else:
        temp = None
    try:
        _download(ewt["url"], tarball)
        install_esp_web_tools_tarball(tarball, ewt["version"], ewt["sha256"], vendor_dir)
    finally:
        if temp is not None:
            temp.cleanup()


def _require_token(token_env: str) -> str:
    token = os.environ.get(token_env, "").strip()
    if not token:
        raise ArtifactError(
            f"{token_env} is not set; CI mode needs a read-only token with contents access "
            "to the firmware and case repositories"
        )
    return token


def fetch_release_asset(repository: str, release: str, asset_name: str, dest: pathlib.Path,
                        token: str, api_base: str = "https://api.github.com") -> None:
    if not token:
        raise ArtifactError("release download requires a token")
    release_url = (
        f"{api_base}/repos/{repository}/releases/tags/"
        + urllib.parse.quote(release, safe="")
    )
    api_headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        release_data = _get_json(release_url, api_headers)
    except ArtifactError as exc:
        raise ArtifactError(
            f"could not read release {repository}@{release}: {exc}; "
            "check the pinned config, release existence and token access"
        ) from None
    assets = release_data.get("assets") if isinstance(release_data, dict) else None
    if not isinstance(assets, list):
        raise ArtifactError(f"release {repository}@{release} has no asset list")
    by_name = {asset.get("name"): asset for asset in assets if isinstance(asset, dict)}
    if asset_name not in by_name:
        available = ", ".join(sorted(str(name) for name in by_name if name)) or "(none)"
        raise ArtifactError(
            f"release {repository}@{release} has no asset {asset_name!r}; available: {available}"
        )
    asset = by_name[asset_name]
    download_url = asset.get("url") or asset.get("browser_download_url")
    if not isinstance(download_url, str) or not download_url.startswith("https://"):
        raise ArtifactError(f"release asset {asset_name!r} has no https download URL")
    _download(download_url, dest, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/octet-stream",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    if not dest.is_file() or dest.stat().st_size == 0:
        raise ArtifactError(f"downloaded release asset is empty: {asset_name}")


def fetch_firmware(config: dict, dest_dir: pathlib.Path, token_env: str = "SIGNET_RELEASE_TOKEN") -> None:
    token = _require_token(token_env)
    firmware = config["firmware"]
    assets = firmware["assets"]
    dest_dir.mkdir(parents=True, exist_ok=True)
    manifest_dest = dest_dir / "manifest.json"
    binary_dest = dest_dir / assets["binary"]
    fetch_release_asset(firmware["repository"], firmware["release"], assets["manifest"], manifest_dest, token)
    fetch_release_asset(firmware["repository"], firmware["release"], assets["binary"], binary_dest, token)
    try:
        manifest = json.loads(manifest_dest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ArtifactError(f"downloaded firmware manifest is not valid JSON: {exc}") from None
    if not isinstance(manifest, dict):
        raise ArtifactError("downloaded firmware manifest root must be an object")
    expected_version = config.get("site", {}).get("firmware_version")
    if expected_version and str(manifest.get("version")) != expected_version:
        raise ArtifactError(
            f"firmware manifest version {manifest.get('version')!r} does not match pinned {expected_version!r}"
        )
    builds = manifest.get("builds")
    if not isinstance(builds, list) or not builds:
        raise ArtifactError("downloaded firmware manifest has no builds")
    paths = [part.get("path") for build in builds if isinstance(build, dict)
             for part in build.get("parts", []) if isinstance(part, dict)]
    if assets["binary"] not in paths:
        raise ArtifactError(
            f"downloaded firmware manifest does not reference pinned binary {assets['binary']!r}"
        )


def fetch_case(config: dict, out_dir: pathlib.Path, token_env: str = "SIGNET_RELEASE_TOKEN") -> None:
    token = _require_token(token_env)
    case = config["case"]
    assets = case["assets"]
    with tempfile.TemporaryDirectory(prefix="signet-case-") as tmp:
        tmp_dir = pathlib.Path(tmp)
        bundle = tmp_dir / assets["web_bundle"]
        manifest = tmp_dir / assets["web_manifest"]
        fetch_release_asset(case["repository"], case["release"], assets["web_bundle"], bundle, token)
        fetch_release_asset(case["repository"], case["release"], assets["web_manifest"], manifest, token)
        try:
            manifest_data = json.loads(manifest.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ArtifactError(f"downloaded case web manifest is not valid JSON: {exc}") from None
        validate_case_web_manifest(manifest_data, expected_archive=assets["web_bundle"])
        install_case_bundle(bundle, out_dir / "assets")
        shutil.copy2(manifest, out_dir / "web-manifest.json")


def render_index(config: dict, source: pathlib.Path, dest: pathlib.Path) -> None:
    try:
        template = source.read_text(encoding="utf-8")
    except OSError as exc:
        raise ArtifactError(f"could not read index template {source}: {exc}") from None
    replacements = {
        "{{FIRMWARE_VERSION}}": str(config["site"]["firmware_version"]),
        "{{FIRMWARE_BINARY}}": str(config["firmware"]["assets"]["binary"]),
    }
    for placeholder, value in replacements.items():
        if placeholder not in template:
            raise ArtifactError(f"index template {source} is missing placeholder {placeholder}")
        template = template.replace(placeholder, value)
    if "{{FIRMWARE_" in template:
        raise ArtifactError(f"index template {source} still contains an unknown firmware placeholder")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(template, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate-config", help="validate pinned release configuration")
    validate.add_argument("config", type=pathlib.Path)

    install_ewt = sub.add_parser("install-esp-web-tools", help="install pinned esp-web-tools dist")
    install_ewt.add_argument("config", type=pathlib.Path)
    install_ewt.add_argument("vendor_dir", type=pathlib.Path)
    install_ewt.add_argument("--cache-dir", type=pathlib.Path)
    install_ewt.add_argument("--tarball", type=pathlib.Path)
    install_ewt.add_argument("--local-dir", type=pathlib.Path)
    install_ewt.add_argument("--offline", action="store_true")

    check_ewt = sub.add_parser("check-esp-web-tools", help="verify installed esp-web-tools version")
    check_ewt.add_argument("config", type=pathlib.Path)
    check_ewt.add_argument("vendor_dir", type=pathlib.Path)

    local_case = sub.add_parser("install-case-renders", help="copy local case renders into site assets")
    local_case.add_argument("renders_dir", type=pathlib.Path)
    local_case.add_argument("assets_dir", type=pathlib.Path)

    render = sub.add_parser("render-index", help="render index template with pinned firmware values")
    render.add_argument("config", type=pathlib.Path)
    render.add_argument("source", type=pathlib.Path)
    render.add_argument("dest", type=pathlib.Path)

    fetch_fw = sub.add_parser("fetch-firmware", help="download pinned firmware release assets")
    fetch_fw.add_argument("config", type=pathlib.Path)
    fetch_fw.add_argument("dest_dir", type=pathlib.Path)
    fetch_fw.add_argument("--token-env", default="SIGNET_RELEASE_TOKEN")

    fetch_cs = sub.add_parser("fetch-case", help="download pinned case release assets")
    fetch_cs.add_argument("config", type=pathlib.Path)
    fetch_cs.add_argument("out_dir", type=pathlib.Path)
    fetch_cs.add_argument("--token-env", default="SIGNET_RELEASE_TOKEN")

    args = parser.parse_args(argv)
    try:
        if args.command == "install-case-renders":
            install_case_renders(args.renders_dir, args.assets_dir)
            print(f"Copied case renders from {args.renders_dir} to {args.assets_dir}")
            return 0
        config = load_config(args.config)
        if args.command == "validate-config":
            print(f"Config OK: {args.config}")
        elif args.command == "check-esp-web-tools":
            check_esp_web_tools(config, args.vendor_dir)
            print(f"esp-web-tools {config['esp_web_tools']['version']} OK: {args.vendor_dir}")
        elif args.command == "install-esp-web-tools":
            install_esp_web_tools(config, args.vendor_dir, cache_dir=args.cache_dir,
                                  tarball=args.tarball, local_dir=args.local_dir, offline=args.offline)
            print(f"Installed esp-web-tools {config['esp_web_tools']['version']}: {args.vendor_dir}")
        elif args.command == "render-index":
            render_index(config, args.source, args.dest)
            print(f"Rendered index from {args.source} to {args.dest}")
        elif args.command == "fetch-firmware":
            fetch_firmware(config, args.dest_dir, token_env=args.token_env)
            print(f"Fetched firmware {config['firmware']['release']}: {args.dest_dir}")
        elif args.command == "fetch-case":
            fetch_case(config, args.out_dir, token_env=args.token_env)
            print(f"Fetched case {config['case']['release']}: {args.out_dir}")
        else:  # pragma: no cover - argparse enforces choices
            parser.error(f"unknown command: {args.command}")
            return 2
    except ArtifactError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
