# Project status

Updated 2026-12-05. Development resumed at the user's request. The Phase 2 operational checkpoint is implemented; scientific evidence gates remain partial.

## Completed

- Audited 41 station identifiers across 12 locations using 356,928 daily records.
- Retrieved and decoded nine CanSIPS GRIB samples.
- Proposed eleven current observation points, with historical sites kept separate.
- Added observation validation, monthly summaries, climatology, ensemble decoding and cached retrieval modules.
- Added a verified 31-day Toronto City fixture with source metadata and hashes.
- Saved the incomplete implementation in commit `11a09ba` and pushed it to GitHub.
- Retrieved December 1-3 observations at all eleven current points and decoded December 2026 temperature and precipitation ensembles, 40 members each.
- Configured ten historical baseline sites separately from current points. No site joins or transferred anomalies.
- Added initialization/lead checks, diagnostic availability labels, CSV units/reference periods/limitations, and source-contribution logging.
- Preserved original provenance for identical bytes and observation pages differing only in response timeStamp. All raw revisions remain archived; refresh checks live in logs.
- Added integration tests for pagination, duplicate rejection, export repeatability and outage preservation across target changes.

## Checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
git diff --check
```

Last test run: 37 passed, 0 failed. One cleanup warning came from a mocked HTTP error. The raw-GRIB test skips when the local archive is absent. Local real-data replay and outage checks are recorded in `evidence/phase2_pipeline_verification.json`.

Two live refreshes produced the same run ID `e56c07fc9e4949d6e294`. Final cached replay produced `e4c6fadb744ac1e5f760`, with identical CSV/JSON hashes across repeated updates. Same-target and changed-target outage checks preserved the previous files, and 150 CSV rows passed metadata checks. Latest health was restored to `cached` after the simulated outages. The modes have distinct run IDs by design.

## Remaining Phase 2 work

1. Resolve dated station moves and observation-day histories before treating baselines as homogeneous reference series or computing current-site anomalies.
2. Establish historical publication availability and compatible model versions before retrospective forecast evaluation or candidate training.
3. Resolve encoded probability interval metadata before publishing official category probabilities.

Successful retrieval and software checks do not clear the Phase 1 scientific gates. The combined pipeline has run, but its products are descriptive baselines and uncalibrated diagnostics. No scientifically validated forecast or completed Phase 3 is claimed.

## Data restrictions

None of the eleven current points meets the 20-complete-December reference threshold for the four audited variables. Historical distributions cannot be silently transferred to current points. Dated station moves and observation-day histories remain unresolved.

Raw CanSIPS ensembles remain uncalibrated native-grid output. Category probabilities are unavailable until interval metadata can be handled safely. Candidate training remains disabled pending version compatibility and station-history review.

Snowfall remains a separately labelled historical baseline or unavailable output. No fixed precipitation-to-snow conversion is used. Snow water equivalent is absent from the inspected schemas.

## Later work

Phase 3 covers chronological evaluation and a candidate only if matched historical data supports it. Phase 4 covers the dashboard, runtime checks and scheduling support. No dashboard or scheduled task exists. The requested UI reference image is absent.

Use the project `.venv` only. Keep raw data and model binaries out of Git. Large or GPU dependencies, task registration and dropping snowfall require approval. Repository instructions remain in `AGENTS.md`.

Detailed evidence and earlier command logs remain in `docs/` and `evidence/`. Older blocked-access reports describe past failures, not the current retrieval verdict.
