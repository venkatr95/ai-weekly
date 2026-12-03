# Architecture

AI Error Explainer separates three jobs. Python code gathers evidence and runs commands. A bounded interpreter proposes one small edit. An optional model may rewrite prose. The model never supplies exit codes, and a report cannot say `confirmed` or `verified` unless the stored test results support that claim.

## Layout

```text
src/ai_error_explainer/
  cli.py                 Typer commands
  pipeline.py            inspect, diagnose, propose, apply, verify, discard
  config.py              heuristic by default, optional xAI settings
  providers.py           Responses API prose rewrite
  security.py            env scrub, path jail, command allow-list
  evaluation.py          fixture scores
  project/               scan, gitignore, dependency requirements, hashes
  failures/              pytest and traceback parsers, categories
  analysis/              AST, symbols, evidence, interpreter, mutations
  patches/               unified diff, apply, review
  execution/             workspace copy, Docker argv, subprocess, timeouts
  verification/          targeted, regression, and full commands
  reporting/             Markdown and JSON from the same model
  storage/               SQLite index plus session files
  schemas/               Pydantic models, extra fields forbidden
```

`cli.py` and `ai_error_explainer.py` at the project root put `src/` on the path. Both call `ai_error_explainer.cli.main`.

## Data flow

```text
project + traceback or test command
        |
        v
scan files, skipping venvs, caches, and build output
        |
        v
parse the failure (live output wins when a command actually ran)
        |
        v
classify the failure (a hint, not the cause)
        |
        v
locate the test and the project function with the AST
        |
        v
propose bounded edits and keep those the interpreter can check
        |
        v
render one unified diff and validate it against the original text
        |
        v
optional: copy the project, apply the diff, rerun pytest
        |
        v
promote the status from the recorded exit codes
        |
        v
Markdown and JSON report, plus a session
```

## Diagnosis

`context_retriever` picks the test file from the node id or a test frame, then the deepest non-test frame whose function is in the symbol index. It does not execute the project while reading the test. Arguments and the expected value come from a small expression evaluator over the test AST.

`mutations.propose_edits` drafts structural edits first:

| Rank | Families |
|---|---|
| 0 | percent remainder, inverted comparison, off-by-one slice, missing return, missing import, async wrapper, swallowed exception, `str()` cast |
| 1 | method swap, operator swap, default value |
| 3 | one numeric constant |

Only the best rank is kept, at most six edits. Noise such as `* 1` or `- 0` is dropped when a cleaner edit exists. The interpreter allows a short list of stdlib modules and safe builtins. It is a filter for candidate edits, not a sandbox.

Status before any test run is `likely` when one edit remains, `possible` when several remain, and `unknown` when the failure does not identify a checkable call. A missing third-party import is `unknown` and produces no patch. The tool does not install dependencies.

After tests run, `promote_status` may raise the status to `confirmed` only when:

- the targeted command status is `passed` and the exit code is 0
- no regression command failed
- there is no alternative hypothesis
- a `constant_fit` edit also has a passing regression command

A regression failure forces `possible`. A targeted command that was not run leaves the pre-verification status, except that `confirmed` is lowered to `likely`. `DiagnosisReport` rejects `verified` or `confirmed` when those results are absent.

The confidence field copies the status word. It is a label, not a calibrated probability.

## Patches

Diffs use LF and `a/` `b/` paths relative to the project. Validation checks that the target exists in the indexed sources, the hunks match, the result parses, and the path is inside the workspace. Paths under `tests/`, `testing/`, `test_*.py`, `*_test.py`, and `conftest.py` are rejected.

`apply` and `--auto-apply` write into the session workspace. A marker file, `.ai-error-explainer-applied`, stores the patch hash so `verify` does not apply a different diff by accident. `discard` deletes that workspace and clears `verified`.

One session holds one patch. The tool does not loop over candidates. A patch that fixes the targeted test and breaks a neighbor stays applied and is reported as `possible`.

## Execution

| Mode | What runs |
|---|---|
| `none` | Nothing. This is the default. |
| `workspace` | The current interpreter, cwd set to a temp copy, timeout, scrubbed environment. |
| `docker` | `docker run --rm --network none --cpus 1.0 --memory 512m --pids-limit 128 --cap-drop ALL --security-opt no-new-privileges --read-only` with a tmpfs on `/tmp` and the workspace mounted at `/work`. |

Commands must be a single `pytest` or `python` invocation. `pytest ...` is rewritten to `{sys.executable} -m pytest ...`. Shell operators and installers are rejected. If Docker is requested and `docker version` fails, the tool raises `IsolationError` and does not run the command on the host.

The copied tree skips `.git`, `.venv`, `venv`, caches, build outputs, and the destination directory itself so a session folder inside the project cannot be copied into itself.

Environment variables whose names contain `KEY`, `TOKEN`, `SECRET`, `PASSWORD`, `CREDENTIAL`, `PASSWD`, or `AUTH` are removed. `PYTHONPATH` is not forwarded. Reports record `XAI_API_KEY=set` or `unset`, never the value.

A subprocess timeout is implemented with `CREATE_NEW_PROCESS_GROUP` on Windows and `taskkill /F /T`. That is process control, not a security boundary.

## Models

Optional prose uses `POST {XAI_BASE_URL}/responses` with `store: false`. The default base URL is `https://api.x.ai/v1` and the default model is `grok-4.7`. Text that contains "passed" or "verified" is discarded. A model cannot set the status to `confirmed`. If the request fails, the heuristic diagnosis is kept and the report gains a limitation.

## Sessions

`SessionStore` writes `session.json`, `report.md`, `report.json`, `patch.diff`, and `failure.txt` under the session directory, and indexes them in `sessions.sqlite`. Session ids look like `YYYYMMDDTHHMMSSZ-` plus eight hex characters. `latest` reads `latest.txt`.

Git revision is recorded only when the project root itself contains `.git`. A parent repository does not count. File identity is the SHA-256 of the original bytes.

## What the report is allowed to say

Markdown prints `PASSED <command>` only when that result's status is `passed` and the exit code is 0. Every report from `diagnose` includes:

- Workspace mode is not a security sandbox, when that mode was used.
- A passing targeted test does not show that the rest of the project is free of regressions.
- A passing test suite does not prove the bug is completely fixed.
- `Tests were not executed. This report does not claim that a fix works.` when no command ran.
