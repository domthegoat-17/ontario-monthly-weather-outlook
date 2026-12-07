"""Expand the CanSIPS inventory to every initialization month and fetch approved operational files.

User-approved 2026-12-07: directory listings for all hindcast (1990-2020) and
operational forecast months, plus lead-0 temperature and precipitation GRIB files
for operational initializations 2024-07 to 2026-11 (CanSIPS 3.x era). Every
response goes through the verified, content-addressed operational archive. No
hindcast GRIB is downloaded. Listings are availability evidence, not proof that
every file decodes.
"""
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awf.pipeline import Links  # noqa: E402
from awf.storage import RetrievalError, Store, write_json  # noqa: E402

BASE = "https://dd.weather.gc.ca/today/model_cansips/100km/"
PATTERN = re.compile(r"^(\d{4})(\d{2})_MSC_CanSIPS(-Hindcast)?_(.+)_LatLon1\.0_P(\d{2})M\.grib2$")
VARIABLES = {"AirTemp_AGL-2m": "temperature", "PrecipRate_Sfc": "precipitation"}
OPERATIONAL_FIRST, OPERATIONAL_LAST = (2024, 7), (2026, 11)


def month_dirs():
    directories = json.loads((ROOT / "evidence/cansips_directories.json").read_text(encoding="utf-8"))
    for kind in ("hindcast", "forecast"):
        for months in directories[kind].values():
            for url in months:
                match = re.search(r"/(\d{4})/(\d{2})/$", url)
                yield kind, int(match.group(1)), int(match.group(2)), url


def listing(store, url):
    body, source = store.fetch(url)
    parser = Links()
    parser.feed(body.decode("utf-8"))
    names = sorted({href.rsplit("/", 1)[-1] for href in parser.links if href.endswith(".grib2")})
    return names, source


def main():
    store = Store(ROOT)
    rows, failures, files = [], [], {}
    for kind, year, month, url in month_dirs():
        try:
            names, source = listing(store, url)
        except RetrievalError as error:
            failures.append({"url": url, "error": str(error)})
            continue
        leads = defaultdict(set)
        for name in names:
            match = PATTERN.match(name)
            if not match or (int(match.group(1)), int(match.group(2))) != (year, month):
                continue
            if bool(match.group(3)) != (kind == "hindcast"):
                raise ValueError(f"Listing kind mismatch for {name}")
            leads[match.group(4)].add(int(match.group(5)))
            files[(kind, year, month, match.group(4), int(match.group(5)))] = url + name
        for variable in sorted(leads):
            rows.append({"kind": kind, "initialization_year": year, "initialization_month": month,
                         "variable": variable, "single_month_leads": ",".join(map(str, sorted(leads[variable]))),
                         "all_12_leads": sorted(leads[variable]) == list(range(12)),
                         "listing_sha256": source["sha256"], "evidence": "directory_listing_files_not_downloaded"})
    rows.sort(key=lambda r: (r["kind"], r["initialization_year"], r["initialization_month"], r["variable"]))
    with (ROOT / "evidence/cansips_inventory_all_months.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    downloads = []
    for (kind, year, month, variable, lead), url in sorted(files.items()):
        if (kind != "forecast" or lead != 0 or variable not in VARIABLES
                or not OPERATIONAL_FIRST <= (year, month) <= OPERATIONAL_LAST):
            continue
        try:
            _, source = store.fetch(url)
            downloads.append({"url": url, "initialization": f"{year:04}-{month:02}", "variable": VARIABLES[variable],
                              "sha256": source["sha256"], "bytes": source["bytes"], "path": source["path"],
                              "retrieved_at_utc": source["retrieved_at_utc"],
                              "last_modified_header": source["headers"].get("Last-Modified")})
        except RetrievalError as error:
            failures.append({"url": url, "error": str(error)})

    summary = defaultdict(lambda: defaultdict(set))
    for row in rows:
        if row["variable"] in VARIABLES:
            key = "all_12_leads" if row["all_12_leads"] else "incomplete_leads"
            summary[row["kind"]][key].add(f'{row["initialization_year"]:04}-{row["initialization_month"]:02}:{VARIABLES[row["variable"]]}')
    report = {
        "approval": "User-approved 2026-12-07: listings plus operational lead-0 temperature and precipitation for 2024-07..2026-11",
        "inventory_csv": "evidence/cansips_inventory_all_months.csv",
        "month_directories_listed": len({(r["kind"], r["initialization_year"], r["initialization_month"]) for r in rows}),
        "temperature_precipitation_listing_counts": {kind: {k: len(v) for k, v in block.items()} for kind, block in summary.items()},
        "incomplete_temperature_precipitation_listings": {kind: sorted(block.get("incomplete_leads", ())) for kind, block in summary.items()},
        "operational_downloads": downloads,
        "operational_download_count": len(downloads),
        "failures": failures,
        "version_note": "CanSIPS 3.0.0 was implemented 2024-06-11 per the official changelog; 3.1.0 on 2026-04-14 was an "
                        "infrastructure migration. Initializations before 2024-07 are a different model version and were "
                        "listed but not downloaded. Last-Modified headers are file metadata, not publication proof.",
    }
    write_json(ROOT / "evidence/cansips_inventory_expansion.json", report)
    print(json.dumps({k: v for k, v in report.items() if k != "operational_downloads"}, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
