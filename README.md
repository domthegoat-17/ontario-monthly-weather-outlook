# Ontario Monthly Weather Outlook

A Python project for monthly weather outlooks at selected Ontario stations, using ECCC observations and CanSIPS forecasts.

Work in progress. The pipeline produces real observation summaries, separate historical-site baselines and uncalibrated CanSIPS diagnostics. Scientific evidence gates remain partial. There is no dashboard yet.

## Setup

Tested with Python 3.14 on Windows. From the repository root:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-phase1.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests include a small, verified Toronto City observation sample from December 2020. It is historical data, not live weather. The GRIB integration test skips when the local raw archive is absent. Install dependencies before running offline.

## Current work

- Observation validation, with missing values and quality flags preserved.
- Monthly summaries and historical climatology for individual stations.
- CanSIPS ensemble decoding on its native 1-degree grid.
- Cached downloads and forecast archiving with source metadata.

Configuration lives in `config/project.json`. Proposed stations are listed in `config/proposed_locations.json`. The initial target is December 2026.

Run a bounded official-source update, or replay an existing local cache:

```powershell
.\.venv\Scripts\python.exe -m awf.pipeline
.\.venv\Scripts\python.exe -m awf.pipeline --offline --as-of 2026-12-05T00:00:00+00:00
```

A fresh clone does not include the raw audit archive (`data/raw` is gitignored). Run once with `--bootstrap` to fetch the audited station-history pages through the verified archive; later runs, including `--offline`, reuse those bytes. Bootstrapped pages are new retrievals of the audited URLs, so their provenance differs from the original audit and revised observations can change results. A present but corrupt audit object fails loudly and is never replaced by a fetch. Offline replay requires the exact request URLs to have been cached.

```powershell
.\.venv\Scripts\python.exe -m awf.pipeline --bootstrap
``` `outputs/latest.json` points to the JSON and CSV pair; read `outputs/health.json` alongside it for refresh failures and requested-target mismatches. A failed update preserves the previous pair and its original target.

`--as-of` controls the observation date cutoff, with a conservative two-day lag. It does not reconstruct what data were published at that historical instant. Outputs explicitly carry unverified publication availability and diagnostic labels. No forecast skill is claimed. Source response timestamps can change without observations changing; every raw revision is archived, while equivalent observation pages retain original provenance. Refresh checks are logged separately.

Verification of the official raw ensemble is separate from the production pipeline:

```powershell
.\.venv\Scripts\python.exe -m awf.verify
.\.venv\Scripts\python.exe scripts/power_analysis.py
```

It scores hindcast, retrospectively retrieved operational and prospective operational tiers separately and writes `evidence/phase3_verification.json`.

See [STATUS.md](STATUS.md) and [pipeline verification evidence](evidence/phase2_pipeline_verification.json) for progress and limitations.

## Data

Temperature, precipitation, new snowfall and snow depth are separate quantities. Missing snowfall is not treated as zero. Unsupported results remain unavailable.

Each track declares its own reference period in `config/project.json`: 1996-2025 for current points and 1991-2020 for separate historical sites, both with a 20-complete-month minimum and no missing days. At current points this yields December temperature climatology at Thunder Bay only; every other variable reports its measured count. Current-point snowfall is an explicit unavailability panel. Station-history gaps prevent transferring older records to current sites. Raw model ensembles are uncalibrated, and no forecast skill has been established.

- [Source audit](docs/DATA_SOURCE_AUDIT.md)
- [Station coverage](docs/STATION_COVERAGE_AUDIT.md)
- [CanSIPS samples](docs/CANSIPS_SAMPLE_AUDIT.md)
- [Specification](docs/PROJECT_SPECIFICATION.md)

Raw downloads, generated outputs and the virtual environment are excluded from Git. No scheduled task is installed.

## License

[MIT](LICENSE) for project code.

Data Source: Environment and Climate Change Canada. Weather data retain the [ECCC Data Services End-use Licence](https://eccc-msc.github.io/open-data/licence/readme_en/). See [DATA_ATTRIBUTION.md](DATA_ATTRIBUTION.md). This project is not affiliated with or endorsed by ECCC.
