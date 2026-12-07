"""Fetch, validate and export real monthly data without training a model."""

import argparse
import calendar
import csv
import hashlib
import io
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlparse

from . import __version__
from .cansips import decode_ensemble
from .observations import normalize_features, monthly_summary, climatology, UNITS
from .storage import Store, RetrievalError, CacheMiss, run_lock, write_json

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "1.0.0"
FIELDS = ["CLIMATE_IDENTIFIER", "STATION_NAME", "LOCAL_DATE"] + [
    field for name in ("MEAN_TEMPERATURE", "TOTAL_PRECIPITATION", "TOTAL_SNOW", "SNOW_ON_GROUND")
    for field in (name, name + "_FLAG")]


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.extend(v for k, v in attrs if k == "href" and v)


def forecast_links(body, directory, year, month, lead):
    parser = Links()
    parser.feed(body.decode("utf-8"))
    found = {}
    for variable, token in (("temperature", "AirTemp_AGL-2m"), ("precipitation", "PrecipRate_Sfc")):
        expected = f"{year:04}{month:02}_MSC_CanSIPS_{token}_LatLon1.0_P{lead:02}M.grib2"
        matches = {urljoin(directory, href) for href in parser.links
                   if urlparse(urljoin(directory, href)).path == urlparse(directory).path + expected
                   and urlparse(urljoin(directory, href)).netloc == urlparse(directory).netloc}
        if len(matches) != 1:
            raise ValueError(f"Verified directory does not list exactly one {variable} file for requested lead")
        found[variable] = matches.pop()
    return found


def get_source(store, url, offline=False, refresh=False):
    if offline:
        try:
            return store.fetch(url, offline=True)
        except CacheMiss:
            return store.import_audit(url)
    return store.fetch(url, refresh=refresh)


def validate_page(body, station):
    page = json.loads(body)
    features = page.get("features")
    if page.get("type") != "FeatureCollection" or not isinstance(features, list):
        raise ValueError("Observation response is not a GeoJSON FeatureCollection")
    if page.get("numberReturned", len(features)) != len(features):
        raise ValueError("Observation page total mismatch")
    if any(str(f["properties"].get("CLIMATE_IDENTIFIER")) != station for f in features):
        raise ValueError("Unexpected station in observation page")
    return page


def collect_recent(store, station, start, stop, offline):
    query = urlencode({"CLIMATE_IDENTIFIER": station, "datetime": f"{start}/{stop}",
                       "limit": 10000, "f": "json", "properties": ",".join(FIELDS)})
    url = "https://api.weather.gc.ca/collections/climate-daily/items?" + query
    records, sources, seen, expected = [], [], set(), None
    seen_dates = set()
    for _ in range(5):
        if url in seen:
            raise ValueError("Cyclic observation pagination")
        seen.add(url)
        body, source = get_source(store, url, offline=offline, refresh=not offline)
        if store is not None:
            body, source = store.stable_observation_source(body, source)
        page = validate_page(body, station)
        if expected is None:
            expected = page.get("numberMatched")
        elif page.get("numberMatched") != expected:
            raise ValueError("Observation pagination changed during retrieval")
        for feature in page["features"]:
            day = date.fromisoformat(feature["properties"]["LOCAL_DATE"][:10])
            if not start <= day <= stop:
                raise ValueError("Observation date outside requested bounds")
            if day in seen_dates:
                raise ValueError("Duplicate observation date within or across pages")
            seen_dates.add(day)
        records.extend(normalize_features(page["features"], source))
        sources.append(source)
        next_links = [x["href"] for x in page.get("links", []) if x.get("rel") == "next"]
        if not next_links:
            count = len({r["local_date"] for r in records})
            if expected is not None and count != expected:
                raise ValueError("Observation count does not match API total")
            return records, sources
        if len(next_links) != 1:
            raise ValueError("Ambiguous observation pagination")
        url = urljoin(url, next_links[0])
        parsed = urlparse(url)
        if (parsed.scheme != "https" or parsed.netloc != "api.weather.gc.ca"
                or parsed.path != "/collections/climate-daily/items"):
            raise ValueError("Unexpected pagination endpoint")
    raise ValueError("Observation pagination exceeded bounded page budget")


def merge_records(records, updates):
    """A newer retrieved revision replaces the same logical daily observation."""
    merged = {(r["station_identifier"], r["local_date"], r["variable"]): r for r in records}
    for record in updates:
        merged[(record["station_identifier"], record["local_date"], record["variable"])] = record
    return [merged[k] for k in sorted(merged)]


