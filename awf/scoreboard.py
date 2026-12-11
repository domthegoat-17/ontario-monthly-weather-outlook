"""Accuracy scoreboard: is AWF beating the forecasts it learns from?

Every AWF v2 issue archived by the daily update (data/daily/forecast_archive_v2) already
holds, for each city and lead, the AWF forecast and the raw GEM, ECMWF and GFS values it
started from, plus the station-network model and normal temperatures. Once the valid day
is observed, this module scores all of them on exactly the same cases and writes:

    outputs/daily/scoreboard/scoreboard.json   aggregates only (no per-case rows)
    outputs/daily/scoreboard/index.html        self-contained page in the dashboard's style

Rules, so the comparison stays honest:

- Only the first archived issue for an (issue date, city, lead) counts, as in
  daily.prospective(), so a rerun can never replace a worse forecast.
- Only entries produced by the correction layer (source "awf_v2") are scored. Fallback
  entries copied from the station-network model are skipped.
- A case is scored for a variable only when AWF, all three raw models and normals are
  present, so every source in the main table is judged on identical cases. The
  station-network model is scored on the subset where it is also present.
- Preliminary observations are skipped, as in the daily verification.
- "Beats" needs both a lower mean absolute error and a 95% interval (resampling whole
  issue days, since cities on the same day share weather) that stays below zero.

The retrospective back-test from evidence/awf_v2_holdout_test.json is carried along as
context and labelled as such. Synthetic weather is never used.

Run on its own (reads archives only, no network):  python -m awf.scoreboard
"""

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from . import daily_sources
from .storage import write_json

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = "data/daily/forecast_archive_v2"
OUT_DIR = "outputs/daily/scoreboard"
MODELS = ("gem_seamless", "ecmwf_ifs025", "gfs_seamless")
LEADS = range(0, 8)
POP_THRESHOLD_MM = 1.0
MIN_DAYS_FOR_VERDICT = 14
EVIDENCE_TARGET_DAYS = 28
BOOT = 2000

# Display order and names. "rival" marks the sources AWF has to beat.
SOURCES = [
    ("awf", "AWF", False),
    ("gem_seamless", "GEM (Canada)", True),
    ("ecmwf_ifs025", "ECMWF (Europe)", True),
    ("gfs_seamless", "GFS (US)", True),
    ("consensus", "Three models averaged", True),
    ("statistical", "AWF station network", False),
    ("climatology", "Normal temperatures", False),
]


def _f(x):
    return float(x) if x is not None and np.isfinite(x) else None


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
    """Paired verification cases. One row per (issue, city, lead, variable)."""
    sid_index = {s: i for i, s in enumerate(data.stations)}
    temp, rain = [], []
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
        base = {"issue_date": issue_date, "valid_date": lead["valid_date"], "station": sid, "lead": lead["lead_days"]}
        for var, k in (("tmax", 0), ("tmin", 1)):
            if not np.isfinite(obs[k]):
                continue
            fc = {"awf": lead.get(f"{var}_c"), "climatology": lead.get(f"{var}_climatology_c"),
                  "statistical": lead.get(f"statistical_{var}_c")}
            for m in MODELS:
                fc[m] = lead.get(f"{m}_{var}_c")
            core = ["awf", "climatology", *MODELS]
            if any(fc[c] is None for c in core):
                continue
            fc["consensus"] = float(np.mean([fc[m] for m in MODELS]))
            temp.append(dict(base, var=var, obs=float(obs[k]), fc={c: float(v) for c, v in fc.items() if v is not None}))
        if np.isfinite(obs[2]) and lead.get("pop") is not None and lead.get("pop_climatology") is not None:
            p = {"awf": lead["pop"], "climatology": lead["pop_climatology"]}
            if lead.get("statistical_pop") is not None:
                p["statistical"] = lead["statistical_pop"]
            rain.append(dict(base, var="pop", obs=float(obs[2] >= POP_THRESHOLD_MM), fc=p))
    return temp, rain


