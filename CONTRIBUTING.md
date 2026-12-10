# Contributing

Thanks for contributing to `msnwidget-py`.

## Development setup

Python 3.10 or later, Hatch, Quarto, and a Chromium browser are used by the
development and documentation workflows.

```bash
python -m pip install hatch
hatch run test
hatch run lint
hatch run playwright install chromium
hatch run all
```

To build the API reference and website locally:

```bash
hatch run docs:build
```

## Updating the JavaScript widget

The Python package vendors the UMD, stylesheet, upstream build manifest, and
third-party notices. Build and verify the upstream library in the sibling
`msnwidget/msnwidget/` repository first. Then update the assets with
`python scripts/update_js_assets.py --source ../msnwidget/msnwidget` and run
`hatch run check-assets`, browser tests, package builds, and documentation
tests. Never point the Python package at a floating CDN URL.

## Pull requests

Include tests for user-visible behavior and update the documentation and
changelog for public API or feature changes. Do not commit generated
`docs/_site/`, test reports, or local environment files. Do not publish this
package to PyPI.
