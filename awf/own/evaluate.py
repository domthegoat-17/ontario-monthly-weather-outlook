"""Walk-forward evaluation of the adaptive daily model.

Hyperparameters are chosen on the tuning period only, written to a manifest, and then
frozen before the holdout period is scored once. Skill intervals resample whole
calendar years, so correlated days and stations within a year are not treated as
independent. Not imported by the production update path's forecasting step.
"""

import argparse
import itertools
import json
import math
import sys
import time
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np

from ..sources import observations
from ..own import network
from ..sources.storage import write_json

ROOT = Path(__file__).resolve().parents[2]
TUNE = (date(2010, 1, 1), date(2014, 12, 31))
HOLDOUT_START = date(2015, 1, 1)
SQRT_PI = math.sqrt(math.pi)


def _crps_gauss(obs, mu, sigma):
    z = (obs - mu) / sigma
    pdf = np.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)
    cdf = 0.5 * (1 + np.vectorize(math.erf)(z / math.sqrt(2)))
    return sigma * (z * (2 * cdf - 1) + 2 * pdf - 1 / SQRT_PI)


def _boot(per_year_model, per_year_ref, rng, n=2000):
    years = sorted(per_year_model)
    if len(years) < 2:
        return None
    m = np.array([per_year_model[y] for y in years]); r = np.array([per_year_ref[y] for y in years])
    idx = rng.integers(0, len(years), (n, len(years)))
    skill = 1 - m[idx].sum(1) / r[idx].sum(1)
    return [float(np.percentile(skill, 2.5)), float(np.percentile(skill, 97.5))]


