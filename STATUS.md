# Ontario monthly outlook status

## Paused during Phase 2 implementation, 2026-12-02

Git save checkpoint: user requested saving and pushing the current work. Combined command `.\.venv\Scripts\python.exe -m unittest discover -s tests -q` passed 32 tests, 0 failures (one synthetic HTTPError cleanup warning). `git diff --check` passed. Full pipeline verification remains outstanding. This checkpoint saves incomplete Phase 2 code, not a completed phase. No Git remote is configured, so a remote URL is required before pushing. Raw archives, generated outputs and environment files remain excluded.

User authorized Phase 2 and agent delegation, then requested reduced token costs and a stop at 25% remaining usage. Account usage percentage is not exposed to this session. All three agents reported usage-limit failures during integration review, so work stopped conservatively. The earlier Phase 1 checkpoint below is historical. Phase 2 is incomplete and has not been committed as a completed phase.

Uncommitted implementation: `awf/observations.py`, `awf/cansips.py`, `awf/storage.py`, `awf/pipeline.py`, associated tests, `docs/PHASE2_STATION_GATES.md`, CanSIPS addendum and `evidence/phase2_climatology_checks.json`. Component tests reported 6 observation, 5 decoder and 11 storage passes. Root has not yet run the combined suite or the full pipeline. No Phase 2 outputs or successful end-to-end update are claimed.

Resume priorities:

1. Inspect actual working tree before editing. Agents made partial review fixes before hitting limits. Pipeline failure handling now preserves prior output on any source error, including changed targets; verify this with tests.
2. Fix as-of semantics: current configuration predates archived retrieval, so do not label retrospective reconstructions as historically available forecasts. Completed-month products need archived-diagnostic labels. Validate decoded initialization against configured month. Preserve limitations and timestamps in CSV as well as JSON.
3. Confirm identical source bytes retain stable original provenance, with refresh-check timestamps outside weather content. A multi-file patch attempted this in storage but failed on a later pipeline context; inspect storage for partial application. Do not assume the remaining changes applied.
4. Configure the eleven current points and separate historical baseline identifiers. Keep current climatology unavailable where coverage fails, no historical-site transfer, no candidate training and no fabricated probabilities.
5. Run combined tests, real cached end-to-end update, bounded official refresh, two identical logical updates and outage preservation. Request network escalation if sandbox denies access. Update source contribution logging, exports and documentation; only then checkpoint Phase 2.

The named "caveman git" skill was not found in installed skills/plugins. User can provide its link. No substitute skill was invented. No further agents should be spawned merely to resume; user requested lower costs.

Last commands: `git status --short`, reads of pipeline/storage, and an attempted `apply_patch` that failed context matching in pipeline. No combined test command executed after that failed patch.

Updated 2026-12-02. **Phase 1 audit run completed; strict exit checklist remains partial. Stop here. Phase 2 has not started.** Working network access is established with per-command approval. Earlier status is preserved in `docs/STATUS_BEFORE_APPROVED_NETWORK.md` and is no longer the current retrieval verdict.

## Revised prompt checkpoint, 2026-12-02

Accepted the revised four-phase prompt and explicit authorization to split work across agents. Parallel reviews covered CanSIPS documentation, station-reference eligibility and a verified offline fixture. No Phase 2 implementation was authorized by this prompt: it repeats the hard stop and requires a later explicit continuation.

- [Station decision review](docs/PHASE1_STATION_DECISION.md): all eleven current proposed points have fewer than 20 complete 1991-2020 Decembers for each audited variable. Eight historical station identifiers meet the temperature coverage threshold and ten meet precipitation/snowfall coverage, but cannot be silently attached to current points. Ottawa CDA has 29 complete reference Decembers for each main target and is the preferred next station-history review.
- [CanSIPS addendum](docs/CANSIPS_SAMPLE_AUDIT.md): official documentation now resolves member-family ordering. The migration notice confirms the 2026 infrastructure change but does not establish exact hindcast compatibility. Candidate training stays disabled. Probability interval repair and category checks remain unimplemented.
- The daily technical page is readable via the web tool. Its general observing-day rules do not establish dated station histories. Original-byte retrieval remains separate and was not repeated.
- Added MIT code licensing and [ECCC attribution](DATA_ATTRIBUTION.md), keeping data terms separate. Revised specification records offline demo, pytest/startup timing, actual output screenshot, dashboard styling and final report requirements. `docs/ui_reference/blendhub.png` is absent, so exact colour sampling remains pending Phase 4. No dashboard screenshot or startup claim is made.
- Existing transport tests were rerun: 7 passed, 0 failed. `pip check` passed. No packages installed, scheduled tasks registered or snowfall dropped.

