# AWF working notes

AWF forecasts highs, lows and chance of precipitation for 23 Ontario cities, days 0 to 7, and publishes a public site every day.

**Goal:** an independent predictor driven by AWF's own model plus live observations, not a blend of other forecasts. Judge changes against that. Today the headline is still the blend, clearly labelled.

## Commands

Run from the repository root (Python 3.14, `pip install -r requirements-daily.txt`).

```
python -m unittest discover -s tests          # all tests, under a minute, no network
python -m awf.daily                           # full update: fetch, learn, forecast, score, build pages
python -m awf.daily --offline                 # same, saved responses only
python -m awf.scoring.scoreboard --replay     # rescore, including the full record
python -m awf.own.evaluate evaluate           # own model back-test (slow)
python -m awf.blend.evaluate evaluate         # blend back-test (slow)
```

`tune` in either `evaluate` module overwrites frozen settings in `config/`. Do not run it casually: a new test period is needed afterwards.

## Layout

- `awf/daily.py`: the daily update, start to finish.
- `awf/sources/`: observations, model forecasts, verified raw archive.
- `awf/own/`: own model (`network.py`), observations only.
- `awf/blend/`: correction of GEM, ECMWF and GFS (`correction.py`), model-change check (`drift.py`).
- `awf/scoring/`: `scoreboard.py` and the pass mark, `gate.py`.
- `awf/hourly.py`: hour by hour values, shaped to follow the daily highs and lows. `awf/farm.py`: farm measures worked out from them, with sources.
- `awf/site/`: the four pages, each a self-contained HTML template.
- `research/`: offline studies. Never imported by the daily run. `own_model_upgrades.py` needs `requirements-research.txt`; its result is `evidence/own_model_upgrades.json`.
- `config/`, `evidence/`: frozen settings and saved results. The site reads both holdout files in `evidence/`.
- `data/`, `outputs/`, `logs/`: created at run time, never committed.

## Daily run and deploy

`.github/workflows/daily.yml` has three scheduled attempts, because GitHub often starts them hours late. Each one:

1. restores working data from `awf-state.tar.gz` on the `awf-state` release,
2. runs `python -m awf.daily --if-needed`,
3. saves the data back, keeping the previous copy as `awf-state-previous.tar.gz`,
4. builds the site with `scripts/ci_state.py site` and deploys it to GitHub Pages.

Exit codes: 0 fine, 2 published with some sources missing, 3 already complete (nothing is saved, but the site is deployed again in case an earlier deployment failed), 1 failed (the last good forecast stays online). The release holds the only copy of the forecast archives: never delete it.

Fallback order per city, set in each forecast's `source`: `awf_v2`, then `awf_v2_previous_run` (saved model run up to two days old), then `statistical_fallback` (own model). The site must label the last two.

The hourly and farm step runs after the daily forecast and never blocks it. Humidity, wind and snow come from one extra Open-Meteo request; without it those values show as not available. Hourly forecasts are archived in `data/daily/hourly_archive` and have not been scored yet, and the pages must say so until they are.

The free Open-Meteo service is for non-commercial use. Commercial use of this data needs a paid plan.

## Pass mark

The own model becomes the headline only when `gate.py` reports `passed`: at least 90 live issue days, highs and lows separately, 1 to 3 days ahead, with the whole 95% interval better than the corrected average. The gate only reports; switching is a deliberate change.

## Checks before a change ships

- Every forecast uses only data available at issue time. Keep the causality tests.
- Compare old and new forecasts on the same saved data. Do not change published values unless that was approved.
- Compare against the corrected average, not just the raw models. Keep live and replayed scores apart.
- Choose settings before 2025-04-01 and report results after it.
- Never edit archived forecasts in `data/daily/forecast_archive*`.
- Keep page addresses and look at changed pages at phone and desktop widths.

## Rules

- The public repo must look professional: no session logs, prompts or one-off scripts in git.
- No Claude credit lines (Co-Authored-By or Claude-Session) in commits.
- No em dashes anywhere, including page text and commit messages.
- Never expose or change secrets.
- Never push to main or rewrite history. Work on a branch and open a pull request.