def score(prep, res, start, end, seed=0):
    """Score forecasts issued in [start, end]. Temperature in degC, precipitation occurrence as Brier."""
    rng = np.random.default_rng(seed)
    dates = prep.dates
    J = prep.target_index
    rows = np.array([i for i, d in enumerate(dates) if start <= d <= end and i < res["n_rows"]])
    years = np.array([dates[i].year for i in rows])
    H = res["blend"].shape[1]
    out = {"period": [str(start), str(end)], "issue_days": int(len(rows)), "variables": {}}
    for v, name, raw_index in ((0, "TMAX", 0), (1, "TMIN", 1)):
        leads = []
        for h in range(H):
            tau = res["target_row"][h][rows]
            ok_t = res["target_valid"][h][rows]
            obs = prep.raw[tau][:, J, raw_index]
            mu = res["target_mu"][h][rows][:, :, v]; sd = res["target_sd"][h][rows][:, :, v]
            fz = res["blend"][rows, h, :, v]
            fc = mu + fz * sd
            rls = mu + res["rls"][rows, h, :, v] * sd
            an = mu + res["analog"][rows, h, :, v] * sd
            pers = mu + prep.z_same[rows][:, J, v] * sd
            sig = res["sd_z"][rows, h, :, v] * sd
            ok = ok_t[:, None] & np.isfinite(obs) & np.isfinite(fc) & np.isfinite(pers)
            if ok.sum() == 0:
                leads.append({"lead_days": h + 1, "n": 0}); continue
            yrs = np.repeat(years[:, None], len(J), 1)[ok]
            e_m = np.abs(fc - obs)[ok]; e_c = np.abs(mu - obs)[ok]; e_p = np.abs(pers - obs)[ok]
            c_m = _crps_gauss(obs[ok], fc[ok], sig[ok]); c_c = _crps_gauss(obs[ok], mu[ok], sd[ok])
            sums = lambda e: {int(y): float(e[yrs == y].sum()) for y in np.unique(yrs)}
            ok_r = ok & np.isfinite(rls); ok_a = ok & np.isfinite(an)
            z = (obs[ok] - fc[ok]) / sig[ok]
            leads.append({
                "lead_days": h + 1, "n": int(ok.sum()), "years": int(len(np.unique(yrs))),
                "mae": float(e_m.mean()), "mae_climatology": float(e_c.mean()), "mae_persistence": float(e_p.mean()),
                "mae_rls_member": float(np.abs(rls - obs)[ok_r].mean()) if ok_r.any() else None,
                "mae_analog_member": float(np.abs(an - obs)[ok_a].mean()) if ok_a.any() else None,
                "bias": float((fc - obs)[ok].mean()),
                "mae_skill_vs_climatology": float(1 - e_m.sum() / e_c.sum()),
                "mae_skill_vs_climatology_ci95_year_resampled": _boot(sums(e_m), sums(e_c), rng),
                "mae_skill_vs_persistence": float(1 - e_m.sum() / e_p.sum()),
                "mae_skill_vs_persistence_ci95_year_resampled": _boot(sums(e_m), sums(e_p), rng),
                "crps": float(c_m.mean()), "crps_climatology": float(c_c.mean()),
                "crps_skill_vs_climatology": float(1 - c_m.sum() / c_c.sum()),
                "crps_skill_ci95_year_resampled": _boot(sums(c_m), sums(c_c), rng),
                "interval80_coverage": float((np.abs(z) <= 1.2816).mean()),
            })
        out["variables"][name] = leads
    leads = []
    praw = prep.raw[:, J, observations.VARS.index("PRCP")]
    for h in range(H):
        tau = res["target_row"][h][rows]
        obs = praw[tau]
        pop = res["pop"][rows, h]; clim = res["target_pop_clim"][h][rows]
        ok = res["target_valid"][h][rows][:, None] & np.isfinite(obs) & np.isfinite(pop) & np.isfinite(clim)
        if ok.sum() == 0:
            leads.append({"lead_days": h + 1, "n": 0}); continue
        yb = (obs >= network.POP_THRESHOLD_MM).astype(float)
        yrs = np.repeat(years[:, None], len(J), 1)[ok]
        b_m = ((pop - yb) ** 2)[ok]; b_c = ((clim - yb) ** 2)[ok]
        sums = lambda e: {int(y): float(e[yrs == y].sum()) for y in np.unique(yrs)}
        bins = np.linspace(0, 1, 6)
        rel = []
        for lo, hi in zip(bins[:-1], bins[1:]):
            sel = (pop[ok] >= lo) & (pop[ok] < hi if hi < 1 else pop[ok] <= hi)
            if sel.sum():
                rel.append({"forecast_bin": [float(lo), float(hi)], "n": int(sel.sum()),
                            "mean_forecast": float(pop[ok][sel].mean()), "observed_frequency": float(yb[ok][sel].mean())})
        amt = res["amount_analog"][rows, h]; amt_c = res["target_amt_clim"][h][rows]
        ok_a = ok & np.isfinite(amt) & np.isfinite(amt_c)
        leads.append({"lead_days": h + 1, "n": int(ok.sum()), "threshold_mm": network.POP_THRESHOLD_MM,
                      "brier": float(b_m.mean()), "brier_climatology": float(b_c.mean()),
                      "brier_skill_vs_climatology": float(1 - b_m.sum() / b_c.sum()),
                      "brier_skill_ci95_year_resampled": _boot(sums(b_m), sums(b_c), rng),
                      "amount_mae_mm": float(np.abs(amt - obs)[ok_a].mean()) if ok_a.any() else None,
                      "amount_mae_climatology_mm": float(np.abs(amt_c - obs)[ok_a].mean()) if ok_a.any() else None,
                      "reliability": rel})
    out["variables"]["PRECIP_OCCURRENCE"] = leads
    return out


def per_station(prep, res, start, end):
    """Lead-1 and lead-3 temperature MAE skill by target station (no intervals)."""
    dates = prep.dates; J = prep.target_index
    rows = np.array([i for i, d in enumerate(dates) if start <= d <= end and i < res["n_rows"]])
    out = []
    for j, sid in enumerate(prep.targets):
        item = {"station_identifier": sid}
        for h in (0, 2):
            tau = res["target_row"][h][rows]
            for v, name in ((0, "TMAX"), (1, "TMIN")):
                obs = prep.raw[tau, J[j], v]
                mu = res["target_mu"][h][rows][:, j, v]; sd = res["target_sd"][h][rows][:, j, v]
                fc = mu + res["blend"][rows, h, j, v] * sd
                ok = np.isfinite(obs) & np.isfinite(fc)
                item[f"{name}_lead{h + 1}_n"] = int(ok.sum())
                item[f"{name}_lead{h + 1}_mae"] = float(np.abs(fc - obs)[ok].mean()) if ok.any() else None
                item[f"{name}_lead{h + 1}_skill_vs_climatology"] = (
                    float(1 - np.abs(fc - obs)[ok].sum() / np.abs(mu - obs)[ok].sum()) if ok.any() else None)
        out.append(item)
    return out


