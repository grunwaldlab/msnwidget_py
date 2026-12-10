"""Python input preparation and HTML display for the msnwidget JavaScript UI."""

from __future__ import annotations

import csv
import html
import json
import math
import re
import tempfile
import uuid
import webbrowser
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from msnwidget_py._static import get_css_content, get_js_content

_DIMENSION_RE = re.compile(r"^(\d+(?:\.\d+)?)(?:px|%|em|rem|vw|vh|dvh|svh|ch)$")
_KNOWN_METADATA_IDS = ("id", "sample_id")
_INPUT_KEYS = {
    "fasta": "fasta",
    "vcf": "vcf",
    "distance_matrix": "distanceMatrix",
}


def _css_dimension(value: str | int | float, name: str) -> str:
    """Validate a simple CSS length used to size the widget host."""
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a CSS length or a positive number.")
    if isinstance(value, (int, float)):
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be a positive finite number.")
        return f"{value:g}px"
    if not isinstance(value, str):
        raise ValueError(
            f"{name} must be a simple CSS length such as '100%', '600px', or '60vh'."
        )
    normalized = value.strip()
    match = _DIMENSION_RE.fullmatch(normalized)
    if match is None:
        raise ValueError(
            f"{name} must be a simple CSS length such as '100%', '600px', or '60vh'."
        )
    if float(match.group(1)) <= 0:
        raise ValueError(f"{name} must be greater than zero.")
    return normalized


def _read_text(value: str | Path, label: str) -> str:
    """Read text from a path or return raw text, rejecting ambiguous inputs."""
    if isinstance(value, Path):
        if not value.is_file():
            raise FileNotFoundError(f"{label} file not found: {value}")
        return value.read_text(encoding="utf-8-sig")
    if isinstance(value, str):
        return value
    raise TypeError(f"{label} must be raw text or a pathlib.Path.")


def _json_value(value: Any) -> Any:
    """Convert common pandas/numpy scalar values to JSON-compatible values."""
    if value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if hasattr(value, "item") and callable(value.item):
        try:
            return _json_value(value.item())
        except (ValueError, TypeError):
            pass
    if hasattr(value, "isoformat") and callable(value.isoformat):
        return value.isoformat()
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Infinite numeric values cannot be serialized.")
    try:
        missing = pd.isna(value)
    except (TypeError, ValueError):
        missing = False
    if isinstance(missing, bool) and missing:
        return None
    return value


