"""Daily station observations and descriptive, single-site climatology."""

import calendar
import math
from collections import Counter
from datetime import date

VARIABLES = ("MEAN_TEMPERATURE", "TOTAL_PRECIPITATION", "TOTAL_SNOW", "SNOW_ON_GROUND")
UNITS = dict(zip(VARIABLES, ("degC", "mm", "cm", "cm")))
TRANSFORMATION_VERSION = "observations-v1"


def _date(value):
    if isinstance(value, date):
        return date(value.year, value.month, value.day)
    return date.fromisoformat(str(value)[:10])


def normalize_features(features, source_metadata=None):
    """Return one record per station/day/variable, rejecting conflicting duplicates.

    Unknown flags and invalid measurements remain visible but are not aggregated.
    Source metadata is copied into provenance without inventing issue or day times.
    """
    metadata = dict(source_metadata or {})
    for variable, units in metadata.get("units", {}).items():
        if variable in UNITS and units != UNITS[variable]:
            raise ValueError(f"Unexplained unit change for {variable}: {units}")
    result = {}
    for feature in features:
        properties = feature["properties"]
        station_value = properties["CLIMATE_IDENTIFIER"]
        station = str(station_value).strip()
        if station_value is None or not station:
            raise ValueError("Missing station identifier")
        original_date = properties["LOCAL_DATE"]
        day = _date(original_date)
        for field, expected in (("LOCAL_YEAR", day.year), ("LOCAL_MONTH", day.month), ("LOCAL_DAY", day.day)):
            if properties.get(field) is not None and int(properties[field]) != expected:
                raise ValueError(f"Inconsistent date field: {field}")
        for variable in VARIABLES:
            raw = properties.get(variable)
            flag = properties.get(variable + "_FLAG")
            flag = str(flag).strip() if flag is not None else None
            numeric = isinstance(raw, (float, int)) and not isinstance(raw, bool)
            valid = numeric and math.isfinite(raw) and (-100 <= raw <= 65 if variable == "MEAN_TEMPERATURE" else raw >= 0)
            if raw is None or flag in ("M", "L"):
                quality = "missing"
            elif not valid:
                quality = "invalid"
            elif flag not in (None, "", "T", "E"):
                quality = "unsupported_flag"
            else:
                quality = {"T": "trace", "E": "estimated"}.get(flag, "reported")
            usable = quality in ("reported", "trace", "estimated")
            record = {
                "station_identifier": station, "local_date": day.isoformat(),
                "original_local_date": original_date, "variable": variable,
                "value": float(raw) if usable else None,
                "raw_value": str(raw) if numeric and not math.isfinite(raw) else raw,
                "flag": flag, "quality": quality, "units": UNITS[variable],
                "provenance": dict(metadata), "transformation_version": TRANSFORMATION_VERSION,
                "day_definition": metadata.get("day_definition", "unverified_source_local_date"),
                "finality": metadata.get("finality", "unknown_finality"),
            }
            key = station, day.isoformat(), variable
            if key in result:
                old = result[key]
                if any(old[k] != record[k] for k in ("raw_value", "flag", "quality", "original_local_date", "units")):
                    raise ValueError(f"Conflicting duplicate observation: {key}")
            else:
                result[key] = record
    return [result[key] for key in sorted(result)]


def _unique_records(records):
    result = {}
    for record in records:
        key = record["station_identifier"], record["local_date"], record["variable"]
        if key in result and any(result[key].get(k) != record.get(k) for k in ("value", "raw_value", "flag", "quality", "units")):
            raise ValueError(f"Conflicting duplicate observation: {key}")
        result[key] = record
    return result.values()


