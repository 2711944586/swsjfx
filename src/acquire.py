'''Inventory and cache official BTS ZIPs without duplicating reused files.'''

import argparse
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from zipfile import ZipFile

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from project_paths import ROOT, stored_path
INDEX = 'https://www.transtats.bts.gov/PREZIP/'
REPORTING = 'On_Time_Reporting_Carrier_On_Time_Performance_1987_present'
MARKETING = 'On_Time_Marketing_Carrier_On_Time_Performance_Beginning_January_2018'
START = (1987, 10)
END = (2026, 9)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a' and (href := dict(attrs).get('href')):
            self.links.append(urljoin(INDEX, href))


def session():
    conn = requests.Session()
    conn.mount('https://', HTTPAdapter(max_retries=Retry(
        total=2, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504))))
    return conn


def catalogue():
    with session() as conn:
        response = conn.get(INDEX, timeout=(10, 30))
        response.raise_for_status()
    parser = Links()
    parser.feed(response.text)
    result = {}
    for source, prefix in [('reporting', REPORTING), ('marketing', MARKETING)]:
        for url in parser.links:
            if urlsplit(url).netloc.lower() != urlsplit(INDEX).netloc:
                continue
            name = unquote(urlsplit(url).path.rsplit('/', 1)[-1])
            match = re.fullmatch(re.escape(prefix) + r'[_ ]+(\d{4})[_ ]+(\d{1,2})\.zip',
                                 name, flags=re.IGNORECASE)
            if not match:
                continue
            year, month = map(int, match.groups())
            if START <= (year, month) <= END and 1 <= month <= 12:
                key = source, f'{year}-{month:02d}'
                result.setdefault(key, []).append((name, url))
    if not result:
        raise RuntimeError('No BTS monthly archives found in index')
    return {key: sorted(set(options)) for key, options in result.items()}


def inspect_zip(path):
    with ZipFile(path) as archive:
        csv_files = [f for f in archive.infolist() if f.filename.lower().endswith('.csv')]
        if len(csv_files) != 1 or not csv_files[0].file_size:
            raise ValueError(f'Expected one nonempty CSV in {path.name}')
        with archive.open(csv_files[0]) as csv:
            header = csv.readline().decode('utf-8-sig').strip()
    with path.open('rb') as binary:
        digest = hashlib.file_digest(binary, 'sha256').hexdigest()
    return {'path': stored_path(path), 'bytes': path.stat().st_size, 'sha256': digest,
            'csv_member': csv_files[0].filename, 'csv_bytes': csv_files[0].file_size,
            'header': header}


def acquire(job, reuse):
    (source, month), options = job
    name, url = options[0]
    candidates = [parent / filename for filename, _ in options for parent in reuse]
    dest = ROOT / 'data' / 'raw' / source / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    info = {'source': source, 'month': month, 'url': url,
            'catalogue_choices': [u for _, u in options]}
    for path in [dest, *candidates]:
        if path.is_file():
            try:
                return info | inspect_zip(path) | {'status': 'cached' if path == dest else 'reused'}
            except (OSError, ValueError, UnicodeError) as err:
                info['cache_error'] = str(err)
    part = dest.with_suffix('.part')
    last_error = None
    for attempt in range(5):
        try:
            with session() as conn, conn.get(url, stream=True, timeout=(15, 120)) as response:
                response.raise_for_status()
                with part.open('wb') as stream:
                    for chunk in response.iter_content(chunk_size=256 * 1024):
                        if chunk:
                            stream.write(chunk)
                declared = response.headers.get('Content-Length')
                if declared and part.stat().st_size != int(declared):
                    raise ValueError('Content-Length mismatch')
            result = inspect_zip(part)
            part.replace(dest)
            return info | result | {'path': stored_path(dest), 'status': 'downloaded', 'attempts': attempt + 1}
        except Exception as err:
            last_error = err
            part.unlink(missing_ok=True)
            if attempt < 4:
                time.sleep(min(2 ** attempt, 20))
    return info | {'status': 'failed', 'error': f'{type(last_error).__name__}: {last_error}', 'attempts': 5}


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reuse', action='append', default=[], type=Path)
    parser.add_argument('--source', choices=['reporting', 'marketing', 'both'], default='reporting')
    parser.add_argument('--from-month', default='1987-10')
    parser.add_argument('--to-month', default='2026-09')
    parser.add_argument('--workers', type=int, choices=range(1, 5), default=3)
    parser.add_argument('--inventory-only', action='store_true')
    parser.add_argument('--retry-failed', action='store_true',
                        help='Retry only entries marked failed in the acquisition manifest')
    args = parser.parse_args()
    state = ROOT / 'data' / 'manifest'
    entries = catalogue()
    expected = [f'{year}-{month:02d}' for year in range(START[0], END[0] + 1)
                for month in range(1, 13) if START <= (year, month) <= END]
    write_json(state / 'catalogue.json', {
        'url': INDEX, 'target_months': expected,
        'files': [{'source': s, 'month': m, 'options': opts} for (s, m), opts in sorted(entries.items())],
        'missing_reporting': [m for m in expected if ('reporting', m) not in entries],
    })
    if args.inventory_only:
        return
    jobs = [(key, options) for key, options in sorted(entries.items())
            if args.source in ('both', key[0]) and args.from_month <= key[1] <= args.to_month]
    manifest = state / 'acquisition.json'
    old = json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else []
    records = {(r['source'], r['month']): r for r in old}
    if args.retry_failed:
        jobs = [(key, options) for key, options in jobs if records.get(key, {}).get('status') == 'failed']
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for row in pool.map(lambda job: acquire(job, args.reuse), jobs):
            records[row['source'], row['month']] = row
            write_json(manifest, [records[key] for key in sorted(records)])
            print(row['source'], row['month'], row['status'], row.get('bytes', row.get('error', '')), flush=True)
    if any(records[key]['status'] == 'failed' for key, _ in jobs):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
