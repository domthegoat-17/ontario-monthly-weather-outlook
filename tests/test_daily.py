"""Tests for the adaptive daily track.

Synthetic arrays below are TEST-ONLY generated series used to check causality and
bookkeeping. They are never written to production data directories and are not weather.
"""

import json
import tempfile
import unittest
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from awf import adaptive, daily, daily_sources
from awf.daily_sources import DailyData, blocks, parse_cli, parse_eccc, parse_ghcnd

FIXTURES = Path(__file__).parent / "fixtures"


class SourceParsing(unittest.TestCase):
    def test_real_cli_report(self):
        text = json.loads((FIXTURES / "nws_cli_msp_20261207.json").read_text(encoding="utf-8"))["productText"]
        day, values = parse_cli(text)
        self.assertEqual(day, date(2026, 12, 7))
        self.assertEqual(values["TMAX"], 7.2)   # 45 F
        self.assertEqual(values["TMIN"], -3.3)  # 26 F
        self.assertEqual(values["PRCP"], 0.0)

    def test_same_day_cli_report_rejected(self):
        text = json.loads((FIXTURES / "nws_cli_msp_20261207.json").read_text(encoding="utf-8"))["productText"]
        self.assertIsNone(parse_cli(text.replace("YESTERDAY", "TODAY")))

    def test_blocks_are_contiguous_and_stable(self):
        today = date(2026, 12, 8)
        b = blocks(date(2000, 1, 1), today)
        self.assertEqual(b[0][0], date(2000, 1, 1))
        self.assertEqual(b[-1][1], today)
        for (s1, e1, _), (s2, _, _) in zip(b, b[1:]):
            self.assertEqual(e1 + timedelta(days=1), s2)
        self.assertEqual(b[:5], blocks(date(2000, 1, 1), date(2026, 12, 20))[:5])
        self.assertTrue(b[-1][2] and not b[0][2])

    def test_ghcnd_rejects_failed_quality_flag_and_converts_snow(self):
        # Synthetic CSV in the documented NCEI layout (test-only).
        body = ('"STATION","DATE","LATITUDE","LONGITUDE","NAME","PRCP","PRCP_ATTRIBUTES","SNOW","SNOW_ATTRIBUTES",'
                '"SNWD","SNWD_ATTRIBUTES","TMAX","TMAX_ATTRIBUTES","TMIN","TMIN_ATTRIBUTES"\n'
                '"X1","2020-01-01","45","-93","T","2.0",",,W","30",",,W","0",",,W","5.0",",,W","-1.0",",I,W"\n').encode()
        rows, meta = parse_ghcnd(body, "X1", date(2020, 1, 1), date(2020, 1, 1))
        v = rows[date(2020, 1, 1)]
        self.assertEqual(v["SNOW"], 3.0)
        self.assertNotIn("TMIN", v)  # qflag I means failed internal consistency
        self.assertEqual(meta["lat"], 45.0)

    def test_eccc_drops_unaccepted_flags(self):
        page = {"type": "FeatureCollection", "numberMatched": 1, "features": [{"properties": {
            "CLIMATE_IDENTIFIER": "1", "LOCAL_DATE": "2020-01-01 00:00:00", "MAX_TEMPERATURE": 3.0,
            "MAX_TEMPERATURE_FLAG": None, "MIN_TEMPERATURE": -2.0, "MIN_TEMPERATURE_FLAG": "M",
            "TOTAL_PRECIPITATION": 4.0, "TOTAL_PRECIPITATION_FLAG": "A", "TOTAL_SNOW": 0.0,
            "TOTAL_SNOW_FLAG": "T", "SNOW_ON_GROUND": None, "SNOW_ON_GROUND_FLAG": None}}]}
        rows = parse_eccc(json.dumps(page).encode(), "1", date(2020, 1, 1), date(2020, 1, 1))
        self.assertEqual(rows[date(2020, 1, 1)], {"TMAX": 3.0, "SNOW": 0.0})

    def test_preliminary_never_overrides_quality_controlled(self):
        d = DailyData([{"id": "A"}], date(2020, 1, 1), date(2020, 1, 3))
        d.put("A", {date(2020, 1, 1): {"TMAX": 1.0}})
        d.put("A", {date(2020, 1, 1): {"TMAX": 9.0}, date(2020, 1, 2): {"TMAX": 2.0}}, preliminary=True)
        self.assertEqual(d.values[0, 0, 0], 1.0)
        self.assertTrue(d.preliminary[1, 0])
        d.put("A", {date(2020, 1, 2): {"TMAX": 2.5}})
        self.assertEqual(d.values[1, 0, 0], 2.5)
        self.assertFalse(d.preliminary[1, 0])


