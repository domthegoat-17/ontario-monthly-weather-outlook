"""Professional model forecasts (GEM, ECMWF IFS, GFS) for the AWF target points.

Source: Open-Meteo Previous Runs API (CC BY 4.0). For every hour it keeps the value each
model forecast 1 to 7 days earlier ("previous_dayK"), and for future hours the latest
run ("day 0"). Hourly values are reduced to the ECCC climate day, 06 UTC to 06 UTC, as
max and min temperature and total precipitation. A day counts only if all 24 hours are
present.

Two stores, both raw responses saved unchanged with provenance (gitignored):

- data/raw/nwp_comparison: the history fetched by scripts/fetch_nwp_archive.py. A city
  added later gets its history from backfill_archive, which the daily update calls with
  a per-run request budget so a batch of new cities fills in over a few runs.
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

import json
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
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
        if p["station_identifier"] not in station_ids:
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


BACKFILL_GROUP = "all3"
BACKFILL_FIRST = date(2024, 2, 1)   # the correction layer's first issue day (mos_eval.FIRST_ISSUE)
BACKFILL_MONTHS = 3
BACKFILL_LAG_DAYS = 10              # newer days come from the live responses (LIVE_PAST_DAYS)


def backfill_jobs(root, stations, today):
    """(station, chunk start, chunk end, path, backfill end) for history chunks a target lacks.

    Only targets with no history at all are backfilled, so the cities the correction
    layer was tuned and tested on keep exactly the files they were tested with. Chunks
    are three calendar months from BACKFILL_FIRST, the last one ending BACKFILL_LAG_DAYS
    before ``today``; one request carries all three models.
    """
    folder = Path(root) / ARCHIVE_DIR
    have = {p.name.split("_")[0] for p in folder.glob("*.json")} if folder.exists() else set()
    end = today - timedelta(days=BACKFILL_LAG_DAYS)
    jobs = []
    for s in stations:
        done = sorted(folder.glob(f"{s['id']}_{BACKFILL_GROUP}_*.json")) if folder.exists() else []
        if s["id"] in have and not done:
            continue
        # A backfill keeps the end date it started with (stored in every chunk), so it
        # only fills its own gaps; after that the live responses extend the history.
        if done:
            planned = json.loads(done[0].read_text(encoding="utf-8")).get("backfill_end")
            if planned is None:
                continue   # fetched by scripts/fetch_nwp_archive.py, complete by construction
            stop = date.fromisoformat(planned)
        else:
            stop = end
        cur = BACKFILL_FIRST
        while cur < stop:
            m = cur.month - 1 + BACKFILL_MONTHS
            nxt = date(cur.year + m // 12, m % 12 + 1, 1)
            path = folder / f"{s['id']}_{BACKFILL_GROUP}_{cur}.json"
            if not path.exists():
                jobs.append((s, cur, min(nxt, stop), path, stop))
            cur = nxt
    return jobs


def _fetch_history(job, hourly):
    s, a, b, path, stop = job
    url = (f"{API}?latitude={s['lat']}&longitude={s['lon']}&hourly={hourly}&models={','.join(MODELS)}"
           f"&start_date={a}&end_date={b}&timezone=GMT")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=180) as r:
                body = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504) and attempt < 3:
                time.sleep(65); continue
            raise
        except OSError:
            # Long requests are sometimes dropped mid-way; a pause and a retry usually works.
            if attempt < 3:
                time.sleep(20 * (attempt + 1)); continue
            raise
    payload = {"retrieved_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "url": url,
               "station_identifier": s["id"], "source": "Open-Meteo Previous Runs API, CC BY 4.0",
               "backfill_end": str(stop), "response": json.loads(body)}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload), encoding="utf-8")
    tmp.replace(path)
    return job


def backfill_archive(root, stations, today=None, max_requests=120, max_minutes=20, workers=4, progress=None):
    """Fetch missing model history for newly added targets, within a per-call budget.

    A three-month, three-model request takes the service 20 to 60 seconds and counts as
    about 30 calls against Open-Meteo's free daily limit, so one run fetches at most
    ``max_requests`` chunks and stops starting new ones after ``max_minutes``; the rest
    follows on the next runs. Jobs run city by city, so early cities finish first.
    Returns {"fetched": n, "remaining": n, "errors": [...]}. Never raises for network errors.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    today = today or issue_date_for(datetime.now(timezone.utc))
    jobs = backfill_jobs(root, stations, today)
    hourly = ",".join(f"{v}_previous_day{k}" for v in ("temperature_2m", "precipitation") for k in range(1, MAX_PREVIOUS_DAY + 1))
    deadline = time.monotonic() + max_minutes * 60
    fetched, errors, queue = 0, [], list(jobs[:max_requests])
    with ThreadPoolExecutor(workers) as ex:
        running = set()
        while queue or running:
            while queue and len(running) < workers and time.monotonic() < deadline and len(errors) < 3:
                running.add(ex.submit(_fetch_history, queue.pop(0), hourly))
            if not running:
                break
            done = next(as_completed(running))
            running.discard(done)
            try:
                s, a = done.result()[:2]
                fetched += 1
                if progress:
                    progress(f"model history {s['label']} {a}")
            except (OSError, ValueError) as exc:
                errors.append({"source": "nwp_history", "error": str(exc)[:200]})
    return {"fetched": fetched, "remaining": len(jobs) - fetched, "errors": errors}


def live_url(station):
    hourly = ",".join(f"{v}{tag}" for v in ("temperature_2m", "precipitation")
                      for tag in [""] + [f"_previous_day{k}" for k in range(1, MAX_PREVIOUS_DAY + 1)])
    return (f"{API}?latitude={station['lat']}&longitude={station['lon']}&hourly={hourly}"
            f"&models={','.join(MODELS)}&past_days={LIVE_PAST_DAYS}&forecast_days={LIVE_FORECAST_DAYS}&timezone=GMT")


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
    for s in stations:
        path = folder / f"{s['id']}_{today}.json"
        if not offline and not path.exists():
            try:
                for attempt in range(4):
                    try:
                        with urllib.request.urlopen(live_url(s), timeout=90) as r:
                            body = r.read()
                        break
                    except urllib.error.HTTPError as e:
                        if e.code == 429 and attempt < 3:
                            time.sleep(30); continue
                        raise
                payload = {"retrieved_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "url": live_url(s),
                           "station_identifier": s["id"], "source": "Open-Meteo Previous Runs API, CC BY 4.0",
                           "response": json.loads(body)}
                path.write_text(json.dumps(payload), encoding="utf-8")
                if progress:
                    progress(f"nwp {s['label']}")
            except (OSError, ValueError) as exc:
                errors.append({"station": s["id"], "source": "nwp", "error": str(exc)[:200]})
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
