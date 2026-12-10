"""Public Python API tests for msnwidget-py."""

import pandas as pd
import pytest

from msnwidget_py import (
    MSNWIDGET_JS_REVISION,
    MSNWIDGET_JS_VERSION,
    MsnWidget,
    example_data,
    msn_widget,
)
from msnwidget_py._static import get_build_info

SIMPLE_FASTA = ">sample_a\nACGTACGT\n>sample_b\nACGTTCGT"


def test_empty_widget_has_display_and_assets():
    """An empty uploadable widget is self-contained."""
    widget = msn_widget(open_browser=False)

    assert isinstance(widget, MsnWidget)
    assert "msnwidget.msnWidget" in widget.to_html()
    assert "msnw-file-button" in widget.to_html()
    assert (
        '<iframe title="Interactive minimum spanning network"' in widget._repr_html_()
    )


def test_fasta_text_path_and_options_are_supported(tmp_path):
    """FASTA content and Path input produce a standalone document."""
    fasta_path = tmp_path / "aligned.fasta"
    fasta_path.write_text(SIMPLE_FASTA, encoding="utf-8")

    from_text = msn_widget(
        fasta=SIMPLE_FASTA,
        name="Text input",
        options={"colorBy": "population", "metric": "bitwise"},
        height=640,
        open_browser=False,
    )
    from_path = msn_widget(fasta=fasta_path, open_browser=False)

    assert from_text.height == "640px"
    assert '"name":"Text input"' in from_text.to_html()
    assert '"colorBy":"population"' in from_text.to_html()
    assert "\\u003esample_a" in from_text.to_html()
    assert '"fasta":"\\u003esample_a\\nACGTACGT' in from_path.to_html()


def test_vcf_and_matrix_inputs_are_normalized():
    """VCF text and matrix mappings are serialized as upstream descriptors."""
    vcf = "##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\ta\tb\n"
    vcf_html = msn_widget(vcf=vcf, open_browser=False).to_html()
    matrix_html = msn_widget(
        distance_matrix={
            "ids": ["a", "b"],
            "matrix": [[0, 3], [3, 0]],
            "type": "distance",
        },
        open_browser=False,
    ).to_html()

    assert '"vcf":' in vcf_html
    assert '"distanceMatrix":{"ids":["a","b"]' in matrix_html


def test_distance_matrix_json_text_and_path(tmp_path):
    """Distance matrices can be supplied as JSON text or a Path."""
    matrix_text = '{"ids":["a","b"],"matrix":[[0,2],[2,0]],"type":"distance"}'
    matrix_path = tmp_path / "distances.json"
    matrix_path.write_text(matrix_text, encoding="utf-8")

    text_html = msn_widget(distance_matrix=matrix_text, open_browser=False).to_html()
    path_html = msn_widget(distance_matrix=matrix_path, open_browser=False).to_html()

    assert '"distanceMatrix":{"ids":["a","b"]' in text_html
    assert '"distanceMatrix":{"ids":["a","b"]' in path_html


def test_metadata_dataframe_named_index_and_null_values():
    """A named index supplies string IDs and nulls remain JSON-safe."""
    metadata = pd.DataFrame(
        {"population": ["North", None], "year": [2022, 2024]},
        index=pd.Index([11, 12], name="sample_id"),
    )

    document = msn_widget(
        fasta=">11\nACGT\n>12\nACGA",
        metadata=metadata,
        options={"colorBy": "population"},
        open_browser=False,
    ).to_html()

    assert '"population":"North"' in document
    assert '"id":"12"' in document
    assert '"population":null' in document
    assert '"colorBy":"population"' in document


def test_metadata_custom_id_column_csv_and_dataframe():
    """Metadata can explicitly name a nonstandard sample ID field."""
    csv_metadata = "isolate,population\nA,North\nB,South\n"
    csv_html = msn_widget(
        fasta=">A\nACGT\n>B\nACGA",
        metadata=csv_metadata,
        metadata_id_column="isolate",
        open_browser=False,
    ).to_html()
    frame = pd.DataFrame({"isolate": ["A", "B"], "population": ["N", "S"]})
    frame_html = msn_widget(
        fasta=">A\nACGT\n>B\nACGA",
        metadata=frame,
        metadata_id_column="isolate",
        open_browser=False,
    ).to_html()

    assert '"population":"North","id":"A"' in csv_html
    assert '"population":"N","id":"A"' in frame_html


def test_metadata_tsv_path(tmp_path):
    """TSV metadata files retain their fields and use sample_id values."""
    table = tmp_path / "metadata.tsv"
    table.write_text("sample_id\tgroup\nA\tNorth\nB\tSouth\n", encoding="utf-8")

    document = msn_widget(
        fasta=">A\nACGT\n>B\nACGA",
        metadata=table,
        open_browser=False,
    ).to_html()
    assert '"id":"A"' in document
    assert '"group":"South"' in document


def test_selectable_datasets_accept_per_dataset_metadata():
    """Dataset descriptors keep each dataset's own metadata."""
    widget = msn_widget(
        datasets=[
            {
                "name": "Alignment",
                "fasta": SIMPLE_FASTA,
                "metadata": [{"sample_id": "sample_a", "population": "North"}],
            },
            {
                "name": "Matrix",
                "distance_matrix": {
                    "ids": ["m1", "m2"],
                    "matrix": [[0, 1], [1, 0]],
                    "type": "distance",
                },
            },
        ],
        open_browser=False,
    )
    document = widget.to_html()
    assert '"name":"Alignment"' in document
    assert '"name":"Matrix"' in document
    assert '"population":"North","id":"sample_a"' in document


