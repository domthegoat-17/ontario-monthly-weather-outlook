"""Daily adaptive update: fetch, learn, forecast, archive, verify, publish.

Since schema 2.0.0 the published forecast is AWF v2: the adaptive correction layer
(mos.py) applied to the newest GEM, ECMWF and GFS runs, issued for today and the next
seven days. The statistical network model (adaptive.py) still runs; its forecasts are
published alongside, archived as before, and used for any day the model forecasts are
unavailable.

One complete command that exits. The model is replayed causally from the start of the
record on every run, so its state is fully determined by the archived observations and
the frozen settings in config/daily_model.json. A failed retrieval never replaces the
last published forecast.
"""

import argparse
import csv
import hashlib
import io
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from . import __version__, adaptive, daily_sources, drift, mos, mos_eval, nwp
from .daily_eval import settings_from_manifest, score
from .storage import run_lock, write_json, RetrievalError

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "daily-2.0.0"
MIN_TARGET_COVERAGE = 0.7
MIN_NETWORK_COVERAGE = 0.6
ANCHOR_SEARCH_DAYS = 10


def choose_anchor(data, stations):
    """Latest day on which enough targets and enough of the whole network reported."""
    roles = np.array([s["role"] == "target" for s in stations])
    tmax = np.isfinite(data.values[:, :, daily_sources.VARS.index("TMAX")])
    for row in range(len(data.dates()) - 1, max(-1, len(data.dates()) - 1 - ANCHOR_SEARCH_DAYS), -1):
        t_cov, n_cov = tmax[row, roles].mean(), tmax[row].mean()
        if t_cov >= MIN_TARGET_COVERAGE and n_cov >= MIN_NETWORK_COVERAGE:
            return row, float(t_cov), float(n_cov)
    raise ValueError(f"No day in the last {ANCHOR_SEARCH_DAYS} has enough reporting stations to issue a forecast")


def with_future_dates(data, horizons):
    """Extend the date axis past the last day with empty (NaN) rows.

    Target dates after the data end still need their own climatology for the
    conversion to degrees. The added rows hold no observations.
    """
    end = max(data.end, data.end + timedelta(days=horizons + 1))
    out = daily_sources.DailyData([{"id": s} for s in data.stations], data.start, end)
    n = data.values.shape[0]
    out.values[:n] = data.values
    out.preliminary[:n] = data.preliminary
    return out


