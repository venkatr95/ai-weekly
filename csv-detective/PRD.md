# CSV Detective

**Tagline:** Discover what is unusual in your data, understand why it matters, and find the questions worth asking.

Python discovers and calculates. The language model explains. The report shows the evidence.

## Goals

Accept a CSV, infer column types, profile numeric, categorical, and date columns, and report quality problems, outliers, simple trends, and relationships. Every finding stores its method, parameters, calculated values, sample size, missing-data treatment, dataset fingerprint, and original CSV line numbers.

Secondary: compare two files, write Markdown and JSON, export flagged rows, sample large files, and run an interactive CLI.

## Non-goals for v1

This version does not replace a statistical analysis, edit the source file, draw a dashboard, claim causation, forecast, read Excel or databases, clean data automatically, or treat every unusual value as an error.

## Users

Business analysts, operations teams, founders, finance and sales staff, researchers, students, spreadsheet users, and developers who want a quick profile.

## Commands

```bash
python csv_detective.py analyze sales.csv --date-column order_date --target-column revenue --format markdown
python csv_detective.py inspect sales.csv
python csv_detective.py compare january.csv february.csv --key id
python csv_detective.py report --session latest
```

Options include `--delimiter`, `--encoding`, `--group-column`, `--outlier-method`, `--outlier-threshold`, `--correlation-threshold`, `--rare-threshold`, `--missing-threshold`, `--max-rows`, `--sample-size`, `--seed`, `--no-llm`, `--column-type`, `--non-negative`, `--key`, `--redact-column`, and `--export-outliers`.

## Requirements

- **FR-01.** Load one or two CSVs with Pandas after a controlled `csv` parse. Detect delimiter and encoding. Report empty files and malformed rows with line numbers and reasons. Keep original header text and rename duplicate headers. Honor missing-value markers. `--max-rows` stops the load and reports how many rows were not loaded.
- **FR-02.** Profile row count, column count, memory, duplicates, missing cells, types, and sample records. Types are numeric, categorical, boolean, datetime, text, identifier, and unknown. Identifier-like columns, including names such as `customer_id`, are not treated as measurements. `--column-type name=type` and `--date-column` override inference.
- **FR-03.** Report missing values, co-missing patterns, duplicate rows, duplicate identifiers, parse failures, mixed numeric text, case and whitespace differences, similar labels, rare categories, configured negative values, percentage ranges, and dates outside 1900-2100. A negative number is not invalid unless the column is passed to `--non-negative`.
- **FR-04.** For numeric columns store count, missing count, mean, median, sample standard deviation, min, max, range, quartiles, IQR, skewness when it is defined, and selected percentiles.
- **FR-05.** Outlier methods are IQR (default multiplier 1.5), z-score (default 3, sample standard deviation), and modified z-score (default 3.5, consistency constant 0.6745). `--outlier-method all` reports each method and adds a disagreement finding when the row sets differ. Identifiers are skipped. Small samples and zero variance are reported instead of forced flags.
- **FR-06.** Categorical columns get frequencies, rare labels, blank text, case variants, whitespace, and similar labels. Labels that only differ by a trailing letter or number, such as Product A and Product B, are not called typos.
- **FR-07.** Date columns report coverage, duplicate timestamps, calendar gaps when the median spacing is one day, and the timezone handling. A missing calendar day is not treated as a missing business event. Naive timestamps stay naive.
- **FR-08.** Pearson and Spearman correlations are limited to pairs at or above `--correlation-threshold` (default 0.7) with at least 5 complete pairs. The report keeps the strongest few, prefers a pair that includes `--target-column`, and states that correlation is not causation. A constant ratio is reported as a description of this file.
- **FR-09.** Period totals use a straight-line baseline only after 12 dated rows. Shorter history produces an `insufficient_history` finding. Seasonality is not assessed before two years of coverage. Percentage change is omitted when the earlier value is 0.
- **FR-10.** The model receives finding JSON, not the CSV. `--no-llm`, the default heuristic provider, writes the explanation from the finding. An xAI response that contains a number absent from that finding is discarded.
- **FR-11.** Questions name the finding, the columns, and the calculation that would answer them.
- **FR-12.** Each finding has a stable id, category, severity, rows, method, parameters, calculated values, sample size, missing-data treatment, and the file fingerprint. A sample records its seed.
- **FR-13.** Markdown and JSON reports share one Pydantic model. Optional CSV exports list outlier rows and quality issues. The report order is the deterministic rank.
- **FR-14.** `compare` reports schema changes, missing-rate shifts, median shifts, category-share shifts, and row differences. `--key` matches row identity. Without a key, the report says identity cannot be established and compares row contents only.

## Severity

Critical and high are reserved for integrity problems such as rejected rows, a configured business key that repeats, or a rule the user turned on. An IQR spike is high only when it is at least five times the median. It is still described as unusual, not as an error.

## Stack

Python 3.11+, Pandas, NumPy, SciPy, Typer, Pydantic, pytest. The optional model is xAI `grok-4.7` through `POST /v1/responses` with `store: false`.

## Acceptance

The CLI accepts a CSV, detects encoding and delimiter, profiles types, finds missing values and duplicates, checks type consistency, summarizes numbers, runs IQR and z-score, flags unusual categories, reads date columns, calculates correlations, and states when a trend is not supported. Findings carry their method, numbers, and file line numbers. Reports are Markdown and JSON, with and without a model. Two files can be compared. Tests and the statistical and privacy documents are in the tree.