def _boot_diff(err_a, err_b, days, rng):
    """95% interval of mean(err_a - err_b), resampling whole issue days."""
    uniq = sorted(set(days))
    if len(uniq) < 5:
        return None
    d = np.asarray(err_a) - np.asarray(err_b)
    days = np.asarray(days)
    sums = np.array([d[days == u].sum() for u in uniq]); counts = np.array([(days == u).sum() for u in uniq])
    idx = rng.integers(0, len(uniq), (BOOT, len(uniq)))
    means = sums[idx].sum(1) / counts[idx].sum(1)
    return [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]


def _summarize_temp(cases, rng):
    """Per-source MAE, bias, RMSE and AWF head-to-head on one set of cases."""
    n = len(cases)
    days = [c["issue_date"] for c in cases]
    out = {"n": n, "days": len(set(days)), "sources": {}}
    if not n:
        return out
    obs = np.array([c["obs"] for c in cases])
    awf_err = np.abs(np.array([c["fc"]["awf"] for c in cases]) - obs)
    for key, _, rival in SOURCES:
        sel = [i for i, c in enumerate(cases) if key in c["fc"]]
        if not sel:
            continue
        f = np.array([cases[i]["fc"][key] for i in sel]); o = obs[sel]
        e = f - o
        item = {"n": len(sel), "mae": float(np.abs(e).mean()), "bias": float(e.mean()),
                "rmse": float(np.sqrt((e ** 2).mean()))}
        if key != "awf":
            a, b = awf_err[sel], np.abs(e)
            item["awf_win_rate"] = float(((a < b).sum() + 0.5 * (a == b).sum()) / len(sel))
            item["awf_minus_mae"] = float((a - b).mean())
            item["awf_minus_mae_ci95"] = _boot_diff(a, b, [days[i] for i in sel], rng)
        out["sources"][key] = item
    rivals = {k: out["sources"][k] for k, _, r in SOURCES if r and k in out["sources"]}
    best = min(rivals, key=lambda k: rivals[k]["mae"])
    out["best_rival"] = best
    awf_mae = out["sources"]["awf"]["mae"]
    lower = all(awf_mae < v["mae"] for v in rivals.values())
    sure = lower and all((v.get("awf_minus_mae_ci95") or [0, 0])[1] < 0 for v in rivals.values())
    if out["days"] < MIN_DAYS_FOR_VERDICT:
        out["verdict"] = "early_lead" if lower else "early_behind"
    else:
        out["verdict"] = "beats_all" if sure else ("ahead_not_sure" if lower else "behind")
    return out


def _summarize_rain(cases):
    out = {"n": len(cases), "days": len({c["issue_date"] for c in cases}), "sources": {}}
    for key in ("awf", "statistical", "climatology"):
        sel = [c for c in cases if key in c["fc"]]
        if sel:
            b = np.array([(c["fc"][key] - c["obs"]) ** 2 for c in sel])
            out["sources"][key] = {"n": len(sel), "brier": float(b.mean())}
    if "awf" in out["sources"] and out["sources"].get("climatology", {}).get("brier"):
        out["awf_skill_vs_climatology"] = 1 - out["sources"]["awf"]["brier"] / out["sources"]["climatology"]["brier"]
    return out


