"""Daily observations for the adaptive network: ECCC, NOAA GHCN-Daily and NWS daily climate reports.

Every data response is archived with provenance in ``data/raw/daily`` before it is parsed.
Values keep their source meaning: missing stays NaN and is never zero-filled, rejected
quality flags are dropped, and preliminary NWS reports are marked so they can be
replaced by the quality-controlled GHCN-Daily value once it is published.
"""

import csv
import io
import json
import math
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import numpy as np

from .storage import Store, RetrievalError, CacheMiss, _atomic_write

VARS = ("TMAX", "TMIN", "PRCP", "SNOW", "SNWD")
UNITS = {"TMAX": "degC", "TMIN": "degC", "PRCP": "mm", "SNOW": "cm", "SNWD": "cm"}
ECCC_FIELDS = {"TMAX": "MAX_TEMPERATURE", "TMIN": "MIN_TEMPERATURE", "PRCP": "TOTAL_PRECIPITATION",
               "SNOW": "TOTAL_SNOW", "SNWD": "SNOW_ON_GROUND"}
# Flags accepted as usable daily values. Anything else (accumulated, missing,
# uncertain) is dropped rather than guessed. T is trace, E is estimated.
ECCC_OK_FLAGS = (None, "", "T", "E")
STORE_DIR = "data/raw/daily"
REFRESH_DAYS = 62
# Stations downloaded at the same time. Downloads spend most of their time waiting
# on the servers, so a few parallel requests cut the run time a lot while staying
# polite to free public services.
WORKERS = 6
SOURCE_LABELS = {"eccc": "observed", "ghcnd": "observed", "nws_cli": "preliminary"}


def load_network(root):
    config = json.loads((Path(root) / "config/daily_network.json").read_text(encoding="utf-8"))
    ids = [s["id"] for s in config["stations"]]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate station in daily network")
    if not any(s["role"] == "target" for s in config["stations"]):
        raise ValueError("Daily network needs at least one target station")
    return config


def blocks(start, today):
    """Deterministic request windows so archived history URLs stay stable.

    Completed five-year periods, then single years, then months. A block that ends
    within REFRESH_DAYS of today is refreshed on each run to pick up new days and
    source revisions; older blocks are fetched once and reused.
    """
    out, cursor = [], start
    while cursor <= today:
        if cursor.month == 1 and cursor.day == 1 and cursor.year % 5 == 0 and date(cursor.year + 4, 12, 31) < today - timedelta(days=REFRESH_DAYS):
            end = date(cursor.year + 4, 12, 31)
        elif cursor.month == 1 and cursor.day == 1 and date(cursor.year, 12, 31) < today - timedelta(days=REFRESH_DAYS):
            end = date(cursor.year, 12, 31)
        else:
            nxt = date(cursor.year + (cursor.month == 12), cursor.month % 12 + 1, 1)
            end = min(nxt - timedelta(days=1), today)
        out.append((cursor, end, end >= today - timedelta(days=REFRESH_DAYS)))
        cursor = end + timedelta(days=1)
    return out


def eccc_url(station, start, end):
    props = ["CLIMATE_IDENTIFIER", "LOCAL_DATE"] + [f for v in VARS for f in (ECCC_FIELDS[v], ECCC_FIELDS[v] + "_FLAG")]
    return "https://api.weather.gc.ca/collections/climate-daily/items?" + urlencode(
        {"CLIMATE_IDENTIFIER": station, "datetime": f"{start}/{end}", "limit": 10000, "f": "json",
         "properties": ",".join(props), "sortby": "LOCAL_DATE"})


def ghcnd_url(station, start, end):
    return "https://www.ncei.noaa.gov/access/services/data/v1?" + urlencode(
        {"dataset": "daily-summaries", "stations": station, "startDate": str(start), "endDate": str(end),
         "dataTypes": "TMAX,TMIN,PRCP,SNOW,SNWD", "format": "csv", "units": "metric",
         "includeAttributes": "true", "includeStationName": "true", "includeStationLocation": "1"})


def parse_eccc(body, station, start, end):
    page = json.loads(body)
    if page.get("type") != "FeatureCollection":
        raise ValueError("ECCC response is not a FeatureCollection")
    if page.get("numberMatched", 0) > len(page["features"]):
        raise ValueError("ECCC block exceeds a single page; shorten the block")
    rows = {}
    for feature in page["features"]:
        p = feature["properties"]
        if str(p["CLIMATE_IDENTIFIER"]) != station:
            raise ValueError("Unexpected station in ECCC response")
        day = date.fromisoformat(p["LOCAL_DATE"][:10])
        if not start <= day <= end or day in rows:
            raise ValueError("ECCC date outside block or duplicated")
        values = {}
        for var in VARS:
            raw, flag = p.get(ECCC_FIELDS[var]), p.get(ECCC_FIELDS[var] + "_FLAG")
            flag = str(flag).strip() if flag is not None else None
            if isinstance(raw, (int, float)) and not isinstance(raw, bool) and math.isfinite(raw) and flag in ECCC_OK_FLAGS:
                values[var] = float(raw)
        rows[day] = values
    return rows


