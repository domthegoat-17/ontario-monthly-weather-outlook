# Current audit update, 2026-12-02

The historical blocked-access report below is superseded by [station coverage](STATION_COVERAGE_AUDIT.md), [decoded CanSIPS evidence](CANSIPS_SAMPLE_AUDIT.md), and the current [STATUS](../STATUS.md). Approved network batches succeeded. 41 station identifiers and nine GRIB samples were retrieved. Documentation, retrieval and scientific validation remain separate.

Documentation follow-up on 2026-12-02: the [daily technical page](https://www.canada.ca/en/environment-climate-change/services/climate-change/canadian-centre-climate-services/display-download/technical-documentation-daily-data.html) was readable through the web tool. It describes hourly-derived automatic daily data from May 14, 2018, different observing-day conventions and historical inspection reports as the source for station-specific observation times. This verifies general documentation, not dated histories for the selected stations. The original HTTP response is still absent from the local retrieval manifest; earlier transport timeouts remain accurately recorded.

The [CanSIPS file documentation](https://eccc-msc.github.io/open-data/msc-data/nwp_cansips/readme_cansips-datamart_en/) explicitly identifies record-family order and probability units. See the updated CanSIPS audit for remaining sample-validation requirements. Source documentation does not by itself repair invalid encoded probability dates.

Current variable verdict: temperature and precipitation observations and numerical forecast/hindcast samples are obtainable. No proposed current point meets the 20-complete-December temperature reference threshold on its own. Historical identifiers must remain separately labelled until segment reconciliation is justified. Snowfall has variable-specific historical coverage but sparse recent availability; retain a climatological or unavailable output, with no precipitation-to-snow conversion. SWE is absent from the inspected schemas, not proven absent from all ECCC sources.

The [data attribution notice](../DATA_ATTRIBUTION.md) records the official licence checked on 2026-12-02. The sections below preserve the earlier blocked-access audit and must not be read as current retrieval verdicts.

---

# Phase 1 source audit

Checked 2026-12-01. Status: documentation and limited HTML samples inspected; Ontario quantitative audit blocked. No forecast product has been decoded. No inference or training has run.

## Access evidence and stop decision

The local Python request to `https://api.weather.gc.ca/collections?f=json` failed with `PermissionError: [WinError 10013]`, wrapped in `urllib.error.URLError`. A Node fetch of the station-items endpoint also returned `fetch failed`. Browser fallback returned `The browser access host is unavailable`. These are access failures in this session, not proof that ECCC has discontinued its sources.

The web tool could read documentation, schemas, catalogues, and two individual non-Ontario HTML records. It could not provide the filtered Ontario data or GRIB bytes needed for the requested audit. Repeated source attempts were stopped. Exact URLs and returned errors are in [ACCESS_ATTEMPTS.md](ACCESS_ATTEMPTS.md). A cached or rendered web response is not an archived original operational forecast.

## Shared licence, provenance and storage policy

The ECCC Datamart and GeoMet documentation links to the [Data Services End-use Licence](https://eccc-msc.github.io/open-data/licence/readme_en/), version 2.1.1, August 2026. Attribute the originator, link the licence, and do not imply ECCC endorses this application. Proposed attribution: `Data Source: Environment and Climate Change Canada`. Preserve any third-party attribution accompanying a record. This is a description of the linked source terms, not a claim of additional rights.

Record URL, retrieval UTC, source issue/publication time if provided, initialization time, valid interval, source units, flags, content hash and transform version. Unknown publication timestamps remain null. HTTP Last-Modified must not silently become issue time. Raw samples will live under ignored `data/raw/`; normalized data and results will have separate directories. Actual payload sizes are not yet measured. Below, size estimates are planning estimates, not source properties.

## 1. Station inventory and historical daily observations

Provider: ECCC. [Dataset documentation](https://eccc-msc.github.io/open-data/msc-data/climate_obs/readme_climateobs_en/), [GeoMet access](https://eccc-msc.github.io/open-data/msc-data/climate_obs/readme_climateobs-geomet_en/), [Datamart CSV access](https://eccc-msc.github.io/open-data/msc-data/climate_obs/readme_climateobs-datamart_en/).

- Access: `https://api.weather.gc.ca/collections/climate-stations/items` and `https://api.weather.gc.ca/collections/climate-daily/items`; GeoJSON/CSV are advertised. Daily CSV directory template: `https://dd.weather.gc.ca/today/climate/observations/daily/csv/ON/`. No station filename has been inferred from memory.
- Coverage/resolution: Canadian station points, daily collection advertised from 1840 to present, with only a subset of the national station archive. Individual station coverage must be measured.
- Verified schema: `MEAN_TEMPERATURE`, `TOTAL_PRECIPITATION`, `TOTAL_SNOW`, `SNOW_ON_GROUND` and their flags, `CLIMATE_IDENTIFIER`, `STN_ID`, `LOCAL_DATE`, `LOCAL_YEAR`, `LOCAL_MONTH`, `LOCAL_DAY`. [Daily queryables](https://api.weather.gc.ca/collections/climate-daily/queryables?f=html).
- Units: temperature degrees C; total precipitation mm liquid equivalent; new snowfall cm; snow on ground cm. No snow-water-equivalent field appears in this collection's inspected schema. This does not imply SWE is unavailable in every ECCC product.
- Valid time: preserve the source local-date string. Issue time is not applicable as a forecast initialization; publication time and revision history are unknown unless supplied. Exact publication delay and refresh frequency were not verified. A daily data interval is not a publication SLA.
- Quality: explicit per-variable flags and nulls. Retain trace, estimated, accumulated, uncertain and unobserved states separately. The inspected Grenfell record has missing temperature with flag M and numeric zero precipitation/snowfall. See [inspected_samples.json](../evidence/inspected_samples.json).
- Metadata: [station queryables](https://api.weather.gc.ca/collections/climate-stations/queryables?f=html) include elevation, station/date ranges, coordinates, timezone, operator and climate identifier. A date range is not a completeness statistic; coordinate encoding must be inspected before mapping. Relocation history was not retrieved.
- Storage/processing estimate: 12 stations x 36 years x about 365.25 days = about 158,000 rows before substitutions. At an assumed 1-3 KB per GeoJSON feature, about 0.16-0.47 GB uncompressed. CPU processing is sufficient; no measured benchmark yet.
- Verdict: documented source and one real out-of-province record inspected. Zero complete Ontario station-years retrieved. Annual missingness is unknown, not zero. Operational access not verified.

[Daily technical documentation](https://www.canada.ca/en/environment-climate-change/services/climate-change/canadian-centre-climate-services/display-download/technical-documentation-daily-data.html) documents different climatological day conventions and changes in observation practice, including hourly-derived automatic-station daily data from May 2018. Do not assume civil midnight for every station. Site inspection history is needed for ambiguous day definitions.

## 2. Monthly observation summaries

Provider: ECCC. [Monthly documentation](https://www.canada.ca/en/environment-climate-change/services/climate-change/canadian-centre-climate-services/display-download/technical-documentation-monthly-climate-summaries.html). Access: `https://api.weather.gc.ca/collections/climate-monthly/items` and the documented `https://dd.weather.gc.ca/today/climate/observations/monthly/csv/ON/` directory template.

Canadian points; calendar-month summaries; catalogue documentation spans 1840 to present. [Schema inspected](https://api.weather.gc.ca/collections/climate-monthly/queryables?f=html): mean temperature (degrees C), total precipitation (mm), total snowfall (cm), snow on ground on last day (cm), `DAYS_WITH_VALID_MEAN_TEMP`, `DAYS_WITH_VALID_PRECIP`, `DAYS_WITH_VALID_SNOWFALL`, `LAST_UPDATED`. End-of-month depth cannot establish daily snow-depth coverage. SWE is absent in this inspected schema. Publication latency, revision policy, latest available month and full record availability remain unverified. Monthly normal fields must not be used until their reference period is known. Estimate: about 5,184 rows for 12 stations over 36 years, usually manageable in memory; bytes not measured. Verdict: schema only; no monthly Ontario payload retrieved.

## 3. Climate normals

Provider: ECCC. The [current climate normals page](https://climate.weather.gc.ca/climate_normals/index_e.html?e=1) offers 1991-2020 normals and a composite station inventory, with CSV ZIP bulk downloads. The [Ontario results list](https://climate.weather.gc.ca/climate_normals/station_select_1991_2020_e.html?lstProvince=ON&searchType=stnProv&txtCentralLatMin=&txtCentralLatSec=&txtCentralLongMin=&txtCentralLongSec=) lists 70 locations. These are composite locations, not proof of continuous records at one station. Inventory download link: `https://climate.weather.gc.ca/climate_normals/station_inventory_e.html?yr=1991`.

GeoMet's `climate-normals` collection is explicitly **1981-2010**, not 1991-2020. [Queryable metadata](https://api.weather.gc.ca/collections/climate-normals/queryables?f=html) expose element identifiers, period, year count, percent of possible observations, missing-year duration, normal code and calculation date. A real Drury Creek record reports only 8 years for the inspected element despite the collection's nominal 30-year period. No Ontario normal values or complete composite inventory were downloaded.

Point monthly/annual climate summaries, with temperature in degrees C, precipitation in mm, new snowfall and depth in cm according to [technical documentation](https://www.canada.ca/en/environment-climate-change/services/climate-change/canadian-centre-climate-services/display-download/technical-documentation-climate-normals.html). Element-specific definitions and units require inspection. Published each normals cycle, not a live forecast. Valid period is the reference period; calculation/revision date is separate. Original observation years and completeness must be retained. CSV download was rejected by the web renderer as unsupported content type. Storage estimate: small relative to daily history; actual bytes unknown.

Decision: propose **1991-2020** for display and observational climatology, pending station audit. Do not silently fall back to the older API period. An official normal alone does not provide an empirical distribution or tercile thresholds.

## 4. CanSIPS monthly outlook and hindcasts

Provider: ECCC. [Overview](https://eccc-msc.github.io/open-data/msc-data/nwp_cansips/readme_cansips_en/), [GRIB documentation](https://eccc-msc.github.io/open-data/msc-data/nwp_cansips/readme_cansips-datamart_en/).

The GRIB documentation describes global 1 degree data (360 x 180), monthly forecasts through 12 months, 40 ensemble records, and 1991-2020 hindcast climatology. Forecast and hindcast directory templates are `https://dd.weather.gc.ca/today/model_cansips/100km/forecast/{YYYY}/{MM}/` and `https://dd.weather.gc.ca/today/model_cansips/100km/hindcast/{YYYY}/{MM}/`. Raw forecasts require model-climate interpretation. Probability products are category probabilities, not monthly amounts. Publication hour and retention duration were not established. File lead labels require decoding reference and valid intervals before use.

Additional official access verified at metadata level:

| Collection | Advertised coverage | Inspected schema |
| --- | --- | --- |
| [Monthly probabilities](https://api.weather.gc.ca/collections/weather:cansips:100km:forecast:monthly-products) | 2025-06-01 to present, global 100 km label | [Temperature and precipitation below/near/above-normal probabilities, percent](https://api.weather.gc.ca/collections/weather:cansips:100km:forecast:monthly-products/schema?f=html) |
| [Historical hindcasts](https://api.weather.gc.ca/collections/weather:cansips:100km:hindcast) | 1990-01-01 to 2020-12-01, global 100 km label | [AirTemp_AGL-2m advertised C; PrecipRate_Sfc kg/(m^2 s)](https://api.weather.gc.ca/collections/weather:cansips:100km:hindcast/schema?f=html) |

Unresolved inconsistencies: the hindcast catalogue starts in 1990 while the GRIB climatology description starts in 1991. The probability schema contains implausible generated threshold titles such as 2550 K; these are not physical thresholds to use. The older linked 250 km collection is a different resolution. Actual encoded units, missing-value representation, ensemble identities, model version and time axes must be decoded from a small real sample. Do not assume the schema's temperature conversion applies unchanged to GRIB bytes.

Storage estimate: one 40-member single-variable month on 64,800 cells contains 2,592,000 values, about 10.4 MB as uncompressed float32. Two variables for 30 initial years and one lead are about 622 MB before metadata. Actual GRIB compression and download size unknown. A full multilead archive is large and must not be downloaded or installed without discussing scale.

Verdict: **hindcasts are publicly documented and catalogued; their numerical retrieval and matchability were not verified here**. It would be incorrect to report that open CanSIPS only contains current forecasts. Candidate training is disabled pending decoded, version-matched member histories with initialization/valid dates, units and station outcomes. No official operational forecast was archived or interpreted in this phase.

## 5. Short-range ensemble and Great Lakes inputs

[GEPS documentation](https://eccc-msc.github.io/open-data/msc-data/nwp_geps/readme_geps_en/) was opened. Its suitability for a monthly remainder update and matched historical archive were not audited. No numerical sample, source cadence, variable mapping, storage requirement or latency is claimed. Deferred from the v1 source set until the required monthly source and observations work. Do not force a remaining-month estimate from overlapping products.

Great Lakes conditions may be relevant scientifically, but no additional lake predictor is selected because matched monthly predictor history has not been established. No numerical lake feed was attempted. Radar, satellite, aviation predictors and learned source weights are not being added. Ontario administrative boundaries remain a Phase 4 prerequisite, not an invented polygon in Phase 1.

## Station shortlist and quantitative feasibility

[location_candidates.json](../config/location_candidates.json) contains the 12 requested candidates and reasons. Ten have corresponding names in the 1991-2020 normals list. Barrie and Owen Sound are absent under those names in that list. Egbert and Wiarton are research leads, not silent substitutes. Final selection is **not yet justified**. No station identifiers, coordinates or elevations are fabricated; unverified fields remain null.

| Variable | Complete Ontario station-years audited | Per-station annual coverage | Feasibility verdict |
| --- | ---: | --- | --- |
| Daily/monthly mean temperature | 0 | Unknown | Official variable exists; baseline and MTD feasibility pending coverage |
| Total precipitation | 0 | Unknown | Official variable exists; accumulation requires complete or explicitly estimated days |
| New snowfall | 0 | Unknown | Retained in scope; numeric or climatological result not yet justified |
| Snow depth | 0 | Unknown | Distinct official field; do not substitute for snowfall |
| SWE | 0 | Not represented in inspected station schemas | Unavailable from these schemas; no cross-source availability conclusion |

Zero audited station-years measures work completed, not source coverage. There is no annual coverage CSV because producing one without records would imply an audit that did not happen.

The [official archive notices](https://www.climate.weather.gc.ca/archived_messages_e.html?ArchivedYear=0&wbdisable=false) document airport station changes and suggested alternatives including Ottawa CDA/RCS, London CS, Timmins Climate and Thunder Bay CS. They also report a March 2026 change to climate-identifier URLs. This confirms that station substitution and stale bookmarks are real concerns. Exact relocation dates, unit transitions and contemporary station continuity remain unresolved. Latest-day observations have not been retrieved; finality cannot be established and should be treated as provisional/unknown when first ingested.

## Required evidence to finish Phase 1

1. Restore permitted numerical data access, rerun the bounded probes, inspect actual responses and follow returned inventory links.
2. Retrieve metadata for candidate and predecessor stations. Audit 1991 through the latest complete year, plus a separately labelled current partial year. Count temperature, precipitation, new snowfall and snow-depth valid/missing/trace/estimated/invalid days per station-year and target month; record absent SWE fields separately.
3. Count complete target-month outcomes in 1991-2020 for every variable. Reconcile substitutions without automatically joining station IDs. Set the final 8-12 points only after those results.
4. Retrieve and decode one small official monthly probability sample and one hindcast sample. Reconcile documentation discrepancies, issue/valid times and native grid. Check historical archive breadth with a bounded inventory before training decisions.
5. Update this audit and STATUS.md with actual coverage numbers and a passed or explicitly failed source gate. No candidate training merely to fill a deliverable.
