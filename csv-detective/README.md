# CSV Detective

Discover what is unusual in a CSV file, see why it might matter, and get questions worth asking.

Python and Pandas calculate every figure. An optional language model may rephrase a finding. It does not calculate, and a sentence that introduces a number which is not in the finding is discarded. The default run uses no model.

## Install

```bash
cd csv-detective
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` only if you want the optional xAI explanation. The key is `XAI_API_KEY`. The model id is `grok-4.7` and the base URL is `https://api.x.ai/v1`.

## Use

```bash
python csv_detective.py inspect examples/sales/sales.csv
python csv_detective.py analyze examples/sales/sales.csv --no-llm
python csv_detective.py analyze examples/sales/sales.csv --date-column date --target-column revenue --group-column region --format json
python csv_detective.py compare examples/compare/january.csv examples/compare/february.csv --key id
python csv_detective.py report --session latest
python csv_detective.py discard --session latest
python csv_detective.py evaluate examples/manifest.json
```

`--no-llm` forces the deterministic wording even when `CSV_DETECTIVE_PROVIDER=xai`. Outlier methods are `iqr` (the default), `zscore`, `modified_zscore`, and `all`. `--correlation-threshold`, `--rare-threshold`, and `--missing-threshold` change those cutoffs. `--export-outliers` and `--export-issues` write CSV files. The source CSV is never modified.

Row numbers are the line numbers in the file. The header is line 1, so the first data row is line 2. In the sales sample, the January 7 record is row 8.

## What the sales sample shows

The checked-in report in `examples/sales/analysis.md` was produced by `analyze --no-llm`, not written by hand.

- `units` 100 on row 8 is outside the IQR fence. The median is 10.
- `revenue` 1000 on the same row is outside the IQR fence. The median is 100.
- Pearson correlation of `units` and `revenue` is 1 on 8 pairs, and the ratio is 10 in this file. That does not establish causation.
- Eight dated rows are below the 12-row minimum, so the report refuses a trend conclusion.

## Layout

`src/csv_detective/` holds ingestion, profiling, quality checks, statistics, trends, findings, explanations, comparison, reports, and session storage. `csv_detective.py` and `cli.py` both start the Typer app.

Read [STATISTICAL_METHODS.md](STATISTICAL_METHODS.md) for the formulas and [DATA_PRIVACY.md](DATA_PRIVACY.md) for what stays on the machine.
