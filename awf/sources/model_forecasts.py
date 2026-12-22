"""Professional model forecasts (GEM, ECMWF IFS, GFS) for the AWF target points.

Source: Open-Meteo Previous Runs API (CC BY 4.0). For every hour it keeps the value each
model forecast 1 to 7 days earlier ("previous_dayK"), and for future hours the latest
run ("day 0"). Hourly values are reduced to the ECCC climate day, 06 UTC to 06 UTC, as
max and min temperature and total precipitation. A day counts only if all 24 hours are
present.

Two stores, both raw responses saved unchanged with provenance (gitignored):

- data/raw/nwp_comparison: the history fetched by scripts/fetch_nwp_archive.py.
- data/raw/nwp_live: one response per station per run day, fetched by the daily update.
  It carries the last 40 days of previous_dayK values (extending the history) and the
  latest run for the coming days (the live inputs).

Lead mapping, chosen so the test is conservative: AWF day L (target = issue date + L)
is trained and tested on previous_day(L+1). For an hour t that value comes from a run
24(L+1) to 24(L+1)+5 hours before t. Live day L uses the newest run, started at or
after 00 UTC on the issue date, so for every hour of the target climate day its age is
at most the archived one (equal only in the last six hours). The issue date is the UTC
date 10 hours ago, by which time all three 00 UTC runs are normally published. Day 7
would need previous_day8, which the archive does not keep; it reuses the day-6 inputs
and is labelled as not separately tested.
"""

import http.client
import json
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

MODELS = ("gem_seamless", "ecmwf_ifs025", "gfs_seamless")
MODEL_LABELS = {"gem_seamless": "GEM (ECCC)", "ecmwf_ifs025": "ECMWF IFS", "gfs_seamless": "GFS (NOAA)"}
MAX_PREVIOUS_DAY = 7
ARCHIVE_DIR = "data/raw/nwp_comparison"
LIVE_DIR = "data/raw/nwp_live"
API = "https://previous-runs-api.open-meteo.com/v1/forecast"
LIVE_PAST_DAYS = 40
LIVE_FORECAST_DAYS = 10


ISSUE_DELAY_HOURS = 10


def issue_date_for(moment):
    """Issue date for a UTC datetime: the date whose 00 UTC runs are surely available."""
    return (moment - timedelta(hours=ISSUE_DELAY_HOURS)).date()


def archive_k(lead):
    """previous_dayK used for AWF lead ``lead`` (0 = the issue day itself)."""
    return min(lead + 1, MAX_PREVIOUS_DAY)


def climate_days(times, temps, precs):
    """Reduce hourly series to {climate day: (tmax, tmin, precip)} for complete days."""
    buckets = defaultdict(lambda: ([], []))
    for t, tv, pv in zip(times, temps, precs):
        day = (t - timedelta(hours=6)).date()
        buckets[day][0].append(tv); buckets[day][1].append(pv)
    out = {}
    for day, (tv, pv) in buckets.items():
        if len(tv) == 24 and all(v is not None for v in tv):
            pr = sum(pv) if all(v is not None for v in pv) else float("nan")
            out[day] = (max(tv), min(tv), pr)
    return out


def _parse(payload):
    """Yield (model, key K or 0, {day: values}) from one saved response."""
    hr = payload["response"]["hourly"]
    times = [datetime.fromisoformat(t) for t in hr["time"]]
    requested = payload["url"].split("models=")[1].split("&")[0].split(",")
    for model in requested:
        suffix = f"_{model}" if len(requested) > 1 else ""
        for k in range(0, MAX_PREVIOUS_DAY + 1):
            tag = "" if k == 0 else f"_previous_day{k}"
            tk, pk = f"temperature_2m{tag}{suffix}", f"precipitation{tag}{suffix}"
            if tk not in hr:
                continue
            yield model, k, climate_days(times, hr[tk], hr.get(pk, [None] * len(times)))


def load_history(root, station_ids, through=None):
    """{(model, station): {K: {day: (tmax, tmin, prcp)}}} for K = 1..7.

    Archive files are read first; live files only add days the archive lacks, so an
    earlier retrieval is never replaced. Live files belonging to issue dates after
    ``through`` are ignored, which lets a replay see only what existed at the time.
    """
    out = defaultdict(lambda: defaultdict(dict))
    root = Path(root)
    for path in sorted((root / ARCHIVE_DIR).glob("*.json")):
        p = json.loads(path.read_text(encoding="utf-8"))
        if p["station_identifier"] not in station_ids:
            continue
        for model, k, days in _parse(p):
            if k == 0:
                continue
            out[(model, p["station_identifier"])][k].update(days)
    for path in sorted((root / LIVE_DIR).glob("*.json")):
        p = json.loads(path.read_text(encoding="utf-8"))
        if p["station_identifier"] not in station_ids or "hourly" not in p["response"]:
            continue
        retrieved = datetime.fromisoformat(p["retrieved_utc"].replace("Z", "+00:00"))
        if through and issue_date_for(retrieved) > through:
            continue
        for model, k, days in _parse(p):
            if k == 0:
                continue
            store = out[(model, p["station_identifier"])][k]
            for day, v in days.items():
                # Only climate days fully in the past at retrieval time.
                end = datetime.combine(day + timedelta(days=1), datetime.min.time(), timezone.utc) + timedelta(hours=6)
                if end <= retrieved and day not in store:
                    store[day] = v
    return out


