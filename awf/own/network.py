"""Adaptive daily forecasts for Ontario points from the upstream station network.

Method, in order:

1. Climatology editions. For each station and variable, a harmonic seasonal cycle plus a
   linear trend is fitted on data strictly before 1 January of each year. A forecast
   issued in year Y uses edition Y only, so no later observation reaches a forecast.
2. Network patterns. Standardized anomalies of every station (max and min temperature and
   log precipitation) are projected on the leading empirical orthogonal functions fitted
   on the basis period only. These components summarize what is happening across the
   upstream region, today and yesterday.
3. Adaptive regression. For every target, variable and lead, an exponentially weighted
   ridge regression is updated each day as soon as its target is observed. The
   forgetting factor lets it adapt to season and regime changes.
4. Analogs. Past days whose network pattern most resembles today's, within the same
   season, are found and what followed them is averaged.
5. Blend and uncertainty. The two members are weighted by their recent errors, and the
   spread comes from the recent error of the blend itself.

Missing observations are never zero-filled as weather. In pattern features a missing
standardized anomaly is set to 0, meaning "no information, assume climatology", and the
fraction of reporting stations is recorded with every issued forecast.
"""

import math
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np

from ..sources.observations import VARS

MODEL_VARS = ("TMAX", "TMIN", "PRCP")  # PRCP is modelled as log1p(mm) anomalies
VAR_INDEX = [VARS.index(v) for v in MODEL_VARS]
POP_THRESHOLD_MM = 1.0
TREND_ORIGIN = date(2013, 1, 1)
MIN_EDITION_DAYS = 730
MIN_TREND_YEARS = 8


@dataclass
class Settings:
    basis_start: date = date(2000, 1, 1)
    basis_end: date = date(2009, 12, 31)
    burn_in_start: date = date(2001, 1, 1)
    horizons: int = 7
    n_components: int = 16
    forgetting: float = 0.998
    ridge: float = 30.0
    analogs: int = 50
    analog_window_days: int = 30
    blend_decay: float = 0.99
    blend_ridge: float = 2.0
    spread_decay: float = 0.99
    use_patterns: bool = True
    use_analogs: bool = True

    def as_dict(self):
        return {k: (str(v) if isinstance(v, date) else v) for k, v in self.__dict__.items()}


def _harmonics(t_days, doy, trend):
    w = 2 * np.pi * doy / 365.25
    cols = [np.ones_like(w)]
    cols.append(t_days / 3652.5 if trend else np.zeros_like(w))
    for k in (1, 2, 3):
        cols += [np.cos(k * w), np.sin(k * w)]
    return np.stack(cols, axis=-1)


def _transform(values):
    out = values[..., VAR_INDEX].copy()
    out[..., 2] = np.log1p(np.clip(out[..., 2], 0, None))
    return out


@dataclass
class Prepared:
    dates: list
    targets: list
    target_index: np.ndarray
    raw: np.ndarray            # [n, S, 5] physical values
    z_same: np.ndarray         # [n, S, 3] anomaly vs own-year edition
    z_prev: np.ndarray         # [n, S, 3] anomaly vs previous-year edition
    mu_same: np.ndarray
    sd_same: np.ndarray
    mu_prev: np.ndarray
    sd_prev: np.ndarray
    pcs: np.ndarray            # [n, K]
    features: np.ndarray       # [n, J, d]
    pop_clim_same: np.ndarray  # [n, J] climatological P(precip >= threshold)
    pop_clim_prev: np.ndarray
    amt_clim_same: np.ndarray  # [n, J] climatological mean precipitation, mm
    amt_clim_prev: np.ndarray
    coverage: np.ndarray       # [n] fraction of network stations reporting TMAX
    editions: dict = field(default_factory=dict)
    loadings: np.ndarray = None   # [S*3, K] pattern loadings
    pc_scale: np.ndarray = None   # [K] basis-period standard deviation of each component
    station_ids: list = None


def edition_year(year, settings):
    return max(year, settings.basis_end.year + 1)


