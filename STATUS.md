# Project status

Updated 2026-12-07. Phase 3 is complete in its revised, verification-first scope. Phases 1 and 2 remain as before. Scientific evidence gates are still partial. Nothing here is a validated forecast.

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

Phase 4 covers the dashboard, runtime checks and scheduling support. No dashboard or scheduled task exists. The requested UI reference image is absent.

Use the project `.venv` only. Keep raw data and model binaries out of Git. Large or GPU dependencies, task registration and dropping snowfall require approval. Repository instructions remain in `AGENTS.md`.
