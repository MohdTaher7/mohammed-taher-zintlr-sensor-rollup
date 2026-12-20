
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


def create_test_input(path):
    rows = [
        ["reading_id", "sensor_id", "ts", "value"],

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

    with open(path, "w", newline="") as fh:
        csv.writer(fh).writerows(rows)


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


def main():
    with tempfile.TemporaryDirectory() as temp_dir:
        readings = os.path.join(temp_dir, "edge_cases.csv")
        create_test_input(readings)

        output_dirs = {}

        for name, script in SCRIPTS.items():
            output_dir = os.path.join(temp_dir, name)
            os.makedirs(output_dir)
            run_script(script, readings, output_dir)
            output_dirs[name] = output_dir

        # Compare all generated files byte-for-byte.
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
                f"Output mismatch: {filename}"
            )

        # Check the expected summary counts.
        summary_path = os.path.join(
            output_dirs["optimized"], "summary.json"
        )
        with open(summary_path) as fh:
            summary = json.load(fh)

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

        # Check top-10 size, ordering and tie-breaking.
        top_path = os.path.join(
            output_dirs["optimized"], "top10.csv"
        )
        with open(top_path, newline="") as fh:
            top_rows = list(csv.DictReader(fh))

        assert len(top_rows) == 10
        assert top_rows[0]["reading_id"] == "a"
        assert top_rows[1]["reading_id"] == "aa"

        # The Fahrenheit reading should appear in hourly output as 20 C.
        hourly_path = os.path.join(
            output_dirs["optimized"], "hourly.csv"
        )
        with open(hourly_path, newline="") as fh:
            hourly_rows = list(csv.DictReader(fh))

        fahrenheit_group = next(
            row for row in hourly_rows
            if row["sensor_id"] == "S002"
        )
        assert fahrenheit_group["mean"] == "20.000"

    print("PASS: all edge-case tests passed.")
    print("PASS: original and optimized outputs match.")
    print("PASS: duplicate, broken-row and top-10 checks passed.")


if __name__ == "__main__":
    main()