def prepare(data, stations, settings):
    """Compute causal anomalies, pattern components and features for every date."""
    dates = data.dates()
    n, S = data.values.shape[:2]
    doy = np.array([d.timetuple().tm_yday for d in dates], dtype=float)
    years = np.array([d.year for d in dates])
    t_days = np.array([(d - TREND_ORIGIN).days for d in dates], dtype=float)
    trans = _transform(data.values)  # [n, S, 3]
    first_ed = edition_year(years[0], settings)
    ed_years = list(range(first_ed, years[-1] + 1))
    ed_of_row = np.array([edition_year(y, settings) for y in years])
    mu_same = np.full((n, S, 3), np.nan); sd_same = np.full((n, S, 3), np.nan)
    mu_prev = np.full((n, S, 3), np.nan); sd_prev = np.full((n, S, 3), np.nan)
    ed_info = {}
    for ey in ed_years:
        m = np.array([d < date(ey, 1, 1) for d in dates])
        same_rows = ed_of_row == ey
        # Rows of the next edition need this one as their "previous" edition; the
        # first edition is its own previous edition.
        prev_rows = (ed_of_row == ey + 1) | (same_rows if ey == first_ed else False)
        use = same_rows | prev_rows
        info = {}
        for s in range(S):
            for v in range(3):
                y = trans[m, s, v]
                ok = np.isfinite(y)
                if ok.sum() < MIN_EDITION_DAYS:
                    continue
                span = (t_days[m][ok].max() - t_days[m][ok].min()) / 365.25
                trend = span >= MIN_TREND_YEARS
                X = _harmonics(t_days[m][ok], doy[m][ok], trend)
                coef, *_ = np.linalg.lstsq(X, y[ok], rcond=None)
                resid = y[ok] - X @ coef
                X2 = _harmonics(t_days[m][ok], doy[m][ok], False)[:, [0, 2, 3, 4, 5]]
                vcoef, *_ = np.linalg.lstsq(X2, resid ** 2, rcond=None)
                Xuse = _harmonics(t_days[use], doy[use], trend)
                mu = Xuse @ coef
                sd = np.sqrt(np.maximum(Xuse[:, [0, 2, 3, 4, 5]] @ vcoef, 0.2 * float(np.mean(resid ** 2))))
                sel_same = same_rows[use]; sel_prev = prev_rows[use]
                mu_same[same_rows, s, v] = mu[sel_same]; sd_same[same_rows, s, v] = sd[sel_same]
                mu_prev[prev_rows, s, v] = mu[sel_prev]; sd_prev[prev_rows, s, v] = sd[sel_prev]
                info[f"{s}:{v}"] = {"days": int(ok.sum()), "trend_per_decade": float(coef[1]) if trend else None}
        ed_info[ey] = info
    z_same = (trans - mu_same) / sd_same
    z_prev = (trans - mu_prev) / sd_prev

    # Network pattern components, fitted on the basis period only. Stations marked
    # "patterns": false (cities added after tuning) are forecast but do not enter the
    # patterns, so adding them leaves every other forecast exactly unchanged. Their
    # loadings are zero, which keeps pcs = filled @ loadings exact for attribution.
    in_patterns = {s["id"]: s.get("patterns", True) for s in stations}
    cols = np.repeat([in_patterns.get(sid, True) for sid in data.stations], 3)
    filled = np.nan_to_num(z_same, nan=0.0).reshape(n, -1)
    filled = np.clip(filled, -6, 6)
    basis_rows = np.array([settings.basis_start <= d <= settings.basis_end for d in dates])
    K = settings.n_components
    basis = filled[basis_rows][:, cols]
    _, _, vt = np.linalg.svd(basis - basis.mean(0), full_matrices=False)
    loadings = np.zeros((filled.shape[1], K))
    loadings[cols] = vt[:K].T
    pcs = filled @ loadings
    pc_scale = pcs[basis_rows].std(0)
    pcs /= pc_scale

    target_ids = [s["id"] for s in stations if s["role"] == "target"]
    tidx = np.array([data.stations.index(t) for t in target_ids])
    J = len(tidx)
    w = 2 * np.pi * doy / 365.25
    own = np.nan_to_num(z_same[:, tidx, :], nan=0.0)              # [n, J, 3]
    own_lag = np.vstack([own[:1] * 0, own[:-1]])
    pcs_lag = np.vstack([pcs[:1] * 0, pcs[:-1]])
    parts = [np.ones((n, J, 1)), np.repeat(np.cos(w)[:, None, None], J, 1), np.repeat(np.sin(w)[:, None, None], J, 1),
             own, own_lag[:, :, :2]]
    if settings.use_patterns:
        parts += [np.repeat(pcs[:, None, :], J, 1), np.repeat(pcs_lag[:, None, :], J, 1)]
    features = np.concatenate(parts, axis=2)

    # Climatological precipitation frequency and mean amount, causal per edition, +-15 days.
    precip = data.values[:, tidx, VARS.index("PRCP")]
    pop_same = np.full((n, J), np.nan); pop_prev = np.full((n, J), np.nan)
    amt_same = np.full((n, J), np.nan); amt_prev = np.full((n, J), np.nan)
    doy_i = doy.astype(int) - 1
    tables = {}
    for ey in ed_years:
        m = np.array([d < date(ey, 1, 1) for d in dates])
        hits = np.zeros((366, J)); counts = np.zeros((366, J)); sums = np.zeros((366, J))
        p = precip[m]; dd = doy_i[m]
        ok = np.isfinite(p)
        for j in range(J):
            np.add.at(counts[:, j], dd[ok[:, j]], 1)
            np.add.at(hits[:, j], dd[ok[:, j]], (p[ok[:, j], j] >= POP_THRESHOLD_MM).astype(float))
            np.add.at(sums[:, j], dd[ok[:, j]], p[ok[:, j], j])
        kernel = np.ones(31)
        def smooth(a):
            ext = np.concatenate([a[-15:], a, a[:15]])
            return np.stack([np.convolve(ext[:, j], kernel, "valid") for j in range(J)], 1)
        c, hsum, ssum = smooth(counts), smooth(hits), smooth(sums)
        enough = c >= 60
        tables[ey] = (np.where(enough, hsum / np.maximum(c, 1), np.nan), np.where(enough, ssum / np.maximum(c, 1), np.nan))
    for ey in ed_years:
        rows = ed_of_row == ey
        prev = ey - 1 if ey - 1 in tables else ey
        pop_same[rows] = tables[ey][0][doy_i[rows]]; amt_same[rows] = tables[ey][1][doy_i[rows]]
        pop_prev[rows] = tables[prev][0][doy_i[rows]]; amt_prev[rows] = tables[prev][1][doy_i[rows]]

    coverage = np.isfinite(data.values[:, :, 0]).mean(1)
    return Prepared(dates, target_ids, tidx, data.values, z_same, z_prev, mu_same, sd_same, mu_prev, sd_prev,
                    pcs, features, pop_same, pop_prev, amt_same, amt_prev, coverage,
                    {"edition_years": ed_years, "loadings_shape": list(loadings.shape)},
                    loadings, pc_scale, list(data.stations))


