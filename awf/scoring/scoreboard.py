"""Accuracy scoreboard: is AWF beating the forecasts it learns from?

Two record books, scored the same way and shown side by side:

- Live: every AWF v2 issue archived by the daily update (data/daily/forecast_archive_v2)
  holds, for each city and lead, the AWF forecast and the raw GEM, ECMWF and GFS values
  it started from, plus the station-network model and normal temperatures. Once the
  valid day is observed, all of them are scored on exactly the same cases.
- Full record: AWF replayed day by day from 1 April 2025 (the first day never used for
  any tuning choice) to the latest observed day, with the frozen settings and only the
  data that existed on each issue day. The daily update already performs this replay to
  issue today's forecast, so it hands the result over and the record grows by one day
  every run. Model inputs here come from the Open-Meteo Previous Runs archive and are a
  day older than live inputs.

The live book also reports every forecast as it was published, including cities where a
download failed and a fallback was shown (``published``), and both books track AWF's own
observations-only model against the pass mark in gate.py.

Outputs:

    outputs/daily/scoreboard/scoreboard.json   aggregates only (no per-case rows)
    outputs/daily/scoreboard/index.html        self-contained page in the dashboard's style

Rules, so the comparison stays honest:

- Live: only the first archived issue for an (issue date, city, lead) counts, as in
  daily.prospective(), so a rerun can never replace a worse forecast. The comparison with
  other forecasts uses entries made from a fresh model run (source "awf_v2"), since a
  failed download here says nothing about the models; ``published`` counts them all.
- Full record: forecasts up to six days ahead. The archive holds no model run old enough
  to test day 7 fairly. AWF's own model is given observations up to the day before issue,
  as it usually has live.
- A case is scored for a variable only when AWF, all three raw models and normals are
  present, so every source in the main table is judged on identical cases. Other
  sources (station network, bias-corrected average) are scored where they also exist.
- Preliminary observations are skipped.
- "Beats" needs both a lower mean absolute error and a 95% interval that stays below
  zero. Intervals resample blocks of consecutive issue days, since cities share weather
  and one spell can last a week.
- A day is a win against a source when AWF's average miss over all cities, for
  forecasts one to three days ahead verifying that day, is smaller than the source's.

Synthetic weather is never used.

    python -m awf.scoring.scoreboard            rescore the live archive, keep the stored record
    python -m awf.scoring.scoreboard --replay   also rebuild the full record (a few minutes)
"""

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from . import gate
from ..sources import observations
from ..sources.storage import write_json

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = "data/daily/forecast_archive_v2"
OUT_DIR = "outputs/daily/scoreboard"
MODELS = ("gem_seamless", "ecmwf_ifs025", "gfs_seamless")
LEADS = range(0, 8)
RECORD_LEADS = range(0, 7)
OWN_DELAY_DAYS = 1              # newest observations the own model usually has at issue
BLOCK_DAYS = 10                 # length of the blocks resampled for intervals
NEAR = (1, 3)                   # leads pooled for daily wins, timeline and cities
POP_THRESHOLD_MM = 1.0
MIN_DAYS_FOR_VERDICT = 14
MIN_CASES_PER_DAY = 10
EVIDENCE_TARGET_DAYS = 28
RECORD_START = date(2025, 4, 1)  # blend_evaluate.TEST_START: nothing on or after it was used for tuning
BOOT = 2000
CORE = ("awf", "climatology", *MODELS)
DAY_RIVALS = (*MODELS, "consensus")

# Display order and names. "rival" marks the sources AWF has to beat.
SOURCES = [
    ("awf", "AWF", False),
    ("gem_seamless", "GEM (Canada)", True),
    ("ecmwf_ifs025", "ECMWF (Europe)", True),
    ("gfs_seamless", "GFS (US)", True),
    ("consensus", "Three models averaged", True),
    ("consensus_bias_corrected", "Models averaged, bias removed", True),
    ("statistical", "AWF own model", False),
    ("climatology", "Normal temperatures", False),
]
RAIN_SOURCES = [("awf", "AWF", False), ("model_fraction_calibrated", "Share of models, calibrated", True),
                ("model_fraction", "Share of models showing rain", True), ("statistical", "AWF own model", False), ("climatology", "Normal odds", False)]


