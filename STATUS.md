# Project status

Updated 2026-12-02. Phase 2 is partly implemented. Development is paused.

## Completed

- Audited 41 station identifiers across 12 locations using 356,928 daily records.
- Retrieved and decoded nine CanSIPS GRIB samples.
- Proposed eleven current observation points, with historical sites kept separate.
- Added observation validation, monthly summaries, climatology, ensemble decoding and cached retrieval modules.
- Added a verified 31-day Toronto City fixture with source metadata and hashes.
- Saved the incomplete implementation in commit `11a09ba` and pushed it to GitHub.

## Checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
git diff --check
```

Last test run: 32 passed, 0 failed. One cleanup warning came from a mocked HTTP error. The raw-GRIB test skips when the local archive is absent. Full pipeline verification remains outstanding.

## Remaining Phase 2 work

1. Correct as-of handling. Retrieval dates do not establish historical publication availability. Completed-month products need archived-diagnostic labels.
2. Check decoded initialization against configuration. Include timestamps and scientific limitations in both CSV and JSON.
3. Keep source provenance stable when identical bytes are fetched again; log refresh-check times separately.
4. Configure current points and separate historical baseline sites. Verify pagination, duplicates and failed-update handling.
5. Run a bounded official refresh, two identical logical updates and an outage test. Confirm the previous result survives, including when the requested target changes.
6. Finish exports and source-contribution logging, then commit the Phase 2 checkpoint.

Inspect the working implementation before editing. Some review fixes landed before the pause; the combined pipeline has not been exercised. No completed Phase 2 output is claimed.

## Data restrictions

None of the eleven current points meets the 20-complete-December reference threshold for the four audited variables. Historical distributions cannot be silently transferred to current points. Dated station moves and observation-day histories remain unresolved.

Raw CanSIPS ensembles remain uncalibrated native-grid output. Category probabilities are unavailable until interval metadata can be handled safely. Candidate training remains disabled pending version compatibility and station-history review.

Snowfall remains a separately labelled historical baseline or unavailable output. No fixed precipitation-to-snow conversion is used. Snow water equivalent is absent from the inspected schemas.

## Later work

Phase 3 covers chronological evaluation and a candidate only if matched historical data supports it. Phase 4 covers the dashboard, runtime checks and scheduling support. No dashboard or scheduled task exists. The requested UI reference image is absent.

Use the project `.venv` only. Keep raw data and model binaries out of Git. Large or GPU dependencies, task registration and dropping snowfall require approval. Repository instructions remain in `AGENTS.md`.

Detailed evidence and earlier command logs remain in `docs/` and `evidence/`. Older blocked-access reports describe past failures, not the current retrieval verdict.
