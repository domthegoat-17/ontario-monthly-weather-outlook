"""Extract a small historical observation fixture from verified audit bytes."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "tests" / "fixtures"


def main():
    manifest = json.loads((ROOT / "data/raw/audit/manifest.json").read_text())
    matches = [entry for url, entry in manifest.items()
               if "climate-daily/items?" in url and "CLIMATE_IDENTIFIER=6158355&" in url]
    if len(matches) != 1:
        raise ValueError("Expected one cached Toronto City response")
    source = matches[0]
    original = (ROOT / source["path"]).read_bytes()
    if source["http_status"] != 200 or len(original) != source["bytes"]:
        raise ValueError("Source response status or length failed verification")
    if hashlib.sha256(original).hexdigest() != source["sha256"]:
        raise ValueError("Source response hash failed verification")
    features = [feature for feature in json.loads(original)["features"]
                if feature["properties"]["LOCAL_DATE"].startswith("2020-12-")]
    features.sort(key=lambda feature: feature["properties"]["LOCAL_DATE"])
    if len(features) != 31 or len({feature["id"] for feature in features}) != 31:
        raise ValueError("Expected 31 distinct historical observation records")
    payload = {"type": "FeatureCollection", "features": features}
    encoded = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    provenance = {
        "schema_version": 1,
        "fixture_kind": "historical_observations_not_live_weather",
        "synthetic": False,
        "fixture_file": "toronto_city_2020_12.json",
        "fixture_sha256": hashlib.sha256(encoded).hexdigest(),
        "fixture_bytes": len(encoded),
        "source": {key: source[key] for key in
                   ("url", "final_url", "retrieved_at_utc", "http_status", "bytes", "sha256")},
        "extraction": "Select unchanged GeoJSON features whose LOCAL_DATE starts with 2020-12-; sort by LOCAL_DATE. Container metadata is newly constructed. No values, flags, coordinates or dates are modified.",
        "station_identifier": "6158355",
        "record_count": 31,
        "source_issue_time": None,
        "finality": "unknown_finality",
        "units": {"MEAN_TEMPERATURE": "degC", "TOTAL_PRECIPITATION": "mm", "TOTAL_SNOW": "cm", "SNOW_ON_GROUND": "cm"},
        "attribution": "Data Source: Environment and Climate Change Canada",
        "licence_url": "https://eccc-msc.github.io/open-data/licence/readme_en/",
    }
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / provenance["fixture_file"]).write_bytes(encoded)
    (DEST / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print(f"Verified original SHA-256; wrote {len(features)} unchanged features, {len(encoded)} bytes")


if __name__ == "__main__":
    main()
