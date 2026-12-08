"""Monthly re-tuning of AWF v2 that proposes, never promotes.

``propose``: the champion is the frozen config/awf_v2.json. A challenger is tuned on
every day before a comparison window (the last three complete months with observations)
using the same grid as the original tuning. Both are then scored on that window, which
neither was tuned on. The result is written to proposals/awf_v2_<window end>.json with a
recommendation. Nothing in config/ changes.

The window must start after the champion was frozen. Earlier months were already seen
(they were in the champion's development or test data), so a comparison on them is
labelled "not fresh" and cannot be approved. With the champion frozen on 2026-12-08, the
first fresh window ends in March 2027.

``approve <proposal>``: after the user decides, copies the challenger's settings into
config/awf_v2.json, keeps the previous manifest in its history, and sets a new freeze
date. Commit the change afterwards.

Recommendation rule: the challenger's objective must be higher and the week-resampled
95% interval of the objective difference must exclude zero.
"""

import argparse
import itertools
import json
import sys
import time
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from . import mos, mos_eval, nwp
from .storage import write_json

ROOT = Path(__file__).resolve().parents[1]
FOLDER = "proposals"
WINDOW_MONTHS = 3


def _window(inp):
    have = [i for i in range(len(inp.dates)) if np.isfinite(inp.obs[i, :, 0]).any() and np.isfinite(inp.nwp[nwp.MAX_PREVIOUS_DAY, :, i]).any()]
    last = inp.dates[have[-1]]
    end = last.replace(day=1) - timedelta(days=1) if last.month == (last + timedelta(days=1)).month else last
    start = end.replace(day=1)
    for _ in range(WINDOW_MONTHS - 1):
        start = (start - timedelta(days=1)).replace(day=1)
    return start, end, have[-1]


def _case_errors(inp, out, start, end):
    """Per issue week: summed objective components for the window (for resampling)."""
    sc = mos_eval.score(inp, out, start, end, end)
    return mos_eval.objective(sc), sc


def _weekly_objective_diff(inp, out_a, out_b, start, end, rng, n=1000):
    weeks, d = [], start
    while d <= end:
        weeks.append((d, min(end, d + timedelta(days=6)))); d += timedelta(days=7)
    per = []
    for a, b in weeks:
        try:
            per.append((mos_eval.objective(mos_eval.score(inp, out_b, a, b, end)) - mos_eval.objective(mos_eval.score(inp, out_a, a, b, end))))
        except (ValueError, ZeroDivisionError, KeyError, IndexError):
            continue
    per = np.array([p for p in per if np.isfinite(p)])
    if len(per) < 6:
        return None
    boots = [per[rng.integers(0, len(per), len(per))].mean() for _ in range(n)]
    return [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))]


