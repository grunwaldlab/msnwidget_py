"""Browser smoke tests for the rendered Quarto website."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs" / "_site"
pytestmark = [pytest.mark.browser, pytest.mark.docs_site]


def test_quarto_home_and_local_live_demo(page):
    """The rendered home page embeds a functional locally bundled demo."""
    if not (SITE / "index.html").is_file():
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
    page.goto((SITE / "index.html").as_uri())

    demo = page.frame_locator('iframe[title="Interactive synthetic FASTA network"]')
    demo.locator(".msnw-node").first.wait_for()
    assert demo.locator(".msnw-node").count() >= 4
    frame_style = page.locator(
        'iframe[title="Interactive synthetic FASTA network"]'
    ).evaluate(
        "element => ({border: getComputedStyle(element).borderTopWidth, "
        "shadow: getComputedStyle(element).boxShadow})"
    )
    assert frame_style == {"border": "0px", "shadow": "none"}
    assert external_requests == []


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
