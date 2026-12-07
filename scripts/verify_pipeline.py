"""Verify cached real outputs, repeatability and outage preservation without network."""

import hashlib
import json
import csv
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awf.pipeline import read_json, update
from awf.storage import run_lock, write_json


def snapshot():
    pointer = read_json(ROOT / "outputs/latest.json")
    return {key: hashlib.sha256((ROOT / pointer[key]).read_bytes()).hexdigest() for key in ("json", "csv")}


def main():
    config = read_json(ROOT / "config/project.json")
    stamp = sys.argv[1]
    with run_lock(ROOT / "data/update.lock"):
        first = update(ROOT, config, offline=True, as_of=stamp)
        assert first["health"]["status"] == "cached", first
        before = snapshot()
        second = update(ROOT, config, offline=True, as_of=stamp)
        assert first["run_id"] == second["run_id"] and snapshot() == before
        same = update(ROOT, config, offline=True, as_of=stamp, simulate_outage=True)
        assert same["preserved"] and same["health"]["status"] == "stale" and snapshot() == before
        prior = config["target_year"] * 12 + config["target_month"] - 2
        prior_year, prior_month = prior // 12, prior % 12 + 1
        changed = dict(config, target_year=prior_year, target_month=prior_month,
                       forecast_initialization_month=f"{prior_year:04}-{prior_month:02}")
        other = update(ROOT, changed, offline=True, as_of=stamp, simulate_outage=True)
        assert other["preserved"] and other["health"]["status"] == "degraded" and snapshot() == before
        restored = update(ROOT, config, offline=True, as_of=stamp)
        assert restored["run_id"] == first["run_id"] and snapshot() == before
        pointer = read_json(ROOT / "outputs/latest.json")
        result = read_json(ROOT / pointer["json"])
        with (ROOT / pointer["csv"]).open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        for row in rows:
            assert row["run_id"] == result["run_id"]
            assert row["availability_status"] == result["availability_status"]
            track = "historical_sites" if row["product"] == "separate_historical_site_climatology" else "current_points"
            assert json.loads(row["reference_period"]) == result["reference_periods"][track]
            assert row["units"]
            if row["product"] == "raw_model_ensemble":
                details = json.loads(row["details"])
                assert details["initialization_time"] and details["limitation"]
                assert "publication_time" in details
        report = {"as_of": stamp, "run_id": first["run_id"], "hashes": before,
                  "identical_cached_updates": True, "same_target_outage_preserved": True,
                  "changed_target_outage_preserved": True, "current_points": len(result["locations"]),
                  "csv_rows_checked": len(rows),
                  "separate_historical_sites": len(result["historical_site_baselines"]),
                  "reference_periods": {k: [v["start_year"], v["end_year"]] for k, v in result["reference_periods"].items()
                                        if isinstance(v, dict)},
                  "current_point_climatology_baselines": sorted(
                      f'{loc["station_identifier"]}:{var}' for loc in result["locations"]
                      for var, item in loc["climatology"]["variables"].items() if item["status"] == "baseline"),
                  "products": [{k: p[k] for k in ("variable", "initialization_time", "valid_start", "valid_end", "actual_member_count")}
                               for p in result["official_products"]],
                  "limitations": result["limitations"]}
        write_json(ROOT / "evidence/phase2_pipeline_verification.json", report)
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
