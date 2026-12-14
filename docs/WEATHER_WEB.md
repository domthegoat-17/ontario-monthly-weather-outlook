# Weather web, residual learner and monthly re-tuning

Status: experimental research layer on top of AWF v2. Nothing here changes the published daily forecast. The residual learner and re-tuning only produce proposals for the user to approve.

## Weather web (`awf/weather_graph.py`, `awf/graph_view.py`)

A graph of unusual Ontario weather and the large-scale drivers that came before it. Open `outputs/graph/index.html` (offline, self-contained).

- **Events**: episodes at the 23 cities since 2000: heat, cold, heavy rain or snow, big day-to-day swings, and model misses (the bias-corrected three-model two-day forecast off by 4 degC or more, 2024 onward). Core events meet the criteria (for example, at least 3 cities at 2 standard deviations). Weaker candidate events join only if they connect to a core event or a driver.
- **Drivers**: 18 seeds with written criteria and physical reasoning (summarized from established climate science in the assistant's training knowledge, not from cited documents). Sixteen have data:
  - Indices (NOAA CPC, BoM): ENSO via ONI, AO, NAO, PNA, and MJO via RMM through 2024-02.
  - NOAA event lists (`awf/noaa_drivers.py`): stratospheric warmings (CSL compendium), low September Arctic sea ice (NSIDC v4), VEI 5+ eruptions (NCEI), recurving west-Pacific typhoons and tropical remnants near Ontario (IBTrACS), and heavy smoke over a city (HMS, May to September from 2023).
  - Water temperature (`awf/ocean.py`, added 2026-12-14): Great Lakes warm or cold (GLSEA), PDO and AMO phases. See [OCEAN_AND_WEB_FEATURES.md](OCEAN_AND_WEB_FEATURES.md).
  - Atmospheric rivers have no data yet. Lake-effect setups now have lake temperature but still need 850 hPa air temperature from reanalysis.
- **Edges store their data**: index values or dated events over the lag window, the lag, the cities' readings, and model errors. Event-to-event "followed_by" edges form chains, and "Trace chain upstream" in the viewer follows them.
- **Lift**: for each driver and event type, P(event day | driver primed) / P(event day | not), over the driver's months, with intervals from resampling whole years. Model-miss lifts cover only 3 years and carry no interval.

Supported so far (interval above 1), measured before the false discovery check was added. Rerun the web to see which survive it (`fdr_supported` in `evidence/weather_graph_summary.json`):

| Driver | Event type | Lift [95% CI] |
| --- | --- | --- |
| AO positive | heat | 2.01 [1.32, 3.24] |
| NAO positive | heat | 2.29 [1.54, 3.35] |
| PNA negative | heat | 1.40 [1.12, 1.74] |
| Tropical remnants near Ontario | heavy rain | 1.89 [1.05, 3.09] |

Not distinguishable from chance with the current definitions: every cold driver tested (AO negative, NAO negative, PNA positive, MJO 8-1-2, La Nina, stratospheric warming). The cold criterion is strict, and refining it is open work. Low Arctic sea ice goes with fewer cold events (0.51 [0.29, 0.84]). This is probably confounded by warming, since low-ice years are recent years.

Preliminary model-miss lifts (3 years, no interval): AO positive 4.3, NAO positive 2.3, stratospheric warming 2.2, El Nino 1.9, PNA negative 1.7.

## Article claims (`awf/claims.py`)

- Source: NOAA NCEI monthly Synoptic Discussions, 183 reports from 2011-07 to 2026-11, which explain weather in terms of its causes.
- Extraction: an LLM returns a fixed JSON format (cause, cause id, effect, regions, dates, strength of language, verbatim quote). A claim is discarded if its quote is not found in the article.
- Provider: any OpenAI-compatible endpoint, set in `config/llm.json` (DeepSeek by default). The key comes from the environment variable named there (`DEEPSEEK_API_KEY`). Each document is sent once (hash cache), with at most `max_documents_per_run` per run. Only public NOAA text is sent.
- In the graph, claims are their own edge type (`article_claim`). When the claimed cause is a data-backed driver, the edge records whether the criterion was actually met. Causes that are not seeds become purple driver nodes, and effects outside Ontario become grey "reported" nodes. This is how the web branches beyond Ontario.
- Status: built and tested with a fake provider. No document has been sent, because no key is set.

```powershell
$env:DEEPSEEK_API_KEY = "..."                                  # in your own terminal, never in chat
.\.venv\Scripts\python.exe -m awf.claims --max-docs 5          # small first run
.\.venv\Scripts\python.exe -m awf.weather_graph                # rebuild with claims
.\.venv\Scripts\python.exe -m awf.graph_view
```

## Residual learner (`awf/residual.py`)

- A gradient-boosted tree model predicts the AWF v2 error from issue-day signals: model anomalies and spread, AWF v2 anomalies, AO, NAO, PNA, ONI, snow depth, smoke, and recent errors. It is refitted monthly, walk-forward.
- Settings were chosen on 2024-10 to 2025-03 (shrink 0.25, 31 leaves). The test is a second look at 2025-04 onward, a period already scored once for AWF v2, so it is weaker evidence.
- Result (`evidence/residual_learner_test.json`): lows improve about 1% at leads 0 to 5, with intervals above zero. Highs improve 0.4 to 0.9% at leads 0 to 3, with intervals at or barely above zero. Highs gain nothing at leads 5 and 6, and the gain for lows is gone by lead 6.
- What it learned: almost all of the gain comes from a non-linear recombination of the model forecasts. The large-scale indices, snow depth and smoke each changed the error by 0.002 degC or less when shuffled. On this evidence, the big models already carry what those signals say.
- Status: proposal only, not wired into the daily forecast. Given the small gain and the second-look evidence, the honest recommendation is to wait for fresh months before enabling it.

## Monthly re-tuning (`awf/retune.py`)

- `python -m awf.retune propose`: tunes a challenger on every day before the last three complete months, then scores it and the champion on those months. The result goes to `proposals/awf_v2_<month>.json` with a recommendation. Nothing in `config/` changes.
- A comparison is "fresh" only if its window starts after the champion's freeze date (2026-12-08). The first fresh window ends in March 2027. Non-fresh proposals cannot be approved.
- `python -m awf.retune approve <file>`: run after the user decides. It writes the new settings, keeps the old ones in the manifest history, and sets a new freeze date.
- It runs manually; only the daily update is scheduled. Run it monthly, and off-cycle when the daily model-change check reports "likely model change" (`awf/drift.py`).
