"""AWF v2: an adaptive correction layer on top of professional model forecasts.

For every target city, variable and lead, AWF learns online how to turn the GEM, ECMWF
and GFS forecasts for that city into the best estimate of what the ECCC station will
record. This is model output statistics, updated every day:

- Temperature (max and min): exponentially weighted ridge regression in anomaly space,
  observed minus climatology on model minus climatology (optionally also on each
  model's other temperature variable). Weights start at an equal
  three-model average with no bias correction (the prior) and move as evidence
  accumulates. The forgetting factor lets it track seasonal and model changes.
- Precipitation occurrence (>= 1 mm): online logistic regression on the fraction of
  models with >= 1 mm, the mean log model amount and the climatological frequency.
- Precipitation amount: online regression of observed on mean model amount.
- Spread: exponentially weighted error of the corrected forecast itself.

Causality: a forecast issued on day I uses model values that existed on day I (see
awf/sources/model_forecasts.py for the conservative lead mapping) and observations through day I - obs_lag,
because ECCC daily values arrive one to two days late. Climatology comes from the
trend-aware editions in awf/own/network.py, chosen by the issue year.

The same loop also produces the reference forecasts the layer must beat, on identical
inputs: the raw three-model mean and each model with its trailing 30-day mean error
removed (and the mean of those, "bias-corrected consensus").
"""

import math
from dataclasses import dataclass

import numpy as np

from ..sources import model_forecasts

LEADS = 8           # 0 = the issue day itself, then 1..7
POP_MM = 1.0


@dataclass
class Settings:
    forgetting: float = 0.99
    ridge: float = 30.0
    spread_decay: float = 0.98
    obs_lag: int = 2
    season_terms: bool = False
    awf_member: bool = False
    cross_terms: bool = False
    recent_bias_term: bool = False
    bias_window: int = 30
    bias_min: int = 10

    def as_dict(self):
        return dict(self.__dict__)


@dataclass
class Inputs:
    dates: list
    stations: list
    obs: np.ndarray        # [n, J, 3] tmax, tmin, prcp
    clim_same: np.ndarray  # [n, J, 2] temperature climatology, edition of the date's own year
    clim_prev: np.ndarray  # [n, J, 2] previous-year edition
    pop_same: np.ndarray   # [n, J]
    pop_prev: np.ndarray
    nwp: np.ndarray        # [K=8, M, n, J, 3]; K = previous_dayK (index 0 unused in history)
    v1: np.ndarray = None  # [n, 7, J, 2] statistical AWF forecasts by anchor row and lead-1
    v1_pop: np.ndarray = None


def build_inputs(prep, history, v1_res=None):
    """Assemble arrays from network.prepare output and model_forecasts.load_history output."""
    dates = prep.dates
    n, J = len(dates), len(prep.targets)
    idx = {d: i for i, d in enumerate(dates)}
    tid = prep.target_index
    obs = prep.raw[:, tid][:, :, [0, 1, 2]].astype(float)
    F = np.full((model_forecasts.MAX_PREVIOUS_DAY + 1, len(model_forecasts.MODELS), n, J, 3), np.nan)
    for m, model in enumerate(model_forecasts.MODELS):
        for j, sid in enumerate(prep.targets):
            for k, days in history.get((model, sid), {}).items():
                for day, vals in days.items():
                    i = idx.get(day)
                    if i is not None:
                        F[k, m, i, j] = vals
    v1 = v1_pop = None
    if v1_res is not None:
        H = v1_res["blend"].shape[1]
        rows = v1_res["n_rows"]
        v1 = np.full((n, H, J, 2), np.nan); v1_pop = np.full((n, H, J), np.nan)
        for h in range(H):
            mu = v1_res["target_mu"][h][:rows, :, :2]; sd = v1_res["target_sd"][h][:rows, :, :2]
            v1[:rows, h] = mu + v1_res["blend"][:rows, h, :, :2] * sd
            v1_pop[:rows, h] = v1_res["pop"][:rows, h]
    return Inputs(dates, list(prep.targets), obs, prep.mu_same[:, tid, :2], prep.mu_prev[:, tid, :2],
                  prep.pop_clim_same, prep.pop_clim_prev, F, v1, v1_pop)


