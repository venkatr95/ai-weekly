# Data privacy

CSV files may contain personal or financial information. The default path keeps that data on this machine.

## Local by default

`CSV_DETECTIVE_PROVIDER=heuristic` does not open a network connection. `--no-llm` forces that path even if the environment selects xAI. Parsing, statistics, and reports run in the local process.

## What an optional model receives

The xAI call is `POST https://api.x.ai/v1/responses` with `store: false`. The body contains the system instruction and the finding JSON: titles, methods, parameters, calculated values, limitations, and up to 20 row numbers. It does not contain the CSV text or the sample records. The API key is read from `XAI_API_KEY` and is never written to a report. Reports store `set` or `unset`.

If the request fails, or if a sentence contains a number that is not already on the finding, that sentence is dropped. The calculated finding remains.

## Redaction

Columns whose names contain `password`, `secret`, `ssn`, `credit_card`, `api_key`, `token`, or `authorization`, and any column passed with `--redact-column`, are marked redacted. Their values are replaced with `[redacted]` in sample records and are not sent as numbers to the model. Missingness for those columns is still counted.

## Reports and logs

A finding shows the flagged cell and its line number because that is the evidence. It does not dump every column of the row. `--show-rows` does not add a full-row dump beyond the three sample records already included in the overview. Logs record commands and counts, not cell values.

Session files under `--session-dir` (default `.sessions/`) contain the report JSON. `discard --session latest` deletes the SQLite row and the JSON file. Delete that directory to remove every stored analysis.

## Provider handling

xAI processes the finding JSON under its own terms. Do not point the tool at a confidential file with `CSV_DETECTIVE_PROVIDER=xai` unless that handling is acceptable. Use `--no-llm` when it is not.
