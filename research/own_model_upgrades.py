"""Can AWF's own model be improved with the data already collected?

The own model (awf/own/network.py) forecasts from station observations alone. This study
tries stronger versions of the ideas behind it and measures what is left to gain:

- trees: gradient-boosted trees given every station's highs and lows, a third day of
  network patterns and snow depth at the city.
- mix: a weighted average of the own model and the trees.
- trees_on_own: the same trees, also given the own model's forecast and its two members,
  so they only have to learn when that forecast goes wrong.
- fresher observations: the unchanged own model with observations through the issue day
  instead of the day before. This is an upper bound: it assumes the whole issue day has
  been observed when the forecast is made.

Everything except that last item uses observations up to the day before issue, as the own
model usually has live. Trees are fitted on 2003 to 2021. Mix weights and the choice of
best upgrade use 2022 to March 2025. The test starts in April 2025.

The test period is not untouched: it was already used to test the blend and to explore
these same upgrades before this script was written. Treat the gains as optimistic. Only
live forecasts can confirm them.

    pip install -r requirements-research.txt
    python -m research.own_model_upgrades      writes evidence/own_model_upgrades.json
"""

import sys
from datetime import date
from pathlib import Path

import numpy as np

from awf.own import evaluate, network
from awf.sources.observations import VARS
from awf.sources.storage import write_json

ROOT = Path(__file__).resolve().parents[1]
FIT_START, SELECT_START, TEST_START = date(2003, 1, 1), date(2022, 1, 1), date(2025, 4, 1)
DELAY_DAYS = 1
DAYS_AHEAD = (1, 2, 3)
BLOCK_DAYS = 10
WEIGHTS = np.round(np.arange(0, 1.01, 0.1), 1)
TREES = dict(max_iter=250, learning_rate=0.05, max_leaf_nodes=23, min_samples_leaf=300, l2_regularization=10,
             max_features=0.3, categorical_features=[0], random_state=0)


