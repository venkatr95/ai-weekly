# Evaluation

The fixtures under `examples/` are small projects with a known bug. `examples/manifest.json` records the expected status, whether a patch should exist, and a snippet the diff must contain. `cli.py evaluate` runs each fixture in a workspace, applies the patch, reruns tests, and scores the report.

```powershell
cd ai-error-explainer
.\.venv\Scripts\python cli.py evaluate
```

Sessions for that command go to `.ai-error-explainer/evaluation` inside the project unless you pass `--session-dir`. That directory is gitignored. The fixture sources are not modified. The pytest suite checks those sources before and after a full evaluation run.

## Fixtures

| Id | Expected status | What it checks |
|---|---|---|
| discount | confirmed | Discount amount versus price after discount. Both tests in the file should pass. |
| operator_swap | confirmed | `total - count` where the average should divide. |
| wrong_conditional | confirmed | A passing score takes the fail branch. |
| missing_return | confirmed | A computed sum falls off the end of the function. |
| wrong_default | confirmed | Default base `10` versus the test's expected base `5`. |
| off_by_one | confirmed | `items[: n - 1]` versus `items[:n]`. An identity `* 1` must not win. |
| data_transform | confirmed | `upper` where the test expects `lower`. |
| type_mismatch | confirmed | `int + str`. Only the integer side is wrapped in `str()`. |
| swallowed_exception | confirmed | `ValueError` is caught and the test expects it to propagate. |
| missing_import | confirmed | `math.pi` used without `import math`. |
| async_bug | confirmed | `asyncio.run` receives a plain return value. |
| regression_risk | possible, not verified | A constant that satisfies `scale(4) == 8` breaks `scale(4) == 5`. |
| missing_dependency | unknown, no patch | `definitely_missing_pkg_aee` is not installed and must not be installed. |
| unknown_failure | unknown, no patch | `ERROR: the remote worker disconnected` names no test and no function. |

`examples/discount_bug/failure.txt` is pytest output captured from that project. `examples/discount_bug/diagnosis.md` is a report from `diagnose --execution workspace --auto-apply`, not a hand-written success.

## Metrics

| Metric | How it is scored |
|---|---|
| Diagnosis accuracy | `diagnosis.status` equals the manifest. |
| Evidence | Cited excerpts must equal the file on disk. A mismatch drops the evidence. |
| Patch applicability | The diff applies, and every required snippet is present. |
| Targeted pass | Used inside the status rule. A pass alone does not count when the manifest expects `possible` or `unknown`. |
| Regression | A failed neighbor blocks `confirmed`. The scale fixture expects that outcome. |
| Minimality | Any patch that names a test file fails the patch check. |
| Abstention | `missing_dependency` and `unknown_failure` must propose no patch. |
| Reproducibility | The report stores the Python version, platform, pytest version, declared dependency requirements, command, start time, exit code, and patch hash. |

The percentage of tests made green is not the objective. A diff that changes an assertion, deletes a test, or only fits one contradictory example does not count as a successful fix.

## What is not claimed

The interpreter checks a single call. It does not execute the project. A `confirmed` label means the recorded targeted command exited 0 and the recorded regression commands did not fail. It does not mean the bug is gone from every caller, and it does not mean a full suite was run unless `verification_scope` is `full`.
