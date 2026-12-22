"""Tuning and frozen-holdout test of AWF v2, the correction layer on model forecasts.

Periods (by issue date; a case counts only if its target date is also inside):

- warm-up 2024-02-01 to 2024-03-31: learning only, never scored
- development 2024-04-01 to 2025-03-31: every design and setting choice is made here
- test (holdout) 2025-04-01 onward: scored once, after config/awf_v2.json is frozen

``tune`` refuses to score any case whose target date is in the test period. ``evaluate``
refuses to run unless the manifest is frozen, and records a hash of the manifest it
used. Every forecaster is scored on identical cases: all three models present, every
model's trailing bias available, observation present.

Intervals resample whole calendar months (fewer than five years exist), which
understates uncertainty because months within a season are correlated.
"""

import argparse
import hashlib
import itertools
import json
import math
import sys
import time
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np

from ..sources import model_forecasts
from ..own import evaluate as own_evaluate, network
from ..blend import correction
from ..sources.storage import write_json

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = "config/awf_v2.json"
FIRST_ISSUE = date(2024, 2, 1)
DEV = (date(2024, 4, 1), date(2025, 3, 31))
TEST_START = date(2025, 4, 1)
# Round 1 searched forgetting 0.97-1.0, ridge 3-300, season terms, the statistical AWF
# member and cross terms (120 trials, kept in the manifest). Season terms always helped
# and the member never did, so round 2 fixes those and searches below the round-1 edge.
ROUND1 = {"forgetting": [0.97, 0.98, 0.99, 0.995, 1.0], "ridge": [3.0, 30.0, 300.0],
          "season_terms": [False, True], "awf_member": [False, True], "cross_terms": [False, True]}
GRID = {"forgetting": [0.98, 0.99, 0.995, 0.998, 1.0], "ridge": [0.3, 1.0, 3.0, 10.0, 30.0],
        "season_terms": [True], "awf_member": [False], "cross_terms": [False, True], "recent_bias_term": [False, True]}
SEASONS = {"winter (DJF)": (12, 1, 2), "spring (MAM)": (3, 4, 5), "summer (JJA)": (6, 7, 8), "autumn (SON)": (9, 10, 11)}


def _crps(obs, mu, sigma):
    z = (obs - mu) / sigma
    pdf = np.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)
    cdf = 0.5 * (1 + np.vectorize(math.erf)(z / math.sqrt(2)))
    return sigma * (z * (2 * cdf - 1) + 2 * pdf - 1 / math.sqrt(math.pi))


def load(root, through=None):
    """Observations, climatology, statistical AWF replay and model archive, as arrays."""
    data, stations = own_evaluate.load_inputs(root)
    settings, _ = own_evaluate.settings_from_manifest(root)
    prep = network.prepare(data, stations, settings)
    res = network.run(prep, settings)
    history = model_forecasts.load_history(root, set(prep.targets), through=through)
    return correction.build_inputs(prep, history, res)


def _cases(inp, out, issue_from, issue_to, target_to, L):
    dates = inp.dates
    rows = [i for i in range(out["start"], out["last_issue"] + 1)
            if issue_from <= dates[i] <= issue_to and i + L < len(dates) and dates[i + L] <= target_to]
    rows = np.array(rows, int)
    if len(rows) == 0:
        return rows, None
    ok = (out["n_models"][rows, L] == len(model_forecasts.MODELS)) & out["bc_ready"][rows, L]
    return rows, ok


def _month_boot(err_a, err_b, months, rng, n=2000):
    um = np.unique(months)
    if len(um) < 3:
        return None
    groups = [np.where(months == u)[0] for u in um]
    sa = np.array([err_a[g].sum() for g in groups]); sb = np.array([err_b[g].sum() for g in groups])
    cnt = np.array([len(g) for g in groups])
    idx = rng.integers(0, len(um), (n, len(um)))
    diff = (sa[idx].sum(1) - sb[idx].sum(1)) / cnt[idx].sum(1)
    skill = 1 - sa[idx].sum(1) / sb[idx].sum(1)
    return ([float(np.percentile(diff, 2.5)), float(np.percentile(diff, 97.5))],
            [float(np.percentile(skill, 2.5)), float(np.percentile(skill, 97.5))])


