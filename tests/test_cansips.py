"""Synthetic scientific failure cases plus optional real cached GRIB checks."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from awf.cansips import decode_ensemble, validate_metadata, nearest_cell, convert_values, month_start
from awf import cansips


class CanSIPSTests(unittest.TestCase):
    def metadata(self):
        return dict(edition=2, centre='cwao', productDefinitionTemplateNumber=11,
                    gridType='regular_ll', Ni=360, Nj=180, iDirectionIncrementInDegrees=1.,
                    jDirectionIncrementInDegrees=1., numberOfDataPoints=64800, numberOfMissing=0,
                    indicatorOfUnitOfTimeRange=3, indicatorOfUnitForTimeRange=3,
                    lengthOfTimeRange=1, typeOfStatisticalProcessing=0,
                    parameterCategory=0, parameterNumber=0, typeOfLevel='heightAboveGround', level=2,
                    units='K', dataDate=20251101, dataTime=0, forecastTime=2,
                    yearOfEndOfOverallTimeInterval=2026, monthOfEndOfOverallTimeInterval=2,
                    dayOfEndOfOverallTimeInterval=1, hourOfEndOfOverallTimeInterval=0,
                    minuteOfEndOfOverallTimeInterval=0, secondOfEndOfOverallTimeInterval=0)

    def test_lead_crossing_year_and_exact_interval(self):
        result = validate_metadata(self.metadata(), 2026, 1)
        self.assertEqual(result[3], month_start(2026, 1))
        for field, value in [('lengthOfTimeRange', 3), ('hourOfEndOfOverallTimeInterval', 1),
                             ('productDefinitionTemplateNumber', 9), ('units', 'C'), ('numberOfMissing', 1)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_metadata(dict(self.metadata(), **{field: value}), 2026, 1)
        with self.assertRaises(ValueError):
            validate_metadata(self.metadata(), 2026, 2)

    def test_precipitation_uses_actual_month_seconds(self):
        start, end = month_start(2024, 2), month_start(2024, 3)
        self.assertAlmostEqual(convert_values([1e-5], 'monthly_total_precipitation', start, end)[0], 25.056)
        with self.assertRaises(ValueError):
            convert_values([-1e-9], 'monthly_total_precipitation', start, end)
        with self.assertRaises(ValueError):
            convert_values([np.nan], 'monthly_mean_temperature', start, end)
        self.assertAlmostEqual(convert_values([273.15], 'monthly_mean_temperature', start, end)[0], 0)

    def test_mapping_handles_longitude_wrap_and_ties(self):
        self.assertEqual(nearest_cell([0, 0], [359, 1], 0, 0)[0], 1)
        self.assertEqual(nearest_cell([0, 0], [280, 281], 0, -80)[0], 0)
        with self.assertRaises(ValueError):
            nearest_cell([0], [0], 91, 0)

    def test_empty_file_and_bad_hash_are_rejected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'empty.grib2'
            path.write_bytes(b'')
            with self.assertRaises(ValueError):
                decode_ensemble(path, {}, [], 2026, 1)
            with self.assertRaises(ValueError):
                decode_ensemble(path, {'sha256': 'wrong'}, [], 2026, 1)
            with patch.object(cansips.ec, 'codes_grib_new_from_file', side_effect=cansips.ec.CodesInternalError(-1)):
                with self.assertRaisesRegex(ValueError, 'Invalid or unsupported CanSIPS GRIB'):
                    decode_ensemble(path, {}, [], 2026, 1)

    def test_real_cached_operational_samples(self):
        root = Path(__file__).resolve().parents[1]
        manifest_path = root / 'data/raw/audit/manifest.json'
        if not manifest_path.exists():
            self.skipTest('Real raw archive is deliberately excluded from Git')
        manifest = json.loads(manifest_path.read_text())
        stations = [{'station_identifier': 'test_mapping_only', 'latitude': 43.67, 'longitude': -79.4}]
        for token in ['AirTemp_AGL-2m', 'PrecipRate_Sfc']:
            url = next(url for url in manifest if '/forecast/2026/12/' in url and token in url and 'P00M.grib2' in url)
            source = dict(manifest[url], url=url)
            result = decode_ensemble(root / source['path'], source, stations, 2026, 12)
            self.assertEqual(result['actual_member_count'], 40)
            self.assertEqual(len(result['stations'][0]['members']), 40)
            self.assertEqual(result['stations'][0]['grid_cell']['longitude'], -79.5)
            self.assertLessEqual(result['stations'][0]['q10'], result['stations'][0]['q90'])
            with self.assertRaises(ValueError):
                decode_ensemble(root / source['path'], source, stations, 2027, 1)
        original_get = cansips.ec.codes_get
        def duplicate_member(gid, key):
            return 1 if key == 'perturbationNumber' else original_get(gid, key)
        with patch.object(cansips.ec, 'codes_get', side_effect=duplicate_member):
            with self.assertRaisesRegex(ValueError, 'duplicate ensemble member'):
                decode_ensemble(root / source['path'], source, stations, 2026, 12)


if __name__ == '__main__':
    unittest.main()