def _metadata_records(
    metadata: Any,
    id_column: str | None = None,
) -> list[dict[str, Any]] | None:
    """Convert supported metadata inputs into rows with a string ``id``."""
    if metadata is None:
        return None

    index_values: list[Any] | None = None
    index_name: str | None = None
    if isinstance(metadata, pd.DataFrame):
        if not metadata.columns.is_unique:
            raise ValueError("Metadata DataFrame column names must be unique.")
        columns = [str(column) for column in metadata.columns]
        if len(set(columns)) != len(columns):
            raise ValueError("Metadata DataFrame column names must be unique.")
        records = metadata.to_dict(orient="records")
        records = [
            {str(key): _json_value(value) for key, value in row.items()}
            for row in records
        ]
        if not isinstance(metadata.index, pd.RangeIndex):
            index_values = [_json_value(value) for value in metadata.index.tolist()]
            index_name = (
                str(metadata.index.name) if metadata.index.name is not None else None
            )
            if id_column is None and index_name is not None:
                id_column = str(metadata.index.name)
    elif isinstance(metadata, Path):
        text = _read_text(metadata, "Metadata")
        records = _parse_delimited_metadata(text, metadata.suffix, id_column)
    elif isinstance(metadata, str):
        records = _parse_delimited_metadata(metadata, "", id_column)
    elif isinstance(metadata, Sequence) and not isinstance(
        metadata, (bytes, bytearray)
    ):
        records = []
        for index, row in enumerate(metadata):
            if not isinstance(row, Mapping):
                raise TypeError(f"Metadata row {index} must be a mapping.")
            records.append({str(key): _json_value(value) for key, value in row.items()})
    else:
        raise TypeError(
            "metadata must be a pandas DataFrame, a Path, CSV/TSV text, "
            "or a sequence of row mappings."
        )

    if not records:
        return []

    candidate = id_column
    if candidate is None:
        candidate = next(
            (key for key in _KNOWN_METADATA_IDS if key in records[0]),
            None,
        )
    if (
        candidate is not None
        and candidate not in records[0]
        and index_values is not None
    ):
        if candidate != index_name:
            raise ValueError(f"Metadata ID column {candidate!r} was not found.")
        for record, value in zip(records, index_values, strict=True):
            record[candidate] = value
    if candidate is None and index_values is not None:
        candidate = index_name or "__msnwidget_index__"
        for record, value in zip(records, index_values, strict=True):
            record[candidate] = value
    if candidate is None:
        raise ValueError(
            "Could not identify the metadata sample ID column. Include an "
            "'id' or 'sample_id' column, use a named DataFrame index, or pass "
            "metadata_id_column='your_column'."
        )
    if candidate not in records[0]:
        raise ValueError(f"Metadata ID column {candidate!r} was not found.")

    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row_index, row in enumerate(records, start=1):
        if candidate not in row:
            raise ValueError(f"Metadata row {row_index} is missing {candidate!r}.")
        raw_id = row[candidate]
        if raw_id is None or str(raw_id).strip() == "":
            raise ValueError(f"Metadata row {row_index} has an empty sample ID.")
        sample_id = str(raw_id)
        if sample_id in seen:
            raise ValueError(f"Metadata contains duplicate sample ID {sample_id!r}.")
        seen.add(sample_id)
        if candidate != "id":
            row.pop(candidate, None)
        if candidate != "sample_id":
            row.pop("sample_id", None)
        row["id"] = sample_id
        safe_row = _json_value(row)
        normalized.append(safe_row)
    return normalized


def _parse_delimited_metadata(
    text: str,
    suffix: str,
    id_column: str | None,
) -> list[dict[str, Any]]:
    """Parse CSV/TSV metadata text into dictionaries."""
    if not text.strip():
        return []
    if suffix.lower() in {".tsv", ".tab"}:
        delimiter = "\t"
    elif suffix.lower() == ".csv":
        delimiter = ","
    else:
        try:
            delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",\t").delimiter
        except csv.Error:
            delimiter = "\t" if "\t" in text.partition("\n")[0] else ","
    reader = csv.DictReader(text.splitlines(), delimiter=delimiter)
    if not reader.fieldnames or any(not name for name in reader.fieldnames):
        raise ValueError("Metadata text must have a header row with column names.")
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("Metadata text column names must be unique.")
    records = [
        {str(key): _json_value(value) for key, value in row.items() if key is not None}
        for row in reader
    ]
    if id_column is not None and records and id_column not in records[0]:
        raise ValueError(f"Metadata ID column {id_column!r} was not found.")
    return records


