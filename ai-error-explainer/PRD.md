# AI Error Explainer — product requirements

**Project name:** `ai-error-explainer`

**Tagline:** From failing test to reproducible diagnosis and a verified minimal fix.

## 1. Product overview

AI Error Explainer is a Python debugging assistant. It takes a failed test, a stack trace, and the relevant source, then produces an evidence-based diagnosis and a minimal proposed patch.

It has to connect the diagnosis to the actual failure, make changes in an isolated workspace, and run the relevant tests. It distinguishes:

- a confirmed root cause supported by code and test evidence
- a likely root cause that still needs verification
- multiple plausible causes
- an insufficiently understood failure

It must not claim a fix works unless the relevant tests ran successfully.

## 2. Problem

Debugging a failing test means reading the traceback, finding the application code, understanding the test, tracing values, choosing a small change, applying it, and rerunning tests. A generic assistant can suggest a plausible fix, misunderstand the traceback, edit unrelated code, or claim success without running anything.

This tool makes that workflow reproducible. The defining promise is not "AI fixes your bugs." It is that the tool proposes a fix and shows the evidence that it works.

## 3. Goals

### Primary

- Accept Python stack traces and failing pytest output.
- Inspect the relevant project files.
- Identify the most likely root cause.
- Explain the failure in plain language.
- Suggest a minimal patch.
- Apply patches only in an isolated working copy.
- Run the failing test and relevant regression tests.
- Report actual results and the remaining uncertainty.

### Secondary

- Several failures in one run, and related node ids that may share a cause.
- A reproducible debugging report.
- A before-and-after comparison of test results.
- A CLI and a Python API.

### Non-goals for v1

- Languages other than Python.
- Modifying the user's original working tree.
- Deploying code or opening pull requests.
- Installing arbitrary dependencies.
- Treating a green suite as proof the bug is gone.
- Replacing code review.

## 4. Users

Python developers debugging failing tests, junior developers learning tracebacks, teams looking at recurring failures, contributors in an unfamiliar repository, and people building AI-assisted workflows.

## 5. Experience

### Input

```bash
python ai_error_explainer.py diagnose \
  --project ./sample_project \
  --traceback ./failure.txt \
  --test-command "pytest tests/test_users.py -q"
```

A test command alone is also valid. With `--execution workspace` or `--execution docker`, the tool runs it and captures the failure. The default execution mode runs nothing.

### Output

1. Failure summary.
2. Relevant traceback frames.
3. Likely root cause.
4. Supporting code evidence.
5. Proposed minimal patch.
6. Why the patch addresses the failure.
7. Test results.
8. Remaining risks and questions.

## 6. Demonstration

`examples/discount_bug` is the sample. The function returns `price * discount / 100`. The test expects `calculate_discount(100, 20) == 80`. The checked-in `diagnosis.md` comes from running the tool, not from a hardcoded pass. The root cause in that report is that the function calculates the discount amount rather than the price after the discount. The isolated patch is `return price - price * discount / 100`. The baseline command failed. The targeted rerun and the other test in the file passed. The original `discount.py` is unchanged.

## 7. Functional requirements

### FR-01 Project inspection

Accept a project root. Index Python and test files. Respect `.gitignore` and skip `.git/`, `.venv/`, `venv/`, `__pycache__/`, `.pytest_cache/`, `dist/`, `build/`, and `node_modules/`. Notice `pyproject.toml` and `requirements.txt`. Detect pytest when tests or config say so.

### FR-02 Failure capture

Accept pasted traces, failure files, and output from a test command. Capture pytest failures, assertions, import errors, type errors, attribute errors, key errors, index errors, and common environment errors. Keep the exception type, message, paths, line numbers, frames, assertion details, stdout, stderr, the test id, and the exit code. Preserve the original output.

### FR-03 Classification

Categories: assertion, runtime, import, dependency, configuration, data, async, environment, unknown. The category guides the search. It is not the root cause.

### FR-04 Relevant code

Resolve traceback paths, read the surrounding source, read the failing test, and follow project calls using the AST and a symbol index. Use the model to interpret gathered evidence, not to guess the tree.

### FR-05 Root cause

Produce a summary, a cause, an execution path, source references, facts, assumptions, alternatives, and a status of `confirmed`, `likely`, `possible`, or `unknown`. The confidence field repeats that label. It is not a probability.

### FR-06 Patch generation

