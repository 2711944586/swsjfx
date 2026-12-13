"""Check vector label collisions at the delivered figure geometry."""

import json
import sys
from pathlib import Path

import fitz

ROOT=Path(__file__).resolve().parents[1]
DELIVERY=ROOT
sys.path.insert(0, str(ROOT / 'src'))
from project_paths import FINAL_REPORT_NAME, REPORTS


def main():
    figures=json.loads((DELIVERY/'docs/audit/figure-registry.json').read_text(encoding='utf-8'))['figures']
    issues=[]
    assets=[(rec['图号'], key, rec[key]) for rec in figures for key in ('PDF','单栏PDF') if rec.get(key)]
    for fid,key,path in assets:
        with fitz.open(DELIVERY/path) as doc:
            page=doc[0]
            spans=[(s['text'],fitz.Rect(s['bbox'])) for b in page.get_text('dict')['blocks']
                   for line in b.get('lines',[]) for s in line['spans'] if s['text'].strip()]
            assert spans,(fid,key)
            for i,(left,a) in enumerate(spans):
                if not page.rect.contains(a):
                    issues.append((fid,key,'outside page',left))
                for right,b in spans[i+1:]:
                    overlap=a&b
                    if min(overlap.width,overlap.height)>1.3 and overlap.get_area()>.27*min(a.get_area(),b.get_area()):
                        issues.append((fid,key,left,right))
    assert not issues,issues
    name=REPORTS/f'{FINAL_REPORT_NAME}.pdf'
    with fitz.open(name) as doc:
        assert 60<=len(doc)<=70,len(doc)
        assert all(page.get_text().strip() for page in doc)
        print(f'PASS {len(figures)} figure slots, {len(assets)-len(figures)} compact variants; {len(doc)} nonblank main-report pages')


if __name__=='__main__':
    main()