def _clim(inp, i, t):
    """Climatology for target row t as known on issue row i (issue-year edition)."""
    same = inp.dates[t].year == inp.dates[i].year
    return (inp.clim_same[t] if same else inp.clim_prev[t]), (inp.pop_same[t] if same else inp.pop_prev[t])


def _logit(p):
    p = np.clip(p, 0.02, 0.98)
    return np.log(p / (1 - p))


def run(inp, settings, start, last_issue, live=None, live_age=None):
    """Walk forward from issue row ``start`` to ``last_issue`` inclusive.

    ``live``: optional array [M, LEADS, J, 3] of latest-run values used for the final
    issue row instead of the archive (the live forecast). ``live_age``: optional [J] days
    by which each city's live run is older than the issue date. A run one day old is
    corrected with what was learned for one day further ahead. Returns a dict of arrays
    indexed [issue row, lead, station, ...].
    """
    n, J = len(inp.dates), len(inp.stations)
    M = len(model_forecasts.MODELS)
    lam, alpha, lag = settings.forgetting, settings.ridge, settings.obs_lag
    doy = np.array([d.timetuple().tm_yday for d in inp.dates], float)
    use_v1 = settings.awf_member and inp.v1 is not None
    d = 1 + M + (M if settings.cross_terms else 0) + (2 if settings.season_terms else 0) + (1 if use_v1 else 0)         + (1 if settings.recent_bias_term else 0)
    w0 = np.zeros(d); w0[1:1 + M] = 1.0 / M
    A = np.zeros((LEADS, J, 2, d, d)); b = np.zeros((LEADS, J, 2, d))
    eye = np.eye(d)
    # Precipitation: logistic [1, frac >= 1 mm, mean log1p amount, logit clim] and amount [1, mean amount].
    dp = 4
    Wl = np.tile(np.array([0.0, 0.0, 0.0, 1.0]), (LEADS, J, 1)); Hl = np.zeros((LEADS, J, dp, dp))
    Aa = np.zeros((LEADS, J, 2, 2)); ba = np.zeros((LEADS, J, 2)); wa0 = np.array([0.0, 1.0])
    sd2 = np.full((LEADS, J, 2), 4.0)
    Wb = settings.bias_window
    ebuf = np.full((LEADS, M, J, 2, Wb), np.nan); ecnt = np.zeros((LEADS, M, J, 2), int)
    gm, gj, gv = np.meshgrid(np.arange(M), np.arange(J), np.arange(2), indexing="ij")

    shape = (n, LEADS, J)
    # Features exactly as used when each forecast was issued; learning reuses them.
    Xc = np.full(shape + (2, d), np.nan); XPc = np.full(shape + (dp,), np.nan); XAc = np.full(shape + (2,), np.nan)
    out = {k: np.full(shape + (2,), np.nan) for k in ("fc", "sd", "raw_mean", "bc_mean", "clim")}
    out["bc_model"] = np.full(shape + (M, 2), np.nan)
    out["raw_model"] = np.full(shape + (M, 2), np.nan)
    out["bc_ready"] = np.zeros(shape, bool)
    out["n_models"] = np.zeros(shape, int)
    for k in ("pop", "pop_models", "pop_clim", "amount", "amount_models"):
        out[k] = np.full(shape, np.nan)

    def recent_bias(L):
        fin = np.isfinite(ebuf[L])
        return np.where(fin, ebuf[L], 0).sum(-1) / np.maximum(fin.sum(-1), 1)   # [M, J, 2]

    def model_values(i, t, L):
        if live is not None and i == last_issue:
            return live[:, L]                                   # [M, J, 3]
        return inp.nwp[model_forecasts.archive_k(L), :, t]                  # [M, J, 3]

    def features(i, t, L):
        raw = model_values(i, t, L)
        clim_t, popc = _clim(inp, i, t)
        anom = raw[:, :, :2] - clim_t[None]                    # [M, J, 2]
        avail = np.isfinite(anom)
        cnt = avail.sum(0)                                     # [J, 2]
        mean = np.where(cnt > 0, np.nansum(np.where(avail, anom, 0), 0) / np.maximum(cnt, 1), np.nan)
        filled = np.where(avail, anom, mean[None])
        cols = [np.ones((J, 2))] + [filled[m] for m in range(M)]
        if settings.cross_terms:
            # The other temperature variable of each model (min for max, max for min).
            cols += [filled[m][:, ::-1] for m in range(M)]
        if settings.season_terms:
            w = 2 * math.pi * doy[t] / 365.25
            cols += [np.full((J, 2), math.cos(w)), np.full((J, 2), math.sin(w))]
        if use_v1:
            h = L + lag - 1                                    # anchor = issue - lag
            a = i - lag
            v = inp.v1[a, h] - clim_t if 0 <= h < inp.v1.shape[1] and a >= 0 else np.full((J, 2), np.nan)
            cols.append(np.where(np.isfinite(v), v, 0.0))
        if settings.recent_bias_term:
            # Minus the models' mean error over the last bias_window verified days (as of
            # the issue day): lets the regression mix long and short memory of bias.
            cols.append(np.nan_to_num(-recent_bias(L).mean(0), nan=0.0))
        x = np.stack(cols, -1)                                 # [J, 2, d]
        x[cnt == 0] = np.nan
        pr = raw[:, :, 2]
        pav = np.isfinite(pr)
        pc = pav.sum(0)
        frac = np.where(pc > 0, np.nansum(np.where(pav, pr >= POP_MM, 0), 0) / np.maximum(pc, 1), np.nan)
        lmean = np.where(pc > 0, np.nansum(np.where(pav, np.log1p(np.clip(pr, 0, None)), 0), 0) / np.maximum(pc, 1), np.nan)
        amean = np.where(pc > 0, np.nansum(np.where(pav, np.clip(pr, 0, None), 0), 0) / np.maximum(pc, 1), np.nan)
        xp = np.stack([np.ones(J), frac, lmean, _logit(np.nan_to_num(popc, nan=0.3))], -1)
        xp[(pc == 0) | ~np.isfinite(popc)] = np.nan
        xa = np.stack([np.ones(J), amean], -1)
        xa[pc == 0] = np.nan
        return raw, clim_t, popc, x, cnt.min(1), xp, xa, frac, amean

    for i in range(start, last_issue + 1):
        for L in range(LEADS):
            # 1. Learn from the target that became observable today (issued L days before it).
            t_u = i - lag
            i_u = t_u - L
            if i_u >= start:
                raw = model_values(i_u, t_u, L)
                clim_t, popc = _clim(inp, i_u, t_u)
                x, xp, xa = Xc[i_u, L], XPc[i_u, L], XAc[i_u, L]
                y = inp.obs[t_u, :, :2] - clim_t
                ok = np.isfinite(y) & np.isfinite(x).all(-1)
                if ok.any():
                    outer = x[..., :, None] * x[..., None, :]
                    A[L][ok] = lam * A[L][ok] + outer[ok]
                    b[L][ok] = lam * b[L][ok] + x[ok] * y[ok][:, None]
                e = (out["fc"][i_u, L] - inp.obs[t_u, :, :2]) ** 2
                upd = np.isfinite(e)
                sd2[L][upd] = settings.spread_decay * sd2[L][upd] + (1 - settings.spread_decay) * e[upd]
                me = raw[:, :, :2] - inp.obs[t_u, None, :, :2]          # [M, J, 2]
                fin = np.isfinite(me)
                pos = ecnt[L] % Wb
                ebuf[L][gm[fin], gj[fin], gv[fin], pos[fin]] = me[fin]
                ecnt[L][fin] += 1
                pr_obs = inp.obs[t_u, :, 2]
                okp = np.isfinite(pr_obs) & np.isfinite(xp).all(-1)
                if okp.any():
                    yb = (pr_obs >= POP_MM).astype(float)
                    p = 1 / (1 + np.exp(-np.einsum("jd,jd->j", Wl[L], np.nan_to_num(xp))))
                    for j in np.where(okp)[0]:
                        Hl[L, j] = lam * Hl[L, j] + p[j] * (1 - p[j]) * np.outer(xp[j], xp[j])
                        Wl[L, j] += np.linalg.solve(Hl[L, j] + alpha * 0.1 * np.eye(dp), xp[j] * (yb[j] - p[j]))
                oka = np.isfinite(pr_obs) & np.isfinite(xa).all(-1)
                if oka.any():
                    Aa[L][oka] = lam * Aa[L][oka] + xa[oka][:, :, None] * xa[oka][:, None, :]
                    ba[L][oka] = lam * ba[L][oka] + xa[oka] * pr_obs[oka][:, None]

        # 2. Forecast the target L days after the issue day.
        for L in range(LEADS):
            t = i + L
            if t >= n:
                continue
            raw, clim_t, popc, x, cnt, xp, xa, frac, amean = features(i, t, L)
            Xc[i, L], XPc[i, L], XAc[i, L] = x, xp, xa
            learned = lambda stat: stat[L]
            if live_age is not None and i == last_issue:
                older = np.minimum(L + np.asarray(live_age), LEADS - 1)
                learned = lambda stat: stat[older, np.arange(J)]
            W = np.linalg.solve(learned(A) + alpha * eye, (learned(b) + alpha * w0)[..., None])[..., 0]   # [J, 2, d]
            out["fc"][i, L] = clim_t + np.einsum("jvd,jvd->jv", W, x)
            if i == last_issue:
                # Exact decomposition of the final issue: forecast = climatology + sum of terms.
                out.setdefault("terms", {})[L] = W * x                     # [J, 2, d]
            out["sd"][i, L] = np.sqrt(learned(sd2))
            out["clim"][i, L] = clim_t
            out["n_models"][i, L] = cnt
            out["raw_model"][i, L] = np.moveaxis(raw[:, :, :2], 0, 1)
            rf = np.isfinite(raw[:, :, :2])
            out["raw_mean"][i, L] = np.where(rf.any(0), np.where(rf, raw[:, :, :2], 0).sum(0) / np.maximum(rf.sum(0), 1), np.nan)
            enough = ecnt[L] >= settings.bias_min                         # [M, J, 2]
            with np.errstate(invalid="ignore"), np.errstate(divide="ignore"):
                bias = np.nansum(np.nan_to_num(ebuf[L], nan=0.0), -1) / np.maximum(np.isfinite(ebuf[L]).sum(-1), 1)
                bc = np.where(enough, raw[:, :, :2] - bias, np.nan)
                out["bc_model"][i, L] = np.moveaxis(bc, 0, 1)
                out["bc_ready"][i, L] = enough.all((0, 2))
                fin = np.isfinite(bc)
                out["bc_mean"][i, L] = np.where(fin.any(0), np.where(fin, bc, 0).sum(0) / np.maximum(fin.sum(0), 1), np.nan)
            okp = np.isfinite(xp).all(-1)
            p = 1 / (1 + np.exp(-np.einsum("jd,jd->j", learned(Wl), np.nan_to_num(xp))))
            out["pop"][i, L] = np.where(okp, np.clip(p, 0.01, 0.99), np.nan)
            out["pop_models"][i, L] = frac
            out["pop_clim"][i, L] = popc
            wa = np.linalg.solve(learned(Aa) + alpha * np.eye(2), (learned(ba) + alpha * wa0)[..., None])[..., 0]
            out["amount"][i, L] = np.where(np.isfinite(xa).all(-1), np.clip((wa * np.nan_to_num(xa)).sum(-1), 0, None), np.nan)
            out["amount_models"][i, L] = amean
    out["start"], out["last_issue"] = start, last_issue
    names = ["learned_adjustment"] + [f"{m}" for m in model_forecasts.MODELS]
    if settings.cross_terms:
        names += [f"{m}_other_variable" for m in model_forecasts.MODELS]
    if settings.season_terms:
        names += ["season_cos", "season_sin"]
    if use_v1:
        names.append("statistical_awf")
    if settings.recent_bias_term:
        names.append("recent_bias")
    out["term_names"] = names
    if use_v1:
        out["note_v1_member"] = "statistical AWF anomaly at anchor issue - obs_lag used as an extra predictor"
    return out


def live_array(inp, issue_row, live_by_station):
    """[M, LEADS, J, 3] latest-run values for targets issue+0..issue+7."""
    J = len(inp.stations)
    arr = np.full((len(model_forecasts.MODELS), LEADS, J, 3), np.nan)
    for j, sid in enumerate(inp.stations):
        per_model = live_by_station.get(sid, {})
        for m, model in enumerate(model_forecasts.MODELS):
            days = per_model.get(model, {})
            for L in range(LEADS):
                t = issue_row + L
                if t < len(inp.dates) and inp.dates[t] in days:
                    arr[m, L, j] = days[inp.dates[t]]
    return arr
