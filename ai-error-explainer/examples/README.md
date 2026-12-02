# Examples

These projects are supposed to fail. The explainer copies them, patches the copy, and leaves these files alone.

## discount_bug

`discount.py` returns `price * discount / 100`. The tests expect the price after the discount.

`failure.txt` is pytest `--tb=short` output from this directory. `diagnosis.md` and `diagnosis.json` were written by:

```powershell
.\.venv\Scripts\python cli.py diagnose `
  --project examples/discount_bug `
  --test-command "pytest tests/test_discount.py -q" `
  --execution workspace `
  --auto-apply
```

That run's report says the baseline failed, the isolated patch passed `test_calculate_discount`, and the other test in the file passed. The status is `confirmed`.

## fixtures

`examples/manifest.json` lists the other projects and the status each one should receive after a workspace run with `--auto-apply`. `cli.py evaluate` scores them. See [EVALUATION.md](../EVALUATION.md).

`unknown_failure` has no pytest failure to parse. `missing_dependency` imports a package that is not installed. Both should abstain. `regression_risk` has two tests that cannot be satisfied by the same one-constant edit. That patch must not be verified.
