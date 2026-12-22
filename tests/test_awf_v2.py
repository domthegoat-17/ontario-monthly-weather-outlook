"""Tests for AWF v2, the correction layer on professional model forecasts."""

import json
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta

import numpy as np

from awf.sources import model_forecasts
from awf.blend import correction, evaluate as blend_evaluate


def synthetic(n=400, J=2, bias=(3.0, -1.0, 0.5), seed=0):
    """Truth is a seasonal cycle plus weather noise. Each model sees the truth plus its
    own bias and noise, at every previous_dayK."""
    rng = np.random.default_rng(seed)
    dates = [date(2024, 1, 1) + timedelta(days=i) for i in range(n)]
    doy = np.array([d.timetuple().tm_yday for d in dates])
    clim = 10 + 12 * np.sin(2 * np.pi * (doy - 110) / 365.25)
    weather = rng.normal(0, 4, (n, J))
    obs = np.zeros((n, J, 3))
    obs[:, :, 0] = clim[:, None] + weather
    obs[:, :, 1] = obs[:, :, 0] - 9
    obs[:, :, 2] = np.where(rng.random((n, J)) < 0.3, rng.gamma(2, 3, (n, J)), 0.0)
    F = np.full((model_forecasts.MAX_PREVIOUS_DAY + 1, 3, n, J, 3), np.nan)
    for k in range(1, model_forecasts.MAX_PREVIOUS_DAY + 1):
        for m in range(3):
            noise = rng.normal(0, 0.5 + 0.3 * k, (n, J))
            F[k, m, :, :, 0] = obs[:, :, 0] + bias[m] + noise
            F[k, m, :, :, 1] = obs[:, :, 1] + bias[m] + noise
            F[k, m, :, :, 2] = np.clip(obs[:, :, 2] + rng.normal(0, 1, (n, J)), 0, None)
    cl = np.stack([clim, clim - 9], -1)[:, None, :].repeat(J, 1)
    pop = np.full((n, J), 0.3)
    return correction.Inputs(dates, [f"S{j}" for j in range(J)], obs, cl, cl.copy(), pop, pop.copy(), F)


class CorrectionLayer(unittest.TestCase):
    def test_learns_and_removes_model_bias(self):
        inp = synthetic()
        out = correction.run(inp, correction.Settings(), 0, 380)
        late = slice(200, 380)
        err_v2 = np.nanmean(np.abs(out["fc"][late, 1, :, 0] - inp.obs[np.arange(201, 381), :, 0]))
        err_raw = np.nanmean(np.abs(out["raw_mean"][late, 1, :, 0] - inp.obs[np.arange(201, 381), :, 0]))
        bias_v2 = np.nanmean(out["fc"][late, 1, :, 0] - inp.obs[np.arange(201, 381), :, 0])
        self.assertLess(abs(bias_v2), 0.3)
        self.assertLess(err_v2, err_raw)

    def test_future_observations_cannot_change_an_issued_forecast(self):
        inp = synthetic()
        s = correction.Settings()
        issue = 250
        a = correction.run(inp, s, 0, issue)
        changed = replace(inp, obs=inp.obs.copy())
        # Observations from issue - obs_lag + 1 onward are not yet known on the issue day.
        changed.obs[issue - s.obs_lag + 1:] += 50.0
        b = correction.run(changed, s, 0, issue)
        np.testing.assert_allclose(a["fc"][issue], b["fc"][issue])
        np.testing.assert_allclose(a["pop"][issue], b["pop"][issue])
        np.testing.assert_allclose(a["bc_mean"][issue], b["bc_mean"][issue])

    def test_live_inputs_apply_only_to_the_final_issue(self):
        inp = synthetic()
        live = np.full((3, correction.LEADS, 2, 3), 99.0)
        a = correction.run(inp, correction.Settings(), 0, 300)
        b = correction.run(inp, correction.Settings(), 0, 300, live=live)
        np.testing.assert_allclose(a["fc"][:300], b["fc"][:300])
        self.assertTrue(np.all(b["fc"][300, :, :, 0] > 50))

    def test_missing_model_is_filled_and_counted(self):
        inp = synthetic()
        inp.nwp[:, 2, 300] = np.nan
        out = correction.run(inp, correction.Settings(), 0, 300)
        self.assertEqual(int(out["n_models"][300, 0, 0]), 2)
        self.assertTrue(np.isfinite(out["fc"][300, 0]).all())

    def test_lead_mapping_is_conservative(self):
        self.assertEqual([model_forecasts.archive_k(L) for L in range(8)], [1, 2, 3, 4, 5, 6, 7, 7])


class Hourly(unittest.TestCase):
    def test_climate_day_needs_all_24_hours(self):
        t0 = datetime(2025, 1, 1, 6)
        times = [t0 + timedelta(hours=h) for h in range(48)]
        temps = list(range(48)); temps[30] = None
        out = model_forecasts.climate_days(times, temps, [0.5] * 48)
        self.assertEqual(out[date(2025, 1, 1)], (23, 0, 12.0))
        self.assertNotIn(date(2025, 1, 2), out)


class Holdout(unittest.TestCase):
    def test_development_ends_before_test_and_manifest_is_frozen(self):
        self.assertLess(blend_evaluate.DEV[1], blend_evaluate.TEST_START)
        manifest = json.loads((blend_evaluate.ROOT / blend_evaluate.MANIFEST).read_text(encoding="utf-8"))
        self.assertTrue(manifest["frozen"])
        self.assertEqual(manifest["test_start"], str(blend_evaluate.TEST_START))
        self.assertLess(date.fromisoformat(manifest["development_scores"]["target_to"]), blend_evaluate.TEST_START)

    def test_scoring_excludes_targets_after_cutoff(self):
        inp = synthetic()
        out = correction.run(inp, correction.Settings(), 0, 390)
        cut = inp.dates[200]
        sc = blend_evaluate.score(inp, out, inp.dates[60], cut, cut)
        n_lead0 = sc["TMAX"][0]["n"]
        sc2 = blend_evaluate.score(inp, out, inp.dates[60], cut, cut)
        self.assertEqual(n_lead0, sc2["TMAX"][0]["n"])
        self.assertLessEqual(sc["TMAX"][7]["n"], sc["TMAX"][0]["n"] - 7 * 2)


if __name__ == "__main__":
    unittest.main()
