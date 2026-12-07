"""Fetch the Mt. Bachelor 24-hour table and merge it into docs/data/ (CSV + sensors.json).
Idempotent: re-running never duplicates rows, and output is deterministic so git
only sees a change when there is new data."""
import csv, json, os
from collector import parse_table, URL, UA

FIELDS = ["sensor", "observed_at", "temp", "wind_dir_deg", "wind_avg", "wind_max", "snow_depth"]


def cell(v):
    if v in (None, ""):
        return ""
    v = float(v)
    return str(int(v)) if v == int(v) else str(v)


def update(text, data_dir):
    elevations, rows = parse_table(text)
    os.makedirs(data_dir, exist_ok=True)
    csv_path = os.path.join(data_dir, "readings.csv")
    merged = {}
    if os.path.exists(csv_path):
        with open(csv_path, newline="") as f:
            merged = {(r["sensor"], r["observed_at"]): r for r in csv.DictReader(f)}
    for r in rows:  # newer fetches overwrite older values (picks up corrections)
        merged[(r["sensor"], r["observed_at"])] = {
            "sensor": r["sensor"], "observed_at": r["observed_at"],
            **{k: cell(r.get(k)) for k in FIELDS[2:]}}
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n")
        w.writeheader()
        for key in sorted(merged, key=lambda k: (k[1], k[0])):
            w.writerow(merged[key])
    sp = os.path.join(data_dir, "sensors.json")
    known = {}
    if os.path.exists(sp):
        known = {s["name"]: s["elevation_ft"] for s in json.load(open(sp))}
    known.update(elevations)
    with open(sp, "w") as f:
        json.dump([{"name": n, "elevation_ft": e}
                   for n, e in sorted(known.items(), key=lambda x: x[1] or 0)], f, indent=1)
    return len(rows)


def main():
    import requests
    resp = requests.get(URL, headers=UA, timeout=30)
    resp.raise_for_status()
    n = update(resp.text, os.environ.get("BWA_DATA", "docs/data"))
    print(f"Merged {n} readings")


if __name__ == "__main__":
    main()