def _r(x, d=4):
    return None if x is None or not np.isfinite(x) else round(float(x), d)


class Cases:
    """Column-wise verification cases: one row per (issue day, city, lead)."""

    def __init__(self, issue, valid, station, lead, obs, fc):
        self.issue = np.asarray(issue, dtype="datetime64[D]")
        self.valid = np.asarray(valid, dtype="datetime64[D]")
        self.station = np.asarray(station, dtype=object)
        self.lead = np.asarray(lead, dtype=int)
        self.obs = np.asarray(obs, dtype=float)
        self.fc = {k: np.asarray(v, dtype=float) for k, v in fc.items()}

    def __len__(self):
        return len(self.obs)

    @classmethod
    def from_rows(cls, rows, keys):
        if not rows:
            return cls([], [], [], [], [], {k: [] for k in keys})
        return cls([r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows], [r[3] for r in rows],
                   [r[4] for r in rows], {k: [r[5].get(k, np.nan) for r in rows] for k in keys})

    @classmethod
    def concat(cls, parts, keys):
        parts = [p for p in parts if len(p)]
        if not parts:
            return cls.from_rows([], keys)
        cat = lambda name: np.concatenate([getattr(p, name) for p in parts])
        return cls(cat("issue"), cat("valid"), cat("station"), cat("lead"), cat("obs"),
                   {k: np.concatenate([p.fc.get(k, np.full(len(p), np.nan)) for p in parts]) for k in keys})


# ---------------------------------------------------------------- live archive

def first_issues(root):
    """Yield (issue_date, station, lead dict) for the first archived issue of each key."""
    folder = Path(root) / ARCHIVE
    if not folder.exists():
        return
    issues = []
    for path in folder.glob("*.json"):
        try:
            issues.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    issues.sort(key=lambda i: (i.get("issue_date", ""), i.get("issued_at_utc", "")))
    seen = set()
    for issue in issues:
        for point in issue.get("forecasts", []):
            for lead in point.get("leads", []):
                key = (issue["issue_date"], point["station_identifier"], lead.get("lead_days"))
                if key in seen:
                    continue
                seen.add(key)
                yield issue["issue_date"], point["station_identifier"], lead


def collect_cases(root, data):
    """Live paired cases: {"tmax": Cases, "tmin": Cases, "pop": Cases}."""
    sid_index = {s: i for i, s in enumerate(data.stations)}
    rows = {"tmax": [], "tmin": [], "pop": []}
    for issue_date, sid, lead in first_issues(root):
        if lead.get("source") != "awf_v2" or lead.get("lead_days") not in LEADS:
            continue
        day = date.fromisoformat(lead["valid_date"])
        if sid not in sid_index or not data.start <= day <= data.end:
            continue
        row, j = data.index(day), sid_index[sid]
        if data.preliminary[row, j]:
            continue
        obs = data.values[row, j]
        base = (issue_date, lead["valid_date"], sid, lead["lead_days"])
        for var, k in (("tmax", 0), ("tmin", 1)):
            if not np.isfinite(obs[k]):
                continue
            fc = {"awf": lead.get(f"{var}_c"), "climatology": lead.get(f"{var}_climatology_c"),
                  "statistical": lead.get(f"statistical_{var}_c")}
            for m in MODELS:
                fc[m] = lead.get(f"{m}_{var}_c")
            if any(fc[c] is None for c in CORE):
                continue
            fc["consensus"] = float(np.mean([fc[m] for m in MODELS]))
            fc["consensus_bias_corrected"] = lead.get(f"corrected_average_{var}_c")
            rows[var].append((*base, float(obs[k]), {c: float(v) for c, v in fc.items() if v is not None}))
        if np.isfinite(obs[2]) and lead.get("pop") is not None and lead.get("pop_climatology") is not None:
            p = {"awf": lead["pop"], "climatology": lead["pop_climatology"]}
            if lead.get("statistical_pop") is not None:
                p["statistical"] = lead["statistical_pop"]
            rows["pop"].append((*base, float(obs[2] >= POP_THRESHOLD_MM), p))
    temp_keys = [k for k, _, _ in SOURCES]
    return {"tmax": Cases.from_rows(rows["tmax"], temp_keys), "tmin": Cases.from_rows(rows["tmin"], temp_keys),
            "pop": Cases.from_rows(rows["pop"], [k for k, _, _ in RAIN_SOURCES])}


