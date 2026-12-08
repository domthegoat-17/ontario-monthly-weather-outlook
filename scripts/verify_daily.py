"""Operational checks for the daily adaptive track on the real archived data.

1. Two offline updates publish the same run ID and reuse one archived issue.
2. A simulated outage of every network source falls back to archived copies, records the
   errors, and does not change the published forecast content.
3. A run that can only reach an older anchor keeps the newer published forecast and
   reports stale health.
4. AWF v2: the published forecast comes from the correction layer when today's model
   forecasts are saved, survives a model-feed outage by reusing them, and falls back to
   the statistical model with degraded health when no model forecast is available.
Writes evidence/daily_pipeline_verification.json. Restores the original pointer at the end.
"""

import json
import shutil
import sys
from datetime import timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awf import daily, daily_sources, nwp  # noqa: E402
from awf.storage import RetrievalError, Store, write_json  # noqa: E402


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def main():
    backup = {p: (ROOT / p).read_bytes() for p in ("outputs/daily/latest.json", "outputs/daily/health.json") if (ROOT / p).exists()}
    archive_before = sorted(p.name for p in (ROOT / "data/daily/forecast_archive").glob("*.json"))
    results = {}
    try:
        # One live update first so today's model forecasts are saved; later runs reuse them.
        live = daily.update(ROOT, offline=False, render=False)
        a = daily.update(ROOT, offline=True, render=False)
        b = daily.update(ROOT, offline=True, render=False)
        results["awf_v2_live"] = {"forecast_source": live["forecast_source"], "issue_date": live["issue_date"],
                                  "offline_repeat_source": a["forecast_source"]}
        archive_after = sorted(p.name for p in (ROOT / "data/daily/forecast_archive").glob("*.json"))
        results["repeat_offline"] = {"run_ids": [a["run_id"], b["run_id"]], "identical": a["run_id"] == b["run_id"],
                                     "archive_unchanged_by_repeat": archive_after == sorted(set(archive_before) | {Path(a["archived_issue"]).name})}

        original_fetch = Store.fetch

        def failing_fetch(self, url, refresh=False, offline=False):
            if not offline:
                raise RetrievalError("Simulated outage for verification")
            return original_fetch(self, url, refresh=refresh, offline=offline)

        def failing_index(self, url):
            raise RetrievalError("Simulated outage for verification")

        def failing_urlopen(*args, **kwargs):
            raise OSError("Simulated model-feed outage for verification")

        with mock.patch.object(Store, "fetch", failing_fetch), mock.patch.object(Store, "fetch_index", failing_index),                 mock.patch.object(nwp.urllib.request, "urlopen", failing_urlopen):
            c = daily.update(ROOT, offline=False, render=False)
        health = read("outputs/daily/health.json")
        published = read(read("outputs/daily/latest.json")["json"])
        results["simulated_outage"] = {
            "health": health["status"], "error_count": health["error_count"],
            "all_block_errors_used_archived_copy": all(e.get("used_archived_copy") or e.get("source") == "nws_cli"
                                                       for e in published["source_errors"]),
            "anchor_preserved": c["anchor_date"] == a["anchor_date"],
            "forecast_content_unchanged": published["forecasts"] == read(f"outputs/daily/{a['run_id']}/forecast.json")["forecasts"],
        }

        with mock.patch.object(nwp, "fetch_live", lambda *a, **k: ({}, [{"source": "nwp", "error": "simulated: no model forecasts"}])):
            e = daily.update(ROOT, offline=True, render=False)
        results["no_model_forecasts"] = {"forecast_source": e["forecast_source"], "health": e["health"],
                                         "falls_back_to_statistical": e["forecast_source"] == "statistical" and e["health"] == "degraded"}

        original_collect = daily_sources.collect

        def truncated(*args, **kwargs):
            data, sources, errors, meta, log = original_collect(*args, **kwargs)
            cut = data.values.shape[0] - 4
            short = daily_sources.DailyData([{"id": s} for s in data.stations], data.start, data.end - timedelta(days=4))
            short.values, short.preliminary = data.values[:cut].copy(), data.preliminary[:cut].copy()
            return short, sources, errors, meta, log

        before = read("outputs/daily/latest.json")
        with mock.patch.object(daily_sources, "collect", truncated):
            d = daily.update(ROOT, offline=True, render=False)
        after = read("outputs/daily/latest.json")
        results["older_anchor"] = {"health": d["health"], "preserved": d.get("preserved", False),
                                   "pointer_unchanged": before == after,
                                   "stale_health_attempted_anchor": read("outputs/daily/health.json").get("attempted_anchor")}
    finally:
        for p, body in backup.items():
            (ROOT / p).write_bytes(body)
        # Re-save the full observation table, since the outage run re-saved it.
        daily.update(ROOT, offline=True, render=True)
    ok = (results["repeat_offline"]["identical"] and results["simulated_outage"]["anchor_preserved"]
          and results["simulated_outage"]["forecast_content_unchanged"] and results["older_anchor"]["preserved"]
          and results["older_anchor"]["pointer_unchanged"] and results["awf_v2_live"]["forecast_source"] == "awf_v2"
          and results["awf_v2_live"]["offline_repeat_source"] == "awf_v2"
          and results["no_model_forecasts"]["falls_back_to_statistical"])
    results["passed"] = bool(ok)
    write_json(ROOT / "evidence/daily_pipeline_verification.json", results)
    print(json.dumps(results, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
