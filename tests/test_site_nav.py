"""The website pages are one family: same header, links that resolve, readable colours, nothing fetched."""

import json
import posixpath
import re
import tempfile
import unittest
from pathlib import Path

from awf.site import common, dashboard, farm_page, scoreboard_page, weather_web

LABELS = ["Forecast", "Farm", "Scoreboard", "Weather web"]
DAY = {"lead_days": 1, "valid_date": "2026-12-20", "source": "awf_v2", "tmax_c": 1.0, "tmin_c": -3.0, "tmax_sd_c": 1.0, "tmin_sd_c": 1.0, "pop": 0.4}
FORECAST = {"anchor_date": "2026-12-18", "checked_at_utc": "2026-12-19T18:40:22+00:00",
            "forecasts": [{"label": "Toronto", "station_identifier": "1", "leads": [DAY]}],
            "observed_recent": [], "network_state": [], "source_log": ["not shown on the page"]}
GRAPH = {"generated": "2026-12-08", "nodes": [
    {"id": "d", "type": "driver", "label": "Driver", "x": 0, "y": 0, "has_data": True},
    {"id": "e", "type": "event", "kind": "heat", "label": "Heat", "x": 0.5, "y": 0.2, "start": "2020-07-01",
     "end": "2020-07-02", "days": 2, "cities": ["Toronto"], "tier": "core", "severity": 2,
     "data": {"Toronto": {"tmax_c": [30.0, 35.0], "tmax_anomaly_sd": [1.0, 2.5], "precip_mm": [0.0, None], "model_error_c": [None, None]}}}],
    "edges": [{"source": "d", "target": "e", "relation": "driver", "lag_days": 3}], "driver_stats": []}


def render_all(root, board=None):
    """Every page from small made-up data, keyed by its address."""
    root = Path(root)
    for folder in ("outputs/daily/run", "outputs/graph"):
        (root / folder).mkdir(parents=True)
    (root / "outputs/daily/latest.json").write_text(json.dumps({"json": "outputs/daily/run/f.json", "csv": "outputs/daily/run/f.csv"}))
    (root / "outputs/daily/run/f.json").write_text(json.dumps(FORECAST))
    (root / "outputs/graph/weather_graph.json").write_text(json.dumps(GRAPH))
    paths = (dashboard.render(root), farm_page.render(root), scoreboard_page.render_page(root, board or {}), weather_web.render(root))
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in paths}


def payload(html):
    return json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1))


class SiteNav(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            cls.pages = render_all(tmp)

    def test_page_addresses(self):
        self.assertEqual(set(self.pages), {"outputs/daily/dashboard/index.html", "outputs/daily/farm/index.html", "outputs/daily/scoreboard/index.html", "outputs/graph/index.html"})

    def test_every_page_links_to_every_page(self):
        for out, html in self.pages.items():
            nav = re.search(r'<nav class="hnav"[^>]*>(.*?)</nav>', html, re.S).group(1)
            links = re.findall(r'<a href="([^"]+)"( aria-current="page")?>([^<]+)</a>', nav)
            self.assertEqual([label for _, _, label in links], LABELS, out)
            resolved = [posixpath.normpath(posixpath.join(posixpath.dirname(out), href)) for href, _, _ in links]
            self.assertEqual(set(resolved), set(self.pages), out)
            self.assertEqual([r for r, (_, cur, _) in zip(resolved, links) if cur], [out])

    def test_header_and_colours_are_identical(self):
        def shared(html):
            head = re.sub(r' href="[^"]*"| aria-current="page"', "", re.search(r"<header.*?</header>", html, re.S).group(0))
            return head, common.CSS in html, common.JS in html
        self.assertEqual({shared(h) for h in self.pages.values()}, {shared(next(iter(self.pages.values())))})
        self.assertTrue(all(shared(h)[1:] == (True, True) for h in self.pages.values()))

    def test_pages_are_self_contained_and_well_formed(self):
        for out, html in self.pages.items():
            self.assertNotRegex(html, r'<(script|link|img|iframe)[^>]+(src|href)=', out)
            self.assertNotRegex(html, r"@import|url\(|fetch\(|XMLHttpRequest", out)
            self.assertNotIn("\u2014", html, out)
            self.assertIn('<html lang="en">', html, out)
            self.assertEqual(len(re.findall(r"<h1[ >]", html)), 1, out)
            self.assertEqual(len(re.findall(r'<main id="main"', html)), 1, out)

    def test_forecast_page_carries_the_published_values_unchanged(self):
        data = payload(self.pages["outputs/daily/dashboard/index.html"])
        self.assertEqual(data["forecast"]["forecasts"], FORECAST["forecasts"])
        self.assertNotIn("source_log", data["forecast"])
        self.assertEqual(data["accuracy"], {})     # nothing is invented when no results exist

    def test_weather_web_keeps_the_most_unusual_day(self):
        data = payload(self.pages["outputs/graph/index.html"])
        self.assertEqual(data["nodes"][1]["peak"]["Toronto"], [35.0, 2.5, None, None])
        self.assertEqual(data["edges"], [[0, 1, 0, 3]])


class Colours(unittest.TestCase):
    @staticmethod
    def contrast(a, b):
        def lum(h):
            c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            c = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
            return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    def test_contrast_in_both_themes(self):
        text = [("ink", "bg"), ("ink", "surface"), ("ink", "land"), ("ink", "water"), ("ink", "wash"), ("sub", "bg"), ("sub", "surface"),
                ("accent", "bg"), ("accent", "surface"), ("on-accent", "accent"), ("warn-ink", "warn-bg")]
        shapes = [("edge", "bg"), ("edge", "surface"), ("accent", "land"), ("warn-edge", "warn-bg"), ("accent", "line")]
        for name, theme in (("light", common.LIGHT), ("dark", common.DARK)):
            c = dict(re.findall(r"--([\w-]+):(#[0-9A-F]{6})", theme))
            for pairs, least in ((text, 4.5), (shapes, 3)):
                for a, b in pairs:
                    self.assertGreaterEqual(self.contrast(c[a], c[b]), least, f"{name}: {a} on {b}")


if __name__ == "__main__":
    unittest.main()