def gain_interval(new, old, issue, rng, n=2000):
    """95% interval of the share of error removed, resampling blocks of issue days."""
    _, block = np.unique(issue // BLOCK_DAYS, return_inverse=True)
    a, b = np.bincount(block, new), np.bincount(block, old)
    pick = rng.integers(0, len(a), (n, len(a)))
    return [round(float(q), 4) for q in np.percentile(1 - a[pick].sum(1) / b[pick].sum(1), [2.5, 97.5])]


def city_rows(prep, res, lead, v, first, last):
    """Inputs and targets for one variable. ``lead`` counts from the last observed day."""
    doy = np.array([d.timetuple().tm_yday for d in prep.dates]) * 2 * np.pi / 365.25
    z = np.nan_to_num(prep.z_same, nan=0.0).clip(-6, 6)
    two_days_back = np.vstack([prep.pcs[:2] * 0, prep.pcs[:-2]])
    snow = np.nan_to_num(np.log1p(np.clip(prep.raw[:, prep.target_index, VARS.index("SNWD")], 0, None)))
    r = np.arange(first, last - lead + 1)
    parts = []
    for j in range(len(prep.targets)):
        x = np.column_stack([np.full(len(r), j), np.cos(doy[r]), np.sin(doy[r]), prep.features[r, j, 3:],
                             two_days_back[r], snow[r, j], z[r, :, 0], z[r, :, 1]])
        own = np.column_stack([m[r, lead - 1, j, v] for m in (res["blend"], res["rls"], res["analog"])])
        parts.append((x, own, res["target_z"][lead - 1][r, j, v], res["target_sd"][lead - 1][r, j, v], r))
    return [np.concatenate(p) for p in zip(*parts)]


def study(root, log=print):
    from sklearn.ensemble import HistGradientBoostingRegressor
    data, stations = evaluate.load_inputs(root)
    settings, _ = evaluate.settings_from_manifest(root)
    prep = network.prepare(data, stations, settings)
    res = network.run(prep, settings)
    row = prep.dates.index
    observed = np.where(np.isfinite(prep.raw[:, prep.target_index, 0]).any(1))[0]
    last, select, test = int(observed[-1]), row(SELECT_START), row(TEST_START)
    rng = np.random.default_rng(0)
    report = {"question": "How much can the observations-only model gain from the data already collected?",
              "caution": "The test period had been looked at before, for the blend and for these upgrades. Gains are likely optimistic.",
              "observation_delay_days": DELAY_DAYS, "fit": [str(FIT_START), str(SELECT_START)],
              "selection": [str(SELECT_START), str(TEST_START)], "test": [str(TEST_START), str(prep.dates[last])],
              "tree_settings": {k: v for k, v in TREES.items() if k != "categorical_features"},
              "interval": f"95%, resampling {BLOCK_DAYS}-day blocks", "results": []}
    for ahead in DAYS_AHEAD:
        lead = ahead + DELAY_DAYS
        for v, name in ((0, "high"), (1, "low")):
            x, own, y, sd, anchor = city_rows(prep, res, lead, v, row(FIT_START), last)
            ok = np.isfinite(y) & np.isfinite(sd) & np.isfinite(own).all(1)
            target = anchor + lead
            fit = ok & (target < select) & (anchor % 2 == 0)      # neighbouring days are near copies
            choose, final = ok & (anchor >= select) & (target < test), ok & (anchor + DELAY_DAYS >= test)
            miss = lambda f, s: np.abs((f[s] - y[s]) * sd[s])
            trees = HistGradientBoostingRegressor(**TREES).fit(x[fit], y[fit]).predict(x)
            both = np.column_stack([x, own])
            stacked = HistGradientBoostingRegressor(**TREES).fit(both[fit], y[fit]).predict(both)
            blend = own[:, 0]
            w = float(min(WEIGHTS, key=lambda q: miss(q * blend + (1 - q) * trees, choose).mean()))
            forecasts = {"own_model": blend, "trees": trees, "mix": w * blend + (1 - w) * trees,
                         "trees_on_own": stacked, "normal": np.zeros_like(blend)}
            best = min(("trees", "mix", "trees_on_own"), key=lambda k: miss(forecasts[k], choose).mean())
            base = miss(blend, final)
            item = {"days_ahead": ahead, "variable": name, "n_test": int(final.sum()), "own_weight_in_mix": w,
                    "selection_mae": {k: round(float(miss(f, choose).mean()), 3) for k, f in forecasts.items()},
                    "test_mae": {k: round(float(miss(f, final).mean()), 3) for k, f in forecasts.items()},
                    "chosen_upgrade": best, "chosen_gain": round(float(1 - miss(forecasts[best], final).sum() / base.sum()), 4),
                    "chosen_gain_ci95": gain_interval(miss(forecasts[best], final), base, anchor[final], rng)}
            # Same target days, unchanged model, observations one day newer.
            t = np.arange(test + ahead, last + 1)
            err = {}
            for delay in (0, DELAY_DAYS):
                h, a = ahead + delay - 1, t - ahead - delay
                err[delay] = np.abs(res["blend"][a, h, :, v] - res["target_z"][h][a, :, v]) * res["target_sd"][h][a, :, v]
            both_ok = np.isfinite(err[0]) & np.isfinite(err[DELAY_DAYS])
            days = np.repeat(t[:, None], both_ok.shape[1], 1)[both_ok]
            new, old = err[0][both_ok], err[DELAY_DAYS][both_ok]
            item["fresher_observations"] = {"mae_one_day_old": round(float(old.mean()), 3), "mae_same_day": round(float(new.mean()), 3),
                                            "gain": round(float(1 - new.sum() / old.sum()), 4),
                                            "gain_ci95": gain_interval(new, old, days, rng)}
            report["results"].append(item)
            log(ahead, name, item["test_mae"], best, item["chosen_gain"], item["chosen_gain_ci95"], item["fresher_observations"])
    write_json(Path(root) / "evidence/own_model_upgrades.json", report)
    return report


if __name__ == "__main__":
    study(ROOT)
    sys.exit(0)
