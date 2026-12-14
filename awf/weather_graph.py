"""Weather web: unusual Ontario events linked to the large-scale drivers that preceded them.

Nodes
- Drivers: global patterns from a seed list (SEED) with explicit criteria. Seeds with a
  public daily or monthly index are tested against data. The others (stratospheric
  warmings, wildfire smoke, volcanic eruptions and so on) are listed with criteria but
  have no data source yet, so they get no edges until one is added.
- Events: unusual days at the 23 Ontario cities, from ECCC observations, grouped into
  episodes of consecutive days. "Core" events meet the inclusion criteria. "Candidate"
  events are weaker or more local; they join the graph only if they connect to a core
  event or a driver, so the web can branch beyond the criteria.
- Model misses: days where the GEM, ECMWF and GFS two-day forecasts, with their trailing
  30-day bias removed, missed by 4 degC or more. These are the "not predicted" events.

Edges store the data behind them
- driver -> event: the driver met its criterion within its lag window before the event
  and its expected effect matches the event type (any active driver links to a model
  miss). The edge keeps the index values over the window, the lag of the extreme and the
  event's city anomalies, plus the driver/event-type lift measured over the whole record.
- event -> event ("followed_by"): one event starts within three days after another ends
  and they share a city. Chains of these are how one big episode traces back.

Lift is P(event day | driver primed) / P(event day | not primed) over the driver's months,
with a 95% interval from resampling whole years. A single edge is a co-occurrence, not
proof of cause. The lift says whether that kind of co-occurrence happens more often than
chance across 26 years.
"""

import json
import math
import re
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from . import daily_sources, nwp
from .storage import write_json

ROOT = Path(__file__).resolve().parents[1]
RAW = "data/raw/indices"
INDEX_URLS = {
    "AO": "https://ftp.cpc.ncep.noaa.gov/cwlinks/norm.daily.ao.cdas.z1000.19500101_current.csv",
    "NAO": "https://ftp.cpc.ncep.noaa.gov/cwlinks/norm.daily.nao.cdas.z500.19500101_current.csv",
    "PNA": "https://ftp.cpc.ncep.noaa.gov/cwlinks/norm.daily.pna.cdas.z500.19500101_current.csv",
    "ONI": "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt",
    "MJO": "http://www.bom.gov.au/climate/mjo/graphics/rmm.74toRealtime.txt",
}
WINTER = [11, 12, 1, 2, 3]
ALL = list(range(1, 13))
MONTHLY = ("ONI", "PDO", "AMO")      # indexed by (year, month); the rest by date
FDR_Q = 0.10                         # Benjamini-Hochberg false discovery rate for lifts

