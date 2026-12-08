"""Windowless launcher for the scheduled daily update (run with pythonw.exe).

pythonw has no console, so nothing appears on screen and there is no window to close
by accident. Output is appended to logs/daily_task.log with a start line per run.
"""

import sys
import traceback
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
(ROOT / "logs").mkdir(exist_ok=True)

with open(ROOT / "logs" / "daily_task.log", "a", encoding="utf-8") as log:
    sys.stdout = sys.stderr = log
    print(f"=== scheduled run {datetime.now().isoformat(timespec='seconds')} ===", flush=True)
    code = 1
    try:
        from awf import daily
        sys.argv = ["awf.daily", "--quiet"]
        code = daily.main()
    except Exception:
        traceback.print_exc()
    print(f"=== exit {code} ===", flush=True)
sys.exit(code)