def score(inp, out, issue_from, issue_to, target_to, seed=0, detail=False):
    rng = np.random.default_rng(seed)
    dates = inp.dates
    report = {"issue_period": [str(issue_from), str(issue_to)], "target_to": str(target_to), "TMAX": [], "TMIN": [],
              "PRECIP_OCCURRENCE": [], "PRECIP_AMOUNT": []}
    for L in range(correction.LEADS):
        rows, okc = _cases(inp, out, issue_from, issue_to, target_to, L)
        if okc is None:
            continue
        t = rows + L
        for v, name in ((0, "TMAX"), (1, "TMIN")):
            obs = inp.obs[t, :, v]
            fc = out["fc"][rows, L, :, v]
            ok = okc & np.isfinite(obs) & np.isfinite(fc)
            if ok.sum() == 0:
                continue
            o = obs[ok]
            f = fc[ok]; sd = out["sd"][rows, L, :, v][ok]
            clim = out["clim"][rows, L, :, v][ok]
            bcc = out["bc_mean"][rows, L, :, v][ok]; rawm = out["raw_mean"][rows, L, :, v][ok]
            months = np.repeat(np.array([dates[i].year * 12 + dates[i].month for i in rows])[:, None], ok.shape[1], 1)[ok]
            e, eb, er, ec = np.abs(f - o), np.abs(bcc - o), np.abs(rawm - o), np.abs(clim - o)
            item = {"lead_days": L, "n": int(ok.sum()), "awf_v2_mae": float(e.mean()), "awf_v2_bias": float((f - o).mean()),
                    "bias_corrected_consensus_mae": float(eb.mean()), "raw_consensus_mae": float(er.mean()),
                    "climatology_mae": float(ec.mean()),
                    "skill_vs_bias_corrected_consensus": float(1 - e.sum() / eb.sum()),
                    "skill_vs_climatology": float(1 - e.sum() / ec.sum()),
                    "awf_v2_closer_than_consensus_fraction": float((e < eb).mean()),
                    "awf_v2_crps": float(_crps(o, f, sd).mean()),
                    "interval80_coverage": float((np.abs(o - f) <= 1.2816 * sd).mean())}
            for m, model in enumerate(model_forecasts.MODELS):
                item[f"{model}_raw_mae"] = float(np.abs(out["raw_model"][rows, L, :, m, v][ok] - o).mean())
                item[f"{model}_bias_corrected_mae"] = float(np.abs(out["bc_model"][rows, L, :, m, v][ok] - o).mean())
            if inp.v1 is not None and 1 <= L <= inp.v1.shape[1]:
                v1 = inp.v1[rows, L - 1, :, v][ok]
                okv = np.isfinite(v1)
                item["awf_v1_statistical_mae_same_lead_from_issue_day"] = float(np.abs(v1[okv] - o[okv]).mean()) if okv.any() else None
            boot = _month_boot(e, eb, months, rng)
            if boot:
                item["mae_minus_consensus_ci95"], item["skill_vs_consensus_ci95"] = boot
            boot = _month_boot(e, ec, months, rng)
            if boot:
                item["skill_vs_climatology_ci95"] = boot[1]
            if detail:
                seas = {}
                mon = np.repeat(np.array([dates[i + L].month for i in rows])[:, None], ok.shape[1], 1)[ok]
                for sname, ms in SEASONS.items():
                    sel = np.isin(mon, ms)
                    if sel.sum():
                        seas[sname] = {"n": int(sel.sum()), "awf_v2_mae": round(float(e[sel].mean()), 3),
                                       "bias_corrected_consensus_mae": round(float(eb[sel].mean()), 3)}
                item["by_season"] = seas
                st = {}
                jj = np.repeat(np.arange(ok.shape[1])[None], len(rows), 0)[ok]
                for j, sid in enumerate(inp.stations):
                    sel = jj == j
                    if sel.sum():
                        st[sid] = {"n": int(sel.sum()), "awf_v2_mae": round(float(e[sel].mean()), 3),
                                   "bias_corrected_consensus_mae": round(float(eb[sel].mean()), 3)}
                item["by_station"] = st
                big = np.abs(o - clim) >= 2 * np.std(o - clim)
                item["unusual_days_(|obs-clim|>=2sd)"] = {"n": int(big.sum()), "awf_v2_mae": float(e[big].mean()),
                                                          "bias_corrected_consensus_mae": float(eb[big].mean())}
            report[name].append(item)
        obs = inp.obs[t, :, 2]
        p = out["pop"][rows, L]; pm = out["pop_models"][rows, L]; pc = out["pop_clim"][rows, L]
        ok = okc & np.isfinite(obs) & np.isfinite(p) & np.isfinite(pm) & np.isfinite(pc)
        if ok.sum():
            yb = (obs[ok] >= correction.POP_MM).astype(float)
            br = lambda q: float(((q - yb) ** 2).mean())
            bv, bm, bc = br(p[ok]), br(pm[ok]), br(pc[ok])
            item = {"lead_days": L, "n": int(ok.sum()), "awf_v2_brier": bv, "model_fraction_brier": bm, "climatology_brier": bc,
                    "awf_v2_brier_skill_vs_climatology": 1 - bv / bc, "model_fraction_brier_skill_vs_climatology": 1 - bm / bc,
                    "awf_v2_brier_skill_vs_model_fraction": 1 - bv / bm}
            if inp.v1_pop is not None and 1 <= L <= inp.v1_pop.shape[1]:
                q = inp.v1_pop[rows, L - 1][ok]
                okv = np.isfinite(q)
                if okv.any():
                    item["awf_v1_brier_same_cases_subset"] = float(((q[okv] - yb[okv]) ** 2).mean())
            rel = []
            for lo in np.arange(0, 1, 0.2):
                sel = (p[ok] >= lo) & (p[ok] < lo + 0.2 if lo < 0.8 else p[ok] <= 1)
                if sel.sum():
                    rel.append({"bin": [round(float(lo), 1), round(float(lo + 0.2), 1)], "n": int(sel.sum()),
                                "mean_forecast": float(p[ok][sel].mean()), "observed_frequency": float(yb[sel].mean())})
            item["reliability"] = rel
            report["PRECIP_OCCURRENCE"].append(item)
        a = out["amount"][rows, L]; am = out["amount_models"][rows, L]
        ok = okc & np.isfinite(obs) & np.isfinite(a) & np.isfinite(am)
        if ok.sum():
            report["PRECIP_AMOUNT"].append({"lead_days": L, "n": int(ok.sum()),
                                            "awf_v2_mae_mm": float(np.abs(a[ok] - obs[ok]).mean()),
                                            "model_mean_mae_mm": float(np.abs(am[ok] - obs[ok]).mean())})
    return report