def station_history(store, root, station, pages):
    records, sources, count = [], [], 0
    for entry in pages[station]["pages"]:
        body, source = store.import_audit(entry["url"])
        page = validate_page(body, station)
        count += len(page["features"])
        records.extend(normalize_features(page["features"], source))
        sources.append(source)
    if count != pages[station]["pages"][0]["matched"]:
        raise ValueError("Historical page totals mismatch")
    unique = {(r["station_identifier"], r["local_date"], r["variable"]): r for r in records}
    if len(unique) != len(records):
        raise ValueError("Duplicate historical observation across pages")
    return records, sources


def flat_rows(result):
    common = {"schema_version": SCHEMA, "run_id": result["run_id"], "target_month": result["target_month"],
              "as_of": result["as_of"], "model_version": result["model_version"],
              "product_type": result["product_type"],
              "availability_status": result["availability_status"],
              "observation_cutoff": result["observation_cutoff"],
              "reference_period": json.dumps(result["display_reference_period"], sort_keys=True),
              "limitations": json.dumps(result["limitations"]),
              "source_catalogue": json.dumps(result["sources"], sort_keys=True)}
    rows = []
    for station in result["locations"]:
        base = dict(common, station_identifier=station["station_identifier"], station_name=station["station_name"])
        for kind in ("observed", "climatology"):
            for variable, values in station[kind].get("variables", {}).items():
                rows.append(dict(base, product=kind, variable=variable,
                                 status=values["status"],
                                 units=UNITS[variable],
                                 value=values.get("mean") if kind == "climatology" else values.get("value"),
                                 details=json.dumps(values, sort_keys=True)))
        for product in result["official_products"]:
            point = next((p for p in product["stations"] if p["station_identifier"] == station["station_identifier"]), None)
            if point:
                rows.append(dict(base, product="raw_model_ensemble", variable=product["variable"], status="baseline",
                                 units=product["units"],
                                 value=point["mean"], details=json.dumps({"point": point, "units": product["units"],
                                     "initialization_time": product["initialization_time"],
                                     "publication_time": product["publication_time"],
                                     "limitation": product["limitation"],
                                     "source": product["source"], "valid_start": product["valid_start"],
                                     "valid_end": product["valid_end"], "native_grid": product["native_grid"]}, sort_keys=True)))
    for history in result["historical_site_baselines"]:
        for variable, values in history["climatology"].get("variables", {}).items():
            rows.append(dict(common, station_identifier=history["station_identifier"], station_name=history["station_name"],
                             product="separate_historical_site_climatology", variable=variable, status=values["status"],
                             units=UNITS[variable],
                             value=values.get("mean"), details=json.dumps(values, sort_keys=True)))
    return rows


def publish(root, result):
    stable = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    run_id = hashlib.sha256(stable).hexdigest()[:20]
    result = dict(result, run_id=run_id)
    folder = root / "outputs" / SCHEMA / run_id
    write_json(folder / "outlook.json", result)
    rows = flat_rows(result)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    csv_path = folder / "outlook.csv"
    content = stream.getvalue().encode("utf-8")
    if not csv_path.exists() or csv_path.read_bytes() != content:
        temp = csv_path.with_suffix(".tmp")
        temp.write_bytes(content)
        temp.replace(csv_path)
    # The last step publishes a pointer to the complete, immutable pair.
    write_json(root / "outputs" / "latest.json", {"schema_version": SCHEMA, "run_id": run_id,
               "json": (folder / "outlook.json").relative_to(root).as_posix(),
               "csv": csv_path.relative_to(root).as_posix(), "target_month": result["target_month"]})
    return result


def resolve_timing(config, as_of, now):
    """Validate the application timestamp, target month and CanSIPS lead."""
    stamp = datetime.fromisoformat(as_of or config.get("forecast_issue_at") or now.isoformat())
    if stamp.tzinfo is None:
        raise ValueError("Application as-of timestamp must include timezone")
    stamp = stamp.astimezone(timezone.utc)
    if stamp > now:
        raise ValueError("Application as-of timestamp is in the future")
    year, month = int(config["target_year"]), int(config["target_month"])
    first = date(year, month, 1)
    last = date(year, month, calendar.monthrange(year, month)[1])
    init = date.fromisoformat(config.get("forecast_initialization_month", first.strftime("%Y-%m")) + "-01")
    lead = (year - init.year) * 12 + month - init.month
    if not 0 <= lead <= 11:
        raise ValueError("CanSIPS monthly lead must be within 0..11")
    if init > stamp.date():
        raise ValueError("Forecast initialization is after application as-of")
    # A conservative two-day lag avoids implying station-specific day boundaries are known.
    through = min(last, stamp.date() - timedelta(days=2))
    return {"stamp": stamp, "year": year, "month": month, "first": first, "last": last,
            "init": init, "lead": lead, "through": through}