def test_examples_are_packaged_files():
    """The named synthetic example files are available to callers."""
    assert example_data("fasta").read_text(encoding="utf-8").startswith(">sample_a")
    assert example_data("vcf").suffix == ".vcf"
    assert example_data("matrix").suffix == ".json"
    assert example_data("metadata").suffix == ".tsv"


def test_example_data_unknown_name_raises():
    """Unknown example names fail with an actionable message."""
    with pytest.raises(ValueError, match="Unknown example"):
        example_data("private-clinical-data")


def test_html_safely_escapes_untrusted_data():
    """Script delimiters in metadata cannot create executable markup."""
    payload = "</script><script>window.pwned=1</script>"
    widget = msn_widget(
        fasta=">A\nACGT\n>B\nACGA",
        metadata=[{"id": "A", "group": payload}],
        open_browser=False,
    )
    document = widget.to_html()

    assert payload not in document
    assert "\\u003c/script\\u003e" in document


def test_save_writes_a_full_standalone_html_file(tmp_path):
    """save() writes a complete page to the requested path."""
    target = tmp_path / "nested" / "network.html"
    widget = msn_widget(fasta=SIMPLE_FASTA, open_browser=False)

    saved = widget.save(target)

    assert saved == target
    assert saved.read_text(encoding="utf-8").startswith("<!doctype html>")
    assert "msnwidget.msnWidget" in saved.read_text(encoding="utf-8")


def test_show_opens_a_temporary_html_file(monkeypatch):
    """show() returns the generated file and opens its file URL."""
    opened: list[tuple[str, int]] = []
    monkeypatch.setattr(
        "webbrowser.open",
        lambda url, new=0: opened.append((url, new)) or True,
    )
    widget = msn_widget(fasta=SIMPLE_FASTA, open_browser=False)

    path = widget.show()

    assert path.is_file()
    assert opened == [(path.as_uri(), 2)]
    path.unlink()


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        (
            {"fasta": SIMPLE_FASTA, "vcf": "vcf"},
            "exactly one",
        ),
        (
            {"datasets": [{"name": "empty"}]},
            "exactly one",
        ),
        (
            {"fasta": SIMPLE_FASTA, "datasets": []},
            "either datasets",
        ),
        (
            {"metadata": [{"id": "A"}]},
            "requires a dataset",
        ),
    ],
)
def test_conflicting_inputs_raise(kwargs, message):
    """Mutually exclusive and dangling arguments are rejected."""
    with pytest.raises(ValueError, match=message):
        msn_widget(**kwargs, open_browser=False)


def test_missing_path_raises(tmp_path):
    """Missing file paths report which source could not be read."""
    with pytest.raises(FileNotFoundError, match="FASTA file not found"):
        msn_widget(fasta=tmp_path / "missing.fasta", open_browser=False)


def test_ambiguous_metadata_ids_raise():
    """Metadata without a conventional or named ID field is not guessed."""
    with pytest.raises(ValueError, match="Could not identify"):
        msn_widget(
            fasta=SIMPLE_FASTA,
            metadata=[{"sample": "sample_a", "group": "North"}],
            open_browser=False,
        )


def test_duplicate_metadata_ids_raise():
    """Duplicate sample IDs are rejected before creating HTML."""
    with pytest.raises(ValueError, match="duplicate sample ID"):
        msn_widget(
            fasta=SIMPLE_FASTA,
            metadata=[{"id": "A"}, {"id": "A"}],
            open_browser=False,
        )


def test_bad_public_arguments_raise():
    """Invalid dimension and option types fail at the public boundary."""
    with pytest.raises(ValueError, match="height must be a simple CSS length"):
        msn_widget(height="600px; color:red", open_browser=False)
    with pytest.raises(TypeError, match="options must be a mapping"):
        msn_widget(options="not-options", open_browser=False)
    with pytest.raises(TypeError, match="open_browser"):
        msn_widget(open_browser="yes")
    with pytest.raises(ValueError, match="greater than zero"):
        msn_widget(height="0px", open_browser=False)
    with pytest.raises(ValueError, match="has no 'offline' option"):
        msn_widget(options={"offline": True}, open_browser=False)


def test_non_finite_json_values_are_rejected():
    """Non-finite matrix and metadata values cannot enter inline JSON."""
    with pytest.raises(ValueError, match="Infinite numeric"):
        msn_widget(
            distance_matrix={"ids": ["a"], "matrix": [[float("inf")]]},
            open_browser=False,
        )
    with pytest.raises(ValueError, match="Infinite numeric"):
        msn_widget(
            fasta=SIMPLE_FASTA,
            metadata=[{"id": "sample_a", "score": float("inf")}],
            open_browser=False,
        )


def test_pinned_upstream_build_is_exposed():
    """The Python package identifies the UMD version and exact source commit."""
    assert get_build_info()["version"] == MSNWIDGET_JS_VERSION
    assert len(MSNWIDGET_JS_REVISION) == 40


def test_string_input_is_not_silently_treated_as_a_path(tmp_path):
    """Strings are content; callers use Path to select a file."""
    path = tmp_path / "input.fasta"
    path.write_text(SIMPLE_FASTA, encoding="utf-8")

    widget = msn_widget(fasta=str(path), open_browser=False)

    assert f'"fasta":"{path}"' in widget.to_html()
