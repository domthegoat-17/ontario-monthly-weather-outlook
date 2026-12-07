"""Verification contracts. Daily values below are synthetic, test-only and never weather output."""

import subprocess
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

from awf.observations import normalize_features
from awf.verify import build_cases, ensemble_crps, prior_climatology, score

ROOT = Path(__file__).resolve().parents[1]
SID = "TEST-ONLY"


def synthetic_december_records(values_by_year):
    """Test-only complete Decembers whose monthly mean equals the given value."""
    features = []
    for year, value in values_by_year.items():
        day = date(year, 12, 1)
        while day.month == 12:
            features.append({"properties": {"CLIMATE_IDENTIFIER": SID, "LOCAL_DATE": day.isoformat(),
                                            "MEAN_TEMPERATURE": value}})
            day += timedelta(days=1)
    return normalize_features(features, {"label": "synthetic test-only"})


def product(year, members, tier_note="test-only"):
    return {"variable": "monthly_mean_temperature", "valid_start": f"{year}-12-01T00:00:00+00:00",
            "valid_end": f"{year + 1}-01-01T00:00:00+00:00", "lead_months": 0,
            "initialization_time": f"{year}-12-01T00:00:00+00:00", "source": {"sha256": tier_note},
            "stations": [{"station_identifier": SID, "members": [{"member": i + 1, "value": v} for i, v in enumerate(members)]}]}


class LeakageTests(unittest.TestCase):
    def test_baseline_uses_only_strictly_prior_years(self):
        history = {year: float(year - 2000) for year in range(2000, 2026)}
        baseline = prior_climatology(history, 2018)
        self.assertEqual(baseline, [float(y - 2000) for y in range(2000, 2018)])
        changed = {**history, **{year: 999.0 for year in range(2018, 2026)}}
        self.assertEqual(prior_climatology(changed, 2018), baseline)

    def test_display_reference_period_never_transforms_earlier_years(self):
        """The current-point display normal is 1996-2025. A 2018 case must not see 2018-2025 data."""
        early = {year: -5.0 for year in range(2000, 2018)}
        late = {year: 50.0 for year in range(2018, 2026)}
        records = synthetic_december_records({**early, **late})
        case = build_cases([product(2018, [0.0, 1.0])], {SID: records}, "hindcast_skill")[0]
        self.assertEqual(case["climatology_years"], 18)
        self.assertAlmostEqual(case["climatology_mean"], -5.0)
        window = [v for y, v in {**early, **late}.items() if 1996 <= y <= 2025]
        display_mean = sum(window) / len(window)
        self.assertNotAlmostEqual(case["climatology_mean"], display_mean)
        altered = synthetic_december_records({**early, 2018: 50.0, **{y: -40.0 for y in range(2019, 2026)}})
        again = build_cases([product(2018, [0.0, 1.0])], {SID: altered}, "hindcast_skill")[0]
        self.assertEqual(again["climatology_mean"], case["climatology_mean"])

    def test_baseline_requires_fifteen_prior_years(self):
        records = synthetic_december_records({year: 1.0 for year in range(2005, 2020)})
        case = build_cases([product(2019, [1.0])], {SID: records}, "hindcast_skill")[0]
        self.assertIsNone(case["climatology_mean"])
        self.assertEqual(case["climatology_years"], 0)


class ScoringTests(unittest.TestCase):
    def test_crps_reference_values(self):
        self.assertAlmostEqual(ensemble_crps([0.0, 1.0], 0.0), 0.25)
        self.assertAlmostEqual(ensemble_crps([3.0], 1.0), 2.0)

    def test_tiers_are_never_pooled(self):
        cases = [{"tier": "hindcast_skill"}, {"tier": "prospective_operational"}]
        with self.assertRaisesRegex(ValueError, "never be pooled"):
            score(cases)

    def test_year_interval_requires_five_years(self):
        history = {year: 0.0 for year in range(1990, 2026)}
        records = synthetic_december_records(history)
        few = build_cases([product(y, [0.5, 1.5]) for y in (2020, 2021, 2022)], {SID: records}, "hindcast_skill")
        result = score(few)
        self.assertIsNone(result["year_resampled_interval_95"])
        self.assertIn("3 independent year", result["interval_unavailable_reason"])
        many = build_cases([product(y, [0.5, 1.5]) for y in range(2015, 2021)], {SID: records}, "hindcast_skill")
        result = score(many)
        self.assertEqual(result["n_years"], 6)
        self.assertIn("mae", result["year_resampled_interval_95"])
        self.assertAlmostEqual(result["scores"]["bias"], 1.0)


class SeparationTests(unittest.TestCase):
    def test_production_pipeline_does_not_import_verification(self):
        code = "import sys, awf.pipeline; sys.exit(1 if 'awf.verify' in sys.modules else 0)"
        self.assertEqual(subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode, 0)


if __name__ == "__main__":
    unittest.main()