def load_stations(root, config):
    """Return audited station metadata and the configured current points."""
    metadata = {s["climate_identifier"]: s for s in read_json(root / "evidence/station_metadata.json")}
    selected = read_json(root / config.get("proposed_locations_file", "config/proposed_locations.json"))
    if not selected or len({s["station_identifier"] for s in selected}) != len(selected):
        raise ValueError("Location list must be nonempty and unique")
    for s in selected:
        if s["station_identifier"] not in metadata:
            raise ValueError("Station has no audited metadata")
    stations = [dict(s, latitude=metadata[s["station_identifier"]]["latitude"],
                     longitude=metadata[s["station_identifier"]]["longitude"]) for s in selected]
    return metadata, stations


def station_entries(root, store, config, metadata, stations, timing, offline, simulate_outage, sources, errors):
    """Build current-point and separate historical-site entries without joins."""
    first, through, year, month = timing["first"], timing["through"], timing["year"], timing["month"]
    pages = read_json(root / "evidence/station_pages.json")
    ref = config["display_reference_period"]
    historical_ids = config.get("historical_baseline_station_ids", [])
    if set(historical_ids) & {s["station_identifier"] for s in stations}:
        raise ValueError("Historical baseline sites must be separate from current points")
    locations, historical = [], []
    for sid in dict.fromkeys([s["station_identifier"] for s in stations] + historical_ids):
        records, origin = station_history(store, root, sid, pages)
        for source in origin:
            sources[source["sha256"]] = source
        if sid not in historical_ids and through >= first:
            try:
                if simulate_outage:
                    raise RetrievalError("Simulated source outage for operational verification")
                recent, origin = collect_recent(store, sid, first, through, offline)
                records = merge_records(records, recent)
                for source in origin:
                    sources[source["sha256"]] = source
            except (RetrievalError, ValueError, KeyError) as exc:
                errors.append({"source": "observations", "station_identifier": sid, "error": str(exc)})
        write_json(root / "data/normalized" / f"{sid}.json", {"transformation_version": __version__, "records": records})
        climate = climatology(records, sid, month, ref["start_year"], ref["end_year"], config.get("minimum_reference_years", 20))
        entry = {"station_identifier": sid, "station_name": metadata[sid]["name"],
                 "station_metadata": metadata[sid], "climatology": climate}
        if sid in historical_ids:
            entry["restriction"] = "Separate historical site; never transferred to current observation points; station history unverified"
            historical.append(entry)
        else:
            entry["observed"] = monthly_summary(records, sid, year, month, as_of=through)
            entry["temperature_anomaly"] = {"value": None, "reason": "Station reference and history gates unresolved"}
            entry["remaining_month"] = {"status": "unavailable", "reason": "No validated remaining-period method"}
            locations.append(entry)
    return locations, historical


def official_products(root, store, stations, timing, offline, simulate_outage, sources, errors):
    """Decode the configured raw CanSIPS ensembles, recording any failure as an error."""
    init, lead, year, month = timing["init"], timing["lead"], timing["year"], timing["month"]
    products = []
    directory = f"https://dd.weather.gc.ca/today/model_cansips/100km/forecast/{init.year:04}/{init.month:02}/"
    try:
        if simulate_outage:
            raise RetrievalError("Simulated source outage for operational verification")
        body, source = get_source(store, directory, offline, refresh=not offline)
        sources[source["sha256"]] = source
        links = forecast_links(body, directory, init.year, init.month, lead)
        for url in links.values():
            body, source = get_source(store, url, offline, refresh=not offline)
            sources[source["sha256"]] = source
            product = decode_ensemble(root / source["path"], source, stations, year, month)
            if (datetime.fromisoformat(product["initialization_time"]).date() != init
                    or product["lead_months"] != lead):
                raise ValueError("Decoded initialization or lead differs from configuration")
            products.append(product)
    except (RetrievalError, ValueError, KeyError) as exc:
        errors.append({"source": "cansips", "error": str(exc)})
    return products


