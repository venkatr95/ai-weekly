# CSV Detective: sales.csv

Generated: 2026-12-04T20:16:38+00:00
Session: `20261204T201638Z-0940a0b5`

## Executive summary

- high: Unusual units value
- high: Unusual revenue value
- medium: units and revenue move together
- informational: The history is too short for a trend conclusion

## Dataset overview

- Rows loaded: 8
- Columns: 5
- Memory: 2384 bytes
- Duplicate extra rows: 0
- Missing cells: 0 (0.00%)
- Encoding: utf-8
- Delimiter: `,`
- Rejected rows: 0
- Rows not loaded: 0
- Fingerprint: `83ab6862d61fdd8907f4e4846ae234e3087d0fad18e9c8e1bb157fec881efe71`

| Column | Type | Missing | Unique |
|---|---|---|---|
| date | datetime | 0 | 8 |
| region | categorical | 0 | 2 |
| product | categorical | 0 | 2 |
| units | numeric | 0 | 6 |
| revenue | numeric | 0 | 6 |

Sample records (sensitive columns are redacted):

- date=2026-01-01, region=North, product=Product A, units=10, revenue=100
- date=2026-01-02, region=North, product=Product A, units=12, revenue=120
- date=2026-01-03, region=South, product=Product B, units=8, revenue=80

## Data-quality findings

None.

## Outlier analysis

### Unusual units value

The value 100.0 on row 8 is outside the iqr bounds calculated for units. The median of the analyzed values is 10.0. This may be a real spike or a recording problem. It is not automatically an error.

- Severity: `high`
- Method: `iqr`
- Columns: units
- Rows: 8
- Caveat: An outlier is not a data error. It is a value outside the chosen fence.
- Caveat: The column has a small number of values, so the fence is descriptive of this file only.

### Unusual revenue value

The value 1000.0 on row 8 is outside the iqr bounds calculated for revenue. The median of the analyzed values is 100.0. This may be a real spike or a recording problem. It is not automatically an error.

- Severity: `high`
- Method: `iqr`
- Columns: revenue
- Rows: 8
- Caveat: An outlier is not a data error. It is a value outside the chosen fence.
- Caveat: The column has a small number of values, so the fence is descriptive of this file only.


## Categorical analysis

None.

## Trends

### The history is too short for a trend conclusion

There are 8 dated rows, which is below 12. Do not treat a rise or drop in this file as a stable trend.

- Severity: `informational`
- Method: `insufficient_history`
- Columns: date, revenue
- Caveat: Timestamps are naive. No timezone was assumed.
- Caveat: A missing calendar date is not proof that an event should have been recorded.


## Relationships

### units and revenue move together

units and revenue have a pearson correlation of 1.000000 on 8 pairs. In this file, revenue / units equals 10 wherever units is not zero. That pattern is consistent with a fixed relationship in this file. It does not show that one column causes the other.

- Severity: `medium`
- Method: `pearson`
- Columns: units, revenue
- Caveat: Correlation does not establish causation.
- Caveat: The coefficient describes the rows in this analysis. It is not a population estimate.


## Suggested questions

- Was the units value 100.0 on row 8 expected?
  - Why: That row was flagged by iqr. An unusual value can be a real event or a data problem.
  - Method: Review the source record and compare it with the median stored on the finding.
  - Findings: outlier-units-iqr
- Was there a promotion, bulk order, or another known reason for units on row 8?
  - Why: The check only shows that the value is unusual in this file. A business reason would have to come from outside the CSV.
  - Method: Compare the flagged row with the source system. Do not infer a cause from the outlier fence.
  - Findings: outlier-units-iqr
- Does a similar units spike appear in other values of region?
  - Why: The flagged rows may be concentrated in one category.
  - Method: Group units by region and repeat the iqr check.
  - Findings: outlier-units-iqr
