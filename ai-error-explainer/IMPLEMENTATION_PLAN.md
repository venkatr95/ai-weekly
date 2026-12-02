# Implementation plan

Version 1 is the tree in this directory. The phases below are the order the product was built in. Later phases depend on the records produced by earlier ones.

## Phase 1 — Failure ingestion

Done. The scanner indexes a project, skips virtual environments and build output, and reads dependency metadata without installing it. The traceback and pytest parsers keep the exception, frames, assertion values, node ids, and the original text. The CLI accepts `inspect` and `diagnose`.

## Phase 2 — Evidence-based analysis

Done. The AST locates the failing test and the project function. Evidence ids must match an excerpt of the file on disk. The category guides the search. The cause is `likely`, `possible`, or `unknown` until tests run. The optional xAI call rewrites prose only.

## Phase 3 — Patch generation

Done. One unified diff is produced from the highest-ranked edit that the interpreter can check. The diff is validated before it is stored. `propose-fix` and `--no-patch` leave the user's tree untouched. Test files are not valid patch targets.

## Phase 4 — Controlled execution

Done. `workspace` copies the project and runs an allow-listed command with a timeout and a scrubbed environment. `docker` builds a restricted `docker run` argv and refuses to continue when Docker is missing. `--auto-apply` and `apply` write the patch only in the session workspace.

## Phase 5 — Verification

Done. `verify --scope targeted` reruns the failing node id. `--scope regression` also runs the other tests in that file. `--scope full` also runs `pytest -q --tb=line`. Results are `passed`, `failed`, `timed_out`, `not_run`, or `environment_error`. A constant fitted to one example is not confirmed unless a neighboring test passed. A regression failure stays `possible`.

## Phase 6 — Reporting and the demonstration

Done. Markdown and JSON come from the same Pydantic report. The discount sample's report in `examples/discount_bug/diagnosis.md` was produced by executing pytest in a workspace copy. The bundled fixtures in `examples/manifest.json` are scored by `cli.py evaluate`.

## v1 scope that is present

- Python projects and pytest only
- A pasted traceback or a captured pytest failure
- AST inspection and one patch per session
- Unified diffs
- Docker isolation when Docker is available, otherwise an explicit workspace mode or diagnosis-only mode
- Targeted verification, with regression and full as extra scopes
- Markdown and JSON reports
- A Python API (`diagnose` and the session helpers) and a Typer CLI

## Deferred

- Languages other than Python
- Test runners other than pytest
- IDE extensions
- Opening pull requests or deploying
- Installing or upgrading dependencies
- Multi-agent debugging
- Repair loops that try several patches
- Cloud execution
- A calibrated probability for the confidence label
- CPU, memory, and network limits for workspace mode on Windows

## Definition of done

A developer can point the tool at a small pytest project. The tool reproduces the failure in the selected execution mode, names the relevant code, explains a cause that cites that code, proposes a minimal diff, applies it only after `--auto-apply` or `apply`, reruns the failing test and selected neighbors, and writes a report of the commands, exit codes, and remaining uncertainty.

If the cause is not supported or the tests cannot run, the report says so. The product promise is that the tool proposes a fix and shows the evidence that it works.
