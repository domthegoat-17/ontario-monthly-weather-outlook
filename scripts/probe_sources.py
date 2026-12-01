"""Bounded Phase 1 samples. No forecast inference, coverage claim, or training.

Run --dry-run to inspect the exact requests. Run without it only when data
access is available. Raw responses are ignored by Git; manifests contain hashes.
"""

import argparse
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://api.weather.gc.ca/collections/"


def plan():
    # Collection names and fields were read in the official API catalogue.
    rows = [
        ("ontario_station_sample", BASE + "climate-stations/items?" + urllib.parse.urlencode(
            {"f": "json", "PROV_STATE_TERR_CODE": "ON", "limit": 10})),
        ("daily_schema", BASE + "climate-daily/queryables?f=json"),
        ("monthly_schema", BASE + "climate-monthly/queryables?f=json"),
        ("normals_1981_2010_schema", BASE + "climate-normals/queryables?f=json"),
        ("monthly_forecast_metadata", BASE + "weather:cansips:100km:forecast:monthly-products?f=json"),
        ("monthly_forecast_schema", BASE + "weather:cansips:100km:forecast:monthly-products/schema?f=json"),
        ("hindcast_metadata", BASE + "weather:cansips:100km:hindcast?f=json"),
        ("hindcast_schema", BASE + "weather:cansips:100km:hindcast/schema?f=json"),
        ("normals_1991_2020_inventory", "https://climate.weather.gc.ca/climate_normals/station_inventory_e.html?yr=1991"),
    ]
    return [{"source_id": name, "url": url} for name, url in rows]


def retrieve(entry, settings):
    record = dict(entry, retrieved_at_utc=datetime.now(timezone.utc).isoformat(), attempts=[])
    for attempt in range(settings["max_attempts"]):
        try:
            request = urllib.request.Request(entry["url"], headers={"User-Agent": "OntarioOutlookPhase1Audit/0.1"})
            with urllib.request.urlopen(request, timeout=settings["timeout_seconds"]) as response:
                body = response.read(settings["max_sample_bytes"] + 1)
                if len(body) > settings["max_sample_bytes"]:
                    raise ValueError("Sample exceeds configured byte cap; not saved as a complete response")
                content_type = response.headers.get("Content-Type", "")
                if "json" in content_type:
                    json.loads(body)
                elif "csv" not in content_type:
                    raise ValueError("Unexpected content type: " + content_type)
                digest = hashlib.sha256(body).hexdigest()
                destination = ROOT / "data" / "raw" / "phase1" / digest
                destination.parent.mkdir(parents=True, exist_ok=True)
                # Content addressed: repeated successful responses reuse identical bytes.
                if not destination.exists():
                    destination.write_bytes(body)
                record.update(status="retrieved_not_scientifically_validated", sha256=digest,
                              bytes=len(body), content_type=content_type,
                              final_url=response.url,
                              response_date=response.headers.get("Date"),
                              last_modified=response.headers.get("Last-Modified"),
                              raw_path=str(destination.relative_to(ROOT)))
                return record
        except (OSError, urllib.error.URLError, ValueError) as exc:
            record["attempts"].append({"number": attempt + 1, "error": str(exc)})
            # Do not retry a denied network operation or a permanent HTTP failure.
            if "10013" in str(exc) or isinstance(exc, ValueError):
                break
            if isinstance(exc, urllib.error.HTTPError) and exc.code < 500 and exc.code != 429:
                break
            if attempt + 1 < settings["max_attempts"]:
                time.sleep(1)
    record["status"] = "failed"
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    entries = plan()
    if args.dry_run:
        print(json.dumps(entries, indent=2))
        return 0
    settings = json.loads((ROOT / "config" / "project.json").read_text())["network"]
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    results = []
    for entry in entries:
        result = retrieve(entry, settings)
        results.append(result)
        print(entry["source_id"], result["status"], flush=True)
        if any("10013" in item["error"] for item in result["attempts"]):
            # Stop this batch when Windows denies the socket. Do not try bypasses.
            break
    report = {"run_id": run_id, "results": results,
              "unattempted": entries[len(results):],
              "note": "Metadata success does not satisfy the real forecast or station coverage gates."}
    manifest = ROOT / "evidence" / ("probe_" + run_id + ".json")
    manifest.parent.mkdir(exist_ok=True)
    manifest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if len(results) == len(entries) and all(r["status"] != "failed" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
