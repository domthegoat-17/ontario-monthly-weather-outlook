"""Model-history backfill bookkeeping for cities added to the network (no network access)."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from awf import nwp


def station(sid):
    return {"id": sid, "label": sid, "lat": 50.0, "lon": -85.0}


class Backfill(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.folder = self.root / nwp.ARCHIVE_DIR
        self.folder.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, **extra):
        (self.folder / name).write_text(json.dumps({"station_identifier": name.split("_")[0], **extra}), encoding="utf-8")

    def test_new_city_gets_contiguous_chunks_from_first_issue(self):
        jobs = nwp.backfill_jobs(self.root, [station("NEW")], date(2026, 12, 13))
        self.assertEqual(jobs[0][1], nwp.BACKFILL_FIRST)
        for prev, nxt in zip(jobs, jobs[1:]):
            self.assertEqual(prev[2], nxt[1])
        self.assertEqual(jobs[-1][2], date(2026, 12, 3))

    def test_tuned_and_finished_cities_are_left_alone(self):
        self.write("OLD_gem_ecmwf_2024-02-01.json")
        self.write("LATE_all3_2024-02-01.json")   # earlier backfill without a recorded end
        jobs = nwp.backfill_jobs(self.root, [station("OLD"), station("LATE")], date(2026, 12, 13))
        self.assertEqual(jobs, [])

    def test_partial_backfill_keeps_its_end_and_never_grows(self):
        first = nwp.backfill_jobs(self.root, [station("NEW")], date(2026, 12, 13))
        for _, a, _, path, stop in first[:2]:
            self.write(path.name, backfill_end=str(stop))
        later = nwp.backfill_jobs(self.root, [station("NEW")], date(2027, 6, 1))
        self.assertEqual([j[1] for j in later], [j[1] for j in first[2:]])
        for _, a, _, path, stop in later:
            self.write(path.name, backfill_end=str(stop))
        self.assertEqual(nwp.backfill_jobs(self.root, [station("NEW")], date(2027, 6, 1)), [])


if __name__ == "__main__":
    unittest.main()
