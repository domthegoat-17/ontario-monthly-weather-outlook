"""Synthetic transport fixtures only. These tests validate no weather forecast."""

import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from scripts import probe_sources


class Response:
    def __init__(self, body=b'{"synthetic_transport_fixture": true}', content_type="application/json"):
        self.body = body
        self.headers = {"Content-Type": content_type}
        self.url = "https://example.invalid/synthetic-test"

    def read(self, size):
        return self.body[:size]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root_patch = patch.object(probe_sources, "ROOT", self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)
        self.settings = {"timeout_seconds": 1, "max_attempts": 2, "max_sample_bytes": 128}
        self.entry = {"source_id": "synthetic_transport_test", "url": Response().url}

    def test_identical_responses_reuse_one_raw_object(self):
        with patch.object(probe_sources.urllib.request, "urlopen", return_value=Response()):
            first = probe_sources.retrieve(self.entry, self.settings)
            second = probe_sources.retrieve(self.entry, self.settings)
        self.assertEqual(first["sha256"], second["sha256"])
        files = list((self.root / "data" / "raw" / "phase1").iterdir())
        self.assertEqual(len(files), 1)
        self.assertEqual(json.loads(files[0].read_bytes()), {"synthetic_transport_fixture": True})
        self.assertEqual(first["status"], "retrieved_not_scientifically_validated")

    def test_oversize_response_is_not_saved(self):
        with patch.object(probe_sources.urllib.request, "urlopen", return_value=Response(b"x" * 129)):
            result = probe_sources.retrieve(self.entry, self.settings)
        self.assertEqual(result["status"], "failed")
        self.assertFalse((self.root / "data").exists())
        self.assertIn("byte cap", result["attempts"][0]["error"])

    def test_html_error_page_is_not_accepted_as_data(self):
        with patch.object(probe_sources.urllib.request, "urlopen", return_value=Response(b"<html>error</html>", "text/html")):
            result = probe_sources.retrieve(self.entry, self.settings)
        self.assertEqual(result["status"], "failed")
        self.assertFalse((self.root / "data").exists())

    def test_invalid_json_is_not_saved(self):
        with patch.object(probe_sources.urllib.request, "urlopen", return_value=Response(b"{")):
            result = probe_sources.retrieve(self.entry, self.settings)
        self.assertEqual(result["status"], "failed")
        self.assertFalse((self.root / "data").exists())

    def test_timeout_retries_are_bounded(self):
        with patch.object(probe_sources.urllib.request, "urlopen", side_effect=TimeoutError("synthetic timeout")) as opener, patch.object(probe_sources.time, "sleep"):
            result = probe_sources.retrieve(self.entry, self.settings)
        self.assertEqual(opener.call_count, 2)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(len(result["attempts"]), 2)

    def test_network_denial_is_not_retried(self):
        failure = urllib.error.URLError("[WinError 10013] synthetic socket denial")
        with patch.object(probe_sources.urllib.request, "urlopen", side_effect=failure) as opener:
            result = probe_sources.retrieve(self.entry, self.settings)
        self.assertEqual(opener.call_count, 1)
        self.assertEqual(result["status"], "failed")

    def test_permanent_http_failure_is_not_retried(self):
        failure = urllib.error.HTTPError(self.entry["url"], 403, "synthetic forbidden", {}, None)
        with patch.object(probe_sources.urllib.request, "urlopen", side_effect=failure) as opener:
            result = probe_sources.retrieve(self.entry, self.settings)
        self.assertEqual(opener.call_count, 1)
        self.assertEqual(result["status"], "failed")


if __name__ == "__main__":
    unittest.main()
