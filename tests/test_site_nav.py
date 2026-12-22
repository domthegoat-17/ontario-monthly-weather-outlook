"""The three website pages share one header: same nav links, resolving to each other."""

import posixpath
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
PAGES = {  # template module -> where its page is written
    "dashboard": "outputs/daily/dashboard/index.html",
    "scoreboard_page": "outputs/daily/scoreboard/index.html",
    "weather_web": "outputs/graph/index.html",
}
LABELS = ["Forecast", "Scoreboard", "Weather web"]


class SiteNav(unittest.TestCase):
    def nav(self, module):
        text = (ROOT / "awf/site" / f"{module}.py").read_text(encoding="utf-8")
        m = re.search(r'<nav class="hnav"[^>]*>(.*?)</nav>', text, re.S)
        self.assertIsNotNone(m, module)
        return re.findall(r'<a href="([^"]+)"( aria-current="page")?>([^<]+)</a>', m.group(1))

    def test_every_page_links_to_every_page(self):
        for module, out in PAGES.items():
            links = self.nav(module)
            self.assertEqual([label for _, _, label in links], LABELS, module)
            norm = {posixpath.normpath(posixpath.join(posixpath.dirname(out), href)) for href, _, _ in links}
            self.assertEqual(norm, set(PAGES.values()), module)
            current = [label for _, cur, label in links if cur]
            self.assertEqual(len(current), 1, module)

    def test_header_layout_is_identical(self):
        rules = set()
        for module in PAGES:
            text = (ROOT / "awf/site" / f"{module}.py").read_text(encoding="utf-8")
            rules.add(re.search(r"^header\{.*$", text, re.M).group(0))
        self.assertEqual(len(rules), 1, rules)

    def test_weather_web_page_renders_offline(self):
        import json
        import tempfile
        from awf.site import weather_web
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "outputs/graph").mkdir(parents=True)
            graph = {"generated": "2026-12-08", "nodes": [
                {"id": "d", "type": "driver", "label": "Driver", "x": 0, "y": 0, "has_data": True},
                {"id": "e", "type": "event", "kind": "heat", "label": "Heat", "x": 0.5, "y": 0.2, "start": "2020-07-01",
                 "end": "2020-07-02", "days": 2, "cities": ["Toronto"], "tier": "core", "severity": 2, "data": {}}],
                "edges": [{"source": "d", "target": "e", "relation": "driver"}], "driver_stats": []}
            (Path(tmp) / "outputs/graph/weather_graph.json").write_text(json.dumps(graph), encoding="utf-8")
            html = weather_web.render(tmp).read_text(encoding="utf-8")
        self.assertIn('aria-current="page">Weather web</a>', html)
        self.assertNotRegex(html, r'<(script|link)[^>]+(src|href)="https?:')


if __name__ == "__main__":
    unittest.main()
