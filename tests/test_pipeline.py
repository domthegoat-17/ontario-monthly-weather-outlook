"""Pipeline contracts using real observation fixtures and test-only source stubs."""

import csv
import json
from datetime import date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from awf.pipeline import collect_recent, update
from awf.observations import normalize_features
from awf.storage import write_json

FIXTURES = Path(__file__).parent / "fixtures"


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.features = json.loads((FIXTURES / "toronto_city_2020_12.json").read_text())["features"]
        self.source = json.loads((FIXTURES / "provenance.json").read_text())["source"]
        self.source["path"] = "test-only-decoder-stub"
        self.sid = "6158355"
        write_json(self.root / "evidence/station_metadata.json", [
            {"climate_identifier": self.sid, "name": "TORONTO CITY", "latitude": 43.67, "longitude": -79.4}])
        write_json(self.root / "config/proposed_locations.json", [{"station_identifier": self.sid}])
        write_json(self.root / "evidence/station_pages.json", {})
        self.config = {"target_year": 2020, "target_month": 12,
                       "forecast_initialization_month": "2020-12",
                       "reference_periods": {track: {"start_year": 1991, "end_year": 2020, "minimum_reference_years": 20,
                                                     "justification": "test"} for track in ("current_points", "historical_sites")}}
        records = normalize_features(self.features, self.source)
        history = patch("awf.pipeline.station_history", return_value=(records, [self.source]))
        history.start()
        self.addCleanup(history.stop)

    def page(self, features, links=None):
        return json.dumps({"type": "FeatureCollection", "features": features,
                           "numberMatched": 31, "links": links or []}).encode(), self.source

    def test_pagination_merges_real_dates_and_rejects_duplicates(self):
        next_link = [{"rel": "next", "href": "https://api.weather.gc.ca/collections/climate-daily/items?offset=15"}]
        with patch("awf.pipeline.get_source", side_effect=[self.page(self.features[:15], next_link),
                                                          self.page(self.features[15:])]):
            records, sources = collect_recent(None, self.sid, date(2020, 12, 1), date(2020, 12, 31), True)
        self.assertEqual(len(records), 124)
        self.assertEqual(len(sources), 2)
        with patch("awf.pipeline.get_source", side_effect=[self.page(self.features[:15], next_link),
                                                          self.page(self.features[14:])]):
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                collect_recent(None, self.sid, date(2020, 12, 1), date(2020, 12, 31), True)

    def test_pagination_rejects_external_endpoint_and_total_mismatch(self):
        for page in [self.page(self.features[:15]), self.page(self.features[:15],
                [{"rel": "next", "href": "https://example.invalid/"}])]:
            with self.subTest(page=page[0][:60]), patch("awf.pipeline.get_source", return_value=page):
                with self.assertRaises(ValueError):
                    collect_recent(None, self.sid, date(2020, 12, 1), date(2020, 12, 31), True)

    def run_stubbed(self, wrong_init=False):
        # Metadata-only decoder stub: no fabricated weather values or station predictions.
        product = {"initialization_time": "2020-11-01T00:00:00+00:00" if wrong_init else "2020-12-01T00:00:00+00:00",
                   "lead_months": 0, "variable": "monthly_mean_temperature", "units": "degC",
                   "publication_time": None, "valid_start": "2020-12-01T00:00:00+00:00",
                   "valid_end": "2021-01-01T00:00:00+00:00", "model_version": "test_stub",
                   "source": self.source, "stations": []}
        with patch("awf.pipeline.collect_recent", return_value=(normalize_features(self.features, self.source), [self.source])), \
                patch("awf.pipeline.get_source", return_value=(b"test-only listing stub", self.source)), \
                patch("awf.pipeline.forecast_links", return_value={"temperature": self.source["url"]}), \
                patch("awf.pipeline.decode_ensemble", return_value=product):
            return update(self.root, self.config, offline=True, as_of="2021-01-05T00:00:00+00:00")

    def test_identical_updates_exports_and_outage_preservation(self):
        first = self.run_stubbed()
        pointer = self.root / "outputs/latest.json"
        original = pointer.read_bytes()
        latest = json.loads(original)
        json_path, csv_path = self.root / latest["json"], self.root / latest["csv"]
        before = (json_path.read_bytes(), csv_path.read_bytes(), json_path.stat().st_mtime_ns)
        self.assertEqual(self.run_stubbed()["run_id"], first["run_id"])
        self.assertEqual(before, (json_path.read_bytes(), csv_path.read_bytes(), json_path.stat().st_mtime_ns))
        result = json.loads(before[0])
        self.assertEqual(result["product_type"], "completed_month_archived_diagnostic")
        with csv_path.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertTrue(all(r["availability_status"] == result["availability_status"] for r in rows))
        self.assertTrue(all(r["units"] for r in rows))
        failed = self.run_stubbed(wrong_init=True)
        self.assertTrue(failed["preserved"])
        for month, status in [(12, "stale"), (11, "degraded")]:
            config = dict(self.config, target_month=month, forecast_initialization_month=f"2020-{month:02}")
            failed = update(self.root, config, offline=True, as_of="2021-01-05T00:00:00+00:00", simulate_outage=True)
            self.assertEqual(failed["health"]["status"], status)
            self.assertTrue(failed["preserved"])
            self.assertEqual(pointer.read_bytes(), original)
        self.assertEqual(before[:2], (json_path.read_bytes(), csv_path.read_bytes()))


if __name__ == "__main__":
    unittest.main()
