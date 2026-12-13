# AWF v2: adaptive correction layer on professional model forecasts

Status: experimental. Tested once on a frozen holdout, 2025-04-01 to 2026-12-01. Not an official forecast.

## Why

The earlier comparison (`evidence/nwp_comparison.json`, `scripts/compare_nwp.py`) showed the statistical station-network model (AWF v1) was far behind the professional numerical models. Its day-1 high temperature error matched what the three models achieve at day 6. A station network cannot see the atmosphere the way a global model does. What a local learner can do well is learn how each model errs at each city. That is the role AWF v2 takes.

## What it does

For each of the 53 Ontario cities, both temperature variables, precipitation, and each lead from 0 (the issue day) to 7, AWF v2 learns online from ECCC observations (`awf/mos.py`):

- Max and min temperature: an exponentially weighted ridge regression. The target is observed minus climatology. The predictors are GEM, ECMWF IFS and GFS minus climatology, plus a seasonal cycle. Weights start as an equal three-model average with no correction and move as evidence accumulates. With forgetting 0.995, observations have a half-life of about 140 days.
- Chance of 1 mm or more: online logistic regression on the fraction of models with 1 mm or more, the mean log model amount, and climatological frequency.
- Expected amount: online regression of observed on mean model amount.
- Spread: exponentially weighted error of the corrected forecast itself. The 80% interval covered 81-84% of test outcomes.

Climatology is the trend-aware edition from `awf/adaptive.py`, chosen by issue year. A missing model is replaced by the mean of the available ones and counted (`models_used`). If no model forecast is available for a city, the published entry falls back to AWF v1 and is labelled `statistical_fallback`.

## Data and timing

- Model forecasts: Open-Meteo Previous Runs API (CC BY 4.0). The history comes from `scripts/fetch_nwp_archive.py` (GEM and ECMWF from 2024-02, GFS from 2021-04, for the 11 original cities; all three models from 2024-02 for every city added since), stored raw in `data/raw/nwp_comparison`. Live responses are saved by every daily run in `data/raw/nwp_live`. They also extend the history with the last 40 days. A city added to the network gets its model history from `awf.nwp.backfill_archive`, which every daily run calls with a request budget, so a batch of new cities fills in over the first few runs. The settings were chosen on the 23 cities of the time, on development data before 2025-04; the 30 cities added on 2026-12-13 use them unchanged and played no part in choosing them, so their scores are out of sample too.
- Hourly values are reduced to the ECCC climate day (06 to 06 UTC) as max, min and total. A day counts only if all 24 hours are present.
- Conservative lead mapping (`awf/nwp.py`): day L is trained and tested on the archived value made L+1 days earlier. Live day L uses the newest run, started at 00 UTC on the issue date or later. For every hour of the target day, that run is no older than the tested one. The issue date is the UTC date 10 hours earlier, by which time the 00 UTC runs are normally published.
- Observations reach the learner two days after the issue date, as ECCC daily values do in practice.
- Day 7 would need an archived value from 8 days earlier, which the archive does not keep. Day 7 therefore reuses day-6 inputs in the test and is not a separate test of the live day-7 forecast.

## How it was tested

`awf/mos_eval.py`:

| Period | Use |
| --- | --- |
| 2024-02-01 to 2024-03-31 | warm-up, learning only |
| 2024-04-01 to 2025-03-31 | development: every design and setting choice |
| 2025-04-01 to 2026-12-01 | test (holdout): scored once |

- Tuning used two rounds, 220 trials in total, on development data only. Round 1 (120 trials) tested forgetting, ridge, seasonal terms, the AWF v1 forecast as an extra predictor, and cross-variable terms. Round 2 (100 trials) searched below the round-1 ridge edge and tried a recent-bias predictor. The objective landscape was flat: the top settings were within 0.002 of each other. Both rounds are in `config/awf_v2.json`.
- One bug in my own code was found and fixed during development, before freezing. Learning updates had recomputed features at learning time, which could let a recent-bias feature see errors not yet known at issue. Features are now cached at issue time and reused. This had no effect on the selected settings, which use no such feature.
- The frozen manifest and all code were committed (`cc63a02`) before the test was scored. The evaluation records the manifest hash (`fbf3119f7a342f3f`).
- Every forecaster is scored on identical cases: all three models present, each model's trailing bias available, and an observation present. That gives about 13,700 cases per lead and variable.
- The bar to beat is the three-model mean, with each model's trailing 30-day mean error removed using only errors known at issue ("bias-corrected consensus"). It stands in for the routine post-processing behind commercial forecasts. Intervals resample calendar months, because fewer than five whole years exist. This understates uncertainty.

## Results on the test period

