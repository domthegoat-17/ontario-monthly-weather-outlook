# Ontario monthly outlook specification, draft 0.1

Status: Phase 1 design only. Real station coverage and CanSIPS samples are now audited in STATION_COVERAGE_AUDIT.md and CANSIPS_SAMPLE_AUDIT.md. Station-history and production probability metadata gates remain partial. This document specifies future behavior, not implemented forecast capabilities.

## Verified hardware and Phase 1 runtime

GPU: NVIDIA GeForce RTX 4070 Ti SUPER, 16 GB (nvidia-smi reports 16376 MiB). This corrects the earlier RTX 5080 assumption. CPU remains the baseline. Python 3.14.5 in the project .venv supports the pinned prebuilt Phase 1 ecCodes/NumPy decoder stack; real GRIB decoding passed. No GPU framework is installed or required.

## Product and configuration

A local CPU-compatible application for Ontario station points, initially the target specified in `config/project.json`. Target year/month, application issue/as-of time and location list are independent configuration fields. The initial target is 2026-12; no algorithm will branch on that month. Source issue time must come from the source, not from this configuration. Use timezone-aware UTC for retrieval/issue timestamps and explicit station day conventions for observations. Display timezone defaults to America/Toronto, with station-specific overrides where appropriate.

Final selection will contain 8-12 verified northern, southern and Great Lakes-affected points. No province-wide interpolation is planned. Administrative map boundaries must come from a verified government dataset. A station is not synonymous with its city; airport, urban and regional substitutes must be named accurately. Upstream model coverage may extend beyond Ontario.

Product types are separate:

1. Pre-month forecast: the actual published forecast was available before the station's target month began. Initialization before month start alone is insufficient.
2. In-month updated outlook: show issue date, observed-to-date and the source's full-month outlook separately. Only provide a remaining-month calculation if a defensible method exists.
3. Completed-month summary: show observations, completeness and verification of archived predictions. Never label a retrospectively generated result a live historical forecast.

## Targets and missingness

| Target | Definition and unit | Restrictions |
| --- | --- | --- |
| Monthly mean temperature | Arithmetic mean of the source's daily mean temperatures over all calendar dates of the month, degrees C | Preserve the source daily-mean definition; not necessarily a 24-hour hourly mean |
| Temperature anomaly | Monthly mean minus the same location/calendar-month display reference mean, degrees C | Explicit station mapping and reference period required |
| Monthly total precipitation | Sum of daily liquid-equivalent total precipitation, mm | Missing days never become zero; retain gauge/method changes |
| Monthly new snowfall | Sum of newly fallen daily snow depth, cm | Not snowpack depth and not a fixed-ratio conversion from precipitation |
| Snow depth | Depth on the ground at the source observation time, cm | May display last observation or separately defined monthly mean; never sum it |
| Snow water equivalent | Liquid-equivalent water content of snowpack at observation time, mm | Not available in the inspected station schemas; do not infer it from depth |
| Category probabilities | Below, near and above the specified reference distribution's tercile thresholds | Distinguish official model thresholds from observational thresholds |

Keep `null`, explicit zero, trace, missing flag, uncertain occurrence, accumulation over multiple days, estimate, impossible value and absent field distinct. Preserve both numeric value and original flag. No quantile is synthesized by adding a percentage around an estimate. No daily quantiles are summed to make monthly quantiles. Unsupported model outputs remain unavailable with a reason.

For an ongoing month, MTD accumulation is the sum of verified reported days with counts of expected, available, missing and estimated days. If incomplete, call it a partial observed sum, not a complete MTD amount. MTD temperature is the mean over available days, with coverage. No daily record dated after issue time is admitted to an historical update. If publication latency is not reconstructable, mark the evaluation limitation.

If a validated remaining-period method later exists, full-month total equals observed-to-date plus remaining total over non-overlapping periods. Full-month temperature equals the sum of observed daily means plus the predicted sum over remaining days, divided by the total days. Unobserved past days cannot be treated as future days or zeros. With no such method, preserve the official full-month outlook and MTD separately. Monthly products cannot infer daily events, storms or the last snowfall of winter.

## Climatology and uncertainty

Proposed display reference: 1991-2020, inclusive, conditional on coverage. Record published composite normals separately from a locally computed single-station climatology. The API's 1981-2010 normals must retain that label if used for comparison. Do not splice station records without documented justification and a discontinuity review.

