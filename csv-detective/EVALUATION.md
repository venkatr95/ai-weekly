# Evaluation

Outlier methods are scored against labeled rows. A flagged row is not ground truth that the value is wrong. It is a value the chosen method was expected to notice in that fixture.

## Command

```bash
python csv_detective.py evaluate examples/manifest.json
```

The command runs each dataset twice with `--no-llm` equivalent settings and prints the rates.

## Fixtures

| Dataset | What is labeled |
|---|---|
| `examples/sales/sales.csv` | Median of `units` is 10. IQR flags row 8 for `units` and `revenue`, and no other rows in those columns. Pearson relates `units` and `revenue`. The trend method is `insufficient_history`. |
| `examples/customers/customers.csv` | Duplicate `customer_id`, missing `email`, and region labels that differ by case and whitespace. |
| `examples/inventory/inventory.csv` | `quantity` mixes numbers and text. `status` differs by case. |

`examples/sales/analysis.md` and `analysis.json` are the output of `analyze --no-llm` on the sales file.

## Metrics

| Metric | How it is scored |
|---|---|
| Data-quality recall | Each expected method and column is present. |
| Data-quality precision | Used only when a dataset sets `expected_issues_closed`. |
| Outlier recall | Expected rows are flagged for that column. |
| Outlier precision | Used when the label says `closed`. Extra flagged rows in that column count against it. |
| Numerical accuracy | A stored statistic matches the manifest within a small relative tolerance. |
| Trend accuracy | A finding uses the expected method, such as `insufficient_history`. |
| Explanation faithfulness | Every number in an explanation also appears on that finding, including one-decimal percentages of a stored proportion. |
| Reproducibility | A second run produces the same finding ids, rows, and calculated values. |
| Question usefulness | Each question's columns and finding ids exist. |

The share of rows that can be made to look normal is not a metric. A check that rewrites the file would not count as a fix, and this tool does not write to the source CSV.
