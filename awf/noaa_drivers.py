"""Dated driver events from NOAA sources, for the weather web's seed drivers.

Each source is saved raw under data/raw/drivers (gitignored) with provenance, then parsed
into {driver id: {date: details}}. A driver is "primed" for an Ontario event when one of
its dates falls inside the driver's lag window before the event (weather_graph.primed).

- ssw: NOAA CSL Sudden Stratospheric Warming Compendium, major mid-winter warmings.
  The central date is the median across the reanalyses listed for each event.
- arctic_sea_ice_low: NOAA/NSIDC Sea Ice Index v4, September Arctic extent. A year counts
  when its extent is in the lowest 10% of all Septembers up to and including it; the
  date is 30 September of that year.
- volcanic: NOAA NCEI Significant Volcanic Eruptions database, VEI 5 or more (the
  database records VEI, not sulfur mass; VEI 5 is the usual stand-in for eruptions able
  to reach the stratosphere).
- typhoon_recurvature: NOAA IBTrACS v4r01, west Pacific. A storm that reached typhoon
  strength (64 kt) and later became extratropical north of 30N; the date is its first
  extratropical fix.
- gulf_moisture: IBTrACS, North Atlantic. A storm centre within 500 km of southern
  Ontario (44N, 79.5W); the date is the closest approach.
- wildfire_smoke: NOAA NESDIS Hazard Mapping System smoke polygons, "Heavy" density,
  covering a target city. Fetched for May to September from 2023 onward only (one file
  per day); earlier years have no smoke data here.

Atmospheric rivers and lake-effect setups need gridded reanalysis and stay without data.
"""

import csv
import io
import json
import math
import re
import html
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path

