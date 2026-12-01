"""Build reviewable tables from Phase 1 evidence, without network access."""
import csv
import io
import itertools
import json
import math
import re
from phase1_fetch import ROOT, cached, MANIFEST
from audit_station_coverage import write_csv, VARIABLES

def main():
    stations=json.loads((ROOT/'evidence/station_metadata.json').read_text())
    annual=list(csv.DictReader((ROOT/'evidence/station_year_coverage.csv').open()))
    ref=list(csv.DictReader((ROOT/'evidence/reference_coverage.csv').open()))
    selection=json.loads((ROOT/'config/audit_stations.json').read_text())
    normals=list(csv.DictReader(io.StringIO(cached('https://climate.weather.gc.ca/climate_normals/station_inventory_e.html?yr=1991').decode('utf-8-sig'))))
    memberships={r['CLIMATE_ID']:r['COMPOSITE_STATION_NAME'] for r in normals}
    transitions=[]
    for city in selection:
        for a,b in itertools.combinations([s for s in stations if s['location']==city],2):
            lat1,lat2=map(math.radians,[a['latitude'],b['latitude']])
            dlat=lat2-lat1
            dlon=math.radians(b['longitude']-a['longitude'])
            km=6371*2*math.asin(min(1,math.sqrt(math.sin(dlat/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2)))
            common=memberships.get(a['climate_identifier'])
            same=bool(common and common==memberships.get(b['climate_identifier']))
            transitions.append(dict(location=city,station_a=a['climate_identifier'],name_a=a['name'],station_b=b['climate_identifier'],name_b=b['name'],
                                    coordinate_separation_km=round(km,3),elevation_difference_m=round(float(b['elevation_m'])-float(a['elevation_m']),2),
                                    a_inventory_first=a['inventory_first'],a_inventory_last=a['inventory_last'],b_inventory_first=b['inventory_first'],b_inventory_last=b['inventory_last'],
                                    same_official_normal_composite=same,composite_name=common if same else '',
                                    exact_relocation_date='unknown',automatic_join_authorized=False))
    write_csv('station_transitions.csv',transitions)
    lines=['# Station coverage and substitutions, Phase 1', '',
           'Checked 2026-12-01. Data source: Environment and Climate Change Canada. This is an availability audit, not a homogenization or forecast-skill assessment.', '',
           '41 separate station identifiers, 356,928 unique retrieved station-day records, all 12 candidate locations. The complete Ontario inventory contains 1,572 stations. No records were spliced.', '',
           'Annual rows cover 1991-2025 and a separate 2026 partial period through November 30 (334 expected days). Calendar-year denominators include days outside station operation, so inactive years correctly show 100% unavailable for that station. Source placeholder rows containing only nulls are not observations. Snow-depth gaps, including summer gaps, are not assumed zero.', '',
           'Available means finite numeric data, nonnegative for precipitation/snow/depth, excluding flags M and L. It is not a claim of quality certification. Trace and estimate counts and all encountered flags are retained. Estimated numeric values count as reported available; downstream strict outcome rules must decide admissibility. Numeric zero and trace remain distinct. Complete months require every calendar day available. No observations were invented.', '',
           'Files: [annual counts](../evidence/station_year_coverage.csv), [monthly counts](../evidence/station_month_coverage.csv), [reference eligibility](../evidence/reference_coverage.csv), [station metadata](../evidence/station_metadata.json), [station-pair transitions](../evidence/station_transitions.csv), [validation](../evidence/coverage_validation.json).', '',
           '## Latest complete year, 2025', '',
           'Each cell shows the best-covered audited station ID and reported days out of 365. These are availability comparisons, not a merged city series. Wiarton is explicitly regional, not Owen Sound.', '',
           '| Candidate | Temperature | Total precipitation | New snowfall | Snow depth |',
           '| --- | --- | --- | --- | --- |']
    for city in selection:
        cells=[]
        for v in VARIABLES:
            rows=[r for r in annual if r['location']==city and r['year']=='2025' and r['variable']==v]
            r=max(rows,key=lambda r:int(r['available_days']))
            cells.append(r['station']+': '+r['available_days']+'/365' if int(r['available_days']) else 'None reported')
        lines.append('| '+('Owen Sound / Wiarton regional' if city=='Owen Sound' else city)+' | '+' | '.join(cells)+' |')
    lines += ['', '## December reference-period completeness by station', '',
              'Counts of complete December months in 1991-2020. The specification requires at least 20 before a local climatological distribution is eligible. A count is not a guarantee of station homogeneity. No threshold was relaxed.', '',
              '| Location | Station ID and name | Temp | Precip | Snowfall | Depth |', '| --- | --- | ---: | ---: | ---: | ---: |']
    for station in stations:
        rr=[next(r for r in ref if r['station']==station['climate_identifier'] and r['variable']==v) for v in VARIABLES]
        lines.append('| '+station['location']+' | '+station['climate_identifier']+' '+station['name']+' | '+' | '.join(r['december_complete_reference_years'] for r in rr)+' |')
    lines += ['', '## Relocations and substitutions', '',
              'The station-pair CSV gives coordinates/elevation differences and first/last inventory dates for every audited pair within a candidate. These dates describe inventory coverage, not proven move dates. Snapshot metadata cannot establish every relocation within an identifier. The raw daily records also show values later than some inventory last dates; use measured variable availability, not inventory end dates, to assess coverage.', '',
              'The [official 1991-2020 composite inventory](https://climate.weather.gc.ca/climate_normals/station_inventory_e.html?yr=1991) identifies related station segments, recorded in [membership evidence](../evidence/normal_station_membership.json). Composite membership supports investigating a join; it does not establish per-variable splice dates or authorize an automatic join.', '',
              'The [official archive notices](https://climate.weather.gc.ca/archived_messages_e.html?ArchivedYear=0&wbdisable=false) recommend Ottawa CDA/CDA RCS, London CS, Timmins Climate and Thunder Bay CS as alternatives during airport network changes. These are documented substitutions, not necessarily physical relocations. Their exact applicability to each daily variable needs a dated segment review.', '',
              'Barrie WPCC, Barrie (AUT), Barrie-Oro and Barrie Landfill were audited separately. Barrie-Oro is a regional station and Landfill is a distinct observing site. No Egbert substitution was made. Owen Sound MOE ends in 2007; Wiarton has longer and recent records but is a separate community. It remains a separately labelled regional proposal, not an accepted Owen Sound replacement.', '',
              '## Proposed observation points', '',
              'Eleven current station points are proposed below for subsequent observation ingestion, with their original city request retained as context. A current station does not automatically inherit its predecessor climatology. Owen Sound remains unavailable pending an agreed regional choice or additional local data.', '',
              '| Requested location | Proposed point | Restrictions |', '| --- | --- | --- |']
    choices={'Toronto':'6158355','Ottawa':'6105978','London':'6144478','Windsor':'6139530','Barrie':'6117700','Sudbury':'6068145','North Bay':'6085695','Sault Ste. Marie':'6057591','Timmins':'6078282','Thunder Bay':'6048268','Kenora':'6034073'}
    proposed=[]
    for city,sid in choices.items():
        station=next(s for s in stations if s['climate_identifier']==sid)
        lines.append('| '+city+' | '+sid+' '+station['name']+' | Variable-specific gaps; no predecessor splice |')
        proposed.append(dict(requested_location=city,station_identifier=sid,station_name=station['name'],status='proposed_observation_point_not_homogenized_series'))
    lines += ['', 'Historical staffed records remain separate candidates for historical snowfall climatology where eligible. Snowfall stays in scope everywhere, with explicit unavailable status where unsupported. Full relocation/day-definition clearance is incomplete, so the strict station-history exit gate remains partial.', '']
    (ROOT/'docs/STATION_COVERAGE_AUDIT.md').write_text('\n'.join(lines),encoding='utf-8')
    (ROOT/'config/proposed_locations.json').write_text(json.dumps(proposed,indent=2)+'\n')
    directory=json.loads((ROOT/'evidence/cansips_directories.json').read_text())
    inventory=[]
    for year_url,urls in directory['december_hindcast_files'].items():
        variables={}
        for url in urls:
            match=re.search(r'CanSIPS-Hindcast_(.+)_LatLon1.0_P(\d\d)M.grib2$',url)
            if match:
                variables.setdefault(match[1],[]).append(int(match[2]))
        for variable,leads in variables.items():
            inventory.append(dict(year=int(year_url.rstrip('/').split('/')[-1]),initialization_month=12,variable=variable,leads=','.join(map(str,sorted(leads))),all_12_leads=sorted(leads)==list(range(12)),evidence='directory_listing_not_all_files_downloaded'))
    write_csv('hindcast_inventory.csv',inventory)
    manifest=json.loads(MANIFEST.read_text())
    (ROOT/'evidence/retrieval_manifest.json').write_text(json.dumps(manifest,indent=2))
    print('Tables written:',len(transitions),'station pairs;',len(inventory),'hindcast year-variable listings')

if __name__=='__main__':
    main()
