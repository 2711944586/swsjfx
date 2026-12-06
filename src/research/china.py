"""Ingest the official CAAC publication, without constructing fictitious flight rows."""

import argparse
import csv
import re
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup
import fitz
from openpyxl import load_workbook

from .common import CHINA_RAW, AUDIT, TABLES, MANIFEST, dump, fingerprint, load

SOURCE = 'https://www.caac.gov.cn/XWZX/MHYW/202604/t20260417_230603.html'
BULLETIN = 'https://www.caac.gov.cn/XXGK/XXGK/TJSJ/202604/t20260417_230601.html'
DEFINITIONS = 'https://www.caac.gov.cn/XXGK/XXGK/ZFGW/202406/t20240611_224429.html'
AIRPORTS = 'https://www.caac.gov.cn/PHONE/XXGK_17/XXGK/TJSJ/202602/P020260226360830390937.xlsx'
EFFICIENCY = 'https://www.caac.gov.cn/XXGK/XXGK/ZFGW/202605/P020260507317665694111.pdf'


def archive_attachment(name, url, magic, fetch):
    cache = CHINA_RAW / name
    receipt = cache.with_suffix(cache.suffix + '.json')
    if not cache.is_file():
        if not fetch:
            raise FileNotFoundError(f'{name}: use --attachments --fetch for the two allowlisted documents')
        with requests.get(url, timeout=(10, 70), allow_redirects=False, stream=True) as response:
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError(f'Unexpected HTTP status {response.status_code} for {name}')
            payload = bytearray()
            for block in response.iter_content(chunk_size=65536):
                payload.extend(block)
                if len(payload) > 40_000_000:
                    raise ValueError(f'Size limit exceeded for {name}')
        if not payload.startswith(magic):
            raise ValueError(f'Unexpected response format for {name}; saved nothing')
        cache.parent.mkdir(parents=True, exist_ok=True)
        with cache.open('xb') as f:
            f.write(payload)
        dump(receipt, {'url':url,'sha256':fingerprint(cache),'bytes':cache.stat().st_size,
                       'retrieved_utc':datetime.now(timezone.utc).isoformat()})
    meta = load(receipt)
    if meta['url'] != url or meta['sha256'] != fingerprint(cache):
        raise ValueError(f'Attachment fingerprint mismatch: {name}')
    return cache, meta


