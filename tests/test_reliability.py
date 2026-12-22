"""A source outage must degrade the forecast, not stop it. Synthetic responses only."""

import http.client
import json
import tempfile
import unittest
import urllib.error
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

import numpy as np

from awf import daily
from awf.blend import correction
from awf.scoring import gate
from awf.sources import model_forecasts, observations
from awf.sources.storage import RetrievalError, Store, write_json
from tests.test_awf_v2 import synthetic

STATION = {"id": "T1", "label": "Test", "source": "eccc", "lat": 44.0, "lon": -79.0}


def page(days):
    return json.dumps({"type": "FeatureCollection", "numberMatched": len(days), "features": [
        {"properties": {"CLIMATE_IDENTIFIER": "T1", "LOCAL_DATE": f"{d} 00:00:00", "MAX_TEMPERATURE": t}} for d, t in days]}).encode()


class ObservationOutage(unittest.TestCase):
    def test_block_saved_on_an_earlier_day_is_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp), observations.STORE_DIR)
            url = observations.eccc_url("T1", date(2026, 12, 1), date(2026, 12, 19))
            store._archive(page([("2026-12-17", 1.0), ("2026-12-18", 2.0)]),
                           {"url": url, "final_url": url, "http_status": 200, "retrieved_at_utc": "x", "headers": {}})
            real = store.fetch

            def down(url, refresh=False, offline=False):
                if offline:
                    return real(url, offline=True)
                raise RetrievalError("source is down")
            with mock.patch.object(store, "fetch", down):
                out = observations._station(store, STATION, date(2026, 12, 1), date(2026, 12, 22), False, False)
            self.assertEqual(out["puts"][0][0][date(2026, 12, 18)], {"TMAX": 2.0})
            self.assertTrue(out["errors"][0]["used_archived_copy"])


    def test_new_yearly_block_is_rebuilt_from_saved_months(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp), observations.STORE_DIR)
            for month, last in ((1, 31), (2, 28), (12, 31)):
                url = observations.eccc_url("T1", date(2026, month, 1), date(2026, month, last))
                store._archive(page([(f"2026-{month:02}-05", float(month))]),
                               {"url": url, "final_url": url, "http_status": 200, "retrieved_at_utc": "x", "headers": {}})
            rows, _, _ = observations._older_copy(store, "T1", date(2026, 1, 1), date(2026, 12, 31), observations.eccc_url,
                                                  lambda *a: (observations.parse_eccc(*a), {}))
            self.assertEqual({d.month: v["TMAX"] for d, v in rows.items()}, {1: 1.0, 2: 2.0, 12: 12.0})


class OwnModelStandIn(unittest.TestCase):
    POINT = {"station_identifier": "T1", "leads": [{"lead_days": k, "valid_date": f"2026-12-{18 + k}", "tmax_c": 1.0} for k in range(1, 8)]}

    def test_leads_count_from_the_issue_date_and_are_marked(self):
        leads = daily.own_model_only([self.POINT], date(2026, 12, 21))[0]["leads"]
        self.assertEqual([(l["lead_days"], l["valid_date"]) for l in leads][:2], [(0, "2026-12-21"), (1, "2026-12-22")])
        self.assertEqual({l["source"] for l in leads}, {"statistical_fallback"})

    def test_a_forecast_with_only_past_days_is_refused(self):
        with self.assertRaises(ValueError):
            daily.own_model_only([self.POINT], date(2027, 1, 5))


