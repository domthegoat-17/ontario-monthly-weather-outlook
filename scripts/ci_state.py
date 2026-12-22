"""Carry AWF's working data between cloud runs and build the public site.

The daily cloud run (.github/workflows/daily.yml) starts from a clean checkout, so the
archives it learns from and verifies against live in one compressed bundle, stored as an
asset of the "awf-state" GitHub release. Raw data stays out of Git.

    python scripts/ci_state.py pack awf-state.tar.gz     bundle the working data
    python scripts/ci_state.py unpack awf-state.tar.gz   restore it into this checkout
    python scripts/ci_state.py site _site                copy the pages to publish

What the bundle holds: the daily station archive (data/raw/daily), model forecast history
and live responses (data/raw/nwp_comparison, data/raw/nwp_live), observations and the
immutable forecast archives used by the scoreboard (data/daily), the published outputs,
and the newest forecast runs. Older run folders are dropped; every issued forecast stays
in data/daily/forecast_archive*.
"""

import argparse
import json
import shutil
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

STATE_DIRS = ["data/raw/daily", "data/raw/nwp_comparison", "data/raw/nwp_live", "data/daily",
              "outputs/daily/dashboard", "outputs/daily/farm", "outputs/daily/scoreboard"]
STATE_FILES = ["outputs/daily/latest.json", "outputs/daily/hourly.json", "outputs/daily/health.json", "outputs/graph/index.html",
               "outputs/graph/weather_graph.json"]
KEEP_RUNS = 14


def run_folders(root):
    """Newest forecast run folders, always including the one latest.json points at."""
    base = root / "outputs/daily"
    runs = [p for p in base.iterdir() if p.is_dir() and (p / "forecast.json").exists()] if base.exists() else []
    runs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    keep = runs[:KEEP_RUNS]
    latest = base / "latest.json"
    if latest.exists():
        current = root / Path(json.loads(latest.read_text(encoding="utf-8"))["json"]).parent
        if current.exists() and current not in keep:
            keep.append(current)
    return keep


def pack(path):
    members = [ROOT / d for d in STATE_DIRS] + [ROOT / f for f in STATE_FILES] + run_folders(ROOT)
    missing = [str(m.relative_to(ROOT)) for m in members if not m.exists()]
    with tarfile.open(path, "w:gz", compresslevel=6) as tar:
        for m in members:
            if m.exists():
                tar.add(m, arcname=m.relative_to(ROOT).as_posix())
    size = Path(path).stat().st_size
    print(json.dumps({"bundle": str(path), "megabytes": round(size / 1e6, 1), "missing": missing}, indent=2))


def unpack(path):
    with tarfile.open(path, "r:gz") as tar:
        tar.extractall(ROOT, filter="data")
    print(f"Restored working data from {path}")


def site(out):
    """Mirror the repository layout so the pages' relative links keep working."""
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    daily = ROOT / "outputs/daily"
    latest = json.loads((daily / "latest.json").read_text(encoding="utf-8"))
    copies = [daily / "dashboard", daily / "farm", daily / "hourly.json", daily / "scoreboard", daily / "latest.json", daily / "health.json",
              ROOT / Path(latest["json"]).parent, ROOT / "outputs/graph/index.html",
              ROOT / "evidence/awf_v2_holdout_test.json", ROOT / "evidence/daily_holdout_evaluation.json"]
    for src in copies:
        if not src.exists():
            print(f"Not published (missing): {src.relative_to(ROOT)}", file=sys.stderr)
            continue
        dst = out / src.relative_to(ROOT)
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    (out / "index.html").write_text(
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>AWF Ontario</title>'
        '<meta http-equiv="refresh" content="0; url=outputs/daily/dashboard/index.html"></head>'
        '<body><a href="outputs/daily/dashboard/index.html">Open the AWF Ontario forecast</a></body></html>\n',
        encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Site written to {out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["pack", "unpack", "site"])
    parser.add_argument("path")
    args = parser.parse_args()
    {"pack": pack, "unpack": unpack, "site": site}[args.command](args.path)


if __name__ == "__main__":
    main()
