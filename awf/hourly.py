"""Hour by hour forecast: temperature, humidity, rain, snow, wind and gusts for every city.

Temperature and rain come from the three model forecasts the daily update already
downloads. Humidity, wind and snowfall need one extra request for all cities together.
If that request fails, those values are missing and everything else still works.

Each hour is the average of the models that have a value. Temperatures are then moved so
that each day's warmest and coldest hours closely follow AWF's own high and low. Humidity
follows the moved temperature with the moisture in the air (the dew point) unchanged.
Wind, rain and snow are plain model averages with no local correction.

None of this has been scored yet. Every hourly forecast is archived in ARCHIVE_DIR so
that it can be.

    outputs/daily/hourly.json     what the pages read
"""

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import farm
from .sources import model_forecasts
from .sources.storage import write_json

API = "https://api.open-meteo.com/v1/forecast"
EXTRA = ("dew_point_2m", "wind_speed_10m", "wind_gusts_10m", "snowfall")
FIELDS = ("temp", "rh", "rain", "models_wet", "snow", "wind", "gust")
OUTPUT = "outputs/daily/hourly.json"
ARCHIVE_DIR = "data/daily/hourly_archive"
HOURS = 7 * 24
WET_HOUR_MM = 0.1
SMOOTH_HOURS = 1         # half-width when joining one day's temperature correction to the next


def extra_url(stations):
    lat, lon = (",".join(str(s[k]) for s in stations) for k in ("lat", "lon"))
    return (f"{API}?latitude={lat}&longitude={lon}&hourly={','.join(EXTRA)}&models={','.join(model_forecasts.MODELS)}"
            f"&forecast_days=9&timezone=GMT&wind_speed_unit=kmh")


def fetch_extra(stations):
    """{station id: hourly block} for humidity, wind and snow, from one request."""
    reply = model_forecasts._download(extra_url(stations))
    reply = reply if isinstance(reply, list) else [reply]
    if len(reply) != len(stations) or not all("hourly" in r for r in reply):
        raise ValueError("unexpected reply for humidity and wind")
    return {s["id"]: r["hourly"] for s, r in zip(stations, reply)}


def _values(block, name):
    """{hour: [value of each model that has one]} for one variable."""
    out = {}
    for model in model_forecasts.MODELS:
        for t, v in zip(block["time"], block.get(f"{name}_{model}") or []):
            if v is not None:
                out.setdefault(datetime.fromisoformat(t).replace(tzinfo=timezone.utc), []).append(float(v))
    return out


def _mean(values):
    return sum(values) / len(values) if values else None


def vapour_pressure(t):
    """Saturation vapour pressure in hPa (Magnus formula)."""
    return 6.112 * math.exp(17.62 * t / (243.12 + t))


def humidity(temp, dew):
    return max(1.0, min(100.0, 100 * vapour_pressure(min(dew, temp)) / vapour_pressure(temp)))


def match_daily(temps, daily):
    """Move hourly temperatures so each climate day (06 to 06 UTC) spans AWF's low to high.

    ``daily``: {date: (high, low)}. Days without all 24 hours or without an AWF value take
    the correction of the nearest corrected hour.
    """
    shift = {}
    days = {}
    for t in temps:
        days.setdefault((t - timedelta(hours=6)).date(), []).append(t)
    for day, hours in days.items():
        high, low = daily.get(day, (None, None))
        if high is None or low is None or len(hours) < 24 or high < low:
            continue
        top, bottom = max(temps[t] for t in hours), min(temps[t] for t in hours)
        stretch = (high - low) / (top - bottom) if top - bottom >= 1 else None
        for t in hours:
            # A nearly flat day is moved as a whole, and an extreme stretch is not trusted.
            shift[t] = (low + (temps[t] - bottom) * stretch - temps[t] if stretch is not None and 0.4 <= stretch <= 2.5
                        else (high + low) / 2 - (top + bottom) / 2)
    if not shift:
        return dict(temps), False
    known = sorted(shift)
    for t in temps:
        if t not in shift:
            shift[t] = shift[min(known, key=lambda k: abs(k - t))]
    out = {}
    for t in temps:
        near = [shift[k] for k in (t + timedelta(hours=d) for d in range(-SMOOTH_HOURS, SMOOTH_HOURS + 1)) if k in shift]
        # Only the seam between two days is smoothed, so the day's extremes stay in place.
        seam = (t - timedelta(hours=6)).hour in (*range(SMOOTH_HOURS), *range(24 - SMOOTH_HOURS, 24))
        out[t] = temps[t] + (_mean(near) if seam else shift[t])
    return out, True


