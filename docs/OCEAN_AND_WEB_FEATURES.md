# Water temperature in AWF, and the weather web as forecast input

Status: experimental research layer, added 2026-12-14. Nothing here changes the published daily forecast.

## What was added

- `awf/ocean.py`: Great Lakes surface temperature (NOAA GLERL GLSEA, daily from 1995, one series per lake) and two ocean indices (PDO from NOAA NCEI ERSST v5, AMO from NOAA PSL). Raw files are archived in `data/raw/ocean` with provenance before parsing. Missing values stay missing.
- Weather web (`awf/weather_graph.py`): six new drivers. `lakes_warm` and `lakes_cold` (five-lake mean standardized anomaly of at least +1 or at most -1, within 3 days before an event), `pdo_positive` and `pdo_negative` (winter), `amo_positive` and `amo_negative` (May to September).
- Weather web statistics: every lift with an interval now also gets a bootstrap p-value, and a Benjamini-Hochberg check at a false discovery rate of 10% across all tested driver and event pairs (`fdr_supported`). The web tests dozens of pairs, so a few intervals above 1 are expected by chance. A pair is only a finding if it survives this check.
- Residual learner (`awf/residual.py --ablation`): seven ocean features and fifteen weather web driver flags, compared with the existing learner on identical cases.

## Fields the web adds to `outputs/graph/weather_graph.json`

For the website. Every `driver_stats` row and every edge's `driver_event_type_lift` now has these fields:

| Field | Values | Meaning |
| --- | --- | --- |
| `lift` | number or `null` | P(event day when the driver is primed) / P(event day when it is not). `null` when it could not be computed. |
| `ci95` | `[low, high]` or `null` | 95% interval from resampling whole years. `null` with fewer than 5 years. |
| `p_bootstrap` | number or `null` | Two-sided bootstrap p-value for "lift differs from 1". `null` when untested. |
| `fdr_status` | `"supported"`, `"not_supported"`, `"untested"` | The value the UI should use. **Untested is not the same as failed.** |
| `fdr_supported` | `true`, `false`, `null` | Same as `fdr_status`, as a boolean. `null` means untested. |
| `untested_reason` | string, only when untested | Why the pair could not be tested. |

A supported pair can still have a lift below 1 (the driver makes that event *less* likely). Show the direction from `lift`.

Top level, `lift_multiple_testing`:

```json
{"method": "Benjamini-Hochberg", "q": 0.1, "pairs_total": 0, "pairs_tested": 0,
 "pairs_supported": 0, "pairs_untested": 0, "p_threshold": null}
```

`p_threshold` is the largest p-value that passed (`null` if none did). The same object is in `evidence/weather_graph_summary.json`.

Driver nodes carry `group`: `"water"` for the six water drivers (`lakes_warm`, `lakes_cold`, `pdo_positive`, `pdo_negative`, `amo_positive`, `amo_negative`) and `"atmosphere"` for the rest. `has_data` is now `true` only when the driver's data actually loaded on this run. A driver with `has_data: false` has no `driver_stats` rows and no edges. Show it as "no data yet", not as tested.

## How each city meets its lake

Each target city is matched to the nearest of a few approximate open-water points per lake (`LAKE_POINTS`). Nine cities are within 40 km and count as lake-shore: Toronto, Hamilton, Vineland, Oshawa, Kingston (Lake Ontario), Sarnia (Huron), Windsor (St. Clair), Sault Ste. Marie and Thunder Bay (Superior). The rest are inland. The distances are rough and only sort cities into these two groups.

## Rules that keep it honest

- **Causal.** Lake values are taken 2 days before issue. PDO and AMO are taken 2 months before the issue month. Lake anomalies used for forecasting compare each lake with a seasonal cycle fitted only on earlier years. Driver flags are judged 2 days before issue.
- **No leakage from the web.** Lifts are computed over the whole record, test period included, so they are never used as features. Only the flags ("was this driver's criterion met?") are used.
- **Descriptive versus forecasting.** The web draws with a whole-record lake anomaly, to match how it finds Ontario events. The residual learner uses the causal one.
- **Same cases.** Base, base + ocean and base + ocean + web are scored on identical cases. Each gets its own settings, chosen on development months only (2024-10 to 2025-03). Intervals resample whole issue months.

## Hypotheses, written down before any result was seen

These were committed with the code, before the ablation was run on real data:

1. **H1 (main).** Lake features reduce the residual learner's minimum-temperature error at lake-shore cities from October to February. Reasoning: overnight lows near open water depend strongly on the water temperature. If the global models hold a lake temperature that is off, their lows near the shore should be off with it.
2. **H2.** Lake features help less, or not at all, at inland cities. If they helped inland as much as on the shore, the gain would more likely be a seasonal or regime proxy than a lake effect.
3. **H3.** PDO, AMO and the weather web flags add nothing measurable at leads 0 to 6. The earlier residual test found that AO, NAO, PNA and ONI changed the error by 0.002 degC or less. Monthly ocean indices are even slower signals.

A result "helps" only if the whole 95% interval of the MAE change is below zero.

## Read the lake lifts with care

The air also heats and cools the lakes. A warm spell warms the water over the days before a heat event, so "warm lakes, then heat" will show a high lift even if the lake caused nothing. The web's lift cannot tell the two directions apart. The residual test is the stronger check, because it asks whether the lake adds anything **beyond** what the models already forecast for that day. A lake lift in the web is a lead to follow up, not a finding.

## How strong the evidence can be

The test period (2025-04 onward) was already used once for AWF v2 and once for the base residual learner. Any result from it is a **second look**: useful for deciding whether the idea is worth pursuing, not proof. The first clean test is the months after this commit. Run the ablation again once at least three full months exist after 2026-12-14 (end of March 2027 at the earliest), score only those months, and do not change the features or hypotheses in between.

## Run

The data hosts (NOAA GLERL, NCEI, PSL) are reached from GitHub Actions:

```powershell
gh workflow run research.yml     # weather web + ablation; results are a downloadable artifact
```

Locally, with the working data present:

```powershell
.\.venv\Scripts\python.exe -m awf.weather_graph            # fetches indices, NOAA drivers and ocean data
.\.venv\Scripts\python.exe -m awf.residual --ablation       # writes evidence/ocean_web_ablation.json
```
