# AWF: Adaptive Weather Forecasting for Ontario

**Live forecast: https://domthegoat-17.github.io/ontario-monthly-weather-outlook/**

AWF forecasts daily highs, lows and the chance of precipitation for 23 Ontario cities, from today out to 7 days. It learns every day from what actually happened, and it keeps score of itself in public. All outputs are labelled experimental: this is a personal research project, not an official forecast.

The project has two tracks:

- **Daily track** (the live forecast). AWF v2 takes the newest GEM, ECMWF and GFS model forecasts and corrects them using what each model has recently got wrong at each city, learned from Environment and Climate Change Canada (ECCC) observations. A station-network model that learns from 70 upwind stations across the Prairies, the US Midwest, the Great Lakes and Quebec runs alongside it and fills in when model forecasts are missing.
- **Monthly track**. Monthly observation summaries, station climatology and uncalibrated CanSIPS diagnostics, with a separate verification of the raw ensemble.

## What you can see

- **Forecast dashboard**: a weather-app style page with a city picker, today's forecast, a 7-day list, a temperature chart, an interactive regional map (current conditions, and a view of which stations' weather is pushing the forecast up or down), an accuracy summary, and an About section with the method, station table and downloads.
- **Scoreboard**: scores every archived AWF forecast against what was observed, side by side with the raw GEM, ECMWF and GFS forecasts, their three-model average, the station-network model and normal temperatures, so you can see whether AWF is really beating the models it learns from. Rules in [docs/SCOREBOARD.md](docs/SCOREBOARD.md).
- **Weather web**: a research view linking Ontario weather events to global drivers such as the Arctic Oscillation and tropical storms. Details in [docs/WEATHER_WEB.md](docs/WEATHER_WEB.md). Great Lakes and ocean temperature drivers, and their test as forecast inputs, are in [docs/OCEAN_AND_WEB_FEATURES.md](docs/OCEAN_AND_WEB_FEATURES.md).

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
```

## Setup

Tested with Python 3.14 on Windows. The daily forecast itself needs only NumPy (`requirements-daily.txt`, which the cloud run uses). From the repository root:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-daily.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-grib.txt       # monthly track (CanSIPS GRIB decoding)
.\.venv\Scripts\python.exe -m pip install -r requirements-research.txt   # weather web and residual learner
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Tests include a small, verified Toronto City observation sample from December 2020 (historical data, not live weather). Monthly-track tests need `requirements-grib.txt`, and the GRIB integration test skips when the local raw archive is absent.

## Repository layout

```
awf/            the forecasting package (daily track, monthly track, scoreboard, website pages)
config/         station networks, model settings and frozen AWF v2 parameters
docs/           method write-ups for each part of the system
evidence/       frozen evaluation results that the dashboard and scoreboard display
scripts/        cloud state handling, the Windows scheduled task, and NWP back-test tools
tests/          unit tests and verified observation fixtures
update.bat      one-click local update on Windows
```

Raw downloads (`data/`), generated pages (`outputs/`) and logs are created at run time and kept out of Git.

## Monthly track

Monthly observation summaries, station climatology and uncalibrated CanSIPS ensemble diagnostics, with missing values and quality flags preserved. Configuration lives in `config/project.json`, stations in `config/proposed_locations.json`.

```powershell
.\.venv\Scripts\python.exe -m awf.pipeline --bootstrap   # first run on a fresh clone: fetch the audited station history
.\.venv\Scripts\python.exe -m awf.pipeline               # bounded update from official sources
.\.venv\Scripts\python.exe -m awf.pipeline --offline --as-of 2026-12-05T00:00:00+00:00
.\.venv\Scripts\python.exe -m awf.verify                 # score the raw CanSIPS ensemble
```

`outputs/latest.json` points to the newest JSON and CSV pair, and `outputs/health.json` records refresh failures. A failed update keeps the previous pair. `--as-of` sets the observation cutoff (with a two-day lag); it does not reconstruct what was published at that moment. No monthly forecast skill is claimed: raw ensembles are uncalibrated, and station-history gaps limit climatology at current observing sites.

## Data and license

Temperature, precipitation, new snowfall and snow depth are kept as separate quantities, and missing values are never treated as zero. Sources: Environment and Climate Change Canada (observations, CanSIPS), the Open-Meteo Previous Runs API (GEM, ECMWF and GFS forecasts), NOAA NCEI GHCN-Daily and NOAA National Weather Service daily climate reports. Details and licences: [DATA_ATTRIBUTION.md](DATA_ATTRIBUTION.md).

Code is [MIT](LICENSE) licensed. ECCC data retain the [ECCC Data Services End-use Licence](https://eccc-msc.github.io/open-data/licence/readme_en/). This project is not affiliated with or endorsed by ECCC.
