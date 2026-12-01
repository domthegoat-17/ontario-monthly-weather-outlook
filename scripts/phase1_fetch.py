"""Bounded, URL-cached Phase 1 evidence retrieval."""
import hashlib
import json
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw/audit'
RAW.mkdir(parents=True, exist_ok=True)
MANIFEST = RAW / 'manifest.json'

def fetch(url, cap=20_000_000):
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    if url in manifest and manifest[url].get('http_status') == 200:
        path = ROOT / manifest[url]['path']
        if path.exists():
            return path.read_bytes()
    entry = {'url': url, 'attempts': []}
    for attempt in range(2):
        stamp = datetime.now(timezone.utc).isoformat()
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'OntarioPhase1Audit/0.2'})
            with urllib.request.urlopen(req, timeout=30) as response:
                body = response.read(cap + 1)
                if len(body) > cap:
                    raise ValueError('Response exceeds byte cap')
                status = response.status
                final_url = response.url
                headers = dict(response.headers)
            path = RAW / hashlib.sha256(url.encode()).hexdigest()
            path.write_bytes(body)
            entry.update(retrieved_at_utc=stamp, http_status=status, bytes=len(body),
                         sha256=hashlib.sha256(body).hexdigest(), path=path.relative_to(ROOT).as_posix(),
                         final_url=final_url, headers=headers)
            manifest[url] = entry
            MANIFEST.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
            print(status, len(body), url, flush=True)
            return body
        except (OSError, ValueError) as exc:
            entry['attempts'].append({'time': stamp, 'error': str(exc)})
            entry.update(retrieved_at_utc=stamp, http_status=getattr(exc, 'code', None), bytes=0)
            if isinstance(exc, urllib.error.HTTPError):
                body = exc.read(cap)
                path = RAW / (hashlib.sha256(url.encode()).hexdigest() + '.error')
                path.write_bytes(body)
                entry.update(bytes=len(body), path=path.relative_to(ROOT).as_posix())
            if '10013' in str(exc) or isinstance(exc, ValueError) or (getattr(exc, 'code', 500) < 500):
                break
            time.sleep(1)
    manifest[url] = entry
    MANIFEST.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print('FAILED', url, entry['attempts'], flush=True)
    return None

def cached(url):
    entry = json.loads(MANIFEST.read_text())[url]
    return (ROOT / entry['path']).read_bytes()

if __name__ == '__main__':
    import sys
    urls = json.loads(Path(sys.argv[1]).read_text())
    for url in urls:
        fetch(url)
