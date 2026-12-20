# Sensor Roll-up — Memory-Efficient CSV Processing

## Overview

This project processes large sensor-reading CSV files and generates hourly sensor summaries, a top-10 readings report, and processing statistics.

The main objective is to preserve the behaviour and output of the original implementation while significantly reducing memory consumption.

The optimized implementation uses:

- Streaming CSV processing instead of loading the complete file into memory.
- A bounded recent-reading-ID window for duplicate detection, using the task guarantee that duplicate copies arrive within the next 1,000 lines.
- One small in-memory aggregate per `(sensor_id, hour)` group instead of storing every reading.
- Compensated (Neumaier) summation matching Python 3.12's `sum()` behaviour.
- A fixed-size min-heap to maintain the top 10 readings.
- Python standard-library modules only.

## Requirements

- Python 3.12 or newer is recommended. The code reproduces Python 3.12's compensated `sum()` behaviour and falls back to plain accumulation on older Python versions.
- No third-party packages are required.
- No external database or temporary file storage is required.
- **Installation:** no installation is required. Clone the repository and run the scripts with Python 3.12 using only the standard library.

## Project Files

| File | Description |
|---|---|
| `rollup.py` | Optimized sensor roll-up implementation |
| `rollup_original.py` | Preserved original implementation for comparison and testing |
| `sensors.csv` | Sensor metadata |
| `make_data.py` | Dataset generation script |
| `sample/` | Sample input data |
| `test_rollup.py` | Correctness and edge-case tests |
| `AI_USAGE.md` | AI usage disclosure |

## How to Run

Run commands from the repository root.

### 1. Process a sample CSV

```bash
python rollup.py sample/readings_small.csv --out output
```

### 2. Generate a 3-million-row dataset

```bash
python make_data.py readings_big.csv --rows 3000000
```

### 3. Process the generated dataset

```bash
python rollup.py readings_big.csv --out output_big
```

### 4. Run correctness tests

```bash
python test_rollup.py
```

## Output Files

The program creates the output directory if it does not already exist.

It generates exactly these three files:

| Output | Description |
|---|---|
| `hourly.csv` | Hourly sensor-level aggregation |
| `top10.csv` | Top 10 readings |
| `summary.json` | Processing statistics |

The output filenames, column structure, ordering, and formatting are kept consistent with the original implementation.

## Memory-Efficient Design

### 1. Streaming CSV Processing

The original implementation loads all CSV records into a Python list before processing them.

The optimized implementation reads one CSV record at a time using `csv.reader`.

This avoids keeping the complete input dataset in Python memory.

### 2. Bounded Recent-ID Duplicate Tracking

The original implementation maintains a Python set containing every previously accepted reading ID. That set grows with the number of distinct readings in the file.

The task guarantees that a duplicate copy arrives within the next 1,000 lines. The optimized implementation therefore keeps only:

- A `deque` of recent accepted reading IDs.
- A set of the same IDs for constant-time lookup.

At most 1,001 recent IDs are retained. When a new accepted ID would exceed that limit, the oldest ID is removed from both the deque and the set. Duplicate checking happens before eviction, so a copy appearing within the guaranteed window is still detected.

This makes duplicate-tracking memory constant with respect to the input file size.

### 3. Small In-Memory Hourly Aggregates

Instead of storing every reading value in a Python list for each sensor-hour group, the optimized implementation keeps one small aggregate list per `(sensor_id, hour)`:

```text
[count, min_value, max_value, running_total, compensation]
```

The number of groups is bounded by the distinct sensor-hour combinations present in the output. For the generated 14-day dataset with 60 sensors, there are at most `60 × 336 = 20,160` groups, regardless of whether the file has 3 million or 15 million rows.

Mean, minimum, maximum, and count are updated incrementally. The final hourly results are written in the same sorted order as the original implementation.

### 4. Exact Compensated Summation

Python 3.12+ uses Neumaier compensated summation for `sum()` over floats. A naive running total can produce a different third decimal for some inputs.

The optimized implementation reproduces the same algorithm in each hourly aggregate:

```python
new_total = total + value
if abs(total) >= abs(value):
    compensation += (total - new_total) + value
else:
    compensation += (value - new_total) + total
total = new_total
```

When writing the output, the compensation is applied when it is non-zero and finite:

```python
if compensation and math.isfinite(compensation):
    total += compensation
mean = total / count
```

