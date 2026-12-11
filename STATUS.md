# Project status

Updated 2026-12-08. AWF v2, a correction layer on professional model forecasts, is now the published daily forecast (section below). Before that, a daily adaptive track was added at the user's request (make AWF learn from everyday data and use upstream weather to forecast Ontario). It is working end to end and evaluated on a frozen holdout. The monthly track is unchanged from 2026-12-07; its section follows. Nothing here is a professionally validated forecast. Daily outputs are labelled experimental.

## Cloud hosting on GitHub (2026-12-11, user approved)

- Live site: https://domthegoat-17.github.io/ontario-monthly-weather-outlook/ (dashboard, scoreboard, weather web).
- `.github/workflows/daily.yml` runs `python -m awf.daily` daily at 14:30 UTC (09:30 Toronto in winter) and on demand (`gh workflow run daily.yml`), then deploys to GitHub Pages. Exit 2 (some sources unavailable) still publishes; any other failure keeps the last good site.
- Working data (data/raw/daily, data/raw/nwp_comparison, data/raw/nwp_live, data/daily, published outputs, newest 14 run folders) travels between runs as `awf-state.tar.gz` on the `awf-state` release, with the previous copy kept as `awf-state-previous.tar.gz`. `scripts/ci_state.py` packs, restores and builds the site. Raw data stays out of Git. About 45 MB compressed.
- Tested before enabling: restored the bundle into a clean clone and ran the full online update (exit 0, about 9 minutes, anchor 2026-12-09).
- The local Windows task is now optional. It had failed since 2026-12-09 with WinError 5 renaming data/raw/daily/manifest.json; the repository's .git folder is owned by another Windows account (CodexSandboxOffline), which is a likely cause.

## Research layer: weather web, residual learner, monthly re-tuning (2026-12-08)

Details in `docs/WEATHER_WEB.md`. None of this changes the published forecast.

- Weather web: 2,941 nodes and 6,056 edges linking Ontario events (including model misses) to 16 data-backed global drivers (NOAA CPC indices, BoM MJO, NOAA CSL, NSIDC, NCEI, IBTrACS, HMS). Each edge stores its data, and each driver/event-type pair has a lift with year-resampled intervals. Supported: AO+, NAO+ and PNA- with heat, and tropical remnants with heavy rain. No cold driver beats chance yet. Atmospheric rivers and lake effect have no data source.
- Article claims: NOAA Synoptic Discussions (183 reports) feed a swappable OpenAI-compatible LLM extractor (DeepSeek configured, key from `DEEPSEEK_API_KEY`). Quotes are verified against the article, each document is sent once, and spending is capped per run. Not run yet: no key set.
- Residual learner (scikit-learn, approved): about 1% better lows and under 1% better highs than AWF v2, on a second look at the already-used test period. Large-scale indices, snow and smoke add almost nothing. Proposal only.
- Monthly re-tuning: `python -m awf.retune propose` writes a proposal and never promotes (user decision). Approval is refused unless the comparison window is after the freeze, so the first approvable proposal comes after March 2027.
- Tests: 9 more in `tests/test_weather_web.py`, 82 in total.

## Daily task installed, model-change check (2026-12-08, user approved both)

- **Daily task**: Windows Task Scheduler entry "AWF Daily Adaptive Update", 09:30 local, catch-up after missed runs, windowless, 2-hour limit. Verified by a real run triggered from Task Scheduler (exit 0). The update lock now reclaims a lock whose process has ended (or that is over 6 hours old), so a killed run cannot block later mornings. Before this, a crash left the lock for manual inspection.
- **Model-change check** (`awf/drift.py`): each day, it compares each model's two-day error with the other two models, after removing that pair's seasonal cycle. The reference period stops 28 days before the 14-day window. A model is flagged only if its shift is at least 4 standard errors and 1.5 times the others' (so a GEM jump does not also blame ECMWF and GFS). "watch" means flagged today. "likely model change" means flagged on 22 of the last 28 days, and suggests an off-cycle `python -m awf.retune propose`. On a synthetic +2 degC upgrade: watch by day 10, likely by day 30. Over the real archive (every second day, 2025 to 2026): 11 watch days, 0 likely-change days, none today. Shown in the forecast JSON (`awf_v2.model_change_check`), in health advisories and on the dashboard.
- Tests: 85 + 4 lock tests.