def published_cases(root, data):
    """Every live forecast as the public saw it, fallbacks included: by variable and kind
    of source, the case count and mean absolute error for forecasts 1 to 3 days ahead."""
    sid_index = {s: i for i, s in enumerate(data.stations)}
    errors = {"tmax": {}, "tmin": {}}
    for _, sid, lead in first_issues(root):
        day = date.fromisoformat(lead["valid_date"])
        if not NEAR[0] <= lead.get("lead_days", -1) <= NEAR[1] or sid not in sid_index or not data.start <= day <= data.end:
            continue
        row, j = data.index(day), sid_index[sid]
        if data.preliminary[row, j]:
            continue
        for var, k in (("tmax", 0), ("tmin", 1)):
            fc, obs = lead.get(f"{var}_c"), data.values[row, j, k]
            if fc is not None and np.isfinite(obs):
                errors[var].setdefault(lead.get("source"), []).append(abs(fc - float(obs)))
    out = {}
    for var, kinds in errors.items():
        every = [e for es in kinds.values() for e in es]
        if every:
            out[var] = {"n": len(every), "mae": _r(np.mean(every)),
                        "by_source": {k: {"n": len(es), "mae": _r(np.mean(es))} for k, es in sorted(kinds.items())}}
    return out


# ---------------------------------------------------------------- full record

def calibrated_votes(out, obs, lag=2):
    """P(rain) given how many models show rain, learned causally per lead from all cities.

    The raw share of models is not a probability, so comparing AWF with it alone flatters
    AWF. This is the simple version anyone could make.
    """
    n, J = obs.shape
    result = np.full(out["pop_models"].shape, np.nan)
    for L in range(out["pop_models"].shape[1]):
        share = out["pop_models"][:, L]
        prior = np.array([0.05, 0.35, 0.6, 0.85])
        hits, counts = prior * 5, np.full(4, 5.0)
        for i in range(out["start"], out["last_issue"] + 1):
            past = i - lag - L
            if past >= out["start"]:
                known = np.isfinite(share[past]) & np.isfinite(obs[i - lag])
                votes = np.round(share[past][known] * 3).astype(int)
                np.add.at(hits, votes, (obs[i - lag][known] >= POP_THRESHOLD_MM).astype(float))
                np.add.at(counts, votes, 1)
            ok = np.isfinite(share[i])
            result[i, L, ok] = (hits / counts)[np.round(share[i, ok] * 3).astype(int)]
    return result


