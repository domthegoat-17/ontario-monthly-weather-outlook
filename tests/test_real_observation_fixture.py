"""Offline checks of a real historical extract, separate from synthetic tests."""

import hashlib
import json
import unittest
from datetime import datetime
from pathlib import Path


FIXTURES = Path(__file__).resolve().parent / "fixtures"


class RealObservationFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.provenance = json.loads((FIXTURES / "provenance.json").read_text())
        cls.raw = (FIXTURES / cls.provenance["fixture_file"]).read_bytes()
        cls.features = json.loads(cls.raw)["features"]

    def test_integrity_and_traceable_source(self):
        p = self.provenance
        self.assertEqual(hashlib.sha256(self.raw).hexdigest(), p["fixture_sha256"])
        self.assertEqual(len(self.raw), p["fixture_bytes"])
        self.assertFalse(p["synthetic"])
        self.assertEqual(p["source"]["http_status"], 200)
        self.assertTrue(p["source"]["url"].startswith("https://api.weather.gc.ca/collections/climate-daily/items?"))
        self.assertRegex(p["source"]["sha256"], r"^[0-9a-f]{64}$")
        self.assertIsNotNone(datetime.fromisoformat(p["source"]["retrieved_at_utc"]).tzinfo)

    def test_complete_unique_source_dates_and_station(self):
        self.assertEqual(len(self.features), 31)
        dates = [f["properties"]["LOCAL_DATE"] for f in self.features]
        self.assertEqual(dates, [f"2020-12-{day:02} 00:00:00" for day in range(1, 32)])
        self.assertEqual(len({f["id"] for f in self.features}), 31)
        self.assertEqual({f["properties"]["CLIMATE_IDENTIFIER"] for f in self.features}, {"6158355"})

    def test_missing_snow_is_preserved_and_not_zero_filled(self):
        properties = [f["properties"] for f in self.features]
        self.assertTrue(all(p["TOTAL_SNOW"] is None for p in properties))
        self.assertEqual(sum(p["SNOW_ON_GROUND"] is not None for p in properties), 8)
        for p in properties:
            for variable in self.provenance["units"]:
                self.assertIn(variable + "_FLAG", p)
        self.assertEqual(sum(p["MEAN_TEMPERATURE"] is not None for p in properties), 31)
        self.assertEqual(sum(p["TOTAL_PRECIPITATION"] is not None for p in properties), 31)


if __name__ == "__main__":
    unittest.main()
