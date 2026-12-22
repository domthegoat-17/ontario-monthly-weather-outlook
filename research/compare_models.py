"""Compare AWF's walk-forward forecasts with archived professional model forecasts.

Inputs: the frozen AWF model replayed causally over all observations, and the archived
GEM, ECMWF and GFS forecasts fetched by scripts/fetch_nwp_archive.py. Every score uses
the same station, target date and lead for every forecaster, verified against the same
ECCC observation.

Fairness notes, recorded in the output:
- Model daily values are max/min/sum of hourly values over 06 UTC to 06 UTC, the ECCC
  climate day. Hourly sampling and grid cells smooth extremes, so raw model values carry
  a bias. A "corrected" version removes each model's trailing 30-day mean error at that
  station and lead, using only errors already observable at issue time. Commercial
  services apply post-processing at least this good.
- AWF lead L uses observations through the day before the target day, so it is issued
  after the model run whose value is labelled "previous day L". This favours AWF.

Writes evidence/nwp_comparison.json.
"""

import json
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awf.sources import observations  # noqa: E402
from awf.own import evaluate as own_evaluate, network  # noqa: E402
from awf.sources.storage import write_json  # noqa: E402

RAW = ROOT / "data/raw/nwp_comparison"
H = 7
MODELS = ("gem_seamless", "ecmwf_ifs025", "gfs_seamless")
BIAS_WINDOW = 30


def load_nwp(targets):
    """Return {(model, station): {lead: {date: (tmax, tmin, prcp)}}} for complete climate days."""
    out = defaultdict(lambda: defaultdict(dict))
    for path in sorted(RAW.glob("*.json")):
        p = json.loads(path.read_text(encoding="utf-8"))
        sid = p["station_identifier"]
        if sid not in targets:
            continue
        hr = p["response"]["hourly"]
        times = [datetime.fromisoformat(t) for t in hr["time"]]
        requested = p["url"].split("models=")[1].split("&")[0].split(",")
        for model in requested:
            # A single-model response has no model suffix on its keys.
            suffix = f"_{model}" if len(requested) > 1 else ""
            for k in range(1, H + 1):
                tk, pk = f"temperature_2m_previous_day{k}{suffix}", f"precipitation_previous_day{k}{suffix}"
                if tk not in hr:
                    continue
                buckets = defaultdict(lambda: ([], []))
                for t, tv, pv in zip(times, hr[tk], hr[pk]):
                    day = (t - timedelta(hours=6)).date()       # climate day ending 06 UTC
                    buckets[day][0].append(tv); buckets[day][1].append(pv)
                for day, (tv, pv) in buckets.items():
                    # GFS precipitation is absent before 2024; temperature is scored on its own.
                    if len(tv) == 24 and all(v is not None for v in tv):
                        pr = sum(pv) if all(v is not None for v in pv) else float("nan")
                        out[(model, sid)][k][day] = (max(tv), min(tv), pr)
    return out


def awf_replay():
    data, stations = own_evaluate.load_inputs(ROOT)
    settings, _ = own_evaluate.settings_from_manifest(ROOT)
    prep = network.prepare(data, stations, settings)
    res = network.run(prep, settings)
    return prep, res