Conservative initial calculation rule: require all days for a locally calculated monthly total or monthly mean to count as a complete observed outcome. Keep ECCC's published monthly values and their own valid-day counts separately, including incomplete ones. For each calendar month/variable, require at least 20 complete reference-period outcomes before publishing a locally estimated climatological distribution. This is a project threshold, not a claim of WMO certification. Reconsider availability at the Phase 1 audit; do not loosen it silently.

From eligible historical monthly outcomes, publish the arithmetic mean as the climatological expectation and optionally empirical median and 10th/90th percentiles, clearly labelled a historical distribution, not a calibrated 2026 interval. Define sample quantiles by linear interpolation between sorted values at index `(n-1)*p`. Terciles use p=1/3 and 2/3; below is `< q1`, near is `>= q1 and <= q2`, above is `> q2`. Report tie effects and sample frequencies rather than forcing exactly equal category counts, particularly for zero snowfall. No probabilities or intervals without an eligible distribution.

For the official outlook, publish only quantities supported by decoded numerical products. Start with official monthly temperature and precipitation category probabilities, preserving their reference period, grid cell, units and source version. Do not derive amounts from category probabilities. Raw ensemble rates can become accumulations only after verifying temporal semantics and integration intervals. Official model climate and station climate are not interchangeable. Nearest native grid-cell mapping is the proposed transparent point method, with deterministic tie-breaking, reported station-to-cell distance and actual decoded cell centre. No downscaling skill is implied. Grid dimensions and scanning order require validation first.

## Architecture and provenance

Planned stages: A retrieve/cache, B validate/normalize, C construct features, D baseline/inference, E evaluate/calibrate/promote, F publish/export. Production inference never retrains a candidate. Training/evaluation modules and the interface remain separate.

Planned directories: `data/raw`, `data/normalized`, `outputs/<schema_version>/<run_id>`, `experiments`, `models`, `logs`. Only code, configurations, small audit evidence and small test fixtures enter Git. Verified real fixtures must retain provenance and attribution; synthetic fixtures must be explicitly identified and used only in tests. Keep test fixtures outside production data directories.

Each normalized record needs source ID and URL, raw hash, retrieval UTC, source initialization and issue/publication UTC where known, original local timestamps, valid start/end, station identifier/segment or grid cell, units, quality flags, missingness/provisional state, transformation version, model version and run ID. Distinguish `unknown_finality` from explicit source provisional flags. Include station history and method changes as metadata, not learned forecast signals by accident.

Every incoming operational forecast must be archived before normalization. Key it by source, issue, valid period, variable, member/category and content hash. Preserve revisions without overwriting earlier issued content. Logical observation keys include source, station, date and variable; revised raw payloads remain traceable. Validation rejects conflicting duplicates, impossible values and unexplained units, flags incomplete months and station changes, and checks any cumulative forecast resets. Failed source retrieval cannot delete the last valid result.

CSV and JSON exports must share a versioned schema, null semantics, status, units, reference period, as-of and valid dates, contributing sources and unavailable reasons. Stable data content is idempotent; a new run timestamp in the run log does not count as a changed weather result.

## Evaluation and candidate gate

All published model labels are baseline, experimental or validated. Official does not automatically mean locally validated. Observation data are labelled observed/provisional, not a validated forecast. Phase 1 publishes no model output.

Observation-only baseline evaluation uses expanding or rolling historical origins with at least 15 prior eligible years, grouping every location of a held-out year together. Score the target calendar month separately. Fit all means, thresholds, imputers, calibration and transformations on prior training data only. Never use the fixed 1991-2020 display normal as a training-fold transformation for dates before 2021. Count independent target months, not station rows, as the principal sample size.

Candidate training is disabled until matched hindcasts are decoded and sufficient station outcomes exist. Required predictors: a consistent CanSIPS version with initialization year/month, lead, member and valid month, temperature and/or precipitation values and units, with metadata establishing which climatology was used. Hindcasts are retrospective model experiments, not archived forecasts actually available at the historical date. Revisions and unreconstructable observation availability limit claims.

If feasible, begin with one bounded regularized linear correction for temperature; consider precipitation separately only after distribution and zero behavior are inspected. A training-fold hindcast anomaly must not use held-out years to estimate its climate. Do not train another model merely because hindcast access failed. A fixed blend is optional only for compatible units, variables, validity and reference definitions.

Before touching the final holdout, Phase 3 must freeze the split years, candidate family, hyperparameter budget and numerical promotion thresholds in an experiment manifest. Minimum promotion principles: paired held-out improvement over climatology and official baseline, no material calibration or regional regression, and uncertainty computed by resampling whole independent years. Report unstable conclusions for small samples. Preserve the baseline when evidence is insufficient.

