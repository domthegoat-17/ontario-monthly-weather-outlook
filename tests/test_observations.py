"""Synthetic fixtures exercise missingness and calendar failure modes only."""

import calendar
import unittest

from awf.observations import climatology, monthly_summary, normalize_features


def feature(day, station="test", temperature=2, precipitation=0, snow=0, flag=None):
    return {"properties": {"CLIMATE_IDENTIFIER": station, "LOCAL_DATE": day,
                           "MEAN_TEMPERATURE": temperature, "TOTAL_PRECIPITATION": precipitation,
                           "TOTAL_SNOW": snow, "TOTAL_SNOW_FLAG": flag,
                           "SNOW_ON_GROUND": 3}}


class ObservationTests(unittest.TestCase):
    def test_duplicates_and_conflicts(self):
        row = feature("2020-02-01")
        self.assertEqual(len(normalize_features([row, row])), 4)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            normalize_features([row, feature("2020-02-01", temperature=3)])

    def test_bad_dates_and_date_components(self):
        with self.assertRaises(ValueError):
            normalize_features([feature("2019-02-29")])
        row = feature("2020-02-29")
        row["properties"]["LOCAL_MONTH"] = 3
        with self.assertRaises(ValueError):
            normalize_features([row])

    def test_trace_estimate_and_missing_are_distinct(self):
        rows = normalize_features([feature("2020-02-01", flag="T"),
                                   feature("2020-02-02", snow=1, flag="E"),
                                   feature("2020-02-03", snow=None),
                                   feature("2020-02-04", snow=7, flag="M")])
        snow = monthly_summary(rows, "test", 2020, 2, as_of="2020-02-04")["variables"]["TOTAL_SNOW"]
        self.assertIsNone(snow["value"])
        self.assertEqual(snow["partial_value"], 1)
        self.assertEqual(snow["missing_days"], 2)
        self.assertEqual(snow["trace_days"], 1)
        self.assertEqual(snow["estimated_days"], 1)
        self.assertEqual(snow["flags"], {"T": 1, "E": 1, "M": 1})

    def test_leap_month_future_filter_and_depth_mean(self):
        rows = normalize_features([feature(f"2020-02-{d:02d}", precipitation=1) for d in range(1, 30)])
        full = monthly_summary(rows, "test", 2020, 2)["variables"]
        self.assertEqual(full["TOTAL_PRECIPITATION"]["value"], 29)
        self.assertEqual(full["SNOW_ON_GROUND"]["value"], 3)
        partial = monthly_summary(rows, "test", 2020, 2, "2020-02-02")["variables"]["TOTAL_PRECIPITATION"]
        self.assertEqual(partial["value"], 2)
        self.assertTrue(partial["complete"])
        self.assertFalse(partial["complete_calendar_month"])
        before = monthly_summary(rows, "test", 2020, 2, "2020-01-31")["variables"]["TOTAL_PRECIPITATION"]
        self.assertIsNone(before["value"])

    def test_invalid_values_units_and_flags(self):
        rows = normalize_features([feature("2020-01-01", temperature=float("nan"), precipitation=-1, flag="A")])
        by_var = {r["variable"]: r for r in rows}
        self.assertEqual(by_var["MEAN_TEMPERATURE"]["quality"], "invalid")
        self.assertIsNone(by_var["TOTAL_PRECIPITATION"]["value"])
        self.assertEqual(by_var["TOTAL_SNOW"]["quality"], "unsupported_flag")
        with self.assertRaisesRegex(ValueError, "unit"):
            normalize_features([], {"units": {"MEAN_TEMPERATURE": "K"}})

    def test_climatology_uses_complete_months_without_station_join(self):
        features = [feature(f"{year}-02-{d:02d}", temperature=year - 2000)
                    for year in range(2000, 2003)
                    for d in range(1, calendar.monthrange(year, 2)[1] + 1)]
        features = [f for f in features if f["properties"]["LOCAL_DATE"] != "2001-02-15"]
        features.append(feature("2001-02-15", station="other"))
        rows = normalize_features(features)
        result = climatology(rows, "test", 2, 2000, 2002, min_years=2)["variables"]
        temp = result["MEAN_TEMPERATURE"]
        self.assertEqual(temp["years"], [2000, 2002])
        self.assertEqual(temp["mean"], 1)
        self.assertAlmostEqual(temp["q10"], .2)
        self.assertEqual(temp["history_status"], "unverified")
        self.assertFalse(temp["transfer_to_other_station"])
        self.assertEqual(result["TOTAL_SNOW"]["category_frequencies"], {"below": 0, "near": 1, "above": 0})
        unavailable = climatology(rows, "test", 2, 2000, 2002, min_years=3)["variables"]["MEAN_TEMPERATURE"]
        self.assertEqual(unavailable["status"], "unavailable")
        self.assertIsNone(unavailable["mean"])


if __name__ == "__main__":
    unittest.main()
