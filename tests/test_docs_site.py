"""Browser smoke tests for the rendered Quarto website."""

import csv
import gzip
import hashlib
import io
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs" / "_site"
VCF_DIGEST = "767893bb588fe121dbcbb1f8016caba707c55df7e3990b025ee38ea93e3af222"
pytestmark = [pytest.mark.browser, pytest.mark.docs_site]


@pytest.fixture
def site_url():
    """Serve the generated site under its GitHub Pages path prefix."""
    class SiteHandler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(SITE), **kwargs)

        def translate_path(self, path):
            pathname = urlsplit(path).path
            if pathname == "/msnwidget_py":
                pathname = "/"
            elif pathname.startswith("/msnwidget_py/"):
                pathname = pathname[len("/msnwidget_py") :]
            return super().translate_path(pathname)

        def log_message(self, _format, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), SiteHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/msnwidget_py/"
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def test_published_vcf_and_metadata_are_original():
    """The docs resources retain the published bytes and expected dimensions."""
    vcf_path = ROOT / "docs" / "data" / "prubi_gbs.vcf.gz.bin"
    compressed = vcf_path.read_bytes()
    assert hashlib.sha256(compressed).hexdigest() == VCF_DIGEST
    with gzip.open(io.BytesIO(compressed), "rt", encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    header = next(line for line in lines if line.startswith("#CHROM"))
    assert len(header.split("\t")[9:]) == 94
    assert sum(not line.startswith("#") for line in lines) == 615

    with (ROOT / "docs" / "data" / "population_data.gbs.txt").open(
        encoding="utf-8", newline=""
    ) as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    assert len(rows) == 94
    assert {row["AccessID"] for row in rows} == set(header.split("\t")[9:])
    assert {row["State"] for row in rows} == {"CA", "OR", "WA"}


def test_quarto_home_and_local_live_demo(page, site_url):
    """The homepage's published-data demo works from the prefixed local site."""
    if not (SITE / "index.html").is_file():
        pytest.skip("Build the Quarto site before running docs-site tests.")
    external_requests = []
    page_errors = []
    page.on(
        "request",
        lambda request: (
            external_requests.append(request.url)
            if not request.url.startswith("http://127.0.0.1:")
            else None
        ),
    )
    page.on("pageerror", lambda error: page_errors.append(error.message))
    page.goto(site_url)

    title = "Interactive Phytophthora rubi GBS network"
    demo = page.frame_locator(f'iframe[title="{title}"]')
    demo.locator(".msnw-node").first.wait_for()
    assert demo.locator('[data-control="color"]').input_value() == "State"
    assert demo.locator('[data-control="measure-mode"]').input_value() == "count"
    assert demo.locator('[data-control="distance-cutoff"]').input_value() == "10"
    demo.locator('[data-tab="labels"]').click()
    group_by = demo.locator('[data-control="group-by"]')
    assert "State" in group_by.locator("option").all_text_contents()
    group_by.select_option(label="State")
    group_values = demo.locator('[data-control="group-value"]')
    assert {"CA", "OR", "WA"} <= set(group_values.locator("option").all_text_contents())
    frame_style = page.locator(
        f'iframe[title="{title}"]'
    ).evaluate(
        "element => ({border: getComputedStyle(element).borderTopWidth, "
        "shadow: getComputedStyle(element).boxShadow})"
    )
    assert frame_style == {"border": "0px", "shadow": "none"}
    assert external_requests == []
    assert page_errors == []


def test_published_demo_shows_fetch_error(page, site_url):
    """A missing local data file is reported visibly in the demo."""
    if not (SITE / "index.html").is_file():
        pytest.skip("Build the Quarto site before running docs-site tests.")
    page.route(
        "**/data/prubi_gbs.vcf.gz.bin",
        lambda route: route.fulfill(status=404, body="Not found"),
    )
    page.goto(site_url)
    frame = page.frame_locator(
        'iframe[title="Interactive Phytophthora rubi GBS network"]'
    )
    alert = frame.get_by_role("alert")
    alert.wait_for()
    assert "Could not load VCF: 404" in alert.inner_text()


def test_published_vcf_download_retains_original_bytes(page, site_url):
    """The site offers the unchanged VCF under its familiar gzip filename."""
    if not (SITE / "examples.html").is_file():
        pytest.skip("Build the Quarto site before running docs-site tests.")
    page.goto(f"{site_url}examples.html")
    link = page.get_by_role("link", name="VCF (.vcf.gz)")
    assert link.get_attribute("download") == "prubi_gbs.vcf.gz"
    with page.expect_download() as download_info:
        link.click()
    download = download_info.value
    assert download.suggested_filename == "prubi_gbs.vcf.gz"
    assert hashlib.sha256(download.path().read_bytes()).hexdigest() == VCF_DIGEST


@pytest.mark.parametrize("demo_name", ["fasta", "vcf", "matrix", "datasets"])
def test_rendered_demos_load_site_assets(page, demo_name):
    """Every documented demo works from the generated site files."""
    demo_file = SITE / "demos" / f"{demo_name}.html"
    if not demo_file.is_file():
        pytest.skip("Build the Quarto site before running docs-site tests.")
    external_requests = []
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
    page.goto(demo_file.as_uri())
    page.locator(".msnw-node").first.wait_for()
    assert page.locator(".msnw-node").count() >= 2
    host_style = page.locator("#host").evaluate(
        "element => getComputedStyle(element).padding"
    )
    widget_border = page.locator(".msnw").evaluate(
        "element => getComputedStyle(element).borderTopWidth"
    )
    assert host_style == "0px"
    assert widget_border == "2px"
    assert external_requests == []


def test_reference_page_is_generated(page):
    """The Quartodoc reference page is present and navigable."""
    reference = SITE / "reference" / "index.html"
    if not reference.is_file():
        pytest.skip("Build the Quarto site before running docs-site tests.")
    page.goto(reference.as_uri())
    assert "api reference" in page.locator("body").inner_text().lower()
