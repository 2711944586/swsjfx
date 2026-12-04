"""Build the offline dashboard and GitHub Pages package from one evidence freeze."""

import csv
import math
import json
import re
import shutil
from collections import defaultdict
from pathlib import Path

import airportsdata
import plotly

from project_paths import ROOT, DELIVERY, SITE, REGISTRY as REGISTRY_DIR
from analyze import OUT
from evidence_snapshot import load


PUBLIC = SITE
REGISTRY = REGISTRY_DIR / 'figure-registry.json'


def js(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(',', ':')).replace('<', '\\u003c')


def scalar(s):
    if s == '':
        return None
    if re.fullmatch(r'-?(0|[1-9]\d*)',s):
        return int(s)
    if re.fullmatch(r'-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?',s):
        n=float(s)
        return n if math.isfinite(n) else None
    return s


def scenario_rows(audit):
    expected = {r['month']: r['records'] for r in audit}
    totals, buckets = defaultdict(int), defaultdict(list)
    with (OUT / 'scenario-monthly.csv').open(encoding='utf-8', newline='') as stream:
        for r in csv.DictReader(stream):
            year, month = r['month'].split('-')
            n = int(r['flights'])
            totals[r['month']] += n
            buckets[year].append([int(month), r['airport'], int(r['carrier']), int(r['daypart']),
                                  n, int(r['valid']), int(r['late']), float(r['minutes'])])
    if set(expected) != set(totals) or any(totals[m] > n for m, n in expected.items()):
        raise ValueError('Scenario export does not reconcile to the selected snapshot')
    return buckets


def main():
    data = load()
    data['q1'].pop('departures', None)
    storm_path=OUT/'storm-events.json'
    storm=json.loads(storm_path.read_text(encoding='utf-8')) if storm_path.is_file() else {}
    if storm.get('snapshot') == data['snapshot']:
        data['storm_events']=storm
    for r in data['audit']:
        r.pop('path', None)
    registry = json.loads(REGISTRY.read_text(encoding='utf-8'))
    if registry['snapshot'] != data['snapshot']:
        raise ValueError('Figure registry belongs to a different snapshot')
    figures = []
    scenarios = scenario_rows(data['audit'])
    for out in (PUBLIC,):
        out.mkdir(parents=True, exist_ok=True)
        (out / 'figures').mkdir(exist_ok=True)
        (out / 'assets').mkdir(exist_ok=True)
        (out / 'figure-data').mkdir(exist_ok=True)
        shutil.copy2(ROOT/'web/figure-workbench.js',out/'assets/figure-workbench.js')
        shutil.copy2(Path(plotly.__file__).parent/'package_data/plotly.min.js',out/'assets/plotly.min.js')
        (out / '.nojekyll').touch()
        (out/'scenarios').mkdir(exist_ok=True)
        for year, rows in scenarios.items():
            if not re.fullmatch(r'\d{4}',year):
                raise ValueError(f'Invalid scenario year: {year}')
            (out/'scenarios'/f'{year}.js').write_text(f'window.loadFlightScenario({js(year)},{js(rows)});\n',encoding='utf-8')
        expected = {f"{f['图号']}.{ext}" for f in registry['figures'] if f['状态']!='数据不可得/尚未执行'
                    for ext in ('svg','csv')}
        for stale in (out/'figures').iterdir():
            if stale.name not in expected and re.fullmatch(r'[FG]\d{2}\.(png|svg|csv)',stale.name):
                stale.unlink()
        for name in ('research.json','turns.json','faa.json','opsnet.json','t100.json','marketing.json','ranking-diagnostics.json','ai-review.json'):
            src = OUT / name
            if src.is_file():
                obj = json.loads(src.read_text(encoding='utf-8')) if name == 'ranking-diagnostics.json' else None
                if obj is None or obj['snapshot'] == data['snapshot']:
                    shutil.copy2(src, out / name)
    for f in registry['figures']:
        fid = f['图号']
        item = {'id': fid, 'title': f['图名'], 'status': f['状态'], 'source': f['来源'], 'limit': f['限制']}
        if f['状态'] != '数据不可得/尚未执行':
            for key, field, suffix in (('vector','SVG','svg'),('csv','源数据','csv')):
                src = DELIVERY / f[field]
                path = Path('figures') / f'{fid}.{suffix}'
                shutil.copy2(src, PUBLIC / path)
                item[key] = path.as_posix()
            with (DELIVERY/f['源数据']).open(encoding='utf-8-sig',newline='') as stream:
                reader=csv.reader(stream); columns=next(reader)
                rows=[[scalar(s) for s in row] for row in reader]
            item['rows']=len(rows)
            (PUBLIC/'figure-data'/f'{fid}.js').write_text(
                'window.registerFigure('+','.join(map(js,(data['snapshot'],fid,columns,rows)))+');\n',encoding='utf-8')
        figures.append(item)
    for path in (PUBLIC/'figure-data').glob('*.js'):
        if re.fullmatch(r'[FG]\d{2}\.js',path.name) and not any(i['id']==path.stem and 'rows' in i for i in figures):
            path.unlink()
    template = (ROOT / 'web' / 'index.html').read_text(encoding='utf-8')
    codes = {r[k] for r in data['q1']['routes'] for k in ('origin','destination')}
    coordinates = {code:[r['lon'],r['lat']] for code,r in airportsdata.load('IATA').items() if code in codes}
    hex_path = OUT/'turn-density-hex.json'
    density = json.loads(hex_path.read_text(encoding='utf-8')) if hex_path.is_file() else {}
    if density.get('snapshot') != data['snapshot']:
        density = {}
    page = (template.replace('/* SNAPSHOT */ null', js(data))
            .replace('/* SCENARIO CUBE */ null', js(sorted(scenarios,reverse=True)))
            .replace('/* TURN HEX */ null', js(density or None))
            .replace('/* ROUTE MAP */ {}', js(coordinates))
            .replace('/* FIGURE REGISTRY */ []', js(figures)))
    for out in (PUBLIC,):
        index = out / 'index.html'
        index.write_text(page, encoding='utf-8')
        if index.stat().st_size >= 95_000_000:
            raise ValueError('Offline page exceeds the publication file-size budget')
    print(f'{data["snapshot"]}: {sum(map(len,scenarios.values())):,} scenario-months, {len(figures)} figure entries')


if __name__ == '__main__':
    main()
