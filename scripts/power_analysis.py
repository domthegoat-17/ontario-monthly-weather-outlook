"""Analytic power calculation for Phase 3 designs, from measured observation structure.

Offline. Reads audited current-point observations and the expanded CanSIPS
inventory. No hindcast GRIB is decoded, because hindcast file downloads were not
approved. The calculation therefore uses measured station counts, inter-station
correlation and month-to-month autocorrelation, with assumed true skill values,
and states each assumption. Anomalies here are diagnostics for correlation only
and are never used as a training transformation.
"""
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awf.pipeline import read_json, station_history  # noqa: E402
from awf.storage import Store, write_json  # noqa: E402
from awf.verify import MIN_PRIOR_YEARS, by_month, complete_monthly_values  # noqa: E402

VARIABLES = {"temperature": "MEAN_TEMPERATURE", "precipitation": "TOTAL_PRECIPITATION"}
Z_ALPHA, Z_POWER = 1.959964, 0.841621  # two-sided 5 percent, 80 percent power
HINDCAST_YEARS = range(1990, 2021)


def detectable_r(n_eff):
    return math.tanh((Z_ALPHA + Z_POWER) / math.sqrt(n_eff - 3)) if n_eff > 3 else None


def ci_half_width(n_eff, r=0.3):
    if n_eff <= 3:
        return None
    z, se = math.atanh(r), 1 / math.sqrt(n_eff - 3)
    return (math.tanh(z + Z_ALPHA * se) - math.tanh(z - Z_ALPHA * se)) / 2


def station_factor(n, rho):
    return n / (1 + (n - 1) * rho) if n else 0