def _target_terms(prep, issue_rows, horizon, settings):
    """Anomaly, mean and sd of target dates relative to the issue-date edition."""
    years = np.array([d.year for d in prep.dates])
    n = len(prep.dates)
    tau = issue_rows + horizon
    valid = tau < n
    tau_c = np.minimum(tau, n - 1)
    same = np.array([edition_year(years[i], settings) for i in issue_rows]) == np.array(
        [edition_year(years[t], settings) for t in tau_c])
    J = prep.target_index
    pick = lambda a, b: np.where(same[:, None, None], a[tau_c][:, J], b[tau_c][:, J])
    z = pick(prep.z_same, prep.z_prev)
    mu = pick(prep.mu_same, prep.mu_prev)
    sd = pick(prep.sd_same, prep.sd_prev)
    pop = np.where(same[:, None], prep.pop_clim_same[tau_c], prep.pop_clim_prev[tau_c])
    amt = np.where(same[:, None], prep.amt_clim_same[tau_c], prep.amt_clim_prev[tau_c])
    z[~valid] = np.nan
    return z, mu, sd, pop, amt, tau_c, valid


def run(prep, settings, end_row=None, keep_state=False):
    """Strictly causal walk-forward replay. Each day: learn from targets that became
    observable, then issue forecasts for the next ``horizons`` days."""
    dates = prep.dates
    n = len(dates) if end_row is None else end_row + 1
    H, J, V = settings.horizons, len(prep.target_index), 3
    d = prep.features.shape[2]
    lam, alpha = settings.forgetting, settings.ridge
    start = dates.index(settings.burn_in_start)
    A = np.zeros((H, J, V, d, d)); b = np.zeros((H, J, V, d))
    eye = np.eye(d) * alpha
    Wl = np.zeros((H, J, d)); Hl = np.zeros((H, J, d, d))
    years = np.array([dd.year for dd in dates])
    doy = np.array([dd.timetuple().tm_yday for dd in dates])

    # Precompute target anomalies per issue row and lead.
    rows = np.arange(len(dates))
    tz, tmu, tsd, tpop, tamt, ttau, tvalid = zip(*[_target_terms(prep, rows, h + 1, settings) for h in range(H)])
    precip_raw = prep.raw[:, prep.target_index, VARS.index("PRCP")]

    out_rls = np.full((n, H, J, V), np.nan)
    out_an = np.full((n, H, J, V), np.nan)
    out_blend = np.full((n, H, J, V), np.nan)
    out_sd = np.full((n, H, J, V), np.nan)
    out_pop_log = np.full((n, H, J), np.nan)
    out_pop_an = np.full((n, H, J), np.nan)
    out_pop = np.full((n, H, J), np.nan)
    out_amt_an = np.full((n, H, J), np.nan)
    mse_b = np.ones((H, J, V))
    # Online stacking: exponentially weighted least squares for member weights,
    # shrunk toward a prior. Temperature members are (regression, analog) in
    # anomaly space, so weights below one damp toward climatology. Precipitation
    # members are (logistic, analog, climatology) probabilities.
    w0_t = np.array([1.0, 0.0]); w0_p = np.array([0.4, 0.2, 0.4])
    St = np.zeros((H, J, V, 2, 2)); st = np.zeros((H, J, V, 2))
    Sp = np.zeros((H, J, 3, 3)); sp = np.zeros((H, J, 3))
    eps = settings.blend_ridge; dec = settings.blend_decay
    state_vec = np.concatenate([prep.pcs, np.vstack([prep.pcs[:1] * 0, prep.pcs[:-1]])], axis=1)

    for t in range(start, n):
        # 1. Learn from every forecast whose target date is t.
        for h in range(H):
            i = t - (h + 1)
            if i < start:
                continue
            y = tz[h][i]                                   # [J, V]
            x = prep.features[i]                           # [J, d]
            ok = np.isfinite(y)
            if ok.any():
                outer = x[:, :, None] * x[:, None, :]      # [J, d, d]
                for v in range(V):
                    m = ok[:, v]
                    A[h, m, v] = lam * A[h, m, v] + outer[m]
                    b[h, m, v] = lam * b[h, m, v] + x[m] * y[m, v][:, None]
                # Online stacking statistics and blend error spread.
                f = np.stack([out_rls[i, h], np.nan_to_num(out_an[i, h])], axis=-1)   # [J, V, 2]
                upd = ok & np.isfinite(out_rls[i, h])
                St[h][upd] = dec * St[h][upd] + f[upd][:, :, None] * f[upd][:, None, :]
                st[h][upd] = dec * st[h][upd] + f[upd] * y[upd][:, None]
                e = (out_blend[i, h] - y) ** 2
                upd = np.isfinite(e)
                mse_b[h][upd] = settings.spread_decay * mse_b[h][upd] + (1 - settings.spread_decay) * e[upd]
            # Precipitation occurrence: online Newton logistic update.
            occ = precip_raw[t]
            okp = np.isfinite(occ) & np.isfinite(tz[h][i][:, 2])
            if okp.any():
                yb = (occ >= POP_THRESHOLD_MM).astype(float)
                x = prep.features[i]
                p = 1 / (1 + np.exp(-np.einsum("jd,jd->j", Wl[h], x)))
                g = (p * (1 - p))
                for j in np.where(okp)[0]:
                    Hl[h, j] = lam * Hl[h, j] + g[j] * np.outer(x[j], x[j])
                    step = np.linalg.solve(Hl[h, j] + eye, x[j] * (yb[j] - p[j]))
                    Wl[h, j] += step
                clim_i = tpop[h][i]
                fp = np.stack([out_pop_log[i, h], np.where(np.isfinite(out_pop_an[i, h]), out_pop_an[i, h], clim_i), clim_i], -1)
                upd = okp & np.isfinite(fp).all(-1)
                Sp[h][upd] = dec * Sp[h][upd] + fp[upd][:, :, None] * fp[upd][:, None, :]
                sp[h][upd] = dec * sp[h][upd] + fp[upd] * yb[upd][:, None]

        # 2. Issue forecasts from the state at t.
        x = prep.features[t]
        W = np.linalg.solve(A + eye, b[..., None])[..., 0]  # [H, J, V, d]
        f_rls = np.einsum("hjvd,jd->hjv", W, x)
        out_rls[t] = f_rls
        p_log = 1 / (1 + np.exp(-np.einsum("hjd,jd->hj", Wl, x)))
        out_pop_log[t] = p_log
        f_an = np.full((H, J, V), np.nan); p_an = np.full((H, J), np.nan); a_an = np.full((H, J), np.nan)
        if settings.use_analogs:
            last = t - H - 1
            if last > start + 365:
                cand = np.arange(start, last)
                dd = np.abs(doy[cand] - doy[t]); dd = np.minimum(dd, 366 - dd)
                cand = cand[dd <= settings.analog_window_days]
                if len(cand) >= settings.analogs:
                    dist = ((state_vec[cand] - state_vec[t]) ** 2).sum(1)
                    near = cand[np.argsort(dist)[:settings.analogs]]
                    for h in range(H):
                        zz = prep.z_same[near + h + 1][:, prep.target_index]      # [N, J, V]
                        cnt = np.isfinite(zz).sum(0)
                        f_an[h] = np.where(cnt >= 10, np.nanmean(np.where(cnt >= 10, zz, 0), 0), np.nan)
                        pr = precip_raw[near + h + 1]
                        cp = np.isfinite(pr).sum(0)
                        p_an[h] = np.where(cp >= 10, np.nansum(pr >= POP_THRESHOLD_MM, 0) / np.maximum(cp, 1), np.nan)
                        a_an[h] = np.where(cp >= 10, np.nansum(np.where(np.isfinite(pr), pr, 0), 0) / np.maximum(cp, 1), np.nan)
        out_an[t], out_pop_an[t], out_amt_an[t] = f_an, p_an, a_an
        wt = np.linalg.solve(St + eps * np.eye(2), (st + eps * w0_t)[..., None])[..., 0]     # [H, J, V, 2]
        out_blend[t] = wt[..., 0] * f_rls + wt[..., 1] * np.nan_to_num(f_an)
        out_sd[t] = np.sqrt(mse_b)
        clim_t = np.stack([tpop[h][t] for h in range(H)])                                      # [H, J]
        fp = np.stack([p_log, np.where(np.isfinite(p_an), p_an, clim_t), clim_t], -1)
        wp = np.linalg.solve(Sp + eps * np.eye(3), (sp + eps * w0_p)[..., None])[..., 0]
        pop = (wp * fp).sum(-1)
        out_pop[t] = np.where(np.isfinite(clim_t), np.clip(pop, 0.01, 0.99), np.nan)

    result = {"rls": out_rls, "analog": out_an, "blend": out_blend, "sd_z": out_sd,
              "pop_logistic": out_pop_log, "pop_analog": out_pop_an, "pop": out_pop, "amount_analog": out_amt_an,
              "target_z": tz, "target_mu": tmu, "target_sd": tsd, "target_pop_clim": tpop, "target_amt_clim": tamt,
              "target_row": ttau, "target_valid": tvalid, "n_rows": n, "start_row": start}
    if keep_state:
        result["weights"] = np.linalg.solve(A + eye, b[..., None])[..., 0]
    return result


