# Methods

## The blend (`awf/blend`)

For each city, variable and day ahead, the blend learns how to turn the GEM, ECMWF and GFS forecasts into what the station will record. Temperatures use a regression updated daily, where older days count for less (half-life about 140 days). It starts as an equal average and moves as evidence builds. The chance of at least 1 mm uses the share of models showing rain, their amounts and the usual frequency for the date.

Model forecasts come from the Open-Meteo Previous Runs API. Days follow the Canadian climate day, 06 to 06 UTC. Observations are assumed to arrive two days late when learning. Settings were chosen on April 2024 to March 2025 and then frozen.

On day 1, averaging the three models supplies 91% of the blend's improvement over normals for highs, a simple bias fix 7%, and AWF's own corrections 1%. For lows it is 85%, 10% and 5%.

## The own model (`awf/own`)

It uses daily reports from 70 stations and no other forecast. Station departures from normal are reduced to 16 regional patterns. A regression learns what follows today's and yesterday's patterns, and is combined with the 50 most similar past days. Settings were chosen on 2010 to 2014.

Its main limit is input, not method. With observations one day old, as is typical live, it misses day 1 highs by 3.1 °C. With same-day observations that falls to 2.2 °C. More flexible learners, snow depth and longer memory improved it by only about 1% (`research/own_model_upgrades.py`, `evidence/own_model_upgrades.json`).

Next steps: hourly observations, to remove the delay, then a model trained on past maps of the atmosphere.

## Scoring (`awf/scoring`)

- Every forecaster is scored on the same cities and dates.
- **Live** scores use the first forecast issued for each date. **The record** replays each day since April 1, 2025, using only data available then.
- The fair rival is the corrected average: the three models averaged, each one's last 30 days of bias removed. For rain it is the share of models turned into a true probability.
- The record stops at day 6. No archived model run is old enough to test day 7 fairly.
- Intervals resample 10-day blocks, because neighbouring days share weather.
- The live comparison uses forecasts made from a fresh model run. A separate line reports every forecast as published, backups included.

Day 1 miss since April 2025, blend against corrected average: highs 1.18 and 1.20 °C, lows 1.43 and 1.49 °C. The lead on highs is within the noise at most ranges. Lows are 2 to 5% better through day 5. Rain chances are about 9% better on day 1.

## The pass mark

The own model becomes the main forecast once it beats the corrected average on at least 90 live issue days, 1 to 3 days ahead, for highs and lows separately, with the whole 95% interval in its favour. A good replay alone does not count.

## When a source fails

- **Observations:** the copy saved on an earlier day is used.
- **Model forecast for a city:** the download is retried, then a saved run up to two days old is used, corrected as a forecast made that much further ahead.
- **Neither available:** the own model fills in.

The last two are labelled on the site.

## Hour by hour and farm measures (`awf/hourly.py`, `awf/farm.py`)

Hourly values average GEM, ECMWF and GFS. Temperatures are then shaped to follow AWF's daily high and low, and humidity follows the shaped temperature at an unchanged dew point. Rain, snow, wind and gusts get no local correction. A city on a backup forecast has no hourly values.

Farm measures apply published rules of thumb to that outdoor air. The page lists each rule and its source. None of this has been scored: every hourly forecast is archived so it can be.

## Weather web (`research`)

A research snapshot linking unusual Ontario weather since 2000 to patterns such as El Nino and the Arctic Oscillation. Links show what happened together, not cause. It is not updated daily and does not affect the forecast. Rebuild it with `python -m research.weather_graph`.

## Known limits

- The live record is short: the first live forecast was issued on December 8, 2026.
- Replays use observations as later published, not as first received.
- Same-day forecasts can be issued late in the day, which makes them easier.
- The blend depends on Open-Meteo.
- Hourly values, humidity, wind, snowfall amounts and farm measures are unscored. The chance of frozen precipitation is an untested estimate.
