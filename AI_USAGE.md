# AI Usage Disclosure

## AI Tools Used

**Tool:** CLAUDE CODE

## How AI Assistance Was Used

AI assistance was used during development of this assignment for:

- Discussing memory-efficient approaches for processing large CSV files.
- Reviewing the original roll-up logic and identifying its expected behaviour.
- Exploring the first SQLite-based optimization and the final streaming implementation.
- Designing edge-case tests for duplicate IDs, malformed rows, unknown sensors, and top-10 ordering.
- Troubleshooting Python and PowerShell commands.
- Reviewing benchmark results and preparing project documentation.

## How AI Assistance Was Verified

AI-generated suggestions and code were reviewed and tested locally. The optimized implementation was compared against the preserved original implementation using sample data and additional edge-case tests.

The test script compares the generated output files and checks summary counts. The implementation was also benchmarked using a generated CSV containing 3 million data rows.

All important changes were validated through local execution, output comparisons, and performance measurements.

## Examples of AI-Assisted Mistakes and Corrections

### 1. Floating-Point Accuracy in the First SQLite Optimization

The first SQLite-based optimization used a naive running total to calculate hourly averages. However, Python 3.12 uses compensated summation in its built-in `sum()` implementation, which can produce slightly different floating-point results.

I discovered this issue by comparing the optimized `hourly.csv` against the original output using the 3-million-row dataset.

The comparison found that **31 out of 19,920 hourly rows** had a `mean` value differing by `0.001`.

To correct this, I revised the aggregation logic to use Neumaier-style compensated summation, more closely matching Python 3.12's floating-point summation behaviour.

After the correction, I repeated the comparison and verified that all three output files matched the original:

- `hourly.csv`
- `top10.csv`
- `summary.json`

### 2. PowerShell Benchmark Memory Counter

During performance measurement, an initial PowerShell benchmark script used integer counters that were too small for the process memory values returned by Windows.

PowerShell reported an `Int32` conversion error when updating the peak memory measurements.

I identified the issue from the error output and corrected the counters to use 64-bit integers (`[long]`). The benchmark was then repeated using the corrected measurement logic.

## Responsibility

I reviewed the implementation, ran the commands and tests, checked the outputs, and used the results to validate the solution.

AI assistance was used as a development aid, not as a substitute for testing, understanding the implementation, or verifying the final results.