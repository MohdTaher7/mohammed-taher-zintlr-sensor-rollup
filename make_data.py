"""
Makes a readings file of any size, so you can test with a big one. Same --seed gives the same file.

    python make_data.py readings_big.csv --rows 3000000
    python make_data.py other.csv --rows 500000 --seed 7

Needs sensors.csv next to this script. Do not commit the files you generate.
"""

import argparse
import csv
import os
import random
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SPAN_SECONDS = 14 * 24 * 3600


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--rows", type=int, default=3000000)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()

    rng = random.Random(a.seed)
    with open(os.path.join(HERE, "sensors.csv"), newline="") as fh:
        sensors = list(csv.DictReader(fh))
    base = {s["sensor_id"]: rng.uniform(14, 29) for s in sensors}
    start = datetime(2026, 5, 1, tzinfo=timezone.utc)
    step = SPAN_SECONDS / max(a.rows, 1)
    pending = {}
    written = 0

    with open(a.out, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["reading_id", "sensor_id", "ts", "value"])
        i = 0
        while written < a.rows:
            for row in pending.pop(written, []):
                w.writerow(row)
                written += 1
            if written >= a.rows:
                break
            i += 1
            s = sensors[rng.randrange(len(sensors))]
            when = start + timedelta(seconds=min(max(i * step + rng.uniform(-30, 30), 0), SPAN_SECONDS - 1))
            temp = base[s["sensor_id"]] + rng.gauss(0, 2.5)
            if rng.random() < 0.00002:
                temp = rng.uniform(60, 95)
            value = temp * 9 / 5 + 32 if s["unit"] == "F" else temp
            row = ["%012x" % rng.getrandbits(48), s["sensor_id"], when.strftime("%Y-%m-%dT%H:%M:%SZ"), "%.2f" % value]
            r = rng.random()
            if r < 0.002:
                row[3] = rng.choice(["ERR", "", "n/a", "--"])
            elif r < 0.003:
                row[2] = rng.choice(["", "not-a-time", when.strftime("%Y/%m/%d %H:%M")])
            elif r < 0.004:
                row = row[: rng.choice([2, 3])]
            elif r < 0.007:
                row[1] = "X%03d" % rng.randrange(900, 999)
            elif r < 0.022:
                pending.setdefault(written + rng.randrange(2, 900), []).append(row)
            w.writerow(row)
            written += 1
    print("wrote %d rows to %s" % (written, a.out))


if __name__ == "__main__":
    main()