def replay_cases(inp, out, start=RECORD_START):
    """Cases from a causal AWF v2 replay (correction.run output) for issue days from ``start``."""
    dates = inp.dates
    n, J = len(dates), len(inp.stations)
    first = max(out["start"], dates.index(start) if start in dates else out["start"])
    issues = np.arange(first, out["last_issue"] + 1)
    stations = np.array(inp.stations, dtype=object)
    temp = {"tmax": [], "tmin": []}
    rain = []
    votes = calibrated_votes(out, inp.obs[:, :, 2])

    def own(R, L, values):
        """The own model's forecast for lead L, issued with observations OWN_DELAY_DAYS old."""
        h = L + OWN_DELAY_DAYS - 1
        if values is None or h >= values.shape[1]:
            return np.full((len(R), J) + values.shape[3:] if values is not None else (len(R), J), np.nan)
        return values[R - OWN_DELAY_DAYS, h]

    for L in RECORD_LEADS:
        R = issues[issues + L < n]
        if not len(R):
            continue
        T = R + L
        full = out["n_models"][R, L] == len(MODELS)                       # [r, J]
        iss = np.repeat(np.array([dates[i] for i in R], "datetime64[D]")[:, None], J, 1)
        val = np.repeat(np.array([dates[t] for t in T], "datetime64[D]")[:, None], J, 1)
        sta = np.repeat(stations[None], len(R), 0)
        for v, var in ((0, "tmax"), (1, "tmin")):
            obs = inp.obs[T, :, v]
            fc = {"awf": out["fc"][R, L, :, v], "climatology": out["clim"][R, L, :, v],
                  "consensus": out["raw_mean"][R, L, :, v],
                  "consensus_bias_corrected": np.where(out["bc_ready"][R, L], out["bc_mean"][R, L, :, v], np.nan)}
            for m, model in enumerate(MODELS):
                fc[model] = out["raw_model"][R, L, :, m, v]
            stations_only = own(R, L, inp.v1)
            fc["statistical"] = stations_only[..., v] if stations_only.ndim == 3 else stations_only
            ok = full & np.isfinite(obs)
            for k in CORE:
                ok &= np.isfinite(fc[k])
            temp[var].append(Cases(iss[ok], val[ok], sta[ok], np.full(ok.sum(), L), obs[ok], {k: a[ok] for k, a in fc.items()}))
        pr = inp.obs[T, :, 2]
        p = {"awf": out["pop"][R, L], "model_fraction": out["pop_models"][R, L], "climatology": out["pop_clim"][R, L],
             "model_fraction_calibrated": votes[R, L], "statistical": own(R, L, inp.v1_pop)}
        ok = full & np.isfinite(pr) & np.isfinite(p["awf"]) & np.isfinite(p["model_fraction"]) & np.isfinite(p["climatology"])
        rain.append(Cases(iss[ok], val[ok], sta[ok], np.full(ok.sum(), L), (pr[ok] >= POP_THRESHOLD_MM).astype(float),
                          {k: a[ok] for k, a in p.items()}))
    temp_keys = [k for k, _, _ in SOURCES]
    return {"tmax": Cases.concat(temp["tmax"], temp_keys), "tmin": Cases.concat(temp["tmin"], temp_keys),
            "pop": Cases.concat(rain, [k for k, _, _ in RAIN_SOURCES])}


MODEL_NAMES = {"gem_seamless": "GEM", "ecmwf_ifs025": "ECMWF", "gfs_seamless": "GFS"}


def replay_gaps(inp, out, start=RECORD_START):
    """Valid days in the full record that could not be scored, by lead, with the reason:
    {"5": {"2026-06-12": "GEM"}} means GEM's run for that lead is missing from the model
    archive, so no case has all three models."""
    dates = inp.dates
    first = max(out["start"], dates.index(start) if start in dates else out["start"])
    gaps = {}
    for L in RECORD_LEADS:
        item = {}
        for r in range(first, out["last_issue"] + 1):
            t = r + L
            if t >= len(dates) or not np.isfinite(inp.obs[t, :, 0]).any():
                continue
            if (out["n_models"][r, L] == len(MODELS)).any():
                continue
            have = np.isfinite(out["raw_model"][r, L, :, :, 0]).any(0)
            missing = [MODEL_NAMES[m] for k, m in enumerate(MODELS) if not have[k]]
            item[str(dates[t])] = ", ".join(missing) or "model"
        if item:
            gaps[str(L)] = item
    return gaps


def compute_replay(root):
    """Run the full causal replay on its own (the daily update hands over its own run)."""
    from ..sources import model_forecasts
    from ..blend import correction, evaluate as blend_evaluate
    settings, manifest, _ = blend_evaluate.settings_from_manifest(root)
    if not manifest.get("frozen"):
        raise ValueError("correction layer manifest is not frozen")
    inp = blend_evaluate.load(root)
    have = [i for i in range(len(inp.dates)) if np.isfinite(inp.obs[i, :, 0]).any()
            and np.isfinite(inp.nwp[model_forecasts.MAX_PREVIOUS_DAY, :, i]).any()]
    out = correction.run(inp, settings, blend_evaluate._rows(inp), have[-1])
    return inp, out


