"""Tests for stale-lock recovery in run_lock."""

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from awf.sources.storage import RetrievalError, _process_alive, run_lock


class RunLock(unittest.TestCase):
    def write(self, path, pid, age_hours=0):
        started = datetime.now(timezone.utc) - timedelta(hours=age_hours)
        path.write_text(json.dumps({"pid": pid, "started_at_utc": started.isoformat()}), encoding="utf-8")

    def test_live_lock_blocks_a_second_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "x.lock"
            self.write(lock, os.getpid())
            with self.assertRaises(RetrievalError):
                with run_lock(lock):
                    pass

    def test_lock_of_a_dead_process_is_reclaimed(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "x.lock"
            self.write(lock, 4_000_000)                  # no such process
            with run_lock(lock):
                self.assertEqual(json.loads(lock.read_text())["pid"], os.getpid())
            self.assertFalse(lock.exists())

    def test_very_old_lock_is_reclaimed(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "x.lock"
            self.write(lock, os.getpid(), age_hours=7)
            with run_lock(lock):
                pass

    def test_liveness_check_does_not_harm_the_process(self):
        self.assertTrue(_process_alive(os.getpid()))
        self.assertTrue(_process_alive(os.getpid()))     # still alive: nothing was signalled


if __name__ == "__main__":
    unittest.main()