## AWF v2: correction layer on GEM, ECMWF and GFS (2026-12-08)

At the user's request, AWF was rebuilt as an adaptive correction layer on professional model forecasts, after `evidence/nwp_comparison.json` showed the statistical network model was far behind them. Method, test design and full results: `docs/AWF_V2_CORRECTION_LAYER.md`. The published daily forecast is now AWF v2 (schema `daily-2.0.0`). The statistical model below still runs: its forecasts are published as `forecasts_statistical`, archived as before, and used, labelled, for any city or day without model forecasts.

- Modules: `awf/nwp.py` (Open-Meteo retrieval and climate-day reduction), `awf/mos.py` (online correction layer), `awf/mos_eval.py` (development tuning and frozen holdout test). Model history for all 23 cities is in `data/raw/nwp_comparison`, and live responses are in `data/raw/nwp_live` (both gitignored).
- Testing data: development 2024-04 to 2025-03 (220 trials over two rounds), test 2025-04-01 to 2026-12-01 scored once. The frozen manifest `config/awf_v2.json` was committed in `cc63a02` before scoring. Results: `evidence/awf_v2_holdout_test.json`.
- Test results, about 13,700 identical cases per lead: day-1 high MAE 1.19 degC (AWF v1: 2.21; raw three-model mean: 1.42; bias-corrected three-model mean: 1.21, skill 0.012 [-0.001, 0.024]). Day-1 low MAE 1.43 against 1.49 for the bias-corrected mean (skill 0.04 [0.03, 0.05]). Day-1 precipitation-chance Brier skill 0.49, against 0.32 for counting models; it stays positive through day 6, where the model count reaches -0.12. 80% intervals cover 81-84%.
- Honest reading: AWF v2 is much better than v1 and the raw models, slightly better than routinely bias-corrected models for lows, level with them for highs, and much better for precipitation chance.
- Lead mapping is conservative: day L is tested on archived model values older than the live inputs. Day 7 reuses day-6 test inputs and is labelled not separately tested.
- Checks: 73 tests pass (8 new in `tests/test_awf_v2.py`: bias learning, future-observation leakage, live-input isolation, missing model, lead mapping, climate-day completeness, holdout guard). `scripts/verify_daily.py` now also checks the v2 live run, a model-feed outage, and fallback to statistical with degraded health.
- Bug caught by the verification script and fixed: when observations end early, the date axis did not reach the issue date + 7.

## Daily adaptive track (2026-12-08)

Method and limitations: `docs/DAILY_ADAPTIVE_MODEL.md`.

Built:

- Network of 70 stations (`config/daily_network.json`): 23 Ontario targets, 18 Canadian upstream and neighbouring stations (ECCC), and 29 US first-order stations (NOAA GHCN-Daily). The 12 targets added on 2026-12-08 (Kitchener-Waterloo, Elora near Guelph, Hamilton, Vineland (Niagara), Brantford, Sarnia, Oshawa, Peterborough, Kingston, Cornwall, Muskoka, Pembroke) carry `patterns: false`: they are forecast with the frozen settings but do not enter the network patterns, so the tuned model for the original 11 targets is exactly unchanged (tested). Guelph has no current long-record station; Elora RCS, about 20 km away, is used and labelled as such. Vineland Station RCS stands in for St. Catharines, whose airport station reports no precipitation. Belleville was skipped because its daily reports lag about four days. The latest US days come from NWS daily climate reports, labelled preliminary and replaced by GHCN-Daily when published.
- Retrieval with provenance (`awf/daily_sources.py`). 1,000+ responses are archived in `data/raw/daily` (gitignored). Fixed date blocks keep URLs stable, and the last 62 days are refreshed each run. A failed refresh falls back to the archived copy and is recorded as an error.
- Model (`awf/adaptive.py`): trend-aware climatology refit each 1 January on earlier data only; 16 network pattern components fitted on 2000-2009; exponentially weighted ridge regressions per target, variable and lead, updated daily; online logistic precipitation occurrence; 50-member seasonal analogs; online stacking of members; spread from recent blend error. Exact attribution of each day-1 and day-2 max temperature forecast to every network station.
- Evaluation (`awf/daily_eval.py`): settings tuned on 2010-2014 only, frozen in `config/daily_model.json`, then the 2015-2026 holdout scored once, with whole-year bootstrap intervals and two diagnostic ablations.
- Daily command (`python -m awf.daily`): fetch, replay, forecast from the latest well-observed day, archive the issue immutably (content-hashed; the first issue per anchor is the one verified), prospective verification, publish JSON and CSV, render the offline dashboard.
- Dashboard (`outputs/daily/dashboard/index.html`), self-contained and offline, redesigned 2026-12-08 as a single weather-app style page: city picker, hero card, 7-day range bars, tiles (normal, precipitation, snow estimate, accuracy), temperature chart, regional map with Conditions and What's driving it views, accuracy bars, and a collapsed About section with method, station table and downloads. Dates already passed are hidden from the 7-day list (they stay in the forecast archive for verification). Carries the attribution footer.
- Scheduling (`scripts/schedule_daily.py`): the Windows task "AWF Daily Adaptive Update" was installed with the user's approval on 2026-12-08. It runs daily at 09:30, catches up after the computer was off or asleep, runs windowless (`pythonw scripts/run_daily_task.pyw`), and logs to `logs/daily_task.log`. Remove it with `scripts/schedule_daily.py --remove --yes`.