# Seed drivers. "basis" records the physical reasoning (from established climate
# science, as summarized from the assistant's training knowledge, not a cited source
# document). "effects" are the Ontario event types the driver is expected to favour.
SEED = [
    {"id": "enso_el_nino", "label": "El Nino", "index": "ONI", "test": ">=", "threshold": 0.5, "window": [0, 0], "months": WINTER,
     "effects": ["heat"], "basis": "Warm tropical Pacific shifts the Pacific jet; Ontario winters tend to be milder with less snow."},
    {"id": "enso_la_nina", "label": "La Nina", "index": "ONI", "test": "<=", "threshold": -0.5, "window": [0, 0], "months": WINTER,
     "effects": ["cold", "heavy_precip"], "basis": "Cool tropical Pacific favours a variable northern jet and a stormier Great Lakes track."},
    {"id": "ao_negative", "label": "Arctic Oscillation negative", "index": "AO", "test": "<=", "threshold": -1.5, "window": [0, 10], "months": WINTER,
     "effects": ["cold", "swing"], "basis": "Weak polar vortex lets Arctic air spill south into eastern North America."},
    {"id": "ao_positive", "label": "Arctic Oscillation positive", "index": "AO", "test": ">=", "threshold": 1.5, "window": [0, 10], "months": WINTER,
     "effects": ["heat"], "basis": "Strong polar vortex keeps Arctic air locked north; mild mid-latitudes."},
    {"id": "nao_negative", "label": "North Atlantic Oscillation negative", "index": "NAO", "test": "<=", "threshold": -1.0, "window": [0, 10], "months": WINTER,
     "effects": ["cold", "heavy_precip"], "basis": "Greenland blocking slows the flow and steers cold air and storms into the east."},
    {"id": "nao_positive", "label": "North Atlantic Oscillation positive", "index": "NAO", "test": ">=", "threshold": 1.0, "window": [0, 10], "months": WINTER,
     "effects": ["heat"], "basis": "Fast zonal flow and mild air across eastern North America."},
    {"id": "pna_positive", "label": "Pacific-North American pattern positive", "index": "PNA", "test": ">=", "threshold": 1.0, "window": [0, 7], "months": ALL,
     "effects": ["cold", "swing"], "basis": "Western ridge, eastern trough: northwest flow brings cold air to Ontario."},
    {"id": "pna_negative", "label": "Pacific-North American pattern negative", "index": "PNA", "test": "<=", "threshold": -1.0, "window": [0, 7], "months": ALL,
     "effects": ["heat", "heavy_precip"], "basis": "Western trough, eastern ridge: southwest flow brings warm, moist air."},
    {"id": "mjo_phase_8_1_2", "label": "MJO phases 8-1-2", "index": "MJO", "test": "phase", "phases": [8, 1, 2], "threshold": 1.0, "window": [5, 20], "months": WINTER,
     "effects": ["cold"], "basis": "Tropical convection over the western hemisphere and Africa excites a wave train that favours eastern cold about 1-3 weeks later."},
    {"id": "mjo_phase_4_5_6", "label": "MJO phases 4-5-6", "index": "MJO", "test": "phase", "phases": [4, 5, 6], "threshold": 1.0, "window": [5, 20], "months": WINTER,
     "effects": ["heat"], "basis": "Convection over the Maritime Continent favours an eastern ridge and mild air 1-3 weeks later."},
    # Dated-event seeds: NOAA event lists (awf/noaa_drivers.py); two still lack data.
    {"id": "ssw", "source": "NOAA CSL SSW Compendium (median central date across reanalyses)", "label": "Sudden stratospheric warming", "index": "DATES", "criteria": "10 hPa zonal-mean wind at 60N reverses to easterly", "window": [7, 40], "months": WINTER,
     "effects": ["cold"], "basis": "A split or displaced polar vortex often precedes weeks of negative AO and cold outbreaks."},
    {"id": "wildfire_smoke", "source": "NOAA HMS heavy smoke polygons over a target city (May-Sep, 2023 on)", "label": "Western Canada wildfire smoke", "index": "DATES", "criteria": "aerosol optical depth over Ontario above 0.5", "window": [0, 3], "months": [5, 6, 7, 8, 9],
     "effects": ["model_miss"], "basis": "Thick smoke cuts sunshine; forecast highs come out too warm."},
    {"id": "volcanic", "source": "NOAA NCEI Significant Volcanic Eruptions, VEI 5 or more", "label": "Major volcanic eruption", "index": "DATES", "criteria": "stratospheric sulfur injection above 5 Tg", "window": [30, 700], "months": ALL,
     "effects": ["cold"], "basis": "Stratospheric aerosol cools the surface for one to two years."},
    {"id": "typhoon_recurvature", "source": "NOAA IBTrACS west Pacific: typhoon later extratropical north of 30N", "label": "West Pacific typhoon recurvature", "index": "DATES", "criteria": "typhoon recurves and becomes extratropical north of 30N", "window": [6, 14], "months": [8, 9, 10, 11],
     "effects": ["swing", "cold", "heat"], "basis": "Recurving typhoons amplify the jet stream wave pattern downstream over North America."},
    {"id": "atmospheric_river", "label": "Pacific atmospheric river", "index": None, "criteria": "integrated vapour transport above 500 kg/m/s at the BC coast", "window": [2, 6], "months": ALL,
     "effects": ["heavy_precip", "heat"], "basis": "Moisture and energy carried inland can feed Great Lakes storms days later."},
    {"id": "gulf_moisture", "source": "NOAA IBTrACS North Atlantic: storm centre within 500 km of southern Ontario", "label": "Gulf of Mexico moisture or tropical remnants", "index": "DATES", "criteria": "remnant of a named storm passes within 500 km of Ontario", "window": [0, 3], "months": [6, 7, 8, 9, 10],
     "effects": ["heavy_precip"], "basis": "Tropical remnants bring extreme rainfall to southern Ontario."},
    {"id": "lake_effect", "label": "Great Lakes lake-effect setup", "index": None, "note": "lake surface temperature now has data (lakes_warm, lakes_cold); the 850 hPa air temperature still needs reanalysis", "criteria": "850 hPa temperature 13 degC or more below lake surface with west to northwest flow", "window": [0, 1], "months": [11, 12, 1, 2],
     "effects": ["heavy_precip", "model_miss"], "basis": "Cold air over open water produces narrow, intense snow bands models place poorly."},
    # Water temperature seeds (awf/ocean.py). LAKES is the mean standardized anomaly of the
    # five Great Lakes' surface temperature (NOAA GLERL GLSEA), seasonal cycle and trend removed.
    {"id": "lakes_warm", "source": "NOAA GLERL GLSEA lake-average surface temperature, five-lake mean standardized anomaly", "label": "Great Lakes unusually warm", "index": "LAKES", "test": ">=", "threshold": 1.0, "window": [0, 3], "months": ALL,
     "effects": ["heat", "heavy_precip"], "basis": "Warm water heats and moistens air crossing it: milder nights downwind, and more lake-effect rain or snow in the cold season."},
    {"id": "lakes_cold", "source": "NOAA GLERL GLSEA lake-average surface temperature, five-lake mean standardized anomaly", "label": "Great Lakes unusually cold", "index": "LAKES", "test": "<=", "threshold": -1.0, "window": [0, 3], "months": ALL,
     "effects": ["cold"], "basis": "Cold water chills air crossing it; in spring and summer this damps heat near the shores."},
    {"id": "pdo_positive", "source": "NOAA NCEI ERSST v5 PDO index", "label": "Pacific Decadal Oscillation positive", "index": "PDO", "test": ">=", "threshold": 1.0, "window": [0, 0], "months": WINTER,
     "effects": ["cold"], "basis": "Warm northeast Pacific coast waters go with a western ridge and eastern trough (like positive PNA), favouring cold in the east."},
    {"id": "pdo_negative", "source": "NOAA NCEI ERSST v5 PDO index", "label": "Pacific Decadal Oscillation negative", "index": "PDO", "test": "<=", "threshold": -1.0, "window": [0, 0], "months": WINTER,
     "effects": ["heat"], "basis": "The opposite pattern: a western trough and eastern ridge, favouring mild eastern winters."},
    {"id": "amo_positive", "source": "NOAA PSL AMO (Kaplan SST, unsmoothed)", "label": "Atlantic Multidecadal Oscillation warm", "index": "AMO", "test": ">=", "threshold": 0.2, "window": [0, 0], "months": [5, 6, 7, 8, 9],
     "effects": ["heat"], "basis": "A warm North Atlantic is linked to warmer, drier summers over much of central and eastern North America."},
    {"id": "amo_negative", "source": "NOAA PSL AMO (Kaplan SST, unsmoothed)", "label": "Atlantic Multidecadal Oscillation cool", "index": "AMO", "test": "<=", "threshold": -0.2, "window": [0, 0], "months": [5, 6, 7, 8, 9],
     "effects": ["cold", "heavy_precip"], "basis": "A cool North Atlantic is linked to cooler, wetter summers over eastern North America."},
    {"id": "arctic_sea_ice_low", "source": "NOAA/NSIDC Sea Ice Index v4: September extent in the lowest 10% to date", "label": "Low Arctic sea ice", "index": "DATES", "criteria": "September sea ice extent in the lowest decile", "window": [30, 150], "months": WINTER,
     "effects": ["cold"], "basis": "Debated: may weaken the polar vortex the following winter."},
]
COLORS = {"heat": "#F76A1C", "cold": "#0A84FF", "heavy_precip": "#30D158", "swing": "#BF5AF2", "model_miss": "#FFD60A"}


