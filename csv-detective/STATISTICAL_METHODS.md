# Statistical methods

These calculations describe the rows that were analyzed. They are not hypothesis tests and they are not forecasts. An unusual value is not an error unless a separate, configured rule says so.

## Missing values

The default markers are an empty cell, `NA`, `N/A`, `NULL`, `null`, `NaN`, and `nan`. Other tokens stay as text. A column is reported when its missing share is at least 0.2. A share of 0.5 or more is high severity. A missing calendar date is reported only when the median gap between observed days is one day, and the finding says a gap is not proof of a missing event.

## Numeric summaries

For a numeric column the report stores count, missing count, mean, median, sample standard deviation (`ddof=1`), minimum, maximum, range, the 0.05, 0.25, 0.50, 0.75, and 0.95 quantiles, IQR, zero count, and skewness. Quantiles use Pandas' linear method. Skewness uses SciPy's bias-adjusted skew and is omitted when fewer than 3 values are present or the standard deviation is 0.

## IQR

```text
Q1 = quantile(0.25)
Q3 = quantile(0.75)
IQR = Q3 - Q1
lower = Q1 - multiplier * IQR
upper = Q3 + multiplier * IQR
```

The default multiplier is 1.5. Values strictly outside the fence are flagged. The check needs at least 4 numeric values. If the IQR is 0, only values different from that quartile are listed, and the finding says the fence is not a spread estimate.

## Z-score

```text
z = (value - mean) / sample_standard_deviation
```

The default threshold is 3. With `n` values, no single point can exceed `(n - 1) / sqrt(n)`. For 8 values that ceiling is about 2.47, so a threshold of 3 cannot flag anything. The tool reports that limit instead of pretending the column has no unusual values. A standard deviation of 0 makes the score undefined.

## Modified z-score

```text
modified_z = 0.6745 * (value - median) / MAD
```

MAD is the median of the absolute deviations from the median. The default threshold is 3.5. The check needs at least 4 values. A MAD of 0 makes the score undefined. This is the more stable of the two standardized methods when one spike would inflate the mean and the standard deviation.

`--outlier-method all` runs all three. If the sets of flagged rows differ, a separate disagreement finding lists each set.

## Categories

A label is rare when its share of non-blank values is below 0.05. Case variants are labels that match after case folding. Similarity uses `difflib.SequenceMatcher` at 0.88 and ignores pairs that only differ by a final one-character or numeric token, so Product A and Product B are not called typos.

## Correlation

Pairs need two numeric measurement columns, at least 5 complete pairs, and an absolute Pearson or Spearman coefficient of at least 0.7. Pearson is preferred when it clears the threshold. Missing values are dropped pairwise. At most five pairs are kept, with a target column ranked first. If `right / left` is the same on every row where `left` is not zero, that ratio is stored. The finding says the ratio describes this file and that correlation does not establish causation.

## Time

The date span picks the aggregation: daily through 21 days, weekly through 120 days, monthly through 800 days, otherwise yearly. The metric is `--target-column` when it is present, otherwise the first of `revenue`, `amount`, `sales`, `total`, and `units`, otherwise the first numeric column, otherwise a row count. A directional period change and a straight-line slope are reported only when at least 12 dated rows exist. Seasonality is not assessed before 730 days of coverage. Timezone-aware values are converted to UTC. Naive values stay naive. A mix of the two is reported as a limitation.

## Priority

The list order is the rank. Severity weights are critical 100, high 70, medium 40, low 15, and informational 5, plus up to 50 affected rows, 20 when the target column is involved, and a capped deviation or correlation term. The model cannot reorder the list.

## Sampling

`--sample-size` and `--seed` draw a random sample for outliers, relationships, and trends. The seed is stored on the profile and on those findings. Quality checks still use the full load, up to `--max-rows`.
