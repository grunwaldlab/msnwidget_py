"""Playwright tests for the rendered, self-contained JavaScript widget."""

from pathlib import Path

import pytest

from msnwidget_py import example_data, msn_widget

pytestmark = [pytest.mark.browser, pytest.mark.slow]


def _open_saved(page, tmp_path: Path, widget):
    """Save a widget and open its actual file URL in Chromium."""
    output = widget.save(tmp_path / "network.html")
    page.route("https://**/*", lambda route: route.abort())
    page.route("http://**/*", lambda route: route.abort())
    page.goto(output.as_uri())
    return output


def test_saved_fasta_renders_and_applies_metadata_css(page, tmp_path):
    """A saved FASTA widget renders nodes and metadata without a CDN."""
    errors = []
    page.on("pageerror", lambda error: errors.append(error.message))
    _open_saved(
        page,
        tmp_path,
        msn_widget(
            fasta=example_data("fasta"),
            metadata=example_data("metadata"),
            options={"colorBy": "population"},
            open_browser=False,
        ),
    )

    page.locator(".msnw-node").first.wait_for()
    assert page.locator(".msnw-node").count() >= 4
    assert page.locator('[data-control="color"]').input_value() == "population"
    assert page.locator('[data-control="zoom"]').get_attribute("min") == "0.05"
    style = page.locator(".msnw").evaluate(
        "element => ({display: getComputedStyle(element).display, border: getComputedStyle(element).borderTopWidth})"
    )
    assert style == {"display": "flex", "border": "2px"}
    assert errors == []


@pytest.mark.parametrize(
    ("kind", "expected_nodes"),
    [
        ("vcf", 4),
        ("matrix", 4),
    ],
)
def test_vcf_and_matrix_render(page, tmp_path, kind, expected_nodes):
    """VCF and matrix input paths reach the real upstream renderer."""
    kwargs = (
        {"vcf": example_data("vcf")}
        if kind == "vcf"
        else {"distance_matrix": example_data("matrix")}
    )
    _open_saved(page, tmp_path, msn_widget(**kwargs, open_browser=False))
    page.locator(".msnw-node").first.wait_for()
    assert page.locator(".msnw-node").count() >= expected_nodes


def test_dataset_selector_switches_between_inputs(page, tmp_path):
    """Multiple dataset descriptors are selectable in the browser."""
    widget = msn_widget(
        datasets=[
            {"name": "Alignment", "fasta": example_data("fasta")},
            {"name": "Matrix", "distance_matrix": example_data("matrix")},
        ],
        open_browser=False,
    )
    _open_saved(page, tmp_path, widget)
    selector = page.locator('[data-control="dataset"]')
    selector.wait_for()
    assert selector.locator("option").all_text_contents() == [
        "Choose a dataset",
        "Alignment",
        "Matrix",
    ]
    selected = selector.select_option("1")
    assert selected == ["1"]
    page.locator(".msnw-node").first.wait_for()
    assert page.locator(".msnw-node").count() >= 4


def test_notebook_iframe_is_isolated_and_renders(page):
    """The Jupyter rich representation runs independently in srcdoc."""
    widget = msn_widget(fasta=example_data("fasta"), open_browser=False)
    page.set_content(widget._repr_html_())
    frame = page.frame_locator('iframe[title="Interactive minimum spanning network"]')
    frame.locator(".msnw-node").first.wait_for()
    assert frame.locator(".msnw-node").count() >= 4


def test_invalid_dataset_shows_visible_error(page, tmp_path):
    """A rejected upstream ready promise is surfaced in the generated page."""
    widget = msn_widget(
        fasta=">sample_a\nACGT\n>sample_b\nACG",
        open_browser=False,
    )
    _open_saved(page, tmp_path, widget)
    page.get_by_role("alert").wait_for()
    assert "Could not render" in page.get_by_role("alert").inner_text()


def test_svg_export_works_from_file_url(page, tmp_path):
    """The browser export button downloads SVG from a self-contained page."""
    _open_saved(
        page, tmp_path, msn_widget(fasta=example_data("fasta"), open_browser=False)
    )
    page.locator(".msnw-node").first.wait_for()
    page.locator('[data-tab="export"]').click()
    page.locator('[data-control="export-format"]').select_option("svg")
    with page.expect_download() as download_info:
        page.locator('[data-action="export"]').click()
    download = download_info.value
    destination = tmp_path / download.suggested_filename
    download.save_as(destination)
    assert destination.read_text(encoding="utf-8").lstrip().startswith("<svg")


def test_untrusted_data_cannot_inject_script(page, tmp_path):
    """HTML/script delimiters in metadata are data and do not execute."""
    payload = "</script><script>window.msnwidgetPwned=1</script>"
    widget = msn_widget(
        fasta=">A\nACGT\n>B\nACGA",
        metadata=[{"id": "A", "group": payload}],
        open_browser=False,
    )
    _open_saved(page, tmp_path, widget)
    page.locator(".msnw-node").first.wait_for()
    assert page.evaluate("window.msnwidgetPwned") is None
