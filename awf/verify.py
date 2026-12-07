"""Verification of the official raw CanSIPS ensemble against station observations.

This module is evaluation only. The production pipeline never imports it.

Three tiers are scored and never pooled:

* hindcast_skill: retrospective reforecasts. Never operational skill, because
  hindcasts were not available at the historical date.
* retrospectively_retrieved_operational: genuine operational runs read later
  from the official archive. Real forecasts, but the project did not observe
  them at issue time and publication time is unknown.
* prospective_operational: runs this project archived before the end of the
  target month. Only this tier may be called measured operational performance.

The skill baseline is a rolling climatology built only from complete months in
years strictly before the target year, with at least 15 such years. It is a skill
baseline, not a published normal, and it never reads a display reference period.
"""

import argparse
import json
import math
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

from .cansips import decode_ensemble
from .observations import monthly_summary
from .pipeline import read_json, station_history
from .storage import Store, write_json

ROOT = Path(__file__).resolve().parents[1]
TIERS = ("hindcast_skill", "retrospectively_retrieved_operational", "prospective_operational")
OBSERVED = {"monthly_mean_temperature": "MEAN_TEMPERATURE", "monthly_total_precipitation": "TOTAL_PRECIPITATION"}
MIN_PRIOR_YEARS = 15
MIN_INTERVAL_YEARS = 5
RESAMPLES = 2000
SEED = 20261207


def prior_climatology(values_by_year, target_year, min_years=MIN_PRIOR_YEARS):
    """Skill-baseline sample from complete months strictly before target_year.

    values_by_year maps year to a complete monthly value for one station and
    calendar month. Later years, including any display reference period that
    ends after target_year, cannot influence the result.
    """
    prior = sorted(value for year, value in values_by_year.items() if year < target_year and value is not None)
    if len(prior) < min_years:
        return None
    return prior


def ensemble_crps(members, observation):
    """Empirical CRPS of an ensemble: E|X - y| - 0.5 E|X - X'|."""
    x = np.asarray(members, dtype=float)
    if not x.size or not np.isfinite(x).all() or not math.isfinite(observation):
        raise ValueError("CRPS requires finite members and observation")
    return float(np.mean(np.abs(x - observation)) - 0.5 * np.mean(np.abs(x[:, None] - x[None, :])))


def by_month(records, station):
    """Index one station's records by (year, month)."""
    index = defaultdict(list)
    for record in records:
        if str(record["station_identifier"]) == station:
            index[int(record["local_date"][:4]), int(record["local_date"][5:7])].append(record)
    return index


def complete_monthly_values(index, station, variable, month):
    """Complete calendar-month observed values by year for one station and month."""
    values = {}
    for year in sorted(y for y, m in index if m == month):
        item = monthly_summary(index[year, month], station, year, month)["variables"][variable]
        if item["complete_calendar_month"]:
            values[year] = item["value"]
    return values


def build_cases(products, records_by_station, tier):
    """Pair each decoded station forecast with its complete observed month and prior climatology."""
    cases, cache, indexes = [], {}, {}
    for product in products:
        start = datetime.fromisoformat(product["valid_start"])
        observed_name = OBSERVED[product["variable"]]
        for point in product["stations"]:
            sid = point["station_identifier"]
            key = sid, observed_name, start.month
            if key not in cache:
                if sid not in indexes:
                    indexes[sid] = by_month(records_by_station[sid], sid)
                cache[key] = complete_monthly_values(indexes[sid], sid, observed_name, start.month)
            history = cache[key]
            observation = history.get(start.year)
            if observation is None:
                continue
            members = [m["value"] for m in point["members"]]
            baseline = prior_climatology(history, start.year)
            cases.append({
                "tier": tier, "variable": product["variable"], "station_identifier": sid,
                "target_month": start.strftime("%Y-%m"), "target_year": start.year,
                "lead_months": product["lead_months"], "initialization_time": product["initialization_time"],
                "observation": observation, "forecast_mean": float(np.mean(members)),
                "forecast_crps": ensemble_crps(members, observation),
                "climatology_mean": float(np.mean(baseline)) if baseline else None,
                "climatology_crps": ensemble_crps(baseline, observation) if baseline else None,
                "climatology_years": len(baseline) if baseline else 0,
                "source_sha256": product["source"]["sha256"]})
    return cases