- Was the revenue value 1000.0 on row 8 expected?
  - Why: That row was flagged by iqr. An unusual value can be a real event or a data problem.
  - Method: Review the source record and compare it with the median stored on the finding.
  - Findings: outlier-revenue-iqr
- Was there a promotion, bulk order, or another known reason for revenue on row 8?
  - Why: The check only shows that the value is unusual in this file. A business reason would have to come from outside the CSV.
  - Method: Compare the flagged row with the source system. Do not infer a cause from the outlier fence.
  - Findings: outlier-revenue-iqr
- Does a similar revenue spike appear in other values of region?
  - Why: The flagged rows may be concentrated in one category.
  - Method: Group revenue by region and repeat the iqr check.
  - Findings: outlier-revenue-iqr
- Is revenue always calculated from units with the same rate?
  - Why: The paired rows in this file share a constant ratio. That is a hypothesis about the source system, not a demonstrated formula.
  - Method: Divide revenue by units on rows that were not in this file and see whether the ratio stays constant.
  - Findings: correlation-units-revenue-pearson
- Is a longer extract available before treating a change as a trend?
  - Why: This file has 8 dated rows, which is below the trend minimum.
  - Method: Repeat the period aggregation on a longer date range.
  - Findings: short-history-date

## Calculation details

### outlier-units-iqr

- Method: `iqr`
- Rank: 1
- Sample size: 8
- Missing data: Rows with a missing value in a required column were left out of that calculation.
- Parameters: `{'method': 'iqr', 'quantile_low': 0.25, 'quantile_high': 0.75, 'multiplier': 1.5}`
- Calculated values: `{'count': 8, 'q1': 9.0, 'q3': 11.25, 'iqr': 2.25, 'lower_bound': 5.625, 'upper_bound': 14.625, 'median': 10.0, 'flagged_count': 1, 'flagged_values': [100.0], 'flagged_rows': [8], 'deviation_ratio': 10.0}`
- Rows: 8

### outlier-revenue-iqr

- Method: `iqr`
- Rank: 2
- Sample size: 8
- Missing data: Rows with a missing value in a required column were left out of that calculation.
- Parameters: `{'method': 'iqr', 'quantile_low': 0.25, 'quantile_high': 0.75, 'multiplier': 1.5}`
- Calculated values: `{'count': 8, 'q1': 90.0, 'q3': 112.5, 'iqr': 22.5, 'lower_bound': 56.25, 'upper_bound': 146.25, 'median': 100.0, 'flagged_count': 1, 'flagged_values': [1000.0], 'flagged_rows': [8], 'deviation_ratio': 10.0}`
- Rows: 8

### correlation-units-revenue-pearson

- Method: `pearson`
- Rank: 3
- Sample size: 8
- Missing data: Pairs with a missing value in either column were excluded.
- Parameters: `{'threshold': 0.7, 'missing_handling': 'pairwise complete'}`
- Calculated values: `{'coefficient': 0.9999999999999998, 'spearman': 1.0, 'sample_size': 8, 'missing_pairs': 0, 'constant_ratio': 10.0}`

### short-history-date

- Method: `insufficient_history`
- Rank: 4
- Sample size: 8
- Missing data: Rows with a missing value in a required column were left out of that calculation.
- Parameters: `{'minimum_records': 12, 'frequency': 'D'}`
- Calculated values: `{'record_count': 8, 'distinct_timestamps': 8, 'earliest': '2026-01-01', 'latest': '2026-01-08', 'coverage_days': 7, 'frequency': 'D', 'metric': 'revenue', 'minimum_records_for_trend': 12, 'from_period': '2026-01-07', 'to_period': '2026-01-08', 'before': 1000.0, 'after': 90.0, 'absolute_change': -910.0, 'percentage_change': -0.91}`

## Limitations

- Figures in this report come from the Python calculations stored on each finding.
- Descriptive statistics are not statistical inference.
- An unusual value is not automatically an error.
- A correlation does not establish causation.
- The language model, when used, may rephrase a finding. It does not replace the calculated values.