Prefer the smallest change that addresses the cause. Keep the local style. Do not refactor. Do not edit tests to make them pass. Explain the patch, name the files, validate that it applies, and keep the original source. The patch is reviewable before it is applied.

### FR-07 Isolated application

Copy the project or use a temp workspace. Never silently modify the original. Record file hashes or the git revision when the project root is its own git repo. Keep the diff. `discard` removes the workspace. Application requires `apply` or the documented `--auto-apply` flag.

### FR-08 Controlled execution

Configurable timeout, captured stdout and stderr, exit codes, and resource limits where the mode supports them. Do not pass secret environment variables. Do not install dependencies. Say when isolation is incomplete. A subprocess timeout is not a sandbox. Docker is the stronger mode. If it is unavailable, do not silently run on the host.

### FR-09 Verification

Reproduce the failure, apply the patch, rerun the failing test, run related tests, and optionally run the suite. Statuses: `passed`, `failed`, `timed_out`, `not_run`, `environment_error`. Never call a patch verified if the command did not succeed. State the scope. A targeted pass is not a regression-free project.

### FR-10 Report

Markdown and JSON with project metadata, classification, the failure, frames, the cause, evidence, the patch, application status, commands, results, exit codes, risks, and open questions.

### FR-11 Reproducibility

Record Python version, operating system, pytest version, declared dependency requirements with their version specifiers, the test command, each command's start time, configuration names without secret values, file hashes or revision, the patch hash, and the results.

## 8. CLI

Typer commands: `inspect`, `diagnose`, `propose-fix`, `apply`, `verify`, `report`, `discard`, and `evaluate`.

Options: `--project`, `--traceback`, `--test-command`, `--test-target`, `--timeout`, `--max-files`, `--auto-apply`, `--no-patch`, `--format` (`markdown` or `json`), `--provider`, `--model`, `--verbose`, `--execution` (`none`, `workspace`, `docker`), `--session-dir`, and `--scope` (`targeted`, `regression`, `full`).

A user-supplied test command never runs on the host unless an execution mode was selected.

## 9. Stack

Python 3.11+, Typer, Pydantic, the standard-library AST, pytest, `difflib`, `subprocess`, optional Docker, a provider abstraction, SQLite plus session files, and logging.

The LLM proposes and explains. Python validates diffs and owns test results.

## 10. Data models

Pydantic models: `Failure`, `CodeEvidence`, `Diagnosis`, `ProposedPatch`, `TestExecutionResult`, `ProjectMetadata`, `EnvironmentInfo`, and `DiagnosisReport`. Enums cover the cause status, the failure category, and the test status. Extra fields are rejected. `verified` and `confirmed` require a targeted result that passed with exit code 0 and no regression result that failed.

## 11. Safety

See [SECURITY.md](SECURITY.md). Isolated workspaces, no secrets in child environments, timeouts, path checks on patches, an audit trail in the session, and explicit approval before a patch is applied. Docker uses a non-privileged, network-none, capability-dropped container. Containers are not a complete boundary. If that isolation is missing, the tool stays in diagnosis-only mode or reports the error. It does not quietly run the project on the host.

## 12. Testing and evaluation

Unit tests cover parsing, classification, AST edits, patch rejection, report wording, and execution limits. Integration tests diagnose the fixture set, including a patch that fixes one test and breaks another, a missing dependency, and an unknown failure. See [EVALUATION.md](EVALUATION.md). Editing a test does not count as a fix.

## 13. Acceptance

The CLI accepts a project and a traceback or a test command. It parses frames, classifies common failures, and writes an evidence-backed diagnosis with an honest status. It generates a minimal diff, validates it, and applies it only in a workspace. It reruns the original test and related tests, reports exit codes, and marks incomplete verification. It writes Markdown and JSON. It does not claim a pass without execution. Unit and integration tests, security notes, and the discount demonstration are in the tree.

## 14. Documentation

`README.md`, this `PRD.md`, `ARCHITECTURE.md`, `IMPLEMENTATION_PLAN.md`, `SECURITY.md`, `EVALUATION.md`, `CONTRIBUTING.md`, `.env.example`, and `examples/`.

## 15. v1 boundary

Python, pytest, local directories, one diagnosis and one patch per session, unified diffs, Docker when available, targeted verification, Markdown and JSON. Multi-language support, IDE plugins, pull requests, dependency upgrades, multi-agent loops, and cloud execution are out of scope.
