# msnwidget-py

Interactive genomic minimum spanning network (MSN) visualizations from Python
and Jupyter notebooks. This package prepares FASTA, VCF, distance-matrix, and
metadata inputs for the [`msnwidget`](https://github.com/grunwaldlab/msnwidget)
JavaScript widget. Network construction and interaction run in the browser.

The generated widget HTML embeds the pinned JavaScript and CSS assets. It
works in notebooks and can be saved as an HTML file for offline viewing; no
Python kernel or CDN request is needed after the page is created.

## Installation

This package is not published to PyPI. Install the current GitHub version:

```bash
python -m pip install "git+https://github.com/grunwaldlab/msnwidget_py.git"
```

Or clone the repository and install it locally:

```bash
git clone https://github.com/grunwaldlab/msnwidget_py.git
cd msnwidget_py
python -m pip install .
```

## Quick start

See the documentation site's [published *P. rubi* GBS example](https://grunwaldlab.github.io/msnwidget_py/examples.html#published-prubi-gbs-dataset)
for the 94-isolate, 615-variant dataset and a Python example.

```python
from msnwidget_py import msn_widget

fasta = """>sample_a
ACGTACGT
>sample_b
ACGTTCGT
>sample_c
TCGTTCGA
"""
metadata = [
    {"id": "sample_a", "population": "North"},
    {"id": "sample_b", "population": "North"},
    {"id": "sample_c", "population": "South"},
]

msn_widget(
    fasta=fasta,
    metadata=metadata,
    options={"colorBy": "population"},
)
```

In Jupyter, the last expression renders an interactive network. In plain
Python, `msn_widget()` opens a temporary HTML file in the default browser;
pass `open_browser=False` to create the display object without opening it.

## Inputs and metadata

Pass exactly one input format:

```python
from pathlib import Path
from msnwidget_py import msn_widget

# Read uncompressed UTF-8 FASTA or VCF files.
msn_widget(fasta=Path("aligned.fasta"))
msn_widget(vcf=Path("variants.vcf"))

# Matrix mappings use the upstream schema; raw JSON text and JSON Paths
# are also accepted.
msn_widget(
    distance_matrix={
        "ids": ["sample_a", "sample_b"],
        "matrix": [[0, 3], [3, 0]],
        "type": "distance",
        "title": "SNP differences",
        "unit": "SNPs",
    }
)
```

FASTA/VCF strings are treated as data, while `pathlib.Path` objects mean file
paths. Python-side compressed-file inputs are not currently supported; read
compressed VCF text with `gzip.open(..., "rt", encoding="utf-8")` first. The
browser widget can accept supported compressed uploads. The manual zoom
control's minimum is 0.05×.

Metadata can be a list of dictionaries, a pandas DataFrame, CSV/TSV text, or
a path to a CSV/TSV file. It needs an `id` or `sample_id` column unless
`metadata_id_column` names the sample ID field. A named DataFrame index is
also accepted.

```python
import pandas as pd

metadata = pd.DataFrame(
    {"population": ["North", "South"], "year": [2022, 2024]},
    index=pd.Index(["sample_a", "sample_b"], name="sample_id"),
)
msn_widget(
    fasta=">sample_a\nACGT\n>sample_b\nACGA",
    metadata=metadata,
    options={"colorBy": "population", "metric": "bitwise"},
)
```

## Multiple datasets and options

Pass `datasets` to populate the widget's dataset selector:

```python
msn_widget(
    datasets=[
        {
            "name": "Alignment",
            "fasta": ">a\nACGT\n>b\nACGA",
            "metadata": [{"id": "a", "group": "North"}],
        },
        {
            "name": "Distance matrix",
            "distance_matrix": {
                "ids": ["x", "y"],
                "matrix": [[0, 2], [2, 0]],
                "type": "distance",
                "unit": "SNPs",
            },
        },
    ],
    options={"colorBy": "group"},
)
```

`options` is forwarded to the JavaScript widget; option names retain their
JavaScript spelling, such as `colorBy`, `includeTies`, `metric`,
`medianEpsilon`, and `algorithm`. See the upstream
[JavaScript README](https://github.com/grunwaldlab/msnwidget/blob/main/msnwidget/README.md)
for supported options and scientific input conventions. Each dataset in the
selector is independent; the JavaScript library's composite multi-source
dataset feature is not exposed by this initial Python API.
Use `options={"distanceCutoff": 10}` to set an initial cutoff in the active
measure's units; this does not change the default for other widgets.

Omit input arguments to create an empty widget with the browser's data-upload
controls.

## Saving and opening HTML

```python
widget = msn_widget(
    fasta=Path("aligned.fasta"),
    height="650px",
    open_browser=False,
)
html_path = widget.save("network.html")
widget.show()  # Saves a temporary page and opens it in your browser.
```

The HTML page contains the pinned UMD JavaScript and CSS. It does not need the
Python package, a running kernel, a network connection, or separately hosted
assets after it has been saved. `widget.to_html()` returns the full standalone
document. Browser interactions do not update a Python graph object.

## Documentation and development

The documentation website is at
**[grunwaldlab.github.io/msnwidget_py](https://grunwaldlab.github.io/msnwidget_py/)**.
For local development and tests, see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

The Python wrapper is licensed under the MIT License. It bundles the upstream
`msnwidget` library and its generated third-party notices; see
[`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) and the bundled license
files.
