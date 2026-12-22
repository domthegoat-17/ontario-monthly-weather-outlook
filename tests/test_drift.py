"""Tests for the model-change check."""

import unittest

import numpy as np

from awf.blend import drift
from tests.test_awf_v2 import synthetic


def with_seasonal_disagreement(n=900, J=10, seed=1):
    """Three models that disagree by a seasonal cycle (no upgrade)."""
    inp = synthetic(n=n, J=J, bias=(0.0, 0.0, 0.0), seed=seed)
    doy = np.array([d.timetuple().tm_yday for d in inp.dates])
    cycle = 1.5 * np.sin(2 * np.pi * doy / 365.25)
    inp.nwp[:, 2, :, :, 1] += cycle[:, None]
    return inp


class ModelChange(unittest.TestCase):
    def test_seasonal_disagreement_is_not_flagged(self):
        inp = with_seasonal_disagreement()
        rel = drift.daily_relative(inp)
        flagged = sum(e["level"] != "none" for r in range(500, 880, 20) for e in drift.status(inp, r, rel))
        self.assertLessEqual(flagged, 1)

    def test_persistent_shift_becomes_likely_model_change(self):
        inp = with_seasonal_disagreement()
        inp.nwp[:, 0, 800:, :, 0] += 2.0          # GEM highs jump 2 degC on day 800
        rel = drift.daily_relative(inp)
        levels = {(e["model"], e["variable"]): e["level"] for e in drift.status(inp, 840, rel)}
        self.assertEqual(levels[("gem_seamless", "tmax")], "likely_model_change")
        self.assertEqual(levels[("gem_seamless", "tmin")], "none")

    def test_no_check_without_a_year_of_history(self):
        inp = with_seasonal_disagreement(n=300)
        self.assertEqual(drift.status(inp, 290), [])


if __name__ == "__main__":
    unittest.main()
