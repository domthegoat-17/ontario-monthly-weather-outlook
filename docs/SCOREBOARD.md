# Accuracy scoreboard

Added 2026-12-11. Answers one question: is AWF more accurate than the forecasts it learns from?

## What it does

Every daily run archives each AWF v2 issue in `data/daily/forecast_archive_v2`, including the raw GEM, ECMWF and GFS values AWF started from, the station-network model and normal temperatures. `awf/scoreboard.py` scores all of them against ECCC observations once the valid day is observed, and writes:

- `outputs/daily/scoreboard/scoreboard.json`: aggregates (no per-case rows)
- `outputs/daily/scoreboard/index.html`: the scoreboard page, linked from the dashboard header

The daily update rebuilds it after publishing. A scoreboard failure is printed and never blocks a forecast.

## Rules

- Only the first archived issue for each issue date, city and lead counts.
- Only entries from the correction layer (source `awf_v2`) are scored; fallback entries are skipped.
- A case counts for a variable only when AWF, all three raw models and normals are present, so every source is judged on identical cases. "Three models averaged" is the plain mean of the raw values.
- Preliminary observations are skipped.
- Metrics per variable (highs, lows) and lead (0 = issue day, up to 7): MAE, bias, RMSE, share of cases where AWF was closer, and the AWF minus rival MAE difference with a 95% interval from resampling whole issue days.
- Verdicts need at least 14 issue days. "Beats all" also needs every interval to stay below zero.
- Rain chance uses the Brier score. Raw model rain probabilities are not archived, so AWF is compared with the station network and normal odds only.

The page also shows the frozen back-test (`evidence/awf_v2_holdout_test.json`) as context, clearly labelled.

## Run

```powershell
.\.venv\Scripts\python.exe -m awf.scoreboard
```

Reads archives and observations only, no network.
