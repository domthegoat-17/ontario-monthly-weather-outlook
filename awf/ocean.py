"""Water temperature: Great Lakes surface temperature and ocean SST indices.

Why: every Ontario city sits downwind of a Great Lake or within reach of Atlantic and
Pacific patterns. Water stores heat for weeks to months, so a lake or ocean that is
warmer or colder than normal is a slow signal the day-to-day weather does not carry.
Two uses in AWF:

1. Weather web drivers (awf/weather_graph.py): "Great Lakes warm / cold", PDO and AMO
   phases, tested for lift against Ontario events like every other driver.
2. Residual learner features (awf/residual.py): the nearest lake's temperature anomaly
   and the lake-minus-forecast-air contrast at each city, plus PDO and AMO. The
   hypothesis is that the global models carry lake surface temperatures imperfectly, so
   their errors at lake-shore cities depend on how unusual the lake is.

Sources (all public NOAA; archived raw with provenance before parsing):
- GLSEA lake-average surface water temperature, daily from 1995, one CSV per lake in
  degC (NOAA GLERL CoastWatch). Rows are day of year 1-366, columns are years, and an
  empty cell is missing. Lakes: Superior, Michigan, Huron, Erie, Ontario, St. Clair.
- PDO: NOAA NCEI ERSST v5 Pacific Decadal Oscillation index, monthly.
- AMO: NOAA PSL Atlantic Multidecadal Oscillation (Kaplan SST, unsmoothed), monthly.

Timing (no look-ahead): lake values are used two days before the issue date; monthly
indices two calendar months before the issue month, as ONI already is. Lake anomalies
for forecasting use a causal climatology: a forecast issued in year Y compares the lake
with a seasonal cycle (plus linear trend once 8 years exist) fitted on years before Y.
The weather web, which describes the past, uses a whole-record fit instead.

A failed download keeps the previous archived copy; a source with no copy at all is
simply absent, and every feature built from it is NaN ("unknown"), never zero.
"""

import json
import math
import time
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

RAW = "data/raw/ocean"
UA = {"User-Agent": "awf-research-client"}
GLSEA = "https://apps.glerl.noaa.gov/coastwatch/webdata/statistic/csv/all_year_glsea_avg_{code}_C.csv"
LAKES = {"superior": "s", "michigan": "m", "huron": "h", "erie": "e", "ontario": "o", "st_clair": "c"}
INDEX_URLS = {
    "PDO": "https://www.ncei.noaa.gov/pub/data/cmb/ersst/v5/index/ersst.v5.pdo.dat",
    "AMO": "https://psl.noaa.gov/data/correlation/amon.us.long.data",
}
# Approximate open-water points per lake (degrees), used only to find each city's
# nearest lake and its distance. Several points per lake so long lakes and Georgian Bay
# are not reduced to one centroid.
LAKE_POINTS = {
    "superior": [(46.8, -92.0), (47.5, -89.5), (48.2, -88.9), (47.8, -87.0), (46.9, -85.0), (46.6, -84.8)],
    "michigan": [(45.8, -86.5), (44.0, -87.0), (42.5, -87.3), (45.0, -85.8)],
    "huron": [(45.9, -83.8), (44.8, -82.4), (43.6, -82.1), (43.2, -82.2), (45.3, -80.9), (44.7, -80.3)],
    "erie": [(41.9, -83.0), (42.2, -81.2), (42.45, -81.0), (42.7, -79.3)],
    "ontario": [(43.3, -79.7), (43.6, -79.3), (43.65, -78.6), (43.6, -77.9), (44.0, -76.6)],
    "st_clair": [(42.47, -82.68)],
}
BIG_LAKES = ["superior", "michigan", "huron", "erie", "ontario"]
LAKE_LAG_DAYS = 2
INDEX_LAG_MONTHS = 2


# ---------------------------------------------------------------- fetch

def _get(url, timeout=120):
    for attempt in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(5)


