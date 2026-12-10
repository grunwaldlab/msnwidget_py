# Agent and contributor notes

## Development

- Python source uses the `src/msnwidget_py` layout.
- Use Hatch for environment management and task execution.
- Public functions use Google-style docstrings; Ruff formatting is configured
  for 88-character lines.
- This package embeds a JavaScript widget; browser-facing behavior must be
  tested with Playwright, not inferred from HTML string tests alone.
- Do not duplicate network algorithms from the upstream JavaScript project.
- Never publish this package to PyPI unless its owner explicitly changes that
  instruction.

## Checks

```bash
hatch run all
hatch run docs:build
```

Install Playwright Chromium before browser tests:

```bash
hatch run playwright install chromium
```

## Updating JavaScript assets

Assets are pinned in `_static/` and `docs/assets/`; package builds must never
download JavaScript or invoke npm. After reviewing and building a clean
upstream commit, run:

```bash
python scripts/update_js_assets.py --source ../msnwidget/msnwidget
```

Review the upstream build manifest and generated third-party notices, then
commit the verified assets with the corresponding changelog and version
update.
