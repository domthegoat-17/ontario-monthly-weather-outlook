"""Decode cached real GRIB samples without forecasting or training."""
import json
import eccodes as ec
import numpy as np
from phase1_fetch import ROOT

KEYS = ('edition centre subCentre tablesVersion localTablesVersion generatingProcessIdentifier '
        'typeOfGeneratingProcess significanceOfReferenceTime dataDate dataTime validityDate validityTime '
        'yearOfEndOfOverallTimeInterval monthOfEndOfOverallTimeInterval dayOfEndOfOverallTimeInterval '
        'hourOfEndOfOverallTimeInterval indicatorOfUnitOfTimeRange forecastTime '
        'indicatorOfUnitForTimeRange lengthOfTimeRange typeOfStatisticalProcessing '
        'gridType Ni Nj iDirectionIncrementInDegrees jDirectionIncrementInDegrees '
        'latitudeOfFirstGridPointInDegrees longitudeOfFirstGridPointInDegrees '
        'latitudeOfLastGridPointInDegrees longitudeOfLastGridPointInDegrees '
        'shortName name units parameterCategory parameterNumber typeOfLevel level '
        'productDefinitionTemplateNumber perturbationNumber numberOfForecastsInEnsemble '
        'typeOfEnsembleForecast probabilityType numberOfMissing numberOfDataPoints').split()

def main():
    manifest=json.loads((ROOT/'data/raw/audit/manifest.json').read_text())
    results=[]
    for url in json.loads((ROOT/'evidence/batch3_urls.json').read_text()):
        source=manifest[url]
        messages=[]
        with (ROOT/source['path']).open('rb') as stream:
            while (gid := ec.codes_grib_new_from_file(stream)) is not None:
                record={}
                for key in KEYS:
                    try:
                        record[key]=ec.codes_get(gid,key)
                    except ec.CodesInternalError:
                        record[key]=None
                values=ec.codes_get_values(gid)
                record.update(decoded_count=len(values),finite_count=int(np.isfinite(values).sum()),minimum=float(values.min()),maximum=float(values.max()))
                assert len(values)==64800 and np.isfinite(values).all()
                messages.append(record)
                ec.codes_release(gid)
        results.append(dict(url=url,sha256=source['sha256'],retrieved_at_utc=source['retrieved_at_utc'],http_last_modified=source['headers'].get('Last-Modified'),publication_time=None,message_count=len(messages),messages=messages))
        print(url.split('/')[-1],len(messages),json.dumps(messages[0]))
    (ROOT/'evidence/cansips_decoded.json').write_text(json.dumps({'eccodes_version':ec.codes_get_api_version(),'samples':results},indent=2))

if __name__=='__main__':
    main()
