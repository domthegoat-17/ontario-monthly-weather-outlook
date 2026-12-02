# Phase 1 station decision review

Checked 2026-12-02 against the existing audit, whose observations were retrieved on 2026-12-01. This review adds no weather observations and makes no station joins. Phase 2 has not started.

## Current proposal and baseline eligibility

The eleven proposed observation points are a defensible ingestion shortlist, but none meets the project's requirement of at least 20 complete December outcomes in 1991-2020 for temperature, precipitation, new snowfall or snow depth. They cannot currently supply a locally computed December reference distribution under the specified rule. This is a reference-period limitation, not a claim that these stations cannot provide recent observations.

Counts below are complete December months, out of 30 possible reference years. They were independently read from [reference coverage](../evidence/reference_coverage.csv) and matched to [proposed locations](../config/proposed_locations.json). Complete means every calendar day reported available under the audit's numeric and flag rules; it does not establish homogeneous instruments or unchanged observation practice.

| Requested location | Current station ID | Temperature | Precipitation | New snowfall | Snow depth |
| --- | --- | ---: | ---: | ---: | ---: |
| Toronto | 6158355 | 12 | 11 | 0 | 3 |
| Ottawa | 6105978 | 16 | 15 | 0 | 7 |
| London | 6144478 | 16 | 16 | 1 | 4 |
| Windsor | 6139530 | 3 | 3 | 0 | 0 |
| Barrie | 6117700 | 14 | 13 | 0 | 3 |
| Sudbury | 6068145 | 6 | 7 | 0 | 4 |
| North Bay | 6085695 | 2 | 2 | 0 | 2 |
| Sault Ste. Marie | 6057591 | 6 | 6 | 5 | 4 |
| Timmins | 6078282 | 7 | 7 | 0 | 9 |
| Thunder Bay | 6048268 | 15 | 12 | 0 | 10 |
| Kenora | 6034073 | 9 | 8 | 0 | 8 |

Eligibility is 0/11 points for each of the four variables. Nine proposed points have no complete reference December for new snowfall; London has one and Sault Ste. Marie has five. This does not justify dropping the snowfall panel or interpreting missing snowfall as zero. Snow water equivalent is a separate variable absent from the inspected station schemas, not a quantity inferred from snowfall or depth.

## Historical options, retained as separate sites

The following audited sites satisfy the numerical coverage threshold for at least one main target. Counts do not clear the station-history gate. Each site must retain its own identifier, name and coordinates. No entry is authorized as the current site's climatology or as a city-wide distribution.

| Historical site | Station ID | Temperature | Precipitation | New snowfall | Interpretation |
| --- | --- | ---: | ---: | ---: | --- |
| TORONTO | 6158350 | 12 | 25 | 25 | Precipitation and snowfall coverage only |
| OTTAWA CDA | 6105976 | 29 | 29 | 29 | Strongest audited reference completeness |
| LONDON INT'L AIRPORT | 6144475 | 9 | 21 | 21 | Precipitation and snowfall coverage only |
| WINDSOR RIVERSIDE | 6139520 | 26 | 26 | 26 | Distinct Riverside site |
| WINDSOR A | 6139525 | 21 | 21 | 21 | Distinct airport identifier |
| WIARTON A | 6119500 | 21 | 21 | 21 | Wiarton regional option, not Owen Sound |
| SUDBURY A | 6068150 | 20 | 20 | 20 | Exactly at threshold |
| NORTH BAY A | 6085700 | 20 | 20 | 20 | Exactly at threshold |
| SAULT STE MARIE A | 6057592 | 21 | 21 | 21 | Separate predecessor identifier |
| KENORA A | 6034075 | 21 | 21 | 21 | Separate predecessor identifier |

Across the full audited set, eight station IDs satisfy the temperature threshold and ten satisfy each of precipitation and snowfall. Multiple IDs can belong to one requested location, so these are not eight or ten independent geographic samples. No audited Barrie, Timmins or Thunder Bay station satisfies the December threshold for these three targets. Without a documented alternative, the corresponding historical distribution remains unavailable.

Per-station, per-year availability remains in [annual coverage](../evidence/station_year_coverage.csv), including the separately treated partial 2026 year. Monthly completeness is in [monthly coverage](../evidence/station_month_coverage.csv). The [coverage audit](STATION_COVERAGE_AUDIT.md) includes the 2025 availability comparison, station names and proposed substitutions. Values from different stations in that comparison are not a single merged series.

## Unresolved history and safest next step

The [station transition table](../evidence/station_transitions.csv) and [official composite membership evidence](../evidence/normal_station_membership.json) are research leads. Inventory endpoints are not relocation dates. Neither composite membership nor a similar station name proves that the records can be joined without a discontinuity. Exact within-identifier relocation dates, observing-day histories and variable-specific changes remain unresolved.

The [official daily-data documentation](https://www.canada.ca/en/environment-climate-change/services/climate-change/canadian-centre-climate-services/display-download/technical-documentation-daily-data.html) distinguishes hourly-derived and manually observed daily records and points to station inspection histories when exact observation time matters. A general daily convention must not be assigned to every station without that evidence. The parent audit rechecked this page through the web tool on 2026-12-02; this review did not archive its original bytes.

Recommended bounded next step: prioritize the Ottawa CDA historical site and its current RCS counterpart for a dated, variable-specific metadata review, because the historical site has 29 complete reference Decembers for all three main targets. Keep them as separate sites until the evidence supports any relationship used in a published anomaly. In parallel, retain the eleven current points for potential MTD ingestion, with unavailable reference distributions explicitly represented. A separate historical-site climatology could later be displayed with its actual site identity if its remaining history checks pass; it must not be silently subtracted from the current site's temperature.

If the required history cannot be obtained after the documented bounded attempts, preserve the unavailable result and name the exact missing station inspection or segment evidence. Do not relax the 20-month rule, splice predecessors, fabricate normals, or claim scientific validation to complete a checklist. The strict Phase 1 station-history gate remains partial.

## Verification performed

Read-only Python CSV/JSON comparison used the project `.venv` and matched each proposed station identifier to all four reference-variable rows. Counts above come directly from the existing coverage CSV. No new weather retrieval, model fitting, production baseline, dashboard or change to the proposed-point configuration was performed.

Data Source: Environment and Climate Change Canada. Source observations remain subject to the applicable ECCC data terms; this report is a local coverage analysis.
