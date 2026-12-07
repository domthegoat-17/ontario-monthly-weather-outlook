# Prompt for the next Claude Code session

Consumed 2026-12-07. Several claims below were corrected after verification; see the verification addendum in `PHASE3_VERIFICATION_SCOPE.md` and `STATUS.md`. Kept as a historical record.

Copy everything below the line into a fresh session started in the project root.

---

You are resuming work on this project. Read `AGENTS.md`, `STATUS.md`, and `docs/PHASE3_VERIFICATION_SCOPE.md` before doing anything else. The last of those is new and supersedes the Phase 3 paragraphs of `docs/PROJECT_SPECIFICATION.md` where they conflict. Its findings are reproducible via `scripts/analyze_reference_feasibility.py`, which writes `evidence/phase3_reference_feasibility.json`.

## Context you need

The project is roughly 40 to 45 percent complete. Phase 1 (audit) and Phase 2 (retrieval, validation, provenance, versioned export, outage safety) are implemented and tested, 37 tests pass. Phase 3 (evaluation) and Phase 4 (interface, scheduling) do not exist. The `awf/` package is 846 lines across four modules and is clean, careful work. Do not rewrite it.

Two things were measured in the previous session and changed the plan.

The 1991-2020 display reference period cannot support current-point climatology, and relaxing the completeness rule does not fix it. Every one of the eleven current observation points is a post-2000 automated station, with first usable December temperature ranging from 2000 at Ottawa to 2018 at Windsor and North Bay. Historical sites and current points have disjoint viable reference windows. Snowfall is unavailable at nine of eleven current points for an instrumental reason: automated stations do not report new snowfall.

The specified Phase 3 candidate model cannot pass its own promotion gate. The usable paired December sample is roughly nineteen years, against a required rolling origin of fifteen prior years, in a region and season where published seasonal temperature skill is 0.2 to 0.4 correlation and precipitation skill is near zero. The confidence interval will include zero. Phase 3 is therefore re-scoped to verification of the official product, with the bounded linear correction demoted to a labelled negative-result investigation.

## Start by asking, not building

Three decisions are the user's and block the work. Ask them together with `AskUserQuestion` as your first action after reading, then proceed without further checkpointing unless you hit something genuinely ambiguous.

Ask which reference-period option to adopt. The recommendation is separate periods per track: 1991-2020 for historical sites, 1996-2025 for current points, `minimum_reference_years` held at 20 and missing-day tolerance held at 0. That publishes temperature and precipitation climatology at Toronto, Ottawa, London and Thunder Bay, and labels the other seven unavailable with their measured year counts. The alternatives are keeping 1991-2020 and publishing no current-point climatology, or additionally relaxing tolerance to one missing day. Note that any window must stay longer than `minimum_reference_years`, since a twenty-year window needs twenty flawless years to clear a twenty-year minimum.

Ask whether to retain snowfall as an explicit panel reporting measured unavailability, which is the recommendation, or to drop it. `AGENTS.md` requires asking before dropping it.

Ask whether bounded network access is approved for expanding `evidence/hindcast_inventory.csv` to all twelve initialization months. It currently covers December initializations only. This is directory listings rather than file downloads, and it is the single change that decides whether any modelling has statistical power.

## Work, in order

Record the reference-period decision in `config/project.json` as per-track periods with a written justification, and make `awf/pipeline.py` and `awf/observations.py` honour the two tracks separately. Current-point climatology that fails the threshold must report the measured eligible-year count in its `unavailable_reason`, not just a category.

Decompose `update()` in `awf/pipeline.py:208`. It is 118 lines doing config validation, station loading, observation retrieval, climatology, forecast decoding, health reporting and publishing. Phase 3 will be built on it, so split it first. Preserve exact output bytes: the run ID is a content hash, so a correct refactor leaves `outputs/` hashes unchanged. Use that as your test.

Resolve the bootstrap problem. `awf/pipeline.py:227` and `:237` read `evidence/station_metadata.json` and `evidence/station_pages.json` as production inputs, and `data/raw` is 2.1 GB and gitignored, so a fresh clone cannot run. Move the small station metadata the pipeline genuinely needs into committed config, or add a documented bootstrap fetch. Decide and implement one.

Expand the hindcast inventory if approved, then compute and record a power calculation in `evidence/`. Pool across initialization months with month-specific bias terms and resample whole years for intervals. This gates everything after it. If power is inadequate, say so and stop before modelling.

Build `awf/verify.py` scoring the official product in two tiers that are never pooled: retrospective hindcast scoring labelled hindcast skill, and prospective operational scoring of genuinely archived forecasts labelled operational performance, starting from the December 2026 run already retrieved. Report MAE, signed bias, CRPS where a real predictive distribution exists, and skill against both a rolling leave-one-out climatology baseline and the official product. Every score carries its sample count and a year-resampled interval. Keep this module off the production inference path, as the specification requires.

Write a test proving the display reference period is never used as a training-fold transformation for years before it. The specification calls this out explicitly and it is the easiest leakage to introduce accidentally.

If and only if power was adequate, run the bounded regularized linear temperature correction as a labelled investigation. Evaluate on detrended anomalies or against a trend-aware climatology, because a correction fitted across 1990 to 2020 will otherwise learn the warming trend and report inflated skill. Record an explicit promotion decision. A documented decision not to promote is a successful outcome, not a failure. Do not try other model families because this one failed.

Finish by updating `STATUS.md` and committing.

## Constraints

Use only `.\.venv\Scripts\python.exe` in this project. Do not touch global packages or other projects. `git` safe.directory is already configured for this path.

Never add a `Co-Authored-By` trailer or any Claude attribution to commits or PR bodies. The user has asked for this directly.

Never use em dashes in responses, documentation or code comments.

Never substitute synthetic weather for observed or forecast weather. Synthetic fixtures stay test-only and explicitly labelled.

Do not register a scheduled task, install large or GPU dependencies, or drop snowfall without approval. Keep raw data and model binaries out of git. Commit at the phase checkpoint.

Keep source documentation verification separate from successful data retrieval and from scientific validation. Successful retrieval and passing tests do not clear a scientific gate, and nothing here should be described as a validated forecast.

Report honestly. If a gate fails, say it failed and show the output. The project's main asset is that its claims have so far been trustworthy.
