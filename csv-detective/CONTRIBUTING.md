# Contributing

```bash
cd csv-detective
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python csv_detective.py evaluate examples/manifest.json
```

Tests use the local heuristic wording. They do not call xAI. A provider test injects a fake transport and checks that an invented number is discarded.

Keep new figures in the finding's `calculated_values` or `parameters` before mentioning them in an explanation. Row numbers stay on `__csv_line__`. Do not renumber after a filter.

The source CSV is read-only. Write reports only to `--output`, `--export-outliers`, `--export-issues`, or the session directory.