# ---------------------------------------------------------------- scoring

def _boot_diff(d, days, rng):
    """95% interval of mean(d), resampling blocks of consecutive issue days."""
    blocks = (days - np.datetime64("2000-01-01")).astype(int) // BLOCK_DAYS
    uniq, inv = np.unique(blocks, return_inverse=True)
    if len(uniq) < 5:
        return None
    sums = np.bincount(inv, weights=d); counts = np.bincount(inv).astype(float)
    idx = rng.integers(0, len(uniq), (BOOT, len(uniq)))
    means = sums[idx].sum(1) / counts[idx].sum(1)
    return [_r(np.percentile(means, 2.5)), _r(np.percentile(means, 97.5))]


def _summarize_temp(c, mask, rng):
    """Per-source MAE, bias, RMSE and AWF head-to-head on the masked cases."""
    n = int(mask.sum())
    out = {"n": n, "days": int(len(np.unique(c.issue[mask]))), "sources": {}}
    if not n:
        return out
    awf_err = np.abs(c.fc["awf"] - c.obs)
    for key, _, _ in SOURCES:
        sel = mask & np.isfinite(c.fc[key])
        if not sel.any():
            continue
        e = c.fc[key][sel] - c.obs[sel]
        item = {"n": int(sel.sum()), "mae": _r(np.abs(e).mean()), "bias": _r(e.mean()), "rmse": _r(np.sqrt((e ** 2).mean()))}
        if key != "awf":
            a, b = awf_err[sel], np.abs(e)
            item["awf_win_rate"] = _r(((a < b).sum() + 0.5 * (a == b).sum()) / len(a))
            item["awf_minus_mae"] = _r((a - b).mean())
            item["awf_minus_mae_ci95"] = _boot_diff(a - b, c.issue[sel], rng)
        out["sources"][key] = item
    return _verdict(out)


def _verdict(out):
    rivals = {k: v for k, v in out["sources"].items() if k in (*DAY_RIVALS, "consensus_bias_corrected")}
    if not rivals or "awf" not in out["sources"]:
        return out
    out["best_rival"] = min(rivals, key=lambda k: rivals[k]["mae"])
    awf_mae = out["sources"]["awf"]["mae"]
    lower = all(awf_mae < v["mae"] for v in rivals.values())
    sure = lower and all((v.get("awf_minus_mae_ci95") or [0, 0])[1] < 0 for v in rivals.values())
    if out["days"] < MIN_DAYS_FOR_VERDICT:
        out["verdict"] = "early_lead" if lower else "early_behind"
    else:
        out["verdict"] = "beats_all" if sure else ("ahead_not_sure" if lower else "behind")
    return out


def _summarize_rain(c, mask):
    out = {"n": int(mask.sum()), "days": int(len(np.unique(c.issue[mask]))), "sources": {}}
    for key, _, _ in RAIN_SOURCES:
        sel = mask & np.isfinite(c.fc[key])
        if sel.any():
            out["sources"][key] = {"n": int(sel.sum()), "brier": _r(((c.fc[key][sel] - c.obs[sel]) ** 2).mean())}
    return out


def own_vs_bar(c, rng):
    """AWF's own model against the corrected average and normals on identical cases,
    forecasts 1 to 3 days ahead."""
    keys = ("statistical", "consensus_bias_corrected", "climatology")
    sel = (c.lead >= NEAR[0]) & (c.lead <= NEAR[1])
    for k in keys:
        sel &= np.isfinite(c.fc[k])
    if not sel.any():
        return {"n": 0, "days": 0, "sources": {}}
    err = {k: np.abs(c.fc[k] - c.obs)[sel] for k in keys}
    diff = err["statistical"] - err["consensus_bias_corrected"]
    return {"n": int(sel.sum()), "days": int(len(np.unique(c.issue[sel]))),
            "sources": {k: {"mae": _r(e.mean())} for k, e in err.items()},
            "own_minus_bar_mae": _r(diff.mean()), "own_minus_bar_ci95": _boot_diff(diff, c.issue[sel], rng)}