Mean absolute error in degC (lower is better). Skill is the fraction of error removed relative to the bias-corrected consensus.

| Lead | High: AWF v2 | Bias-corrected consensus | Raw consensus | AWF v1 | Skill vs consensus [95% CI] | Low: AWF v2 | Consensus | Skill [95% CI] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 0.99 | 1.00 | 1.22 | n/a | 0.010 [-0.006, 0.025] | 1.23 | 1.29 | 0.047 [0.038, 0.058] |
| 1 | 1.19 | 1.21 | 1.42 | 2.21 | 0.012 [-0.001, 0.024] | 1.43 | 1.49 | 0.040 [0.029, 0.051] |
| 2 | 1.37 | 1.39 | 1.60 | 3.09 | 0.010 [-0.004, 0.024] | 1.58 | 1.64 | 0.037 [0.021, 0.052] |
| 3 | 1.59 | 1.60 | 1.78 | 3.51 | 0.010 [-0.005, 0.024] | 1.74 | 1.81 | 0.035 [0.020, 0.050] |
| 4 | 1.81 | 1.85 | 1.99 | 3.64 | 0.022 [0.004, 0.038] | 1.95 | 2.02 | 0.034 [0.022, 0.045] |
| 5 | 2.22 | 2.23 | 2.34 | 3.72 | 0.002 [-0.017, 0.019] | 2.23 | 2.27 | 0.021 [0.004, 0.038] |
| 6 | 2.57 | 2.57 | 2.64 | 3.76 | 0.000 [-0.021, 0.020] | 2.40 | 2.43 | 0.015 [-0.002, 0.034] |

Climatology MAE is about 3.8 degC for highs and 3.7 degC for lows at every lead. AWF v1 is scored at the same lead counted from the issue date, which favours it. On unusual days (observed at least two standard deviations from normal), the day-1 high MAE is 1.78 for AWF v2 against 1.92 for the consensus. Bias is at most 0.16 degC in size at every lead.

Chance of 1 mm or more, Brier skill relative to climatology (higher is better):

| Lead | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AWF v2 | 0.57 | 0.49 | 0.45 | 0.39 | 0.29 | 0.20 | 0.12 |
| Fraction of models with 1 mm or more | 0.47 | 0.32 | 0.26 | 0.20 | 0.11 | 0.00 | -0.12 |

The expected amount improves on the model mean at leads 0 to 3: 1.86 against 2.04 mm MAE at day 1. From day 4 it is about equal.

## Interpretation

- Against what AWF used to be: day-1 high error fell from 2.21 to 1.19 degC (46%), and useful skill now reaches day 6 instead of fading by day 3.
- Against the raw models: 14-18% lower high temperature error at days 0 to 2, 19-22% lower for lows, and much better precipitation probabilities.
- Against the models with routine bias correction: lows are 2-5% better, and that difference is outside the interval at leads 0 to 5. Highs are about 1% better, with intervals that touch or include zero, so highs are best described as matching it. The large gain is in precipitation chance, where AWF v2 stays useful through day 6 and the raw model count does not.
- Diagnostic ablations on the test period, not used for selection: no forgetting scored marginally better than the selected 0.995 (day-1 high 1.188 against 1.190, low 1.426 against 1.432), and faster forgetting (0.97) was worse. Model biases at these cities were stable enough that more memory helped slightly. Adding the v1 forecast as an extra predictor changed nothing. The station-network model adds no information the models lack.

## Limitations

1. The test period overlaps the earlier raw-model comparison, which motivated building a correction layer. No AWF v2 setting was chosen on test data.
2. Retrospective scores use ECCC values as later published.
3. Fewer than two years of test data and month-block intervals. Seasonal differences are visible but not well estimated. The day-1 high error is 1.62 in spring against 1.01 to 1.09 in other seasons.
4. The live path depends on Open-Meteo. An outage falls back to AWF v1, labelled, with degraded health.
5. Commercial services such as The Weather Network may use more inputs (higher-resolution models, forecaster edits). Their issued forecasts are not publicly archived, so they could not be compared directly.
6. Snowfall amounts are still not forecast. The derived frozen-precipitation chance is unverified.

## Commands

```powershell
.\.venv\Scripts\python.exe scripts/fetch_nwp_archive.py      # model history (resumable)
.\.venv\Scripts\python.exe -m awf.mos_eval tune              # development only; rewrites config/awf_v2.json
.\.venv\Scripts\python.exe -m awf.mos_eval evaluate          # frozen holdout test
.\.venv\Scripts\python.exe -m awf.daily                      # live update, publishes AWF v2
```

Running `tune` again changes the frozen settings. Any later test would then need a new holdout period that starts after the new freeze.