def synthetic(n_days=3000, seed=1):
    """Test-only generated series with a seasonal cycle and an advecting anomaly."""
    rng = np.random.default_rng(seed)
    stations = [{"id": f"U{k}", "role": "upstream", "label": f"U{k}", "lat": 45, "lon": -90 - k} for k in range(4)]
    stations += [{"id": "T0", "role": "target", "label": "T0", "lat": 44, "lon": -80},
                 {"id": "T1", "role": "target", "label": "T1", "lat": 46, "lon": -79}]
    start = date(2000, 1, 1)
    d = DailyData(stations, start, start + timedelta(days=n_days - 1))
    doy = np.arange(n_days) % 365
    wave = np.zeros(n_days + 10)
    for t in range(1, n_days + 10):
        wave[t] = 0.7 * wave[t - 1] + rng.normal(0, 3)
    for s in range(6):
        lag = 2 if s >= 4 else 0
        base = 8 - 14 * np.cos(2 * np.pi * doy / 365)
        anomaly = wave[10 - lag:10 - lag + n_days] + rng.normal(0, 1, n_days)
        d.values[:, s, 0] = base + 5 + anomaly
        d.values[:, s, 1] = base - 5 + anomaly
        d.values[:, s, 2] = np.where(rng.random(n_days) < 0.3, rng.exponential(4, n_days), 0.0)
    d.values[rng.random(d.values.shape) < 0.03] = np.nan
    return d, stations


SMALL = replace(adaptive.Settings(), basis_start=date(2000, 1, 1), basis_end=date(2002, 12, 31),
                burn_in_start=date(2000, 6, 1), n_components=4, analogs=20)


class Causality(unittest.TestCase):
    def test_future_data_cannot_change_an_issued_forecast(self):
        data, stations = synthetic()
        issue = date(2006, 3, 15)
        row = data.index(issue)
        prep = adaptive.prepare(data, stations, SMALL)
        res = adaptive.run(prep, SMALL, end_row=row)
        before = adaptive.physical(prep, res, row)
        changed = DailyData(stations, data.start, data.end)
        changed.values = data.values.copy()
        changed.values[row + 1:] += 25.0  # perturb everything after the issue day
        prep2 = adaptive.prepare(changed, stations, SMALL)
        res2 = adaptive.run(prep2, SMALL, end_row=row)
        after = adaptive.physical(prep2, res2, row)
        self.assertEqual(before, after)

    def test_climatology_edition_uses_only_prior_years(self):
        data, stations = synthetic()
        prep = adaptive.prepare(data, stations, SMALL)
        changed = DailyData(stations, data.start, data.end)
        changed.values = data.values.copy()
        changed.values[data.index(date(2006, 1, 1)):] += 10.0
        prep2 = adaptive.prepare(changed, stations, SMALL)
        r = data.index(date(2005, 7, 1))
        np.testing.assert_allclose(prep.mu_same[r], prep2.mu_same[r])

    def test_upstream_signal_is_learned(self):
        data, stations = synthetic(n_days=3600)
        prep = adaptive.prepare(data, stations, SMALL)
        res = adaptive.run(prep, SMALL)
        from awf.daily_eval import score
        sc = score(prep, res, date(2006, 1, 1), date(2009, 6, 30))
        lead1 = sc["variables"]["TMAX"][0]
        self.assertGreater(lead1["mae_skill_vs_climatology"], 0.2)
        self.assertGreater(lead1["mae_skill_vs_persistence"], 0.0)


    def test_added_city_outside_patterns_leaves_other_forecasts_unchanged(self):
        data, stations = synthetic()
        row = 2500
        prep = adaptive.prepare(data, stations, SMALL)
        before = adaptive.physical(prep, adaptive.run(prep, SMALL, end_row=row), row)
        extra = stations + [{"id": "N0", "role": "target", "label": "N0", "lat": 43, "lon": -81, "patterns": False}]
        bigger = DailyData(extra, data.start, data.end)
        bigger.values[:, :len(stations)] = data.values
        bigger.values[:, -1] = data.values[:, -1] + 1.0
        prep2 = adaptive.prepare(bigger, extra, SMALL)
        np.testing.assert_allclose(prep.pcs, prep2.pcs)
        res2 = adaptive.run(prep2, SMALL, end_row=row, keep_state=True)
        after = adaptive.physical(prep2, res2, row)
        self.assertEqual(before, after[:len(before)])
        self.assertEqual(len(after), len(before) + 1)
        for a in adaptive.attribution(prep2, res2, row, SMALL):
            total = a["season_and_intercept"] + a["own_recent_anomaly"] + a["network_total"]
            self.assertAlmostEqual(total, a["regression_member_anomaly"], places=9)
            self.assertEqual([s["contribution"] for s in a["stations"] if s["id"] == "N0"], [0.0])

    def test_upstream_station_made_target_leaves_other_forecasts_unchanged(self):
        data, stations = synthetic()
        row = 2500
        prep = adaptive.prepare(data, stations, SMALL)
        before = adaptive.physical(prep, adaptive.run(prep, SMALL, end_row=row), row)
        promoted = [dict(s, role="target") if s["id"] == "U1" else s for s in stations]
        prep2 = adaptive.prepare(data, promoted, SMALL)
        np.testing.assert_allclose(prep.pcs, prep2.pcs)
        after = adaptive.physical(prep2, adaptive.run(prep2, SMALL, end_row=row), row)
        by_id = {p["station_identifier"]: p for p in after}
        for p in before:
            self.assertEqual(p, by_id[p["station_identifier"]])
        self.assertIn("U1", by_id)

    def test_attribution_sums_to_regression_forecast(self):
        data, stations = synthetic()
        prep = adaptive.prepare(data, stations, SMALL)
        row = 2500
        res = adaptive.run(prep, SMALL, end_row=row, keep_state=True)
        for a in adaptive.attribution(prep, res, row, SMALL):
            total = a["season_and_intercept"] + a["own_recent_anomaly"] + a["network_total"]
            self.assertAlmostEqual(total, a["regression_member_anomaly"], places=9)
        j = 0
        expected = res["rls"][row, 0, j, 0] * res["target_sd"][0][row, j, 0]
        self.assertAlmostEqual(adaptive.attribution(prep, res, row, SMALL)[j]["regression_member_anomaly"], expected, places=9)


