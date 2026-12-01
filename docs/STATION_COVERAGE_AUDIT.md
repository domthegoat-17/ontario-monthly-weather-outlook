# Station coverage and substitutions, Phase 1

Checked 2026-12-01. Data source: Environment and Climate Change Canada. This is an availability audit, not a homogenization or forecast-skill assessment.

41 separate station identifiers, 356,928 unique retrieved station-day records, all 12 candidate locations. The complete Ontario inventory contains 1,572 stations. No records were spliced.

Annual rows cover 1991-2025 and a separate 2026 partial period through November 30 (334 expected days). Calendar-year denominators include days outside station operation, so inactive years correctly show 100% unavailable for that station. Source placeholder rows containing only nulls are not observations. Snow-depth gaps, including summer gaps, are not assumed zero.

Available means finite numeric data, nonnegative for precipitation/snow/depth, excluding flags M and L. It is not a claim of quality certification. Trace and estimate counts and all encountered flags are retained. Estimated numeric values count as reported available; downstream strict outcome rules must decide admissibility. Numeric zero and trace remain distinct. Complete months require every calendar day available. No observations were invented.

Files: [annual counts](../evidence/station_year_coverage.csv), [monthly counts](../evidence/station_month_coverage.csv), [reference eligibility](../evidence/reference_coverage.csv), [station metadata](../evidence/station_metadata.json), [station-pair transitions](../evidence/station_transitions.csv), [validation](../evidence/coverage_validation.json).

## Latest complete year, 2025

Each cell shows the best-covered audited station ID and reported days out of 365. These are availability comparisons, not a merged city series. Wiarton is explicitly regional, not Owen Sound.

| Candidate | Temperature | Total precipitation | New snowfall | Snow depth |
| --- | --- | --- | --- | --- |
| Toronto | 6158355: 359/365 | 6158355: 359/365 | None reported | 6158355: 120/365 |
| Ottawa | 6106001: 364/365 | 6106001: 364/365 | 6106001: 364/365 | 6105976: 343/365 |
| London | 6144473: 354/365 | 6144478: 351/365 | None reported | 6144478: 136/365 |
| Windsor | 6139530: 364/365 | 6139530: 364/365 | None reported | None reported |
| Barrie | 6117700: 356/365 | 6117700: 356/365 | 6110556: 237/365 | 6110556: 238/365 |
| Owen Sound / Wiarton regional | 6119498: 364/365 | 6119499: 365/365 | 6119499: 365/365 | 6119499: 128/365 |
| Sudbury | 6068145: 359/365 | 6068153: 362/365 | 6068153: 362/365 | 6068153: 145/365 |
| North Bay | 6085680: 364/365 | 6085680: 358/365 | None reported | 6085695: 133/365 |
| Sault Ste. Marie | 6057591: 361/365 | 6057591: 360/365 | 6057591: 357/365 | 6057591: 171/365 |
| Timmins | 6078286: 359/365 | 6078282: 352/365 | 6078286: 333/365 | 6078282: 167/365 |
| Thunder Bay | 6048268: 359/365 | 6048268: 359/365 | None reported | 6048268: 141/365 |
| Kenora | 6034073: 358/365 | 6034076: 363/365 | 6034076: 361/365 | 6034076: 152/365 |

## December reference-period completeness by station

Counts of complete December months in 1991-2020. The specification requires at least 20 before a local climatological distribution is eligible. A count is not a guarantee of station homogeneity. No threshold was relaxed.

