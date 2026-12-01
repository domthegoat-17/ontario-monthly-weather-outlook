"""Offline station/variable coverage audit. Never splice station records."""
import calendar
import csv
import json
import math
from collections import Counter, defaultdict
from datetime import date, timedelta
from phase1_fetch import ROOT, cached

VARIABLES = ['MEAN_TEMPERATURE', 'TOTAL_PRECIPITATION', 'TOTAL_SNOW', 'SNOW_ON_GROUND']

def write_csv(name, rows):
    with (ROOT/'evidence'/name).open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def valid(p, variable):
    value = p.get(variable)
    flag = p.get(variable+'_FLAG')
    return isinstance(value, (int, float)) and math.isfinite(value) and flag not in ['M','L'] and (variable == 'MEAN_TEMPERATURE' or value >= 0)

def main():
    inventory = json.loads(cached('https://api.weather.gc.ca/collections/climate-stations/items?f=json&PROV_STATE_TERR_CODE=ON&limit=10000'))
    assert inventory['numberMatched'] == inventory['numberReturned'] == len(inventory['features'])
    metadata = {f['id']:f for f in inventory['features']}
    report = json.loads((ROOT/'evidence/station_pages.json').read_text())
    annual, monthly, stations, checks = [], [], [], []
    for sid, info in report.items():
        rows = [f for page in info['pages'] for f in json.loads(cached(page['url']))['features']]
        assert info['pages'] and len(rows) == info['pages'][0]['matched'], sid
        by_date = {}
        duplicates = 0
        for f in rows:
            p = f['properties']
            assert p['CLIMATE_IDENTIFIER'] == sid
            day = date.fromisoformat(p['LOCAL_DATE'][:10])
            assert date(1991,1,1) <= day <= date(2026,11,30)
            if day in by_date:
                duplicates += 1
                assert by_date[day] == p, 'Conflicting duplicate: '+sid
            by_date[day] = p
        assert duplicates == 0, sid
        p = metadata[sid]['properties']
        station = dict(location=info['location'], climate_identifier=sid, name=p['STATION_NAME'],
                       longitude=metadata[sid]['geometry']['coordinates'][0], latitude=metadata[sid]['geometry']['coordinates'][1],
                       elevation_m=p['ELEVATION'], timezone=p['TIMEZONE'], inventory_first=p['DLY_FIRST_DATE'], inventory_last=p['DLY_LAST_DATE'],
                       relocation_history='Not provided by station snapshot; coordinate differences are not dated relocations',
                       joined=False)
        for variable in VARIABLES:
            dates = [d for d,r in by_date.items() if valid(r,variable)]
            station[variable+'_first_valid'] = str(min(dates)) if dates else None
            station[variable+'_last_valid'] = str(max(dates)) if dates else None
        stations.append(station)
        checks.append(dict(station=sid, matched=info['pages'][0]['matched'], retrieved=len(rows), unique_dates=len(by_date), duplicate_dates=duplicates))
        for year in range(1991,2027):
            stop = date(year,12,31) if year < 2026 else date(2026,11,30)
            days = [date(year,1,1)+timedelta(days=i) for i in range((stop-date(year,1,1)).days+1)]
            for variable in VARIABLES:
                available = [d for d in days if valid(by_date.get(d,{}),variable)]
                flags = Counter(str(by_date[d].get(variable+'_FLAG')) for d in days if d in by_date and by_date[d].get(variable+'_FLAG'))
                nulls = sum(d in by_date and by_date[d].get(variable) is None for d in days)
                row = dict(location=info['location'],station=sid,name=p['STATION_NAME'],year=year,partial_year=year==2026,variable=variable,
                           expected_days=len(days),record_days=sum(d in by_date for d in days),available_days=len(available),missing_days=len(days)-len(available),
                           missing_percent=round(100*(len(days)-len(available))/len(days),3),null_days=nulls,
                           absent_record_days=sum(d not in by_date for d in days),trace_days=flags['T'],estimated_days=flags['E'],flags=json.dumps(flags,sort_keys=True),
                           invalid_numeric_days=sum(d in by_date and by_date[d].get(variable) is not None and not valid(by_date[d],variable) for d in days))
                assert row['available_days']+row['missing_days']==row['expected_days']
                annual.append(row)
                for month in range(1,13 if year<2026 else 12):
                    month_days=[d for d in days if d.month==month]
                    n=sum(d in available for d in month_days)
                    monthly.append(dict(location=info['location'],station=sid,year=year,month=month,variable=variable,expected_days=len(month_days),available_days=n,complete=n==len(month_days)))
    write_csv('station_year_coverage.csv',annual)
    write_csv('station_month_coverage.csv',monthly)
    summaries=[]
    for station in stations:
        for variable in VARIABLES:
            counts = Counter(r['month'] for r in monthly if r['station']==station['climate_identifier'] and r['variable']==variable and r['year']<=2020 and r['complete'])
            summaries.append(dict(location=station['location'],station=station['climate_identifier'],name=station['name'],variable=variable,
                                  december_complete_reference_years=counts[12],months_meeting_20_year_rule=sum(counts[m]>=20 for m in range(1,13)),
                                  complete_reference_month_counts=json.dumps(dict(sorted(counts.items())))))
    write_csv('reference_coverage.csv',summaries)
    (ROOT/'evidence/station_metadata.json').write_text(json.dumps(stations,indent=2))
    (ROOT/'evidence/coverage_validation.json').write_text(json.dumps({'checks':checks,'station_count':len(stations),'annual_rows':len(annual),'monthly_rows':len(monthly)},indent=2))
    for row in summaries:
        if row['december_complete_reference_years'] >=20:
            print(row['location'],row['station'],row['variable'],row['december_complete_reference_years'])

if __name__ == '__main__':
    main()
