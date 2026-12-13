'''Verify numerical reconciliation and all release references for a real snapshot.'''

import json
import csv
import argparse
import math
import re
import sys
from collections import defaultdict
from pathlib import Path
import hashlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from project_paths import EVIDENCE, REGISTRY, SITE, DATA, REPORTS, REPORT_NAMES


def read(name):
    return json.loads((EVIDENCE / name).read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publication',action='store_true',help=argparse.SUPPRESS)
    parser.add_argument('--site', action='store_true', help='Also verify the generated offline site')
    args = parser.parse_args()
    research, turns, t100, faa, opsnet = map(read, ['research.json', 'turns.json', 't100.json', 'faa.json', 'opsnet.json'])
    marketing = read('marketing.json')
    key = research['snapshot']
    assert key == turns['snapshot'] == t100['snapshot'] == faa['snapshot'] == opsnet['snapshot'] == marketing['snapshot']
    assert len(set(research['target_months'])) == 468
    assert len(set(r['month'] for r in research['audit'])) == len(research['audit'])
    valid = {r['month']:r for r in research['audit'] if r['status']=='passed'}
    legacy = research['legacy']['coverage']
    if legacy:
        assert len(research['legacy']['overlap'])==24
        assert all(r['matches'] and not any(r['differences'].values()) for r in research['legacy']['overlap'])
    assert len({r['month'] for r in legacy})==len(legacy)
    assert all(r['source']=='asa' and r['month'] not in valid and r['month'] in research['target_months'] for r in legacy)
    assert all(0 <= r['arrivals_late'] <= r['arrivals'] <= r['records']-r['cancellations']-r['diversions'] for r in legacy)
    assert all(r['wrong_month']==r['bad_status']==r['missing_ids']==0 for r in valid.values())
    assert all(0 <= r.get('ambiguous_status',0) <= max(1, math.ceil(r['records']*1e-5)) for r in valid.values())
    assert all(r['arrivals'] + r['arrival_missing'] + r['cancellations'] + r['diversions'] + r.get('ambiguous_status',0) == r['records'] for r in valid.values())
    airport = defaultdict(lambda: [0]*6)
    for r in research['q1']['airports']:
        assert 0 <= r['late'] <= r['arrivals'] <= r['flights']
        assert r['late_60'] <= r['late']
        count = airport[r['month']]
        for i,col in enumerate(('flights','arrivals','late','cancelled','diverted','ambiguous_status')):
            count[i] += r[col]
    for month,row in valid.items():
        assert (airport[month] == [row[c] for c in ('records','arrivals','arrivals_late','cancellations','diversions','ambiguous_status')])
    assert sum(r['records'] for r in valid.values())==sum(r['flights'] for r in research['q1']['airports'])
    bands=research['q1']['arrival_bands']
    assert len(bands)==6 and len({r['band'] for r in bands})==6
    assert sum(r['flights'] for r in bands)==sum(r['arrivals'] for r in valid.values())
    assert sum(r['records'] for r in research['q1']['weekday'])==sum(r['records'] for r in valid.values())
    assert sum(r['cancellations'] for r in valid.values())==sum(r['flights'] for r in research['q1']['cancellation_codes'])
    causes=research['q1']['delay_causes']
    assert all(0<=causes[k] for k in ('carrier','weather','nas','security','late_aircraft'))
    assert all(causes[f'{key}_n']<=causes['late_arrivals'] for key in ('carrier','weather','nas','security','late_aircraft'))
    for g in research['q3']:
        for r in g['monthly']:
            assert 0 < r['k'] <= r['candidates'] and r['observed_candidates'] <= r['candidates']
            assert all(r[k] is None or 0 <= r[k] <= 1 for k in ('model','volume','historical','ridge_minutes','historical_minutes'))
        interval=g.get('aligned_month_ci_pp')
        if interval:
            assert interval[0]<=g['aligned_minus_volume_pp']<=interval[1] or interval[0]<=0<=interval[1]
    for r in turns['coverage']:
        assert r['reporting_records'] == valid[r['month']]['records']
        assert 0 <= r['placebo_edges'] <= r['edges'] <= r['reporting_records']
    wx = turns.get('weather', {})
    assert 0 <= wx.get('covered', 0) <= wx.get('station_edge_candidates', 0)
    if wx:
        assert sum(r['covered'] for r in wx['strata'])==wx['covered']
        assert sum(r['edges'] for r in wx['by_year'])==wx['station_edge_candidates']
        assert sum(r['covered'] for r in wx['by_year'])==wx['covered']
        assert all(sum(r['quality_counts'].values())==r['count'] for r in wx['sources']['files']
                   if r['product']=='GHCNh' and r['status']=='passed')
        assert {r['year'] for r in wx['by_year']}=={'2024','2025','2026'}
        assert all(r['quality_tier'] in {'isd_flagged','ghcn_flagged','ghcn_unflagged'} for r in wx['strata'])
    for month in turns['replay']:
        groups = defaultdict(list)
        for row in month['scenarios']:
            assert 0 <= row['proxy'] <= row['inserted']
            if row['efficiency']==0:
                assert row['proxy']==0
            groups[(row['budget_per_100'],row['efficiency'])].append(row)
        for rows in groups.values():
            assert len({r['strategy'] for r in rows})==3
            assert len({(r['eligible'],r['inserted']) for r in rows})==1
    for row in t100['comparison']:
        for source in ('bts','t100'):
            assert (row[f'{source}_common'] or 0) <= (row[f'{source}_all'] or 0)
        if not row['common_pairs']:
            assert row['correlation'] is None
    case = defaultdict(list)
    for r in turns.get('stress_replay',[]):
        assert 0<=r['proxy']<=r['inserted']*r['efficiency']+1e-8
        assert r['inserted']==min(r['requested'],5*r['capacity_blocks'])
        case[r['month'],r['cap_pct'],r['efficiency']].append(r)
    for rows in case.values():
        assert len({r['strategy'] for r in rows})==4
        assert len({(r['eligible'],r['capacity_blocks'],r['requested'],r['inserted']) for r in rows})==1
    airports = defaultdict(lambda: [0,0,0])
    for r in research['q1']['airports']:
        key_airport = int(r['month'][:4]),r['airport']
        for i,k in enumerate(('arrivals','late','minutes')):
            airports[key_airport][i] += r[k]
    for r in faa['annual']:
        assert airports[r['year'],r['airport']] == [r[k] for k in ('arrivals','late','minutes')]
        assert abs(r['arrival_late_pct']-100*r['late']/r['arrivals']) < 1e-10
    assert opsnet['status']=='passed' and opsnet['period']==['2024-01','2025-12']
    assert marketing.get('status')=='complete' and len(marketing['months'])==105 and all(r['status']=='passed' for r in marketing['months'])
    assert sum(r['reporting_rows'] for r in marketing['months'])>0
    assert len(opsnet['panel'])==288 and opsnet['metrics']['airport_months']==288
    assert opsnet['metrics']['airports']==12
    assert {r['airport'] for r in opsnet['panel']}=={'ATL','DFW','ORD','DEN','CLT','LAX','JFK','EWR','SFO','MIA','SEA','LGA'}
    assert len({(r['month'],r['airport']) for r in opsnet['panel']})==288
    assert all(r['operations']>0 and 0<=r['occurred_at_delays'] for r in opsnet['panel'])
    assert all(0<=r['departure_late']<=r['departures'] for r in opsnet['panel'])
    assert -1<=opsnet['metrics']['within_airport_pearson_after_monthly_airport_demeaning']<=1
    ci=opsnet['metrics']['within_airport_cluster_bootstrap_95_ci']
    assert len(ci)==2 and ci[0]<=ci[1]
    assert opsnet['sources'][0]['raw_sha256'] and opsnet['sources'][0]['query']
    for r in faa['comparisons']:
        if r['status']=='passed':
            assert r['airports']==sum(k['year']==r['year'] for k in faa['annual'])==12
    if args.site:
        verify_site(key, valid, legacy, faa, opsnet, marketing)
    verify_publication(key)
    ai=read('ai-check.json')
    assert len(ai['tests'])==86 and all(r['passes'] and r['result']['snapshot']==key for r in ai['tests'])
    review=read('ai-review.json')
    assert review['snapshot']==key and review['status'] in {'stable_local_review','deterministic_fallback'}
    print(f'PASS {key}: {len(valid)} BTS + {len(legacy)} ASA months, {len(opsnet["panel"])} airport-months, publications' + (', offline site' if args.site else ''))


def verify_site(key, valid, legacy, faa, opsnet, marketing):
    site=SITE
    for file in ('research.json','turns.json','t100.json','faa.json','opsnet.json','marketing.json','ai-review.json'):
        assert (EVIDENCE/file).read_bytes() == (site/file).read_bytes()
    html=(site/'index.html').read_text(encoding='utf-8')
    embedded=json.loads(re.search(r'^const DATA = (.+);$',html,re.M)[1])
    assert embedded['snapshot']==key and len(embedded['audit'])==len(valid)
    assert embedded['flight_count']==sum(r['records'] for r in valid.values())
    assert embedded['legacy']['coverage']==legacy and embedded['faa']==faa
    assert embedded['archive_count']==embedded['flight_count']+sum(r['records'] for r in legacy)
    assert embedded['opsnet']==opsnet and embedded['marketing']==marketing


def verify_publication(key):
    release=ROOT
    audit=REGISTRY
    registry=json.loads((audit/'figure-registry.json').read_text(encoding='utf-8'))
    trace=json.loads((audit/'traceability.json').read_text(encoding='utf-8'))
    assert registry['snapshot']==trace['当前快照']==key
    figures={r['图号']:r for r in registry['figures']}
    assert len(registry['figures'])==len(figures)==64
    research, turns = read('research.json'), read('turns.json')
    audit = {r['month']:r for r in research['audit'] if r['status']=='passed'}
    distribution, chains, weather, storm = map(read, ['flight-distributions.json','turn-distributions.json','weather-overlap.json','storm-events.json'])
    assert all(r['snapshot']==key for r in (distribution,chains,weather,storm))
    assert sum(r['flights'] for r in distribution['arrival_delay'])==sum(r['arrivals'] for r in audit.values())
    assert all(r['fixed_n']<=r['full_n']==audit[r['month']]['records'] for r in distribution['volume'])
    for r in chains['retention']:
        assert r['records']==sum(r[k] for k in ('edges','no_tail','clock_scope','time_failed','cancelled','diverted','other'))
    assert sum(r['chain_edges']*r['chains'] for r in chains['chains'] if r['kind']=='length')==sum(r['edges'] for r in turns['coverage'])
    n=sum(r['pairs'] for r in weather['stations'])
    assert n>0 and all(sum(r['pairs'] for r in weather['distributions'] if r['metric']==m)==n for m in ['wind_diff_ms','vis_diff_m'])
    assert len({(r['airport'],r['event_id']) for r in storm['events']})==len(storm['events'])
    assert all(0<=r['km']<=50 for r in storm['events'])
    assert len(storm['alignment'])==19
    with (release/figures['F46']['源数据']).open(encoding='utf-8-sig',newline='') as stream:
        noaa=next(r for r in csv.DictReader(stream) if r['来源对照']=='GHCNh × ISD')
        assert float(noaa['支持量'])==n and noaa['取得对照']=='True'
    with (release/figures['F33']['源数据']).open(encoding='utf-8-sig',newline='') as stream:
        assert {r['baseline'] for r in csv.DictReader(stream)}=={'uniform'}
    required={f'{letter}{i:02d}' for letter,n in [('F',48),('W',32),('R',6),('EC',4),('XV',3),('U',8),('D',9)] for i in range(1,n+1)}|{'H1','H2','H3'}
    requirements={r['要求编号']:r for r in trace['requirements']}
    assert required<=set(requirements), required-set(requirements)
    for fid, rec in figures.items():
        assert all((release/rec[field]).stat().st_size>0 for field in ('PDF','PNG','SVG','源数据'))
        if fid.startswith('F'):
            assert requirements[fid]['执行状态']==rec['状态'], fid
    manifest=DATA/'research'/'audit'/'publication.json'
    edition=manifest.with_name('edition-publication.json')
    if edition.is_file():
        manifest=edition
    if manifest.is_file():
        build=json.loads(manifest.read_text(encoding='utf-8'))
        assert build['snapshot']==key
        assert [r['name'] for r in build['pdfs']]==list(REPORT_NAMES)
        public_manifest = REGISTRY / 'public-reports.json'
        public_hashes = json.loads(public_manifest.read_text(encoding='utf-8'))['sha256'] if public_manifest.is_file() else {}
        for r in build['pdfs']:
            path=REPORTS/f"{r['name']}.pdf"
            assert r['path']==path.relative_to(ROOT).as_posix()
            with path.open('rb') as pdf:
                assert hashlib.file_digest(pdf,'sha256').hexdigest() in {r['sha256'], public_hashes.get(r['path'])}, path


if __name__ == '__main__':
    main()