Tuning outcome: the best forgetting factor was 1.0, meaning no discounting of old data. Faster forgetting (0.999, 0.998, 0.995) scored worse on the tuning period, and 0.998 also scored worse on the holdout. The model still updates every day; the upstream-to-Ontario relationships are stable enough that more memory beats faster adaptation. Adaptation that does help: daily learning, stacking weights (about 100-day memory), error spread, and yearly trend-aware climatology refits.

Holdout, 2015-01-01 to 2026-12-01, 12 years, about 42,000 scored forecasts per lead and variable:

| Lead | Max temp MAE | Clim | Skill vs clim [95% CI] | vs persistence | Min temp skill | Precip >= 1 mm Brier skill | No-upstream max temp skill |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2.30 | 4.15 | 0.45 [0.44, 0.46] | 0.32 | 0.46 | 0.14 [0.13, 0.15] | 0.26 |
| 2 | 3.19 | 4.16 | 0.23 [0.22, 0.24] | 0.30 | 0.24 | 0.02 | 0.09 |
| 3 | 3.69 | 4.15 | 0.11 [0.10, 0.12] | 0.25 | 0.12 | 0.00 | 0.04 |
| 4 | 3.89 | 4.16 | 0.06 | 0.24 | 0.07 | 0.00 | 0.02 |
| 5 | 4.00 | 4.15 | 0.04 | 0.24 | 0.04 | 0.00 | 0.01 |
| 7 | 4.12 | 4.16 | 0.01 [0.00, 0.02] | 0.25 | 0.01 | 0.00 | 0.00 |

Temperatures are in degC. Max temperature skill is MAE skill; CRPS skill is within 0.01 of it. 80% intervals cover 79-82% of outcomes. Bias is under 0.05 degC at leads 1-3 and grows to -0.2 degC at lead 7. Day-1 max temperature skill by station ranges from 0.40 (Thunder Bay) to 0.49 (London); Toronto day-1 MAE is 1.89 degC.

Checks (2026-12-08): 64 tests pass (52 existing plus 12 new: source parsing, a future-data leakage test, a prior-year climatology test, a learned-upstream-signal test, attribution exactness, archive and prospective rules, and module separation). `scripts/verify_daily.py` passed on real archived data: two offline updates published identical run `b9c0ea45aff908971852`; a simulated total outage and a truncated-data run both kept the published forecast and reported stale health (`evidence/daily_pipeline_verification.json`). Live updates on 2026-12-08 published with health ok and anchor 2026-12-07.

Issues found and fixed during the build: the first blend (inverse-error weights) was worse than its regression member and was replaced by online stacking before tuning. Forecasts beyond the end of the data array used the wrong date's climatology. This affected only live leads 2-7, not the retrospective scores, and was fixed before release; the one forecast archived before the fix was deleted, so the prospective record starts with the corrected model. Two dashboard script errors were caught by rendering in headless Edge.