def objective(sc):
    """Mean over leads 0-6 of TMAX and TMIN MAE skill vs bias-corrected consensus, and
    precipitation Brier skill vs climatology, averaged with equal weight."""
    t = [r["skill_vs_bias_corrected_consensus"] for name in ("TMAX", "TMIN") for r in sc[name] if r["lead_days"] <= 6]
    p = [r["awf_v2_brier_skill_vs_climatology"] for r in sc["PRECIP_OCCURRENCE"] if r["lead_days"] <= 6]
    return float((np.mean(t) * 2 + np.mean(p)) / 3)


def _rows(inp):
    return inp.dates.index(FIRST_ISSUE)


def tune(root, log=print):
    previous = Path(root) / MANIFEST
    round1 = json.loads(previous.read_text(encoding="utf-8")).get("round1_trials") if previous.exists() else None
    if round1 is None and previous.exists():
        round1 = json.loads(previous.read_text(encoding="utf-8"))["trials"]
    inp = load(root)
    start = _rows(inp)
    last = inp.dates.index(DEV[1])
    trials = []
    for combo in itertools.product(*GRID.values()):
        chosen = dict(zip(GRID, combo))
        s = replace(correction.Settings(), **chosen)
        t0 = time.time()
        out = correction.run(inp, s, start, last)
        sc = score(inp, out, DEV[0], DEV[1], DEV[1])
        assert date.fromisoformat(sc["target_to"]) < TEST_START, "tuning touched the test period"
        trials.append({"settings": chosen,
                       "objective": objective(sc), "seconds": round(time.time() - t0, 1),
                       "tmax_lead1_mae": sc["TMAX"][1]["awf_v2_mae"],
                       "tmax_lead1_consensus_mae": sc["TMAX"][1]["bias_corrected_consensus_mae"]})
        log(json.dumps(trials[-1]))
    best = max(trials, key=lambda r: r["objective"])
    s = replace(correction.Settings(), **best["settings"])
    out = correction.run(inp, s, start, last)
    manifest = {"model": "AWF v2 adaptive correction layer on GEM, ECMWF and GFS", "frozen": True,
                "frozen_on": str(date.today()), "first_issue": str(FIRST_ISSUE), "warm_up_end": str(date(2024, 3, 31)),
                "development_period": [str(DEV[0]), str(DEV[1])], "test_start": str(TEST_START),
                "objective": objective.__doc__.replace("\n", " ").replace("    ", " "),
                "round1_grid": ROUND1, "round1_trials": round1,
                "grid": GRID, "trials": trials, "selected": best["settings"],
                "fixed_settings": {k: v for k, v in s.as_dict().items() if k not in best["settings"]},
                "development_scores": score(inp, out, DEV[0], DEV[1], DEV[1])}
    write_json(Path(root) / MANIFEST, manifest)
    return manifest


