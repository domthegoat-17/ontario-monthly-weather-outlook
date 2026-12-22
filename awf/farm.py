"""What the hourly forecast means on a farm: heat, cold, spraying, freezing, wind and snow.

Every measure is a published rule of thumb applied to outdoor air at the weather station.
Barn, hutch and field conditions differ. The sources are linked on the page (SOURCES).

- Heat: temperature humidity index, THI = (1.8 T + 32) - (0.55 - 0.0055 RH)(1.8 T - 26),
  T in Celsius. Dairy cows start to be affected at about 68.
- Cold: calves under three weeks use extra energy below about 10 C, older calves below
  about 0 C. Extra whole milk for young calves: 0.33 L a day for each 5 C below 15 C.
- Spraying: wind of 2 to 15 km/h at boom height and dry leaves; not when it is above 25 C
  with humidity under 40%. Wind at the boom is taken as 0.67 of the wind at 10 m.
"""

from datetime import timedelta
from zoneinfo import ZoneInfo

ONTARIO = ZoneInfo("America/Toronto")
THI_LEVELS = ((80, "severe"), (72, "moderate"), (68, "mild"))
PIG_WARM_C = 23
YOUNG_CALF_C, OLDER_CALF_C, MILK_BASE_C, MILK_L_PER_C = 10, 0, 15, 0.33 / 5
BOOM_FACTOR = 0.67
SPRAY_WIND = (2, 15)
SPRAY_IDEAL_MAX = 9.6
SPRAY_HOURS = range(6, 21)
SPRAY_MONTHS = range(4, 11)
DRY_AHEAD_HOURS = 2           # our own margin; the product label decides
GUST_PLAN_KMH, SNOW_PLAN_CM = 70, 10      # our own cut-offs for "plan around it"

SOURCES = [
    ("Heat in dairy cows", "University of Minnesota Extension", "https://extension.umn.edu/agriculture/animals-and-livestock/dairy/heat-stress-in-dairy-cattle"),
    ("Heat in pigs", "Government of Ontario", "https://www.ontario.ca/page/how-avoid-production-losses-swine-due-heat-stress"),
    ("Cold in calves", "University of Wisconsin Extension", "https://dairy.extension.wisc.edu/articles/cold-stress-in-dairy-calves/"),
    ("Extra milk for young calves", "AHDB", "https://ahdb.org.uk/knowledge-library/calves-in-cold-weather"),
    ("Spraying weather", "Government of Ontario", "https://www.ontario.ca/page/how-weather-conditions-affect-spray-applications"),
    ("Wind at boom height", "Sprayers 101", "https://sprayers101.com/tag/delta/"),
]


def thi(temp, rh):
    return (1.8 * temp + 32) - (0.55 - 0.0055 * rh) * (1.8 * temp - 26)


def heat_level(value):
    return next((name for bar, name in THI_LEVELS if value >= bar), "none")


def spray_state(i, hour, hours):
    """'good', 'caution', 'no' or None (unknown) for one hour."""
    temp, rh, wind = hours["temp"][i], hours["rh"][i], hours["wind"][i]
    wet = hours["models_wet"][i:i + 1 + DRY_AHEAD_HOURS]
    if None in (temp, rh, wind) or None in wet or len(wet) <= DRY_AHEAD_HOURS:
        return None
    boom = wind * BOOM_FACTOR
    if any(wet) or temp <= 0 or (temp > 25 and rh < 40) or not SPRAY_WIND[0] <= boom <= SPRAY_WIND[1]:
        return "no"
    return "good" if boom <= SPRAY_IDEAL_MAX else "caution"


def _clean(values):
    return [v for v in values if v is not None]


def _runs(hours):
    """[[first, last]] of consecutive local hours."""
    out = []
    for h in hours:
        if out and h == out[-1][1] + 1:
            out[-1][1] = h
        else:
            out.append([h, h])
    return out


def days(start, hours):
    """One summary per Ontario date. ``hours_covered`` below 24 marks a part day."""
    by_day = {}
    for i in range(len(hours["temp"])):
        local = (start + timedelta(hours=i)).astimezone(ONTARIO)
        if hours["temp"][i] is not None:
            by_day.setdefault(local.date(), []).append((i, local.hour))
    out = []
    for day, items in sorted(by_day.items()):
        ix = [i for i, _ in items]
        pick = lambda k: _clean(hours[k][i] for i in ix)
        temp, rh, wind, gust, snow, rain = (pick(k) for k in ("temp", "rh", "wind", "gust", "snow", "rain"))
        mean = sum(temp) / len(temp)
        index = [thi(hours["temp"][i], hours["rh"][i]) for i in ix if hours["rh"][i] is not None]
        row = {"date": str(day), "hours_covered": len(ix),
               "rh_min": min(rh) if rh else None, "rh_max": max(rh) if rh else None,
               "wind_max": max(wind) if wind else None, "gust_max": max(gust) if gust else None,
               "rain_mm": round(sum(rain), 1) if rain else None, "snow_cm": round(sum(snow), 1) if snow else None,
               "heat": {"thi_max": round(max(index)), "hours": sum(v >= 68 for v in index), "level": heat_level(max(index))} if index else None,
               "pig_hours": sum(v > PIG_WARM_C for v in temp),
               "cold": {"low": round(min(temp), 1), "young_hours": sum(v < YOUNG_CALF_C for v in temp),
                        "older_hours": sum(v < OLDER_CALF_C for v in temp),
                        "milk_l": round(max(0.0, MILK_BASE_C - mean) * MILK_L_PER_C, 1)},
               "freezing_hours": sum(v < 0 for v in temp)}
        states = {h: spray_state(i, h, hours) for i, h in items if h in SPRAY_HOURS}
        row["spray"] = {"in_season": day.month in SPRAY_MONTHS, "known": any(s is not None for s in states.values()),
                        "good": _runs([h for h, s in states.items() if s == "good"]),
                        "caution": _runs([h for h, s in states.items() if s == "caution"])}
        row["plan"] = {"wind": bool(gust) and max(gust) >= GUST_PLAN_KMH, "snow": bool(snow) and sum(snow) >= SNOW_PLAN_CM}
        out.append(row)
    return out