Daily limitations:

1. Retrospective scores use later quality-controlled observations. Live runs use preliminary NWS values and ECCC values of unknown finality.
2. ECCC daily values arrive about two days late, so the anchor is usually one to two days before the run, and lead 1 may already have passed.
3. Superseded: the comparison with professional models was later made (`evidence/nwp_comparison.json`). They were far better, which led to AWF v2 above.
4. Climate-day definitions differ between ECCC and US stations, and no station series is homogenized.
5. Snowfall amounts are not forecast. A derived frozen-precipitation chance is shown, labelled and unverified.
6. The prospective tier has zero verified cases today and grows by one issue per day once the scheduler runs or the command is run manually.

# Monthly track (unchanged, 2026-12-07)

Phase 3 is complete in its revised, verification-first scope. Phases 1 and 2 remain as before. Scientific evidence gates are still partial.

## Completed

- Phase 1 audit: 41 station identifiers across 12 locations, 356,928 daily records, nine decoded CanSIPS samples.
- Phase 2 pipeline: validated observations, per-station climatology, 40-member ensemble decoding, immutable source archive, versioned CSV/JSON export, outage preservation.
- `update()` split into validated stages. Offline replay reproduced run `e4c6fadb744ac1e5f760` byte for byte before any behaviour change (commit `ccf8ff9`).
- Per-track reference periods recorded in `config/project.json` with written justifications (user-approved). Current points use 1996-2025. Historical sites use 1991-2020. Both require 20 complete months, with no missing days. Windows must be longer than their minimum year count.
- Unavailable climatology now reports its measured count, for example "16 of 20 required complete months in 1996-2025".
- Snowfall is retained at every current point as an explicit unavailability panel with measured counts (user-approved). No precipitation-to-snow conversion is used. Output schema is now 2.0.0.
- Fresh-clone bootstrap: `python -m awf.pipeline --bootstrap` fetches audited history pages into the verified archive. A corrupt audit object fails loudly and is never replaced.
- CanSIPS inventory expanded to every initialization month (approved listings): 372 hindcast months and 42 operational months (2023-07 lists no files), with no failures. All 744 hindcast temperature and precipitation listings carry all 12 leads.
- 58 operational lead-0 temperature and precipitation files downloaded for 2024-07 to 2026-11 (CanSIPS 3.x era, about 220 MB, in gitignored `data/raw`).
- `awf/verify.py` scores the official raw ensemble in three tiers that are never pooled. It reports MAE, signed bias and ensemble CRPS, plus MAE and CRPS skill against a rolling climatology built from at least 15 strictly prior years. It is not imported by the production pipeline, and a test enforces that.
- Analytic power calculation recorded in `evidence/phase3_power_analysis.json`, from measured inter-station correlation and autocorrelation.
- Candidate correction decision recorded: not run, not promoted, baseline preserved.

## Checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
.\.venv\Scripts\python.exe scripts/verify_pipeline.py 2026-12-05T00:00:00+00:00
.\.venv\Scripts\python.exe -m awf.verify
.\.venv\Scripts\python.exe scripts/power_analysis.py
git diff --check
```

Last run: 52 tests passed, 0 failed. One cleanup warning still comes from a mocked HTTP error. Cached replay produced run `db2a90f1656c0080cb9d`, identical across repeated updates. Same-target and changed-target outages preserved it, and 161 CSV rows passed metadata checks. Verification and power outputs were byte-identical across repeated runs. A simulated fresh clone failed cleanly with the bootstrap instruction. The live bootstrap itself was not exercised, because history-page fetches were outside the approved network scope.

## Verification results

Bias is forecast minus observation. Skill is computed only on cases that also have a 15-year prior baseline.

| Tier | Variable | Cases | Target months | Years | Bias | MAE | MAE skill | CRPS skill |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hindcast skill | Temperature | 10 | 1 | 1 | -0.66 degC | 1.16 degC | 0.10 (2 paired) | 0.19 |
| Hindcast skill | Precipitation | 10 | 1 | 1 | +4.9 mm | 13.3 mm | -0.64 (1 paired) | -0.64 |
| Retrospectively retrieved operational | Temperature | 217 | 28 | 3 | +0.62 degC | 1.38 degC | -0.17 (93 paired) | -0.10 |
| Retrospectively retrieved operational | Precipitation | 215 | 28 | 3 | +5.8 mm | 25.9 mm | +0.08 (54 paired) | +0.08 |
| Prospective operational | Both | 0 | 0 | 0 | none | none | none | none |

No whole-year interval exists for any tier. The specification requires whole-year resampling, and at least five years are needed. The operational tier spans three years. A month-resampled diagnostic interval is recorded, but it is too narrow because months within a year are not independent. Even so, it includes zero for both skill scores: temperature MAE skill runs from -0.53 to +0.07 and precipitation from -0.10 to +0.26. Only the temperature bias interval, +0.16 to +1.04 degC, excludes zero. The hindcast tier is one December (2020), because only Dec 1990, 1991 and 2020 hindcasts are cached and current-point records begin after 2000.

Interpretation: there is no evidence that the raw nearest-cell ensemble beats a prior-year station climatology at these points. The temperature result points the other way, and a warm bias is likely. These are small-sample results, labelled by tier, and not operational skill claims, except that the prospective tier will become one once completed months accrue.

## Power and candidate decision

Measured mean inter-station anomaly correlation is 0.85 for temperature and 0.23 for precipitation. Lag-1 monthly autocorrelation is 0.35 and 0.10. Under the specification's 15-prior-year rolling origin:

- December-only candidate: the best station has 16 paired Decembers, leaving 1 held-out year. No test is possible.
- All-months candidate: 71 held-out target months (2015-2020), 38.9 effective cases. Minimum detectable temperature correlation is 0.44, above the assumed 0.2-0.4 skill. Inadequate.
- All-months hindcast verification without training: 234 target months, 127 effective cases, detecting correlation of about 0.25. Adequate for a weak-claim hindcast skill statement, if hindcast files are approved.

The candidate was not run, because power is inadequate and no hindcast training data were approved. A documented decision not to promote is the expected outcome. No other model family was tried.

## Corrections to the previous handoff

Verified against code and data. Details are in the addendum to `docs/PHASE3_VERIFICATION_SCOPE.md`.

- The recommended 1996-2025 strict option publishes Thunder Bay temperature only, not four stations for temperature and precipitation.
- Snowfall absence is measured, but its instrumental cause is inferred: station metadata does not record instrumentation. London reported snowfall only from 2002-11 to 2004-11.
- Post-2000 record starts are confirmed. Automation of all eleven points is not.
- An operational forecast archive from 2023-07 exists. The prospective tier currently has zero scorable cases, not one.
- The fresh-clone blocker is the gitignored audit archive, not the committed evidence files. `data/raw` is 319 MB, not 2.1 GB.
- The December-only power problem is worse than stated. Pooling initialization months helps verification, not the candidate.

## Remaining limitations

1. Station moves and observing-day histories remain unresolved. Climatology is descriptive and homogeneity is unverified. No station joins.
2. Current-point climatology exists only for Thunder Bay December temperature. Anomalies and terciles remain unavailable elsewhere.
3. Category probabilities remain unavailable until encoded probability interval metadata is resolved. Operational listings do include ProbAboveNormal, ProbNearNormal and ProbBelowNormal files.
4. Publication times are unknown. Pre-month and in-month products cannot be separated for lead-0 files, and no mid-month update exists.
5. The CanSIPS 3.0 to 3.1 (2026-04-14) equivalence is documented as an infrastructure migration only.
6. The rolling prior-year climatology lags a warming trend, which favours the forecast in temperature skill. A trend-aware baseline is not implemented.
7. Hindcast verification at useful sample size needs about 500 lead-0 hindcast files (about 1.9 GB), which requires approval.
8. The prospective tier accrues one target month at a time, starting when December 2026 observations are complete.

## Later work

Phase 4 dashboard, runtime checks and scheduling support now exist for the daily track. The monthly track still has no dashboard panel. The daily scheduled task was installed on 2026-12-08 (see the top section). The requested UI reference image is absent, so colours remain the specification's estimates.

Use the project `.venv` only. Keep raw data and model binaries out of Git. Large or GPU dependencies, task registration and dropping snowfall require approval. Repository instructions remain in `AGENTS.md`.