def parse_ghcnd(body, station, start, end):
    text = body.decode("utf-8")
    reader = csv.DictReader(io.StringIO(text))
    rows, meta = {}, {}
    for r in reader:
        if r["STATION"] != station:
            raise ValueError("Unexpected station in GHCN-Daily response")
        day = date.fromisoformat(r["DATE"])
        if not start <= day <= end or day in rows:
            raise ValueError("GHCN-Daily date outside block or duplicated")
        meta = {"name": r.get("NAME"), "lat": float(r["LATITUDE"]) if r.get("LATITUDE") else None,
                "lon": float(r["LONGITUDE"]) if r.get("LONGITUDE") else None}
        values = {}
        for var in VARS:
            raw = (r.get(var) or "").strip()
            attrs = (r.get(var + "_ATTRIBUTES") or "").split(",")
            qflag = attrs[1].strip() if len(attrs) > 1 else ""
            if raw and not qflag:  # a nonblank quality flag means the value failed NCEI QC
                value = float(raw)
                if var in ("SNOW", "SNWD"):
                    value /= 10.0  # metric GHCN snow is mm; the project unit is cm
                values[var] = value
        rows[day] = values
    return rows, meta


MONTHS = {m: i for i, m in enumerate(("JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER "
                                       "OCTOBER NOVEMBER DECEMBER").split(), 1)}


def _cli_value(token, kind):
    token = token.strip()
    if token == "M" or not token:
        return None
    if token == "T":
        return 0.0
    value = float(token)
    if kind == "F":
        return round((value - 32) * 5 / 9, 1)
    if kind == "IN":
        return round(value * 25.4, 1)
    return round(value * 2.54, 1)  # snow inches to cm


def parse_cli(text):
    """Parse a final NWS CLI report: values for the day the summary names.

    Only reports labelled YESTERDAY are accepted, so a same-day partial report is
    never read as a complete day. Returns (date, values) or None.
    """
    head = re.search(r"CLIMATE SUMMARY FOR ([A-Z]+) (\d{1,2}) (\d{4})", text)
    if not head or head.group(1) not in MONTHS:
        return None
    day = date(int(head.group(3)), MONTHS[head.group(1)], int(head.group(2)))
    if not re.search(r"TEMPERATURE \(F\)\s*\n\s*YESTERDAY", text):
        return None
    values = {}
    for var, pattern, kind in (("TMAX", r"\n\s*MAXIMUM\s+(-?\d+|M)", "F"), ("TMIN", r"\n\s*MINIMUM\s+(-?\d+|M)", "F"),
                               ("PRCP", r"PRECIPITATION \(IN\)\s*\n\s*YESTERDAY\s+([\d.]+|T|M)", "IN"),
                               ("SNOW", r"SNOWFALL \(IN\)\s*\n\s*YESTERDAY\s+([\d.]+|T|M)", "SNOWIN"),
                               ("SNWD", r"\n\s*SNOW DEPTH\s+(\d+|T|M)", "SNOWIN")):
        m = re.search(pattern, text)
        if m:
            v = _cli_value(m.group(1), kind)
            if v is not None:
                values[var] = v
    return day, values


class DailyData:
    """In-memory station x day x variable array with per-value source labels."""

    def __init__(self, stations, start, end):
        self.stations = [s["id"] for s in stations]
        self.start, self.end = start, end
        n = (end - start).days + 1
        self.values = np.full((n, len(self.stations), len(VARS)), np.nan, dtype=np.float64)
        self.preliminary = np.zeros((n, len(self.stations)), dtype=bool)

    def index(self, day):
        return (day - self.start).days

    def put(self, station, rows, preliminary=False):
        j = self.stations.index(station)
        for day, values in rows.items():
            if not self.start <= day <= self.end:
                continue
            i = self.index(day)
            if preliminary:
                # Preliminary reports only fill days with no quality-controlled value.
                if not np.all(np.isnan(self.values[i, j])):
                    continue
                self.preliminary[i, j] = True
            else:
                self.values[i, j] = np.nan
                self.preliminary[i, j] = False
            for var, value in values.items():
                self.values[i, j, VARS.index(var)] = value

    def dates(self):
        return [self.start + timedelta(days=i) for i in range(self.values.shape[0])]


