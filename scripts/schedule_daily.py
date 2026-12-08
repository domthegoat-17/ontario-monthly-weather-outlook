"""Windows Task Scheduler support for the daily adaptive update.

Default is a dry run that prints the exact command and changes nothing. Installing
requires --install --yes and is a user decision; this project never installs it
automatically. The task runs only while this computer is on.

    .venv\\Scripts\\python.exe scripts/schedule_daily.py              # dry run
    .venv\\Scripts\\python.exe scripts/schedule_daily.py --inspect    # show task if present
    .venv\\Scripts\\python.exe scripts/schedule_daily.py --install --yes
    .venv\\Scripts\\python.exe scripts/schedule_daily.py --remove --yes
"""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASK = "AWF Daily Adaptive Update"


def command(time):
    # schtasks limits /TR to 261 characters, so the task runs a small wrapper script.
    action = f'"{ROOT / "scripts" / "run_daily_task.cmd"}"'
    if len(action) > 261:
        raise SystemExit("Task action path exceeds the 261-character schtasks limit")
    return ["schtasks", "/Create", "/TN", TASK, "/SC", "DAILY", "/ST", time, "/TR", action, "/F"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--time", default="09:30", help="Local time, HH:MM (default 09:30, after overnight reports)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--inspect", action="store_true")
    group.add_argument("--install", action="store_true")
    group.add_argument("--remove", action="store_true")
    parser.add_argument("--yes", action="store_true", help="Confirm install or remove")
    args = parser.parse_args()
    if args.inspect:
        return subprocess.call(["schtasks", "/Query", "/TN", TASK, "/V", "/FO", "LIST"])
    if args.remove:
        if not args.yes:
            print("Dry run: would run", " ".join(["schtasks", "/Delete", "/TN", f'"{TASK}"', "/F"]))
            return 0
        return subprocess.call(["schtasks", "/Delete", "/TN", TASK, "/F"])
    cmd = command(args.time)
    if args.install and args.yes:
        return subprocess.call(cmd)
    print("Dry run (nothing registered). Command that --install --yes would run:")
    print(subprocess.list2cmdline(cmd))
    return 0


if __name__ == "__main__":
    sys.exit(main())
