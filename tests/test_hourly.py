"""Hourly forecast and farm measures. Synthetic values only."""

import json
import math
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from awf import farm, hourly
from awf.sources.model_forecasts import LIVE_DIR, MODELS

START = datetime(2026, 7, 6, 6, tzinfo=timezone.utc)
TIMES = [START + timedelta(hours=i) for i in range(9 * 24)]


def wave(i, top, bottom):
    return (top + bottom) / 2 + (top - bottom) / 2 * math.sin(2 * math.pi * (i % 24 - 6) / 24)


def block(**names):
    out = {"time": [t.strftime("%Y-%m-%dT%H:%M") for t in TIMES]}
    for name, f in names.items():
        for m in MODELS:
            out[f"{name}_{m}"] = [f(i) for i in range(len(TIMES))]
    return out


def leads(high, low):
    return [{"valid_date": str(START.date() + timedelta(days=k)), "tmax_c": high + k, "tmin_c": low + k, "source": "awf_v2"} for k in range(8)]


MODEL = block(temperature_2m=lambda i: wave(i, 25, 15), precipitation=lambda i: 1.0 if i == 30 else 0.0)
EXTRA = block(dew_point_2m=lambda i: 14.0, wind_speed_10m=lambda i: 10.0, wind_gusts_10m=lambda i: 25.0, snowfall=lambda i: 0.0)


class Hourly(unittest.TestCase):
    def test_hours_agree_with_the_published_high_and_low(self):
        out = hourly.city(MODEL, EXTRA, leads(30, 18), START)
        for k in range(1, 6):
            day = out["temp"][24 * k:24 * k + 24]
            self.assertAlmostEqual(max(day), 30 + k, delta=0.3)
            self.assertAlmostEqual(min(day), 18 + k, delta=0.8)

    def test_no_jump_between_days(self):
        out = hourly.city(MODEL, EXTRA, [dict(l, tmax_c=l["tmax_c"] + 6 * (k % 2), tmin_c=l["tmin_c"] + 6 * (k % 2)) for k, l in enumerate(leads(24, 14))], START)
        self.assertLess(max(abs(b - a) for a, b in zip(out["temp"], out["temp"][1:])), 4.5)

    def test_humidity_follows_the_corrected_temperature(self):
        self.assertEqual(hourly.humidity(20, 20), 100)
        self.assertAlmostEqual(hourly.humidity(25, 14), 50.5, delta=1)
        self.assertGreater(hourly.humidity(20, 14), hourly.humidity(30, 14))

    def test_missing_humidity_and_wind_leave_the_rest(self):
        out = hourly.city(MODEL, None, leads(30, 18), START)
        self.assertEqual((set(out["rh"]), set(out["wind"])), ({None}, {None}))
        self.assertIsNotNone(out["temp"][5])
        self.assertEqual(out["models_wet"][30], 3)
        self.assertIsNone(farm.days(START, out)[1]["heat"])

    def test_one_silent_model_is_left_out_of_the_average(self):
        extra = dict(EXTRA); extra[f"wind_gusts_10m_{MODELS[1]}"] = [None] * len(TIMES); del extra[f"snowfall_{MODELS[0]}"]
        out = hourly.city(MODEL, extra, leads(30, 18), START)
        self.assertEqual((out["gust"][0], out["snow"][0]), (25.0, 0.0))

    def build(self, root, sources, **kw):
        stations = [{"id": k, "lat": 43.0, "lon": -80.0} for k in sources]
        for k in sources:
            (root / LIVE_DIR).mkdir(parents=True, exist_ok=True)
            (root / LIVE_DIR / f"{k}_2026-07-06.json").write_text(json.dumps({"station_identifier": k, "response": {"hourly": MODEL}}))
        forecasts = [{"station_identifier": k, "leads": [dict(l, source=s) for l in leads(30, 18)]} for k, s in sources.items()]
        return hourly.build(root, stations, forecasts, date(2026, 7, 6), START + timedelta(hours=5, minutes=20), **kw)

    def test_build_survives_a_failed_request_and_skips_backup_cities(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("awf.sources.model_forecasts._download", side_effect=TimeoutError("down")):
                errors = self.build(Path(tmp), {"A": "awf_v2", "B": "statistical_fallback"})
            saved = hourly.load(tmp)
            self.assertEqual((len(errors), list(saved["cities"])), (1, ["A"]))
            self.assertEqual(saved["start_utc"], "2026-07-06T11:00:00+00:00")
            self.assertEqual(len(list((Path(tmp) / hourly.ARCHIVE_DIR).glob("*.json"))), 1)

    def test_error_reply_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch("awf.sources.model_forecasts._download", return_value={"error": True}):
            self.assertEqual(len(self.build(Path(tmp), {"A": "awf_v2"})), 1)


class Farm(unittest.TestCase):
    def hours(self, **kw):
        base = dict(temp=20.0, rh=60, rain=0.0, models_wet=0, snow=0.0, wind=10.0, gust=20.0)
        return {k: [v] * 72 for k, v in {**base, **kw}.items()}

    def test_heat_index_matches_the_published_table(self):
        self.assertAlmostEqual(farm.thi(22.2, 50), 68, delta=0.5)       # 72 F and 50%: where mild stress starts
        self.assertEqual([farm.heat_level(v) for v in (67.9, 68, 72, 80)], ["none", "mild", "moderate", "severe"])

    def test_calves(self):
        warm, cool, cold = (farm.days(START, self.hours(temp=t))[1]["cold"] for t in (16.0, 5.0, -10.0))
        self.assertEqual((warm["young_hours"], warm["milk_l"]), (0, 0))
        self.assertEqual((cool["young_hours"], cool["older_hours"], cool["milk_l"]), (24, 0, 0.7))
        self.assertEqual(cold["older_hours"], 24)
        self.assertAlmostEqual(cold["milk_l"], 1.65, delta=0.06)

    def test_spray_rules(self):
        state = lambda **kw: farm.spray_state(0, 9, self.hours(**kw))
        self.assertEqual(state(), "good")
        self.assertEqual(state(wind=20.0), "caution")
        for bad in (dict(wind=1.0), dict(wind=30.0), dict(models_wet=1), dict(temp=30.0, rh=30)):
            self.assertEqual(state(**bad), "no")
        self.assertIsNone(state(wind=None))
        soon = self.hours(); soon["models_wet"][2] = 1
        self.assertEqual(farm.spray_state(0, 9, soon), "no")

    def test_days_follow_ontario_dates_and_season(self):
        rows = farm.days(START, self.hours())
        self.assertEqual((rows[0]["date"], rows[0]["hours_covered"], rows[1]["hours_covered"]), ("2026-07-06", 22, 24))
        self.assertTrue(rows[1]["spray"]["in_season"])
        self.assertEqual(rows[1]["spray"]["good"], [[6, 20]])
        self.assertFalse(farm.days(datetime(2026, 12, 6, 6, tzinfo=timezone.utc), self.hours())[1]["spray"]["in_season"])


if __name__ == "__main__":
    unittest.main()