def _by_day(c, keys):
    """Per valid day, leads 1-3 pooled: sums and counts of absolute error per source."""
    near = (c.lead >= NEAR[0]) & (c.lead <= NEAR[1])
    if not near.any():
        return [], {}
    days, inv = np.unique(c.valid[near], return_inverse=True)
    sums, counts = {}, {}
    for k in keys:
        e = np.abs(c.fc[k][near] - c.obs[near])
        f = np.isfinite(e)
        sums[k] = np.bincount(inv[f], weights=e[f], minlength=len(days))
        counts[k] = np.bincount(inv[f], minlength=len(days))
    timeline = []
    for i, d in enumerate(days):
        item = {"date": str(d), "n": int(counts["awf"][i])}
        for k in keys:
            if counts[k][i]:
                item[k + "_sum"] = _r(sums[k][i], 3); item[k + "_n"] = int(counts[k][i])
        timeline.append(item)
    # Daily wins: same cities and leads for AWF and each core rival on that day.
    wins = {}
    full = counts["awf"] >= MIN_CASES_PER_DAY
    a = np.where(full, sums["awf"] / np.maximum(counts["awf"], 1), np.nan)
    for k in (*DAY_RIVALS, "consensus_bias_corrected"):
        if not counts[k].any():
            continue
        b = np.where(counts[k] > 0, sums[k] / np.maximum(counts[k], 1), np.nan)
        w, l = full & (a < b), full & (a > b)
        last = np.arange(len(days)) >= len(days) - 30
        wins[k] = {"days": int(full.sum()), "wins": int(w.sum()), "losses": int(l.sum()),
                   "last30_days": int((full & last).sum()), "last30_wins": int((w & last).sum())}
    allw = full.copy()
    for k in MODELS:
        allw &= a < sums[k] / np.maximum(counts[k], 1)
    wins["all_three_models"] = {"days": int(full.sum()), "wins": int(allw.sum())}
    return timeline, wins


def _daily_by_lead(c):
    """Per valid day and single lead: case count and summed absolute error for AWF and
    the day rivals, as compact aligned arrays (lets the page show wins for any lead)."""
    if not len(c):
        return {"dates": [], "by_lead": {}}
    days, inv = np.unique(c.valid, return_inverse=True)
    keys = ("awf", *DAY_RIVALS, "consensus_bias_corrected")
    out = {"dates": [str(d) for d in days], "by_lead": {}}
    for L in LEADS:
        sel = c.lead == L
        if not sel.any():
            continue
        item = {}
        for k in keys:
            e = np.abs(c.fc[k] - c.obs)
            f = sel & np.isfinite(e)
            if not f.any():
                continue
            n = np.bincount(inv[f], minlength=len(days))
            sm = np.bincount(inv[f], weights=e[f], minlength=len(days))
            item[k] = [round(float(x), 2) for x in sm]
            if k == "awf":
                item["n"] = [int(x) for x in n]
            elif not np.array_equal(n, item.get("n")):
                item[k + "_n"] = [int(x) for x in n]
        out["by_lead"][str(L)] = item
    return out


def _stations(c, keys, labels):
    near = (c.lead >= NEAR[0]) & (c.lead <= NEAR[1])
    rows = []
    for sid in sorted(set(c.station[near]), key=lambda s: labels.get(s, s)):
        sel = near & (c.station == sid)
        item = {"station": sid, "label": labels.get(sid, sid), "n": int(sel.sum())}
        for k in keys:
            s = sel & np.isfinite(c.fc[k])
            if s.any():
                item[k] = _r(np.abs(c.fc[k][s] - c.obs[s]).mean())
        rows.append(item)
    return rows


