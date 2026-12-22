"""Tests for the weather web layer: NOAA driver parsing and dated drivers."""

import unittest
from datetime import date

from research import noaa_drivers, weather_graph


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


if __name__ == "__main__":
    unittest.main()
