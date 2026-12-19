"""
Hourly roll-up of temperature readings.

    python rollup.py <readings.csv> --out <folder>

Reads sensors.csv from the folder this script is in.
Works on small files. On the real, big files it uses far too much memory.
"""

import argparse
import csv
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
TS_FORMAT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("readings")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    with open(os.path.join(HERE, "sensors.csv"), newline="") as fh:
        sensors = {row["sensor_id"]: row for row in csv.DictReader(fh)}

    with open(a.readings, newline="") as fh:
        rows = list(csv.reader(fh))
    rows = rows[1:]

    bad_rows = duplicates = unknown_sensor = 0
    seen = set()
    good = []
    for row in rows:
        if len(row) != 4 or not TS_FORMAT.fullmatch(row[2]):
            bad_rows += 1
            continue
        try:
            value = float(row[3])
        except ValueError:
            bad_rows += 1
            continue
        reading_id, sensor_id, ts = row[0], row[1], row[2]
        if reading_id in seen:
            duplicates += 1
            continue
        seen.add(reading_id)
        if sensor_id not in sensors:
            unknown_sensor += 1
            continue
        if sensors[sensor_id]["unit"] == "F":
            value = (value - 32) * 5 / 9
        good.append({"reading_id": reading_id, "sensor_id": sensor_id, "ts": ts, "value_c": value})

    groups = {}
    for r in good:
        groups.setdefault((r["sensor_id"], r["ts"][:13]), []).append(r["value_c"])

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "hourly.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["sensor_id", "site", "hour", "count", "min", "max", "mean"])
        for sensor_id, hour in sorted(groups):
            values = groups[(sensor_id, hour)]
            w.writerow([sensor_id, sensors[sensor_id]["site"], hour, len(values), "%.3f" % min(values),
                        "%.3f" % max(values), "%.3f" % (sum(values) / len(values))])

    hottest = sorted(good, key=lambda r: (-r["value_c"], r["reading_id"]))[:10]
    with open(os.path.join(a.out, "top10.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["reading_id", "sensor_id", "ts", "value_c"])
        for r in hottest:
            w.writerow([r["reading_id"], r["sensor_id"], r["ts"], "%.3f" % r["value_c"]])

    summary = {"rows_read": len(rows), "bad_rows": bad_rows, "duplicates": duplicates,
               "unknown_sensor": unknown_sensor, "rows_used": len(good)}
    with open(os.path.join(a.out, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()

# build 6f9ba735