def _statistics(cases):
    """Forecast scores over all cases; skill only on cases that also have a baseline."""
    f_err = np.array([c["forecast_mean"] - c["observation"] for c in cases])
    out = {"mae": float(np.mean(np.abs(f_err))), "bias": float(np.mean(f_err)),
           "crps": float(np.mean([c["forecast_crps"] for c in cases]))}
    paired = [c for c in cases if c["climatology_mean"] is not None]
    if paired:
        f_mae = np.mean([abs(c["forecast_mean"] - c["observation"]) for c in paired])
        c_mae = np.mean([abs(c["climatology_mean"] - c["observation"]) for c in paired])
        f_crps = np.mean([c["forecast_crps"] for c in paired])
        c_crps = np.mean([c["climatology_crps"] for c in paired])
        out.update(paired_forecast_mae=float(f_mae), paired_climatology_mae=float(c_mae),
                   paired_forecast_crps=float(f_crps), paired_climatology_crps=float(c_crps),
                   mae_skill_vs_climatology=float(1 - f_mae / c_mae) if c_mae > 0 else None,
                   crps_skill_vs_climatology=float(1 - f_crps / c_crps) if c_crps > 0 else None)
    return out


def _interval(cases, cluster_key, rng):
    """Percentile interval from resampling whole clusters, keeping every station in a cluster together."""
    clusters = defaultdict(list)
    for case in cases:
        clusters[case[cluster_key]].append(case)
    keys = sorted(clusters)
    draws = defaultdict(list)
    for _ in range(RESAMPLES):
        sample = [case for k in rng.choice(len(keys), size=len(keys), replace=True) for case in clusters[keys[k]]]
        for name, value in _statistics(sample).items():
            if value is not None:
                draws[name].append(value)
    return {name: [float(np.quantile(v, .025)), float(np.quantile(v, .975))] for name, v in draws.items()}


def score(cases):
    """Scores with sample counts and whole-year intervals; never mixes tiers."""
    if len({c["tier"] for c in cases}) > 1:
        raise ValueError("Verification tiers must never be pooled")
    if not cases:
        return {"n_cases": 0, "status": "no_scorable_cases"}
    years = sorted({c["target_year"] for c in cases})
    result = {"n_cases": len(cases), "n_target_months": len({c["target_month"] for c in cases}),
              "n_years": len(years), "years": years, "n_stations": len({c["station_identifier"] for c in cases}),
              "n_cases_with_climatology_baseline": sum(c["climatology_mean"] is not None for c in cases),
              "scores": _statistics(cases)}
    rng = np.random.default_rng(SEED)
    if len(years) >= MIN_INTERVAL_YEARS:
        result["year_resampled_interval_95"] = _interval(cases, "target_year", rng)
    else:
        result["year_resampled_interval_95"] = None
        result["interval_unavailable_reason"] = (
            f"{len(years)} independent year(s); at least {MIN_INTERVAL_YEARS} are required for a whole-year resampled interval")
        if result["n_target_months"] >= 2:
            result["target_month_resampled_interval_95_diagnostic"] = _interval(cases, "target_month", rng)
            result["diagnostic_note"] = ("Resamples whole target months. Months within one year are not independent "
                                         "(shared seasonal and interannual state), so this interval is too narrow "
                                         "and is not the specification's whole-year interval")
    return result


def summarize(cases):
    """Per tier and variable overall, and per station, never pooling tiers."""
    report = {}
    for tier in TIERS:
        tier_cases = [c for c in cases if c["tier"] == tier]
        block = {}
        for variable in OBSERVED:
            selected = [c for c in tier_cases if c["variable"] == variable]
            block[variable] = {"all_stations": score(selected), "by_station": {
                sid: score([c for c in selected if c["station_identifier"] == sid])
                for sid in sorted({c["station_identifier"] for c in selected})}}
        report[tier] = block
    return report


def _station_list(root):
    metadata = {s["climate_identifier"]: s for s in read_json(root / "evidence/station_metadata.json")}
    selected = read_json(root / "config/proposed_locations.json")
    return [dict(s, latitude=metadata[s["station_identifier"]]["latitude"],
                 longitude=metadata[s["station_identifier"]]["longitude"]) for s in selected]


