# AWF: Adaptive Weather Forecasting for Ontario

A Python project with two tracks:

- **Daily adaptive track** (new). Forecasts daily max and min temperature and the chance of precipitation for 23 Ontario cities, 1 to 7 days ahead. It learns from 70 stations across the Prairies, the US Midwest, the Great Lakes and Quebec, because most Ontario weather arrives from upwind. The model updates every day as new observations arrive. It has an offline dashboard and a holdout evaluation. Label: experimental.
- **Monthly track**. Monthly observation summaries, station climatology and uncalibrated CanSIPS diagnostics, with a separate verification of the raw ensemble.

## Daily adaptive track

```powershell
.\.venv\Scripts\python.exe -m awf.daily              # fetch, learn, forecast, archive, verify, render
.\.venv\Scripts\python.exe -m awf.daily --offline    # replay from archived responses only
```

On a fresh clone the first online run downloads the network history from 2000 (about 400 requests, roughly 25 minutes, mostly waiting on NCEI). Every response is archived in `data/raw/daily`, which is gitignored, and later runs refresh only the last two months. Open `outputs/daily/dashboard/index.html` in a browser. It works offline and shows, per city, today's forecast, a 7-day list, a temperature chart, a regional map (with a view of which stations' weather is pushing the forecast up or down) and a short accuracy summary. Method details, the station table and downloads are in the collapsed About section.

Holdout results (2015 to 2026, settings frozen on 2010-2014, 95% intervals from resampling whole years):

| Lead | Max temp MAE | Climatology MAE | Skill vs climatology | Skill vs persistence |
| --- | --- | --- | --- | --- |
| Day 1 | 2.30 degC | 4.15 degC | 0.45 [0.44, 0.46] | 0.32 |
| Day 2 | 3.19 degC | 4.16 degC | 0.23 [0.22, 0.24] | 0.30 |
| Day 3 | 3.69 degC | 4.15 degC | 0.11 [0.10, 0.12] | 0.25 |
| Day 5 | 4.00 degC | 4.15 degC | 0.04 [0.03, 0.05] | 0.24 |
| Day 7 | 4.12 degC | 4.16 degC | 0.01 [0.00, 0.02] | 0.25 |

Without the upstream network, day-1 skill falls from 0.45 to 0.26. Precipitation occurrence (at least 1 mm) has Brier skill 0.14 on day 1 and about zero from day 3. This is a transparent statistical model, not a replacement for professional forecasts, which were not available for comparison and are expected to be better at short leads. See [the method](docs/DAILY_ADAPTIVE_MODEL.md).

Re-tune or re-evaluate (tuning overwrites the frozen settings, so do it only deliberately):

```powershell
.\.venv\Scripts\python.exe -m awf.daily_eval tune
.\.venv\Scripts\python.exe -m awf.daily_eval evaluate
.\.venv\Scripts\python.exe scripts/verify_daily.py
```

Daily scheduling: the Windows task "AWF Daily Adaptive Update" was installed with the user's approval on 2026-12-08. It runs daily at 09:30, catches up after the computer was off or asleep, runs windowless (`pythonw scripts/run_daily_task.pyw`), and logs to `logs/daily_task.log`. Remove it with `scripts/schedule_daily.py --remove --yes`. `scripts/schedule_daily.py` defaults to a dry run, and `--inspect` shows the last and next run. It runs only while the computer is on and you are logged in.

## Setup

Tested with Python 3.14 on Windows. From the repository root:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-phase1.txt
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

Raw downloads, generated outputs and the virtual environment are excluded from Git. The only scheduled task is the daily update described above.

The daily track also uses NOAA NCEI GHCN-Daily and NOAA National Weather Service daily climate reports (US government data).

## License

[MIT](LICENSE) for project code.

Data Source: Environment and Climate Change Canada. Canadian weather data retain the [ECCC Data Services End-use Licence](https://eccc-msc.github.io/open-data/licence/readme_en/). See [DATA_ATTRIBUTION.md](DATA_ATTRIBUTION.md). This project is not affiliated with or endorsed by ECCC.
