"""Copy GHCN-Daily station names and coordinates from source responses into the network config.

Reads data/daily/ghcnd_meta.json, written during collection from the station columns of
NCEI responses, so committed coordinates come from the source rather than from memory.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    meta = json.loads((ROOT / "data/daily/ghcnd_meta.json").read_text(encoding="utf-8"))
    path = ROOT / "config/daily_network.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    missing = []
    for s in config["stations"]:
        if s["source"] != "ghcnd":
            continue
        m = meta.get(s["id"])
        if not m:
            missing.append(s["id"]); continue
        s.update(name=m["name"], lat=round(m["lat"], 3), lon=round(m["lon"], 3))
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    print("filled", sum(1 for s in config["stations"] if s["source"] == "ghcnd") - len(missing), "missing", missing)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
