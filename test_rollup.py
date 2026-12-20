"""Edge-case equivalence tests for the sensor roll-up scripts."""

import csv
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

SCRIPTS = {
    "original": os.path.join(HERE, "rollup_original.py"),
    "optimized": os.path.join(HERE, "rollup.py"),
}

OUTPUT_FILES = ("hourly.csv", "top10.csv", "summary.json")

HEADER = ["reading_id", "sensor_id", "ts", "value"]


def write_rows(path, rows):
    with open(path, "w", newline="") as fh:
        csv.writer(fh).writerows(rows)


def create_test_input(path):
    rows = [
        HEADER,

        # Broken rows: wrong width, timestamp and numeric value.
        ["bad-width", "S001"],
        ["bad-time", "S001", "not-a-time", "20"],
        ["bad-value", "S001", "2026-05-01T01:00:00Z", "ERR"],

        # A malformed row must not reserve its reading ID.
        ["reused", "S001", "2026-05-01T01:00:00Z", "ERR"],
        ["reused", "S001", "2026-05-01T01:01:00Z", "25"],

        # A valid unknown-sensor row reserves its ID.
        ["unknown-first", "X999", "2026-05-01T02:00:00Z", "30"],
        ["unknown-first", "S001", "2026-05-01T02:01:00Z", "31"],

        # A normal reading followed by its duplicate.
        ["dup-known", "S001", "2026-05-01T03:00:00Z", "40"],
        ["dup-known", "S001", "2026-05-01T03:01:00Z", "99"],

        # Twelve readings test top-10 selection and tie-breaking.
        ["a", "S001", "2026-05-01T04:00:00Z", "100"],
        ["aa", "S001", "2026-05-01T04:01:00Z", "100"],
        ["r03", "S001", "2026-05-01T04:02:00Z", "99"],
        ["r04", "S001", "2026-05-01T04:03:00Z", "98"],
        ["r05", "S001", "2026-05-01T04:04:00Z", "97"],
        ["r06", "S001", "2026-05-01T04:05:00Z", "96"],
        ["r07", "S001", "2026-05-01T04:06:00Z", "95"],
        ["r08", "S001", "2026-05-01T04:07:00Z", "94"],
        ["r09", "S001", "2026-05-01T04:08:00Z", "93"],
        ["r10", "S001", "2026-05-01T04:09:00Z", "92"],
        ["r11", "S001", "2026-05-01T04:10:00Z", "91"],
        ["r12", "S001", "2026-05-01T04:11:00Z", "90"],

        # Fahrenheit conversion: 68 F must become 20 C.
        ["fahrenheit", "S002", "2026-05-01T05:00:00Z", "68"],
    ]

    write_rows(path, rows)


def create_compensated_sum_input(path):
    rows = [
        HEADER,
        ["sum-1", "S001", "2026-05-01T01:00:00Z", "1e16"],
        ["sum-2", "S001", "2026-05-01T01:00:01Z", "1"],
        ["sum-3", "S001", "2026-05-01T01:00:02Z", "-1e16"],
    ]

    write_rows(path, rows)


def create_boundary_duplicate_input(path):
    rows = [
        HEADER,
        ["boundary-1", "S001", "2026-05-01T00:00:00Z", "20"],
    ]

    for index in range(999):
        rows.append([
            f"filler-{index:04d}",
            "S001",
            "2026-05-01T00:00:01Z",
            "20",
        ])

    # The duplicate is the 1,000th record after the original reading.
    rows.append(["boundary-1", "S001", "2026-05-01T00:00:02Z", "99"])
    write_rows(path, rows)