def _dataset(
    *,
    name: str | None,
    fasta: Any = None,
    vcf: Any = None,
    distance_matrix: Any = None,
    metadata: Any = None,
    metadata_id_column: str | None = None,
) -> dict[str, Any]:
    """Normalize one dataset descriptor for the JavaScript widget."""
    if metadata_id_column is not None and not isinstance(metadata_id_column, str):
        raise TypeError("metadata_id_column must be a string or None.")
    supplied = [
        (key, value)
        for key, value in (
            ("fasta", fasta),
            ("vcf", vcf),
            ("distance_matrix", distance_matrix),
        )
        if value is not None
    ]
    if len(supplied) != 1:
        raise ValueError("Each dataset must provide exactly one input format.")
    input_key, value = supplied[0]
    js_key = _INPUT_KEYS[input_key]
    if input_key in {"fasta", "vcf"}:
        payload: Any = _read_text(value, input_key.upper())
    elif isinstance(value, Path):
        matrix_text = _read_text(value, "Distance matrix")
        try:
            payload = json.loads(matrix_text)
        except json.JSONDecodeError as error:
            raise ValueError(
                f"Invalid distance matrix JSON in {value}: {error}"
            ) from error
    elif isinstance(value, str):
        try:
            payload = json.loads(value)
        except json.JSONDecodeError as error:
            raise ValueError(
                "distance_matrix string input must contain valid JSON; "
                "use a pathlib.Path for a file."
            ) from error
    elif isinstance(value, Mapping):
        payload = _json_value(value)
    else:
        raise TypeError(
            "distance_matrix must be a JSON string, pathlib.Path, or mapping."
        )

    result: dict[str, Any] = {"name": name or "Dataset", js_key: payload}
    rows = _metadata_records(metadata, metadata_id_column)
    if rows is not None:
        result["metadata"] = rows
    return result


def _normalise_datasets(
    *,
    fasta: Any,
    vcf: Any,
    distance_matrix: Any,
    datasets: Any,
    metadata: Any,
    name: str | None,
    metadata_id_column: str | None,
) -> list[dict[str, Any]]:
    """Normalize either a single input or a list of selectable datasets."""
    single_inputs = sum(value is not None for value in (fasta, vcf, distance_matrix))
    if datasets is not None:
        if single_inputs or metadata is not None or name is not None:
            raise ValueError(
                "Use either datasets or a single input with metadata/name, not both."
            )
        if isinstance(datasets, (str, bytes)) or not isinstance(datasets, Sequence):
            raise TypeError("datasets must be a sequence of dataset mappings.")
        result = []
        for index, descriptor in enumerate(datasets, start=1):
            if not isinstance(descriptor, Mapping):
                raise TypeError(f"Dataset {index} must be a mapping.")
            allowed = {
                "name",
                "fasta",
                "vcf",
                "distance_matrix",
                "distanceMatrix",
                "metadata",
                "metadata_id_column",
            }
            unknown = set(descriptor) - allowed
            if unknown:
                keys = ", ".join(sorted(map(str, unknown)))
                raise ValueError(f"Dataset {index} has unsupported keys: {keys}.")
            input_fields = [
                key
                for key in ("fasta", "vcf", "distance_matrix", "distanceMatrix")
                if descriptor.get(key) is not None
            ]
            if len(input_fields) != 1:
                raise ValueError(
                    f"Dataset {index} must provide exactly one input format."
                )
            values = {
                "fasta": descriptor.get("fasta"),
                "vcf": descriptor.get("vcf"),
                "distance_matrix": descriptor.get(
                    "distance_matrix", descriptor.get("distanceMatrix")
                ),
            }
            if input_fields[0] == "distanceMatrix":
                values["distance_matrix"] = descriptor["distanceMatrix"]
            result.append(
                _dataset(
                    name=descriptor.get("name") or f"Dataset {index}",
                    **values,
                    metadata=descriptor.get("metadata"),
                    metadata_id_column=descriptor.get("metadata_id_column"),
                )
            )
        return result
    if single_inputs == 0:
        if metadata is not None or name is not None or metadata_id_column is not None:
            raise ValueError(
                "metadata, name, or metadata_id_column requires a dataset."
            )
        return []
    if single_inputs != 1:
        raise ValueError("Provide exactly one of fasta, vcf, or distance_matrix.")
    if metadata is None and metadata_id_column is not None:
        raise ValueError("metadata_id_column requires metadata.")
    return [
        _dataset(
            name=name,
            fasta=fasta,
            vcf=vcf,
            distance_matrix=distance_matrix,
            metadata=metadata,
            metadata_id_column=metadata_id_column,
        )
    ]


