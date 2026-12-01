"""Single bounded request per remaining host after a permission change."""
import json
import socket
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

targets = [
    "https://dd.weather.gc.ca/today/model_cansips/100km/forecast/",
    "https://pypi.org/pypi/eccodes/json",
]
report = {"checked_at": datetime.now(timezone.utc).isoformat(),
          "hostname": socket.gethostname(), "results": []}
for url in targets:
    item = {"url": url}
    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            body = response.read(1048577)
            item.update(status=response.status, bytes_read=len(body),
                        content_type=response.headers.get("Content-Type"))
    except OSError as exc:
        item["error"] = str(exc)
    report["results"].append(item)
destination = Path(__file__).resolve().parents[1] / "evidence" / "access_recheck.json"
destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, indent=2))
