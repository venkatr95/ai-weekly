# Implementation plan

Version 1 is the tree in this directory.

## Phase 1 — Ingestion and profiling

Done. The loader decodes UTF-8, then cp1252, then Latin-1, sniffs the delimiter, preserves quoted commas and newlines, and reports malformed rows. Profiles classify columns and keep identifier columns out of numeric analysis.

## Phase 2 — Data quality

Done. Missing rates, co-missing patterns, duplicate rows, duplicate keys, mixed types, category case and whitespace, similar labels, and configured range checks are findings.

## Phase 3 — Statistics

Done. Descriptive statistics, IQR, z-score, modified z-score, and a small set of correlations are calculated in Python. Method disagreement is a finding when `--outlier-method all` is used.

## Phase 4 — Trends and groups

Done. Date coverage, duplicate timestamps, daily gaps, and a 12-row gate are implemented. Below that gate the report does not call a change a trend. `--group-column` with `--target-column` compares group means.

## Phase 5 — Explanations and questions

Done. Heuristic text is the default. The xAI path sends finding JSON only and drops an explanation that introduces a new number. Questions cite finding ids and columns that exist.

## Phase 6 — Reports and comparison

Done. Markdown and JSON come from one model. Outlier and quality CSV exports are optional. Sessions live under `--session-dir`. `compare` needs `--key` for row identity.

## Phase 7 — Evaluation

Done. `examples/manifest.json` labels the sales, customer, and inventory files. `evaluate` scores recall, precision where a column is closed, numerical checks, trend method, faithfulness, a second run, and question references.

## Deferred

Excel and database connectors, dashboards, forecasting, automated cleaning, natural-language SQL, joins, and streaming.