This keeps exact equivalence with the original Python 3.12 output, including cancellation-heavy inputs such as `1e16`, `1`, `-1e16`.

### 5. Fixed-Size Top 10 Heap

The original implementation sorts all valid readings to identify the top 10.

The optimized implementation uses a min-heap with a maximum size of 10. Readings are ranked by descending Celsius value, with lexicographically smaller `reading_id` winning ties. Readings outside the top 10 are discarded immediately, so this structure uses constant memory.

## Benchmark Results

### 3-million-row dataset

**Dataset size:** 137.89 MB (3,000,000 data rows)

| Metric | Original | Optimized |
|---|---:|---:|
| Execution time | 25.20 seconds | 19.58 seconds |
| Peak working set | 2,103.90 MB | 22.21 MB |
| Peak private memory | 2,104.98 MB | 17.52 MB |

The optimized implementation reduced peak working-set memory by approximately **98.9%**.

The optimized figures above are from a representative run. Execution time varied between about 19.6 and 22.0 seconds across repeated runs on the same machine, while peak working-set memory remained around 22 MB.

### Memory scaling check: 5× larger input

The final implementation was also run on a 15,000,000-row file to verify that memory stays bounded as the input grows.

| Rows | File size | Execution time | Peak working set | Peak private memory |
|---:|---:|---:|---:|---:|
| 3,000,000 | 137.89 MB | 19.58 seconds | 22.21 MB | 17.52 MB |
| 15,000,000 | 689.42 MB | ~103.0 seconds | 22.70 MB | 18.36 MB |

Increasing the input size fivefold increased peak working set by only about **0.5 MB** (2.2%). Execution time scaled roughly linearly with the number of input rows. Peak memory remained around 23 MB, far below the 250 MB limit.

### Benchmark methodology

- Both implementations used the same 3-million-row input CSV file.
- The original baseline was measured on the same Windows machine and dataset.
- The optimized implementation was measured with a 50 ms process-memory polling interval.
- Peak working set and peak private memory were recorded.
- Execution time was measured with `System.Diagnostics.Stopwatch`.
- The 15-million-row run was used to check memory scaling; byte-for-byte correctness was verified on the 3-million-row output against the original implementation.
- Memory measurements are sampled process measurements, not guaranteed operating-system-recorded absolute peaks. Results vary with system load and hardware.

The optimized implementation was measured from PowerShell with the following process-polling loop. To reproduce the original baseline, change the script argument to `rollup_original.py`.

```powershell
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = "python"
$psi.Arguments = "rollup.py readings_big.csv --out output_big"
$psi.UseShellExecute = $false
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true

$sw = [Diagnostics.Stopwatch]::StartNew()
$p = [Diagnostics.Process]::Start($psi)
$peakWS = 0
$peakPrivate = 0

while (-not $p.HasExited) {
    Start-Sleep -Milliseconds 50
    try {
        $p.Refresh()
        $peakWS = [Math]::Max($peakWS, $p.WorkingSet64)
        $peakPrivate = [Math]::Max($peakPrivate, $p.PrivateMemorySize64)
    } catch {}
}

$sw.Stop()
"elapsed_sec=$([math]::Round($sw.Elapsed.TotalSeconds,2))"
"peak_working_set_MB=$([math]::Round($peakWS/1MB,2))"
"peak_private_MB=$([math]::Round($peakPrivate/1MB,2))"
```

## Output Validation

Both implementations produced the following summary for the 3-million-row dataset:

```json
{
  "rows_read": 3000000,
  "bad_rows": 11778,
  "duplicates": 43721,
  "unknown_sensor": 9047,
  "rows_used": 2935454
}
```

All three generated files (`hourly.csv`, `top10.csv`, and `summary.json`) matched the original implementation byte-for-byte on the 3-million-row dataset.

The optimized implementation is also tested against the original implementation using the actual sample file and synthetic edge cases.

The tests cover:

- The actual `sample/readings_small.csv` input.
- Malformed rows and invalid timestamps or numeric values.
- Duplicate reading IDs, including a duplicate at the 1,000-line boundary.
- Duplicate IDs appearing after malformed or unknown-sensor records.
- Unknown sensors.
- Complete top-10 ordering, tie-breaking, and the 10th/11th cutoff.
- Fahrenheit-to-Celsius conversion.
- Python 3.12 compensated floating-point summation.
- Header-only input, one valid reading, and fewer than ten valid readings.

Run the tests with:

```bash
python test_rollup.py
```

