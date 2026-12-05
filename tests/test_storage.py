"""Synthetic transport and filesystem failure tests, never weather results."""

from io import BytesIO
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import urllib.error

from awf.storage import MAX_BYTES, RetrievalError, Store, _OfficialRedirect, run_lock, write_json


URL = "https://api.weather.gc.ca/synthetic-test"


class Response(BytesIO):
    def __init__(self, body=b'{"synthetic": true}', headers=None, url=URL):
        super().__init__(body)
        self.headers = headers or {"Content-Length": str(len(body))}
        self.url = url

    def geturl(self):
        return self.url

    def getcode(self):
        return 200


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = Store(self.root)
        self.opener = Mock()
        self.patch = patch("awf.storage.urllib.request.build_opener", return_value=self.opener)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_cache_reuse_is_identical_and_offline_never_fetches(self):
        self.opener.open.return_value = Response()
        first = self.store.fetch(URL)
        self.assertEqual(first, self.store.fetch(URL))
        self.assertEqual(first, self.store.fetch(URL, refresh=True, offline=True))
        self.assertEqual(self.opener.open.call_count, 1)
        self.assertEqual(self.opener.open.call_args.kwargs["timeout"], 20)

    def test_revisions_keep_both_original_payloads(self):
        self.opener.open.side_effect = [Response(b"synthetic-v1"), Response(b"synthetic-v2")]
        first, source1 = self.store.fetch(URL)
        second, source2 = self.store.fetch(URL, refresh=True)
        self.assertNotEqual(source1["path"], source2["path"])
        self.assertEqual((self.root / source1["path"]).read_bytes(), first)
        self.assertEqual((self.root / source2["path"]).read_bytes(), second)
        manifest = json.loads(self.store.manifest_path.read_text())
        self.assertEqual(len(manifest["revisions"][URL]), 2)

    def test_identical_refresh_retains_provenance_and_logs_check_separately(self):
        self.opener.open.side_effect = [Response(), Response()]
        first = self.store.fetch(URL)
        second = self.store.fetch(URL, refresh=True)
        self.assertEqual(first, second)
        manifest = json.loads(self.store.manifest_path.read_text())
        self.assertEqual(len(manifest["revisions"][URL]), 1)
        checks = list((self.root / "logs/refresh_checks").glob("*.json"))
        self.assertEqual(len(checks), 1)
        self.assertEqual(json.loads(checks[0].read_text())["sha256"], first[1]["sha256"])

    def test_failed_refresh_preserves_manifest_and_last_valid_data(self):
        self.opener.open.return_value = Response()
        original = self.store.fetch(URL)
        manifest = self.store.manifest_path.read_bytes()
        self.opener.open.side_effect = TimeoutError("synthetic outage")
        with self.assertRaises(RetrievalError):
            self.store.fetch(URL, refresh=True)
        self.assertEqual(self.opener.open.call_count, 3)
        self.assertEqual(self.store.manifest_path.read_bytes(), manifest)
        self.assertEqual(self.store.fetch(URL, offline=True), original)

    def test_observation_response_clock_does_not_change_logical_provenance(self):
        url = "https://api.weather.gc.ca/collections/climate-daily/items?test-only"
        page = {"type": "FeatureCollection", "features": [], "timeStamp": "first"}
        self.opener.open.side_effect = [Response(json.dumps(page).encode(), url=url),
            Response(json.dumps(dict(page, timeStamp="second")).encode(), url=url),
            Response(json.dumps(dict(page, numberMatched=1)).encode(), url=url)]
        first = self.store.fetch(url)
        second = self.store.fetch(url, refresh=True)
        self.assertNotEqual(first[1]["sha256"], second[1]["sha256"])
        self.assertEqual(self.store.stable_observation_source(*second), first)
        changed = self.store.fetch(url, refresh=True)
        self.assertEqual(self.store.stable_observation_source(*changed), changed)
        self.assertEqual(len(self.store._manifest()["revisions"][url]), 3)

    def test_corrupt_cache_is_rejected_without_replacement(self):
        self.opener.open.return_value = Response()
        _, source = self.store.fetch(URL)
        path = self.root / source["path"]
        path.write_bytes(b"corrupt")
        with self.assertRaises(RetrievalError):
            self.store.fetch(URL, refresh=True)
        self.assertEqual(self.opener.open.call_count, 1)
        self.assertEqual(path.read_bytes(), b"corrupt")

    def test_limits_and_truncated_response_are_rejected(self):
        for response in [Response(headers={"Content-Length": str(MAX_BYTES + 1)}),
                         Response(b"x" * (MAX_BYTES + 1), headers={"Content-Type": "application/octet-stream"}),
                         Response(b"short", headers={"Content-Length": "10"})]:
            with self.subTest(headers=response.headers):
                self.opener.open.return_value = response
                with self.assertRaises(RetrievalError):
                    self.store.fetch(URL)
                self.assertFalse(self.store.manifest_path.exists())

    def test_permanent_failure_has_no_retry(self):
        for error in [urllib.error.HTTPError(URL, 404, "synthetic", {}, None),
                      urllib.error.URLError(PermissionError("synthetic denial"))]:
            with self.subTest(error=type(error).__name__):
                self.opener.open.reset_mock()
                self.opener.open.side_effect = error
                with self.assertRaises(RetrievalError):
                    self.store.fetch(URL)
                self.assertEqual(self.opener.open.call_count, 1)

    def test_transient_http_is_retried_once(self):
        self.opener.open.side_effect = [urllib.error.HTTPError(URL, 503, "synthetic", {}, None), Response()]
        body, _ = self.store.fetch(URL)
        self.assertIn(b"synthetic", body)
        self.assertEqual(self.opener.open.call_count, 2)

    def test_rejected_hosts_and_redirects_never_contact_destination(self):
        for url in ["http://api.weather.gc.ca/test", "https://example.invalid/test",
                    "https://api.weather.gc.ca:wrong/test", "https://user@api.weather.gc.ca/test"]:
            with self.assertRaises(RetrievalError):
                self.store.fetch(url)
        self.opener.open.assert_not_called()
        with self.assertRaises(RetrievalError):
            _OfficialRedirect().redirect_request(None, None, 302, "synthetic", {}, "https://example.invalid/test")

    def test_offline_missing_cache_is_explicit(self):
        with self.assertRaises(RetrievalError):
            self.store.fetch(URL, offline=True)
        self.opener.open.assert_not_called()

    def test_audit_import_verifies_and_retains_original_retrieval_time(self):
        body = b'{"synthetic_audit": true}'
        path = self.root / "data/raw/audit/original"
        path.parent.mkdir(parents=True)
        path.write_bytes(body)
        source = {"url": URL, "retrieved_at_utc": "2020-01-01T00:00:00+00:00", "http_status": 200,
                  "headers": {}, "path": "data/raw/audit/original", "bytes": len(body),
                  "sha256": hashlib.sha256(body).hexdigest()}
        write_json(path.parent / "manifest.json", {URL: source})
        imported, provenance = self.store.import_audit(URL)
        self.assertEqual(imported, body)
        self.assertEqual(provenance["retrieved_at_utc"], source["retrieved_at_utc"])
        self.assertTrue(provenance["imported_from_audit"])
        self.opener.open.assert_not_called()
        path.write_bytes(b"corrupt")
        with self.assertRaises(RetrievalError):
            self.store.import_audit(URL)

    def test_json_idempotence_and_lock_cleanup_on_failure(self):
        path = self.root / "output.json"
        self.assertTrue(write_json(path, {"synthetic": True}))
        before = path.stat().st_mtime_ns
        self.assertFalse(write_json(path, {"synthetic": True}))
        self.assertEqual(path.stat().st_mtime_ns, before)
        lock = self.root / "run.lock"
        with self.assertRaisesRegex(RuntimeError, "synthetic failure"):
            with run_lock(lock):
                with self.assertRaises(RetrievalError):
                    with run_lock(lock):
                        self.fail("Overlapping run entered")
                self.assertTrue(lock.exists())
                raise RuntimeError("synthetic failure")
        self.assertFalse(lock.exists())


if __name__ == "__main__":
    unittest.main()
