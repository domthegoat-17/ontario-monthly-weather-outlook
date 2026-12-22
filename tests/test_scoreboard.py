"""Tests for the accuracy scoreboard.

The arrays and forecasts below are TEST-ONLY values used to check bookkeeping. They are
written to temporary folders only and are not weather.
"""

import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from awf.scoring import scoreboard
from awf.sources.storage import write_json

STATIONS = [{"id": "A1", "label": "Alpha", "name": "ALPHA", "lat": 44.0, "lon": -79.0, "role": "target", "source": "eccc"},
            {"id": "B2", "label": "Beta", "name": "BETA", "lat": 45.0, "lon": -76.0, "role": "target", "source": "eccc"}]
START = date(2026, 1, 1)


def lead(day, L, awf, gem, ecmwf, gfs, clim=0.0, source="awf_v2", pop=0.5):
    return {"lead_days": L, "valid_date": str(day + timedelta(days=L)), "source": source,
            "tmax_c": awf, "tmin_c": awf - 5, "tmax_climatology_c": clim, "tmin_climatology_c": clim - 5,
            "gem_seamless_tmax_c": gem, "gem_seamless_tmin_c": gem - 5, "ecmwf_ifs025_tmax_c": ecmwf, "ecmwf_ifs025_tmin_c": ecmwf - 5,
            "gfs_seamless_tmax_c": gfs, "gfs_seamless_tmin_c": gfs - 5, "statistical_tmax_c": awf + 1, "statistical_tmin_c": awf - 4,
            "pop": pop, "pop_climatology": 0.3, "statistical_pop": 0.4}


