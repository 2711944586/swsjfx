"""Recompute publication distributions from the frozen reporting archives."""

import json

import duckdb
import pandas as pd

from acquire import ROOT, write_json
from analyze import OUT, rows


def main():
    research = json.loads((OUT / 'research.json').read_text(encoding='utf-8'))
    frozen = {a['month']: a for a in research['audit'] if a['status'] == 'passed'}
    audit = {a['month']: a for a in json.loads((ROOT / 'data/manifest/audit.json').read_text(encoding='utf-8'))}
    months = sorted(frozen)
    if any(audit[m]['sha256'] != frozen[m]['sha256'] or audit[m]['status'] != 'passed' for m in months):
        raise ValueError('Reporting manifest differs from the frozen snapshot')

    def params(selected):
        return {'files': [str(ROOT / audit[m]['path']) for m in selected]}

    with duckdb.connect() as conn:
        conn.execute('set threads=6')
        recent = [m for m in months if m >= '2018-01']
        comp = pd.DataFrame(rows(conn, '''
            select strftime(FlightDate,'%Y-%m') as month, DOT_ID_Reporting_Airline as carrier, count(*) as flights
            from read_parquet($files) group by all order by month, carrier
        ''', params(recent)))
        if comp.empty or comp.groupby('month').flights.sum().to_dict() != {m:frozen[m]['records'] for m in recent}:
            raise ValueError('Carrier counts do not reconcile')
        common = sorted(int(c) for c,n in comp.dropna(subset=['carrier']).groupby('carrier').month.nunique().items() if n == len(recent))
        base = [m for m in recent if m.startswith('2019-')]
        if not common or len(base) != 12:
            raise ValueError('No common carriers or complete 2019 base')
        fixed = comp[comp.carrier.isin(common)].groupby('month').flights.sum()
        total = comp.groupby('month').flights.sum()
        volume = pd.DataFrame({'full_n':total,'fixed_n':fixed}).reset_index()
        for key in ('full','fixed'):
            col = f'{key}_n'
            volume[f'{key}_index'] = 100 * volume[col] / volume[volume.month.isin(base)][col].mean()
        conn.execute('''create temp table airport_tiers as
            with airport_volume as (
                select DestAirportID as airport, count(*) as n
                from read_parquet($files) where DestAirportID is not null group by 1
            ) select airport, ntile(3) over (order by n, airport) as tier from airport_volume
        ''', params(months))
        histogram = rows(conn, '''
            select coalesce(tier,0) as tier, ArrDelay as delay, count(*) as flights
            from read_parquet($files) left join airport_tiers on DestAirportID=airport
            where Cancelled=0 and Diverted=0 and ArrDelay is not null
            group by tier, delay order by 1,2
        ''', params(months))
        tiers = rows(conn, 'select tier,count(*) as airports from airport_tiers group by 1 order by 1', {})
    if sum(r['flights'] for r in histogram) != sum(a['arrivals'] for a in frozen.values()):
        raise ValueError('Delay distribution disagrees with audited arrival denominators')
    write_json(OUT / 'flight-distributions.json', {'snapshot':research['snapshot'],'months':len(months),
        'volume':volume.to_dict('records'),'common_carriers':common,'base_year':2019,
        'arrival_delay':histogram,'airport_tiers':tiers})
    print(f'{len(recent)} volume months, {len(common)} common carriers; {sum(r["flights"] for r in histogram):,} valid arrivals')


if __name__ == '__main__':
    main()