def _get(store, url, refresh, offline, errors=None, station=None):
    """Fetch a block. A failed refresh falls back to the archived copy, recorded as an error."""
    if offline:
        return store.fetch(url, offline=True)
    try:
        return store.fetch(url, refresh=refresh)
    except RetrievalError as exc:
        if isinstance(exc, CacheMiss) or errors is None:
            raise
        body, source = store.fetch(url, offline=True)  # raises CacheMiss if nothing archived
        errors.append({"station": station, "url": url, "error": str(exc)[:300], "used_archived_copy": True})
        return body, source


def _older_copy(store, station, start, end, make_url, parse):
    """The best archived version of a block that cannot be downloaded.

    The newest block ends today, so its URL changes daily; the block saved on an earlier
    day still holds all but the latest observations. A finished year or five-year period
    gets a new, longer block, so its months or years are put back together instead.
    Returns (rows, meta, source) or None.
    """
    def saved(a, b):
        for back in range(0, min((b - a).days, 31) + 1):
            try:
                body, source = store.fetch(make_url(station, a, b - timedelta(days=back)), offline=True)
                rows, meta = parse(body, station, a, b) if body.strip() else ({}, {})
            except (RetrievalError, ValueError, KeyError):
                continue
            if rows:
                return rows, meta, source
        return None

    whole = saved(start, end)
    if whole or (end - start).days <= 31:
        return whole
    rows, meta, source, cursor = {}, {}, None, start
    by_year = (end - start).days > 366
    while cursor <= end:
        nxt = date(cursor.year + 1, 1, 1) if by_year else date(cursor.year + (cursor.month == 12), cursor.month % 12 + 1, 1)
        part = _older_copy(store, station, cursor, min(end, nxt - timedelta(days=1)), make_url, parse)
        if part:
            rows.update(part[0]); meta, source = part[1] or meta, part[2]
        cursor = nxt
    return (rows, meta, source) if rows else None


def cli_reports(store, code, after, through, offline, log):
    """Fetch final NWS CLI reports for dates after ``after`` through ``through``.

    The listing is navigation only and is not archived; each report is archived.
    Offline, previously archived reports are found through the archive manifest.
    """
    rows, sources = {}, []
    if after >= through:
        return rows, sources
    listing = None
    if not offline:
        try:
            listing = json.loads(store.fetch_index(f"https://api.weather.gov/products/types/CLI/locations/{code}"))
        except RetrievalError as exc:
            # Reports saved on earlier days still count when the service is down.
            log.append({"source": "nws_cli", "location": code, "error": str(exc)[:200]})
            offline = True
    if listing is None:
        manifest = store._manifest()
        urls = [u for u in manifest["latest"] if u.startswith("https://api.weather.gov/products/")
                and manifest["latest"][u].get("cli_location") == code]
        candidates = [(manifest["latest"][u].get("issuance_time", ""), u) for u in urls]
    else:
        candidates = [(g["issuanceTime"], g["@id"]) for g in listing.get("@graph", [])]
    wanted = {after + timedelta(days=k) for k in range(1, (through - after).days + 1)}
    for issued, url in sorted(candidates, reverse=True):
        stamp = datetime.fromisoformat(issued) if issued else None
        if stamp is not None:
            # Final reports for day D are issued in the early hours of D+1 local time.
            report_day = (stamp - timedelta(hours=12)).date()
            if report_day not in wanted or report_day in rows:
                continue
        try:
            body, source = store.fetch(url, offline=offline)
        except CacheMiss:
            continue
        if "cli_location" not in source:
            source = _tag_cli_source(store, url, code, issued) or source
        parsed = parse_cli(json.loads(body).get("productText", ""))
        if parsed and parsed[0] in wanted and parsed[0] not in rows and parsed[1]:
            rows[parsed[0]] = parsed[1]
            sources.append(source)
        if len(rows) == len(wanted):
            break
    log.append({"source": "nws_cli", "location": code, "days_filled": len(rows), "days_wanted": len(wanted)})
    return rows, sources


def _tag_cli_source(store, url, code, issued):
    with store.lock:
        manifest = store._manifest()
        entry = manifest["latest"].get(url)
        if entry is None:
            return None
        entry = dict(entry, cli_location=code, issuance_time=issued)
        manifest["latest"][url] = entry
        try:
            store._write_manifest(manifest)
        except OSError:
            # The tag is only a convenience. A file still locked by Windows after the
            # retries in _atomic_write must not abort the run; the next run tags it again.
            pass
        return entry