def physical(prep, res, row):
    """Physical forecasts issued at ``row``: list of per-target dicts for each lead."""
    H = res["blend"].shape[1]
    out = []
    for j, sid in enumerate(prep.targets):
        leads = []
        for h in range(H):
            mu, sd = res["target_mu"][h][row, j], res["target_sd"][h][row, j]
            z, sz = res["blend"][row, h, j], res["sd_z"][row, h, j]
            def phys(v):
                if not np.isfinite(mu[v]) or not np.isfinite(z[v]):
                    return None, None
                return float(mu[v] + z[v] * sd[v]), float(sz[v] * sd[v])
            tmax, tmax_sd = phys(0)
            tmin, tmin_sd = phys(1)
            pop = res["pop"][row, h, j]
            amt = res["amount_analog"][row, h, j]
            frozen = None
            if tmax is not None and tmin is not None and np.isfinite(pop):
                mean_t = (tmax + tmin) / 2
                s = math.hypot(tmax_sd, tmin_sd) / 2
                frozen = float(pop * 0.5 * (1 + math.erf((0.5 - mean_t) / (s * math.sqrt(2)))))
            leads.append({"lead_days": h + 1, "valid_date": str(prep.dates[row] + timedelta(days=h + 1)),
                          "tmax_c": tmax, "tmax_sd_c": tmax_sd, "tmin_c": tmin, "tmin_sd_c": tmin_sd,
                          "tmax_climatology_c": float(mu[0]) if np.isfinite(mu[0]) else None,
                          "tmin_climatology_c": float(mu[1]) if np.isfinite(mu[1]) else None,
                          "pop": float(pop) if np.isfinite(pop) else None,
                          "pop_climatology": float(res["target_pop_clim"][h][row, j]) if np.isfinite(res["target_pop_clim"][h][row, j]) else None,
                          "precip_expected_mm": float(amt) if np.isfinite(amt) else None,
                          "frozen_precip_chance_derived": frozen})
        out.append({"station_identifier": sid, "leads": leads})
    return out


