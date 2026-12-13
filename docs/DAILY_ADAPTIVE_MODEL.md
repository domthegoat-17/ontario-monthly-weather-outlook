# Daily adaptive network model

Added 2026-12-08 at the user's request: make AWF adaptive on everyday data, learn from trends, and use what is happening across the wider region to forecast Ontario. This track sits beside the monthly pipeline and does not change it. The monthly pipeline does not import it, and a test enforces that.

## Idea

Most Ontario weather arrives from the west, southwest and northwest. Yesterday's weather in Winnipeg, Minneapolis, Chicago or Detroit is information about tomorrow in Thunder Bay, Toronto or Ottawa. The model learns those relationships from 25 years of daily station observations, keeps learning every day, and adapts as seasons and regimes change.

## Network

`config/daily_network.json` lists 92 stations, 53 of them Ontario cities that AWF forecasts. Every city has a region (Southwest, Central, East, Northeast, Northwest, Far North) used to group it on the site and in the scoreboard.

- 11 original Ontario targets, the same current points as the monthly track.
- 12 added Ontario cities (2026-12-08), marked `patterns: false`. They are forecast with the frozen settings, but their anomalies do not enter the network patterns, so the patterns, analogs and every forecast for the original targets are exactly unchanged. A test checks this. Guelph has no current long-record station, so Elora RCS (about 20 km away) is used and labelled "Elora (near Guelph)".
- 22 more Ontario cities (2026-12-13), also `patterns: false`, chosen for complete recent ECCC temperature and precipitation records: Fort Severn, Peawanuck, Big Trout Lake, Sandy Lake, Attawapiskat, Lansdowne House, Ogoki Post, Moosonee, Sioux Lookout, Geraldton, Terrace Bay, Fort Frances, Kirkland Lake, Earlton (New Liskeard), Gore Bay (Manitoulin), Algonquin Park, Bancroft, Tobermory, Brockville, Mount Forest, Chatham-Kent and Delhi (Norfolk). Red Lake's airport station reports no precipitation, so Ear Falls, about 70 km away, stands in for it.
- 8 upstream Ontario stations that also became forecast cities (2026-12-13): Pickle Lake, Ear Falls, Armstrong, Kapuskasing, Atikokan, Parry Sound, Goderich and Trenton. Only their role changed; they stay in the network patterns exactly as tuned, so no other forecast changes. A test checks this.
- 10 Canadian upstream and neighbouring stations (Prairies, northwestern Ontario, Quebec, the lower Great Lakes), from ECCC climate-daily.
- 29 US first-order stations from the Rockies to the Ohio Valley and the upper Great Lakes, from NOAA GHCN-Daily.

GHCN-Daily station coordinates come from the source responses (`scripts/fill_network_metadata.py`), not from memory.

## Data

- ECCC climate-daily (api.weather.gc.ca): max and min temperature, total precipitation, snowfall and snow on ground. Values flagged missing or accumulated are dropped. Trace and estimated values are kept.
- NOAA GHCN-Daily through the NCEI Access Data Service: the same variables. Values with any NCEI quality flag are dropped. Snow is converted from mm to cm.
- NOAA NWS daily climate reports (api.weather.gov, product CLI): GHCN-Daily lags about five days, so the latest US days come from the final overnight CLI report for each airport. These values are marked preliminary. They never overwrite a GHCN-Daily value and are replaced once GHCN-Daily publishes. Same-day partial reports are rejected.

Every data response is archived with its URL, retrieval time and SHA-256 in `data/raw/daily` before it is parsed. Requests use fixed date blocks so history URLs stay stable. Blocks ending within 62 days of the run are refreshed to pick up new days and revisions. Listings used only to find CLI reports are not archived.

Missing observations are never zero-filled as weather. Inside the pattern features, a missing standardized anomaly counts as 0 ("no information, assume climatology"), and the fraction of reporting stations is published with each forecast.

## Model