RAW = "data/raw/drivers"
UA = {"User-Agent": "awf-research-client"}
SOURCES = {
    "ssw": "https://csl.noaa.gov/groups/csl8/sswcompendium/majorevents.html",
    "sea_ice": "https://noaadata.apps.nsidc.org/NOAA/G02135/north/monthly/data/N_09_extent_v4.0.csv",
    "volcano": "https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/volcanoes?minYear=1990&minVei=5",
    "ibtracs_wp": "https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/ibtracs.WP.list.v04r01.csv",
    "ibtracs_na": "https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/ibtracs.NA.list.v04r01.csv",
}
HMS = "https://satepsanone.nesdis.noaa.gov/pub/FIRE/web/HMS/Smoke_Polygons/KML/{y}/{m:02d}/hms_smoke{y}{m:02d}{d:02d}.kml"
ONTARIO = (44.0, -79.5)
MONTHS = {m: i + 1 for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


def _get(url, timeout=300):
    for attempt in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(5)


def fetch(root, offline=False, smoke_years=range(2023, 2027), log=print):
    folder = Path(root) / RAW
    folder.mkdir(parents=True, exist_ok=True)
    for key, url in SOURCES.items():
        path = folder / f"{key}.raw"
        if path.exists() and (offline or key.startswith("ibtracs")):
            continue          # IBTrACS is large; refresh it by deleting the file
        if offline:
            continue
        body = _get(url)
        path.write_bytes(body)
        (folder / f"{key}.provenance.json").write_text(json.dumps({"url": url, "retrieved_utc": datetime.utcnow().isoformat() + "Z", "bytes": len(body)}))
        log(f"{key}: {len(body)} bytes")
    smoke = folder / "hms"
    smoke.mkdir(exist_ok=True)
    if offline:
        return
    today = date.today()
    for y in smoke_years:
        d = date(y, 5, 1)
        while d <= date(y, 9, 30) and d < today - timedelta(days=1):
            path = smoke / f"{d}.kml"
            if not path.exists():
                try:
                    path.write_bytes(_get(HMS.format(y=d.year, m=d.month, d=d.day), timeout=120))
                except OSError as exc:
                    (smoke / f"{d}.missing").write_text(str(exc)[:200])
                time.sleep(0.3)
            d += timedelta(days=1)
        log(f"smoke {y} done")


def _km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def parse_ssw(text):
    t = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<script.*?</script>|<style.*?</style>", "", text))))
    t = t[t.find("Event Name"):]
    out = {}
    # Each event: "JAN 1958 30-Jan-58 1-Feb-58 ... E W"
    for m in re.finditer(r"\b([A-Z]{3}) (\d{4})\b((?: (?:\d{1,2}-[A-Z][a-z]{2}-\d{2}|\*+))+)", t):
        year = int(m.group(2))
        days = []
        for d, mon, yy in re.findall(r"(\d{1,2})-([A-Z][a-z]{2})-(\d{2})", m.group(3)):
            y = 1900 + int(yy) if int(yy) >= 50 else 2000 + int(yy)
            days.append(date(y, MONTHS[mon], int(d)))
        if days:
            days.sort()
            centre = days[len(days) // 2]
            out[centre] = {"event": f"{m.group(1)} {year}", "reanalyses": len(days), "dates": [str(x) for x in days]}
    return out


def parse_sea_ice(text):
    rows = []
    for r in csv.reader(io.StringIO(text)):
        try:
            rows.append((int(r[0]), float(r[4])))
        except (ValueError, IndexError):
            continue
    out = {}
    for i, (y, ext) in enumerate(rows):
        hist = sorted(e for _, e in rows[:i + 1] if e > 0)
        if len(hist) >= 10 and ext <= hist[max(0, int(len(hist) * 0.1) - 1)]:
            out[date(y, 9, 30)] = {"september_extent_million_km2": ext, "rank_lowest": hist.index(ext) + 1, "of_years": len(hist)}
    return out


def parse_volcano(text):
    out = {}
    for item in json.loads(text).get("items", []):
        if (item.get("vei") or 0) >= 5 and item.get("year") and item.get("month"):
            d = date(item["year"], item["month"], item.get("day") or 1)
            out[d] = {"name": item.get("name"), "country": item.get("country"), "vei": item.get("vei")}
    return out


def parse_ibtracs(path, basin):
    storms = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        header = next(reader); next(reader)            # second line holds units
        col = {h: i for i, h in enumerate(header)}
        for r in reader:
            try:
                t = datetime.strptime(r[col["ISO_TIME"]], "%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue
            if t.year < 1999:
                continue
            try:
                lat, lon = float(r[col["LAT"]]), float(r[col["LON"]])
            except ValueError:
                continue
            wind = r[col["USA_WIND"]].strip() or r[col["WMO_WIND"]].strip()
            storms.setdefault(r[col["SID"]], {"name": r[col["NAME"]], "fixes": []})["fixes"].append(
                (t, lat, lon, float(wind) if wind else None, r[col["NATURE"]]))
    out = {}
    for sid, s in storms.items():
        fx = s["fixes"]
        if basin == "WP":
            peak = max((w for _, _, _, w, _ in fx if w is not None), default=0)
            et = [f for f in fx if f[4] == "ET" and f[1] >= 30]
            if peak >= 64 and et:
                t, lat, lon, _, _ = et[0]
                out[t.date()] = {"storm": s["name"], "id": sid, "peak_wind_kt": peak, "lat": lat, "lon": lon}
        else:
            near = min(fx, key=lambda f: _km((f[1], f[2]), ONTARIO))
            dist = _km((near[1], near[2]), ONTARIO)
            if dist <= 500:
                out[near[0].date()] = {"storm": s["name"], "id": sid, "closest_km": round(dist), "nature": near[4]}
    return out


def _point_in(poly, lat, lon):
    inside, n = False, len(poly)
    for i in range(n):
        (y1, x1), (y2, x2) = poly[i], poly[(i + 1) % n]
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1 + 1e-12) + x1:
            inside = not inside
    return inside


def parse_smoke(folder, cities):
    """{date: {"heavy_cities": [...]}} for days with heavy smoke over at least one city."""
    out = {}
    ns = {"k": "http://www.opengis.net/kml/2.2"}
    for path in sorted(Path(folder).glob("*.kml")):
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        hit = set()
        for folder_el in root.iter("{http://www.opengis.net/kml/2.2}Folder"):
            name = (folder_el.findtext("k:name", default="", namespaces=ns) or "")
            if "heavy" not in name.lower():
                continue
            for coords in folder_el.iter("{http://www.opengis.net/kml/2.2}coordinates"):
                pts = []
                for tok in coords.text.split():
                    parts = tok.split(",")
                    if len(parts) >= 2:
                        pts.append((float(parts[1]), float(parts[0])))
                if len(pts) < 3:
                    continue
                for label, (lat, lon) in cities.items():
                    if label not in hit and _point_in(pts, lat, lon):
                        hit.add(label)
        if hit:
            out[date.fromisoformat(path.stem)] = {"heavy_cities": sorted(hit)}
    return out


def load(root, cities):
    folder = Path(root) / RAW
    rd = lambda k: (folder / f"{k}.raw").read_bytes().decode("utf-8", "replace")
    out = {
        "ssw": parse_ssw(rd("ssw")),
        "arctic_sea_ice_low": parse_sea_ice(rd("sea_ice")),
        "volcanic": parse_volcano(rd("volcano")),
        "typhoon_recurvature": parse_ibtracs(folder / "ibtracs_wp.raw", "WP"),
        "gulf_moisture": parse_ibtracs(folder / "ibtracs_na.raw", "NA"),
        "wildfire_smoke": parse_smoke(folder / "hms", cities),
    }
    smoke_days = sorted(p.stem for p in (folder / "hms").glob("*.kml"))
    coverage = {k: [str(min(v)), str(max(v))] if v else None for k, v in out.items()}
    # Smoke is only known where daily files exist; elsewhere it is unknown, not absent.
    coverage["wildfire_smoke_days_fetched"] = len(smoke_days)
    return out, coverage, set(date.fromisoformat(d) for d in smoke_days)