class Archive(unittest.TestCase):
    def test_rerun_reuses_archived_issue_and_first_issue_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue = {"anchor_date": "2020-01-01", "issued_at_utc": "2020-01-02T10:00:00+00:00",
                     "forecasts": [{"station_identifier": "A", "leads": [
                         {"lead_days": 1, "valid_date": "2020-01-02", "tmax_c": 1.0, "tmax_climatology_c": 0.0}]}]}
            p1 = daily.archive_forecast(Path(tmp), issue)
            p2 = daily.archive_forecast(Path(tmp), dict(issue, issued_at_utc="2020-01-03T10:00:00+00:00"))
            self.assertEqual(p1, p2)
            later = json.loads(json.dumps(issue)); later["issued_at_utc"] = "2020-01-04T10:00:00+00:00"
            later["forecasts"][0]["leads"][0]["tmax_c"] = 5.0
            daily.archive_forecast(Path(tmp), later)
            d = DailyData([{"id": "A"}], date(2020, 1, 1), date(2020, 1, 3))
            d.put("A", {date(2020, 1, 2): {"TMAX": 2.0}})
            pro = daily.prospective(Path(tmp), d, [{"id": "A"}])
            self.assertEqual(pro["cases"], 1)
            self.assertEqual(pro["recent_cases"][0]["tmax_error"], -1.0)


class Separation(unittest.TestCase):
    def test_monthly_pipeline_does_not_import_daily_track(self):
        source = (Path(__file__).parents[1] / "awf/pipeline.py").read_text(encoding="utf-8")
        for name in ("adaptive", "daily", "dashboard"):
            self.assertNotIn(f"from .{name}", source)



class NetworkConfig(unittest.TestCase):
    def test_every_target_has_a_listed_region(self):
        config = daily_sources.load_network(Path(__file__).resolve().parents[1])
        targets = [s for s in config["stations"] if s["role"] == "target"]
        self.assertGreaterEqual(len(targets), 50)
        names = [r["name"] for r in config["regions"]]
        for s in targets:
            self.assertIn(s.get("region"), names, s["label"])
        self.assertEqual(sorted(daily_sources.city_order(config)), sorted(s["id"] for s in targets))
        self.assertEqual(len({s["label"] for s in targets}), len(targets))


if __name__ == "__main__":
    unittest.main()
