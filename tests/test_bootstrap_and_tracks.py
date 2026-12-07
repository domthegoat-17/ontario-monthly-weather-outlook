"""Reference-period tracks, snowfall unavailability and fresh-clone bootstrap contracts.

Observation values come from the verified Toronto City fixture. HTTP is stubbed.
"""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from awf.observations import climatology, normalize_features
from awf.pipeline import history_page, reference_periods, snowfall_panel
from awf.storage import RetrievalError, Store, write_json

FIXTURES = Path(__file__).parent / "fixtures"
URL = "https://api.weather.gc.ca/collections/climate-daily/items?CLIMATE_IDENTIFIER=6158355"


def period(start, end, minimum=20, **extra):
    return dict({"start_year": start, "end_year": end, "minimum_reference_years": minimum,
                 "justification": "measured"}, **extra)


class ReferencePeriodTests(unittest.TestCase):
    def test_accepts_separate_tracks(self):
        config = {"reference_periods": {"decision": "approved", "current_points": period(1996, 2025),
                                        "historical_sites": period(1991, 2020)}}
        self.assertEqual(reference_periods(config)["current_points"]["start_year"], 1996)

    def test_rejects_window_not_longer_than_minimum(self):
        config = {"reference_periods": {"current_points": period(2006, 2025),
                                        "historical_sites": period(1991, 2020)}}
        with self.assertRaisesRegex(ValueError, "longer than its minimum"):
            reference_periods(config)

    def test_rejects_missing_track_tolerance_and_justification(self):
        for bad in ({"current_points": period(1996, 2025)},
                    {"current_points": period(1996, 2025, missing_day_tolerance=1), "historical_sites": period(1991, 2020)},
                    {"current_points": period(1996, 2025, justification=" "), "historical_sites": period(1991, 2020)}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                reference_periods({"reference_periods": bad})

    def test_unavailable_reason_reports_measured_count(self):
        features = json.loads((FIXTURES / "toronto_city_2020_12.json").read_text())["features"]
        records = normalize_features(features, {})
        item = climatology(records, "6158355", 12, 1996, 2025, 20)["variables"]["MEAN_TEMPERATURE"]
        self.assertEqual(item["status"], "unavailable")
        self.assertIn("1 of 20 required complete months in 1996-2025", item["unavailable_reason"])

    def test_snowfall_panel_reports_unavailability_without_amounts(self):
        features = json.loads((FIXTURES / "toronto_city_2020_12.json").read_text())["features"]
        records = normalize_features(features, {})
        climate = climatology(records, "6158355", 12, 1996, 2025, 20)
        panel = snowfall_panel(climate, records, "6158355")
        self.assertEqual(panel["status"], "unavailable")
        self.assertNotIn("value", panel)
        self.assertEqual(panel["conversion_from_precipitation"], "not used")
        if panel["usable_total_snow_days_in_record"] == 0:
            self.assertIn("inferred", panel["cause"])


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Store(self.root)
        self.body = (FIXTURES / "toronto_city_2020_12.json").read_bytes()

    def fetched(self, url, refresh=False, offline=False):
        if offline:
            return Store.fetch(self.store, url, offline=True)
        return self.store._archive(self.body, {"url": url, "final_url": url, "http_status": 200,
                                               "retrieved_at_utc": "2026-12-07T00:00:00+00:00", "headers": {}})

    def test_fresh_clone_requires_explicit_bootstrap(self):
        with self.assertRaisesRegex(RetrievalError, "--bootstrap"):
            history_page(self.store, URL, bootstrap=False)

    def test_bootstrap_fetches_then_reuses_offline(self):
        with patch.object(self.store, "fetch", side_effect=self.fetched) as fetch:
            body, source = history_page(self.store, URL, bootstrap=True)
        self.assertEqual(body, self.body)
        self.assertNotIn("imported_from_audit", source)
        self.assertEqual(fetch.call_count, 2)
        body, _ = history_page(self.store, URL, bootstrap=False)
        self.assertEqual(body, self.body)

    def test_corrupt_audit_is_never_replaced_by_fetch(self):
        path = self.root / "data/raw/audit/object"
        path.parent.mkdir(parents=True)
        path.write_bytes(self.body + b" ")
        write_json(self.root / "data/raw/audit/manifest.json", {URL: {
            "url": URL, "path": "data/raw/audit/object", "http_status": 200, "bytes": len(self.body),
            "sha256": hashlib.sha256(self.body).hexdigest(), "retrieved_at_utc": "x", "headers": {}}})
        with patch.object(self.store, "fetch") as fetch, self.assertRaises(RetrievalError):
            history_page(self.store, URL, bootstrap=True)
        fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