| Location | Station ID and name | Temp | Precip | Snowfall | Depth |
| --- | --- | ---: | ---: | ---: | ---: |
| Toronto | 6158350 TORONTO | 12 | 25 | 25 | 25 |
| Toronto | 6158355 TORONTO CITY | 12 | 11 | 0 | 3 |
| Ottawa | 6105976 OTTAWA CDA | 29 | 29 | 29 | 29 |
| Ottawa | 6105978 OTTAWA CDA RCS | 16 | 15 | 0 | 7 |
| Ottawa | 6106000 OTTAWA MACDONALD-CARTIER INT'L A | 18 | 18 | 18 | 18 |
| Ottawa | 6106001 OTTAWA INTL A | 7 | 8 | 7 | 1 |
| London | 6144475 LONDON INT'L AIRPORT | 9 | 21 | 21 | 18 |
| London | 6144478 LONDON CS | 16 | 16 | 1 | 4 |
| London | 6144473 LONDON A | 6 | 0 | 0 | 0 |
| Windsor | 6139520 WINDSOR RIVERSIDE | 26 | 26 | 26 | 22 |
| Windsor | 6139525 WINDSOR A | 21 | 21 | 21 | 21 |
| Windsor | 6139527 WINDSOR A | 3 | 3 | 4 | 1 |
| Windsor | 6139530 WINDSOR A | 3 | 3 | 0 | 0 |
| Barrie | 6110557 BARRIE WPCC | 16 | 14 | 14 | 11 |
| Barrie | 6110552 BARRIE (AUT) | 2 | 0 | 0 | 0 |
| Barrie | 6117700 BARRIE-ORO | 14 | 13 | 0 | 3 |
| Barrie | 6110556 BARRIE LANDFILL | 0 | 0 | 0 | 0 |
| Owen Sound | 6116132 OWEN SOUND MOE | 16 | 16 | 16 | 4 |
| Owen Sound | 6119500 WIARTON A | 21 | 21 | 21 | 21 |
| Owen Sound | 6119499 WIARTON A | 6 | 6 | 6 | 1 |
| Owen Sound | 6119498 WIARTON A | 3 | 0 | 0 | 0 |
| Sudbury | 6068150 SUDBURY A | 20 | 20 | 20 | 19 |
| Sudbury | 6068145 SUDBURY CLIMATE | 6 | 7 | 0 | 4 |
| Sudbury | 6068153 SUDBURY A | 5 | 6 | 7 | 2 |
| North Bay | 6085700 NORTH BAY A | 20 | 20 | 20 | 20 |
| North Bay | 6085701 NORTH BAY A | 1 | 1 | 1 | 1 |
| North Bay | 6085680 NORTH BAY A | 4 | 4 | 0 | 0 |
| North Bay | 6085695 NORTH BAY AIRPORT | 2 | 2 | 0 | 2 |
| Sault Ste. Marie | 6057592 SAULT STE MARIE A | 21 | 21 | 21 | 21 |
| Sault Ste. Marie | 6057591 SAULT STE MARIE A | 6 | 6 | 5 | 4 |
| Timmins | 6078285 TIMMINS VICTOR POWER A | 18 | 16 | 16 | 17 |
| Timmins | 6078282 TIMMINS CLIMATE | 7 | 7 | 0 | 9 |
| Timmins | 6078286 TIMMINS A | 7 | 0 | 0 | 0 |
| Thunder Bay | 6048261 THUNDER BAY A | 8 | 4 | 2 | 2 |
| Thunder Bay | 6048268 THUNDER BAY CS | 15 | 12 | 0 | 10 |
| Thunder Bay | 604S003 THUNDER BAY A FIREHALL | 0 | 11 | 11 | 10 |
| Thunder Bay | 6048260 THUNDER BAY | 5 | 4 | 0 | 0 |
| Thunder Bay | 6048262 THUNDER BAY A | 1 | 0 | 0 | 0 |
| Kenora | 6034075 KENORA A | 21 | 21 | 21 | 21 |
| Kenora | 6034073 KENORA RCS | 9 | 8 | 0 | 8 |
| Kenora | 6034076 KENORA A | 3 | 5 | 5 | 5 |

## Relocations and substitutions

The station-pair CSV gives coordinates/elevation differences and first/last inventory dates for every audited pair within a candidate. These dates describe inventory coverage, not proven move dates. Snapshot metadata cannot establish every relocation within an identifier. The raw daily records also show values later than some inventory last dates; use measured variable availability, not inventory end dates, to assess coverage.

The [official 1991-2020 composite inventory](https://climate.weather.gc.ca/climate_normals/station_inventory_e.html?yr=1991) identifies related station segments, recorded in [membership evidence](../evidence/normal_station_membership.json). Composite membership supports investigating a join; it does not establish per-variable splice dates or authorize an automatic join.

The [official archive notices](https://climate.weather.gc.ca/archived_messages_e.html?ArchivedYear=0&wbdisable=false) recommend Ottawa CDA/CDA RCS, London CS, Timmins Climate and Thunder Bay CS as alternatives during airport network changes. These are documented substitutions, not necessarily physical relocations. Their exact applicability to each daily variable needs a dated segment review.

Barrie WPCC, Barrie (AUT), Barrie-Oro and Barrie Landfill were audited separately. Barrie-Oro is a regional station and Landfill is a distinct observing site. No Egbert substitution was made. Owen Sound MOE ends in 2007; Wiarton has longer and recent records but is a separate community. It remains a separately labelled regional proposal, not an accepted Owen Sound replacement.

## Proposed observation points

Eleven current station points are proposed below for subsequent observation ingestion, with their original city request retained as context. A current station does not automatically inherit its predecessor climatology. Owen Sound remains unavailable pending an agreed regional choice or additional local data.

| Requested location | Proposed point | Restrictions |
| --- | --- | --- |
| Toronto | 6158355 TORONTO CITY | Variable-specific gaps; no predecessor splice |
| Ottawa | 6105978 OTTAWA CDA RCS | Variable-specific gaps; no predecessor splice |
| London | 6144478 LONDON CS | Variable-specific gaps; no predecessor splice |
| Windsor | 6139530 WINDSOR A | Variable-specific gaps; no predecessor splice |
| Barrie | 6117700 BARRIE-ORO | Variable-specific gaps; no predecessor splice |
| Sudbury | 6068145 SUDBURY CLIMATE | Variable-specific gaps; no predecessor splice |
| North Bay | 6085695 NORTH BAY AIRPORT | Variable-specific gaps; no predecessor splice |
| Sault Ste. Marie | 6057591 SAULT STE MARIE A | Variable-specific gaps; no predecessor splice |
| Timmins | 6078282 TIMMINS CLIMATE | Variable-specific gaps; no predecessor splice |
| Thunder Bay | 6048268 THUNDER BAY CS | Variable-specific gaps; no predecessor splice |
| Kenora | 6034073 KENORA RCS | Variable-specific gaps; no predecessor splice |

Historical staffed records remain separate candidates for historical snowfall climatology where eligible. Snowfall stays in scope everywhere, with explicit unavailable status where unsupported. Full relocation/day-definition clearance is incomplete, so the strict station-history exit gate remains partial.
