"""Verify live BTS archive hashes, members, headers and CRC without extracting files."""

import csv
import hashlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from zipfile import ZipFile

from .common import AUDIT, MANIFEST, ROOT, dump, fingerprint, load


def inspect(source):
    receipt={k:source.get(k) for k in ('source','month','path','attempts','status')}
    if source.get('status')!='downloaded':
        return receipt | {'verification':'not_downloaded'}
    path=(ROOT/source['path']).resolve()
    try:
        if not path.is_relative_to(ROOT/'data'/'raw'):
            raise ValueError('Unexpected archive location')
        digest=fingerprint(path)
        observed=path.stat().st_size
        if digest!=source['sha256'] or observed!=source['bytes']:
            raise ValueError('Live archive hash or length differs from receipt')
        with ZipFile(path) as z:
            members=[f for f in z.infolist() if f.filename.lower().endswith('.csv') and not f.is_dir()]
            if len(members)!=1 or members[0].filename!=source['csv_member'] or members[0].file_size!=source['csv_bytes']:
                raise ValueError('Live CSV archive member does not match receipt')
            with z.open(members[0]) as member:
                header=member.readline(65537).decode('utf-8-sig').strip()
            if len(header)>65536 or header!=source['header']:
                raise ValueError('CSV header does not match receipt')
            bad=z.testzip()
            if bad is not None:
                raise ValueError(f'CRC mismatch for {bad}')
        columns=next(csv.reader([header]))
        return receipt | {'verification':'validated','compressed_bytes':observed,'csv_bytes':members[0].file_size,
            'sha256':digest,'fields':[c for c in columns if c], 'header_sha256':hashlib.sha256(header.encode()).hexdigest()}
    except Exception as error:
        return receipt | {'verification':'failed','error':f'{type(error).__name__}: {error}'}


def main():
    sources=load(MANIFEST/'acquisition.json')
    rows=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for r in pool.map(inspect,sources):
            rows.append(r)
            if len(rows)%50==0:
                print(f'Scanned {len(rows)}/{len(sources)} BTS archives',flush=True)
    valid=[r for r in rows if r['verification']=='validated']
    summary={'assets':len(rows),'validated':len(valid),
             'sha256_duplicate_assets':{k:v for k,v in Counter(r['sha256'] for r in valid).items() if v>1},
             'header_variants':dict(Counter(r['header_sha256'] for r in valid)),
             'states':dict(Counter(r['verification'] for r in rows)),
             'scope':'Available archives on the existing acquisition manifest; not all calendar months or historical network requests.'}
    dump(AUDIT/'archive-verification.json',{'summary':summary, 'files':rows})
    print(summary,flush=True)
    if any(r['verification']=='failed' for r in rows):
        raise SystemExit(2)


if __name__ == '__main__':
    main()
