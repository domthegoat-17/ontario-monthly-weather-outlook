"""Tests for the weather web layer: NOAA driver parsing, dated drivers, LLM claims, retune guard."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from awf import claims, noaa_drivers, retune, weather_graph


class NoaaParsing(unittest.TestCase):
    def test_ssw_table_uses_median_reanalysis_date(self):
        page = ("<html><body>Event Name NCEP-NCAR CORe ERA5 ENSO QBO 50mb "
                "JAN 2019 1-Jan-19 2-Jan-19 2-Jan-19 N E FEB 2023 16-Feb-23 **** 17-Feb-23 L W</body></html>")
        out = noaa_drivers.parse_ssw(page)
        self.assertEqual(sorted(out), [date(2019, 1, 2), date(2023, 2, 17)])
        self.assertEqual(out[date(2019, 1, 2)]["reanalyses"], 3)

    def test_sea_ice_low_years_are_lowest_decile_to_date(self):
        rows = "year, mo,source_dataset, region, extent,   area\n" + "".join(
            f"{1979 + k},  9, X, N, {7.5 - 0.01 * k:.2f}, 4.0\n" for k in range(15)) + "1994,  9, X, N, 8.00, 4.0\n"
        out = noaa_drivers.parse_sea_ice(rows)
        self.assertIn(date(1993, 9, 30), out)       # newest and lowest so far
        self.assertNotIn(date(1994, 9, 30), out)    # high extent

    def test_point_in_polygon(self):
        square = [(40, -82), (40, -78), (46, -78), (46, -82)]
        self.assertTrue(noaa_drivers._point_in(square, 43.7, -79.4))
        self.assertFalse(noaa_drivers._point_in(square, 48.4, -89.3))


class DatedDrivers(unittest.TestCase):
    def test_dates_inside_the_window_prime_the_driver(self):
        driver = {"id": "ssw", "index": "DATES", "window": [7, 40]}
        idx = {"DATES": {"ssw": {date(2021, 1, 5): {"event": "JAN 2021"}}}, "COVER": {"ssw": lambda a, b: True}}
        met, values, lag = weather_graph.primed(driver, idx, date(2021, 2, 10))
        self.assertTrue(met); self.assertEqual(lag, 36); self.assertEqual(values[0][0], "2021-01-05")
        self.assertFalse(weather_graph.primed(driver, idx, date(2021, 1, 8))[0])     # only 3 days later
        self.assertFalse(weather_graph.primed(driver, idx, date(2021, 3, 1))[0])     # 55 days later


class FakeProvider(claims.ChatProvider):
    def __init__(self, reply):
        self.reply, self.calls = reply, 0

    def complete(self, system, user):
        self.calls += 1
        return json.dumps(self.reply), {"prompt_tokens": 10, "completion_tokens": 5}


class Claims(unittest.TestCase):
    TEXT = ("A strongly negative Arctic Oscillation allowed Arctic air to plunge into the Great Lakes during late January. "
            "Elsewhere it was mild.")

    def test_quote_must_appear_in_the_article(self):
        good = {"cause": "negative AO", "cause_id": "ao_negative", "effect": "cold", "effect_kind": "cold",
                "regions": ["Great Lakes"], "start": "2019-01-20", "end": None, "relation": "caused",
                "quote": "A strongly negative Arctic Oscillation allowed Arctic air to plunge into the Great Lakes"}
        invented = dict(good, quote="The polar vortex collapsed and buried Toronto under two metres of snow")
        kept, dropped = claims.validate([good, invented, "junk"], self.TEXT)
        self.assertEqual(len(kept), 1); self.assertEqual(dropped, 2)

    def test_unknown_labels_are_normalised(self):
        c = {"cause": "x", "cause_id": "made_up", "effect": "y", "effect_kind": "weird", "regions": ["Ohio", 5],
             "relation": "proved", "quote": "Arctic air to plunge into the Great Lakes during late January"}
        kept, _ = claims.validate([c], self.TEXT)
        self.assertEqual((kept[0]["cause_id"], kept[0]["effect_kind"], kept[0]["relation"], kept[0]["regions"]),
                         ("other", "other", "associated", ["Ohio"]))

    def test_each_document_is_sent_once_and_budget_is_respected(self):
        reply = {"claims": [{"cause": "negative AO", "cause_id": "ao_negative", "effect": "cold", "effect_kind": "cold",
                             "regions": ["Great Lakes"], "relation": "caused",
                             "quote": "negative Arctic Oscillation allowed Arctic air to plunge into the Great Lakes"}]}
        docs = [{"id": f"d{k}", "url": "u", "period": "2019-01", "text": self.TEXT + str(k)} for k in range(3)]
        with tempfile.TemporaryDirectory() as tmp:
            p = FakeProvider(reply)
            r1 = claims.extract(Path(tmp), p, docs, max_docs=2, log=lambda m: None)
            r2 = claims.extract(Path(tmp), p, docs, max_docs=5, log=lambda m: None)
            self.assertEqual((r1["documents_sent"], r2["documents_sent"], p.calls), (2, 1, 3))
            self.assertEqual(len(claims.load_claims(Path(tmp))), 3)

    def test_no_key_means_no_provider(self):
        cfg = dict(claims.DEFAULT_CONFIG, api_key_env="AWF_TEST_KEY_THAT_IS_NOT_SET")
        self.assertIsNone(claims.provider_from_config(cfg))


class Retune(unittest.TestCase):
    def test_approve_refuses_a_stale_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.json"
            path.write_text(json.dumps({"fresh": False}))
            with self.assertRaises(SystemExit):
                retune.approve(Path(tmp), path)


if __name__ == "__main__":
    unittest.main()