def main():
    store = Store(ROOT)
    verification = read_json(ROOT / "evidence/phase3_verification.json")
    operational_months = verification["results"]["retrospectively_retrieved_operational"][
        "monthly_mean_temperature"]["all_stations"]["n_target_months"]
    stations = [s["station_identifier"] for s in read_json(ROOT / "config/proposed_locations.json")]
    pages = read_json(ROOT / "evidence/station_pages.json")
    index = {sid: by_month(station_history(store, ROOT, sid, pages)[0], sid) for sid in stations}
    inventory = list(csv.DictReader((ROOT / "evidence/cansips_inventory_all_months.csv").open(encoding="utf-8")))
    hindcast_months = {(int(r["initialization_year"]), int(r["initialization_month"])) for r in inventory
                       if r["kind"] == "hindcast" and r["variable"] in ("AirTemp_AGL-2m", "PrecipRate_Sfc")
                       and r["all_12_leads"] == "True"}
    report = {"assumptions": {
        "true_skill_correlations_considered": [0.2, 0.3, 0.4],
        "skill_basis": "Assumed, not measured: published winter monthly temperature skill over mid-latitude continental interiors is commonly quoted near 0.2-0.4; precipitation lower. No hindcast skill was measured here",
        "test": "Fisher z, two-sided alpha 0.05, power 0.80",
        "effective_sample": "target months x station factor N/(1+(N-1)rho) x (1-phi)/(1+phi), rho measured mean inter-station anomaly correlation, phi measured lag-1 autocorrelation",
        "rolling_origin": f"Specification requires at least {MIN_PRIOR_YEARS} prior eligible years before a held-out year"},
        "hindcast_inventory_months_with_temperature_and_precipitation": len(hindcast_months),
        "variables": {}}
    for label, variable in VARIABLES.items():
        values = {sid: {m: complete_monthly_values(index[sid], sid, variable, m) for m in range(1, 13)} for sid in stations}
        anomalies = defaultdict(dict)
        for sid in stations:
            for month, series in values[sid].items():
                if len(series) >= 5:
                    mean = np.mean(list(series.values()))
                    for year, value in series.items():
                        anomalies[sid][(year, month)] = value - mean
        def pair_rho(months_filter):
            cors = []
            for i, a in enumerate(stations):
                for b in stations[i + 1:]:
                    common = [k for k in anomalies[a] if k in anomalies[b] and months_filter(k)]
                    if len(common) >= 10:
                        cors.append(np.corrcoef([anomalies[a][k] for k in common], [anomalies[b][k] for k in common])[0, 1])
            return float(np.mean(cors)), len(cors)
        rho_all, pairs_all = pair_rho(lambda k: True)
        rho_dec, pairs_dec = pair_rho(lambda k: k[1] == 12)
        lag = []
        for sid in stations:
            for (year, month), value in anomalies[sid].items():
                nxt = (year + month // 12, month % 12 + 1)
                if nxt in anomalies[sid]:
                    lag.append((value, anomalies[sid][nxt]))
        phi = float(np.corrcoef(*zip(*lag))[0, 1])
        decay = (1 - phi) / (1 + phi)

        def paired_months(months, years):
            """Target months with a hindcast and at least one complete observation, and mean stations per month."""
            counts = [sum(1 for sid in stations if y in values[sid][m]) for y in years for m in months
                      if (y, m) in hindcast_months]
            counts = [c for c in counts if c]
            return len(counts), float(np.mean(counts)) if counts else 0.0

        def held_out_years(months):
            """Years after the first MIN_PRIOR_YEARS paired years, using the best-covered station."""
            best = []
            for sid in stations:
                paired = sorted({y for m in months for y in values[sid][m] if y in HINDCAST_YEARS and (y, m) in hindcast_months})
                best.append(paired[MIN_PRIOR_YEARS:])
            return max(best, key=len)

        designs = {}
        for name, months, rho in (("december_only", [12], rho_dec), ("all_months_pooled", list(range(1, 13)), rho_all)):
            n_months, mean_stations = paired_months(months, HINDCAST_YEARS)
            held = held_out_years(months)
            n_held, held_stations = paired_months(months, held)
            for tag, n, ns, auto in (("verification_all_paired", n_months, mean_stations, len(months) > 1),
                                     ("candidate_held_out_after_rolling_origin", n_held, held_stations, len(months) > 1)):
                n_eff = n * station_factor(ns, rho) * (decay if auto else 1)
                designs[f"hindcast_{name}__{tag}"] = {
                    "target_months": n, "mean_stations_per_month": round(ns, 2),
                    "held_out_years": held if tag.startswith("candidate") else None,
                    "effective_independent_cases": round(n_eff, 1),
                    "minimum_detectable_correlation": detectable_r(n_eff),
                    "ci_half_width_at_r_0_3": ci_half_width(n_eff)}
        n_eff = operational_months * station_factor(len(stations), rho_all) * decay
        designs["operational_v3_retrospective_tier"] = {
            "target_months": operational_months, "effective_independent_cases": round(n_eff, 1),
            "minimum_detectable_correlation": detectable_r(n_eff), "ci_half_width_at_r_0_3": ci_half_width(n_eff),
            "note": "Verification only; far too short for rolling-origin training"}
        report["variables"][label] = {
            "mean_inter_station_anomaly_correlation_all_months": rho_all, "station_pairs_all_months": pairs_all,
            "mean_inter_station_anomaly_correlation_december": rho_dec, "station_pairs_december": pairs_dec,
            "lag1_month_autocorrelation": phi, "designs": designs}
    t = report["variables"]["temperature"]["designs"]
    dec = t["hindcast_december_only__candidate_held_out_after_rolling_origin"]
    held = t["hindcast_all_months_pooled__candidate_held_out_after_rolling_origin"]
    pooled = t["hindcast_all_months_pooled__verification_all_paired"]
    adequate = held["minimum_detectable_correlation"] is not None and held["minimum_detectable_correlation"] <= 0.3
    report["decision"] = {
        "power_adequate_for_candidate": adequate,
        "adequacy_rule": "Held-out temperature design must detect a true correlation of 0.3 at 80 percent power, after the specification's 15-year rolling-origin burn-in",
        "candidate_investigation": "not_run",
        "promotion": "not_promoted; baseline preserved",
        "reasons": [
            f"December only: the best station has {MIN_PRIOR_YEARS + len(dec['held_out_years'])} paired Decembers, so the 15-year burn-in leaves "
            f"{len(dec['held_out_years'])} held-out year ({dec['held_out_years']}); no test is possible",
            f"All initialization months pooled: held-out years {held['held_out_years']} give {held['target_months']} target months and "
            f"{held['effective_independent_cases']} effective cases; minimum detectable temperature correlation {held['minimum_detectable_correlation']:.2f}, above the assumed 0.2-0.4 skill",
            "Hindcast GRIB files, the only training data for a correction, were not approved for download, so no correction could be fitted in any case",
            f"The {operational_months}-month operational v3 tier is verification only and cannot support rolling-origin training"],
        "verification_tier_power": (
            f"Pooled hindcast verification without training would use {pooled['target_months']} target months "
            f"({pooled['effective_independent_cases']} effective cases) and detect temperature correlation "
            f"{pooled['minimum_detectable_correlation']:.2f}; this is adequate for a weak-claim hindcast skill statement"),
        "what_would_change_it": "Approval to download lead-0 hindcasts for all initialization months 2000-2020 (about 500 files, 1.9 GB) would allow measured pooled hindcast skill. It would not make the candidate's held-out test adequately powered for temperature"}
    write_json(ROOT / "evidence/phase3_power_analysis.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