def live_url(station):
    hourly = ",".join(f"{v}{tag}" for v in ("temperature_2m", "precipitation")
                      for tag in [""] + [f"_previous_day{k}" for k in range(1, MAX_PREVIOUS_DAY + 1)])
    return (f"{API}?latitude={station['lat']}&longitude={station['lon']}&hourly={hourly}"
            f"&models={','.join(MODELS)}&past_days={LIVE_PAST_DAYS}&forecast_days={LIVE_FORECAST_DAYS}&timezone=GMT")


RETRY_WAITS = (5, 20)       # seconds between attempts for one city
TIMEOUT_SECONDS = 45
DOWNLOAD_ERRORS = (OSError, ValueError, http.client.HTTPException)


def _download(url):
    """Response body, retrying time-outs, dropped connections and busy replies."""
    for wait in (*RETRY_WAITS, None):
        try:
            with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as r:
                return json.loads(r.read())
        except DOWNLOAD_ERRORS as exc:
            if isinstance(exc, urllib.error.HTTPError) and exc.code not in (429, 500, 502, 503, 504):
                raise
            if wait is None:
                raise
            time.sleep(wait)


def _covers(payload, day):
    """True when at least one model in a response has a complete forecast for ``day``."""
    try:
        return any(day in days for days in live_inputs(payload)[0].values())
    except (KeyError, IndexError, TypeError):
        return False


def fetch_live(root, stations, today=None, offline=False, progress=None):
    """Fetch (or, offline, reuse) one live response per target for the run day.

    Returns ({station: payload}, errors). A failed fetch falls back to the newest saved
    response for that station, recorded as an error, so the caller can decide whether
    the inputs are fresh enough.
    """
    root = Path(root)
    folder = root / LIVE_DIR
    folder.mkdir(parents=True, exist_ok=True)
    today = today or issue_date_for(datetime.now(timezone.utc))
    out, errors = {}, []
    waiting = [] if offline else [s for s in stations if not (folder / f"{s['id']}_{today}.json").exists()]
    # Two passes: a city that still fails after its own retries gets another chance once
    # the rest are done. If the first pass gets nothing at all, the source is down.
    for last_pass in (False, True):
        failed = []
        for s in waiting:
            try:
                response = _download(live_url(s))
                payload = {"retrieved_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "url": live_url(s),
                           "station_identifier": s["id"], "source": "Open-Meteo Previous Runs API, CC BY 4.0",
                           "response": response}
                if not _covers(payload, today + timedelta(days=1)):
                    raise ValueError("response has no complete forecast for tomorrow")
                (folder / f"{s['id']}_{today}.json").write_text(json.dumps(payload), encoding="utf-8")
                if progress:
                    progress(f"model forecast {s['label']}")
            except DOWNLOAD_ERRORS as exc:
                failed.append((s, {"station": s["id"], "source": "nwp", "error": str(exc)[:200]}))
                if len(failed) >= 5 and len(failed) == waiting.index(s) + 1:
                    failed += [(r, {"station": r["id"], "source": "nwp", "error": "skipped: source not responding"})
                               for r in waiting[waiting.index(s) + 1:]]
                    break
        if last_pass or len(failed) == len(waiting):
            errors += [e for _, e in failed]
            break
        waiting = [s for s, _ in failed]
    for s in stations:
        candidates = sorted(p for p in folder.glob(f"{s['id']}_*.json") if p.stem.split("_")[-1] <= str(today))
        if candidates:
            out[s["id"]] = json.loads(candidates[-1].read_text(encoding="utf-8"))
        else:
            errors.append({"station": s["id"], "source": "nwp", "error": "no saved model forecast"})
    return out, errors


def live_inputs(payload):
    """Latest-run climate-day values {model: {day: (tmax, tmin, prcp)}} and the retrieval time."""
    out = {}
    for model, k, days in _parse(payload):
        if k == 0:
            out[model] = days
    return out, payload["retrieved_utc"]
