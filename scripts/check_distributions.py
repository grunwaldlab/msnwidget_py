#!/usr/bin/env python3
"""Install and browser-smoke-test built wheel and source distributions."""

from __future__ import annotations

import os
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
REQUIRED_FILES = (
    "msnwidget.umd.min.js",
    "msnwidget.css",
    "THIRD_PARTY_LICENSES.md",
    "MSNWIDGET_LICENSE.md",
    "upstream-build-info.json",
    "samples.fasta",
    "variants.vcf",
    "distances.json",
    "metadata.tsv",
)


def _archive_names(path: Path) -> list[str]:
    """Return file names from a wheel or source archive."""
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            return archive.namelist()
    with tarfile.open(path, "r:gz") as archive:
        return [member.name for member in archive.getmembers() if member.isfile()]


def _assert_distribution_contents(path: Path) -> None:
    """Check that the archive contains assets, notices, and synthetic data."""
    names = _archive_names(path)
    missing = [
        filename
        for filename in REQUIRED_FILES
        if not any(name.endswith(filename) for name in names)
    ]
    if not any(name.endswith("LICENSE") for name in names):
        missing.append("LICENSE")
    if missing:
        raise RuntimeError(f"{path.name} is missing required files: {missing}")


def _install_and_render(distribution: Path) -> None:
    """Install an artifact into an isolated target and render its example."""
    with tempfile.TemporaryDirectory(prefix="msnwidget-py-dist-") as directory:
        temporary = Path(directory)
        target = temporary / "site-packages"
        target.mkdir()
        command = [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-deps",
            "--no-build-isolation",
            "--target",
            str(target),
            str(distribution),
        ]
        subprocess.run(command, cwd=temporary, check=True)
        html_path = temporary / "installed-widget.html"
        code = (
            "from pathlib import Path; "
            "import msnwidget_py; "
            "from msnwidget_py import example_data, msn_widget; "
            f"assert Path(msnwidget_py.__file__).is_relative_to(Path({str(target)!r})); "
            "msn_widget(fasta=example_data('fasta'), "
            "metadata=example_data('metadata'), "
            "options={'colorBy': 'population'}, "
            "open_browser=False).save("
            f"{str(html_path)!r})"
        )
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(target)
        subprocess.run(
            [sys.executable, "-c", code],
            cwd=temporary,
            env=environment,
            check=True,
        )
        external_requests: list[str] = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page()
            page.on(
                "request",
                lambda request: (
                    external_requests.append(request.url)
                    if request.url.startswith(("http://", "https://"))
                    else None
                ),
            )
            page.route("https://**/*", lambda route: route.abort())
            page.route("http://**/*", lambda route: route.abort())
            page.goto(html_path.as_uri())
            page.locator(".msnw-node").first.wait_for()
            if page.locator(".msnw-node").count() < 4:
                raise RuntimeError(
                    f"{distribution.name} rendered too few network nodes."
                )
            if (
                page.locator(".msnw").evaluate(
                    "element => getComputedStyle(element).display"
                )
                != "flex"
            ):
                raise RuntimeError(
                    f"{distribution.name} widget stylesheet was not applied."
                )
            if external_requests:
                raise RuntimeError(
                    f"{distribution.name} requested external assets: {external_requests}"
                )
            browser.close()


def main() -> int:
    """Verify every generated wheel and source archive."""
    artifacts = sorted((*DIST.glob("*.whl"), *DIST.glob("*.tar.gz")))
    if len(artifacts) != 2:
        raise RuntimeError(
            f"Expected one wheel and one sdist in {DIST}; found {artifacts}."
        )
    for artifact in artifacts:
        _assert_distribution_contents(artifact)
        _install_and_render(artifact)
        print(f"Installed and browser-tested {artifact.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
