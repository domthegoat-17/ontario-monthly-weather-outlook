"""Second learner: predict what AWF v2 still gets wrong, from signals the models may miss.

Target: the AWF v2 error (observed minus forecast) for max and min temperature. A
gradient-boosted tree model (scikit-learn HistGradientBoostingRegressor) is refitted at
the start of every month, walk-forward, on cases whose observation was already known
(target date <= first issue day of the month - obs_lag). It can learn non-linear
situations such as "models too warm on calm nights over deep snow".

Features, all known on the issue day:
- lead, variable, city, season
- each model's anomaly, the spread between models, AWF v2's anomaly for both variables
- AWF v2 precipitation chance and the models' mean amount
- AO, NAO and PNA on the day before issue; ONI two months before
- snow depth at the city two days before issue (ECCC), heavy smoke over the city the
  day before issue (NOAA HMS, 2023 onward; otherwise unknown)
- the mean AWF v2 error for that city, variable and lead over the last 7 known targets

Status: proposal only. It is not used by the daily forecast unless approved. Its
settings are chosen on development months (2024-10 to 2025-03, the first months with
six months of training). Its test is a second look at the 2025-04 onward period, which
was already used once for AWF v2, so its result is weaker evidence than a fresh holdout.
"""

import argparse
import json
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from . import adaptive, daily_eval, daily_sources, mos, mos_eval, noaa_drivers, nwp, weather_graph
from .storage import write_json

ROOT = Path(__file__).resolve().parents[1]
DEV = (date(2024, 10, 1), date(2025, 3, 31))
TEST_START = mos_eval.TEST_START
MIN_TRAIN_MONTHS = 6
GRID = {"shrink": [0.25, 0.5, 1.0], "max_leaf_nodes": [15, 31]}
FEATURES = ["lead", "variable", "city", "doy_cos", "doy_sin", "gem_anom", "ecmwf_anom", "gfs_anom", "model_spread",
            "v2_anom", "v2_other_anom", "pop", "model_precip_mm", "ao", "nao", "pna", "oni", "snow_depth_cm",
            "heavy_smoke", "recent_error"]


def load(root):
    data, stations = daily_eval.load_inputs(root)
    settings_a, _ = daily_eval.settings_from_manifest(root)
    prep = adaptive.prepare(data, stations, settings_a)
    res = adaptive.run(prep, settings_a)
    inp = mos.build_inputs(prep, nwp.load_history(root, set(prep.targets)), res)
    settings, manifest, digest = mos_eval.settings_from_manifest(root)
    have = [i for i in range(len(inp.dates)) if np.isfinite(inp.obs[i, :, 0]).any() and np.isfinite(inp.nwp[nwp.MAX_PREVIOUS_DAY, :, i]).any()]
    out = mos.run(inp, settings, inp.dates.index(mos_eval.FIRST_ISSUE), have[-1])
    idx = weather_graph.load_indices(root)
    tg = [s for s in stations if s["role"] == "target"]
    dated, _, smoke_days = noaa_drivers.load(root, {s["label"]: (s["lat"], s["lon"]) for s in tg})
    snwd = prep.raw[:, prep.target_index, daily_sources.VARS.index("SNWD")]
    return inp, out, settings, idx, dated["wildfire_smoke"], smoke_days, snwd, [s["label"] for s in tg]


def cases(inp, out, settings, idx, smoke, smoke_days, snwd, labels):
    """Feature matrix X, target y, and per-case keys (issue row, target row, lead, j, v)."""
    lag = settings.obs_lag
    dates = inp.dates
    rows, X, y = [], [], []
    recent = {}
    for i in range(out["start"], out["last_issue"] + 1):
        d = dates[i]
        prev = d - timedelta(days=1)
        ao, nao, pna = (idx[k].get(prev, np.nan) for k in ("AO", "NAO", "PNA"))
        om = (d.replace(day=1) - timedelta(days=40))
        oni = idx["ONI"].get((om.year, om.month), np.nan)
        w = 2 * np.pi * d.timetuple().tm_yday / 365.25
        known_smoke = prev in smoke_days
        for L in range(mos.LEADS - 1):            # leads 0-6 (lead 7 is not separately testable)
            t = i + L
            if t >= len(dates) or out["n_models"][i, L].min() == 0:
                continue
            for j in range(len(inp.stations)):
                if out["n_models"][i, L, j] < len(nwp.MODELS):
                    continue
                for v in range(2):
                    fc = out["fc"][i, L, j, v]
                    if not np.isfinite(fc):
                        continue
                    clim = out["clim"][i, L, j, v]
                    raw = out["raw_model"][i, L, j, :, v]
                    hist = recent.get((j, v, L), [])
                    known = [e for (tt, e) in hist if tt <= i - lag][-7:]
                    sn = snwd[i - lag, j] if i - lag >= 0 else np.nan
                    smoke_flag = (1.0 if labels[j] in smoke.get(prev, {}).get("heavy_cities", []) else 0.0) if known_smoke else np.nan
                    X.append([L, v, j, np.cos(w), np.sin(w), *(raw - clim), raw.std(), fc - clim,
                              out["fc"][i, L, j, 1 - v] - out["clim"][i, L, j, 1 - v], out["pop"][i, L, j], out["amount_models"][i, L, j],
                              ao, nao, pna, oni, sn, smoke_flag, np.mean(known) if known else np.nan])
                    o = inp.obs[t, j, v]
                    y.append(o - fc if np.isfinite(o) else np.nan)
                    rows.append((i, t, L, j, v))
                    if np.isfinite(o):
                        recent.setdefault((j, v, L), []).append((t, o - fc))
    return np.array(X, float), np.array(y, float), np.array(rows, int)