def fetch(root, offline=False, log=print):
    """Download every source into data/raw/ocean. Returns {source: error} for failures."""
    folder = Path(root) / RAW
    folder.mkdir(parents=True, exist_ok=True)
    failed = {}
    if offline:
        return failed
    urls = {f"glsea_{lake}": GLSEA.format(code=c) for lake, c in LAKES.items()}
    urls.update({k.lower(): u for k, u in INDEX_URLS.items()})
    for key, url in urls.items():
        try:
            body = _get(url)
        except OSError as exc:
            failed[key] = str(exc)[:200]
            log(f"ocean {key}: download failed, keeping any previous copy ({failed[key]})")
            continue
        (folder / f"{key}.raw").write_bytes(body)
        (folder / f"{key}.provenance.json").write_text(json.dumps(
            {"url": url, "retrieved_utc": datetime.utcnow().isoformat() + "Z", "bytes": len(body)}))
        log(f"ocean {key}: {len(body)} bytes")
    return failed


# ---------------------------------------------------------------- parse

def parse_glsea(text):
    """{date: degC} from a GLSEA all-years CSV (rows day of year, columns years)."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return {}
    header = [h.strip() for h in lines[0].split(",")]
    years = {}
    for k, h in enumerate(header):
        if k > 0 and h.isdigit() and len(h) == 4:
            years[k] = int(h)
    out = {}
    for ln in lines[1:]:
        cells = ln.split(",")
        try:
            doy = int(float(cells[0]))
        except (ValueError, IndexError):
            continue
        for k, y in years.items():
            if k >= len(cells) or not cells[k].strip():
                continue
            try:
                v = float(cells[k])
            except ValueError:
                continue
            if not -5 < v < 40:           # outside any physical lake surface value
                continue
            try:
                d = date(y, 1, 1) + timedelta(days=doy - 1)
            except OverflowError:
                continue
            if d.year == y:               # day 366 of a non-leap year is not a day
                out[d] = v
    return out


def parse_monthly_index(text):
    """{(year, month): value} from 'year v1 .. v12' tables (NCEI and PSL layouts).

    Header lines, the PSL 'first last' year line and trailer notes are skipped because
    they do not have a four-digit year followed by twelve numbers. Missing values are
    written as -99.99, 99.99 or similar, so anything of size 99 or more is dropped.
    """
    out = {}
    for ln in text.splitlines():
        parts = ln.split()
        if len(parts) != 13 or not (parts[0].isdigit() and len(parts[0]) == 4):
            continue
        y = int(parts[0])
        for m, tok in enumerate(parts[1:], start=1):
            try:
                v = float(tok)
            except ValueError:
                continue
            if abs(v) < 99:
                out[(y, m)] = v
    return out


def load(root):
    """{"lakes": {lake: {date: degC}}, "PDO": {(y, m): v}, "AMO": {...}}; absent sources are empty."""
    folder = Path(root) / RAW
    rd = lambda k: (folder / f"{k}.raw").read_bytes().decode("utf-8", "replace") if (folder / f"{k}.raw").exists() else ""
    return {"lakes": {lake: parse_glsea(rd(f"glsea_{lake}")) for lake in LAKES},
            "PDO": parse_monthly_index(rd("pdo")), "AMO": parse_monthly_index(rd("amo"))}


# ---------------------------------------------------------------- geometry

def _km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def nearest_lake(lat, lon):
    """(lake, distance km) to the nearest listed open-water point."""
    return min(((lake, min(_km((lat, lon), p) for p in pts)) for lake, pts in LAKE_POINTS.items()), key=lambda r: r[1])


# ---------------------------------------------------------------- anomalies

def _design(days, t0=date(2010, 1, 1)):
    doy = np.array([d.timetuple().tm_yday for d in days], float)
    t = np.array([(d - t0).days for d in days], float) / 3652.5
    w = 2 * np.pi * doy / 365.25
    return np.stack([np.ones_like(w), t, np.cos(w), np.sin(w), np.cos(2 * w), np.sin(2 * w), np.cos(3 * w), np.sin(3 * w)], 1)


def _fit(series, days, trend):
    X = _design(days)
    if not trend:
        X = X[:, [0, 2, 3, 4, 5, 6, 7]]
    y = np.array([series[d] for d in days])
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ coef
    # Seasonal spread: lakes vary little under winter ice and a lot in early summer.
    S = _design(days)[:, [0, 2, 3, 4, 5]]
    vc, *_ = np.linalg.lstsq(S, resid ** 2, rcond=None)
    return coef, vc, float(np.mean(resid ** 2))


def _apply(coef, vc, floor, days, trend):
    X = _design(days)
    if not trend:
        X = X[:, [0, 2, 3, 4, 5, 6, 7]]
    mean = X @ coef
    sd = np.sqrt(np.maximum(_design(days)[:, [0, 2, 3, 4, 5]] @ vc, 0.2 * floor))
    return mean, sd


class LakeClimatology:
    """Causal lake climatology editions: edition Y is fitted on days before 1 January Y."""

    MIN_YEARS = 5
    TREND_YEARS = 8

    def __init__(self, lakes):
        self.lakes = lakes
        self._cache = {}

    def edition(self, lake, year):
        key = (lake, year)
        if key not in self._cache:
            s = self.lakes.get(lake, {})
            days = sorted(d for d in s if d.year < year)
            yrs = len({d.year for d in days})
            if yrs < self.MIN_YEARS:
                self._cache[key] = None
            else:
                trend = yrs >= self.TREND_YEARS
                self._cache[key] = (*_fit(s, days, trend), trend)
        return self._cache[key]

    def anomaly(self, lake, day):
        """(value degC, anomaly degC, standardized anomaly) for one day, NaN when unknown."""
        v = self.lakes.get(lake, {}).get(day)
        ed = self.edition(lake, day.year)
        if v is None or ed is None:
            return (np.nan if v is None else v), np.nan, np.nan
        coef, vc, floor, trend = ed
        mean, sd = _apply(coef, vc, floor, [day], trend)
        return v, v - mean[0], (v - mean[0]) / sd[0]


def whole_record_z(lakes):
    """{date: mean standardized anomaly over the five big lakes} (descriptive, for the web).

    Seasonal cycle and linear trend are fitted on the whole record, matching how the web
    detects Ontario events, so "warm lakes" means warm for the season and the era, not
    merely recent. A day needs at least three lakes.
    """
    per = {}
    for lake in BIG_LAKES:
        s = lakes.get(lake, {})
        if len({d.year for d in s}) < LakeClimatology.MIN_YEARS:
            continue
        days = sorted(s)
        coef, vc, floor = _fit(s, days, True)
        mean, sd = _apply(coef, vc, floor, days, True)
        for d, m, sdv in zip(days, mean, sd):
            per.setdefault(d, []).append((s[d] - m) / sdv)
    return {d: float(np.mean(z)) for d, z in per.items() if len(z) >= 3}


def monthly_lagged(index, day, lag=INDEX_LAG_MONTHS):
    """Index value ``lag`` calendar months before the month of ``day`` (NaN if unknown)."""
    k = day.year * 12 + day.month - 1 - lag
    return index.get((k // 12, k % 12 + 1), np.nan)


class CityLakeFeatures:
    """Per-city lake features for the residual learner, all known on the issue day."""

    def __init__(self, ocean, cities):
        self.ocean = ocean
        self.clim = LakeClimatology(ocean["lakes"])
        self.near = [nearest_lake(lat, lon) for lat, lon in cities]
        self._day = {}

    def _lakes_on(self, d):
        if d not in self._day:
            self._day[d] = {lake: self.clim.anomaly(lake, d) for lake in LAKES}
        return self._day[d]

    def at(self, issue_day, j):
        """(nearest-lake temperature degC, its anomaly degC, distance km, five-lake mean anomaly degC)."""
        day = self._lakes_on(issue_day - timedelta(days=LAKE_LAG_DAYS))
        lake, dist = self.near[j]
        v, a, _ = day[lake]
        big = [day[k][1] for k in BIG_LAKES if np.isfinite(day[k][1])]
        return v, a, dist, (float(np.mean(big)) if len(big) >= 3 else np.nan)
