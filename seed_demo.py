"""Create fake data in docs/data-demo/ (git-ignored). View it at http://localhost:8000/?demo"""
import csv, json, math, os, random
from datetime import datetime, timedelta, timezone
from archive import FIELDS, cell

OUT = "docs/data-demo"
SENSORS = {"West Village": 6300, "Sunrise": 7300, "Cloud Chaser": 7700, "Northwest": 8000, "Summit": 9065}
os.makedirs(OUT, exist_ok=True)
now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
rows = []
for name, elev in SENSORS.items():
    for h in range(14 * 24):
        t = now - timedelta(hours=h)
        temp = 30 - (elev - 6300) / 300 + 6 * math.sin((t.hour - 9) / 24 * 2 * math.pi) \
               + 5 * math.sin(h / 60) + random.uniform(-1, 1)
        wind = max(0, (elev - 6000) / 250 + 8 * math.sin(h / 17) + random.uniform(-3, 3))
        depth = round(40 + 10 * math.sin(h / 90)) if name == "West Village" else None
        rows.append(dict(sensor=name, observed_at=t.strftime("%Y-%m-%dT%H:%M:%SZ"), temp=cell(round(temp)),
                         wind_dir_deg=cell(int(random.gauss(230, 50)) % 360), wind_avg=cell(round(wind)),
                         wind_max=cell(round(wind * 1.4)), snow_depth=cell(depth)))
rows.sort(key=lambda r: (r["observed_at"], r["sensor"]))
with open(f"{OUT}/readings.csv", "w", newline="") as f:
    w = csv.DictWriter(f, FIELDS, lineterminator="\n")
    w.writeheader(); w.writerows(rows)
json.dump([{"name": n, "elevation_ft": e} for n, e in SENSORS.items()], open(f"{OUT}/sensors.json", "w"))
print("Created docs/data-demo/")