def archive_forecast(root, issue, archive="forecast_archive", key="anchor_date"):
    folder = Path(root) / "data/daily" / archive
    # The content hash excludes the issue time, so rerunning on unchanged data
    # reuses the first archived issue instead of creating a duplicate.
    content = {k: v for k, v in issue.items() if k != "issued_at_utc"}
    body = json.dumps(content, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    digest = hashlib.sha256(body).hexdigest()[:16]
    path = folder / f"{issue[key]}_{digest}.json"
    if not path.exists():
        write_json(path, issue)
    return path.relative_to(root).as_posix()


def prospective(root, data, stations, archive="forecast_archive", key="anchor_date"):
    """Verify every archived forecast whose valid date is now observed.

    These are genuinely issued forecasts. For a given anchor and lead only the first
    archived issue counts, so a later rerun cannot replace a worse forecast.
    """
    folder = Path(root) / "data/daily" / archive
    if not folder.exists():
        return {"status": "no_archived_forecasts", "cases": 0}
    sid_index = {s: i for i, s in enumerate(data.stations)}
    seen, cases = set(), []
    files = sorted(folder.glob("*.json"), key=lambda p: (p.name.split("_")[0], json.loads(p.read_text(encoding="utf-8"))["issued_at_utc"]))
    for path in files:
        issue = json.loads(path.read_text(encoding="utf-8"))
        for point in issue["forecasts"]:
            for lead in point["leads"]:
                case_key = (issue[key], point["station_identifier"], lead["lead_days"])
                if case_key in seen:
                    continue
                seen.add(case_key)
                day = date.fromisoformat(lead["valid_date"])
                # Archived issues are immutable, so they may name a station since removed
                # from the network; there is nothing current to verify it against.
                if not data.start <= day <= data.end or point["station_identifier"] not in sid_index:
                    continue
                row, j = data.index(day), sid_index[point["station_identifier"]]
                if data.preliminary[row, j]:
                    continue
                obs = data.values[row, j]
                case = {key: issue[key], "station_identifier": point["station_identifier"],
                        "lead_days": lead["lead_days"], "valid_date": lead["valid_date"]}
                for var, k in (("tmax", 0), ("tmin", 1)):
                    if lead.get(f"{var}_c") is not None and np.isfinite(obs[k]):
                        case[f"{var}_error"] = lead[f"{var}_c"] - float(obs[k])
                        if lead.get(f"{var}_climatology_c") is not None:
                            case[f"{var}_climatology_error"] = lead[f"{var}_climatology_c"] - float(obs[k])
                if lead.get("pop") is not None and np.isfinite(obs[2]):
                    case["pop"] = lead["pop"]; case["pop_climatology"] = lead.get("pop_climatology")
                    case["precip_observed"] = bool(obs[2] >= adaptive.POP_THRESHOLD_MM)
                if len(case) > 4:
                    cases.append(case)
    summary = {"status": "accruing" if cases else "no_verifiable_cases_yet", "cases": len(cases),
               "label": "prospective operational: forecasts archived when issued and verified afterwards", "by_lead": []}
    for lead in sorted({c["lead_days"] for c in cases}):
        sel = [c for c in cases if c["lead_days"] == lead]
        item = {"lead_days": lead, "n": len(sel)}
        for var in ("tmax", "tmin"):
            e = [abs(c[f"{var}_error"]) for c in sel if f"{var}_error" in c and f"{var}_climatology_error" in c]
            ec = [abs(c[f"{var}_climatology_error"]) for c in sel if f"{var}_error" in c and f"{var}_climatology_error" in c]
            if e:
                item[f"{var}_mae"] = float(np.mean(e)); item[f"{var}_mae_climatology"] = float(np.mean(ec))
                item[f"{var}_n"] = len(e)
        summary["by_lead"].append(item)
    summary["recent_cases"] = cases[-200:]
    return summary


def _frozen_chance(pop, tmax, tmin, tmax_sd, tmin_sd):
    if None in (pop, tmax, tmin, tmax_sd, tmin_sd):
        return None
    mean_t, spread = (tmax + tmin) / 2, max(math.hypot(tmax_sd, tmin_sd) / 2, 0.1)
    return float(pop * 0.5 * (1 + math.erf((0.5 - mean_t) / (spread * math.sqrt(2)))))


def forecast_v2(root, prep, res, today, offline=False, progress=None, statistical=None):
    """AWF v2 forecasts for the issue date ``today`` (nwp.issue_date_for) and the next
    seven days, or (None, errors, info).

    The correction layer is replayed from its first issue day through today with the
    frozen settings, then applied to the newest model run. A station whose model
    response is not from today gets no v2 forecast (its inputs would be older than the
    tested lead mapping assumes); the statistical forecast is used for it instead.
    """
    settings, manifest, digest = mos_eval.settings_from_manifest(root)
    if not manifest.get("frozen"):
        return None, [{"source": "awf_v2", "error": "correction layer manifest is not frozen"}], None
    targets = [s for s in daily_sources.load_network(root)["stations"] if s["role"] == "target"]
    payloads, errors = nwp.fetch_live(root, targets, today=today, offline=offline, progress=progress)
    live_days, retrieved = {}, {}
    for sid, payload in payloads.items():
        got = nwp.issue_date_for(datetime.fromisoformat(payload["retrieved_utc"].replace("Z", "+00:00")))
        if got != today:
            errors.append({"station": sid, "source": "nwp", "error": f"newest model response belongs to issue date {got}, not {today}"})
            continue
        live_days[sid], retrieved[sid] = nwp.live_inputs(payload)
    if not live_days:
        return None, errors, None
    history = nwp.load_history(root, set(prep.targets), through=today)
    inp = mos.build_inputs(prep, history, res)
    issue = inp.dates.index(today)
    start = inp.dates.index(mos_eval.FIRST_ISSUE)
    out = mos.run(inp, settings, start, issue, live=mos.live_array(inp, issue, live_days))
    stat = {p["station_identifier"]: {l["valid_date"]: l for l in p["leads"]} for p in (statistical or [])}
    fin = lambda x: float(x) if x is not None and np.isfinite(x) else None
    forecasts, drivers = [], {}
    for j, sid in enumerate(inp.stations):
        leads = []
        for L in range(mos.LEADS):
            t = issue + L
            valid = str(inp.dates[t])
            st = stat.get(sid, {}).get(valid)
            if sid not in live_days or out["n_models"][issue, L, j] == 0 or not np.isfinite(out["fc"][issue, L, j]).all():
                if st:
                    leads.append(dict(st, lead_days=L, source="statistical_fallback", tested_lead=False))
                continue
            tx, tn = out["fc"][issue, L, j]
            sx, sn = out["sd"][issue, L, j]
            cx, cn = out["clim"][issue, L, j]
            pop = fin(out["pop"][issue, L, j])
            entry = {"lead_days": L, "valid_date": valid, "source": "awf_v2",
                     "tmax_c": float(tx), "tmax_sd_c": float(sx), "tmin_c": float(tn), "tmin_sd_c": float(sn),
                     "tmax_climatology_c": fin(cx), "tmin_climatology_c": fin(cn),
                     "pop": pop, "pop_climatology": fin(out["pop_clim"][issue, L, j]),
                     "precip_expected_mm": fin(out["amount"][issue, L, j]),
                     "frozen_precip_chance_derived": _frozen_chance(pop, float(tx), float(tn), float(sx), float(sn)),
                     "models_used": int(out["n_models"][issue, L, j]),
                     "tested_lead": L <= 6}
            for m, model in enumerate(nwp.MODELS):
                entry[f"{model}_tmax_c"] = fin(out["raw_model"][issue, L, j, m, 0])
                entry[f"{model}_tmin_c"] = fin(out["raw_model"][issue, L, j, m, 1])
            if st:
                entry["statistical_tmax_c"], entry["statistical_tmin_c"], entry["statistical_pop"] = st.get("tmax_c"), st.get("tmin_c"), st.get("pop")
            leads.append(entry)
        forecasts.append({"station_identifier": sid, "leads": leads})
        if sid in live_days and 1 in out.get("terms", {}):
            terms = out["terms"][1][j, 0]
            drivers[sid] = {"lead_days": 1, "valid_date": str(inp.dates[issue + 1]), "variable": "TMAX",
                            "climatology_c": fin(out["clim"][issue, 1, j, 0]), "forecast_c": fin(out["fc"][issue, 1, j, 0]),
                            "terms": {name: float(v) for name, v in zip(out["term_names"], terms)},
                            "raw_models_c": {m: fin(out["raw_model"][issue, 1, j, k, 0]) for k, m in enumerate(nwp.MODELS)}}
    try:
        observed = [r for r in range(issue) if np.isfinite(inp.obs[r, :, 0]).any() and np.isfinite(inp.nwp[2, :, r]).any()]
        model_check = {"status": drift.status(inp, observed[-1]) if observed else [],
                       "note": "Compares each model's recent errors with the other two after removing its seasonal cycle. 'watch' = flagged today; 'likely_model_change' = flagged on 22 of the last 28 days. Consider an off-cycle `python -m awf.retune propose`."}
    except (ValueError, IndexError) as exc:
        model_check = {"status": [], "error": str(exc)[:200]}
    info = {"model_change_check": model_check, "issue_date": str(today), "manifest": mos_eval.MANIFEST, "manifest_sha256_16": digest,
            "settings": settings.as_dict(), "model_retrieved_utc": retrieved,
            "stations_with_model_inputs": len(live_days), "stations": len(inp.stations)}
    # The causal replay above also feeds the scoreboard's full record (awf/scoreboard.py).
    return forecasts, errors, {"info": info, "drivers": drivers, "replay": (inp, out)}


def flat_rows(result):
    rows = []
    for point in result["forecasts"]:
        for lead in point["leads"]:
            rows.append({"schema_version": SCHEMA, "run_id": result["run_id"], "anchor_date": result["anchor_date"],
                         "issue_date": result.get("issue_date"),
                         "station_identifier": point["station_identifier"], "station_label": point["label"],
                         "status": "experimental", **lead})
    return rows


def publish(root, result):
    stable = json.dumps({k: v for k, v in result.items() if k not in ("checked_at_utc",)},
                        sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    run_id = hashlib.sha256(stable).hexdigest()[:20]
    result = dict(result, run_id=run_id)
    folder = Path(root) / "outputs/daily" / run_id
    write_json(folder / "forecast.json", result)
    rows = flat_rows(result)
    stream = io.StringIO(newline="")
    fields = list(dict.fromkeys(k for r in rows for k in r))
    writer = csv.DictWriter(stream, fieldnames=fields, restval="")
    writer.writeheader(); writer.writerows(rows)
    (folder / "forecast.csv").write_bytes(stream.getvalue().encode("utf-8"))
    write_json(Path(root) / "outputs/daily/latest.json", {"schema_version": SCHEMA, "run_id": run_id,
               "json": f"outputs/daily/{run_id}/forecast.json", "csv": f"outputs/daily/{run_id}/forecast.csv",
               "anchor_date": result["anchor_date"]})
    return result


def update(root, offline=False, today=None, progress=None, render=True):
    root = Path(root)
    now = datetime.now(timezone.utc)
    config = daily_sources.load_network(root)
    stations = config["stations"]
    data, sources, errors, meta, log = daily_sources.collect(root, today=today, offline=offline, progress=progress)
    daily_sources.save(root, data, sources, errors, log)
    settings, manifest = settings_from_manifest(root)
    row, t_cov, n_cov = choose_anchor(data, stations)
    issue_date = today or nwp.issue_date_for(now)
    # The date axis must reach the v2 issue date + 7 even when observations end early.
    extra = max(settings.horizons, (issue_date - data.end).days + mos.LEADS)
    prep = adaptive.prepare(with_future_dates(data, extra), stations, settings)
    res = adaptive.run(prep, settings, end_row=row, keep_state=True)
    forecasts = adaptive.physical(prep, res, row)
    drivers = {"lead1_tmax": adaptive.attribution(prep, res, row, settings, lead=1, var=0),
               "lead2_tmax": adaptive.attribution(prep, res, row, settings, lead=2, var=0),
               "note": "Exact decomposition of the regression member's max temperature anomaly forecast into contributions from each network station's anomalies today and yesterday, in degC. The published forecast also blends analogs."}
    labels = {s["id"]: s for s in stations}
    backfill = None
    if not offline:
        # Cities added to the network get their model history over the first few runs.
        backfill = nwp.backfill_archive(root, [s for s in stations if s["role"] == "target"], today=issue_date, progress=progress)
    try:
        v2_forecasts, v2_errors, v2 = forecast_v2(root, prep, res, issue_date, offline=offline,
                                                  progress=progress, statistical=forecasts)
    except (OSError, ValueError, KeyError, IndexError) as exc:
        # The correction layer must never block the statistical forecast.
        v2_forecasts, v2_errors, v2 = None, [{"source": "awf_v2", "error": str(exc)[:300]}], None
    for point in forecasts + (v2_forecasts or []):
        s = labels[point["station_identifier"]]
        point.update(label=s["label"], station_name=s["name"], lat=s["lat"], lon=s["lon"], region=s.get("region"))
    anchor = prep.dates[row]
    trailing_start = anchor - timedelta(days=365)
    trailing = score(prep, res, trailing_start, anchor - timedelta(days=settings.horizons))
    upstream = []
    for j, s in enumerate(stations):
        k = data.stations.index(s["id"])
        z = prep.z_same[row, k]
        upstream.append({"id": s["id"], "label": s["label"], "role": s["role"], "region": s.get("region"), "lat": s["lat"], "lon": s["lon"],
                         "tmax_c": None if not np.isfinite(data.values[row, k, 0]) else float(data.values[row, k, 0]),
                         "tmax_anomaly_sd": None if not np.isfinite(z[0]) else round(float(z[0]), 2),
                         "precip_mm": None if not np.isfinite(data.values[row, k, 2]) else float(data.values[row, k, 2]),
                         "preliminary": bool(data.preliminary[row, k])})
    observed_recent = []
    for j, sid in enumerate(prep.targets):
        k = data.stations.index(sid)
        days = []
        for r in range(max(0, row - 13), row + 1):
            v = data.values[r, k]
            days.append({"date": str(prep.dates[r]), "tmax_c": None if not np.isfinite(v[0]) else float(v[0]),
                         "tmin_c": None if not np.isfinite(v[1]) else float(v[1]),
                         "precip_mm": None if not np.isfinite(v[2]) else float(v[2])})
        observed_recent.append({"station_identifier": sid, "days": days})
    latest_path = root / "outputs/daily/latest.json"
    previous = json.loads(latest_path.read_text(encoding="utf-8")) if latest_path.exists() else None
    if previous and previous["anchor_date"] > str(anchor):
        # Less data than the published forecast (for example a source outage): keep it.
        health = {"status": "stale", "checked_at": now.isoformat(), "run_id": previous["run_id"],
                  "anchor_date": previous["anchor_date"], "attempted_anchor": str(anchor),
                  "errors": errors[:50], "error_count": len(errors),
                  "message": "This run had an older anchor than the published forecast, which was kept unchanged."}
        write_json(root / "outputs/daily/health.json", health)
        return {"run_id": previous["run_id"], "anchor_date": previous["anchor_date"], "health": "stale",
                "errors": len(errors), "archived_issue": None, "preserved": True}
    order = daily_sources.city_order(config)
    shown = lambda points: sorted(points, key=lambda p: order.get(p["station_identifier"], len(order)))
    issue = {"schema_version": SCHEMA, "model_version": __version__, "anchor_date": str(anchor),
             "issued_at_utc": now.isoformat(), "settings": settings.as_dict(), "forecasts": forecasts}
    archived = archive_forecast(root, issue)
    pro = prospective(root, data, stations)
    archived_v2, pro_v2 = None, {"status": "no_archived_forecasts", "cases": 0}
    if v2_forecasts:
        issue_v2 = {"schema_version": SCHEMA, "model_version": __version__, "model": "awf_v2",
                    "issue_date": v2["info"]["issue_date"], "issued_at_utc": now.isoformat(),
                    "settings": v2["info"]["settings"], "forecasts": v2_forecasts}
        archived_v2 = archive_forecast(root, issue_v2, archive="forecast_archive_v2", key="issue_date")
    pro_v2 = prospective(root, data, stations, archive="forecast_archive_v2", key="issue_date")
    result = {
        "schema_version": SCHEMA, "model_version": __version__, "status": "experimental",
        "anchor_date": str(anchor), "checked_at_utc": now.isoformat(),
        "anchor_note": "Forecasts start the day after the latest day with enough reporting stations. Leads are counted from that anchor, not from the run time.",
        "coverage_at_anchor": {"targets": t_cov, "network": n_cov},
        "issue_date": v2["info"]["issue_date"] if v2_forecasts else None,
        "forecast_source": "awf_v2" if v2_forecasts else "statistical",
        "awf_v2": v2["info"] if v2_forecasts else None, "awf_v2_errors": v2_errors,
        "model_history_backfill": backfill,
        "settings": settings.as_dict(), "tuning_manifest": "config/daily_model.json",
        "forecasts": shown(v2_forecasts or forecasts), "forecasts_statistical": shown(forecasts),
        "observed_recent": observed_recent, "network_state": upstream, "regions": [r["name"] for r in config.get("regions", [])],
        "drivers": dict(drivers, awf_v2_lead1_tmax=v2["drivers"] if v2_forecasts else None),
        "trailing_365_day_walk_forward": trailing, "prospective_verification": {k: v for k, v in pro.items() if k != "recent_cases"},
        "prospective_verification_v2": {k: v for k, v in pro_v2.items() if k != "recent_cases"},
        "archived_issue": archived, "archived_issue_v2": archived_v2, "source_errors": errors, "source_log": log,
        "source_count": len(sources), "execution_mode": "offline_cached" if offline else "source_refresh",
        "labels": {
            "temperature": "AWF v2: adaptive correction of the newest GEM, ECMWF and GFS forecasts, learned daily from ECCC observations and tested on a frozen holdout (evidence/awf_v2_holdout_test.json); experimental. Entries with source statistical_fallback come from the station-network model alone.",
            "precipitation": "probability of at least 1.0 mm, corrected from the three models; expected amount is a corrected model mean and is experimental",
            "lead_days": "0 is the issue day itself; day 7 reuses day-6 test inputs and is not separately tested",
            "frozen_precip_chance_derived": "derived from forecast probability of precipitation and forecast mean temperature; not a snowfall amount and not verified",
            "preliminary": "US values from NWS daily climate reports are preliminary until GHCN-Daily publishes the quality-controlled value",
        },
        "attribution": ["Data Source: Environment and Climate Change Canada",
                        "Model forecasts: Open-Meteo (CC BY 4.0), from ECCC GEM, ECMWF IFS and NOAA GFS",
                        "NOAA National Centers for Environmental Information, GHCN-Daily",
                        "NOAA National Weather Service daily climate reports"],
    }
    published = publish(root, result)
    degraded = bool(errors) or not v2_forecasts or any(e.get("source") in ("nwp", "awf_v2") for e in v2_errors)
    health = {"status": "degraded" if degraded else ("cached" if offline else "ok"), "checked_at": now.isoformat(),
              "forecast_source": result["forecast_source"], "model_forecast_errors": v2_errors[:30],
              "advisories": [f"{e['model']} {e['variable']}: {e['level'].replace('_', ' ')} (relative bias shift {e['relative_bias_shift_c']:+.1f} degC)"
                             for e in ((v2 or {}).get("info", {}).get("model_change_check", {}).get("status", []) if v2_forecasts else [])
                             if e["level"] != "none"],
              "run_id": published["run_id"], "anchor_date": str(anchor), "errors": errors[:50],
              "error_count": len(errors)}
    write_json(root / "outputs/daily/health.json", health)
    try:
        # Score archived forecasts against new observations. Never blocks a forecast.
        from .scoreboard import build as build_scoreboard
        build_scoreboard(root, replay=(v2 or {}).get("replay"), rebuild_missing=True)
    except Exception as exc:  # noqa: BLE001
        print(f"Scoreboard not updated: {exc}", file=sys.stderr)
    if render:
        from .dashboard import render as render_dashboard
        render_dashboard(root)
        try:
            # Re-render the weather web page so it carries the site's current header and nav.
            # The graph itself is built by the research layer (weather_graph.py), not here.
            if (root / "outputs/graph/weather_graph.json").exists():
                from .graph_view import render as render_graph
                render_graph(root)
        except Exception as exc:  # noqa: BLE001
            print(f"Weather web page not updated: {exc}", file=sys.stderr)
    return {"run_id": published["run_id"], "anchor_date": str(anchor), "health": health["status"],
            "forecast_source": result["forecast_source"], "issue_date": result["issue_date"],
            "errors": len(errors), "model_forecast_errors": len(v2_errors), "archived_issue": archived,
            "archived_issue_v2": archived_v2}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Use archived responses only")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    try:
        with run_lock(ROOT / "data/daily_update.lock"):
            result = update(ROOT, offline=args.offline, progress=None if args.quiet else (lambda m: print(m, file=sys.stderr)))
        print(json.dumps(result, indent=2))
        return 0 if result["health"] in ("ok", "cached") else 2
    except (OSError, ValueError, KeyError, RetrievalError) as exc:
        print(f"Daily update failed without replacing published outputs: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