def walk_forward(inp, X, y, rows, settings, params, first_month, last_issue_date):
    """Monthly refits; returns predicted residual per case (NaN before training starts)."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    dates = inp.dates
    issue_dates = np.array([dates[r[0]] for r in rows])
    target_dates = np.array([dates[r[1]] for r in rows])
    pred = np.full(len(y), np.nan)
    m = first_month
    while m <= last_issue_date:
        nxt = (m.replace(day=28) + timedelta(days=4)).replace(day=1)
        train = (target_dates <= m - timedelta(days=settings.obs_lag)) & np.isfinite(y)
        apply = (issue_dates >= m) & (issue_dates < nxt)
        if train.sum() > 5000 and apply.any():
            model = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=params["max_leaf_nodes"],
                                                  l2_regularization=1.0, categorical_features=[1, 2], random_state=0)
            model.fit(X[train], y[train])
            pred[apply] = model.predict(X[apply]) * params["shrink"]
        m = nxt
    return pred


def summarize(inp, X, y, rows, pred, start, end, seed=0):
    dates = inp.dates
    issue = np.array([dates[r[0]] for r in rows]); target = np.array([dates[r[1]] for r in rows])
    sel = (issue >= start) & (target <= end) & np.isfinite(y) & np.isfinite(pred)
    rng = np.random.default_rng(seed)
    out = []
    for v, name in ((0, "TMAX"), (1, "TMIN")):
        for L in range(mos.LEADS - 1):
            s = sel & (rows[:, 4] == v) & (rows[:, 2] == L)
            if s.sum() == 0:
                continue
            e0 = np.abs(y[s]); e1 = np.abs(y[s] - pred[s])
            months = np.array([d.year * 12 + d.month for d in issue[s]])
            um = np.unique(months)
            g = [np.where(months == u)[0] for u in um]
            a = np.array([e1[k].sum() for k in g]); b = np.array([e0[k].sum() for k in g])
            boot = [1 - a[p].sum() / b[p].sum() for p in rng.integers(0, len(um), (2000, len(um)))]
            out.append({"variable": name, "lead_days": L, "n": int(s.sum()), "awf_v2_mae": float(e0.mean()),
                        "with_residual_mae": float(e1.mean()), "skill_vs_awf_v2": float(1 - e1.sum() / e0.sum()),
                        "skill_ci95_month_blocks": [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))]})
    return out


def run(root, log=print):
    t0 = time.time()
    inp, out, settings, idx, smoke, smoke_days, snwd, labels = load(root)
    X, y, rows = cases(inp, out, settings, idx, smoke, smoke_days, snwd, labels)
    log(f"{len(y)} cases, {time.time() - t0:.0f}s")
    last = inp.dates[out["last_issue"]]
    first = date(2024, 4, 1) + timedelta(days=0)
    first_pred = (first.replace(day=1) + timedelta(days=31 * MIN_TRAIN_MONTHS)).replace(day=1)
    trials = []
    for shrink in GRID["shrink"]:
        for leaves in GRID["max_leaf_nodes"]:
            p = {"shrink": shrink, "max_leaf_nodes": leaves}
            # Development: refits stop at the end of the development period.
            pred = walk_forward(inp, X, y, rows, settings, p, first_pred, DEV[1])
            sc = summarize(inp, X, y, rows, pred, DEV[0], DEV[1])
            obj = float(np.mean([r["skill_vs_awf_v2"] for r in sc]))
            trials.append({"params": p, "development_mean_skill_vs_awf_v2": obj})
            log(json.dumps(trials[-1]))
    best = max(trials, key=lambda r: r["development_mean_skill_vs_awf_v2"])
    pred = walk_forward(inp, X, y, rows, settings, best["params"], first_pred, last)
    test = summarize(inp, X, y, rows, pred, TEST_START, last)
    # Which features matter: permutation importance on the final fit, test-period sample.
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.inspection import permutation_importance
    issue = np.array([inp.dates[r[0]] for r in rows]); target = np.array([inp.dates[r[1]] for r in rows])
    train = (target < TEST_START) & np.isfinite(y)
    tst = (issue >= TEST_START) & np.isfinite(y)
    model = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=best["params"]["max_leaf_nodes"],
                                          l2_regularization=1.0, categorical_features=[1, 2], random_state=0).fit(X[train], y[train])
    rng = np.random.default_rng(0)
    sample = rng.choice(np.where(tst)[0], min(20000, tst.sum()), replace=False)
    imp = permutation_importance(model, X[sample], y[sample], scoring="neg_mean_absolute_error", n_repeats=3, random_state=0)
    importance = sorted(({"feature": f, "mae_increase_when_shuffled_c": round(float(m), 4)} for f, m in zip(FEATURES, imp.importances_mean)),
                        key=lambda r: -r["mae_increase_when_shuffled_c"])
    report = {"status": "proposal only; not used by the daily forecast unless approved",
              "evidence_tier": "second look: the test period was already scored once for AWF v2",
              "development_period": [str(DEV[0]), str(DEV[1])], "test_period": [str(TEST_START), str(last)],
              "grid": GRID, "trials": trials, "selected": best["params"], "test": test,
              "feature_importance_test_sample": importance, "features": FEATURES}
    write_json(Path(root) / "evidence/residual_learner_test.json", report)
    return report


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    r = run(ROOT)
    for row in r["test"]:
        print(row["variable"], row["lead_days"], round(row["awf_v2_mae"], 3), round(row["with_residual_mae"], 3),
              round(row["skill_vs_awf_v2"], 3), [round(c, 3) for c in row["skill_ci95_month_blocks"]])
    print(r["feature_importance_test_sample"][:10])
    return 0


if __name__ == "__main__":
    sys.exit(main())
