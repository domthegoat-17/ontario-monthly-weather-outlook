"""Offline test of which display reference periods the current points can support.

Reads the Phase 1 coverage audit only. Performs no network access, no station
joins and no splicing. Counts eligible months under the project completeness
rule and under relaxed missing-day tolerances, so the reference-period decision
rests on measured coverage rather than assumption.
"""
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COVERAGE = ROOT / "evidence/station_month_coverage.csv"
OUTPUT = ROOT / "evidence/phase3_reference_feasibility.json"

VARIABLES = ("MEAN_TEMPERATURE", "TOTAL_PRECIPITATION", "TOTAL_SNOW", "SNOW_ON_GROUND")
TOLERANCES = (0, 1, 3)
MIN_YEARS = 20
CANDIDATE_PERIODS = ((1991, 2020), (1996, 2025), (2001, 2025), (2006, 2025))


def read_config():
    config = json.loads((ROOT / "config/project.json").read_text(encoding="utf-8"))
    selected = json.loads((ROOT / config["proposed_locations_file"]).read_text(encoding="utf-8"))
    current = {str(s["station_identifier"]): s["requested_location"] for s in selected}
    historical = [str(s) for s in config.get("historical_baseline_station_ids", [])]
    if set(current) & set(historical):
        raise ValueError("Historical baseline sites must stay separate from current points")
    return current, historical


def read_coverage(stations):
    """Return {station: {variable: {(year, month): missing_days}}} for requested stations."""
    table = defaultdict(lambda: defaultdict(dict))
    with COVERAGE.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            station = row["station"]
            if station not in stations or row["variable"] not in VARIABLES:
                continue
            expected, available = int(row["expected_days"]), int(row["available_days"])
            if available > expected:
                raise ValueError(f"Available days exceed expected days: {station} {row['year']}-{row['month']}")
            table[station][row["variable"]][(int(row["year"]), int(row["month"]))] = expected - available
    return table


def eligible_years(months, month, start_year, end_year, tolerance):
    return sorted(year for year in range(start_year, end_year + 1)
                  if months.get((year, month)) is not None and months[(year, month)] <= tolerance)


def first_usable_year(months, month, tolerance):
    years = sorted(year for (year, m), missing in months.items() if m == month and missing <= tolerance)
    return years[0] if years else None


def summarize(table, stations, label):
    """Count, per period and tolerance, how many stations clear the 20-year rule."""
    result = {"label": label, "station_count": len(stations), "periods": {}, "december_first_usable_year": {}}
    for station in stations:
        result["december_first_usable_year"][station] = {
            variable: first_usable_year(table[station].get(variable, {}), 12, tolerance=1)
            for variable in VARIABLES}
    for start_year, end_year in CANDIDATE_PERIODS:
        period = {}
        for variable in VARIABLES:
            for tolerance in TOLERANCES:
                counts = {station: len(eligible_years(table[station].get(variable, {}), 12,
                                                      start_year, end_year, tolerance))
                          for station in stations}
                period[f"{variable}__missing_le_{tolerance}"] = {
                    "december_eligible_years_by_station": counts,
                    "stations_meeting_minimum": sorted(s for s, n in counts.items() if n >= MIN_YEARS),
                    "stations_meeting_minimum_count": sum(n >= MIN_YEARS for n in counts.values()),
                    "median_eligible_years": sorted(counts.values())[len(counts) // 2] if counts else None,
                }
        result["periods"][f"{start_year}-{end_year}"] = period
    return result


def main():
    current, historical = read_config()
    table = read_coverage(set(current) | set(historical))
    missing = [s for s in list(current) + historical if s not in table]
    if missing:
        raise ValueError(f"Coverage audit has no rows for stations: {missing}")
    report = {
        "source": COVERAGE.relative_to(ROOT).as_posix(),
        "method": "Counts complete December outcomes per station identifier only. No station joins, "
                  "no splicing and no transfer of any historical distribution to a current point.",
        "minimum_reference_years": MIN_YEARS,
        "target_month": 12,
        "completeness_note": "Tolerance is the number of missing calendar days allowed within a month. "
                             "Tolerance 0 is the current project rule. Relaxed tolerances are diagnostic "
                             "only and do not by themselves establish homogeneity or WMO compliance.",
        "current_points": summarize(table, list(current), "proposed current observation points"),
        "historical_sites": summarize(table, historical, "separate historical baseline sites"),
        "requested_location_by_station": current,
    }
    OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT).as_posix()}")
    for name, section in (("current points", report["current_points"]), ("historical sites", report["historical_sites"])):
        print(f"\n{name}: December stations meeting the {MIN_YEARS}-year rule (of {section['station_count']})")
        for period, block in section["periods"].items():
            cells = "  ".join(
                f"{variable.split('_')[-1][:5]}@{tolerance}={block[f'{variable}__missing_le_{tolerance}']['stations_meeting_minimum_count']}"
                for variable in VARIABLES for tolerance in (0, 1))
            print(f"  {period}  {cells}")


if __name__ == "__main__":
    main()
