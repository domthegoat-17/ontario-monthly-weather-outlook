"""Windows Task Scheduler support for the daily AWF update.

Default is a dry run that prints exactly what would be registered and changes nothing.
Installing requires --install --yes (approved by the user on 2026-12-08).

The task runs daily at --time (local), for the current user, without administrator
rights. If the computer is off or asleep at that time, it runs as soon as it is next
available (StartWhenAvailable), so a missed morning is caught up. It runs on battery
too, is stopped if it takes longer than two hours, and runs windowless (pythonw,
scripts/run_daily_task.pyw), logging to logs/daily_task.log. It runs only while you are
logged in to Windows.

The issue date is the UTC date 10 hours earlier, so any local time after about 06:00
(EST) uses the newest 00 UTC model runs. The default 09:30 also follows the overnight
station reports.

    .venv\\Scripts\\python.exe scripts/schedule_daily.py              # dry run
    .venv\\Scripts\\python.exe scripts/schedule_daily.py --inspect    # show task if present
    .venv\\Scripts\\python.exe scripts/schedule_daily.py --install --yes
    .venv\\Scripts\\python.exe scripts/schedule_daily.py --remove --yes
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASK = "AWF Daily Adaptive Update"


def _ps(script):
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]


def install_script(time):
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", time):
        raise SystemExit("--time must be HH:MM")
    exe = str(ROOT / ".venv" / "Scripts" / "pythonw.exe").replace("'", "''")
    launcher = str(ROOT / "scripts" / "run_daily_task.pyw").replace("'", "''")
    workdir = str(ROOT).replace("'", "''")
    return (
        f"$a = New-ScheduledTaskAction -Execute '{exe}' -Argument '\"{launcher}\"' -WorkingDirectory '{workdir}'; "
        f"$t = New-ScheduledTaskTrigger -Daily -At '{time}'; "
        "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
        "-ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew; "
        f"Register-ScheduledTask -TaskName '{TASK}' -Action $a -Trigger $t -Settings $s "
        "-Description 'AWF: fetch observations and model forecasts, learn, forecast, verify, publish' -Force | "
        "Select-Object TaskName, State"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--time", default="09:30", help="Local time, HH:MM (default 09:30)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--inspect", action="store_true")
    group.add_argument("--install", action="store_true")
    group.add_argument("--remove", action="store_true")
    parser.add_argument("--yes", action="store_true", help="Confirm install or remove")
    args = parser.parse_args()
    if args.inspect:
        return subprocess.call(_ps(
            f"$t = Get-ScheduledTask -TaskName '{TASK}' -ErrorAction SilentlyContinue; "
            "if (-not $t) { 'Not installed'; exit 0 }; "
            "$i = $t | Get-ScheduledTaskInfo; "
            "[pscustomobject]@{Task=$t.TaskName; State=$t.State; At=$t.Triggers[0].StartBoundary; "
            "CatchUp=$t.Settings.StartWhenAvailable; LastRun=$i.LastRunTime; LastResult=$i.LastTaskResult; NextRun=$i.NextRunTime} | Format-List"))
    if args.remove:
        script = f"Unregister-ScheduledTask -TaskName '{TASK}' -Confirm:$false"
        if not args.yes:
            print("Dry run: would run", script)
            return 0
        return subprocess.call(_ps(script))
    script = install_script(args.time)
    if args.install and args.yes:
        return subprocess.call(_ps(script))
    print("Dry run (nothing registered). PowerShell that --install --yes would run:")
    print(script)
    return 0


if __name__ == "__main__":
    sys.exit(main())