## Design Questions

### 1. Where exactly did the original script use its memory, and what replaced each structure?

The original implementation retained multiple in-memory data structures:

| Original structure | Why it grew | Replacement |
|---|---|---|
| Complete CSV rows list | Stored every row in the file | Streaming `csv.reader` processes one row at a time |
| Valid readings list | Stored every accepted reading | No full readings list is kept |
| Dictionary of reading lists grouped by sensor and hour | Stored every value in every group | One five-value aggregate per `(sensor_id, hour)` |
| Set of previously seen reading IDs | Grew with every distinct reading | Bounded deque + set of the latest 1,001 IDs |
| Full sorting of valid readings for the top 10 | Sorted all accepted readings | Fixed-size min-heap of 10 readings |

Retaining the same reading in multiple structures also increased memory consumption in the original implementation.

### 2. What does your program still keep in memory, and why is that safe?

The optimized implementation keeps only small, bounded structures:

| Retained in memory | Size bound | Why it is safe |
|---|---|---|
| Sensor metadata dictionary | 60 sensors | Fixed small reference data |
| Recent reading-ID deque and set | At most 1,001 IDs | Covers the guaranteed 1,000-line duplicate window |
| Hourly aggregates | One list per distinct sensor-hour group | Bounded by the output (at most 60 × 336 = 20,160 groups for the 14-day dataset), not by input rows |
| Top-10 min-heap | 10 readings | Fixed-size selection of the highest values |

The sensor metadata dictionary remains in memory because it is small and contains only the sensor reference data.

Memory therefore does not grow with the number of input rows. The hourly aggregate dictionary grows only with the number of distinct sensor-hour groups, which is bounded by the output size rather than the input file size.

### 3. What if duplicate IDs could appear anywhere in the file?

A fixed-size recent-ID window would not detect duplicates that arrive after the 1,000-line guarantee.

If duplicates could appear anywhere in the file, the implementation would need a full-file duplicate tracker. One option is a disk-backed SQLite table with `reading_id` as its primary key, using `INSERT OR IGNORE` to detect duplicates with bounded memory. Other options include external sorting/hashing or a full in-memory set when the dataset is small enough.

The current implementation intentionally relies on the task guarantee that duplicate copies arrive within the next 1,000 lines.

### 4. How would exact median calculation be implemented?

Mean, minimum, maximum, and count can be updated incrementally using a small amount of state. An exact median is different because it depends on the ordered position of all values in a group.

One approach is to store all valid readings in a disk-backed table indexed by `(sensor_id, hour)` and sort or select the middle value(s) for each group from disk. For an odd number of readings, the median is the middle value; for an even number, it is the average of the two middle values.

If approximate results were acceptable, a streaming quantile algorithm such as t-digest could be considered instead.

## Assumptions and Behaviour

The implementation preserves the original processing rules:

- The first CSV record is treated as the header.
- `rows_read` counts data records after the header.
- A row is considered malformed if it does not have exactly four fields, has an invalid timestamp format, or has a value that cannot be converted to a float.
- Timestamp validation follows the original timestamp format check.
- A reading ID is recorded only after the row structure, timestamp, and numeric value have passed validation.
- Duplicate detection happens before unknown-sensor detection.
- A valid reading for an unknown sensor still reserves its reading ID.
- Fahrenheit readings are converted to Celsius using the original conversion formula.
- Hourly grouping uses the timestamp's hour portion.
- Output sorting and numeric formatting follow the original implementation.
- Duplicate detection relies on the task guarantee that copies arrive within the next 1,000 lines.
- Python 3.12 compensated summation is reproduced so mean values match the original `sum()` behaviour.

## Storage and Cleanup

The optimized implementation creates no temporary database or temporary data files. All mutable state is kept in bounded in-memory structures and only the three output files are written.

The generated input dataset and output directories are local benchmark artifacts and should not be committed to the repository.

## Limitations and Future Improvements

- Duplicate detection relies on the guaranteed 1,000-line duplicate window; late duplicates outside that window would not be detected.
- The number of hourly groups grows with the number of distinct sensor-hour combinations in the output.
- Runtime is linear in the number of input rows; a compiled parser or parallel processing could speed up much larger files if third-party tools were allowed.
- The 3-million-row and 15-million-row correctness/performance checks are manual benchmarks because of their runtime.
- Exact median support would require additional disk-backed ordering or per-group value storage.

## License

This repository was created as part of a coding assignment.