Recommended sequence after this checkpoint: first resolve or explicitly retain unavailable station-reference outputs and production probability metadata; preserve training as conditional. Only after required gates and user continuation, build Phase 2 ingestion, historical climatology at eligible named sites, official outlook, MTD separation and idempotent exports. Phases 3 and 4 then proceed automatically subject to the stated stop conditions. No need for a user decision to fabricate or relax a scientific threshold.

Commands run in this revision included `Get-Content AGENTS.md`, `Get-Content docs/PROJECT_SPECIFICATION.md`, `Get-Content config/proposed_locations.json`, `Get-Content docs/STATION_COVERAGE_AUDIT.md`, `git status --short`, `Test-Path docs/ui_reference/blendhub.png`, `rg --files tests`, `git log -1 --oneline`, `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`, `.\.venv\Scripts\python.exe -m pip check`, and `git diff --stat`. Web-tool documentation checks and exact source links are in the updated audit reports. Final fixture and checkpoint verification are recorded below when complete.

## Results

### Final revision checks, 2026-12-02

Added 31 unchanged Toronto City December 2020 daily features in `tests/fixtures/toronto_city_2020_12.json` (19,896 bytes). Provenance includes original response URL, retrieval timestamp and SHA-256, plus extract hash. Original cached bytes were verified before extraction. Missing snowfall remains null. `.gitattributes` preserves the hashed fixture bytes across checkout platforms. This is an offline historical sample, not a current forecast or a complete dashboard demo.

