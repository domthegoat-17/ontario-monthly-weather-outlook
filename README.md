# AWF: Adaptive Weather Forecasting for Ontario

**Live forecast: https://domthegoat-17.github.io/ontario-monthly-weather-outlook/**

AWF forecasts daily highs, lows and the chance of precipitation for 23 Ontario cities, from today out to 7 days. It learns every day from what actually happened, and it keeps score of itself in public. All outputs are labelled experimental: this is a personal research project, not an official forecast.

The project has two tracks:

- **Daily track** (the live forecast). AWF v2 takes the newest GEM, ECMWF and GFS model forecasts and corrects them using what each model has recently got wrong at each city, learned from Environment and Climate Change Canada (ECCC) observations. A station-network model that learns from 70 upwind stations across the Prairies, the US Midwest, the Great Lakes and Quebec runs alongside it and fills in when model forecasts are missing.
- **Monthly track**. Monthly observation summaries, station climatology and uncalibrated CanSIPS diagnostics, with a separate verification of the raw ensemble.

## What you can see

- **Forecast dashboard**: a weather-app style page with a city picker, today's forecast, a 7-day list, a temperature chart, an interactive regional map (current conditions, and a view of which stations' weather is pushing the forecast up or down), an accuracy summary, and an About section with the method, station table and downloads.
- **Scoreboard**: scores every archived AWF forecast against what was observed, side by side with the raw GEM, ECMWF and GFS forecasts, their three-model average, the station-network model and normal temperatures, so you can see whether AWF is really beating the models it learns from. Rules in [docs/SCOREBOARD.md](docs/SCOREBOARD.md).
- **Weather web**: a research view linking Ontario weather events to global drivers such as the Arctic Oscillation and tropical storms. Details in [docs/WEATHER_WEB.md](docs/WEATHER_WEB.md).

## How it stays up to date

The live site is rebuilt in the cloud every morning by GitHub Actions ([.github/workflows/daily.yml](.github/workflows/daily.yml)), at 09:30 Toronto time in winter and 10:30 in summer. Each run fetches the newest observations and model forecasts, updates what AWF has learned, issues and archives a new forecast, rescores the scoreboard and publishes the pages to GitHub Pages. No computer needs to be on.

The archives each run learns from (station observations, model forecast history, every issued forecast) are too large for Git, so they travel between runs as one compressed file attached to the [`awf-state` release](../../releases/tag/awf-state). `scripts/ci_state.py` packs and restores it, and the previous copy is kept as a backup. If a run fails, the last good forecast stays online and the next run picks up from the last good data.

To run an update right now instead of waiting for the morning:

```powershell
gh workflow run daily.yml
```

or press **Run workflow** on the repository's Actions tab.

## Run it on your own computer

Double-click `update.bat` in the project folder (or type `update` in a terminal there). It fetches the newest data, re-runs the forecast, rebuilds the dashboard and scoreboard, and opens the dashboard. It needs the project's `.venv` (see Setup). The same thing by hand:

```powershell
.\.venv\Scripts\python.exe -m awf.daily              # fetch, learn, forecast, archive, verify, render
.\.venv\Scripts\python.exe -m awf.daily --offline    # replay from archived responses only
.\.venv\Scripts\python.exe -m awf.scoreboard         # rescore archived forecasts, no network
```

Then open `outputs/daily/dashboard/index.html`. On a fresh clone the first online run downloads the network history from 2000 (about 400 requests, roughly 25 minutes, mostly waiting on NCEI); every response is archived in `data/raw/daily` (gitignored) and later runs refresh only the last two months.

A Windows scheduled task, "AWF Daily Adaptive Update", can also run it locally at 09:30 (`scripts/schedule_daily.py`; remove it with `scripts/schedule_daily.py --remove --yes`). With the cloud run in place it is optional.

## How good is it

AWF v2 was tested once on a frozen holdout, 2025-04-01 to 2026-12-01, with settings fixed beforehand (about 13,700 cases per lead). Full results: [docs/AWF_V2_CORRECTION_LAYER.md](docs/AWF_V2_CORRECTION_LAYER.md).

| Day-1 forecast | AWF v2 | Raw three-model mean | Bias-corrected three-model mean | Station-network model |
| --- | --- | --- | --- | --- |
| High temperature error (MAE) | 1.19 degC | 1.42 degC | 1.21 degC | 2.21 degC |
| Low temperature error (MAE) | 1.43 degC | | 1.49 degC | |

Precipitation-chance Brier skill on day 1 is 0.49, against 0.32 for counting how many models show rain, and it stays positive through day 6. 80% ranges contain the outcome 81 to 84% of the time. In plain terms: much better than the raw models, slightly better than routinely bias-corrected models for lows, level for highs, and much better for the chance of rain. The live scoreboard checks whether this holds up day by day.

The station-network model (method in [docs/DAILY_ADAPTIVE_MODEL.md](docs/DAILY_ADAPTIVE_MODEL.md)) was evaluated on 2015 to 2026 with settings frozen on 2010 to 2014:

| Lead | Max temp MAE | Climatology MAE | Skill vs climatology | Skill vs persistence |
| --- | --- | --- | --- | --- |
| Day 1 | 2.30 degC | 4.15 degC | 0.45 [0.44, 0.46] | 0.32 |
| Day 2 | 3.19 degC | 4.16 degC | 0.23 [0.22, 0.24] | 0.30 |
| Day 3 | 3.69 degC | 4.15 degC | 0.11 [0.10, 0.12] | 0.25 |
| Day 5 | 4.00 degC | 4.15 degC | 0.04 [0.03, 0.05] | 0.24 |
| Day 7 | 4.12 degC | 4.16 degC | 0.01 [0.00, 0.02] | 0.25 |

Re-tune or re-evaluate (tuning overwrites the frozen settings, so do it only deliberately):

```powershell
.\.venv\Scripts\python.exe -m awf.daily_eval tune
.\.venv\Scripts\python.exe -m awf.daily_eval evaluate
.\.venv\Scripts\python.exe scripts/verify_daily.py
```

## Setup

Tested with Python 3.14 on Windows. The daily forecast itself needs only NumPy (`requirements-daily.txt`, which the cloud run uses). From the repository root:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-phase1.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-research.txt   # weather web and residual learner only
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests include a small, verified Toronto City observation sample from December 2020. It is historical data, not live weather. The GRIB integration test skips when the local raw archive is absent. Install dependencies before running offline.

## Monthly track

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

Raw downloads, generated outputs and the virtual environment are excluded from Git.

The daily track also uses NOAA NCEI GHCN-Daily and NOAA National Weather Service daily climate reports (US government data).

## License

[MIT](LICENSE) for project code.

Data Source: Environment and Climate Change Canada. Canadian weather data retain the [ECCC Data Services End-use Licence](https://eccc-msc.github.io/open-data/licence/readme_en/). See [DATA_ATTRIBUTION.md](DATA_ATTRIBUTION.md). This project is not affiliated with or endorsed by ECCC.
