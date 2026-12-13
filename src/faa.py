'''Compare FAA airport enplanement volume with BTS arrival burden on a declared intersection.'''

import hashlib
import json

import pandas as pd
from openpyxl import load_workbook

from acquire import ROOT, write_json
from analyze import OUT
from weather import ICAO, get

CACHE = ROOT / 'data/raw/faa'
BASE = 'https://www.faa.gov/airports/planning_capacity/passenger_allcargo_stats/passenger'


def load(year):
    url = f'{BASE}/arp-cy{year}-all-enplanements.xlsx'
    path = CACHE / f'enplanements-{year}.xlsx'
    get(url,path)
    wb = load_workbook(path,read_only=True,data_only=True)
    try:
        rows = wb.worksheets[0].values
        header = list(next(rows))
        fields = ['Locid','Airport Name',f'CY {year%100} Enplanements',f'CY {(year-1)%100} Enplanements']
        cols = [header.index(col) for col in fields]
        airports = {ident[1:] for ident in ICAO}
        matched = {}
        for row in rows:
            code,name,current,previous = (row[i] for i in cols)
            if code not in airports:
                continue
            if code in matched or not name or not isinstance(current,int) or current <= 0 or not isinstance(previous,int) or previous <= 0:
                raise ValueError(f'Invalid FAA passenger boarding record: {year} {code}')
            matched[code] = {'airport_name':name,'boardings':current,'prior_reported':previous}
        if matched.keys() != airports:
            raise ValueError('FAA and declared airport intersection differs')
    finally:
        wb.close()
    with path.open('rb') as binary:
        digest = hashlib.file_digest(binary,'sha256').hexdigest()
    return matched, {'year':year,'url':url,'sha256':digest,'bytes':path.stat().st_size}


def main():
    CACHE.mkdir(parents=True,exist_ok=True)
    research = json.loads((OUT/'research.json').read_text(encoding='utf-8'))
    months = {r['month'] for r in research['audit'] if r['status']=='passed'}
    airports = pd.DataFrame(research['q1']['airports'])
    results, sources, comparisons = [], [], []
    faa = {}
    for year in (2024,2025):
        faa[year], source = load(year)
        sources.append(source)
        if not {f'{year}-{m:02d}' for m in range(1,13)} <= months:
            comparisons.append({'year':year,'status':'incomplete_bts'})
            continue
        selected = airports[airports.airport.isin(faa[year]) & airports.month.str.startswith(str(year))]
        if selected.groupby('airport').airport_id.nunique().max()!=1:
            raise ValueError('Airport code maps to more than one BTS airport ID in FAA comparison')
        yearly = selected.groupby('airport')[['arrivals','late','minutes']].agg('sum')
        rank = pd.DataFrame.from_dict(faa[year],orient='index').join(yearly,how='left',validate='one_to_one')
        if rank.arrivals.isna().any() or (rank.arrivals<100).any():
            raise ValueError('Incomplete declared airport-year observations')
        for col in ('boardings','minutes'):
            rank[f'{col}_rank'] = rank[col].rank(ascending=False,method='min').astype(int)
        rank['arrival_late_pct'] = 100*rank.late/rank.arrivals
        rho = rank[['boardings','arrivals','minutes','arrival_late_pct']].rank().corr().loc['boardings']
        comparisons.append({'year':year,'status':'passed','airports':len(rank),
            'rank_correlation_with_arrivals':float(rho['arrivals']),
            'rank_correlation_with_late_minutes':float(rho['minutes']),
            'rank_correlation_with_late_rate':float(rho['arrival_late_pct'])})
        rank.index.name = 'airport'
        results.extend(rank.reset_index().assign(year=year).sort_values('boardings_rank').to_dict('records'))
    revisions = [{'airport':a,'published_2024':r['boardings'],'in_2025_workbook':faa[2025][a]['prior_reported']}
                 for a,r in sorted(faa[2024].items()) if r['boardings']!=faa[2025][a]['prior_reported']]
    write_json(OUT/'faa.json',{'snapshot':research['snapshot'],'scope':
        'FAA yearly passenger boardings vs BTS arrivals and late burden; not operations delays, passenger impact, or causal validation.',
        'annual':results,'comparisons':comparisons,'sources':sources,'prior_year_discrepancies':revisions})
    for row in comparisons:
        print(row,flush=True)


if __name__ == '__main__':
    main()
