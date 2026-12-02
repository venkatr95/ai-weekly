# AI Error Explainer

From failing test to reproducible diagnosis and a verified minimal fix.

AI Error Explainer reads a Python project and a pytest failure, explains the failure from the code it can see, and proposes one minimal unified diff. It applies that diff only in an isolated copy, reruns the failing test, and reports the exit codes it actually observed.

The default provider is an offline heuristic. It does not call a model and it does not need an API key. An optional xAI provider can rewrite the explanation. It cannot invent test results or mark a cause as confirmed.

## Install

Python 3.11 or newer. On this machine `python` is not on `PATH`; use the `py` launcher.

```powershell
cd ai-error-explainer
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

Create the virtual environment inside this project. Do not create one at the `ai-weekly` root.

Copy `.env.example` to `.env` only if you want the optional xAI provider. Leave `EXPLAINER_PROVIDER=heuristic` to stay offline.

## Diagnose the sample bug

`examples/discount_bug` calculates the discount amount instead of the price after the discount. The tests expect `calculate_discount(100, 20) == 80`.

```powershell
.\.venv\Scripts\python cli.py diagnose `
  --project examples/discount_bug `
  --test-command "pytest tests/test_discount.py -q" `
  --execution workspace `
  --auto-apply
```

The same command is `python ai_error_explainer.py diagnose ...`.

`--execution workspace` is required before any project command runs. The default, `--execution none`, reads a traceback and does not run the project. `--auto-apply` writes the patch into the session workspace. It does not modify `examples/discount_bug`.

A run of that command produced `examples/discount_bug/diagnosis.md` and `examples/discount_bug/diagnosis.json`. The report's own results were:

- Baseline: `pytest tests/test_discount.py -q` failed, exit code 1 (2 failed).
- Root cause: `calculate_discount` calculates the discount amount rather than the price after applying the discount. Inputs `100` and `20` produce `20.0`. The test expects `80`.
- Patch, applied only in the session workspace:

```diff
 def calculate_discount(price, discount):
-    return price * discount / 100
+    return price - price * discount / 100
```

Multiplication and division bind tighter than subtraction, so that line is the price minus the discount amount.

- Targeted rerun: exit code 0, `PASSED pytest tests/test_discount.py::test_calculate_discount -q --tb=short`
- The other test in the file: exit code 0
- Status: `confirmed`. The confidence label is the same word. It is not a probability.

`examples/discount_bug/discount.py` is still the buggy one-line return. The tool does not edit the project you point it at.

Without `--execution`, the same traceback is diagnosed and the report does not say `PASSED`:

```powershell
.\.venv\Scripts\python cli.py diagnose `
  --project examples/discount_bug `
  --traceback examples/discount_bug/failure.txt
```

## Commands

```powershell
.\.venv\Scripts\python cli.py inspect --project examples/discount_bug

.\.venv\Scripts\python cli.py diagnose --project . --traceback failure.txt
.\.venv\Scripts\python cli.py diagnose --project . --test-command "pytest tests/test_api.py -q" --execution workspace

.\.venv\Scripts\python cli.py propose-fix --session latest
.\.venv\Scripts\python cli.py apply --session latest
.\.venv\Scripts\python cli.py verify --session latest --scope targeted --execution workspace
.\.venv\Scripts\python cli.py verify --session latest --scope full --execution workspace
.\.venv\Scripts\python cli.py report --session latest --format markdown
.\.venv\Scripts\python cli.py discard --session latest

.\.venv\Scripts\python cli.py evaluate
```

`--scope` accepts `targeted`, `regression`, or `full`. `diagnose --auto-apply` reruns the failing test and the other tests in that file.

Sessions are stored under `%USERPROFILE%\.ai-error-explainer\sessions` unless you pass `--session-dir`. The original project is not the session store.

## Options

| Option | Role |
|---|---|
| `--project` | Project root |
| `--traceback` | Failure output to parse |
| `--test-command` | One `pytest` or `python` command |
| `--test-target` | Node id used when no command is given |
| `--timeout` | Seconds for each command. Default 30 |
| `--max-files` | Index cap. Default 200 |
| `--auto-apply` | Apply the patch in the isolated workspace |
| `--no-patch` | Diagnosis only |
| `--format` | `markdown` or `json` |
| `--provider` | `heuristic` (default) or `xai` |
| `--model` | xAI model. Default `grok-4.7` |
| `--execution` | `none` (default), `workspace`, or `docker` |
| `--session-dir` | Where the session is written |
| `--verbose` | Execution logs |

A test command is refused when `--execution` is `none` and there is no traceback. Docker is refused when `docker version` fails. The tool does not fall back to the host.

## Python API

```python
from pathlib import Path
from ai_error_explainer import diagnose

report = diagnose(
    Path("examples/discount_bug"),
    traceback_path=Path("examples/discount_bug/failure.txt"),
    execution="none",
)
assert report.verified is False
```

`verified` is true only when a targeted command exited 0 and no regression command failed. `Diagnosis.status` is `confirmed` only in that same situation, and a constant fitted to one example stays unconfirmed unless a neighboring test also passed.

## Tests

```powershell
cd ai-error-explainer
.\.venv\Scripts\python -m pytest
```

Run pytest from this directory. The workspace root collects other projects.

## Limits

Workspace mode is a temp copy, a scrubbed environment, and a timeout. It is not a sandbox. On Windows it does not cap CPU or memory and it does not block the network. Docker mode uses `--network none`, dropped capabilities, a memory cap, and a read-only root filesystem. The image must already contain pytest. This tool does not install packages.

A passing targeted test does not show that the rest of the project is free of regressions. A passing suite does not prove the bug is completely fixed.

See [SECURITY.md](SECURITY.md), [ARCHITECTURE.md](ARCHITECTURE.md), and [EVALUATION.md](EVALUATION.md).