# ---------------------------------------------------------------- indices

def fetch_indices(root, offline=False):
    folder = Path(root) / RAW
    folder.mkdir(parents=True, exist_ok=True)
    for name, url in INDEX_URLS.items():
        path = folder / f"{name}.txt"
        if offline and path.exists():
            continue
        body = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "awf-research-client"}), timeout=90).read()
        path.write_bytes(body)
        (folder / f"{name}.provenance.json").write_text(json.dumps({"url": url, "retrieved_utc": datetime.utcnow().isoformat() + "Z", "bytes": len(body)}))


def load_indices(root):
    folder = Path(root) / RAW
    out = {}
    for name in ("AO", "NAO", "PNA"):
        series = {}
        for line in (folder / f"{name}.txt").read_text().splitlines()[1:]:
            y, m, d, v = line.split(",")
            if v.strip() not in ("", "NaN"):
                series[date(int(y), int(m), int(d))] = float(v)
        out[name] = series
    oni = {}
    centre = {"DJF": 1, "JFM": 2, "FMA": 3, "MAM": 4, "AMJ": 5, "MJJ": 6, "JJA": 7, "JAS": 8, "ASO": 9, "SON": 10, "OND": 11, "NDJ": 12}
    for line in (folder / "ONI.txt").read_text().splitlines()[1:]:
        parts = line.split()
        if len(parts) == 4 and parts[0] in centre:
            oni[(int(parts[1]), centre[parts[0]])] = float(parts[3])
    out["ONI"] = oni
    mjo = {}
    for line in (folder / "MJO.txt").read_text().splitlines()[2:]:
        parts = line.split()
        try:
            y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
            phase, amp = int(parts[5]), float(parts[6])
        except (ValueError, IndexError):
            continue
        if amp < 900:
            mjo[date(y, m, d)] = (phase, amp)
    out["MJO"] = mjo
    return out


def covered(driver, idx, day):
    """Whether the driver's data could have shown it before ``day`` (else unknown)."""
    if driver["index"] == "DATES":
        lo, hi = driver["window"]
        return idx["COVER"][driver["id"]](day - timedelta(days=hi), day - timedelta(days=lo))
    return bool(primed(driver, idx, day)[1])