def main():
    prep, res = awf_replay()
    dates = prep.dates
    di = {d: i for i, d in enumerate(dates)}
    J = prep.target_index
    targets = prep.targets
    nwp = load_nwp(set(targets))
    PR = observations.VARS.index("PRCP")

    # Flat table of every AWF forecast with its verifying observation.
    rec = []   # (station j, target date, lead, obs tmax, obs tmin, obs prcp, awf tmax, awf tmin, awf pop, clim tmax, clim tmin, clim pop, sd tmax)
    start = res["start_row"]
    for h in range(H):
        for i in range(start, res["n_rows"]):
            tau = i + h + 1
            if tau >= len(dates):
                continue
            mu = res["target_mu"][h][i]; sd = res["target_sd"][h][i]
            fc = mu[:, :2] + res["blend"][i, h, :, :2] * sd[:, :2]
            for j in range(len(J)):
                rec.append((j, dates[tau], h + 1, prep.raw[tau, J[j], 0], prep.raw[tau, J[j], 1], prep.raw[tau, J[j], PR],
                            fc[j, 0], fc[j, 1], res["pop"][i, h, j], mu[j, 0], mu[j, 1], res["target_pop_clim"][h][i][j],
                            sd[j, 0]))
    cols = ["j", "date", "lead", "otx", "otn", "opr", "atx", "atn", "apop", "ctx", "ctn", "cpop", "sdtx"]
    T = {c: np.array([r[k] for r in rec]) for k, c in enumerate(cols)}
    year = np.array([d.year for d in T["date"]])
    report = {"generated": str(date.today()), "status": "experimental, retrospective",
              "awf_settings": json.loads((ROOT / "config/daily_model.json").read_text())["selected"]}

    # 1. Learning curve: does AWF get better with more years of data?
    lc = {}
    for lead in (1, 2, 3, 5, 7):
        rows = []
        for y in range(2003, 2027):
            m = (T["lead"] == lead) & (year == y) & np.isfinite(T["otx"]) & np.isfinite(T["atx"])
            if m.sum() < 1000:
                continue
            e = np.abs(T["atx"][m] - T["otx"][m]); c = np.abs(T["ctx"][m] - T["otx"][m])
            rows.append({"year": y, "n": int(m.sum()), "mae": round(float(e.mean()), 3),
                         "skill_vs_climatology": round(float(1 - e.sum() / c.sum()), 4)})
        ys = np.array([r["year"] for r in rows]); sk = np.array([r["skill_vs_climatology"] for r in rows])
        slope, icpt = np.polyfit(ys, sk, 1)
        # Year-resampled slope interval.
        rng = np.random.default_rng(0); bs = []
        for _ in range(2000):
            idx = rng.integers(0, len(ys), len(ys))
            if len(np.unique(ys[idx])) > 2:
                bs.append(np.polyfit(ys[idx], sk[idx], 1)[0])
        lc[f"lead{lead}"] = {"by_year": rows, "skill_trend_per_decade": round(float(slope * 10), 4),
                             "trend_ci95_per_decade": [round(float(np.percentile(bs, 2.5) * 10), 4),
                                                       round(float(np.percentile(bs, 97.5) * 10), 4)]}
    report["awf_learning_curve_tmax"] = lc

    # 2. Head to head on identical cases.
    key = {(int(T["j"][k]), T["date"][k], int(T["lead"][k])): k for k in range(len(rec))}
    paired = {}
    for model in MODELS:
        for j, sid in enumerate(targets):
            series = nwp.get((model, sid), {})
            for lead, days in series.items():
                # Causal bias correction: mean error over the previous BIAS_WINDOW verified days
                # whose observation was known by the issue date (target - lead).
                errs = []
                for d in sorted(days):
                    k = key.get((j, d, lead))
                    if k is None:
                        continue
                    tx, tn, pr = days[d]
                    issue = d - timedelta(days=lead)
                    past = [e for e in errs if e[0] <= issue][-BIAS_WINDOW:]
                    btx = np.mean([e[1] for e in past]) if len(past) >= 10 else 0.0
                    btn = np.mean([e[2] for e in past]) if len(past) >= 10 else 0.0
                    paired[(model, k)] = (tx, tn, pr, tx - btx, tn - btn, len(past) >= 10)
                    if np.isfinite(T["otx"][k]) and np.isfinite(T["otn"][k]):
                        errs.append((d, tx - T["otx"][k], tn - T["otn"][k]))

    def common_rows(lead, models=MODELS, first=None):
        ks = []
        for k in np.where(T["lead"] == lead)[0]:
            if not (np.isfinite(T["otx"][k]) and np.isfinite(T["atx"][k])):
                continue
            if first and T["date"][k] < first:
                continue
            if all((m, k) in paired and paired[(m, k)][5] for m in models):
                ks.append(k)
        return np.array(ks, dtype=int)

    def table(models, first):
        out = []
        for lead in range(1, H + 1):
            ks = common_rows(lead, models, first)
            if len(ks) == 0:
                continue
            obs = T["otx"][ks]
            awf = T["atx"][ks]; clim = T["ctx"][ks]
            row = {"lead_days": lead, "n": int(len(ks)), "years": sorted({d.year for d in T["date"][ks]}),
                   "awf_mae": float(np.abs(awf - obs).mean()), "climatology_mae": float(np.abs(clim - obs).mean())}
            cons = []
            for m in models:
                raw = np.array([paired[(m, k)][0] for k in ks]); cor = np.array([paired[(m, k)][3] for k in ks])
                cons.append(cor)
                row[f"{m}_raw_mae"] = float(np.abs(raw - obs).mean())
                row[f"{m}_raw_bias"] = float((raw - obs).mean())
                row[f"{m}_corrected_mae"] = float(np.abs(cor - obs).mean())
            con = np.mean(cons, 0)
            row["consensus_corrected_mae"] = float(np.abs(con - obs).mean())
            ref = con if len(models) > 1 else cons[0]
            ea, er = np.abs(awf - obs), np.abs(ref - obs)
            row["awf_closer_fraction"] = float((ea < er).mean())
            row["awf_closer_by_2C_or_more_fraction"] = float((ea + 2 <= er).mean())
            row["reference_closer_by_2C_or_more_fraction"] = float((er + 2 <= ea).mean())
            # Year-resampled interval of AWF MAE minus reference MAE (positive = AWF worse).
            yrs = np.array([d.year for d in T["date"][ks]]); months = np.array([d.year * 12 + d.month for d in T["date"][ks]])
            rng = np.random.default_rng(1); um = np.unique(months); diffs = []
            for _ in range(2000):   # month blocks: fewer than 5 whole years exist
                pick = rng.choice(um, len(um))
                sel = np.concatenate([np.where(months == u)[0] for u in pick])
                diffs.append(ea[sel].mean() - er[sel].mean())
            row["awf_minus_reference_mae"] = float(ea.mean() - er.mean())
            row["awf_minus_reference_mae_ci95_month_blocks"] = [float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))]
            out.append(row)
        return out

    report["head_to_head_tmax_three_models_2024_2026"] = {
        "reference": "mean of bias-corrected GEM, ECMWF and GFS (a stand-in for a commercial blended forecast)",
        "leads": table(MODELS, None)}
    report["head_to_head_tmax_gfs_2021_2026"] = {
        "reference": "bias-corrected GFS alone (longest archive)", "leads": table(("gfs_seamless",), None)}

    # 3. Is the gap to GFS shrinking as AWF accumulates data? Gap by year.
    gap = {}
    for lead in (1, 3, 5, 7):
        ks = common_rows(lead, ("gfs_seamless",))
        yrs = np.array([d.year for d in T["date"][ks]])
        ea = np.abs(T["atx"][ks] - T["otx"][ks]); eg = np.abs(np.array([paired[("gfs_seamless", k)][3] for k in ks]) - T["otx"][ks])
        gap[f"lead{lead}"] = [{"year": int(y), "n": int((yrs == y).sum()), "awf_mae": round(float(ea[yrs == y].mean()), 3),
                               "gfs_corrected_mae": round(float(eg[yrs == y].mean()), 3),
                               "awf_closer_fraction": round(float((ea[yrs == y] < eg[yrs == y]).mean()), 3)}
                              for y in np.unique(yrs)]
    report["gap_to_gfs_by_year_tmax"] = gap

    # 4. Equivalent lead: how many days ahead the consensus matches AWF's day-1 accuracy.
    h2h = report["head_to_head_tmax_three_models_2024_2026"]["leads"]
    awf1 = h2h[0]["awf_mae"]
    report["equivalent_lead"] = {"awf_day1_mae": awf1,
                                 "consensus_mae_by_lead": {r["lead_days"]: round(r["consensus_corrected_mae"], 3) for r in h2h},
                                 "last_consensus_lead_at_least_as_accurate_as_awf_day1":
                                     max([r["lead_days"] for r in h2h if r["consensus_corrected_mae"] <= awf1], default=None)}

    # 5. Scenarios (2024-2026, three-model cases), lead 1, 3 and 5.
    scen = {}
    prev = {(int(T["j"][k]), T["date"][k]): T["otx"][k] for k in np.where(T["lead"] == 1)[0]}
    for lead in (1, 3, 5):
        ks = common_rows(lead)
        obs = T["otx"][ks]; awf = T["atx"][ks]; clim = T["ctx"][ks]; sd = T["sdtx"][ks]
        con = np.mean([[paired[(m, k)][3] for k in ks] for m in MODELS], 0)
        yday = np.array([prev.get((int(T["j"][k]), T["date"][k] - timedelta(days=1)), np.nan) for k in ks])
        cases = {
            "all days": np.ones(len(ks), bool),
            "big day-to-day swing (|change| >= 8 C)": np.abs(obs - yday) >= 8,
            "extreme warm (obs > clim + 2 sd)": obs > clim + 2 * sd,
            "extreme cold (obs < clim - 2 sd)": obs < clim - 2 * sd,
            "near-normal days (|obs - clim| < 0.5 sd)": np.abs(obs - clim) < 0.5 * sd,
        }
        scen[f"lead{lead}"] = {}
        for name, m in cases.items():
            if m.sum() < 20:
                continue
            ea, ec = np.abs(awf[m] - obs[m]), np.abs(con[m] - obs[m])
            scen[f"lead{lead}"][name] = {"n": int(m.sum()), "awf_mae": round(float(ea.mean()), 2),
                                         "consensus_mae": round(float(ec.mean()), 2),
                                         "climatology_mae": round(float(np.abs(clim[m] - obs[m]).mean()), 2),
                                         "awf_closer_fraction": round(float((ea < ec).mean()), 3)}
    report["scenarios_tmax"] = scen

    # 6. Precipitation >= 1 mm: Brier score. Model probability = fraction of the three models >= 1 mm.
    pp = []
    for lead in range(1, H + 1):
        ks = np.array([k for k in common_rows(lead) if np.isfinite(T["opr"][k]) and np.isfinite(T["apop"][k]) and np.isfinite(T["cpop"][k]) and all(np.isfinite(paired[(m, k)][2]) for m in MODELS)], int)
        if len(ks) == 0:
            continue
        yb = (T["opr"][ks] >= 1.0).astype(float)
        frac = np.mean([[paired[(m, k)][2] >= 1.0 for k in ks] for m in MODELS], 0)
        b = lambda p: float(((p - yb) ** 2).mean())
        bc = b(T["cpop"][ks])
        pp.append({"lead_days": lead, "n": int(len(ks)), "awf_brier": b(T["apop"][ks]), "model_fraction_brier": b(frac),
                   "climatology_brier": bc, "awf_brier_skill": 1 - b(T["apop"][ks]) / bc,
                   "model_fraction_brier_skill": 1 - b(frac) / bc,
                   **{f"{m}_hit_rate": float(np.mean([(paired[(m, k)][2] >= 1.0) == (T['opr'][k] >= 1.0) for k in ks])) for m in MODELS}})
    report["precipitation_occurrence"] = pp

    report["fairness_notes"] = [
        "The Weather Network's issued forecasts are not publicly archived; GEM, ECMWF and GFS are the raw models such services build on.",
        "Model daily values come from hourly output over the 06-06 UTC climate day; a causal trailing 30-day bias correction is applied.",
        "AWF lead L is issued after the model run labelled previous_day L, which favours AWF.",
        "Fewer than five whole years of three-model archive exist, so intervals resample months, which understates uncertainty.",
        "Only the 11 tuned targets are compared.",
    ]
    report["sources"] = {"nwp": "Open-Meteo Previous Runs API, CC BY 4.0", "observations": "ECCC daily climate data as archived by AWF"}
    write_json(ROOT / "evidence/nwp_comparison.json", report)
    print(json.dumps({"learning_curve": {k: [v["skill_trend_per_decade"], v["trend_ci95_per_decade"]] for k, v in lc.items()},
                      "h2h": [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items() if k != "years"} for r in h2h],
                      "equivalent": report["equivalent_lead"], "scenarios": scen, "precip": pp,
                      "gap": gap}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