def objective(scores):
    """Tuning objective: mean temperature CRPS skill and Brier skill over leads 1-3."""
    vals = []
    for name in ("TMAX", "TMIN"):
        vals += [l["crps_skill_vs_climatology"] for l in scores["variables"][name][:3] if l.get("n")]
    vals += [l["brier_skill_vs_climatology"] for l in scores["variables"]["PRECIP_OCCURRENCE"][:3] if l.get("n")]
    return float(np.mean(vals))


def load_inputs(root):
    data = observations.load(root)
    stations = observations.load_network(root)["stations"]
    return data, stations


def tune(root, log=print):
    data, stations = load_inputs(root)
    base = network.Settings()
    grid = {"forgetting": [1.0, 0.999, 0.998, 0.995], "ridge": [10.0, 30.0, 100.0], "n_components": [8, 16, 24]}
    end_row = data.dates().index(TUNE[1]) + base.horizons
    trials = []
    prepared = {}
    for k in grid["n_components"]:
        prepared[k] = network.prepare(data, stations, replace(base, n_components=k))
    for lam, alpha, k in itertools.product(grid["forgetting"], grid["ridge"], grid["n_components"]):
        s = replace(base, forgetting=lam, ridge=alpha, n_components=k)
        t0 = time.time()
        res = network.run(prepared[k], s, end_row=end_row)
        sc = score(prepared[k], res, *TUNE)
        trials.append({"settings": {"forgetting": lam, "ridge": alpha, "n_components": k},
                       "objective": objective(sc), "seconds": round(time.time() - t0, 1)})
        log(json.dumps(trials[-1]))
    best = max(trials, key=lambda t: t["objective"])
    manifest = {"frozen_before_holdout": True, "tuning_period": [str(TUNE[0]), str(TUNE[1])],
                "holdout_start": str(HOLDOUT_START), "objective": "mean of TMAX/TMIN CRPS skill and precipitation Brier skill vs climatology, leads 1-3, tuning period only",
                "grid": grid, "trials": trials, "selected": best["settings"],
                "fixed_settings": {k: v for k, v in base.as_dict().items() if k not in best["settings"]},
                "network_file": "config/daily_network.json"}
    write_json(Path(root) / "config/daily_model.json", manifest)
    return manifest


def settings_from_manifest(root):
    manifest = json.loads((Path(root) / "config/daily_model.json").read_text(encoding="utf-8"))
    return replace(network.Settings(), **manifest["selected"]), manifest


def evaluate(root, log=print):
    data, stations = load_inputs(root)
    settings, manifest = settings_from_manifest(root)
    last = data.dates()[-1]
    end = date.fromordinal(last.toordinal() - settings.horizons)
    report = {"model": "adaptive daily network model", "settings": settings.as_dict(),
              "holdout": [str(HOLDOUT_START), str(end)], "tiers": {}}
    variants = {"full": settings, "no_upstream_patterns": replace(settings, use_patterns=False, use_analogs=False),
                ("faster_forgetting_0.998" if settings.forgetting == 1.0 else "no_forgetting_1.0"):
                    replace(settings, forgetting=0.998 if settings.forgetting == 1.0 else 1.0)}
    for name, s in variants.items():
        t0 = time.time()
        prep = network.prepare(data, stations, s)
        res = network.run(prep, s)
        report["tiers"][name] = score(prep, res, HOLDOUT_START, end)
        if name == "full":
            report["per_station"] = per_station(prep, res, HOLDOUT_START, end)
        log(f"{name}: {time.time() - t0:.0f}s")
    report["labels"] = {
        "tier": "retrospective walk-forward holdout (observations as later quality-controlled, not as available live)",
        "status": "experimental",
        "not_compared": "No comparison against professional numerical weather prediction, which is expected to be better at leads 1-5",
    }
    write_json(Path(root) / "evidence/daily_holdout_evaluation.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["tune", "evaluate"])
    args = parser.parse_args()
    if args.command == "tune":
        tune(ROOT)
    else:
        evaluate(ROOT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