def score_book(cases, labels, seed=0):
    """All aggregates for one record book (live or full record)."""
    rng = np.random.default_rng(seed)
    result = {"variables": {}}
    keys = [k for k, _, _ in SOURCES]
    for var in ("tmax", "tmin"):
        c = cases[var]
        every = np.ones(len(c), bool)
        by_lead = [dict(_summarize_temp(c, c.lead == L, rng), lead_days=L) for L in LEADS]
        timeline, wins = _by_day(c, keys)
        result["variables"][var] = {"by_lead": by_lead, "all_leads": dict(_summarize_temp(c, every, rng), lead_days=None),
                                    "timeline": timeline, "day_wins": wins, "daily_by_lead": _daily_by_lead(c), "stations": _stations(c, keys, labels)}
    p = cases["pop"]
    result["variables"]["pop"] = {"by_lead": [dict(_summarize_rain(p, p.lead == L), lead_days=L) for L in LEADS],
                                  "all_leads": _summarize_rain(p, np.ones(len(p), bool))}
    result["own_vs_bar"] = {var: own_vs_bar(cases[var], rng) for var in ("tmax", "tmin")}
    days = np.unique(cases["tmax"].issue)
    result["issue_days_scored"] = int(len(days))
    result["first_issue"], result["last_issue"] = (str(days[0]), str(days[-1])) if len(days) else (None, None)
    vd = np.unique(cases["tmax"].valid)
    result["last_valid"] = str(vd[-1]) if len(vd) else None
    result["cases"] = int(len(cases["tmax"]) + len(cases["tmin"]))
    return result


def backtest(root):
    """Frozen holdout numbers, kept as a fallback when no full record is available."""
    path = Path(root) / "evidence/awf_v2_holdout_test.json"
    if not path.exists():
        return None
    ev = json.loads(path.read_text(encoding="utf-8"))
    out = {"period": ev.get("test_period"), "label": ev.get("status"), "variables": {}}
    for var, name in (("tmax", "TMAX"), ("tmin", "TMIN")):
        rows = []
        for r in ev["test"].get(name, []):
            src = {"awf": {"mae": r.get("awf_v2_mae"), "bias": r.get("awf_v2_bias")},
                   "consensus": {"mae": r.get("raw_consensus_mae")},
                   "consensus_bias_corrected": {"mae": r.get("bias_corrected_consensus_mae")},
                   "statistical": {"mae": r.get("awf_v1_statistical_mae_same_lead_from_issue_day")},
                   "climatology": {"mae": r.get("climatology_mae")}}
            for m in MODELS:
                src[m] = {"mae": r.get(f"{m}_raw_mae")}
            src = {k: v for k, v in src.items() if v.get("mae") is not None}
            item = {"lead_days": r["lead_days"], "n": r.get("n"), "sources": src,
                    "awf_minus_bias_corrected_consensus_ci95": r.get("mae_minus_consensus_ci95"),
                    "tested": r["lead_days"] <= 6}
            rivals = {k: v["mae"] for k, v in src.items() if k in (*MODELS, "consensus", "consensus_bias_corrected")}
            if rivals:
                item["best_rival"] = min(rivals, key=rivals.get)
            rows.append(item)
        stations = [{"station": sid, "awf": v.get("awf_v2_mae"), "consensus_bias_corrected": v.get("bias_corrected_consensus_mae"), "n": v.get("n")}
                    for sid, v in ((ev["test"][name][1] if len(ev["test"].get(name, [])) > 1 else {}).get("by_station") or {}).items()]
        out["variables"][var] = {"by_lead": rows, "stations_lead1": stations}
    out["variables"]["pop"] = {"by_lead": [{"lead_days": r["lead_days"], "n": r.get("n"),
                                            "sources": {"awf": {"brier": r.get("awf_v2_brier")},
                                                        "model_fraction": {"brier": r.get("model_fraction_brier")},
                                                        "climatology": {"brier": r.get("climatology_brier")}}}
                                           for r in ev["test"].get("PRECIP_OCCURRENCE", [])]}
    return out