def propose(root, log=print):
    champion, manifest, digest = mos_eval.settings_from_manifest(root)
    frozen_on = date.fromisoformat(manifest["frozen_on"])
    inp = mos_eval.load(root)
    start_row = inp.dates.index(mos_eval.FIRST_ISSUE)
    w_start, w_end, last_row = _window(inp)
    fresh = w_start > frozen_on
    tune_end = inp.dates.index(w_start - timedelta(days=1))
    trials = []
    for combo in itertools.product(*mos_eval.GRID.values()):
        s = replace(champion, **dict(zip(mos_eval.GRID, combo)))
        out = mos.run(inp, s, start_row, tune_end)
        sc = mos_eval.score(inp, out, mos_eval.DEV[0], w_start - timedelta(days=1), w_start - timedelta(days=1))
        trials.append({"settings": dict(zip(mos_eval.GRID, combo)), "objective": mos_eval.objective(sc)})
    best = max(trials, key=lambda r: r["objective"])
    challenger = replace(champion, **best["settings"])
    out_c = mos.run(inp, champion, start_row, last_row)
    out_n = mos.run(inp, challenger, start_row, last_row)
    obj_c, sc_c = _case_errors(inp, out_c, w_start, w_end)
    obj_n, sc_n = _case_errors(inp, out_n, w_start, w_end)
    ci = _weekly_objective_diff(inp, out_c, out_n, w_start, w_end, np.random.default_rng(0))
    same = challenger == champion
    recommend = bool(fresh and not same and obj_n > obj_c and ci and ci[0] > 0)
    proposal = {
        "created": str(date.today()), "champion_manifest_sha256_16": digest, "champion_frozen_on": str(frozen_on),
        "comparison_window": [str(w_start), str(w_end)], "fresh": fresh,
        "fresh_note": None if fresh else "Window starts before the champion was frozen; these months were already seen. Not approvable.",
        "champion": {"settings": champion.as_dict(), "objective": obj_c},
        "challenger": {"settings": challenger.as_dict(), "objective": obj_n, "tuned_through": str(w_start - timedelta(days=1)),
                       "identical_to_champion": same},
        "objective_difference_ci95_week_resampled": ci,
        "recommend_approval": recommend,
        "tmax_mae_by_lead": {"champion": [round(r["awf_v2_mae"], 3) for r in sc_c["TMAX"]], "challenger": [round(r["awf_v2_mae"], 3) for r in sc_n["TMAX"]]},
        "tmin_mae_by_lead": {"champion": [round(r["awf_v2_mae"], 3) for r in sc_c["TMIN"]], "challenger": [round(r["awf_v2_mae"], 3) for r in sc_n["TMIN"]]},
        "pop_brier_skill_by_lead": {"champion": [round(r["awf_v2_brier_skill_vs_climatology"], 3) for r in sc_c["PRECIP_OCCURRENCE"]],
                                    "challenger": [round(r["awf_v2_brier_skill_vs_climatology"], 3) for r in sc_n["PRECIP_OCCURRENCE"]]},
        "trials": trials,
        "how_to_approve": f"python -m awf.retune approve {FOLDER}/awf_v2_{w_end:%Y-%m}.json",
    }
    path = Path(root) / FOLDER / f"awf_v2_{w_end:%Y-%m}.json"
    write_json(path, proposal)
    log(json.dumps({k: proposal[k] for k in ("comparison_window", "fresh", "recommend_approval", "objective_difference_ci95_week_resampled")}, default=str))
    return proposal, path


def approve(root, proposal_path):
    proposal = json.loads(Path(proposal_path).read_text(encoding="utf-8"))
    if not proposal["fresh"]:
        raise SystemExit("Refused: this proposal compared on months that were already seen.")
    _, manifest, digest = mos_eval.settings_from_manifest(root)
    if digest != proposal["champion_manifest_sha256_16"]:
        raise SystemExit("Refused: the champion manifest changed after this proposal was made.")
    new = dict(manifest)
    history = new.pop("history", [])
    history.append({k: manifest[k] for k in ("selected", "frozen_on")} | {"replaced_on": str(date.today()), "by_proposal": str(proposal_path)})
    keys = set(manifest["selected"])
    new["selected"] = {k: v for k, v in proposal["challenger"]["settings"].items() if k in keys}
    new["frozen_on"] = str(date.today())
    new["history"] = history
    new["approved_proposal"] = {"path": str(proposal_path), "comparison_window": proposal["comparison_window"],
                                "objective": [proposal["champion"]["objective"], proposal["challenger"]["objective"]]}
    write_json(Path(root) / mos_eval.MANIFEST, new)
    print(f"Approved. New settings frozen on {new['frozen_on']}. Commit config/awf_v2.json.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("propose")
    a = sub.add_parser("approve"); a.add_argument("proposal")
    args = parser.parse_args()
    if args.cmd == "propose":
        propose(ROOT)
    else:
        approve(ROOT, args.proposal)
    return 0


if __name__ == "__main__":
    sys.exit(main())
