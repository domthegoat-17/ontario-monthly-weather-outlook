# CanSIPS numerical sample and hindcast audit

Checked 2026-12-01. Data source: Environment and Climate Change Canada. Nine original GRIB2 responses are cached with URL, retrieval UTC, HTTP status, bytes and SHA-256 under `data/raw/audit/manifest.json`. A reviewable manifest copy is in `evidence/retrieval_manifest.json`. Full decoded message metadata is in `evidence/cansips_decoded.json`.

## Real forecast sample

Source directory: [December 2026 CanSIPS](https://dd.weather.gc.ca/today/model_cansips/100km/forecast/2026/12/).

| File variable | Decoded unit | Messages | Native grid | Nominal reference time | Valid interval |
| --- | --- | ---: | --- | --- | --- |
| AirTemp_AGL-2m | K | 40 | 360 x 180, 1 degree x 1 degree | 2026-12-01 00:00 UTC | 2026-12-01 00:00 through 2027-01-01 00:00 UTC, end exclusive |
| PrecipRate_Sfc | kg m^-2 s^-1 | 40 | Same | Same | Same |
| AirTemp-ProbAboveNormal_AGL-2m | Percent by provider product documentation/schema; generic decoder reports underlying temperature unit K | 1 | Same | Same | December inferred from P00M, reference month and one-month duration; explicit interval-end fields are zero |

These are monthly mean temperature and precipitation rate, not instantaneous conditions. Kelvin-to-Celsius conversion would subtract 273.15. A precipitation total would require integrating the monthly mean rate over the verified interval; no forecast amount was produced in Phase 1. New snowfall and snow depth are not variables in these samples.

Each message decoded to 64,800 finite values with zero encoded missing points. Grid centres run from latitude -89.5 to 89.5 and longitude 0.5 to 359.5. The generic API bounding box is not a substitute for these decoded centres. The actual resolution is angular, not a uniform 100 km distance.

The encoded reference time is a nominal monthly issue/reference time, not proof of the exact public release instant or each lagged member's initialization. HTTP Last-Modified is November 30, 2026 at 12:36:37 GMT for temperature and 12:36:38 GMT for precipitation, but remains file modification metadata. Exact publication UTC is unknown. Retrieval times are preserved in the manifest. Do not claim these files were observed available before the application as-of time merely from Last-Modified.

Both raw ensemble files contain unique member identifiers 1-40. The GRIB field `numberOfForecastsInEnsemble` says 41. Actual message count and unique members are 40, consistent with provider documentation. This discrepancy is retained rather than silently corrected.

The probability file uses product template 9 and local probability type 6. Values span approximately 0.000000886 to 100.000000886, including a small packing overshoot beyond 100. The [official GRIB documentation](https://eccc-msc.github.io/open-data/msc-data/nwp_cansips/readme_cansips-datamart_en/) and cached API schema identify percent above the upper tercile, but generic ecCodes parameter metadata alone is insufficient. Its zero interval-end fields prevent treating it as fully validated production input. A future decoder must handle provider local tables, interval reconstruction, and bounded packing tolerances explicitly. No probabilities were published.

## Historical availability

The [hindcast root](https://dd.weather.gc.ca/today/model_cansips/100km/hindcast/) lists 1990-2020 inclusive. All 31 year directories were fetched, each containing all twelve month directories. December file listings were fetched for all 31 years. Each lists all 12 monthly leads, P00M-P11M, for these eleven variables:

- AirTemp_AGL-2m and AirTemp_ISBL-0850
- PrecipRate_Sfc
- GeopotentialHeight_ISBL-0500 and Pressure_MSL
- SeaSfcHeight-Geoid and WaterTemp_Sfc
- WindU_ISBL-0200, WindU_ISBL-0850, WindV_ISBL-0200 and WindV_ISBL-0850

See `evidence/hindcast_inventory.csv` for 341 year-variable checks. Directory presence is availability evidence, not proof that every listed file decodes. Non-December file contents and all leads were not downloaded. No snowfall or snow-depth hindcast variable appears in these listings.

Temperature and precipitation-rate December lead-zero files were actually retrieved and decoded for 1990, 1991 and 2020. All six contain 40 members, the same native grid, Kelvin temperature or kg m^-2 s^-1 precipitation, reference December 1 of the historical year and interval end January 1 of the following year. Thus historical numerical data are demonstrably obtainable. 1990 is real archive content, whereas 1991-2020 remains the documented model-climatology reference period. There is no need to force those two ranges to be identical.

## Matching and scientific feasibility (2026-12-01 assessment)

The [official changelog](https://eccc-msc.github.io/open-data/msc-data/nwp_cansips/changelog_cansips_en/) records version 3.0.0 on June 11, 2024, with CanESM5.1 and GEM-NEMO 5.2 and 40 members. It records version 3.1.0 on April 14, 2026 as adaptation to new computing infrastructure. The sampled hindcasts have July 2024 modification dates; the current forecast is from December 2026. The public documentation describes corresponding forecasts and hindcasts. This supports a shared model-family interpretation, but does not independently prove bitwise or scientific equivalence of 3.0 and 3.1, or identify the two model families within each member field. GRIB generating-process identifier 99 does not encode that version distinction.

Verdict: historical temperature and precipitation predictors are obtainable, with December archive breadth 1990-2020 and numerical retrieval confirmed at 1990, 1991 and 2020. They can be indexed by reference month, lead, member and valid interval. Pairing with audited 1991-2020 station outcomes is structurally feasible, subject to variable-specific station coverage. Full version-matched training clearance is still conditional on model/member mapping, the 3.0-to-3.1 compatibility statement and historical station segment reconciliation. Candidate training remains disabled. This is a concrete feasibility result, not a claim of measured forecast skill or complete historical publication reconstruction.

## Dependency result

Python 3.14.5 in the project `.venv` successfully installed only prebuilt wheels: eccodes 2.50.1, numpy 2.5.5, cffi 2.1.1, attrs 26.1.0, findlibs 0.1.5 and pycparser 3.12. ecCodes reports API version 2.50.1 and decoded all nine samples. The native Windows ecCodes wheel includes its required library; the Linux-only eccodeslib package was not installed. Wheel hashes matched PyPI metadata. Installation used `--no-index --only-binary=:all:` from the cached wheel directory, with full transitive pins. No alternate Python version is needed for this tested Phase 1 stack. Phase 2 dependencies are not implicitly approved or verified.

## Documentation follow-up, 2026-12-02

This addendum supersedes the earlier statement that member-family mapping is unknown. It records web-rendered official documentation, not newly archived GRIB bytes or scientific validation.

The [GRIB format documentation](https://eccc-msc.github.io/open-data/msc-data/nwp_cansips/readme_cansips-datamart_en/#internal-structure-of-the-files) explicitly maps both forecast and hindcast members:

| Member identifiers | Model family | Documented initialization group |
| --- | --- | --- |
| 1-10 | GEM5.2-NEMO | Last day of month |
| 11-20 | GEM5.2-NEMO | Four days before last day |
| 21-30 | CanESM5 | Last day of month |
| 31-40 | CanESM5 | Four days before last day |

This resolves the documented member-family dependency for the sampled unique identifiers 1-40. Preserve the nominal GRIB reference timestamp separately; this grouping does not establish a public release instant.

The same documentation specifies tercile probabilities on a 0-100 percent scale and identifies monthly leads in filenames. These semantics support interpreting the sampled product as a monthly above-normal probability, but do not repair its zero interval-end fields. A production decoder still requires an explicit, tested provider-specific interval rule, category cross-checks and a packing-error bound. Generic temperature-unit metadata must not trigger a Kelvin conversion of probability values. No probability output is approved by this review.

The [CanSIPS changelog](https://eccc-msc.github.io/open-data/msc-data/nwp_cansips/changelog_cansips_en/) links the 3.1.0 change to the [multi-system migration notice](https://eccc-msc.github.io/open-data/msc-data/changelog_multisystems_en/). Following its [official implementation notice](https://dd.weather.gc.ca/doc/genots/2026/04/13/NOCN03_CWAO_131600___07178) confirms an infrastructure migration starting April 14, 2026 at 12 UTC. The notice does not specifically certify numerical equivalence of the downloaded 2024 hindcasts and 2026 forecasts. Shared model families are documented; exact version compatibility remains conditional. Bitwise equality is not a scientific requirement, but any material configuration differences must be understood before a training/promotion claim.

Bounded review covered the current format page, CanSIPS changelog, linked migration page and implementation notice, plus official-domain searches for probability encoding and version compatibility. No further inference is substituted for the unresolved metadata. No new source requests through the project fetcher, dependencies, forecasts or training were performed.

Updated feasibility verdict: temperature and precipitation hindcasts are obtainable and have a documented member-family mapping. Candidate training remains disabled pending station segment reconciliation and sufficient evidence on forecast/hindcast version compatibility. Snowfall remains unsupported by the sampled numerical predictors. Production probability metadata handling remains an independent implementation and validation gate.

## Phase 2 raw ensemble decoder, 2026-12-02

After explicit user continuation, `awf/cansips.py` implements the already verified raw temperature and precipitation products. It requires 40 unique members numbered 1-40, GRIB2 template 11, the documented native grid, finite values without encoded missing points, compatible units and identical member metadata. It checks the valid interval against the configured calendar month, including nonzero monthly leads across year boundaries. The encoded ensemble count of 41 is retained as a source discrepancy while actual member count remains 40.

Mapping uses great-circle distance to actual decoded cell centres with deterministic tie-breaking. Temperature converts Kelvin to Celsius. Precipitation rate integrates over the verified interval in seconds to produce liquid-equivalent mm. Outputs retain source metadata and raw hash, nominal initialization, unknown publication time, native resolution, cell distance, all members and their model families. Mean, median and empirical 10th/90th member percentiles describe an uncalibrated raw-model ensemble. They are baseline diagnostics, not locally validated amounts or calibrated station uncertainty. No station anomaly or tercile probability is inferred.

Probability products remain explicitly unavailable; the raw decoder rejects their template. This implementation does not repair probability interval metadata, establish station continuity, or clear candidate training. Tests cover temporal mismatch, a nonzero lead, leap-year precipitation integration, invalid units and values, coordinate wrap/ties, duplicate members and source hashes. Real cached operational temperature and precipitation files decode successfully, without a new network request. Exact check: `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_cansips.py -v`.
