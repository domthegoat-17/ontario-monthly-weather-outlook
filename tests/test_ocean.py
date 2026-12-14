"""Tests for water temperature data (awf/ocean.py) and its use in the web and residual learner."""

import math
import unittest
from datetime import date, timedelta

import numpy as np

from awf import ocean, residual, weather_graph


def synthetic_lake(first=1995, last=2026, warm_day=None, warm_by=0.0, seed=0):
    """Seasonal lake temperatures with noise; optionally one unusually warm day."""
    rng = np.random.default_rng(seed)
    out = {}
    d = date(first, 1, 1)
    while d <= date(last, 12, 31):
        doy = d.timetuple().tm_yday
        out[d] = 10 - 8 * math.cos(2 * math.pi * (doy - 30) / 365.25) + rng.normal(0, 0.6)
        if d == warm_day:
            out[d] += warm_by
        d += timedelta(days=1)
    return out


class Parsing(unittest.TestCase):
    def test_glsea_rows_are_days_and_columns_are_years(self):
        text = (",1995,1996,1997\n"
                "1,3.1,2.9,\n"
                "60,1.5,1.4,1.6\n"
                "366,,4.49,\n")
        out = ocean.parse_glsea(text)
        self.assertEqual(out[date(1995, 1, 1)], 3.1)
        self.assertNotIn(date(1997, 1, 1), out)                  # empty cell is missing, not zero
        self.assertEqual(out[date(1996, 2, 29)], 1.4)             # day 60 of a leap year
        self.assertEqual(out[date(1995, 3, 1)], 1.5)
        self.assertEqual(out[date(1996, 12, 31)], 4.49)           # day 366 exists only in leap years
        self.assertEqual(len([d for d in out if d.year == 1995 and d.month == 12]), 0)

    def test_monthly_index_reads_both_layouts_and_drops_missing(self):
        ncei = (" ERSST PDO Index:\n Year   Jan   Feb   Mar   Apr   May   Jun   Jul   Aug   Sep   Oct   Nov   Dec\n"
                "2025  -1.10 -1.20 -0.90 -1.00 -1.40 -1.80 -2.00 -2.10 -1.90 -1.70 -1.50 -1.30\n"
                "2026  -1.00 -0.80  99.99 99.99 99.99 99.99 99.99 99.99 99.99 99.99 99.99 99.99\n")
        psl = (" 1856 2026\n 2026   0.301   0.282 -99.990 -99.990 -99.990 -99.990 -99.990 -99.990 -99.990 -99.990 -99.990 -99.990\n"
               "  -99.99\n  AMO unsmoothed from the Kaplan SST V2\n")
        a, b = ocean.parse_monthly_index(ncei), ocean.parse_monthly_index(psl)
        self.assertEqual(a[(2025, 7)], -2.0); self.assertEqual(a[(2026, 2)], -0.8); self.assertNotIn((2026, 3), a)
        self.assertEqual(b, {(2026, 1): 0.301, (2026, 2): 0.282})

    def test_missing_files_mean_unknown_not_zero(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            data = ocean.load(tmp)
        self.assertEqual(data["PDO"], {}); self.assertTrue(all(v == {} for v in data["lakes"].values()))


class Geometry(unittest.TestCase):
    def test_cities_get_their_obvious_lake(self):
        self.assertEqual(ocean.nearest_lake(43.667, -79.4)[0], "ontario")       # Toronto
        self.assertEqual(ocean.nearest_lake(48.369, -89.327)[0], "superior")    # Thunder Bay
        self.assertEqual(ocean.nearest_lake(42.276, -82.955)[0], "st_clair")    # Windsor
        self.assertEqual(ocean.nearest_lake(42.999, -82.309)[0], "huron")       # Sarnia
        self.assertGreater(ocean.nearest_lake(45.383, -75.717)[1], 100)        # Ottawa is inland


class Causality(unittest.TestCase):
    def test_lake_anomaly_ignores_later_years(self):
        lake = synthetic_lake()
        day = date(2020, 7, 1)
        before = ocean.LakeClimatology({"erie": lake}).anomaly("erie", day)
        changed = dict(lake)
        for d in changed:
            if d.year >= 2021:
                changed[d] += 5.0
        after = ocean.LakeClimatology({"erie": changed}).anomaly("erie", day)
        self.assertTrue(np.allclose(before, after))

    def test_too_little_history_is_unknown(self):
        lake = synthetic_lake(first=2022)
        v, a, z = ocean.LakeClimatology({"erie": lake}).anomaly("erie", date(2024, 7, 1))
        self.assertTrue(np.isfinite(v)); self.assertTrue(np.isnan(a)); self.assertTrue(np.isnan(z))

    def test_warm_day_stands_out(self):
        warm = date(2015, 8, 10)
        lakes = {k: synthetic_lake(warm_day=warm, warm_by=4.0, seed=i) for i, k in enumerate(ocean.BIG_LAKES)}
        z = ocean.whole_record_z(lakes)
        self.assertGreater(z[warm], 3)
        self.assertLess(abs(z[date(2015, 8, 20)]), 3)

    def test_monthly_index_is_two_months_behind(self):
        idx = {(2025, 11): 1.0, (2026, 1): 2.0}
        self.assertEqual(ocean.monthly_lagged(idx, date(2026, 3, 15)), 2.0)
        self.assertEqual(ocean.monthly_lagged(idx, date(2026, 1, 2)), 1.0)
        self.assertTrue(np.isnan(ocean.monthly_lagged(idx, date(2026, 5, 1))))


class WebDrivers(unittest.TestCase):
    def seed(self, sid):
        return next(d for d in weather_graph.SEED if d["id"] == sid)

    def test_lake_and_monthly_ocean_drivers_prime(self):
        idx = {"LAKES": {date(2020, 8, 8): 1.4, date(2020, 8, 9): 0.2}, "PDO": {(2021, 1): 1.6}, "AMO": {}}
        self.assertTrue(weather_graph.primed(self.seed("lakes_warm"), idx, date(2020, 8, 10))[0])
        self.assertFalse(weather_graph.primed(self.seed("lakes_cold"), idx, date(2020, 8, 10))[0])
        self.assertFalse(weather_graph.primed(self.seed("lakes_warm"), idx, date(2020, 8, 20))[0])   # outside window
        self.assertTrue(weather_graph.primed(self.seed("pdo_positive"), idx, date(2021, 1, 15))[0])
        self.assertFalse(weather_graph.covered(self.seed("amo_positive"), idx, date(2021, 7, 1)))      # no data: unknown

    def test_false_discovery_check_keeps_only_strong_pairs(self):
        stats = {("a", "heat"): {"p_bootstrap": 0.002}, ("b", "heat"): {"p_bootstrap": 0.04},
                 ("c", "cold"): {"p_bootstrap": 0.5}, ("d", "cold"): {"p_bootstrap": 0.9}, ("e", "cold"): None,
                 ("f", "cold"): {"p_bootstrap": None}}
        summary = weather_graph.benjamini_hochberg(stats, q=0.10)
        self.assertEqual(summary["pairs_tested"], 4)
        self.assertTrue(stats[("a", "heat")]["fdr_supported"])
        self.assertTrue(stats[("b", "heat")]["fdr_supported"])          # 0.04 <= 0.10 * 2 / 4
        self.assertFalse(stats[("c", "cold")]["fdr_supported"])


class UntestedIsExplicit(unittest.TestCase):
    def test_untested_pairs_are_marked_not_left_blank(self):
        r = weather_graph.untested_stat("no data")
        self.assertEqual((r["fdr_status"], r["fdr_supported"], r["p_bootstrap"], r["lift"]), ("untested", None, None, None))
        stats = {("a", "heat"): {"p_bootstrap": 0.001}, ("b", "heat"): {"p_bootstrap": None}, ("c", "cold"): None}
        s = weather_graph.benjamini_hochberg(stats)
        self.assertEqual((s["pairs_total"], s["pairs_tested"], s["pairs_untested"], s["pairs_supported"]), (3, 1, 2, 1))
        self.assertEqual(stats[("a", "heat")]["fdr_status"], "supported")


class ResidualExtras(unittest.TestCase):
    def test_extra_row_matches_feature_names_and_is_causal(self):
        ex = residual.Extras.__new__(residual.Extras)
        lakes = {k: synthetic_lake(seed=i) for i, k in enumerate(ocean.LAKES)}
        ex.ocean = {"lakes": lakes, "PDO": {(2025, 11): 0.5}, "AMO": {(2025, 11): 0.1}}
        ex.lakes = ocean.CityLakeFeatures(ex.ocean, [(43.667, -79.4)])
        ex.idx = {"LAKES": {}, "PDO": {}, "AMO": {}, "AO": {date(2026, 1, 9): -2.0}, "NAO": {}, "PNA": {}, "MJO": {},
                  "DATES": {k: {} for k in ("ssw", "volcanic", "typhoon_recurvature", "gulf_moisture", "arctic_sea_ice_low")},
                  "COVER": {k: (lambda a, b: True) for k in ("ssw", "volcanic", "typhoon_recurvature", "gulf_moisture", "arctic_sea_ice_low")}}
        ex.seeds = [d for d in weather_graph.SEED if d["id"] in residual.WEB_DRIVERS]
        ex._web = {}
        row = ex.row(date(2026, 1, 12), 0, np.array([-3.0, -2.0, -4.0]))
        self.assertEqual(len(row), len(residual.OCEAN) + len(residual.WEB))
        named = dict(zip(residual.OCEAN + residual.WEB, row))
        self.assertEqual(named["pdo"], 0.5)                                     # November for a January issue
        self.assertAlmostEqual(named["lake_minus_air_c"], named["lake_temp_c"] + 3.0)
        self.assertEqual(named["lake_temp_c"], lakes["ontario"][date(2026, 1, 10)])   # two days before issue
        self.assertEqual(named["web_ao_negative"], 1.0)                         # AO on issue - 3 is inside the window
        self.assertTrue(np.isnan(named["web_lakes_warm"]))                      # no lake index here: unknown


if __name__ == "__main__":
    unittest.main()
