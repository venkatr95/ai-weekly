# Architecture

CSV Detective separates calculation from wording. Detectors in `quality/`, `statistics/`, and `trends/` produce findings. `ai/` may replace an explanation after a number check. It cannot change ranks, rows, or calculated values.

## Layout

```text
src/csv_detective/
  cli.py                 Typer commands
  pipeline.py            analyze, inspect, compare
  config.py              thresholds and environment
  evaluation.py          labeled manifest scores
  ingestion/             encoding, delimiter, CSV load, duplicate headers
  profiling/             types, identifiers, column and dataset profiles
  quality/               missing, duplicates, types, categories, ranges
  statistics/            descriptive stats, three outlier methods, correlation
  trends/                dates, aggregation, period change, short-history gate
  findings/              builder, row numbers, priority
  ai/                    prompts, xAI transport, faithfulness, questions
  comparison/            schema, distributions, keyed or content row match
  reporting/             Markdown, JSON, CSV exports
  storage/               SQLite index and one JSON file per session
  schemas/               Pydantic models, extra fields forbidden
```

`csv_detective.py` and `cli.py` add `src/` to the path.

## Data flow

```text
CSV bytes
  -> decode and parse, keeping the start line of each record
  -> type inference and profile
  -> quality checks on every loaded row
  -> outliers, correlations, and trends
  -> deterministic rank
  -> questions
  -> optional explanation rewrite
  -> Markdown or JSON
```

`--sample-size` draws the statistical checks from a seeded sample. Quality counts still use every loaded row. `--max-rows` stops the load and records the remainder.

## Row identity

The internal column `__csv_line__` is the 1-based line number from the file. Filtering and sampling do not renumber it. Reports do not show that column as data.

## What the model sees

The request body is the finding records: ids, methods, parameters, calculated values, limitations, and at most 20 row numbers. Raw CSV text is not included. `store` is false. If the provider fails, the deterministic explanation remains and the report says the model text was not used.