class Scoreboard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        write_json(self.root / "config/daily_network.json", {"schema_version": "t", "stations": STATIONS})
        n = 40
        values = np.full((n, 2, 5), np.nan)
        values[:, :, 0] = 10.0          # observed max: 10 everywhere
        values[:, :, 1] = 5.0
        values[:, :, 2] = 2.0           # precipitation >= 1 mm every day
        prelim = np.zeros((n, 2), bool)
        prelim[5, 1] = True             # Beta on day 5 is preliminary
        (self.root / "data/daily").mkdir(parents=True)
        np.savez(self.root / "data/daily/observations.npz", values=values, preliminary=prelim,
                 stations=np.array(["A1", "B2"]), start=str(START), end=str(START + timedelta(days=n - 1)))

    def tearDown(self):
        self.tmp.cleanup()

    def issue(self, day, forecasts, issued="2026-01-01T12:00:00+00:00", tag="x"):
        write_json(self.root / scoreboard.ARCHIVE / f"{day}_{tag}.json",
                   {"issue_date": str(day), "issued_at_utc": issued, "model": "awf_v2", "forecasts": forecasts})

    def test_paired_scores_and_first_issue_rule(self):
        for k in range(5, 25):     # valid days 6-25, clear of the preliminary day 5
            d = START + timedelta(days=k)
            pts = [{"station_identifier": "A1", "leads": [lead(d, 1, 11.0, 12.0, 13.0, 8.0)]},
                   {"station_identifier": "B2", "leads": [lead(d, 1, 9.5, 12.0, 13.0, 8.0)]}]
            self.issue(d, pts)
        # A later rerun of day 0 with a perfect forecast must not replace the first issue.
        d0 = START + timedelta(days=5)
        self.issue(d0, [{"station_identifier": "A1", "leads": [lead(d0, 1, 10.0, 10.0, 10.0, 10.0)]}],
                   issued="2026-01-01T18:00:00+00:00", tag="rerun")
        board = scoreboard.build(self.root)
        T = board["live"]["variables"]["tmax"]["by_lead"][1]
        self.assertEqual(T["n"], 40)
        self.assertAlmostEqual(T["sources"]["awf"]["mae"], 0.75)        # (1 + 0.5) / 2
        self.assertAlmostEqual(T["sources"]["gem_seamless"]["mae"], 2.0)
        self.assertAlmostEqual(T["sources"]["gfs_seamless"]["mae"], 2.0)
        self.assertAlmostEqual(T["sources"]["consensus"]["mae"], 1.0)   # mean(12, 13, 8) = 11
        self.assertAlmostEqual(T["sources"]["awf"]["bias"], 0.25)
        self.assertEqual(T["best_rival"], "consensus")
        # Twenty days hold too few independent spells for an interval, so no firm claim.
        self.assertEqual(T["verdict"], "ahead_not_sure")
        self.assertIsNone(T["sources"]["consensus"]["awf_minus_mae_ci95"])
        self.assertEqual(board["live"]["issue_days_scored"], 20)
        self.assertTrue((self.root / "outputs/daily/scoreboard/index.html").exists())
        html = (self.root / "outputs/daily/scoreboard/index.html").read_text(encoding="utf-8")
        self.assertNotIn("\u2014", html)

    def test_skips_fallback_preliminary_and_incomplete(self):
        d = START + timedelta(days=4)            # lead 1 valid on day 5
        bad = lead(d, 1, 11.0, 12.0, 13.0, 8.0); bad["ecmwf_ifs025_tmax_c"] = None; bad["ecmwf_ifs025_tmin_c"] = None
        self.issue(d, [{"station_identifier": "A1", "leads": [bad, lead(d, 2, 11.0, 12.0, 13.0, 8.0, source="statistical_fallback")]},
                       {"station_identifier": "B2", "leads": [lead(d, 1, 11.0, 12.0, 13.0, 8.0)]},
                       {"station_identifier": "GONE", "leads": [lead(d, 1, 11.0, 12.0, 13.0, 8.0)]}])
        board = scoreboard.build(self.root, render=False)
        self.assertEqual(board["live"]["cases"], 0)
        self.assertEqual(board["live"]["variables"]["tmax"]["by_lead"][2]["n"], 0)
        # The fallback is still counted in what the public saw.
        shown = board["live"]["published"]["tmax"]
        self.assertEqual(shown["by_source"]["statistical_fallback"], {"n": 1, "mae": 1.0})
        # Rain chances are scored where temperatures were incomplete; preliminary still skipped.
        self.assertEqual(board["live"]["variables"]["pop"]["by_lead"][1]["n"], 1)

    def test_verdict_waits_for_enough_days(self):
        for k in range(3):
            d = START + timedelta(days=k)
            self.issue(d, [{"station_identifier": "A1", "leads": [lead(d, 1, 10.5, 12.0, 13.0, 8.0)]}])
        board = scoreboard.build(self.root, render=False)
        self.assertEqual(board["live"]["variables"]["tmax"]["by_lead"][1]["verdict"], "early_lead")

    def test_empty_archive_renders(self):
        board = scoreboard.build(self.root)
        self.assertEqual(board["live"]["issue_days_scored"], 0)
        self.assertIsNone(board["backtest"])


if __name__ == "__main__":
    unittest.main()