def run_script(script, readings, output_dir):
    subprocess.run(
        [
            sys.executable,
            script,
            readings,
            "--out",
            output_dir,
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def run_both(readings, temp_dir, case_name):
    output_dirs = {}
    for name, script in SCRIPTS.items():
        output_dir = os.path.join(
            temp_dir, case_name + "_" + name
        )
        os.makedirs(output_dir)
        run_script(script, readings, output_dir)
        output_dirs[name] = output_dir
    return output_dirs


def check_outputs_match(output_dirs, label="Output"):
    for filename in OUTPUT_FILES:
        original_path = os.path.join(
            output_dirs["original"], filename
        )
        optimized_path = os.path.join(
            output_dirs["optimized"], filename
        )

        with open(original_path, "rb") as fh:
            original_bytes = fh.read()

        with open(optimized_path, "rb") as fh:
            optimized_bytes = fh.read()

        assert original_bytes == optimized_bytes, (
            f"{label} mismatch: {filename}"
        )


def load_summary(output_dir):
    with open(os.path.join(output_dir, "summary.json")) as fh:
        return json.load(fh)


def load_output_rows(output_dir, filename):
    with open(
        os.path.join(output_dir, filename), newline=""
    ) as fh:
        return list(csv.DictReader(fh))


def check_compensated_sum(temp_dir):
    readings = os.path.join(temp_dir, "compensated_sum.csv")
    create_compensated_sum_input(readings)
    output_dirs = run_both(readings, temp_dir, "compensated")
    check_outputs_match(output_dirs, "Compensated-sum")

    # Python 3.12+ uses Neumaier compensation for sum() of floats.
    if sys.version_info >= (3, 12):
        hourly_rows = load_output_rows(
            output_dirs["optimized"], "hourly.csv"
        )
        assert hourly_rows[0]["mean"] == "0.333", (
            "Expected compensated mean 0.333, got "
            f"{hourly_rows[0]['mean']}"
        )


def check_boundary_duplicate(temp_dir):
    readings = os.path.join(temp_dir, "boundary_duplicate.csv")
    create_boundary_duplicate_input(readings)
    output_dirs = run_both(readings, temp_dir, "boundary")
    check_outputs_match(output_dirs, "Boundary-duplicate")

    summary = load_summary(output_dirs["optimized"])
    expected_summary = {
        "rows_read": 1001,
        "bad_rows": 0,
        "duplicates": 1,
        "unknown_sensor": 0,
        "rows_used": 1000,
    }
    assert summary == expected_summary, (
        f"Unexpected boundary-duplicate summary: {summary}"
    )

    hourly_rows = load_output_rows(
        output_dirs["optimized"], "hourly.csv"
    )
    assert len(hourly_rows) == 1
    assert int(hourly_rows[0]["count"]) == 1000
    assert hourly_rows[0]["max"] == "20.000"
    assert hourly_rows[0]["mean"] == "20.000"


def check_empty_and_small_inputs(temp_dir):
    cases = [
        (
            "empty",
            [HEADER],
            {
                "rows_read": 0,
                "bad_rows": 0,
                "duplicates": 0,
                "unknown_sensor": 0,
                "rows_used": 0,
            },
            0,
            0,
        ),
        (
            "single",
            [
                HEADER,
                [
                    "single-1", "S001",
                    "2026-05-01T01:00:00Z", "25"
                ],
            ],
            {
                "rows_read": 1,
                "bad_rows": 0,
                "duplicates": 0,
                "unknown_sensor": 0,
                "rows_used": 1,
            },
            1,
            1,
        ),
        (
            "fewer_than_ten",
            [
                HEADER,
                [
                    "few-1", "S001",
                    "2026-05-01T01:00:00Z", "20"
                ],
                [
                    "few-2", "S001",
                    "2026-05-01T01:30:00Z", "25"
                ],
                [
                    "few-3", "S001",
                    "2026-05-01T02:00:00Z", "18"
                ],
            ],
            {
                "rows_read": 3,
                "bad_rows": 0,
                "duplicates": 0,
                "unknown_sensor": 0,
                "rows_used": 3,
            },
            2,
            3,
        ),
    ]

    for (
        case_name,
        rows,
        expected_summary,
        expected_hourly_count,
        expected_top_count,
    ) in cases:
        readings = os.path.join(temp_dir, case_name + ".csv")
        write_rows(readings, rows)
        output_dirs = run_both(readings, temp_dir, case_name)
        check_outputs_match(output_dirs, f"{case_name} input")

        summary = load_summary(output_dirs["optimized"])
        assert summary == expected_summary, (
            f"Unexpected {case_name} summary: {summary}"
        )

        hourly_rows = load_output_rows(
            output_dirs["optimized"], "hourly.csv"
        )
        top_rows = load_output_rows(
            output_dirs["optimized"], "top10.csv"
        )

        assert len(hourly_rows) == expected_hourly_count, (
            f"Unexpected hourly row count for {case_name}: "
            f"{len(hourly_rows)}"
        )
        assert len(top_rows) == expected_top_count, (
            f"Unexpected top-10 row count for {case_name}: "
            f"{len(top_rows)}"
        )


def check_sample_file(temp_dir):
    readings = os.path.join(
        HERE, "sample", "readings_small.csv"
    )
    output_dirs = run_both(readings, temp_dir, "sample")
    check_outputs_match(output_dirs, "Sample-file")


def main():
    with tempfile.TemporaryDirectory() as temp_dir:
        readings = os.path.join(temp_dir, "edge_cases.csv")
        create_test_input(readings)

        check_compensated_sum(temp_dir)
        check_boundary_duplicate(temp_dir)
        check_empty_and_small_inputs(temp_dir)
        check_sample_file(temp_dir)

        output_dirs = run_both(readings, temp_dir, "edge")
        check_outputs_match(output_dirs, "Output")

        # Check the expected summary counts.
        summary = load_summary(output_dirs["optimized"])
        expected_summary = {
            "rows_read": 22,
            "bad_rows": 4,
            "duplicates": 2,
            "unknown_sensor": 1,
            "rows_used": 15,
        }
        assert summary == expected_summary, (
            f"Unexpected summary: {summary}"
        )

        # Check complete top-10 ordering, tie-breaking and cutoff.
        top_rows = load_output_rows(
            output_dirs["optimized"], "top10.csv"
        )
        top_ids = [row["reading_id"] for row in top_rows]
        expected_top_ids = [
            "a", "aa",
            "r03", "r04", "r05", "r06", "r07",
            "r08", "r09", "r10",
        ]
        assert len(top_rows) == 10
        assert top_ids == expected_top_ids, (
            f"Unexpected top-10 ordering: {top_ids}"
        )
        assert "r11" not in top_ids and "r12" not in top_ids, (
            "Cutoff readings should not appear in top 10"
        )

        # The Fahrenheit reading should appear in hourly output as 20 C.
        hourly_rows = load_output_rows(
            output_dirs["optimized"], "hourly.csv"
        )
        fahrenheit_group = next(
            row for row in hourly_rows
            if row["sensor_id"] == "S002"
        )
        assert fahrenheit_group["mean"] == "20.000"

    print("PASS: all edge-case tests passed.")
    print("PASS: original and optimized outputs match.")
    print("PASS: duplicate, broken-row and top-10 checks passed.")
    print("PASS: compensated-sum and boundary-duplicate checks passed.")
    print("PASS: empty, small-input and sample-file checks passed.")


if __name__ == "__main__":
    main()