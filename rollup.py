"""
Memory-efficient hourly roll-up of temperature readings.

Usage:
    python rollup.py <readings.csv> --out <folder>

Uses only the Python standard library.
Reads sensors.csv from the folder containing this script.
"""

import argparse
import csv
import heapq
import json
import math
import os
import re
import sys
from collections import deque

HERE = os.path.dirname(os.path.abspath(__file__))
TS_FORMAT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
RECENT_ID_LIMIT = 1001
TOP_N = 10
# Python 3.12+ uses Neumaier compensation for sum() of floats.
COMPENSATED_SUM = sys.version_info >= (3, 12)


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

    # One small aggregate per (sensor_id, hour) group.
    groups = {}

    # A copy arrives within the next 1,000 lines, so only recent IDs
    # need to be remembered for duplicate detection.
    recent_ids = deque()
    recent_id_set = set()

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
            if reading_id in recent_id_set:
                duplicates += 1
                continue

            if len(recent_ids) >= RECENT_ID_LIMIT:
                oldest = recent_ids.popleft()
                recent_id_set.remove(oldest)
            recent_ids.append(reading_id)
            recent_id_set.add(reading_id)

            # 4. Check whether the sensor is known.
            if sensor_id not in sensors:
                unknown_sensor += 1
                continue

            # 5. Convert Fahrenheit to Celsius when necessary.
            if sensors[sensor_id]["unit"] == "F":
                value = (value - 32) * 5 / 9

            rows_used += 1
            hour = ts[:13]

            # 6. Update the hourly aggregate for this sensor/hour.
            key = (sensor_id, hour)
            aggregate = groups.get(key)
            if aggregate is None:
                # Match Python's sum(): 0 + first_value.
                first_total = 0.0 + value
                groups[key] = [1, value, value, first_total, 0.0]
            else:
                aggregate[0] += 1
                if value < aggregate[1]:
                    aggregate[1] = value
                if value > aggregate[2]:
                    aggregate[2] = value

                total = aggregate[3]
                if COMPENSATED_SUM:
                    new_total = total + value
                    if abs(total) >= abs(value):
                        aggregate[4] += (total - new_total) + value
                    else:
                        aggregate[4] += (value - new_total) + total
                    aggregate[3] = new_total
                else:
                    aggregate[3] = total + value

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

        for sensor_id, hour in sorted(groups):
            count, min_value, max_value, total, compensation = groups[
                (sensor_id, hour)
            ]
            if compensation and math.isfinite(compensation):
                total += compensation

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

    print(json.dumps(summary))


if __name__ == "__main__":
    main()