def _station(store, station, start, today, offline, use_cli):
    """Download and parse one station. Runs in a worker thread and touches no shared table."""
    sid = station["id"]
    out = {"puts": [], "sources": {}, "errors": [], "meta": None, "log": []}
    last_good = None
    eccc = station["source"] == "eccc"
    make_url = eccc_url if eccc else ghcnd_url
    parse = (lambda *a: (parse_eccc(*a), {})) if eccc else parse_ghcnd

    def keep(rows, meta, source):
        nonlocal last_good
        if meta:
            out["meta"] = meta
        out["puts"].append((rows, False))
        out["sources"][source["sha256"]] = {k: source[k] for k in ("url", "retrieved_at_utc", "sha256", "bytes")}
        filled = [d for d, v in rows.items() if "TMAX" in v]
        if filled:
            last_good = max(filled + ([last_good] if last_good else []))

    for b_start, b_end, refresh in blocks(start, today):
        url = make_url(sid, b_start, b_end)
        try:
            body, source = _get(store, url, refresh, offline, out["errors"], sid)
            if eccc:
                body, source = store.stable_observation_source(body, source)
            rows, meta = parse(body, sid, b_start, b_end) if body.strip() else ({}, {})
            keep(rows, meta, source)
        except (RetrievalError, ValueError, KeyError) as exc:
            older = _older_copy(store, sid, b_start, b_end, make_url, parse)
            if older:
                keep(*older)
            out["errors"].append({"station": sid, "block": f"{b_start}/{b_end}", "error": str(exc)[:300],
                                  "used_archived_copy": bool(older)})
    if use_cli and station.get("cli"):
        try:
            after = last_good or today - timedelta(days=10)
            rows, cli_sources = cli_reports(store, station["cli"], max(after, today - timedelta(days=10)),
                                            today - timedelta(days=1), offline, out["log"])
            out["puts"].append((rows, True))
            for source in cli_sources:
                out["sources"][source["sha256"]] = {k: source[k] for k in ("url", "retrieved_at_utc", "sha256", "bytes")}
        except (RetrievalError, ValueError, KeyError) as exc:
            out["errors"].append({"station": sid, "source": "nws_cli", "error": str(exc)[:300]})
    return out


def collect(root, today=None, offline=False, use_cli=True, progress=None, workers=None):
    """Retrieve and assemble the whole network. Returns (DailyData, sources, errors, metadata, log).

    Stations download in parallel threads. Results are merged in network order, so the
    output is identical to a one-at-a-time run.
    """
    root = Path(root)
    config = load_network(root)
    today = today or datetime.now(timezone.utc).date()
    start = date.fromisoformat(config["history_start"])
    store = Store(root, STORE_DIR)
    data = DailyData(config["stations"], start, today)
    stations = config["stations"]
    workers = max(1, workers or (1 if offline else WORKERS))
    results = [None] * len(stations)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_station, store, st, start, today, offline, use_cli): n for n, st in enumerate(stations)}
        for done, future in enumerate(as_completed(futures), 1):
            n = futures[future]
            results[n] = future.result()
            if progress:
                progress(f"{done}/{len(stations)} {stations[n]['id']} {stations[n]['label']}")
    sources, errors, log, meta = {}, [], [], {}
    for station, out in zip(stations, results):
        for rows, preliminary in out["puts"]:
            data.put(station["id"], rows, preliminary=preliminary)
        sources.update(out["sources"])
        errors.extend(out["errors"])
        log.extend(out["log"])
        if out["meta"]:
            meta[station["id"]] = out["meta"]
    return data, sorted(sources.values(), key=lambda s: s["url"]), errors, meta, log


def save(root, data, sources, errors, log):
    folder = Path(root) / "data/daily"
    folder.mkdir(parents=True, exist_ok=True)
    # Write both files atomically, with the Windows lock retry in storage._atomic_write.
    buffer = io.BytesIO()
    np.savez_compressed(buffer, values=data.values, preliminary=data.preliminary,
                        stations=np.array(data.stations), start=str(data.start), end=str(data.end))
    _atomic_write(folder / "observations.npz", buffer.getvalue())
    _atomic_write(folder / "observations_sources.json", json.dumps(
        {"variables": VARS, "units": UNITS, "sources": sources, "errors": errors, "log": log}, indent=1).encode("utf-8"))


def load(root):
    z = np.load(Path(root) / "data/daily/observations.npz")
    stations = [str(s) for s in z["stations"]]
    data = DailyData([{"id": s} for s in stations], date.fromisoformat(str(z["start"])), date.fromisoformat(str(z["end"])))
    data.values, data.preliminary = z["values"], z["preliminary"]
    return data