def city(block, extra, leads, start):
    """Hourly lists for one city from ``start``, or None without model temperatures."""
    temps = {t: _mean(v) for t, v in _values(block, "temperature_2m").items()}
    if not any(t >= start for t in temps):
        return None
    daily = {datetime.fromisoformat(l["valid_date"]).date(): (l.get("tmax_c"), l.get("tmin_c")) for l in leads}
    temps = {t: v for t, v in temps.items() if t >= start - timedelta(hours=30)}
    moved, corrected = match_daily(temps, daily)
    rain = _values(block, "precipitation")
    more = {k: {t: _mean(v) for t, v in _values(extra, k).items()} if extra else {} for k in EXTRA}
    out = {k: [] for k in FIELDS}
    for i in range(HOURS):
        t = start + timedelta(hours=i)
        temp, dew, wet = moved.get(t), more["dew_point_2m"].get(t), rain.get(t)
        row = {"temp": temp, "rh": humidity(temp, dew) if temp is not None and dew is not None else None,
               "rain": _mean(wet) if wet else None, "models_wet": sum(v >= WET_HOUR_MM for v in wet) if wet else None,
               "snow": more["snowfall"].get(t), "wind": more["wind_speed_10m"].get(t), "gust": more["wind_gusts_10m"].get(t)}
        for k, v in row.items():
            out[k].append(None if v is None else round(v, 1) if k != "rh" else round(v))
    out["corrected"] = corrected
    out["model_count"] = max((len(v) for v in rain.values()), default=0)
    return out


def build(root, stations, forecasts, today, now, offline=False):
    """Write OUTPUT and the archive copy. Returns a list of errors, empty when all is well."""
    root, errors = Path(root), []
    payloads, _ = model_forecasts.fetch_live(root, stations, today=today, offline=True)
    extra = {}
    if not offline:
        try:
            extra = fetch_extra(stations)
        except model_forecasts.DOWNLOAD_ERRORS as exc:
            errors.append({"source": "hourly_extra", "error": str(exc)[:200]})
    start = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    leads = {p["station_identifier"]: p["leads"] for p in forecasts}
    cities = {}
    for s in stations:
        # A backup forecast has no model run behind it, so it gets no hourly forecast.
        fresh = [l for l in leads.get(s["id"], []) if l.get("source") != "statistical_fallback"]
        if s["id"] not in payloads or not fresh:
            continue
        hours = city(payloads[s["id"]]["response"]["hourly"], extra.get(s["id"]), fresh, start)
        if hours:
            hours["farm"] = farm.days(start, hours)
            cities[s["id"]] = hours
    result = {"schema_version": "hourly-1.0.0", "issue_date": str(today), "issued_at_utc": now.isoformat(),
              "start_utc": start.isoformat(), "scored": False, "cities": cities}
    write_json(root / OUTPUT, result)
    if cities and not offline:
        archive = root / ARCHIVE_DIR / f"{today}_{now:%H%M}.json"
        if not archive.exists():
            write_json(archive, {**result, "cities": {k: {f: c[f] for f in FIELDS} for k, c in cities.items()}})
    return errors


def load(root):
    try:
        return json.loads((Path(root) / OUTPUT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
