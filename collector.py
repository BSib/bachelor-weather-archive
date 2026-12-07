"""Bachelor Weather Archive - table parser (used by archive.py).

Fetches the Mt. Bachelor 24-hour weather Markdown table, stores the raw
snapshot, parses the wide table into one row per (sensor, hour), and upserts
into SQLite. Safe to run repeatedly (hourly is plenty).

Units are NOT stated by the source. Likely deg F, mph, inches - verify against
the live page before labelling charts.
"""
import hashlib
import re
import sqlite3
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

URL = "https://api.mtbachelor.com/api/v1/dor/agent-friendly/24-hour-weather"
UA = {"User-Agent": "BachelorWeatherArchive/0.1 (contact: email.plight_9f@icloud.com)"}
LOCAL_TZ = ZoneInfo("America/Los_Angeles")  # source times have no zone

METRICS = {
    "Temperature": "temp",
    "Wind Dir Avg": "wind_dir_deg",
    "Wind Speed Avg": "wind_avg",
    "Wind Speed Max": "wind_max",
    "Depth": "snow_depth",
}
HEADER_RE = re.compile(r"^(?:(\d+)'\s+)?(.+?):\s*(.+)$")  # "6300' West Village: Temperature"

SCHEMA = """
CREATE TABLE IF NOT EXISTS sensors (
  name TEXT PRIMARY KEY, elevation_ft INTEGER);
CREATE TABLE IF NOT EXISTS readings (
  sensor TEXT NOT NULL REFERENCES sensors(name),
  observed_at TEXT NOT NULL,            -- UTC, ISO 8601
  temp REAL, wind_dir_deg REAL, wind_avg REAL, wind_max REAL, snow_depth REAL,
  first_seen TEXT NOT NULL,
  PRIMARY KEY (sensor, observed_at));
CREATE TABLE IF NOT EXISTS raw_snapshots (
  sha256 TEXT PRIMARY KEY, fetched_at TEXT NOT NULL, body TEXT NOT NULL);
"""


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def to_num(cell):
    cell = cell.replace("°", "").strip()
    return float(cell) if cell else None


def parse_table(text):
    """Return (sensors {name: elevation}, rows [dict])."""
    lines = [l for l in text.splitlines() if l.lstrip().startswith("|")]
    if len(lines) < 3:
        raise ValueError("No Markdown table found")
    header = split_row(lines[0])
    cols, elevations, cur_elev = [], {}, None  # cols[i] = (sensor, field) | None
    for h in header[1:]:
        m = HEADER_RE.match(h)
        if not m or m.group(3) not in METRICS:
            raise ValueError(f"Unrecognised column: {h!r}")  # fail loudly on format change
        elev, sensor, metric = m.groups()
        if elev:
            cur_elev = int(elev)
        elevations.setdefault(sensor, cur_elev)
        cols.append((sensor, METRICS[metric]))

    rows = {}
    for line in lines[2:]:  # skip header + separator
        cells = split_row(line)
        try:  # summary rows ("24-Hr Low Temp", ...) fail here and are skipped
            local = datetime.strptime(cells[0], "%b %d, %Y %I:%M %p").replace(tzinfo=LOCAL_TZ)
        except ValueError:
            continue
        values = cells[1:]
        if not any(values):  # blank placeholder rows (e.g. stale Nov 17-18 rows)
            continue
        ts = local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for (sensor, field), cell in zip(cols, values):
            rows.setdefault((sensor, ts), {})[field] = to_num(cell)
    out = [{"sensor": s, "observed_at": t, **f} for (s, t), f in rows.items()]
    return elevations, out


def store(db, text, fetched_at):
    elevations, rows = parse_table(text)
    db.executescript(SCHEMA)
    digest = hashlib.sha256(text.encode()).hexdigest()
    db.execute("INSERT OR IGNORE INTO raw_snapshots VALUES (?,?,?)", (digest, fetched_at, text))
    for name, elev in elevations.items():
        db.execute("INSERT OR IGNORE INTO sensors VALUES (?,?)", (name, elev))
    for r in rows:
        r.setdefault("snow_depth", None)
        db.execute(
            """INSERT INTO readings (sensor, observed_at, temp, wind_dir_deg, wind_avg,
                                     wind_max, snow_depth, first_seen)
               VALUES (:sensor,:observed_at,:temp,:wind_dir_deg,:wind_avg,:wind_max,
                       :snow_depth,:fs)
               ON CONFLICT(sensor, observed_at) DO UPDATE SET
                 temp=excluded.temp, wind_dir_deg=excluded.wind_dir_deg,
                 wind_avg=excluded.wind_avg, wind_max=excluded.wind_max,
                 snow_depth=excluded.snow_depth""",
            {**r, "fs": fetched_at},
        )
    db.commit()
    return len(rows)


def main(db_path="bachelor.db"):
    import requests
    resp = requests.get(URL, headers=UA, timeout=30)
    resp.raise_for_status()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with sqlite3.connect(db_path) as db:
        n = store(db, resp.text, now)
    print(f"{now}: upserted {n} readings")


if __name__ == "__main__":
    main(*sys.argv[1:])
