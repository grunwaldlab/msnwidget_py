#!/usr/bin/env python3
"""Vendor and verify the pinned msnwidget browser assets.

Run this manually after building a clean, pinned upstream checkout:

    python scripts/update_js_assets.py --source ../msnwidget/msnwidget

Normal Python package builds and documentation builds never download assets.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "src" / "msnwidget_py" / "_static"
DOCS_ASSET_DIR = ROOT / "docs" / "assets"
ASSET_FILES = (
    "msnwidget.umd.min.js",
    "msnwidget.css",
    "THIRD_PARTY_LICENSES.md",
)
SITE_FILES = (*ASSET_FILES, "MSNWIDGET_LICENSE.md")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_manifest(path: Path) -> dict:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(
            f"Cannot read upstream build manifest at {path}: {error}"
        ) from error
    if manifest.get("package") != "msnwidget":
        raise ValueError(f"Unexpected upstream package in {path}.")
    if not manifest.get("sourceRevision"):
        raise ValueError("Upstream build manifest has no sourceRevision.")
    if not manifest.get("outputSha256"):
        raise ValueError("Upstream build manifest has no output hashes.")
    return manifest


def _expected_assets(manifest: dict) -> dict[str, str]:
    hashes = manifest["outputSha256"]
    missing = [name for name in ASSET_FILES if not hashes.get(name)]
    if missing:
        raise ValueError(f"Upstream build manifest is missing output hashes: {missing}")
    return {name: hashes[name] for name in ASSET_FILES}


def _verify_source_files(source: Path, manifest: dict) -> None:
    """Ensure the source checkout still matches the recorded build hashes."""
    source_hashes = manifest.get("sourceSha256")
    if not source_hashes:
        raise ValueError("Upstream build manifest has no source file hashes.")
    mismatches = []
    for relative_name, expected_hash in source_hashes.items():
        path = source / relative_name
        if not path.is_file() or _sha256(path) != expected_hash:
            mismatches.append(relative_name)
    if mismatches:
        raise ValueError(
            "Upstream source differs from the checked-in build manifest: "
            + ", ".join(mismatches)
        )


def check_assets() -> None:
    """Verify packaged and site assets against their pinned source manifest."""
    manifest_path = STATIC_DIR / "upstream-build-info.json"
    manifest = _read_manifest(manifest_path)
    expected = _expected_assets(manifest)
    for name, digest in expected.items():
        for asset_dir in (STATIC_DIR, DOCS_ASSET_DIR):
            path = asset_dir / name
            if not path.is_file():
                raise ValueError(f"Required vendored asset is missing: {path}")
            actual = _sha256(path)
            if actual != digest:
                raise ValueError(
                    f"Asset hash mismatch for {path}: expected {digest}, got {actual}"
                )
    upstream_license = STATIC_DIR / "MSNWIDGET_LICENSE.md"
    docs_license = DOCS_ASSET_DIR / "MSNWIDGET_LICENSE.md"
    if not upstream_license.is_file() or not docs_license.is_file():
        raise ValueError("Upstream license notice is missing from vendored assets.")
    if upstream_license.read_bytes() != docs_license.read_bytes():
        raise ValueError("Upstream license notices differ between package and site.")
    print(
        "Verified msnwidget "
        f"{manifest['version']} ({manifest['sourceRevision'][:12]}) assets."
    )


def update_assets(source: Path) -> None:
    """Copy verified build outputs from an upstream checkout."""
    source = source.expanduser().resolve()
    dist = source / "dist-lib"
    manifest = _read_manifest(dist / "build-info.json")
    if manifest.get("workingTreeChanges"):
        raise ValueError(
            "Refusing to vendor a build marked as having a dirty upstream "
            "working tree. Rebuild from a clean, pinned checkout."
        )
    _verify_source_files(source, manifest)
    if manifest.get("version") == "0.0.0":
        print(
            "Note: upstream npm version is 0.0.0; the pinned source revision "
            "and SHA-256 manifest will identify this build.",
            file=sys.stderr,
        )
    expected = _expected_assets(manifest)
    upstream_license = source / "LICENSE"
    if not upstream_license.is_file():
        # The upstream repository currently omits LICENSE; retain its already
        # vendored MIT notice rather than making an unverified replacement.
        upstream_license = STATIC_DIR / "MSNWIDGET_LICENSE.md"
    if not upstream_license.is_file():
        raise ValueError(
            f"Upstream LICENSE file and existing vendored license are missing: "
            f"{source / 'LICENSE'}"
        )
    if "MIT License" not in upstream_license.read_text(encoding="utf-8"):
        raise ValueError("Expected the upstream LICENSE file to identify MIT.")

    staged_dir = ROOT / "build" / "msnwidget-assets-staging"
    if staged_dir.exists():
        shutil.rmtree(staged_dir)
    staged_dir.mkdir(parents=True)
    try:
        for name, digest in expected.items():
            source_file = dist / name
            if not source_file.is_file() or _sha256(source_file) != digest:
                raise ValueError(
                    f"Upstream asset failed its build-manifest hash: {name}"
                )
            shutil.copyfile(source_file, staged_dir / name)
        shutil.copyfile(upstream_license, staged_dir / "MSNWIDGET_LICENSE.md")
        shutil.copyfile(
            dist / "build-info.json", staged_dir / "upstream-build-info.json"
        )

        for target in (STATIC_DIR, DOCS_ASSET_DIR):
            target.mkdir(parents=True, exist_ok=True)
            for name in SITE_FILES:
                shutil.copyfile(staged_dir / name, target / name)
        shutil.copyfile(
            staged_dir / "upstream-build-info.json",
            STATIC_DIR / "upstream-build-info.json",
        )
        check_assets()
    finally:
        shutil.rmtree(staged_dir, ignore_errors=True)


def main() -> int:
    """Parse arguments and update or verify the pinned assets."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=ROOT.parent / "msnwidget" / "msnwidget",
        help="Path to the inner msnwidget npm project.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify packaged assets without accessing the upstream checkout.",
    )
    args = parser.parse_args()
    try:
        if args.check:
            check_assets()
        else:
            update_assets(args.source)
    except (OSError, ValueError) as error:
        print(f"Asset operation failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