def monthly_summary(records, station_identifier, year, month, as_of=None):
    """Summarize source-local dates through as_of, excluding later observations.

    Publication-time availability is not reconstructed. A full month and a partial
    month are distinct even when every day through as_of is available.
    """
    first = date(year, month, 1)
    last = date(year, month, calendar.monthrange(year, month)[1])
    stop = min(last, _date(as_of)) if as_of is not None else last
    expected = max(0, (stop - first).days + 1)
    selected = {v: [] for v in VARIABLES}
    for record in _unique_records(records):
        day = _date(record["local_date"])
        if str(record["station_identifier"]) == str(station_identifier) and first <= day <= stop and record["variable"] in selected:
            selected[record["variable"]].append(record)
    summaries = {}
    for variable, rows in selected.items():
        valid = [r for r in rows if r["value"] is not None and r["quality"] in ("reported", "trace", "estimated")]
        values = [r["value"] for r in valid]
        if any(not math.isfinite(v) or (v < 0 if variable != "MEAN_TEMPERATURE" else not -100 <= v <= 65) for v in values):
            raise ValueError("Invalid normalized value")
        if any(r["units"] != UNITS[variable] for r in rows):
            raise ValueError("Unexplained normalized unit change")
        aggregation = "mean" if variable in ("MEAN_TEMPERATURE", "SNOW_ON_GROUND") else "sum"
        partial = (sum(values) / len(values) if aggregation == "mean" else sum(values)) if values else None
        complete = expected > 0 and len(valid) == expected
        flags = Counter(r["flag"] for r in rows if r.get("flag"))
        summaries[variable] = {
            "value": partial if complete else None, "partial_value": partial,
            "expected_days": expected, "available_days": len(valid),
            "missing_days": expected - len(valid), "record_days": len(rows),
            "trace_days": flags["T"], "estimated_days": flags["E"],
            "invalid_days": sum(r["quality"] == "invalid" for r in rows),
            "unsupported_flag_days": sum(r["quality"] == "unsupported_flag" for r in rows),
            "flags": dict(flags), "complete": complete,
            "complete_calendar_month": complete and stop == last,
            "units": UNITS[variable], "aggregation": aggregation,
            "status": "observed_unknown_finality", "publication_history": "unverified",
        }
    return {"station_identifier": str(station_identifier), "year": year, "month": month,
            "as_of": stop.isoformat(), "period": "full_month" if stop == last else "month_to_date",
            "variables": summaries, "transformation_version": TRANSFORMATION_VERSION}


def _quantile(values, probability):
    position = (len(values) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def climatology(records, station_identifier, month, start_year=1991, end_year=2020, min_years=20):
    """Descriptive distribution at this identifier only, never a site transfer.

    Numerical coverage eligibility does not clear station-history or forecast
    validation gates. Estimated and numeric trace values are counted and disclosed.
    """
    if start_year > end_year or min_years < 1:
        raise ValueError("Invalid climatology reference period or minimum years")
    # Partition once so each yearly aggregation scans only its own target month.
    by_year = {year: [] for year in range(start_year, end_year + 1)}
    for record in records:
        if str(record["station_identifier"]) != str(station_identifier):
            continue
        day = _date(record["local_date"])
        if day.month == month and day.year in by_year:
            by_year[day.year].append(record)
    monthly = [monthly_summary(by_year[year], station_identifier, year, month) for year in by_year]
    output = {}
    for variable in VARIABLES:
        eligible = [(s["year"], s["variables"][variable]) for s in monthly if s["variables"][variable]["complete_calendar_month"]]
        values = sorted(s["value"] for _, s in eligible)
        item = {
            "status": "baseline" if len(values) >= min_years else "unavailable",
            "n": len(values), "years": [year for year, _ in eligible],
            "minimum_years": min_years, "units": UNITS[variable],
            "mean": None, "median": None, "q10": None, "q90": None,
            "tercile_lower": None, "tercile_upper": None, "category_frequencies": None,
            "history_status": "unverified", "transfer_to_other_station": False,
            "interpretation": "descriptive historical distribution at named station; homogeneity unverified; not a calibrated forecast",
            "estimated_days": sum(s["estimated_days"] for _, s in eligible),
            "trace_days": sum(s["trace_days"] for _, s in eligible),
            "unavailable_reason": None if len(values) >= min_years else (
                f"insufficient_complete_reference_months: {len(values)} of {min_years} required complete "
                f"months in {start_year}-{end_year}, no missing days allowed"),
        }
        if len(values) >= min_years:
            lo, hi = _quantile(values, 1 / 3), _quantile(values, 2 / 3)
            item.update(mean=sum(values) / len(values), median=_quantile(values, .5),
                        q10=_quantile(values, .1), q90=_quantile(values, .9),
                        tercile_lower=lo, tercile_upper=hi,
                        category_frequencies={"below": sum(x < lo for x in values) / len(values),
                                              "near": sum(lo <= x <= hi for x in values) / len(values),
                                              "above": sum(x > hi for x in values) / len(values)})
        output[variable] = item
    return {"station_identifier": str(station_identifier), "month": month,
            "reference_period": [start_year, end_year], "variables": output,
            "transformation_version": TRANSFORMATION_VERSION}
