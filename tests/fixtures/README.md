# Verified historical observation fixture

`toronto_city_2020_12.json` contains 31 unchanged GeoJSON features for Toronto City (6158355), December 2020, extracted from the cached official ECCC daily observation response. This is a historical observation sample, not a live feed, forecast, normal, or validated model output. No data are synthetic. An offline dashboard must clearly show the historical fixture date and mode before displaying these records.

`provenance.json` records the source URL, retrieval timestamp, original response size and SHA-256, fixture size and SHA-256, units and extraction method. Original response bytes were hash-verified before extraction. Local-date strings and flags remain unchanged. Source issue time is not provided; observation finality remains unknown. The fixture has temperature and precipitation on 31 days, no numeric new snowfall, and snow depth on 8 days. Missing values must remain missing.

Run offline checks from the repository root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests require only Python's standard library. They are also discoverable by pytest when it is installed. No network or raw audit archive is needed to test the checked-in fixture. Tests verify committed-byte integrity and the expected missingness and date coverage. They cannot independently authenticate the original response without the audit archive.

To reproduce the extraction when the ignored original audit cache is present:

```powershell
.\.venv\Scripts\python.exe tests\fixtures\build_observation_fixture.py
```

Data Source: Environment and Climate Change Canada. Data remain subject to the [ECCC Data Services End-use Licence](https://eccc-msc.github.io/open-data/licence/readme_en/), separately from the application's code licence. No ECCC endorsement is implied. A sample dashboard screenshot and offline launch are later-phase deliverables; this fixture does not claim to provide a working dashboard.

## NWS daily climate report fixture

`nws_cli_msp_20261207.json` holds the unchanged `productText` of one real NOAA National Weather Service Climatological Report (Daily) for the Twin Cities, MN, summarizing 7 December 2026, with its product URL and retrieval time. It tests the CLI parser of the daily adaptive track. It is a historical report, not current weather. NWS products are US government works.

Arrays generated inside `tests/test_daily.py` are synthetic, test-only series used to check causality and bookkeeping. They are never written to production data directories and are not weather.
