# Access attempts, 2026-12-01

These observations describe this session's tools. An inaccessible URL does not establish that the provider is down, that a dataset is empty, or that hindcasts do not exist. No security controls were changed. No approval request was made or rejected by an automatic reviewer.

## Local access

| Mechanism | Exact target | Result |
| --- | --- | --- |
| Isolated Python urllib | https://api.weather.gc.ca/collections?f=json | WinError 10013, socket operation forbidden; URLError, exit 1 |
| Node fetch | https://api.weather.gc.ca/collections/climate-stations/items?f=json&limit=1 | fetch failed |
| Browser creation | https://api.weather.gc.ca/collections/climate-stations/items?f=html&limit=10&STN_NAME=TORONTO* | Browser access host unavailable; no page read |

The attempted `STN_NAME` search was not verified as a station queryable. Subsequent schema inspection showed `STATION_NAME` is the field. It is corrected in the audit and is not used by the probe utility. This unsuccessful browser URL supplies no evidence about the server query itself.

## Web data attempts and returned tool errors

| URL | Result |
| --- | --- |
| https://api.weather.gc.ca/collections/climate-stations/items?f=json&limit=1 | Not accessible via this tool |
| https://api.weather.gc.ca/collections/climate-daily/queryables?f=json | Unsupported content-type application/schema+json; HTML schema subsequently read |
| https://api.weather.gc.ca/collections/climate-stations/items?lang=en&STN_NAME=TORONTO*&limit=100 | Not accessible; unverified field at time of attempt, corrected after schema read |
| https://api.weather.gc.ca/collections/climate-stations/items?lang=en&PROV_STATE_TERR_CODE=ON | Not accessible |
| https://api.weather.gc.ca/collections/climate-daily/items?lang=en&STATION_NAME=TORONTO%20CITY&LOCAL_YEAR=2025&LOCAL_MONTH=12 | Not accessible; no data-count conclusion |
| https://api.weather.gc.ca/collections/climate-normals/items?lang=en&STATION_NAME=TORONTO%20CITY&MONTH=12 | Not accessible |
| https://api.weather.gc.ca/collections/climate-stations/items/101AE00?lang=en | Timeout |
| https://dd.weather.gc.ca/today/model_cansips/100km/hindcast | 403 Forbidden reported by web tool |
| https://dd.weather.gc.ca/today/model_cansips/100km/hindcast/ | 403 Forbidden reported by web tool (checked more than once) |
| https://dd.weather.gc.ca/today/model_cansips/100km/forecast/ | Timeout |
| https://dd.weather.gc.ca/today/model_cansips/100km/hindcast/1991/12/ | Not accessible; documented directory template, no inferred file names |
| https://dd.weather.gc.ca/today/model_cansips/100km/forecast/2026/12/ | Not accessible; no claim that this issue had already been released |
| https://open.canada.ca/data/en/dataset/0f4c5558-b51e-46e8-9e0c-b75545f217aa | 403 Forbidden reported by web tool |
| https://climate.weather.gc.ca/climate_normals/results_1991_2020_e.html?climate_id=6034075&dispBack=0&lstProvince=ON&searchType=stnProv&txtCentralLatMin=&txtCentralLatSec=&txtCentralLongMin=&txtCentralLongSec= | Kenora normal link, timeout |
| https://climate.weather.gc.ca/climate_normals/results_1991_2020_e.html?climate_id=6144473&dispBack=0&lstProvince=ON&searchType=stnProv&txtCentralLatMin=&txtCentralLatSec=&txtCentralLongMin=&txtCentralLongSec= | London normal link, timeout |
| https://climate.weather.gc.ca/climate_normals/results_1991_2020_e.html?climate_id=6106000&dispBack=0&lstProvince=ON&searchType=stnProv&txtCentralLatMin=&txtCentralLatSec=&txtCentralLongMin=&txtCentralLongSec= | Ottawa airport normal link, timeout |
| https://climate.weather.gc.ca/climate_normals/station_inventory_e.html?yr=1991 | Unsupported content-type text/csv |
| https://climate.weather.gc.ca/climate_normals/results_1991_2020_e.html?climate_id=6016525&dispBack=0&lstProvince=ON&searchMethod=contains&searchType=stnName&txtCentralLatMin=0&txtCentralLatSec=0&txtCentralLongMin=0&txtCentralLongSec=0&txtStationName=Kenora&wbdisable=true | Search-discovered link, timeout; location not inferred from query text |
| https://climate.weather.gc.ca/climate_normals/results_1991_2020_e.html?climate_id=6148120&dispBack=0&lstProvince=ON&searchMethod=contains&searchType=stnName&txtCentralLatMin=0&txtCentralLatSec=0&txtCentralLongMin=0&txtCentralLongSec=0&txtStationName=Kenora&wbdisable=true | Search-discovered link, timeout; location not inferred from query text |

The three distinct lines of evidence for inaccessible numerical sources were local network checks, documented endpoint checks through the web tool, and alternate official metadata/download routes. Source exploration stopped without guessing files. The accessible source links in DATA_SOURCE_AUDIT.md are the successful documentation/schema checks.

## Inspected real samples and limits

The two individual HTML records in `evidence/inspected_samples.json` were read through the web tool. Their selected fields are a transparent transcription, not byte-for-byte source archives. They illustrate null/flag semantics and element-specific completeness. They are not synthetic fixtures and are not Ontario forecast results.

An official Toronto Intl A almanac search result exposed climate identifier 6158731 and an example of trace precipitation and empty snow-depth cells. Only the search excerpt was available, so it is a metadata research lead, not a downloaded observation series. Its URL is:

https://climate.weather.gc.ca/climate_data/almanac_e.html?EndYear=2026&Line=0&Prov=ON&StartYear=1840&Year=2025&climate_id=6158731&day=1&dlyRange=2013-06-13%7C2026-06-29&hlyRange=2013-06-11%7C2026-06-29&mlyRange=%7C&month=7&optLimit=specDate&searchMethod=contains&searchType=stnName&selRowPerPage=25&time=LST&timeframe=4&txtStationName=toronto+int&urlExtension=_e.html

No annual missingness, contemporary snowfall availability, official monthly prediction, or hindcast numerical record was established from these fragments.