def primed(driver, idx, day):
    """(met, values over the window, lag of the extreme) for the driver before ``day``."""
    lo, hi = driver["window"]
    name = driver["index"]
    if name == "DATES":
        events = idx["DATES"][driver["id"]]
        hits = [(day - d).days for d in events if lo <= (day - d).days <= hi]
        values = [[str(day - timedelta(days=g)), events[day - timedelta(days=g)]] for g in sorted(hits)]
        return bool(hits), values, (min(hits) if hits else None)
    values, best = [], None
    for lag in range(lo, hi + 1):
        d = day - timedelta(days=lag)
        if name in MONTHLY:
            v = idx.get(name, {}).get((d.year, d.month))
        elif name == "MJO":
            pa = idx["MJO"].get(d)
            v = None if pa is None else {"phase": pa[0], "amplitude": pa[1]}
        else:
            v = idx.get(name, {}).get(d)
        if v is None or (isinstance(v, float) and not math.isfinite(v)):
            continue
        values.append([str(d), v])
        if name == "MJO":
            ok = v["phase"] in driver["phases"] and v["amplitude"] >= driver["threshold"]
            score = v["amplitude"]
        else:
            ok = v >= driver["threshold"] if driver["test"] == ">=" else v <= driver["threshold"]
            score = abs(v)
        if ok and (best is None or score > best[1]):
            best = (lag, score)
    return best is not None, values, (best[0] if best else None)


# ---------------------------------------------------------------- events

def _anomalies(data, tidx):
    """Descriptive standardized anomalies per target: harmonic seasonal cycle plus linear
    trend, fitted on the whole record (event detection, not forecasting)."""
    dates = data.dates()
    doy = np.array([d.timetuple().tm_yday for d in dates], float)
    t = np.array([(d - date(2013, 1, 1)).days for d in dates], float) / 3652.5
    w = 2 * np.pi * doy / 365.25
    X = np.stack([np.ones_like(w), t, np.cos(w), np.sin(w), np.cos(2 * w), np.sin(2 * w), np.cos(3 * w), np.sin(3 * w)], 1)
    z = np.full((len(dates), len(tidx), 2), np.nan)
    for j, k in enumerate(tidx):
        for v in range(2):
            y = data.values[:, k, v]
            ok = np.isfinite(y)
            if ok.sum() < 730:
                continue
            coef, *_ = np.linalg.lstsq(X[ok], y[ok], rcond=None)
            r = y - X @ coef
            vc, *_ = np.linalg.lstsq(X[ok][:, [0, 2, 3, 4, 5]], r[ok] ** 2, rcond=None)
            sd = np.sqrt(np.maximum(X[:, [0, 2, 3, 4, 5]] @ vc, 0.2 * np.nanmean(r[ok] ** 2)))
            z[:, j, v] = r / sd
    return z


def _model_miss(root, data, tidx, targets):
    """Bias-corrected three-model two-day max temperature error, [n, J], NaN if unknown."""
    hist = nwp.load_history(root, set(targets))
    dates = data.dates()
    di = {d: i for i, d in enumerate(dates)}
    err = np.full((len(dates), len(targets)), np.nan)
    for j, sid in enumerate(targets):
        per = []
        for m in nwp.MODELS:
            e = np.full(len(dates), np.nan)
            for d, v in hist.get((m, sid), {}).get(3, {}).items():
                i = di.get(d)
                if i is not None and np.isfinite(data.values[i, tidx[j], 0]):
                    e[i] = v[0] - data.values[i, tidx[j], 0]
            # Remove the trailing 30-day mean error known two days before the target.
            bc = np.full(len(dates), np.nan)
            for i in range(len(dates)):
                past = e[max(0, i - 32):i - 2]
                past = past[np.isfinite(past)]
                if np.isfinite(e[i]) and len(past) >= 10:
                    bc[i] = e[i] - past.mean()
            per.append(bc)
        per = np.array(per)
        okm = np.isfinite(per).all(0)
        err[okm, j] = per[:, okm].mean(0)
    return err