class ModelDownloads(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch("awf.sources.model_forecasts.time.sleep"))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_timeouts_are_retried(self):
        reply = mock.MagicMock(); reply.__enter__.return_value.read.return_value = b"{}"
        with mock.patch("urllib.request.urlopen", side_effect=[TimeoutError(), urllib.error.URLError("handshake"), reply]):
            self.assertEqual(model_forecasts._download("https://x"), {})

    def test_cut_off_reply_is_retried(self):
        cut = mock.MagicMock(); cut.__enter__.return_value.read.side_effect = http.client.IncompleteRead(b"{")
        good = mock.MagicMock(); good.__enter__.return_value.read.return_value = b"{}"
        with mock.patch("urllib.request.urlopen", side_effect=[cut, good]):
            self.assertEqual(model_forecasts._download("https://x"), {})

    def test_useless_reply_is_not_saved_so_a_later_attempt_can_fix_it(self):
        with mock.patch.object(model_forecasts, "_download", return_value={"error": True}):
            out, errors = model_forecasts.fetch_live(self.root, [dict(STATION)], today=date(2026, 12, 20))
        self.assertEqual((out, len(errors)), ({}, 2))
        self.assertEqual(list((self.root / model_forecasts.LIVE_DIR).glob("*.json")), [])

    def test_permanent_errors_are_not_retried(self):
        gone = urllib.error.HTTPError("https://x", 404, "gone", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=gone) as call, self.assertRaises(urllib.error.HTTPError):
            model_forecasts._download("https://x")
        self.assertEqual(call.call_count, 1)

    def test_failed_city_gets_a_second_pass(self):
        stations = [dict(STATION, id=k) for k in ("A", "B")]
        with mock.patch.object(model_forecasts, "_download", side_effect=[TimeoutError(), {"ok": 1}, {"ok": 2}]), \
                mock.patch.object(model_forecasts, "_covers", return_value=True):
            out, errors = model_forecasts.fetch_live(self.root, stations, today=date(2026, 12, 20))
        self.assertEqual((sorted(out), errors), (["A", "B"], []))

    def test_dead_source_is_given_up_quickly(self):
        stations = [dict(STATION, id=str(k)) for k in range(23)]
        with mock.patch.object(model_forecasts, "_download", side_effect=TimeoutError()) as call:
            out, errors = model_forecasts.fetch_live(self.root, stations, today=date(2026, 12, 20))
        self.assertEqual(call.call_count, 5)
        self.assertEqual(out, {})
        self.assertEqual(len({e["station"] for e in errors}), 23)


class OlderRun(unittest.TestCase):
    def test_day_old_run_is_corrected_as_one_day_further_ahead(self):
        inp = synthetic()
        s, last = correction.Settings(), len(inp.dates) - 9
        live = np.stack([inp.nwp[3, :, last + L] for L in range(correction.LEADS)], 1)
        fresh = correction.run(inp, s, 0, last, live=live)
        old = correction.run(inp, s, 0, last, live=live, live_age=[1] + [0] * (len(inp.stations) - 1))
        np.testing.assert_array_equal(fresh["fc"][last, :, 1:], old["fc"][last, :, 1:])
        np.testing.assert_array_equal(old["sd"][last, 1, 0], fresh["sd"][last, 2, 0])
        self.assertFalse(np.array_equal(fresh["fc"][last, 1, 0], old["fc"][last, 1, 0]))


class Reruns(unittest.TestCase):
    def test_later_attempts_stop_only_when_every_city_is_fresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, now = Path(tmp), datetime(2026, 12, 20, 15, tzinfo=timezone.utc)
            self.assertFalse(daily.already_complete(root, now, cities=1))
            write_json(root / "outputs/daily/latest.json", {"json": "f.json"})
            for source, issue, expected in (("awf_v2", "2026-12-20", True), ("awf_v2_previous_run", "2026-12-20", False),
                                            ("awf_v2", "2026-12-19", False)):
                write_json(root / "f.json", {"issue_date": issue, "forecasts": [{"leads": [{"lead_days": 1, "source": source}]}]})
                self.assertEqual(daily.already_complete(root, now, cities=1), expected)
            write_json(root / "f.json", {"issue_date": "2026-12-20", "forecasts": [{"leads": [{"lead_days": 1, "source": "awf_v2"}]}]})
            self.assertFalse(daily.already_complete(root, now, cities=2))     # a city is missing


class PassMark(unittest.TestCase):
    def book(self, days, ci):
        s = {"statistical": {"mae": 1.0}, "consensus_bias_corrected": {"mae": 1.2}, "climatology": {"mae": 3.6}}
        return {"own_vs_bar": {v: {"days": days, "sources": s, "own_minus_bar_ci95": ci} for v in ("tmax", "tmin")}}

    def test_needs_enough_live_days_and_a_clear_margin(self):
        self.assertFalse(gate.status(self.book(89, [-0.3, -0.1]), None)["passed"])
        self.assertFalse(gate.status(self.book(200, [-0.3, 0.01]), None)["passed"])
        self.assertTrue(gate.status(self.book(200, [-0.3, -0.1]), None)["passed"])

    def test_a_good_replay_alone_never_passes(self):
        self.assertFalse(gate.status(self.book(0, None), self.book(600, [-0.3, -0.1]))["passed"])


if __name__ == "__main__":
    unittest.main()
