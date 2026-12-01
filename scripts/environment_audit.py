"""Read host state without installing packages or accessing other environments."""

import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def command(args):
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=15)
        return {"command": args, "returncode": result.returncode,
                "stdout": result.stdout.strip(), "stderr": result.stderr.strip()}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"command": args, "error": str(exc)}


def memory():
    if os.name != "nt":
        return {"status": "not_queried_on_this_platform"}

    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in
            ("physical_total", "physical_available", "page_total", "page_available",
             "virtual_total", "virtual_available", "extended_available")]

    state = MemoryStatus()
    state.length = ctypes.sizeof(state)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
        return {"status": "unavailable"}
    return {"physical_total_bytes": state.physical_total,
            "physical_available_bytes": state.physical_available}


def main():
    disk = shutil.disk_usage(ROOT)
    report = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(), "processor": platform.processor(),
        "python": sys.version, "executable": sys.executable,
        "prefix": sys.prefix, "base_prefix": sys.base_prefix,
        "isolated_environment": sys.prefix != sys.base_prefix,
        "memory": memory(),
        "workspace_disk_bytes": dict(zip(("total", "used", "free"), disk)),
        "nvcc_path": shutil.which("nvcc"),
        "gpu": command(["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
                        "--format=csv,noheader"]),
        "nvidia_smi": command(["nvidia-smi", "--query"]),
        "project_packages": command([sys.executable, "-m", "pip", "list", "--format=json"]),
        "cuda_note": "Driver CUDA capability is not evidence of an installed CUDA toolkit or a usable ML framework."
    }
    target = ROOT / "evidence" / "environment.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in
                      ("isolated_environment", "python", "memory", "workspace_disk_bytes", "nvcc_path", "gpu")}, indent=2))


if __name__ == "__main__":
    main()