def detect_events(root):
    data = daily_sources.load(root)
    stations = daily_sources.load_network(root)["stations"]
    tg = [s for s in stations if s["role"] == "target"]
    targets = [s["id"] for s in tg]
    labels = {s["id"]: s["label"] for s in tg}
    tidx = [data.stations.index(t) for t in targets]
    dates = data.dates()
    z = _anomalies(data, tidx)
    pr = data.values[:, tidx, 2]
    tx = data.values[:, tidx, 0]
    swing = np.vstack([np.full((1, len(tidx)), np.nan), np.abs(np.diff(tx, axis=0))])
    miss = _model_miss(root, data, tidx, targets)
    with np.errstate(invalid="ignore"):
        hot = (z[:, :, 0] >= 2) | (z[:, :, 1] >= 2)
        cold = (z[:, :, 0] <= -2) | (z[:, :, 1] <= -2)
        flags = {"heat": hot, "cold": cold, "heavy_precip": pr >= 25, "swing": swing >= 12, "model_miss": np.abs(miss) >= 4}
        mild = {"heat": (z[:, :, 0] >= 1.5) | (z[:, :, 1] >= 1.5), "cold": (z[:, :, 0] <= -1.5) | (z[:, :, 1] <= -1.5),
                "heavy_precip": pr >= 25, "swing": swing >= 12, "model_miss": np.abs(miss) >= 4}
    core_min = {"heat": 3, "cold": 3, "heavy_precip": 2, "swing": 3, "model_miss": 3}
    events = []
    for kind, f in flags.items():
        count = f.sum(1)
        weak = mild[kind].sum(1)
        tier = np.where(count >= core_min[kind], 2, np.where((count >= 1) | (weak >= core_min[kind]), 1, 0))
        i = 0
        while i < len(dates):
            if tier[i] == 0:
                i += 1; continue
            j = i
            while j + 1 < len(dates) and tier[j + 1] > 0:
                j += 1
            rows = list(range(i, j + 1))
            hit = f[rows].any(0) | mild[kind][rows].any(0)
            cities = [targets[k] for k in np.where(hit)[0]]
            peak_row = max(rows, key=lambda r: weak[r] + count[r])
            if kind in ("heat", "cold"):
                v = z[rows][:, :, :].reshape(len(rows), len(tidx), 2)
                sev = float(np.nanmax(np.abs(v))) if np.isfinite(v).any() else 0.0
            elif kind == "heavy_precip":
                sev = float(np.nanmax(pr[rows])) / 25
            elif kind == "swing":
                sev = float(np.nanmax(swing[rows])) / 6
            else:
                sev = float(np.nanmax(np.abs(miss[rows]))) / 2
            detail = {}
            for k in np.where(hit)[0]:
                sid = targets[k]
                detail[labels[sid]] = {
                    "tmax_c": [None if not np.isfinite(tx[r, k]) else round(float(tx[r, k]), 1) for r in rows],
                    "tmax_anomaly_sd": [None if not np.isfinite(z[r, k, 0]) else round(float(z[r, k, 0]), 2) for r in rows],
                    "tmin_anomaly_sd": [None if not np.isfinite(z[r, k, 1]) else round(float(z[r, k, 1]), 2) for r in rows],
                    "precip_mm": [None if not np.isfinite(pr[r, k]) else round(float(pr[r, k]), 1) for r in rows],
                    "model_error_c": [None if not np.isfinite(miss[r, k]) else round(float(miss[r, k]), 1) for r in rows],
                }
            events.append({"id": f"{kind}:{dates[i]}", "type": "event", "kind": kind, "start": str(dates[i]), "end": str(dates[j]),
                           "peak": str(dates[peak_row]), "days": len(rows), "cities": [labels[c] for c in cities],
                           "tier": "core" if tier[rows].max() == 2 else "candidate", "severity": round(sev, 2), "data": detail})
            i = j + 1
    core_days = {kind: (flags[kind].sum(1) >= core_min[kind]) for kind in flags}
    # Days on which each kind could have been detected (model misses need the archive).
    valid = {kind: np.ones(len(dates), bool) for kind in flags}
    valid["model_miss"] = np.isfinite(miss).sum(1) >= core_min["model_miss"]
    return events, dates, {"core": core_days, "valid": valid}


# ---------------------------------------------------------------- graph

def _lift(driver, idx, dates, core_days, kind, rng):
    months = set(driver["months"])
    rows = [i for i, d in enumerate(dates) if d.month in months and core_days["valid"][kind][i]]
    if not rows:
        return None
    on = np.array([primed(driver, idx, dates[i])[0] for i in rows])
    ev = core_days["core"][kind][rows]
    has = np.array([covered(driver, idx, dates[i]) for i in rows])
    on, ev = on[has], ev[has]
    years = np.array([dates[i].year for i in rows])[has]
    if on.sum() < 30 or (~on).sum() < 30 or len(np.unique(np.array([dates[i].year for i in rows]))) < 2:
        return None
    def ratio(sel):
        a, b = ev[sel & on], ev[sel & ~on]
        return (a.mean() / b.mean()) if len(a) and len(b) and b.mean() > 0 else np.nan
    base = ratio(np.ones(len(on), bool))
    uy = np.unique(years)
    boots = []
    for _ in range(500):
        pick = rng.choice(uy, len(uy))
        sel = np.concatenate([np.where(years == y)[0] for y in pick])
        m = np.zeros(len(on), bool)
        a, b = ev[sel][on[sel]], ev[sel][~on[sel]]
        if len(a) and len(b) and b.mean() > 0:
            boots.append(a.mean() / b.mean())
    ci = [round(float(np.percentile(boots, 2.5)), 2), round(float(np.percentile(boots, 97.5)), 2)] if len(uy) >= 5 and boots else None
    # Two-sided bootstrap p-value for "lift differs from 1", floored at one resample.
    p = None
    if ci:
        b = np.array(boots)
        p = float(min(1.0, max(2 * min((b <= 1).mean(), (b >= 1).mean()), 1 / len(b))))
    return {"lift": round(float(base), 2), "ci95": ci, "p_bootstrap": None if p is None else round(p, 4), "note": None if ci else "fewer than 5 years: no interval, preliminary",
            "primed_days": int(on.sum()), "event_rate_primed": round(float(ev[on].mean()), 4),
            "event_rate_not_primed": round(float(ev[~on].mean()), 4), "years": int(len(uy))}


