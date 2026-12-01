"""Retrieve station histories, directory evidence and pinned Windows wheels."""
import json
import re
import hashlib
from urllib.parse import urlencode, urljoin
from phase1_fetch import fetch, cached, ROOT

def links(url):
    body = fetch(url)
    return [urljoin(url, h) for h in re.findall(r'href="([^"]+)"', body.decode())] if body else []

def main():
    fetch('https://climate.weather.gc.ca/archived_messages_e.html?ArchivedYear=0&wbdisable=false')
    fetch('https://pypi.org/pypi/pycparser/json')
    pins = {}
    wheel_dir = ROOT / 'data/raw/wheels'
    wheel_dir.mkdir(parents=True, exist_ok=True)
    for package in ['eccodes', 'numpy', 'cffi', 'attrs', 'findlibs', 'pycparser']:
        meta = json.loads(cached('https://pypi.org/pypi/' + package + '/json'))
        choices = [f for f in meta['urls'] if f['filename'].endswith('cp314-cp314-win_amd64.whl')]
        choices += [f for f in meta['urls'] if f['filename'].endswith('py3-none-any.whl')]
        if not choices:
            raise ValueError('No suitable wheel: ' + package)
        wheel = choices[0]
        body = fetch(wheel['url'])
        if body is None or hashlib.sha256(body).hexdigest() != wheel['digests']['sha256']:
            raise ValueError('Missing or incorrect wheel hash')
        (wheel_dir / wheel['filename']).write_bytes(body)
        pins[package] = meta['info']['version']
    (ROOT / 'requirements-phase1.txt').write_text('# Python 3.14 Windows prebuilt decoder stack\n' + '\n'.join(k+'=='+v for k,v in pins.items())+'\n')
    directory_report = {}
    base = 'https://dd.weather.gc.ca/today/model_cansips/100km/'
    for kind in ['forecast', 'hindcast']:
        years = [u for u in links(base+kind+'/') if re.search(r'/\d{4}/$', u)]
        directory_report[kind] = {}
        for year_url in years:
            months = [u for u in links(year_url) if re.search(r'/\d{4}/\d{2}/$',u)]
            directory_report[kind][year_url] = months
        if kind == 'forecast':
            months = [u for rows in directory_report[kind].values() for u in rows]
            if months:
                directory_report['latest_forecast_files'] = links(max(months))
        else:
            # Audit December availability for every advertised historical year.
            for year_url, months in list(directory_report[kind].items()):
                december = [u for u in months if u.endswith('/12/')]
                if december:
                    directory_report.setdefault('december_hindcast_files', {})[year_url] = links(december[0])
    (ROOT/'evidence/cansips_directories.json').write_text(json.dumps(directory_report,indent=2))
    selection = json.loads((ROOT/'config/audit_stations.json').read_text())
    fields = ['CLIMATE_IDENTIFIER','STATION_NAME','LOCAL_DATE','MEAN_TEMPERATURE','MEAN_TEMPERATURE_FLAG','TOTAL_PRECIPITATION','TOTAL_PRECIPITATION_FLAG','TOTAL_SNOW','TOTAL_SNOW_FLAG','SNOW_ON_GROUND','SNOW_ON_GROUND_FLAG']
    report = {}
    for city, stations in selection.items():
        for station in stations:
            params = {'CLIMATE_IDENTIFIER':station,'datetime':'1991-01-01/2026-11-30','limit':10000,'f':'json','properties':','.join(fields)}
            url = 'https://api.weather.gc.ca/collections/climate-daily/items?' + urlencode(params)
            pages = []
            for page in range(5):
                body = fetch(url)
                if body is None:
                    break
                data = json.loads(body)
                pages.append({'url':url,'matched':data.get('numberMatched'),'returned':data.get('numberReturned')})
                next_urls = [x['href'] for x in data.get('links',[]) if x['rel']=='next']
                if not next_urls:
                    break
                url = next_urls[0]
            report[station] = {'location':city,'pages':pages}
            (ROOT/'evidence/station_pages.json').write_text(json.dumps(report,indent=2))

if __name__ == '__main__':
    main()