def examine_attachments(fetch):
    workbook, book_meta = archive_attachment('caac-airports-2025.xlsx', AIRPORTS, b'PK\x03\x04', fetch)
    pdf, pdf_meta = archive_attachment('caac-efficiency-2025.pdf', EFFICIENCY, b'%PDF-', fetch)
    book = load_workbook(workbook, read_only=True, data_only=True)
    try:
        sheets = [{'title': sheet.title, 'reported_rows': sheet.max_row, 'reported_columns':sheet.max_column}
                  for sheet in book.worksheets]
        airports, totals = parse_airports(book.worksheets[0].values)
    finally:
        book.close()
    TABLES.mkdir(parents=True, exist_ok=True)
    with (TABLES/'china-airports-2025.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=airports[0].keys()); writer.writeheader(); writer.writerows(airports)
    with fitz.open(pdf) as report:
        pages = len(report)
    dump(AUDIT/'china-attachments.json', {'airport_workbook':book_meta | {'sheets':sheets, 'validated_airport_rows':len(airports),
         'reported_totals':totals, 'passenger_count_missing':sum(r['passengers_2025'] is None for r in airports)},
         'efficiency_report':pdf_meta | {'pdf_pages':pages}, 'grain':'aggregate; no microdata'} )


def parse_airports(values):
    rows = list(values)
    if not ('2025年' in rows[0][0] and rows[2][1] == '旅客吞吐量（人次）' and rows[4][0] == '合计'):
        raise ValueError('CAAC workbook headings differ; review the mapping before ingest')
    items = []
    cols = {'passengers_2025':2, 'passengers_2024_as_reported':3, 'cargo_tonnes_2025':6, 'movements_2025':10}
    for row_number, row in enumerate(rows[5:],6):
        if not isinstance(row[1],int):
            continue
        if not row[0] or any(row[i] is not None and (not isinstance(row[i], (int,float)) or row[i]<0) for i in cols.values()):
            raise ValueError(f'Unexpected workbook values at row {row_number}')
        items.append({'airport_name':row[0], 'passenger_rank':row[1], 'source_sheet_row':row_number,
                      **{k:row[i] for k,i in cols.items()}})
    if len({r['airport_name'] for r in items}) != len(items) or len({r['passenger_rank'] for r in items}) != len(items):
        raise ValueError('CAAC airport names and rank must each be unique')
    totals = {k:rows[4][i] for k,i in cols.items()}
    for k in ('passengers_2025','movements_2025'):
        if sum(r[k] for r in items if r[k] is not None)!=totals[k]:
            raise ValueError(f'CAAC sheet totals do not reconcile for {k}')
    return items, totals


def parse(markup):
    soup = BeautifulSoup(markup, 'html.parser')
    for element in soup(['script', 'style']):
        element.decompose()
    text = re.sub(r'\s+', '', soup.get_text(' ', strip=True))
    matches = re.findall(r'2025年，国内客运航班正常率为([\d.]+)%，平均延误时间为([\d.]+)分钟', text)
    if len(set(matches)) != 1:
        raise ValueError('Expected one unambiguous CAAC 2025 domestic passenger series statement; review source.')
    rate, minutes = map(float, matches[0])
    if not (0 <= rate <= 100 and minutes >= 0):
        raise ValueError('Invalid rate or duration')
    return {'year': 2025, 'grain': 'country-year', 'scope': '国内客运航班',
            'normal_rate_pct': rate, 'mean_delay_minutes': minutes,
            'underlying_n': None, 'article': SOURCE, 'bulletin': BULLETIN, 'definitions': DEFINITIONS,
            'comparable_to_bts_arr15': False, 'comparable_to_bts_cancellation': False,
            'microdata_status': 'Not provided by this publication; no tail, schedule, or realized leg links available.'}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fetch', action='store_true', help='Fetch the official CAAC HTML only if the cache is absent')
    ap.add_argument('--attachments', action='store_true', help='Validate two allowlisted CAAC public attachments')
    args = ap.parse_args()
    cache = CHINA_RAW / 'caac-2025.html'
    if not cache.is_file() and args.fetch:
        response = requests.get(SOURCE, timeout=(10, 25), allow_redirects=False)
        response.raise_for_status()
        if response.status_code != 200 or 'html' not in response.headers.get('content-type', '').lower():
            raise ValueError(f'Expected public CAAC HTML; got {response.status_code}')
        parse(response.content.decode('utf-8-sig'))
        cache.parent.mkdir(parents=True, exist_ok=True)
        with cache.open('xb') as f:
            f.write(response.content)
        dump(AUDIT / 'caac-retrieval.json', {'url': SOURCE, 'retrieved_utc': datetime.now(timezone.utc).isoformat(),
             'sha256': fingerprint(cache), 'bytes': cache.stat().st_size})
    if not cache.is_file():
        raise FileNotFoundError('CAAC cache missing: rerun with --fetch; do not use placeholder values.')
    result = parse(cache.read_text(encoding='utf-8-sig'))
    receipt = AUDIT / 'caac-retrieval.json'
    if receipt.is_file() and fingerprint(cache) != load(receipt)['sha256']:
        raise ValueError('CAAC HTML differs from recorded download.')
    dump(AUDIT / 'china-summary.json', result | {'raw_sha256': fingerprint(cache)})
    print(f"CAAC {result['year']}: {result['normal_rate_pct']}%; source-native minutes {result['mean_delay_minutes']}; no denominator supplied in article")
    if args.attachments:
        examine_attachments(args.fetch)
    manifest = {'status':'official aggregates only','flight_level_rows':None,'flight_level_reason':'No authorized flight-level feed',
                'source_native_outputs':{'national':result | {'retrieval':load(receipt) if receipt.is_file() else None},
                     'attachments':load(AUDIT/'china-attachments.json') if args.attachments else None},
                'not_collected':[
                    {'name':'Airport public flight status', 'url':'https://www.shanghaiairport.com/', 'reason':'History and automation authorization unverified'},
                    {'name':'FlightAware AeroAPI', 'url':'https://www.flightaware.com/commercial/aeroapi/', 'reason':'No API license or credentials'},
                    {'name':'OpenSky Network', 'url':'https://opensky-network.org/', 'reason':'No access agreement or evidence of complete China operations coverage'}],
                'access':'Ordinary GET for exact public published documents, no redirects/authentication; not an unrestricted scraping grant',
                'documentation':'docs/china_flight_data/README.md'}
    dump(MANIFEST/'china_sources.json',manifest)


if __name__ == '__main__':
    main()
