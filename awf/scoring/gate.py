"""The pass mark: when may AWF's own model replace the blend as the headline forecast?

The own model uses observations only. It becomes the headline once it beats the corrected
average (GEM, ECMWF and GFS averaged, each one's recent bias removed) on live forecasts:

- made 1 to 3 days ahead, at least MIN_LIVE_DAYS issue days,
- for daytime highs and overnight lows separately,
- with the whole 95% interval of the error difference below zero.

This module only reports. Switching the headline stays a deliberate change in code.

``progress`` says how far the own model has come from the seasonal normal (0) to the
corrected average (1), from the walk-forward record until enough live days exist.
"""

MIN_LIVE_DAYS = 90
OWN, BAR, FLOOR = "statistical", "consensus_bias_corrected", "climatology"


def _progress(sources):
    own, bar, floor = (sources.get(k, {}).get("mae") for k in (OWN, BAR, FLOOR))
    if None in (own, bar, floor) or floor <= bar:
        return None
    return round((floor - own) / (floor - bar), 3)


def status(live, record):
    """Gate report from the ``own_vs_bar`` summaries of the two record books."""
    out = {"rule": f"Own model beats the corrected average on live forecasts 1 to 3 days ahead over at least {MIN_LIVE_DAYS} "
                   "issue days, for highs and for lows, with the whole 95% interval below zero.",
           "min_live_days": MIN_LIVE_DAYS, "variables": {}}
    passed = []
    for var in ("tmax", "tmin"):
        now = (live or {}).get("own_vs_bar", {}).get(var) or {}
        past = (record or {}).get("own_vs_bar", {}).get(var) or {}
        ci = now.get("own_minus_bar_ci95")
        ok = now.get("days", 0) >= MIN_LIVE_DAYS and ci is not None and ci[1] < 0
        basis = now if now.get("days", 0) >= MIN_LIVE_DAYS else past
        out["variables"][var] = {"passed": bool(ok), "live_days": now.get("days", 0), "live": now, "record": past,
                                 "progress": _progress(basis.get("sources", {}))}
        passed.append(ok)
    out["passed"] = all(passed)
    return out
