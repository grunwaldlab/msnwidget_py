"""Synthetic example data distributed with msnwidget-py."""

from importlib.resources import files
from pathlib import Path

_DATASETS = {
    "fasta": "samples.fasta",
    "vcf": "variants.vcf",
    "matrix": "distances.json",
    "metadata": "metadata.tsv",
}


def example_data(name: str | None = None) -> Path | None:
    """Return a packaged synthetic example file.

    Args:
        name: One of ``"fasta"``, ``"vcf"``, ``"matrix"``, or ``"metadata"``.
            When omitted, print available names and return ``None``.

    Returns:
        Path to the requested bundled file, or ``None`` when listing examples.

    Raises:
        ValueError: If ``name`` is not an available example.
    """
    if name is None:
        print("Available examples: " + ", ".join(sorted(_DATASETS)))
        return None
    try:
        filename = _DATASETS[name]
    except KeyError as error:
        choices = ", ".join(sorted(_DATASETS))
        raise ValueError(
            f"Unknown example {name!r}. Choose from: {choices}."
        ) from error
    resource = files(__package__).joinpath(filename)
    return Path(str(resource))