def attribution(prep, res, row, settings, lead=1, var=0):
    """Exact decomposition of the regression member's forecast anomaly, in physical units.

    The regression is linear in the features and the pattern components are linear in
    each station's standardized anomalies, so every station's today-and-yesterday
    anomalies contribute a definite amount. This explains the regression member only;
    the published forecast also blends in analogs.
    """
    if not settings.use_patterns or "weights" not in res:
        return None
    K = prep.loadings.shape[1]
    h = lead - 1
    out = []
    for j, sid in enumerate(prep.targets):
        w = res["weights"][h, j, var]
        x = prep.features[row, j]
        scale = res["target_sd"][h][row, j, var]
        if not np.isfinite(scale):
            out.append({"station_identifier": sid, "available": False}); continue
        today = np.nan_to_num(prep.z_same[row], nan=0.0).clip(-6, 6).reshape(-1)
        yday = np.nan_to_num(prep.z_same[row - 1], nan=0.0).clip(-6, 6).reshape(-1)
        coef_today = prep.loadings @ (w[8:8 + K] / prep.pc_scale)
        coef_yday = prep.loadings @ (w[8 + K:8 + 2 * K] / prep.pc_scale)
        per_input = (today * coef_today + yday * coef_yday).reshape(len(prep.station_ids), 3) * scale
        stations = [{"id": prep.station_ids[k], "contribution": float(per_input[k].sum()),
                     "by_variable": {"TMAX": float(per_input[k, 0]), "TMIN": float(per_input[k, 1]), "PRCP": float(per_input[k, 2])}}
                    for k in range(len(prep.station_ids))]
        out.append({"station_identifier": sid, "available": True, "lead_days": lead, "variable": MODEL_VARS[var],
                    "season_and_intercept": float((w[:3] * x[:3]).sum() * scale),
                    "own_recent_anomaly": float((w[3:8] * x[3:8]).sum() * scale),
                    "network_total": float(per_input.sum()),
                    "regression_member_anomaly": float((w * x).sum() * scale),
                    "stations": stations})
    return out
