"""Bundled JavaScript, CSS, and upstream build provenance."""

import json
from importlib.resources import files
from pathlib import Path

_ASSET_PACKAGE = __package__


def _asset_path(name: str) -> Path:
    """Return a filesystem path for a bundled asset.

    The package is distributed as a regular wheel with filesystem-backed
    resources, which is required for `save()` to embed complete assets.
    """
    resource = files(_ASSET_PACKAGE).joinpath(name)
    if not resource.is_file():
        raise FileNotFoundError(f"Bundled asset is missing: {name}")
    return Path(str(resource))


def get_js_content() -> str:
    """Return the bundled minified UMD JavaScript source."""
    return _asset_path("msnwidget.umd.min.js").read_text(encoding="utf-8")


def get_css_content() -> str:
    """Return the bundled widget stylesheet."""
    return _asset_path("msnwidget.css").read_text(encoding="utf-8")


def get_build_info() -> dict:
    """Return upstream build metadata embedded in the Python package."""
    return json.loads(
        _asset_path("upstream-build-info.json").read_text(encoding="utf-8")
    )