def _decode(root, path, source, stations):
    """Decode a lead-0 file, deriving its target month from the file name."""
    name = source["url"].rsplit("/", 1)[-1]
    year, month = int(name[:4]), int(name[4:6])
    if "_P00M." not in name:
        raise ValueError("Only lead-0 single-month files are verified")
    return decode_ensemble(root / path, source, stations, year, month)


def collect(root):
    """Decode archived files, assign each to exactly one tier and build cases. Offline only."""
    store = Store(root)
    stations = _station_list(root)
    pages = read_json(root / "evidence/station_pages.json")
    records = {s["station_identifier"]: station_history(store, root, s["station_identifier"], pages)[0] for s in stations}
    products = defaultdict(list)
    audit = read_json(root / "data/raw/audit/manifest.json")
    for url in sorted(audit):
        if "CanSIPS-Hindcast" in url and url.endswith("_P00M.grib2") and ("AirTemp_AGL-2m" in url or "PrecipRate_Sfc" in url):
            body, source = store.import_audit(url)
            products["hindcast_skill"].append(_decode(root, source["path"], source, stations))
    manifest = store._manifest()
    for url, source in sorted(manifest["latest"].items()):
        if "/model_cansips/100km/forecast/" not in url or not url.endswith("_P00M.grib2"):
            continue
        if "AirTemp_AGL-2m" not in url and "PrecipRate_Sfc" not in url:
            continue
        store.fetch(url, offline=True)  # verifies the archived bytes against provenance
        product = _decode(root, source["path"], source, stations)
        retrieved = datetime.fromisoformat(source["retrieved_at_utc"])
        tier = ("prospective_operational" if retrieved < datetime.fromisoformat(product["valid_end"])
                else "retrospectively_retrieved_operational")
        products[tier].append(product)
    cases = [case for tier in TIERS for case in build_cases(products[tier], records, tier)]
    inventory = {tier: sorted({p["valid_start"][:7] + ":" + p["variable"] for p in products[tier]}) for tier in TIERS}
    return cases, inventory


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", default="evidence/phase3_verification.json")
    args = parser.parse_args()
    cases, inventory = collect(ROOT)
    unscored = {tier: sorted(set(inventory[tier]) - {c["target_month"] + ":" + c["variable"] for c in cases if c["tier"] == tier})
                for tier in TIERS}
    report = {
        "product_verified": "Official CanSIPS raw 40-member ensemble, lead 0, nearest native 1-degree grid cell; uncalibrated",
        "tiers_never_pooled": list(TIERS),
        "baseline": f"Rolling climatology from complete months in years strictly before the target year, at least {MIN_PRIOR_YEARS} years; a skill baseline, not a published normal",
        "interval_method": f"Percentile interval from {RESAMPLES} resamples of whole target years (all stations together), seed {SEED}; reported only with at least {MIN_INTERVAL_YEARS} years",
        "bias_sign": "forecast minus observation",
        "units": {"monthly_mean_temperature": "degC", "monthly_total_precipitation": "mm"},
        "pre_month_vs_in_month": "All verified files are lead 0 with nominal initialization at the target month start. Publication time is unknown, so pre-month and in-month status are not separated; no mid-month update exists",
        "official_product_comparison": "The official product is the object verified. Skill relative to it applies only to a candidate, and no candidate was run",
        "decoded_forecasts": inventory,
        "decoded_without_complete_observation": unscored,
        "results": summarize(cases),
        "limitations": [
            "Nearest grid cell, no downscaling; station-scale bias is part of the measured error",
            "Rolling prior-year climatology lags a warming trend, which favours the forecast in temperature skill",
            "Observation finality and station histories are unverified; no station joins",
            "Within-month station errors are strongly correlated, so station rows are not independent cases",
        ],
        "cases": cases,
    }
    write_json(ROOT / args.output, report)
    brief = {tier: {v: {k: b["all_stations"].get(k) for k in ("n_cases", "n_target_months", "n_years", "scores",
                                                                "year_resampled_interval_95", "interval_unavailable_reason")}
                    for v, b in block.items()} for tier, block in report["results"].items()}
    print(json.dumps(brief, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
