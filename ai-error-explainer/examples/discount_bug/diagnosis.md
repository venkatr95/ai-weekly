# Diagnosis report

Session: `20261129T183108Z-10b469de`
Project: `D:\sw\ai-weekly\ai-error-explainer\examples\discount_bug`
Generated: 2026-11-29T18:31:10+00:00

## Failure summary

Subtract the percentage amount from the original value.

Classification: `assertion`
Exception: `AssertionError`
Test: `tests/test_discount.py::test_calculate_discount`
Related failures: `tests/test_discount.py::test_zero_discount_keeps_the_price`

## Relevant traceback frames

- `tests/test_discount.py:5`
  `assert calculate_discount(100, 20) == 80`

## Root cause

Status: `confirmed`
Confidence label: confirmed. This is not a probability.

calculate_discount calculates the discount amount rather than the price after applying the discount. The failing inputs produce 20.0, and the test expects 80.

Execution path:

The failing test reaches calculate_discount(100, 20) in discount.py.

Facts:

- The failure reports AssertionError: assert 20.0 == 80
- The test calls calculate_discount(100, 20) and expects 80.
- Reading calculate_discount returns 20.0 for those inputs.

Assumptions:

- The failing test is the behavior the change should restore.
- A single example can rule out edits that do not fit it, and it cannot prove the edit is unique.

## Evidence

### E1 `discount.py:1-2`

This is the definition of calculate_discount.

```python
def calculate_discount(price, discount):
    return price * discount / 100
```

### E2 `tests/test_discount.py:4-5`

This test states the expected behavior.

```python
def test_calculate_discount():
    assert calculate_discount(100, 20) == 80
```

## Proposed patch

Subtract the percentage amount from the original value.

```diff
--- a/discount.py
+++ b/discount.py
@@ -1,2 +1,2 @@
 def calculate_discount(price, discount):
-    return price * discount / 100
+    return price - price * discount / 100
```

## Why this patch

calculate_discount calculates the discount amount rather than the price after applying the discount. The failing inputs produce 20.0, and the test expects 80.

Patch risks:

- The edit was checked against the failing example.
- A passing targeted test does not show that every caller still behaves as intended.
- The diff adds 1 line(s) and removes 1 line(s).

## Patch application

Patch status: `applied`.
Verification: the targeted test passed after the patch was applied in the isolated workspace.

## Test commands

- `pytest tests/test_discount.py -q`
- `pytest tests/test_discount.py::test_calculate_discount -q --tb=short`
- `pytest tests/test_discount.py -q --tb=line -k "not test_calculate_discount"`

## Test results

Verification scope: `regression`.

### Baseline

#### baseline

Command: `pytest tests/test_discount.py -q`
Status: `failed`
Exit code: 1
Duration: 1.094s
Counts: passed=unknown, failed=2, skipped=unknown

```text
FF                                                                       [100%]
================================== FAILURES ===================================
___________________________ test_calculate_discount ___________________________

    def test_calculate_discount():
>       assert calculate_discount(100, 20) == 80
E       assert 20.0 == 80
E        +  where 20.0 = calculate_discount(100, 20)

tests\test_discount.py:5: AssertionError
_____________________ test_zero_discount_keeps_the_price ______________________

    def test_zero_discount_keeps_the_price():
>       assert calculate_discount(50, 0) == 50
E       assert 0.0 == 50
E        +  where 0.0 = calculate_discount(50, 0)

tests\test_discount.py:9: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_discount.py::test_calculate_discount - assert 20.0 == 80
FAILED tests/test_discount.py::test_zero_discount_keeps_the_price - assert 0....
2 failed in 0.14s
```

### After the patch

#### targeted

Command: `pytest tests/test_discount.py::test_calculate_discount -q --tb=short`
Status: `passed`
Exit code: 0
Duration: 0.797s
Counts: passed=1, failed=unknown, skipped=unknown
PASSED pytest tests/test_discount.py::test_calculate_discount -q --tb=short

```text
.                                                                        [100%]
1 passed in 0.02s
```

#### regression

Command: `pytest tests/test_discount.py -q --tb=line -k "not test_calculate_discount"`
Status: `passed`
Exit code: 0
Duration: 0.781s
Counts: passed=1, failed=unknown, skipped=unknown
PASSED pytest tests/test_discount.py -q --tb=line -k "not test_calculate_discount"

```text
.                                                                        [100%]
1 passed, 1 deselected in 0.02s
```


## Remaining risks

- Workspace mode copies the project and runs the command with a timeout and a scrubbed environment. It is not a security sandbox. Network access is not blocked in this mode.
- CPU and memory caps are not enforced for workspace mode on Windows.
- A passing targeted test does not show that the rest of the project is free of regressions.
- A passing test suite does not prove the bug is completely fixed.
- The edit was checked against the failing example.
- A passing targeted test does not show that every caller still behaves as intended.
- The diff adds 1 line(s) and removes 1 line(s).

## Unresolved questions

None recorded.

## Reproducibility

- Python 3.12.10
- Platform: Windows-10-10.0.19045-SP0
- pytest: 8.4.0
- Execution mode: workspace
- Isolation: workspace_copy
- EXPLAINER_PROVIDER=heuristic
- XAI_MODEL=grok-4.7
- XAI_API_KEY=unset
- Workspace mode copies the project and runs the command with a timeout and a scrubbed environment. It is not a security sandbox. Network access is not blocked in this mode.
- CPU and memory caps are not enforced for workspace mode on Windows.
- A passing targeted test does not show that the rest of the project is free of regressions.
- A passing test suite does not prove the bug is completely fixed.
- Project revision: not a git root
- Indexed Python files: 2
- Patch sha256: `1833d03f73d3cd0925ff18a3837c69cf723fc99c097249812c002ffe7dcc3d34`