def _safe_json(value: Any) -> str:
    """Serialize a value safely for an inline HTML script element."""
    try:
        serialized = json.dumps(
            value,
            ensure_ascii=True,
            allow_nan=False,
            separators=(",", ":"),
        )
    except (TypeError, ValueError) as error:
        raise ValueError(f"Widget data is not JSON serializable: {error}") from error
    return (
        serialized.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _script_safe(content: str) -> str:
    """Escape a script-closing token before inlining trusted bundled JavaScript."""
    return re.sub(r"</script", r"<\/script", content, flags=re.IGNORECASE)


class MsnWidget:
    """A self-contained interactive minimum spanning network display.

    The JavaScript widget runs in the browser. Toolbar interactions do not
    update Python objects; use its browser interface to inspect or export a
    network.

    Attributes:
        width: Validated CSS width of the display.
        height: Validated CSS height of the display.
    """

    def __init__(
        self,
        datasets: list[dict[str, Any]],
        options: dict[str, Any],
        width: str,
        height: str,
    ) -> None:
        self._datasets = datasets
        self._options = options
        self.width = width
        self.height = height
        self._temp_path: Path | None = None

    def _document(self) -> str:
        """Build a full page containing the local widget assets and data."""
        widget_id = f"msnwidget-{uuid.uuid4().hex}"
        css = re.sub(r"</style", r"<\/style", get_css_content(), flags=re.IGNORECASE)
        javascript = _script_safe(get_js_content())
        datasets_json = _safe_json(self._datasets)
        options_json = _safe_json(self._options)
        width = html.escape(self.width, quote=True)
        height = html.escape(self.height, quote=True)
        return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Minimum Spanning Network</title>
  <style>
    html, body {{ width: 100%; height: 100%; margin: 0; }}
    body {{ overflow: hidden; }}
    #{widget_id} {{ position: relative; width: {width}; height: {height}; }}
    #{widget_id}-error {{ color: #842029; background: #f8d7da; padding: 0.75rem; }}
    {css}
  </style>
</head>
<body>
  <main id="{widget_id}" aria-label="Interactive minimum spanning network"></main>
  <div id="{widget_id}-error" role="alert" hidden></div>
  <script>{javascript}</script>
  <script>
    (() => {{
      const host = document.getElementById("{widget_id}");
      const errorBox = document.getElementById("{widget_id}-error");
      const showError = (error) => {{
        errorBox.textContent = "Could not render the minimum spanning network: " +
          (error && error.message ? error.message : String(error));
        errorBox.hidden = false;
      }};
      try {{
        const widget = window.msnwidget.msnWidget(
          host,
          {datasets_json},
          {options_json}
        );
        if (widget && widget.ready && typeof widget.ready.catch === "function") {{
          widget.ready.catch(showError);
        }}
      }} catch (error) {{
        showError(error);
      }}
    }})();
  </script>
</body>
</html>"""

    def _repr_html_(self) -> str:
        """Return an isolated iframe representation for Jupyter front-ends."""
        document = self._document()
        srcdoc = html.escape(document, quote=True)
        title = html.escape("Interactive minimum spanning network", quote=True)
        return (
            f'<iframe title="{title}" '
            f'style="display:block;width:{html.escape(self.width, quote=True)};'
            f'height:{html.escape(self.height, quote=True)};border:0" '
            f'srcdoc="{srcdoc}"></iframe>'
        )

    def to_html(self) -> str:
        """Return a complete standalone HTML document with inline assets."""
        return self._document()

    def save(self, path: str | Path) -> Path:
        """Save the complete offline-capable widget page to ``path``."""
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(self.to_html(), encoding="utf-8")
        return output

    def show(self) -> Path:
        """Save a temporary standalone page and open it in the default browser.

        Returns:
            Path to the temporary HTML file.
        """
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".html",
            prefix="msnwidget_",
            delete=False,
            encoding="utf-8",
        ) as file:
            file.write(self.to_html())
            self._temp_path = Path(file.name)
        webbrowser.open(self._temp_path.as_uri(), new=2)
        return self._temp_path


def _in_jupyter() -> bool:
    """Return whether this function is running in a Jupyter kernel."""
    try:
        from IPython import get_ipython
    except ImportError:
        return False
    shell = get_ipython()
    return shell is not None and hasattr(shell, "kernel")


def msn_widget(
    *,
    fasta: str | Path | None = None,
    vcf: str | Path | None = None,
    distance_matrix: str | Path | Mapping[str, Any] | None = None,
    datasets: Sequence[Mapping[str, Any]] | None = None,
    metadata: Any = None,
    metadata_id_column: str | None = None,
    name: str | None = None,
    width: str | int | float = "100%",
    height: str | int | float = "600px",
    open_browser: bool | None = None,
    options: Mapping[str, Any] | None = None,
) -> MsnWidget:
    """Create an interactive minimum spanning network widget.

    Inputs may be FASTA text or a ``Path``, VCF text or a ``Path``, or a
    distance-matrix JSON string, mapping, or ``Path``. Provide at most one
    input format. ``datasets`` is a sequence of independently selectable
    dataset mappings, each with a ``name`` and one input format. For all
    supported inputs, omit the data arguments to create an uploadable widget.

    Args:
        fasta: Aligned FASTA text or a path to a UTF-8 FASTA file.
        vcf: VCF text or a path to an uncompressed UTF-8 VCF file.
        distance_matrix: Matrix mapping/JSON text or a path to a JSON file.
        datasets: Multiple selectable dataset mappings. Each mapping uses
            ``fasta``, ``vcf``, or ``distance_matrix`` and may include
            ``metadata`` and ``metadata_id_column``.
        metadata: Optional pandas DataFrame, CSV/TSV text or path, or a
            sequence of metadata row mappings. IDs come from ``id`` or
            ``sample_id`` unless explicitly selected.
        metadata_id_column: Name of the metadata field containing sample IDs.
        name: Display name for the single input dataset.
        width: CSS width of the widget (for example ``"100%"``).
        height: CSS height of the widget (for example ``"600px"``).
        open_browser: Open a temporary page outside Jupyter. ``None`` opens
            outside a Jupyter kernel and does not open a browser inside one.
        options: Options forwarded to the JavaScript widget, such as
            ``{"colorBy": "population", "algorithm": "prim"}``.

    Returns:
        A display object supporting Jupyter display, ``to_html()``, ``save()``,
        and ``show()``.

    Raises:
        TypeError: If public arguments have unsupported types.
        ValueError: If inputs conflict or metadata cannot be normalized.
        FileNotFoundError: If a provided input path does not exist.

    Examples:
        >>> widget = msn_widget(fasta=">a\\nACGT\\n>b\\nACGA", open_browser=False)
        >>> html = widget.to_html()
    """
    if open_browser is not None and not isinstance(open_browser, bool):
        raise TypeError("open_browser must be True, False, or None.")
    if options is not None and not isinstance(options, Mapping):
        raise TypeError("options must be a mapping of JavaScript widget options.")
    if metadata_id_column is not None and not isinstance(metadata_id_column, str):
        raise TypeError("metadata_id_column must be a string or None.")
    if name is not None and not isinstance(name, str):
        raise TypeError("name must be a string or None.")

    normalized = _normalise_datasets(
        fasta=fasta,
        vcf=vcf,
        distance_matrix=distance_matrix,
        datasets=datasets,
        metadata=metadata,
        name=name,
        metadata_id_column=metadata_id_column,
    )
    safe_options = _json_value(dict(options or {}))
    if not isinstance(safe_options, dict):
        raise TypeError("options must contain JSON-compatible key-value pairs.")
    if "offline" in safe_options:
        raise ValueError(
            "The pinned msnwidget build is self-contained and has no 'offline' option."
        )
    widget = MsnWidget(
        datasets=normalized,
        options=safe_options,
        width=_css_dimension(width, "width"),
        height=_css_dimension(height, "height"),
    )
    should_open = not _in_jupyter() if open_browser is None else open_browser
    if should_open:
        widget.show()
    return widget