1. **Climatology editions.** For every station and variable, a three-harmonic seasonal cycle plus a linear trend (only when at least eight years exist) is fitted on data before 1 January of each year. A forecast issued in year Y uses edition Y for both its features and the conversion back to degrees, so no later observation reaches it. A test perturbs all data after an issue day and checks that the issued forecast is unchanged.
2. **Network patterns.** Standardized anomalies of all stations (max and min temperature, log precipitation) are projected on the leading empirical orthogonal functions of the 2000-2009 basis period. Today's and yesterday's components describe the regional pattern and its movement.
3. **Adaptive regression.** For each target, variable (max and min temperature, log-precipitation anomaly) and lead (1 to 7 days), an exponentially weighted ridge regression is updated every day as soon as its target is observed. The forgetting factor sets how quickly old relationships fade. Features: season, the target's own recent anomalies, and the network components.
4. **Precipitation occurrence.** An online Newton logistic regression on the same features gives the probability of at least 1.0 mm.
5. **Analogs.** The 50 past days, within plus or minus 30 days of season, whose network pattern most resembles today's are found. What followed them gives an analog forecast, an analog precipitation probability and an analog average amount.
6. **Online stacking.** Member weights are learned by exponentially weighted least squares, shrunk toward a prior. Temperature combines regression and analog anomalies, so weights below one damp toward climatology at long leads. Precipitation probability combines logistic, analog and climatological probabilities.
7. **Uncertainty.** The spread is the recent root-mean-square error of the blended forecast for that target, variable and lead, scaled by the seasonal standard deviation.

Each run replays the whole record causally, so the published state is fully determined by archived observations and frozen settings.

## Attribution

The regression member is linear in the features, and the pattern components are linear in each station's anomalies. Each day-1 and day-2 maximum temperature forecast is therefore decomposed exactly into season, the target's own recent anomaly, and every network station's contribution in degrees. A test checks that the parts sum to the member forecast. The dashboard maps these contributions, showing which places' weather is pushing each Ontario forecast up or down. This explains what the model learned. It is not a physical causal claim.

## Evaluation design

- Basis period 2000-2009: components and the first climatology edition. Not scored.
- Tuning period 2010-2014: a 36-point grid (forgetting factor, ridge strength, component count) scored by mean CRPS skill for temperature and Brier skill for precipitation occurrence, leads 1 to 3. The selection is frozen in `config/daily_model.json` before the holdout is scored.
- Holdout 2015 onward: scored once with frozen settings. Day-by-day replay, with every forecast issued before its target is used for learning.
- Baselines: the same trend-aware climatology edition, and persistence of today's anomaly.
- Intervals: 95% percentile intervals from 2,000 resamples of whole calendar years, so correlated days and stations within a year are not treated as independent.
- Ablations on the holdout, as diagnostics only: no upstream network (own-station features only, no analogs), and no forgetting (forgetting factor 1).

Run with:

```powershell
.\.venv\Scripts\python.exe -m awf.daily_eval tune       # writes config/daily_model.json
.\.venv\Scripts\python.exe -m awf.daily_eval evaluate   # writes evidence/daily_holdout_evaluation.json
```

## Limitations

- Retrospective scoring uses observations as later quality-controlled, not as they were available live. Live runs use preliminary NWS reports and ECCC values of unknown finality.
- ECCC daily values arrive about two days late, so the anchor is usually two days before the run. Day 1 is often already over when published, and the dashboard marks such dates. Lead 3 is roughly "tomorrow" for a morning run.
- Climate-day definitions differ: ECCC synoptic days and US local-standard-time midnight days are offset by several hours. The model learns relationships as they appear in the data, but the mismatch adds noise.
- Station moves and instrument changes are not homogenized. Targets with short records (Windsor and North Bay from 2018, Sudbury and Sault Ste. Marie from 2011-2012) have fewer scored years.
- No comparison against professional numerical weather prediction was possible, because no archive of those forecasts was retrieved. Professional forecasts are expected to be considerably better at leads 1 to 5. This model is an independent, transparent statistical system, not a replacement.
- Snowfall amounts are not forecast. Most targets are automated and do not report new snowfall. A derived frozen-precipitation chance (precipitation probability times the chance that the mean temperature is below 0.5 °C) is shown, labelled, and unverified.