Metrics: MAE and signed bias for temperatures and supported accumulations; CRPS for actual predictive distributions; Brier score for categories; coverage and width for defined intervals; skill relative to both baselines. Report sample counts by location/variable/season/lead where justified. Evaluate pre-month forecasts and mid-month updates separately. No gain is claimed simply because the month is more observed.

## Runtime, weighting and interface scope

Planned operations: fetch, recompute, train, evaluate/promote, and one complete update command that exits. Source-aware schedules, bounded retry/timeouts, cache validation and exclusive run locking are required. Failed sources retain last valid forecasts marked stale, with original issue date and last-success time. Do not substitute old forecasts for a different target month. Refresh checks do not imply the source changed.

Source catalogue and contribution records support future weighting: variable, region, season, lead, initialization/issue age, missingness, resolution, correlated model family, version and data-quality status. Future interface input is a set of compatible source distributions plus training-only fitted parameters; output is weights, combined distribution and diagnostic/rejection reasons. v1 will only define this interface and log inputs. Learned weights require matched archived predictions and observed outcomes, grouped temporal evaluation, constraints against short streaks/correlated-source dominance and demonstrated improvement over a fixed blend. Source disagreement triggers a data-quality investigation.

Phase 4 will provide a simple Python-compatible Ontario point map and panels for temperature, precipitation and snowfall, observed-to-date, supported outlook, baseline/experimental/validated label, source issue/last-success times, missing/stale status, reference period, performance and CSV/JSON downloads. No dashboard styling before real results.

Scheduling installer must support dry-run, inspect and remove. Do not register without user approval. Local execution depends on the computer being available, not an open chat. No GPU dependencies or large downloads/installations are approved. Snowfall remains an explicit panel and audit target; decide numeric, climatological-only or unavailable from actual coverage, asking before dropping it entirely.

## Acceptance gates

Phase 1: real Ontario station-year coverage, justified location selection, inspected monthly forecast sample, defensible hindcast feasibility verdict, audit/specification/STATUS and commit; then stop for user continuation. Current evidence does not pass this gate.

Phase 2: real baseline and official outputs, archived forecast, separate MTD, two identical logical updates, versioned exports and scientific/operational tests. Phase 3: rolling-origin results and conditional bounded candidate with documented promotion decision. Phase 4: real-data interface, locking, tested outage preservation, twice-clean full update, scheduling support and the user's ten-heading final report. Write STATUS and commit at every phase boundary.

## Revised requirements accepted 2026-12-02

After explicit continuation from the Phase 1 checkpoint, proceed through Phases 2, 3 and 4 automatically unless a stated stop condition applies. Evidence gates still apply. Prioritize real baseline outputs, provenance, operational safety and evaluation before interface polish. Candidate modelling, snowfall amounts, advanced interface, remaining-month blending and GPU use are conditional stretch work. Keep snowfall visible as climatological or unavailable when numeric predictions are unsupported.

Provide a small verified, attributed offline fixture in `tests/fixtures/`. Future offline dashboard mode must prominently say archived sample, preserve its actual dates, avoid network requests, and never present the fixture as current weather. Synthetic failure fixtures remain test-only. Phase 4 must measure pytest and offline dashboard startup against the requested 60-second target with dependencies already installed, and document installation separately. Commit a screenshot of the actual working sample dashboard after it exists, not a fabricated forecast mockup.

Code uses MIT licensing; ECCC data retain their source terms and attribution. Include attribution and the ECCC licence link in the final README and dashboard footer.

Phase 4 style specification: dark compact rounded hub layout without window chrome; near-black blue-tinted background (estimated #0f0f14), dark cards (#1c1c22), subtle borders (#2a2a32), 6-8 px corners. Violet/pink gradient (#8b5cf6 to #e879a8) only for active navigation, primary buttons and title; optional lighter title (#a78bfa to #c084fc). Off-white labels, muted inactive text, offline system sans-serif fonts. Sidebar tabs: Overview, Temperature, Precipitation, Snowfall, Performance, Data and Sources. Stack content rows with labels left and values right, with summary rows for last update, status and issue time. Data categories use a separate blue/gray/orange palette with text; intervals have labels; model badges have distinct text and shape. Check contrast. If Streamlit is selected, use `.streamlit/config.toml` plus minimal gradient CSS.

At Phase 4, copy the style specification to `docs/UI_STYLE.md` and sample exact colours from `docs/ui_reference/blendhub.png`. That reference file was absent on 2026-12-02; the colours above remain estimates. Do not claim sampling until the reference exists. The final report must use the ten headings supplied by the user, including explicit scheduling installation status.
