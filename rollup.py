
"""
Memory-efficient hourly roll-up of temperature readings.

Usage:
    python rollup.py <readings.csv> --out <folder>

I Have only Used Python standard library.
Reads sensors.csv from the folder containing this script.
"""

import argparse
import csv
import heapq
import json
import os
import re
import sqlite3
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TS_FORMAT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
BATCH_SIZE = 10000
TOP_N = 10


def inverse_id(reading_id):
    """Make lexicographically smaller IDs rank higher in the heap."""
    return tuple(-ord(char) for char in reading_id) + (1,)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("readings")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    # Sensor metadata is small, so it is safe to keep in memory.
    with open(os.path.join(HERE, "sensors.csv"), newline="") as fh:
        sensors = {
            row["sensor_id"]: row
            for row in csv.DictReader(fh)
        }

    rows_read = 0
    bad_rows = 0
    duplicates = 0
    unknown_sensor = 0
    rows_used = 0

    # At most ten readings are retained in memory.
    top10 = []

    # Temporary SQLite database keeps growing data on disk.
    with tempfile.TemporaryDirectory() as temp_dir:
        db_path = os.path.join(temp_dir, "rollup.db")

        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA journal_mode = OFF")
        conn.execute("PRAGMA synchronous = OFF")
        conn.execute("PRAGMA temp_store = FILE")
        conn.execute("PRAGMA cache_size = -8192")

        conn.execute("""
            CREATE TABLE seen (
                reading_id TEXT PRIMARY KEY
            ) WITHOUT ROWID
        """)

        conn.execute("""
            CREATE TABLE hourly (
                sensor_id TEXT NOT NULL,
                hour TEXT NOT NULL,
                reading_count INTEGER NOT NULL,
                min_value REAL NOT NULL,
                max_value REAL NOT NULL,
                total_value REAL NOT NULL,
                PRIMARY KEY (sensor_id, hour)
            ) WITHOUT ROWID
        """)

        with open(args.readings, newline="") as fh:
            reader = csv.reader(fh)

            # Match the original script: skip the first CSV record.
            next(reader, None)

            for row in reader:
                rows_read += 1

                # 1. Validate the row structure and timestamp.
                if len(row) != 4 or not TS_FORMAT.fullmatch(row[2]):
                    bad_rows += 1
                    continue

                # 2. Validate the numeric value.
                try:
                    value = float(row[3])
                except ValueError:
                    bad_rows += 1
                    continue

                reading_id, sensor_id, ts = row[0], row[1], row[2]

                # 3. Check duplicates before checking the sensor.
                cursor = conn.execute(
                    "INSERT OR IGNORE INTO seen (reading_id) VALUES (?)",
                    (reading_id,)
                )

                if cursor.rowcount == 0:
                    duplicates += 1
                    continue

                # 4. Check whether the sensor is known.
                if sensor_id not in sensors:
                    unknown_sensor += 1
                    continue

                # 5. Convert Fahrenheit to Celsius when necessary.
                if sensors[sensor_id]["unit"] == "F":
                    value = (value - 32) * 5 / 9

                rows_used += 1
                hour = ts[:13]

                # 6. Update disk-backed hourly aggregates.
                conn.execute("""
                    INSERT INTO hourly (
                        sensor_id, hour, reading_count,
                        min_value, max_value, total_value
                    )
                    VALUES (?, ?, 1, ?, ?, ?)
                    ON CONFLICT(sensor_id, hour) DO UPDATE SET
                        reading_count = reading_count + 1,
                        min_value = MIN(min_value, excluded.min_value),
                        max_value = MAX(max_value, excluded.max_value),
                        total_value = total_value + excluded.total_value
                """, (sensor_id, hour, value, value, value))

                # 7. Maintain only the best ten readings.
                item = (
                    value,
                    inverse_id(reading_id),
                    reading_id,
                    sensor_id,
                    ts
                )

                if len(top10) < TOP_N:
                    heapq.heappush(top10, item)
                elif item[:2] > top10[0][:2]:
                    heapq.heapreplace(top10, item)

                # Commit periodically to keep transaction work bounded.
                if rows_read % BATCH_SIZE == 0:
                    conn.commit()

        conn.commit()

        os.makedirs(args.out, exist_ok=True)

        # Write hourly output in the original sorted order.
        with open(
            os.path.join(args.out, "hourly.csv"),
            "w",
            newline=""
        ) as fh:
            writer = csv.writer(fh)
            writer.writerow([
                "sensor_id", "site", "hour",
                "count", "min", "max", "mean"
            ])

            for sensor_id, hour, count, min_value, max_value, total in conn.execute("""
                SELECT sensor_id, hour, reading_count,
                       min_value, max_value, total_value
                FROM hourly
                ORDER BY sensor_id, hour
            """):
                writer.writerow([
                    sensor_id,
                    sensors[sensor_id]["site"],
                    hour,
                    count,
                    "%.3f" % min_value,
                    "%.3f" % max_value,
                    "%.3f" % (total / count)
                ])

        # Sort the small heap using the original ordering.
        hottest = sorted(
            top10,
            key=lambda item: (-item[0], item[2])
        )

        with open(
            os.path.join(args.out, "top10.csv"),
            "w",
            newline=""
        ) as fh:
            writer = csv.writer(fh)
            writer.writerow([
                "reading_id", "sensor_id", "ts", "value_c"
            ])

            for value, _, reading_id, sensor_id, ts in hottest:
                writer.writerow([
                    reading_id,
                    sensor_id,
                    ts,
                    "%.3f" % value
                ])

        summary = {
            "rows_read": rows_read,
            "bad_rows": bad_rows,
            "duplicates": duplicates,
            "unknown_sensor": unknown_sensor,
            "rows_used": rows_used
        }

        with open(
            os.path.join(args.out, "summary.json"),
            "w"
        ) as fh:
            json.dump(summary, fh, indent=2)

        conn.close()

    print(json.dumps(summary))


if __name__ == "__main__":
    main()