class FullRecord(unittest.TestCase):
    """Replay scoring on a tiny TEST-ONLY replay output (not weather)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        write_json(self.root / "config/daily_network.json", {"schema_version": "t", "stations": STATIONS})
        (self.root / "data/daily").mkdir(parents=True)
        n = 30
        values = np.full((n, 2, 5), np.nan); values[:, :, :3] = 1.0
        np.savez(self.root / "data/daily/observations.npz", values=values, preliminary=np.zeros((n, 2), bool),
                 stations=np.array(["A1", "B2"]), start=str(START), end=str(START + timedelta(days=n - 1)))

    def tearDown(self):
        self.tmp.cleanup()

    def fake_replay(self, n=40):
        from types import SimpleNamespace
        dates = [scoreboard.RECORD_START + timedelta(days=i - 5) for i in range(n)]
        J, L, M = 2, 8, 3
        obs = np.full((n, J, 3), 10.0); obs[:, :, 2] = 2.0
        obs[-6:] = np.nan                                   # not observed yet
        out = {"start": 0, "last_issue": n - 1,
               "fc": np.full((n, L, J, 2), 10.5), "clim": np.full((n, L, J, 2), 6.0),
               "raw_model": np.full((n, L, J, M, 2), 12.0), "raw_mean": np.full((n, L, J, 2), 12.0),
               "bc_mean": np.full((n, L, J, 2), 10.25), "bc_ready": np.ones((n, L, J), bool),
               "n_models": np.full((n, L, J), 3), "pop": np.full((n, L, J), 0.8),
               "pop_models": np.full((n, L, J), 1.0), "pop_clim": np.full((n, L, J), 0.4)}
        out["raw_model"][:, :, :, 1] = 9.0                  # ECMWF misses by 1, others by 2
        out["n_models"][10, 1, 0] = 2                       # one incomplete case is skipped
        out["n_models"][12, 2] = 2                          # a whole day missing GFS at lead 2
        out["raw_model"][12, 2, :, 2] = np.nan
        inp = SimpleNamespace(dates=dates, stations=["A1", "B2"], obs=obs, v1=None, v1_pop=None)
        return inp, out

    def test_replay_scores_and_day_wins(self):
        from unittest import mock
        with mock.patch.object(scoreboard, "MIN_CASES_PER_DAY", 2):     # two test cities only
            board = scoreboard.build(self.root, render=False, replay=self.fake_replay())
        rec = board["record"]
        L1 = rec["variables"]["tmax"]["by_lead"][1]
        # Issue days from RECORD_START (row 5) whose lead-1 day is observed (valid row <= 33).
        self.assertEqual(L1["n"], (33 - 5) * 2 - 1)
        self.assertAlmostEqual(L1["sources"]["awf"]["mae"], 0.5)
        self.assertAlmostEqual(L1["sources"]["ecmwf_ifs025"]["mae"], 1.0)
        self.assertAlmostEqual(L1["sources"]["consensus_bias_corrected"]["mae"], 0.25)
        self.assertEqual(L1["best_rival"], "consensus_bias_corrected")
        self.assertEqual(rec["first_issue"], str(scoreboard.RECORD_START))
        w = rec["variables"]["tmax"]["day_wins"]
        self.assertEqual(w["gem_seamless"]["wins"], w["gem_seamless"]["days"])
        self.assertEqual(w["consensus_bias_corrected"]["wins"], 0)
        self.assertEqual(w["all_three_models"]["wins"], w["all_three_models"]["days"])
        self.assertGreater(w["all_three_models"]["days"], 20)
        self.assertEqual(rec["variables"]["pop"]["by_lead"][1]["sources"]["model_fraction"]["brier"], 0.0)
        self.assertEqual(rec["gaps"], {"2": {str(scoreboard.RECORD_START + timedelta(days=9)): "GFS"}})

    def test_record_stops_at_day_six(self):
        rec = scoreboard.build(self.root, render=False, replay=self.fake_replay())["record"]
        self.assertEqual(rec["variables"]["tmax"]["by_lead"][7]["n"], 0)
        self.assertGreater(rec["variables"]["tmax"]["by_lead"][6]["n"], 0)

    def test_own_model_gets_yesterdays_observations_not_todays(self):
        inp, out = self.fake_replay()
        n = len(inp.dates)
        inp.v1 = np.full((n, 7, 2, 2), 99.0)
        inp.v1[:, 1] = 10.75                        # two days after its anchor = day 1 ahead of the issue day
        rec = scoreboard.build(self.root, render=False, replay=(inp, out))["record"]
        self.assertAlmostEqual(rec["variables"]["tmax"]["by_lead"][1]["sources"]["statistical"]["mae"], 0.75)

    def test_calibrated_votes_use_only_past_rain(self):
        inp, out = self.fake_replay()
        rng = np.random.default_rng(0)
        out["pop_models"] = rng.integers(0, 4, out["pop_models"].shape) / 3
        obs = rng.random((len(inp.dates), 2)) * 3
        before = scoreboard.calibrated_votes(out, obs)
        changed = obs.copy(); changed[19:] = 50.0
        np.testing.assert_array_equal(before[:21], scoreboard.calibrated_votes(out, changed)[:21])

    def test_record_is_kept_when_no_replay_is_handed_over(self):
        first = scoreboard.build(self.root, render=False, replay=self.fake_replay())
        again = scoreboard.build(self.root, render=False)
        self.assertEqual(again["record"], json.loads(json.dumps(first["record"])))
