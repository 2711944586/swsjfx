"""Audit same-aircraft selection and export aggregate-only turn distributions."""

import json

import airportsdata
import duckdb
import pandas as pd

from acquire import ROOT, write_json
from analyze import OUT, rows
from turns import SQL, clocks


ADJACENCY = SQL.split('), edges as (', 1)[0].replace(
    'lag(arr) over w prior_arr', 'lag(dep) over w prior_dep, lag(arr) over w prior_arr') + ')'

SQL_AUDIT = ADJACENCY + '''
, scoped as (
    select OriginAirportID as airport, Tail_Number as tail, dep, prior_dep, prior_delay, depdelay,
      case when Cancelled=1 then 'cancelled'
           when Diverted=1 then 'diverted'
           when not coalesce(time_ok,false) then 'time'
           when not coalesce(prior_ok and prior_dest=OriginAirportID
                 and prior_actual_arr<=actual_dep and date_diff('minute',prior_arr,dep) between 20 and 240
                 and day(dep_wall) between 3 and day(last_day(dep_wall))-2,false) then 'other'
           else 'edge' end as stage
    from adjacency where strftime(dep_wall,'%Y-%m')=$month
), adjacent_edges as (
    select *, case when lag(dep) over (partition by kind,tail order by dep)=prior_dep then 0 else 1 end as start
    from (select *, 'length' as kind from scoped where stage='edge'
          union all select *, 'late_length' as kind from scoped
                    where stage='edge' and prior_delay>=15 and depdelay>=15)
), runs as (
    select *, sum(start) over (partition by kind,tail order by dep) as run from adjacent_edges
), lengths as (
    select kind,count(*) as edges from runs group by kind,tail,run
), baseline as (
    select OriginAirportID as airport, count(*) as records,
           count(*) filter (where nullif(trim(Tail_Number),'') is null) as no_tail
    from read_parquet($file) group by 1
), selection as (
    select airport, count(*) as scoped_n, count(*) filter (where stage='time') as time_failed,
       count(*) filter (where stage='cancelled') as cancelled, count(*) filter (where stage='diverted') as diverted,
       count(*) filter (where stage='other') as other, count(*) filter (where stage='edge') as edges
    from scoped group by 1
)
select 'retention' as type, airport as key, records as n, no_tail, scoped_n, time_failed, cancelled, diverted, other, edges
from baseline left join selection using (airport)
union all select kind, edges, count(*), null, null, null, null, null, null, null from lengths group by kind,edges
'''


def main():
    research = json.loads((OUT/'research.json').read_text(encoding='utf-8'))
    turns = json.loads((OUT/'turns.json').read_text(encoding='utf-8'))
    if turns['snapshot'] != research['snapshot']:
        raise ValueError('Snapshot mismatch')
    monthly = {r['month']:r for r in turns['coverage']}
    frozen = {a['month']:a for a in research['audit'] if a['status']=='passed'}
    audit = {a['month']:a for a in json.loads((ROOT/'data/manifest/audit.json').read_text(encoding='utf-8'))}
    zones = pd.DataFrame([{'code':c,'tz':r['tz']} for c,r in airportsdata.load('IATA').items()
                         if r['tz'] and r['country'] in {'US','PR','VI','GU','AS','MP'}])
    ret, run = [], []
    with duckdb.connect() as conn:
        conn.execute("set threads=6; set timezone='UTC'")
        conn.register('airport_zones',zones)
        for month, expected in monthly.items():
            a = audit[month]
            if a['sha256'] != frozen[month]['sha256'] or a['status'] != 'passed':
                raise ValueError(f'Source drift: {month}')
            utc, local = clocks(month, sorted(set(zones.tz)))
            conn.register('utc_clock',utc)
            conn.register('local_clock',local)
            data = rows(conn,SQL_AUDIT,{'file':str(ROOT / a['path']),'month':month})
            m_ret = [r for r in data if r['type']=='retention']
            m_run = [r for r in data if r['type']=='length']
            if (sum(r['n'] for r in m_ret) != a['records'] or
                sum(r['edges'] or 0 for r in m_ret) != expected['edges'] or
                sum(r['key']*r['n'] for r in m_run) != expected['edges']):
                raise ValueError(f'Selection/length totals differ from frozen edges: {month}')
            ret.extend(dict(r,month=month) for r in m_ret)
            run.extend({'month':month,'kind':r['type'],'chain_edges':r['key'],'chains':r['n']}
                       for r in data if r['type'] in {'length','late_length'})
            print(month, f'{expected["edges"]:,} edges',flush=True)
    f = pd.DataFrame(ret).rename(columns={'key':'airport','n':'records'}).drop(columns=['type'])
    for metric in ['scoped_n','time_failed','cancelled','diverted','other','edges']:
        f[metric] = f[metric].fillna(0).astype(int)  # Absent grouped counts are structural zero.
    f['clock_scope'] = f.records-f.no_tail-f.scoped_n
    airports = f.groupby('airport').records.sum().sort_values()
    f['tier'] = f.airport.map(pd.qcut(airports.rank(method='first'),3,labels=[1,2,3])).astype('Int64').fillna(0)
    bins = ['edges','no_tail','clock_scope','time_failed','cancelled','diverted','other']
    if (f[bins] < 0).any().any() or not f[bins].sum(axis=1).eq(f.records).all():
        raise ValueError('Selection states do not partition the original reporting records')
    grouped = f.groupby(['tier','month'])[['records']+bins].sum().reset_index()
    write_json(OUT/'turn-distributions.json',{'snapshot':research['snapshot'],'retention':grouped.to_dict('records'),'chains':run})


if __name__ == '__main__':
    main()