def settings_from_manifest(root):
    path = Path(root) / MANIFEST
    manifest = json.loads(path.read_text(encoding="utf-8"))
    return replace(correction.Settings(), **manifest["selected"], **manifest["fixed_settings"]), manifest, \
        hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def evaluate(root, log=print):
    settings, manifest, digest = settings_from_manifest(root)
    if not manifest.get("frozen"):
        raise SystemExit("The manifest is not frozen; run tune first.")
    inp = load(root)
    start = _rows(inp)
    # Last target with an observation and a complete model archive.
    have = [i for i in range(len(inp.dates)) if np.isfinite(inp.obs[i, :, 0]).any() and np.isfinite(inp.nwp[model_forecasts.MAX_PREVIOUS_DAY, :, i]).any()]
    end = inp.dates[have[-1]]
    out = correction.run(inp, settings, start, have[-1])
    report = {"model": manifest["model"], "manifest": MANIFEST, "manifest_sha256_16": digest,
              "settings": settings.as_dict(), "test_period": [str(TEST_START), str(end)],
              "status": "experimental, retrospective, scored once on a period never used for any choice",
              "test": score(inp, out, TEST_START, end, end, detail=True)}
    ab = {}
    for name, s in {"no_adaptation_(forgetting_1.0)": replace(settings, forgetting=1.0),
                    "fast_adaptation_(forgetting_0.97)": replace(settings, forgetting=0.97),
                    "without_statistical_awf_member": replace(settings, awf_member=False),
                    "with_statistical_awf_member": replace(settings, awf_member=True)}.items():
        if s == settings:
            continue
        o = correction.run(inp, s, start, have[-1])
        sc = score(inp, o, TEST_START, end, end)
        ab[name] = {"tmax_mae_by_lead": [round(r["awf_v2_mae"], 3) for r in sc["TMAX"]],
                    "tmin_mae_by_lead": [round(r["awf_v2_mae"], 3) for r in sc["TMIN"]],
                    "pop_brier_skill_by_lead": [round(r["awf_v2_brier_skill_vs_climatology"], 3) for r in sc["PRECIP_OCCURRENCE"]]}
        log(name)
    report["diagnostic_ablations_not_used_for_selection"] = ab
    report["notes"] = [
        "Lead 0 is the issue day itself; lead L is issue day + L. Model inputs for lead L are previous_day(L+1) values, older than live inputs, so live accuracy should be at least this good if the models behave as in the archive.",
        "Lead 7 reuses previous_day7 inputs (the archive keeps no older run), so it is not a separate test of the live day-7 forecast.",
        "Observations used for learning lag the issue day by obs_lag days, as ECCC daily values do live.",
        "Retrospective scores use ECCC values as later published, not as first available.",
        "The test period overlaps the earlier raw-model comparison (evidence/nwp_comparison.json), which motivated building a correction layer; no AWF v2 setting was chosen on test data.",
        "Intervals resample calendar months, which understates uncertainty.",
    ]
    report["sources"] = {"models": "Open-Meteo Previous Runs API (GEM, ECMWF IFS 0.25, GFS), CC BY 4.0",
                         "observations": "Environment and Climate Change Canada daily climate data"}
    write_json(Path(root) / "evidence/awf_v2_holdout_test.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["tune", "evaluate"])
    args = parser.parse_args()
    (tune if args.command == "tune" else evaluate)(ROOT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