def driver_index(idx, dated, smoke_days, ocean_data, lakes_z):
    """Add dated drivers, their coverage, and the water-temperature indices to ``idx``.

    ``lakes_z`` is {date: five-lake standardized anomaly}. The web passes the whole-record
    version (descriptive); the residual learner passes a causal one (awf/residual.py).
    """
    idx["DATES"] = dated
    span = lambda first: (lambda a, b: a >= first)
    idx["COVER"] = {"ssw": span(date(1958, 1, 1)), "arctic_sea_ice_low": span(date(1979, 10, 1)),
                    "volcanic": span(date(1990, 1, 1)), "typhoon_recurvature": span(date(1999, 1, 1)),
                    "gulf_moisture": span(date(1999, 1, 1)),
                    "wildfire_smoke": lambda a, b: all((a + timedelta(days=k)) in smoke_days for k in range((b - a).days + 1))}
    idx["LAKES"] = lakes_z
    idx["PDO"] = ocean_data.get("PDO", {})
    idx["AMO"] = ocean_data.get("AMO", {})
    return idx


def untested_stat(reason):
    """driver_stats record for a pair that could not be tested at all."""
    return {"lift": None, "ci95": None, "p_bootstrap": None, "fdr_supported": None, "fdr_status": "untested",
            "untested_reason": reason}


def benjamini_hochberg(stats, q=FDR_Q):
    """Mark lifts that survive a false discovery rate of ``q`` across every tested pair.

    Many driver and event-type pairs are tested, so some intervals above 1 are expected
    by chance. Only pairs with an interval (at least 5 years) take part.
    """
    tested = sorted(((v["p_bootstrap"], k) for k, v in stats.items() if v and v.get("p_bootstrap") is not None), key=lambda r: r[0])
    m = len(tested)
    cut = 0
    for rank, (p, _) in enumerate(tested, start=1):
        if p <= q * rank / m:
            cut = rank
    passed = {k for _, k in tested[:cut]}
    untested = 0
    for k, v in stats.items():
        if v and v.get("p_bootstrap") is not None:
            v["fdr_supported"] = k in passed
            v["fdr_status"] = "supported" if k in passed else "not_supported"
        else:
            untested += 1
    return {"method": "Benjamini-Hochberg", "q": q, "pairs_total": len(stats), "pairs_tested": m,
            "pairs_supported": cut, "pairs_untested": untested,
            "p_threshold": (round(q * cut / m, 6) if cut else None)}