def live_scores(temp, rain, labels, seed=0):
    rng = np.random.default_rng(seed)
    result = {"variables": {}}
    for var in ("tmax", "tmin"):
        cases = [c for c in temp if c["var"] == var]
        by_lead = [dict(_summarize_temp([c for c in cases if c["lead"] == L], rng), lead_days=L) for L in LEADS]
        pooled = dict(_summarize_temp(cases, rng), lead_days=None)
        # Daily timeline: the next three days (leads 1-3) pooled, by valid date.
        timeline = []
        near = [c for c in cases if 1 <= c["lead"] <= 3]
        for day in sorted({c["valid_date"] for c in near}):
            sel = [c for c in near if c["valid_date"] == day]
            item = {"date": day, "n": len(sel)}
            for key, _, _ in SOURCES:
                e = [abs(c["fc"][key] - c["obs"]) for c in sel if key in c["fc"]]
                if e:
                    item[key] = float(np.mean(e))
                    item[key + "_sum"] = float(np.sum(e)); item[key + "_n"] = len(e)
            timeline.append(item)
        stations = []
        for sid in sorted({c["station"] for c in near}, key=lambda s: labels.get(s, s)):
            sel = [c for c in near if c["station"] == sid]
            item = {"station": sid, "label": labels.get(sid, sid), "n": len(sel)}
            for key, _, _ in SOURCES:
                e = [abs(c["fc"][key] - c["obs"]) for c in sel if key in c["fc"]]
                if e:
                    item[key] = float(np.mean(e))
            stations.append(item)
        result["variables"][var] = {"by_lead": by_lead, "all_leads": pooled, "timeline": timeline, "stations": stations}
    result["variables"]["pop"] = {"by_lead": [dict(_summarize_rain([c for c in rain if c["lead"] == L]), lead_days=L) for L in LEADS],
                                  "all_leads": _summarize_rain(rain)}
    days = sorted({c["issue_date"] for c in temp})
    result["issue_days_scored"] = len(days)
    result["first_issue"], result["last_issue"] = (days[0], days[-1]) if days else (None, None)
    result["cases"] = len(temp)
    return result


def backtest(root):
    """Retrospective holdout numbers in the same shape, from the frozen test evidence."""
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
                    "awf_closer_than_consensus_fraction": r.get("awf_v2_closer_than_consensus_fraction"),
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


def build(root=ROOT, render=True):
    root = Path(root)
    data = daily_sources.load(root)
    stations = daily_sources.load_network(root)["stations"]
    labels = {s["id"]: s["label"] for s in stations}
    temp, rain = collect_cases(root, data)
    archived = len(list((root / ARCHIVE).glob("*.json"))) if (root / ARCHIVE).exists() else 0
    board = {
        "schema_version": "scoreboard-1.0.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "observations_through": str(data.end),
        "archived_issues": archived,
        "min_days_for_verdict": MIN_DAYS_FOR_VERDICT, "evidence_target_days": EVIDENCE_TARGET_DAYS,
        "sources": [{"key": k, "label": n, "rival": r} for k, n, r in SOURCES]
                   + [{"key": "consensus_bias_corrected", "label": "Models averaged, bias removed", "rival": True},
                      {"key": "model_fraction", "label": "Share of models showing rain", "rival": True}],
        "stations": labels,
        "live": live_scores(temp, rain, labels),
        "backtest": backtest(root),
        "rules": [
            "Only the first archived AWF issue for each date, city and lead counts.",
            "Every source is scored on the same cases: AWF, GEM, ECMWF, GFS and normals must all be present.",
            "Raw GEM, ECMWF and GFS values are the exact numbers AWF started from on that issue.",
            "Observations: ECCC daily climate data, preliminary values skipped.",
            f"A verdict needs at least {MIN_DAYS_FOR_VERDICT} issue days. 'Beats' also needs the 95% interval of the error difference, resampling whole days, to stay below zero.",
            "Rain chances: the archive keeps no raw model probabilities, so AWF is compared with the station network and normal odds.",
        ],
    }
    out = root / OUT_DIR
    write_json(out / "scoreboard.json", board)
    if render:
        from .scoreboard_page import render_page
        render_page(root, board)
    return board


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.parse_args()
    board = build(ROOT)
    live = board["live"]
    print(json.dumps({"issue_days_scored": live["issue_days_scored"], "cases": live["cases"],
                      "observations_through": board["observations_through"],
                      "page": f"{OUT_DIR}/index.html"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
