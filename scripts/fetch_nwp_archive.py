"""Fetch archived professional model forecasts for the AWF target points.

Source: Open-Meteo Previous Runs API (CC BY 4.0), which keeps the value each model
forecast for every hour 1 to 7 days before that hour. Models: GEM (Environment and
Climate Change Canada), ECMWF IFS 0.25 and NOAA GFS. These are the raw numerical models
that commercial services such as The Weather Network build their forecasts on; the
services' own issued forecasts are not publicly archived.

Responses are saved unchanged under data/raw/nwp_comparison (gitignored). Existing
files are reused, so the script can be re-run after an interruption.
"""

import json
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/raw/nwp_comparison"
API = "https://previous-runs-api.open-meteo.com/v1/forecast"
LEADS = range(1, 8)
GROUPS = {
    # name: (models, first date with data, last date)
    "gem_ecmwf": ("gem_seamless,ecmwf_ifs025", date(2024, 2, 1), date(2026, 12, 2)),
    "gfs": ("gfs_seamless", date(2021, 4, 1), date(2026, 12, 2)),
}
# Cities added after tuning ("patterns": false) need only the three-model period, which
# is all the correction layer trains on. One request carries all three models.
LATE_GROUPS = {"all3": ("gem_seamless,ecmwf_ifs025,gfs_seamless", date(2024, 2, 1), date(2026, 12, 2))}


def chunks(start, end, months=3):
    cur = start
    while cur < end:
        m = cur.month - 1 + months
        nxt = date(cur.year + m // 12, m % 12 + 1, 1)
        yield cur, min(nxt, end)
        cur = nxt


def main():
    network = json.loads((ROOT / "config/daily_network.json").read_text(encoding="utf-8"))
    targets = [s for s in network["stations"] if s["role"] == "target"]
    hourly = ",".join(f"{v}_previous_day{k}" for v in ("temperature_2m", "precipitation") for k in LEADS)
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = []
    for s in targets:
        groups = GROUPS if s.get("patterns", True) else LATE_GROUPS
        jobs += [(s, g, a, b, groups[g][0]) for g, (_, first, last) in groups.items() for a, b in chunks(first, last)]
    for n, (s, g, a, b, models) in enumerate(jobs, 1):
        path = OUT / f"{s['id']}_{g}_{a}.json"
        if path.exists():
            continue
        # One extra day so the climate day ending 06 UTC on the last date is complete.
        url = (f"{API}?latitude={s['lat']}&longitude={s['lon']}&hourly={hourly}&models={models}"
               f"&start_date={a}&end_date={b}&timezone=GMT")
        for attempt in range(6):
            try:
                with urllib.request.urlopen(url, timeout=120) as r:
                    body = r.read()
                break
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 5:
                    print("rate limited, waiting 65 s", flush=True); time.sleep(65); continue
                raise
        payload = {"retrieved_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "url": url,
                   "station_identifier": s["id"], "response": json.loads(body)}
        path.write_text(json.dumps(payload), encoding="utf-8")
        print(f"{n}/{len(jobs)} {s['label']} {g} {a}", flush=True)
        time.sleep(1.5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