def build(root, offline=False, log=print):
    if not offline:
        fetch_indices(root)
    idx = load_indices(root)
    from . import noaa_drivers, ocean, claims as claims_mod
    if not offline:
        noaa_drivers.fetch(root, log=log)
        ocean.fetch(root, log=log)
    tg = [s for s in daily_sources.load_network(root)["stations"] if s["role"] == "target"]
    dated, dated_cov, smoke_days = noaa_drivers.load(root, {s["label"]: (s["lat"], s["lon"]) for s in tg})
    ocean_data = ocean.load(root)
    driver_index(idx, dated, smoke_days, ocean_data, ocean.whole_record_z(ocean_data["lakes"]))
    events, dates, core_days = detect_events(root)
    log(f"{len(events)} event episodes ({sum(e['tier'] == 'core' for e in events)} core)")
    rng = np.random.default_rng(0)
    stats = {}
    for d in SEED:
        if d["index"]:
            for kind in set(d["effects"]) | {"model_miss"}:
                stats[(d["id"], kind)] = _lift(d, idx, dates, core_days, kind, rng)
    fdr = benjamini_hochberg(stats)
    for k, v in stats.items():
        if not v:
            stats[k] = untested_stat("not enough primed and unprimed days, or fewer than 2 years with data")
        elif v.get("p_bootstrap") is None:
            v.update(p_bootstrap=None, fdr_supported=None, fdr_status="untested",
                     untested_reason="fewer than 5 years: no interval, so no false discovery test")
    log(f"lift computed; {fdr['pairs_supported']} of {fdr['pairs_tested']} pairs survive the false discovery check")
    edges = []
    by_id = {e["id"]: e for e in events}
    for e in events:
        day = date.fromisoformat(e["start"])
        for d in SEED:
            if not d["index"] or day.month not in d["months"]:
                continue
            if e["kind"] not in d["effects"] and e["kind"] != "model_miss":
                continue
            if not covered(d, idx, day):
                continue
            met, values, lag = primed(d, idx, day)
            if not met:
                continue
            if d["id"] == "wildfire_smoke" and not any(set(v[1]["heavy_cities"]) & set(e["cities"]) for v in values):
                continue
            edges.append({"source": d["id"], "target": e["id"], "relation": "preceded_by_driver" if e["kind"] != "model_miss" else "active_during_model_miss",
                          "lag_days": lag, "index_window": values, "expected_effect_matches": e["kind"] in d["effects"],
                          "driver_event_type_lift": stats.get((d["id"], e["kind"])), "evidence": "index data"})
    # Event chains: one episode starts within 3 days after another ends, sharing a city.
    ordered = sorted(events, key=lambda e: e["start"])
    for a_i, a in enumerate(ordered):
        a_end = date.fromisoformat(a["end"])
        for b in ordered[a_i + 1:]:
            b_start = date.fromisoformat(b["start"])
            if b_start > a_end + timedelta(days=3):
                break
            if b_start <= a_end and a["kind"] == b["kind"]:
                continue
            shared = sorted(set(a["cities"]) & set(b["cities"]))
            if shared and b_start >= date.fromisoformat(a["start"]):
                edges.append({"source": a["id"], "target": b["id"], "relation": "followed_by",
                              "gap_days": (b_start - a_end).days, "shared_cities": shared, "evidence": "observations"})
    # Article claims (awf/claims.py): their own edge type, checked against data.
    claim_nodes = {}
    seed_by_id = {d["id"]: d for d in SEED}
    ontario_words = ("ontario", "great lakes", "canada", "toronto", "ottawa", "southern ontario", "lake erie", "lake ontario",
                     "lake huron", "lake superior", "eastern canada", "northeast", "upper midwest", "ohio valley")
    for c in claims_mod.load_claims(root):
        cause_id = c["cause_id"] if c["cause_id"] in seed_by_id else "claim_cause:" + re.sub(r"[^a-z0-9]+", "_", (c.get("cause") or "unknown").lower()).strip("_")[:60]
        if cause_id not in seed_by_id and cause_id not in claim_nodes:
            claim_nodes[cause_id] = {"id": cause_id, "type": "driver", "label": c.get("cause") or "unknown", "index": None,
                                     "has_data": False, "from_articles": True, "basis": "Named as a cause in NOAA synoptic discussions.",
                                     "window": [0, 0], "months": ALL, "effects": [], "criteria": "none yet: cause found in articles"}
        start = _claim_date(c.get("start"), c["period"]); end = _claim_date(c.get("end"), c["period"], last=True)
        regional = any(w in " ".join(c.get("regions", [])).lower() for w in ontario_words)
        matched = []
        if regional:
            for e in events:
                if e["tier"] == "core" and start <= date.fromisoformat(e["start"]) <= end and (c["effect_kind"] == e["kind"] or c["effect_kind"] == "other"):
                    matched.append(e)
        base = {"source": cause_id, "relation": "article_claim", "evidence": "article", "claim": {k: c.get(k) for k in ("cause", "effect", "relation", "quote", "regions", "url", "period")}}
        if matched:
            for e in matched:
                check = None
                d = seed_by_id.get(cause_id)
                if d and d.get("index") and covered(d, idx, date.fromisoformat(e["start"])):
                    check = "criterion met in data" if primed(d, idx, date.fromisoformat(e["start"]))[0] else "criterion NOT met in data"
                edges.append(dict(base, target=e["id"], data_check=check))
        else:
            rid = f"reported:{c['period']}:{abs(hash(c['quote'])) % 10**8}"
            claim_nodes[rid] = {"id": rid, "type": "reported", "label": (c.get("effect") or "")[:80], "regions": c.get("regions", []),
                                "start": str(start), "kind": c["effect_kind"], "tier": "reported", "cities": c.get("regions", []), "days": 1,
                                "severity": 1, "data": {}}
            edges.append(dict(base, target=rid, data_check=None))
            by_id[rid] = claim_nodes[rid]

    # Candidates join only when connected to a core event or a driver.
    keep = {e["id"] for e in events if e["tier"] == "core"}
    changed = True
    while changed:
        changed = False
        for ed in edges:
            s, t = ed["source"], ed["target"]
            if t in by_id and t not in keep and (s in keep or s not in by_id):
                keep.add(t); changed = True
            if s in by_id and s not in keep and t in keep:
                keep.add(s); changed = True
    keep |= {k for k, v in claim_nodes.items() if v["type"] == "reported"}
    def _has_data(d):
        if not d["index"]:
            return False
        if d["index"] == "DATES":
            return bool(idx["DATES"].get(d["id"]))
        return bool(idx.get(d["index"]))
    nodes = ([dict(d, type="driver", has_data=_has_data(d), group="water" if d["index"] in ("LAKES", "PDO", "AMO") else "atmosphere")
              for d in SEED] + [v for v in claim_nodes.values() if v["type"] == "driver"]
             + [e for e in events if e["id"] in keep] + [v for v in claim_nodes.values() if v["type"] == "reported"])
    node_ids = {n["id"] for n in nodes}
    edges = [ed for ed in edges if ed["source"] in node_ids and ed["target"] in node_ids]
    pos = layout(nodes, edges)
    for nd, (x, y) in zip(nodes, pos):
        nd["x"], nd["y"] = round(float(x), 4), round(float(y), 4)
    graph = {"generated": str(date.today()), "status": "experimental research graph; edges are co-occurrences in data, not proof of cause",
             "nodes": nodes, "edges": edges,
             "driver_stats": [{"driver": k[0], "event_kind": k[1], **v} for k, v in stats.items()],
             "lift_multiple_testing": fdr,
             "index_coverage": {k: [str(min(v)), str(max(v))] for k, v in idx.items() if k not in ("DATES", "COVER") and v},
             "sources": {"indices": INDEX_URLS, "observations": "ECCC daily climate data", "models": "Open-Meteo Previous Runs API (CC BY 4.0)"}}
    out = Path(root) / "outputs/graph"
    write_json(out / "weather_graph.json", graph)
    summary = {"nodes": len(nodes), "edges": len(edges), "events_core": sum(1 for n in nodes if n.get("tier") == "core"),
               "events_candidate_joined": sum(1 for n in nodes if n.get("tier") == "candidate"),
               "candidates_left_out": sum(1 for e in events if e["tier"] == "candidate" and e["id"] not in keep),
               "dated_driver_coverage": dated_cov, "article_claims": len(claims_mod.load_claims(root)),
               "edges_by_relation": {r: sum(1 for e in edges if e["relation"] == r) for r in {e["relation"] for e in edges}},
               "driver_stats": graph["driver_stats"], "lift_multiple_testing": fdr, "index_coverage": graph["index_coverage"]}
    write_json(Path(root) / "evidence/weather_graph_summary.json", summary)
    return graph, summary


