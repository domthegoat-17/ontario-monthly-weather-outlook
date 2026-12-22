# AWF: Adaptive Weather Forecasting for Ontario

**Live forecast: https://domthegoat-17.github.io/ontario-monthly-weather-outlook/**

AWF forecasts daily highs, lows and the chance of rain or snow for 23 Ontario cities, from today to seven days ahead. It learns from what each city actually recorded and scores itself in public. It is a personal research project, not an official forecast.

## Two forecasts, one goal

The goal is an independent predictor: AWF's own model plus live observations, with no other forecast as input. It is not there yet, so AWF runs two forecasts side by side.

- **The blend** is the main forecast today. It takes the GEM (Canada), ECMWF (Europe) and GFS (US) forecasts and corrects each for its recent errors in each city.
- **The own model** uses station reports only, from 70 stations between the Rockies and Quebec.

The own model becomes the main forecast once it beats a bias-corrected average of the three models on at least 90 days of live forecasts. The scoreboard shows how close it is.

## How accurate is it

Average miss for a forecast made one day ahead, replayed day by day from April 2025 to December 2026 using only what was known at the time:

| | High | Low |
| --- | --- | --- |
| **AWF blend** | 1.18 °C | 1.43 °C |
| Three models averaged, recent bias removed | 1.20 °C | 1.49 °C |
| Three models averaged | 1.41 °C | 1.77 °C |
| AWF own model, observations one day old | 3.08 °C | 2.85 °C |
| Normal for the date | 3.84 °C | 3.67 °C |

In plain terms: the blend clearly beats each model on its own. Its lead over a corrected average is small, and for highs it is within the noise at most ranges. Chance of rain is its strongest result. The own model beats guessing the normal, but has a long way to go.

## Pages

- **Forecast**: city forecasts, the next 48 hours, a regional map and what shaped each forecast. Cities using a backup forecast are labelled.
- **Farm**: cold and heat stress, spraying windows, freezing, wind and humidity, day by day. New, and not scored yet.
- **Scoreboard**: every forecast scored against the recorded temperature, next to the models it has to beat.
- **Weather web**: a research snapshot linking unusual Ontario weather to large-scale patterns. It does not affect the forecast.

[docs/METHODS.md](docs/METHODS.md) explains the methods and their limits.

## Run it yourself

Needs Python 3.14. The daily forecast uses only NumPy.

```
python -m venv .venv
.venv\Scripts\activate            # Windows
source .venv/bin/activate         # macOS or Linux
pip install -r requirements-daily.txt
python -m unittest discover -s tests
python -m awf.daily
```

Then open `outputs/daily/dashboard/index.html`. On Windows, `update.bat` runs the update and opens the page. A first run on a fresh clone downloads station history from 2000 and takes a while. To include the blend's model history, run `python scripts/fetch_nwp_archive.py` first.

## Layout

```
awf/        the forecasting package: sources, own model, blend, scoring, site
research/   offline studies, not part of the daily run
config/     station network and frozen model settings
evidence/   saved test results
scripts/    cloud data handling, model history download, Windows scheduled task
tests/      unit tests
docs/       methods
```

## Data and licence

Observations come from Environment and Climate Change Canada, NOAA and the US National Weather Service. Model forecasts come through [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). Full credits: [DATA_ATTRIBUTION.md](DATA_ATTRIBUTION.md).

The code is [MIT](LICENSE) licensed. This project is not affiliated with or endorsed by any of these organizations.