def build(root=ROOT, render=True, replay=None, rebuild_missing=False):
    """Rescore everything. ``replay`` is (inp, out) from a causal AWF v2 replay; without
    it the full record stored by the previous build is kept unchanged, unless there is
    none and ``rebuild_missing`` is set."""
    root = Path(root)
    data = observations.load(root)
    stations = observations.load_network(root)["stations"]
    labels = {s["id"]: s["label"] for s in stations}
    archived = len(list((root / ARCHIVE).glob("*.json"))) if (root / ARCHIVE).exists() else 0
    previous = root / OUT_DIR / "scoreboard.json"
    record = None
    if replay is not None:
        record = score_book(replay_cases(*replay), labels)
        record["gaps"] = replay_gaps(*replay)
        record["label"] = "walk-forward replay with frozen settings; model inputs from the Open-Meteo Previous Runs archive"
        record["record_start"] = str(RECORD_START)
    elif previous.exists():
        try:
            record = json.loads(previous.read_text(encoding="utf-8")).get("record")
        except (OSError, ValueError):
            record = None
    if record is None and replay is None and rebuild_missing:
        # First build (or the stored record was lost): run the replay once.
        try:
            replay = compute_replay(root)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            print(f"Full record not rebuilt: {exc}", file=sys.stderr)
        if replay is not None:
            record = score_book(replay_cases(*replay), labels)
            record["gaps"] = replay_gaps(*replay)
            record["label"] = "walk-forward replay with frozen settings; model inputs from the Open-Meteo Previous Runs archive"
            record["record_start"] = str(RECORD_START)
    live = dict(score_book(collect_cases(root, data), labels), published=published_cases(root, data))
    board = {
        "schema_version": "scoreboard-3.0.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "observations_through": str(data.end),
        "archived_issues": archived,
        "min_days_for_verdict": MIN_DAYS_FOR_VERDICT, "evidence_target_days": EVIDENCE_TARGET_DAYS, "min_cases_per_day": MIN_CASES_PER_DAY,
        "near_leads": list(NEAR),
        "sources": [{"key": k, "label": n, "rival": r} for k, n, r in SOURCES]
                   + [{"key": k, "label": n, "rival": r} for k, n, r in RAIN_SOURCES if r],
        "stations": labels,
        "live": live,
        "record": record,
        "own_model_gate": gate.status(live, record),
        "backtest": backtest(root),
        "rules": [
            "Live: only the first archived AWF issue for each date, city and lead counts.",
            f"Full record: AWF replayed day by day from {RECORD_START.strftime('%B')} {RECORD_START.day}, {RECORD_START.year}, the first day never used to choose any setting, with only the data that existed on each issue day. It grows by one day with every daily run and covers forecasts up to six days ahead. AWF's own model gets observations up to the day before issue, as it usually has live.",
            "Every source is scored on the same cases: AWF, GEM, ECMWF, GFS and normals must all be present.",
            "A day counts as a win when AWF's average miss over all cities, for forecasts 1 to 3 days ahead, is smaller than the rival's that day.",
            "Observations: ECCC daily climate data, preliminary values skipped.",
            f"A verdict needs at least {MIN_DAYS_FOR_VERDICT} issue days. 'Beats' also needs the 95% interval of the error difference, resampling 10-day blocks, to stay below zero.",
            "Rain chances: the share of models showing rain is not a true probability, so a calibrated version is the fair rival. Live forecasts do not store it, so live rain is compared with the own model and normal odds only.",
        ],
    }
    write_json(root / OUT_DIR / "scoreboard.json", board)
    if render:
        from ..site.scoreboard_page import render_page
        render_page(root, board)
    return board


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--replay", action="store_true", help="also rebuild the full record (a few minutes)")
    args = parser.parse_args()
    board = build(ROOT, replay=compute_replay(ROOT) if args.replay else None)
    summary = {"observations_through": board["observations_through"], "page": f"{OUT_DIR}/index.html"}
    for name in ("live", "record"):
        b = board.get(name)
        if b:
            w = b["variables"]["tmax"]["day_wins"]
            summary[name] = {"issue_days_scored": b["issue_days_scored"], "cases": b["cases"],
                             "tmax_days_awf_beat_all_three_models": (w.get("all_three_models") or {}).get("wins"),
                             "tmax_days_scored": (w.get("all_three_models") or {}).get("days")}
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
