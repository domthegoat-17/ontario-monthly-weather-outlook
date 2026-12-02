"""Strict decoding of native-grid official CanSIPS monthly raw ensembles."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

import eccodes as ec
import numpy as np


def month_start(year, month):
    return datetime(year, month, 1, tzinfo=timezone.utc)


def add_months(value, count):
    index = value.year * 12 + value.month - 1 + count
    return value.replace(year=index // 12, month=index % 12 + 1)


def validate_metadata(meta, year, month):
    """Reject unsupported units, products and time encodings before conversion."""
    expected = {
        'edition': 2, 'centre': 'cwao', 'productDefinitionTemplateNumber': 11,
        'gridType': 'regular_ll', 'Ni': 360, 'Nj': 180,
        'iDirectionIncrementInDegrees': 1.0, 'jDirectionIncrementInDegrees': 1.0,
        'numberOfDataPoints': 64800, 'numberOfMissing': 0,
        'indicatorOfUnitOfTimeRange': 3, 'indicatorOfUnitForTimeRange': 3,
        'lengthOfTimeRange': 1, 'typeOfStatisticalProcessing': 0,
    }
    for key, value in expected.items():
        if meta.get(key) != value:
            raise ValueError(f'Unsupported CanSIPS metadata: {key}={meta.get(key)!r}')
    kind = (meta['parameterCategory'], meta['parameterNumber'], meta['typeOfLevel'], meta['level'], meta['units'])
    if kind == (0, 0, 'heightAboveGround', 2, 'K'):
        variable, units = 'monthly_mean_temperature', 'degC'
    elif kind == (1, 7, 'surface', 0, 'kg m**-2 s**-1'):
        variable, units = 'monthly_total_precipitation', 'mm'
    else:
        raise ValueError(f'Unsupported CanSIPS variable: {kind!r}')
    initialization = datetime.strptime(str(meta['dataDate']) + f"{meta['dataTime']:04d}", '%Y%m%d%H%M').replace(tzinfo=timezone.utc)
    if initialization != month_start(initialization.year, initialization.month):
        raise ValueError('Initialization must be a nominal month start')
    lead = meta['forecastTime']
    if not isinstance(lead, int) or lead < 0:
        raise ValueError('Invalid monthly lead')
    start = add_months(initialization, lead)
    end = datetime(meta['yearOfEndOfOverallTimeInterval'], meta['monthOfEndOfOverallTimeInterval'],
                   meta['dayOfEndOfOverallTimeInterval'], meta['hourOfEndOfOverallTimeInterval'],
                   meta['minuteOfEndOfOverallTimeInterval'], meta['secondOfEndOfOverallTimeInterval'], tzinfo=timezone.utc)
    if start != month_start(year, month) or end != add_months(start, 1):
        raise ValueError('Forecast valid interval does not match target month')
    return variable, units, initialization, start, end


def nearest_cell(latitudes, longitudes, latitude, longitude):
    """Great-circle nearest point; ties use lowest latitude, then longitude."""
    if not np.isfinite([latitude, longitude]).all() or not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError('Invalid station coordinates')
    lats, lons = np.asarray(latitudes), np.asarray(longitudes)
    if lats.shape != lons.shape or not lats.size or not np.isfinite(lats).all() or not np.isfinite(lons).all():
        raise ValueError('Invalid grid coordinates')
    delta_lat = np.radians(lats - latitude)
    delta_lon = np.radians((lons - longitude + 180) % 360 - 180)
    hav = np.sin(delta_lat / 2) ** 2 + np.cos(np.radians(latitude)) * np.cos(np.radians(lats)) * np.sin(delta_lon / 2) ** 2
    distances = 6371.0088 * 2 * np.arcsin(np.sqrt(np.clip(hav, 0, 1)))
    candidates = np.flatnonzero(np.isclose(distances, distances.min(), rtol=0, atol=1e-9))
    index = int(min(candidates, key=lambda i: (float(lats[i]), float(lons[i] % 360), int(i))))
    return index, float(distances[index])


def convert_values(values, variable, start, end):
    values = np.asarray(values, dtype=float)
    if not np.isfinite(values).all():
        raise ValueError('Nonfinite ensemble values')
    if variable == 'monthly_mean_temperature':
        if np.any((values < 150) | (values > 350)):
            raise ValueError('Implausible monthly temperature')
        return values - 273.15
    if variable == 'monthly_total_precipitation':
        if np.any(values < 0):
            raise ValueError('Negative precipitation rate')
        return values * (end - start).total_seconds()
    raise ValueError('Unsupported variable')


KEYS = ('edition centre productDefinitionTemplateNumber gridType Ni Nj '
        'iDirectionIncrementInDegrees jDirectionIncrementInDegrees numberOfDataPoints numberOfMissing '
        'indicatorOfUnitOfTimeRange indicatorOfUnitForTimeRange lengthOfTimeRange typeOfStatisticalProcessing '
        'parameterCategory parameterNumber typeOfLevel level units dataDate dataTime forecastTime '
        'yearOfEndOfOverallTimeInterval monthOfEndOfOverallTimeInterval dayOfEndOfOverallTimeInterval '
        'hourOfEndOfOverallTimeInterval minuteOfEndOfOverallTimeInterval secondOfEndOfOverallTimeInterval '
        'perturbationNumber numberOfForecastsInEnsemble').split()


def decode_ensemble(path: Path, source: dict, stations: list[dict], target_year: int, target_month: int) -> dict:
    """Expose invalid or unsupported GRIB as a validation failure for stale handling."""
    try:
        return _decode_ensemble(path, source, stations, target_year, target_month)
    except ec.CodesInternalError as exc:
        raise ValueError(f'Invalid or unsupported CanSIPS GRIB: {exc}') from exc


def _decode_ensemble(path: Path, source: dict, stations: list[dict], target_year: int, target_month: int) -> dict:
    """Return uncalibrated ensemble spread, never observational tercile probabilities."""
    path = Path(path)
    digest = sha256(path.read_bytes()).hexdigest()
    if source.get('sha256') and source['sha256'] != digest:
        raise ValueError('Source content hash mismatch')
    if len({str(s['station_identifier']) for s in stations}) != len(stations):
        raise ValueError('Duplicate station identifiers')
    members, metadata, coordinates, picks = {}, None, None, None
    with path.open('rb') as stream:
        while (gid := ec.codes_grib_new_from_file(stream)) is not None:
            try:
                meta = {key: ec.codes_get(gid, key) for key in KEYS}
                details = validate_metadata(meta, target_year, target_month)
                member = meta['perturbationNumber']
                if member not in range(1, 41) or member in members:
                    raise ValueError('Invalid or duplicate ensemble member')
                if meta['numberOfForecastsInEnsemble'] not in (40, 41):
                    raise ValueError('Unexpected encoded ensemble size')
                comparable = {key: value for key, value in meta.items() if key != 'perturbationNumber'}
                lats, lons = ec.codes_get_array(gid, 'latitudes'), ec.codes_get_array(gid, 'longitudes')
                if coordinates is None:
                    if len(lats) != 64800 or len(lons) != 64800 or len(np.unique(lats)) != 180 or len(np.unique(lons)) != 360:
                        raise ValueError('Unexpected grid coordinate count')
                    if not np.array_equal(np.unique(lats), np.arange(-89.5, 90, 1)) or not np.array_equal(np.unique(lons), np.arange(.5, 360, 1)):
                        raise ValueError('Unexpected native grid centres')
                    if len(set(zip(lats.tolist(), lons.tolist()))) != 64800:
                        raise ValueError('Repeated grid coordinates')
                    coordinates, metadata = (lats, lons), comparable
                    picks = [nearest_cell(lats, lons, s['latitude'], s['longitude']) for s in stations]
                elif comparable != metadata or not np.array_equal(lats, coordinates[0]) or not np.array_equal(lons, coordinates[1]):
                    raise ValueError('Inconsistent metadata or grid across members')
                values = ec.codes_get_values(gid)
                if len(values) != 64800:
                    raise ValueError('Unexpected decoded grid size')
                converted = convert_values(values, details[0], details[3], details[4])
                members[member] = [float(converted[index]) for index, _ in picks]
            finally:
                ec.codes_release(gid)
    if set(members) != set(range(1, 41)):
        raise ValueError('Expected all 40 unique ensemble members')
    variable, units, initialization, start, end = details
    output = []
    for station_index, station in enumerate(stations):
        index, distance = picks[station_index]
        values = [members[n][station_index] for n in range(1, 41)]
        output.append({
            'station_identifier': str(station['station_identifier']),
            'grid_cell': {'latitude': float(coordinates[0][index]), 'longitude': float((coordinates[1][index] + 180) % 360 - 180), 'distance_km': distance},
            'members': [{'member': n, 'model_family': 'GEM5.2-NEMO' if n <= 20 else 'CanESM5', 'value': members[n][station_index]} for n in range(1, 41)],
            'mean': float(np.mean(values)), 'median': float(np.median(values)),
            'q10': float(np.quantile(values, .1)), 'q90': float(np.quantile(values, .9)),
            'interval_label': '10th-90th percentile of raw model members; uncalibrated',
        })
    return {
        'variable': variable, 'units': units, 'label': 'baseline', 'product_type': 'raw_model_ensemble',
        'model_version': 'CanSIPS; exact version not encoded', 'transformation_version': 'cansips-raw-v1',
        'initialization_time': initialization.isoformat(), 'valid_start': start.isoformat(), 'valid_end': end.isoformat(),
        'lead_months': metadata['forecastTime'],
        'publication_time': source.get('publication_time'), 'source': dict(source, sha256=digest),
        'native_grid': {'type': 'regular_ll', 'Ni': 360, 'Nj': 180, 'spacing_degrees': 1.0, 'mapping': 'nearest great-circle grid centre; no downscaling'},
        'encoded_ensemble_size': metadata['numberOfForecastsInEnsemble'], 'actual_member_count': 40,
        'probability_status': 'unavailable: raw ensemble is not an observational tercile probability product',
        'limitation': 'Raw model climate may be biased relative to station climate. Ensemble spread is not a calibrated prediction interval.',
        'stations': output,
    }
