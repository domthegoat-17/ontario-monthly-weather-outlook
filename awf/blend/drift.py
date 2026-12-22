"""Model-change check: flag when one model's errors shift relative to the other two.

A model upgrade (new physics, resolution or data assimilation) can change a model's
biases overnight. Weather and season move all three models' errors together, so the
check compares each model with the other two: for every day, the station-averaged
difference between that model's error and the mean error of the others, for the
two-day forecast (previous_day2, AWF lead 1), max and min temperature.

Relative errors also have a seasonal cycle of their own (in autumn GEM's lows run colder
than the others and GFS's warmer), so a harmonic seasonal cycle is fitted to each
model's relative error on days before the window only (at least 365 of them) and
removed. The last WINDOW days of the remainder are compared with the BASELINE days
before them; the standard error comes from the spread of WINDOW-day block means over
the baseline, which respects day-to-day correlation. The baseline and the seasonal fit
stop GAP days before the window, so a shift that started up to GAP days ago is still
measured against clean history instead of being absorbed into it.

Attribution: when one model shifts by +s, each of the other two looks like -s/2 relative
to the others. A model is flagged only if |z| >= Z_FLAG and its shift is at least
DOMINANCE times the largest shift of the other two for that variable.

A flag means "re-tuning is worth running off-cycle", not that the forecast is wrong:
AWF keeps learning daily and adapts to a shifted bias within weeks either way.
"""

import numpy as np

from ..sources import model_forecasts

WINDOW = 14
BASELINE = 365
MIN_FIT_DAYS = 365
Z_FLAG = 4.0
GAP = 28
DOMINANCE = 1.5
MIN_STATIONS = 8


def daily_relative(inp, k=2):
    """[n, M, 2] station-mean (model error minus the other models' mean error)."""
    err = inp.nwp[k][..., :2] - inp.obs[None, :, :, :2]          # [M, n, J, 2]
    ok = np.isfinite(err).all(0)
    M = err.shape[0]
    rel = np.full((len(inp.dates), M, 2), np.nan)
    cnt = ok.sum(1)
    for m in range(M):
        others = np.mean([err[o] for o in range(M) if o != m], 0)
        d = np.where(ok, err[m] - others, 0.0)
        rel[:, m] = np.where(cnt >= MIN_STATIONS, d.sum(1) / np.maximum(cnt, 1), np.nan)
    return rel


def _deseason(series, dates, lo, end_row):
    """Remove a seasonal cycle fitted on rows before ``lo`` only; None if too little data."""
    doy = np.array([d.timetuple().tm_yday for d in dates[:end_row + 1]], float)
    w = 2 * np.pi * doy / 365.25
    X = np.stack([np.ones_like(w), np.cos(w), np.sin(w), np.cos(2 * w), np.sin(2 * w)], 1)
    y = series[:end_row + 1]
    fit = np.isfinite(y) & (np.arange(end_row + 1) < lo)
    if fit.sum() < MIN_FIT_DAYS:
        return None
    coef, *_ = np.linalg.lstsq(X[fit], y[fit], rcond=None)
    return y - X @ coef


def check(inp, end_row, rel=None):
    """One entry per model and variable for the window ending at ``end_row``."""
    if rel is None:
        rel = daily_relative(inp)
    lo = end_row - WINDOW + 1
    ref_end = lo - GAP
    b0 = max(0, ref_end - BASELINE)
    out = []
    for m, model in enumerate(model_forecasts.MODELS):
        for v, var in ((0, "tmax"), (1, "tmin")):
            r = _deseason(rel[:, m, v], inp.dates, ref_end, end_row)
            if r is None:
                continue
            win, base = r[lo:end_row + 1], r[b0:ref_end]
            if np.isfinite(win).sum() < WINDOW // 2:
                continue
            blocks = [np.nanmean(base[s:s + WINDOW]) for s in range(0, len(base) - WINDOW + 1, 3)
                      if np.isfinite(base[s:s + WINDOW]).sum() >= WINDOW // 2]
            se = max(float(np.std(blocks)), 0.05)
            shift = float(np.nanmean(win) - np.nanmean(base))
            z = shift / se
            out.append({"model": model, "variable": var, "window": [str(inp.dates[lo]), str(inp.dates[end_row])],
                        "relative_bias_shift_c": round(shift, 2), "z": round(z, 1), "flag": bool(abs(z) >= Z_FLAG)})
    for e in out:
        rivals = [abs(o["relative_bias_shift_c"]) for o in out if o["variable"] == e["variable"] and o["model"] != e["model"]]
        if rivals and abs(e["relative_bias_shift_c"]) < DOMINANCE * max(rivals):
            e["flag"] = False
    return out


def history(inp, start_row, end_row):
    """Run the check on every day and group flagged days into episodes."""
    rel = daily_relative(inp)
    episodes, open_ep = [], {}
    for r in range(start_row, end_row + 1):
        for f in check(inp, r, rel):
            if not f["flag"]:
                continue
            key = (f["model"], f["variable"])
            date = str(inp.dates[r])
            last = open_ep.get(key)
            if last and (np.datetime64(date) - np.datetime64(last["end"])).astype(int) <= 3:
                last["end"] = date
                last["max_abs_z"] = max(last["max_abs_z"], abs(f["z"]))
            else:
                open_ep[key] = {"model": f["model"], "variable": f["variable"], "start": date, "end": date,
                                "max_abs_z": abs(f["z"]), "relative_bias_shift_c": f["relative_bias_shift_c"]}
                episodes.append(open_ep[key])
    return episodes


PERSIST_DAYS = 28
PERSIST_MIN = 22


def status(inp, end_row, rel=None):
    """Two-level status per model and variable: 'watch' when flagged today, 'likely model
    change' when flagged on at least PERSIST_MIN of the last PERSIST_DAYS days. Weather
    regimes that make models disagree usually fade within three weeks; upgrades persist."""
    if rel is None:
        rel = daily_relative(inp)
    counts, today = {}, {}
    for r in range(end_row - PERSIST_DAYS + 1, end_row + 1):
        for f in check(inp, r, rel):
            key = (f["model"], f["variable"])
            counts[key] = counts.get(key, 0) + f["flag"]
            if r == end_row:
                today[key] = f
    out = []
    for key, f in today.items():
        level = "likely_model_change" if f["flag"] and counts[key] >= PERSIST_MIN else ("watch" if f["flag"] else "none")
        out.append(dict(f, days_flagged_last_28=counts[key], level=level))
    return out