def preserve_previous(root, first, now, errors):
    """Record a failed update without replacing any published output."""
    latest_path = root / "outputs/latest.json"
    latest = read_json(latest_path) if latest_path.exists() else None
    same_target = latest is not None and latest["target_month"] == first.strftime("%Y-%m")
    health = {"status": "stale" if same_target else "degraded", "checked_at": now.isoformat(),
              "last_valid_run": latest["run_id"] if latest else None,
              "last_valid_target": latest["target_month"] if latest else None,
              "requested_target": first.strftime("%Y-%m"), "errors": errors,
              "message": "Failed update was not published. Any previous output retains its original target; read this health file with the output pointer"}
    write_json(root / "outputs/health.json", health)
    return {"run_id": latest["run_id"] if latest else None, "preserved": latest is not None, "health": health}


def build_result(config, timing, now, offline, locations, historical, products, sources, errors):
    """Assemble the publishable result. Key content determines the run ID."""
    first, last, stamp = timing["first"], timing["last"], timing["stamp"]
    return {"schema_version": SCHEMA, "model_version": __version__, "target_month": first.strftime("%Y-%m"),
            "as_of": stamp.isoformat(), "observation_cutoff": str(timing["through"]),
            "display_reference_period": config["display_reference_period"],
            "observation_cutoff_note": "Conservative two-day reporting lag; source local dates retained; finality unknown",
            "product_type": "completed_month_archived_diagnostic" if now.date() > last else "in_month_diagnostic" if stamp.date() >= first else "pre_month_diagnostic",
            "availability_status": "historical_publication_availability_unverified",
            "locations": locations, "historical_site_baselines": historical, "official_products": products,
            "category_probabilities": {"status": "unavailable", "reason": "Encoded probability interval metadata gate unresolved"},
            "snowfall_outlook": {"status": "unavailable", "reason": "No verified snowfall predictor; historical site baselines retained separately"},
            "sources": list(sources.values()), "source_errors": errors,
            "execution_mode": "offline_cached" if offline else "source_refresh",
            "source_weighting": {"mode": "logging_only", "weights": None, "interface_version": 1,
                "contributions": [{"variable": p["variable"], "source_sha256": p["source"]["sha256"],
                    "initialization_time": p["initialization_time"], "publication_time": p["publication_time"],
                    "lead_months": p["lead_months"], "valid_start": p["valid_start"], "valid_end": p["valid_end"],
                    "model_version": p["model_version"], "quality": "uncalibrated_native_grid",
                    "blending_status": "disabled_pending_matched_temporal_evaluation"} for p in products]},
            "attribution": "Data Source: Environment and Climate Change Canada",
            "limitations": ["Raw model ensembles are uncalibrated native-grid diagnostics, not locally validated predictions",
                            "Station relocation and observing-day histories remain unverified; no station joins",
                            "Publication times unknown; retrospective as-of availability is not established",
                            "Historical climatology is descriptive, not evidence of station homogeneity or forecast skill"]}


def update(root, config, offline=False, as_of=None, simulate_outage=False):
    now = datetime.now(timezone.utc)
    timing = resolve_timing(config, as_of, now)
    metadata, stations = load_stations(root, config)
    store = Store(root)
    errors, sources = [], {}
    locations, historical = station_entries(root, store, config, metadata, stations, timing,
                                            offline, simulate_outage, sources, errors)
    products = official_products(root, store, stations, timing, offline, simulate_outage, sources, errors)
    if errors:
        return preserve_previous(root, timing["first"], now, errors)
    result = build_result(config, timing, now, offline, locations, historical, products, sources, errors)
    published = publish(root, result)
    health = {"status": "cached" if offline else "ok", "checked_at": now.isoformat(),
              "last_valid_run": published["run_id"] if products else None,
              "errors": errors, "requested_target": timing["first"].strftime("%Y-%m")}
    write_json(root / "outputs/health.json", health)
    return {"run_id": published["run_id"], "preserved": False, "health": health}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/project.json")
    parser.add_argument("--offline", action="store_true", help="Use verified local archives only")
    parser.add_argument("--as-of", help="Application timestamp with UTC offset, not source publication time")
    parser.add_argument("--simulate-outage", action="store_true")
    args = parser.parse_args()
    try:
        with run_lock(ROOT / "data/update.lock"):
            result = update(ROOT, read_json(ROOT / args.config), args.offline, args.as_of, args.simulate_outage)
        print(json.dumps(result, indent=2))
        return 2 if result["health"]["status"] in ("stale", "degraded") else 0
    except (OSError, ValueError, KeyError, RetrievalError) as exc:
        print(f"Update failed without replacing published outputs: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