Fixture generation command: `.\.venv\Scripts\python.exe scripts\build_observation_fixture.py`. Final test command: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`, 10 passed, 0 failed. `pytest` and offline dashboard startup remain later-phase acceptance checks; neither is claimed here. Additional checks: `.\.venv\Scripts\python.exe -m pip check` and `git diff --check`. Checkpoint stages only the named code, reports, licensing and small fixtures, leaving raw weather archives out of Git.

- Python 3.14.5 is usable for the Phase 1 decoder stack. Six fully pinned packages installed from prebuilt wheels in the project `.venv`, with no source builds, global packages or GPU dependencies. `pip check` passed. ecCodes 2.50.1 decoded nine real GRIB samples. See `requirements-phase1.txt` and `evidence/dependency_install.json`.
- Full Ontario inventory retrieved: 1,572 stations. Audited 41 identifiers across all 12 requested locations, including predecessors and alternatives. Retrieved 356,928 unique station-day rows, with no duplicate dates and matching API page totals. Generated 5,904 station-year-variable rows and 70,684 station-month-variable rows. 1991-2025 are full calendar years; 2026 is partial through November 30, with 334 expected days.
- Temperature, total precipitation, new snowfall and snow depth each have availability, missingness, null/absent counts, trace/estimate counts and flag summaries. Complete 1991-2020 reference months are counted independently by station and variable. Missing snow and summer depth are never treated as zero. No station series were joined.
- [Station coverage and substitutions](docs/STATION_COVERAGE_AUDIT.md) links the annual and monthly CSVs. [Station transitions](evidence/station_transitions.csv) covers 54 pairs with coordinate/elevation differences, inventory dates and official composite membership. These are not proven relocation dates. Exact within-identifier relocations and day-definition histories remain unresolved.
- Eleven named current observation points are proposed in `config/proposed_locations.json`. Owen Sound MOE has no recent record; Wiarton was audited as a separately labelled regional possibility and has not been silently substituted. Current points do not inherit predecessor climatology. The 20-complete-month threshold was not relaxed.
- Real December 2026 CanSIPS temperature and precipitation-rate files each decoded to 40 members on a 360 x 180 grid, 1 degree spacing. Units are K and kg m^-2 s^-1. Nominal reference time is 2026-12-01 00:00 UTC, valid through 2027-01-01 00:00 UTC, end exclusive. Exact publication time remains unknown. An above-normal-temperature probability sample decoded but has zero interval-end fields and generic decoder unit ambiguity. No forecast products were published.
- Hindcast directories cover 1990-2020, with twelve initialization-month directories per year. Every December year-directory lists eleven variables at leads 0-11. Temperature and precipitation were retrieved and decoded for December 1990, 1991 and 2020, 40 members each. The 1990 archive is real; documented model climatology remains 1991-2020. See [CanSIPS audit](docs/CANSIPS_SAMPLE_AUDIT.md).
- Official changelog: CanSIPS 3.0.0 was introduced June 2024; 3.1.0 April 2026 is described as a computing-infrastructure adaptation. Sampled hindcasts have 2024 modification dates. Numerical predictors are obtainable and structurally matchable, but exact model/member-version compatibility is not independently established. Candidate training remains disabled pending that mapping and station segment reconciliation. No skill claim is made.
- Corrected specification and config to **NVIDIA GeForce RTX 4070 Ti SUPER, 16 GB** (observed 16376 MiB). CPU remains the baseline.

## Retrieval and verification

Raw responses are under ignored `data/raw/audit/`, with authoritative manifest `data/raw/audit/manifest.json`. `evidence/retrieval_manifest.json` is a reviewable metadata copy. Entries record URL, retrieval UTC, HTTP status, bytes, hash, headers and attempts. Successful URL cache entries are reused. Five approved batches had hostnames and URL patterns declared before requests. Scripts use 30-second request timeouts, at most two attempts and a 20 MB per-response cap. No full multi-lead hindcast archive was downloaded.

162 successful original responses, 215,610,809 bytes, were verified against lengths and SHA-256 hashes. Wheels are retained in `data/raw/wheels/`. TLS validation stayed enabled. The www.climate.weather.gc.ca alias failed hostname validation; canonical climate.weather.gc.ca archive notices succeeded. The Canada.ca daily technical-documentation request timed out twice; its current original response was not obtained. Do not represent it as newly retrieved or fully verified.

Reproduce offline analyses with the project Python and `scripts/audit_station_coverage.py`, `scripts/decode_cansips_samples.py`, and `scripts/summarize_phase1.py`. Network scripts and URLs are in `scripts/phase1_fetch.py`, `scripts/phase1_batch2.py`, `evidence/batch*_urls.json`, `evidence/station_pages.json` and the manifest. Do not rerun failed requests without an explicit reason.

Existing transport tests passed, 7/7; they test the original probe transport. `pip check` and script compilation passed. New audit checks verified page totals, station IDs, date bounds, duplicate dates, coverage accounting, actual GRIB counts, finite values, hashes and byte counts. These are not scientific validation of homogeneity or forecast skill.

## Phase 1 exit checklist

| Requirement | Status | Evidence or restriction |
| --- | --- | --- |
| Environment and isolated runtime | Passed | Pinned prebuilt installation, pip check, real decode |
| Documentation separate from retrieval and science | Passed with explicit source gap | Reports and manifests; daily technical page timed out |
| Real Ontario observations and CanSIPS samples | Passed | 356,928 daily records; nine GRIB responses |
| Per-year four-variable coverage for 12 candidates | Passed | 5,904 annual rows, flags and missingness |
| Proposed point list justified by availability | Passed as proposal | Eleven current named points; Owen Sound unresolved |
| Relocation, substitution and day-definition reconciliation | Partial | Official composite/alternative evidence and 54 comparisons; exact history incomplete; no splices |
| CanSIPS issue/grid/units/validity inspection | Passed for raw ensembles; probability validation partial | Reference and monthly interval decoded; publication unknown; probability end fields invalid |
| Hindcast feasibility verdict | Completed, conditional | Numerical 1990-2020 archive confirmed; 3.0/3.1 and member-family mapping not fully cleared for training |
| Specification and hardware correction | Passed | RTX 4070 Ti SUPER, 16 GB; CPU baseline |
| STATUS and checkpoint commit | STATUS updated; included in Phase 1 checkpoint | Records the completed audit and remaining exit-gate gaps |

**The strict Phase 1 exit gate is not fully passed.** Remaining scientific blockers are dated station/day-definition reconciliation, production-safe probability metadata handling, and exact model/member compatibility for candidate training. No substitute data or unsupported joins were used to manufacture a passed checklist.

Stop after this checkpoint. Later user continuation does not waive these evidence gates. No Phase 2 application, baseline, trained model, dashboard, scheduler or production forecast output was built. Snowfall remains in scope.