def _claim_date(value, period, last=False):
    """Parse a claim date ("YYYY-MM-DD" or "YYYY-MM"); fall back to the report month."""
    for v in (value, period):
        if not v:
            continue
        try:
            if len(v) == 10:
                return date.fromisoformat(v)
            y, m = map(int, v[:7].split("-"))
            if not last:
                return date(y, m, 1)
            return (date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1))
        except ValueError:
            continue
    return date(1900, 1, 1)


def layout(nodes, edges, iterations=250, seed=0):
    """Force-directed positions (Fruchterman-Reingold), deterministic for a given seed."""
    rng = np.random.default_rng(seed)
    n = len(nodes)
    ids = {nd["id"]: i for i, nd in enumerate(nodes)}
    pos = rng.normal(0, 1, (n, 2))
    src = np.array([ids[e["source"]] for e in edges]); dst = np.array([ids[e["target"]] for e in edges])
    w = np.array([2.0 if e["relation"] != "followed_by" else 1.0 for e in edges])
    k = 1.0 / math.sqrt(n)
    temp = 0.1
    for it in range(iterations):
        delta = pos[:, None, :] - pos[None, :, :]
        dist = np.sqrt((delta ** 2).sum(-1)) + 1e-3
        disp = ((k * k / dist ** 2)[:, :, None] * delta).sum(1)
        d = pos[src] - pos[dst]
        dl = np.sqrt((d ** 2).sum(-1)) + 1e-3
        f = (dl / k)[:, None] * d * w[:, None]
        np.add.at(disp, src, -f); np.add.at(disp, dst, f)
        disp -= 0.02 * pos * n * k                       # gentle gravity keeps islands in view
        length = np.sqrt((disp ** 2).sum(-1)) + 1e-9
        pos += disp / length[:, None] * np.minimum(length, temp)[:, None]
        temp *= 0.985
    pos -= pos.mean(0)
    pos /= np.abs(pos).max()
    return pos


def chain(graph, event_id, depth=4):
    """Everything upstream of an event: drivers and earlier events, breadth first."""
    incoming = defaultdict(list)
    for e in graph["edges"]:
        incoming[e["target"]].append(e)
    seen, frontier, out = {event_id}, [event_id], []
    for level in range(depth):
        nxt = []
        for n in frontier:
            for e in incoming[n]:
                out.append({"level": level + 1, **{k: e[k] for k in ("source", "target", "relation")}})
                if e["source"] not in seen:
                    seen.add(e["source"]); nxt.append(e["source"])
        frontier = nxt
    return out


if __name__ == "__main__":
    import sys
    g, s = build(ROOT, offline="--offline" in sys.argv)
    print(json.dumps({k: v for k, v in s.items() if k != "driver_stats"}, indent=1))
    for r in s["driver_stats"]:
        print(r["driver"], r["event_kind"], r.get("lift"), r.get("ci95"), "FDR ok" if r.get("fdr_supported") else "")
