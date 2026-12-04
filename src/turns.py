'''Conservative same-aircraft rotation reconstruction and equal-minute replay.'''

import hashlib
import json

import airportsdata
import duckdb
import numpy as np
import pandas as pd

from acquire import ROOT, write_json
from analyze import OUT, rows

SQL = '''
with coded as (
  select *, try_cast(CRSDepTime as int) dt, try_cast(CRSArrTime as int) sat,
      try_cast(DepTime as int) adt, try_cast(ArrTime as int) aat,
      z1.tz oz, z2.tz dz
  from read_parquet($file) f
  left join airport_zones z1 on f.Origin=z1.code
  left join airport_zones z2 on f.Dest=z2.code
  where nullif(trim(Tail_Number),'') is not null
), local_plan as (
  select *, FlightDate + (dt//100*60+dt%100) * interval 1 minute as dep_wall
  from coded where dt between 0 and 2400 and dt%100<60 and oz is not null
), schedule as (
  select *, dep_wall - origin_offset.delta * interval 1 minute as dep,
         count(*) over (partition by Tail_Number,dep_wall - origin_offset.delta * interval 1 minute) as ties
  from local_plan join local_clock origin_offset
    on oz=origin_offset.tz and time_bucket(interval 15 minute,dep_wall)=origin_offset.wall
), timed as (
  select *, dep + CRSElapsedTime * interval 1 minute as arr,
      dep + DepDelay * interval 1 minute as actual_dep,
      dep + (CRSElapsedTime+ArrDelay)* interval 1 minute as actual_arr
  from schedule
), checked as (
  select *,
    (ties=1 and Cancelled=0 and Diverted=0
     and sat between 0 and 2400 and sat%100<60 and aat between 0 and 2400 and aat%100<60
     and dz is not null and CRSElapsedTime>0
     and strftime(arr + da.delta * interval 1 minute,'%H%M')::int=sat%2400
     and strftime(actual_arr + daa.delta * interval 1 minute,'%H%M')::int=aat%2400
     and strftime(actual_dep + oda.delta * interval 1 minute,'%H%M')::int=adt%2400
     and abs(date_diff('minute',actual_dep,actual_arr)-ActualElapsedTime)<=1) as time_ok
  from timed
  left join utc_clock da on da.tz=dz and da.utc=time_bucket(interval 15 minute,arr)
  left join utc_clock daa on daa.tz=dz and daa.utc=time_bucket(interval 15 minute,actual_arr)
  left join utc_clock oda on oda.tz=oz and oda.utc=time_bucket(interval 15 minute,actual_dep)
), adjacency as (
  select *, lag(DestAirportID) over w prior_dest,
         lag(OriginAirportID) over w prior_origin,
         lag(DOT_ID_Reporting_Airline) over w prior_carrier,
         lag(arr) over w prior_arr, lag(actual_arr) over w prior_actual_arr,
         lag(ArrDelay) over w prior_delay, lag(time_ok) over w prior_ok
  from checked window w as (partition by Tail_Number order by dep,FlightDate,OriginAirportID,DestAirportID,
                                            DOT_ID_Reporting_Airline,Flight_Number_Reporting_Airline)
), edges as (
  select Tail_Number as tail,OriginAirportID as airport, Origin as iata,
         DOT_ID_Reporting_Airline as carrier, dep_wall::date as operating_day,
         prior_origin as inbound_origin, DestAirportID as outbound_dest, prior_carrier as inbound_carrier,
         (dt%2400)//400 as daypart, dep, prior_delay,
         greatest(0,DepDelay) as dep_delay,
         date_diff('minute',prior_arr,dep) as gap
  from adjacency where time_ok and prior_ok and prior_dest=OriginAirportID
    and prior_actual_arr<=actual_dep and date_diff('minute',prior_arr,dep) between 20 and 240
    and strftime(dep_wall,'%Y-%m')=$month
    and day(dep_wall) between 3 and day(last_day(dep_wall))-2
), paired as (
  select *, coalesce(lead(tail) over w,first_value(tail) over w) as placebo_tail,
          coalesce(lead(dep_delay) over w,first_value(dep_delay) over w) as placebo_delay
  from edges window w as (partition by airport, carrier, operating_day, daypart, gap//30
                          order by hash(tail,dep),dep,tail)
)
select airport,iata,carrier,daypart,operating_day,dep as scheduled_utc,prior_delay,dep_delay,gap,
       inbound_origin, outbound_dest, inbound_carrier,
       case when tail<>placebo_tail then placebo_delay end as placebo
from paired
'''


def mechanics(edges):
    data = edges[edges.placebo.notna()].copy()
    if data.empty:
        return []
    data['short'] = np.where(data.gap < 60, '20–59', '60–240')
    data['late_upstream'] = data.prior_delay >= 15
    data['same'] = data.dep_delay >= 15
    data['other'] = data.placebo >= 15
    data['week'] = pd.to_datetime(data.operating_day).dt.to_period('W').astype(str)
    results = []
    for band, subset in [('all', data), *list(data.groupby('short'))]:
        weekly = (subset.groupby(['week', 'late_upstream']).agg(n=('same', 'size'), same=('same', 'sum'),
                  other=('other', 'sum')).unstack(fill_value=0))
        cells = [('n', False), ('n', True), ('same', False), ('same', True), ('other', False), ('other', True)]
        totals = weekly.reindex(columns=pd.MultiIndex.from_tuples(cells), fill_value=0).to_numpy()
        n0, n1, s0, s1, o0, o1 = totals.sum(axis=0)
        if not (n0 and n1):
            continue
        rng = np.random.default_rng(20261203)
        boot = totals[rng.integers(len(totals), size=(1000, len(totals)))].sum(axis=1).T
        boot = boot[:, (boot[0] > 0) & (boot[1] > 0)]
        deltas = 100 * ((boot[3] - boot[5]) / boot[1] - (boot[2] - boot[4]) / boot[0])
        results.append({'band': band, 'edges': int(n0 + n1), 'weeks': len(totals),
            'same_delta_pp': float(100 * (s1 / n1 - s0 / n0)),
            'other_delta_pp': float(100 * (o1 / n1 - o0 / n0)),
            'excess_pp': float(100 * ((s1-o1) / n1 - (s0-o0) / n0)),
            'ci_pp': list(map(float, np.quantile(deltas, [.025, .975]))) if len(totals) >= 8 else None})
    return results


def replay(edges, axis='seen', year=None):
    history = edges[edges.month < '2025-01']
    test = edges[edges.month >= '2025-01']
    key = ['airport', 'carrier', 'daypart']
    if year:
        test = test[test.month.str.startswith(year)]
    if axis in {'airport','joint'}:
        history = history[(history.airport%5 != 0) & (history.inbound_origin%5 != 0) & (history.outbound_dest%5 != 0)]
        test = test[test.airport%5==0]
        key.remove('airport')
    if axis in {'carrier','joint'}:
        history = history[(history.carrier%5 != 0) & (history.inbound_carrier%5 != 0)]
        test = test[test.carrier%5==0]
        key.remove('carrier')
    if history.empty or test.empty:
        return []
    history=history.copy()
    history['potential'] = (history.prior_delay.clip(lower=0).clip(upper=5) > 0) & (history.dep_delay > 0)
    priors = history.groupby(key).agg(score=('potential', 'mean'), n=('potential', 'size'),
                  minimum=('gap', lambda s: float(s.quantile(.2)))).reset_index()
    eligible = test.merge(priors[priors.n >= 50], on=key, how='inner', validate='many_to_one')
    if eligible.empty:
        return []
    eligible['u'] = pd.util.hash_pandas_object(eligible[['operating_day', 'airport', 'carrier', 'daypart', 'gap', 'scheduled_utc']], index=False)
    eligible['absorbed'] = np.minimum(eligible.dep_delay, np.maximum(0,
         eligible.prior_delay - np.maximum(0, eligible.gap - eligible.minimum)))
    outcomes = []
    for month, m in eligible.groupby('month'):
        budget_rows = []
        for per_100 in [50, 100, 200]:
            k = (len(m) * per_100) // 500
            indexes = {'uniform': m.nsmallest(k, 'u').index,
                       'volume': m.nlargest(k, ['n', 'u']).index,
                       'risk': m.nlargest(k, ['score', 'u']).index}
            for name, ix in indexes.items():
                inserted = 5 * len(ix)
                for efficiency in [0, .35, .70, 1.0]:
                    saved = float((m.loc[ix, 'absorbed'].clip(upper=5) * efficiency).sum())
                    if not 0 <= saved <= inserted or (efficiency == 0 and saved != 0):
                        raise ValueError('Replay invariant failed')
                    budget_rows.append({'budget_per_100': per_100,'strategy': name,'efficiency': efficiency,
                         'eligible': len(m), 'inserted': inserted, 'proxy': saved,
                         'proxy_per_100': 100 * saved / inserted if inserted else None})
        outcomes.append({'month': month,'scenarios': budget_rows})
    return outcomes


def compare_replay(results):
    # Resample complete paired months so the budget and weather mix move together.
    frame = pd.DataFrame([s | {'month':a['month']} for a in results for s in a['scenarios']])
    if frame.empty:
        return []
    out = []
    for (budget, efficiency), group in frame.groupby(['budget_per_100','efficiency']):
        base = group[group.strategy=='uniform'].set_index('month')
        for strat in ('risk','volume'):
            target = group[group.strategy==strat].set_index('month').reindex(base.index)
            if not (base.inserted == target.inserted).all():
                raise ValueError('Equal allocation violated')
            delta = (target.proxy - base.proxy).to_numpy()
            spent = target.inserted.to_numpy()
            if not spent.sum():
                continue
            gain = 100 * delta.sum() / spent.sum()
            ci = None
            if len(delta) >= 8:
                rng = np.random.default_rng(20261203)
                indexes = rng.integers(len(delta),size=(2000,len(delta)))
                ci = list(map(float,np.quantile(100*delta[indexes].sum(axis=1)/spent[indexes].sum(axis=1),[.025,.975])))
            out.append({'budget_per_100':int(budget),'efficiency':float(efficiency),'strategy':strat,
                        'months':len(delta),'proxy_per_100_difference':float(gain),'paired_month_ci':ci})
    return out


def stress_replay(edges):
    keys=['airport','carrier','daypart']
    history=edges[edges.month<'2025-01'].copy()
    test=edges[edges.month>='2025-01'].copy()
    if history.empty or test.empty:
        return []
    base=history.groupby(keys).agg(n=('gap','size'),minimum=('gap',lambda s: s.quantile(.2))).reset_index()
    base=base[base.n>=50]
    def proxy(data):
        return np.minimum(data.dep_delay,
            np.maximum(0,data.prior_delay-np.maximum(0,data.gap-data.minimum))).clip(upper=5)
    history=history.merge(base,on=keys,validate='many_to_one')
    history['p']=proxy(history)
    pooled=history.groupby(keys).p.mean().rename('expected')
    monthly=history.groupby(keys+['month']).p.agg(['mean','size']).reset_index()
    grouped=monthly[monthly['size']>=10].groupby(keys)['mean']
    stable=pd.concat([grouped.quantile(.25).rename('conservative'),grouped.size().rename('prior_months')],axis=1)
    base=base.join(pooled,on=keys).join(stable,on=keys)
    base=base[base.prior_months>=6]
    test=test.merge(base,on=keys,validate='many_to_one')
    test['p']=proxy(test)
    test['u']=pd.util.hash_pandas_object(test[['operating_day',*keys,'gap','scheduled_utc']],index=False)
    output=[]
    for month,m in test.groupby('month'):
        m=m.sort_values(['u',*keys,'scheduled_utc'],kind='stable').copy()
        g=m.groupby(keys,sort=False)
        m['turn_index']=g.cumcount()
        m['unit_total']=g.gap.transform('size')
        unit_sizes=g.size()
        requested=len(m)//5
        for cap in (25,40):
            available=m[m.turn_index<m.unit_total*cap//100]
            actual=min(requested,len(available))
            for strategy,score in [('uniform',None),('volume','n'),('mean_proxy','expected'),('lower_proxy','conservative')]:
                # With equal block costs and separate unit caps, sorting admissible blocks solves the assumed objective.
                chosen=available.head(actual) if score is None else available.sort_values(score,ascending=False,kind='stable').head(actual)
                allocation=chosen.groupby(keys).size()
                if (allocation > (unit_sizes*cap//100).reindex(allocation.index)).any():
                    raise ValueError('Unit capacity check failed')
                for efficiency in (.35,.70):
                    output.append({'month':month,'cap_pct':cap,'strategy':strategy,'eligible':len(m),
                        'capacity_blocks':len(available),'requested':5*requested,'inserted':5*actual,
                        'proxy':float(chosen.p.sum()*efficiency),'efficiency':efficiency,
                        'max_unit_blocks':int(allocation.max()) if actual else 0})
    return output


def clocks(month, timezones):
    start = pd.Timestamp(f'{month}-01')
    utc = pd.date_range(start - pd.Timedelta(days=4), start + pd.offsets.MonthBegin() + pd.Timedelta(days=8), freq='15min')
    blocks = []
    for zone in timezones:
        try:
            wall = utc.tz_localize('UTC').tz_convert(zone).tz_localize(None)
        except (ValueError, KeyError):
            continue
        delta = (wall - utc) / pd.Timedelta(minutes=1)
        if not (delta % 15 == 0).all():
            continue
        blocks.append(pd.DataFrame({'tz': zone, 'wall': wall, 'utc': utc, 'delta': delta.astype('int64')}))
    table = pd.concat(blocks, ignore_index=True)
    return table, table.drop_duplicates(['tz', 'wall'], keep=False)


def main():
    research = json.loads((OUT / 'research.json').read_text(encoding='utf-8'))
    manifest = json.loads((ROOT / 'data/manifest/audit.json').read_text(encoding='utf-8'))
    frozen = {r['month']: r['sha256'] for r in research['audit'] if r['status'] == 'passed'}
    mapping = airportsdata.load('IATA')
    zones = pd.DataFrame([{'code': code, 'tz': row['tz']} for code,row in mapping.items()
                          if row['tz'] and row['country'] in {'US', 'PR', 'VI', 'GU', 'AS', 'MP'}])
    cache = ROOT / 'data/warehouse/turns'
    cache.mkdir(parents=True, exist_ok=True)
    contract = hashlib.sha256((SQL + json.dumps(zones.to_dict('records'))).encode()).hexdigest()[:10]
    frames = []
    by_month = []
    with duckdb.connect() as conn:
        conn.execute("set threads=6; set timezone='UTC'")
        conn.register('airport_zones', zones)
        for item in manifest:
            month = item['month']
            if month < '2024-01' or item.get('sha256') != frozen.get(month) or item['status'] != 'passed':
                continue
            file = cache / f'{month}-{item["sha256"][:12]}-{contract}.parquet'
            if file.exists():
                edges = pd.read_parquet(file)
            else:
                utc, local = clocks(month, sorted(set(zones.tz)))
                conn.register('utc_clock', utc)
                conn.register('local_clock', local)
                edges = conn.execute(SQL, {'file': str(ROOT / item['path']), 'month': month}).fetchdf()
                part = file.with_suffix('.tmp')
                edges.to_parquet(part, compression='zstd', index=False)
                part.replace(file)
            edges['month'] = month
            print(month, len(edges), int(edges['placebo'].notna().sum()), flush=True)
            by_month.append({'month': month, 'edges': len(edges), 'placebo_edges': int(edges['placebo'].notna().sum()),
                             'reporting_records': item['records']})
            frames.append(edges)
    edges = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    domains = {}
    weather = {}
    if not edges.empty:
        for name, mask in [('all', np.ones(len(edges), dtype=bool)),('2025', edges.month.str.startswith('2025')),
           ('2026', edges.month.str.startswith('2026')), ('airport_split', edges.airport%5==0),
           ('carrier_split', edges.carrier%5==0), ('joint_2026', edges.month.str.startswith('2026') & (edges.airport%5==0) & (edges.carrier%5==0))]:
            domains[name] = mechanics(edges[mask])
        observations = ROOT / 'data/warehouse/noaa.parquet'
        if observations.is_file():
            obs = pd.read_parquet(observations).sort_values('obs_utc')
            common = edges.loc[edges.iata.isin(obs.iata.unique())].copy()
            obs['obs_utc'] = obs['obs_utc'].astype('datetime64[us]')
            common['scheduled_utc'] = common['scheduled_utc'].astype('datetime64[us]')
            paired = pd.merge_asof(common.sort_values('scheduled_utc'), obs, left_on='scheduled_utc',
                   right_on='obs_utc', by='iata', tolerance=pd.Timedelta(minutes=90), direction='backward')
            verified = paired[paired.obs_utc.notna()].copy()
            harsh = (verified.wind_ms >= 10) | (verified.visibility_m <= 3000)
            weather = {'station_edge_candidates': len(common), 'covered': len(verified),
                       'airports': sorted(verified.iata.unique()),
                       'ordinary': mechanics(verified[~harsh]), 'high_wind_or_low_visibility': mechanics(verified[harsh])}
            weather['strata'] = []
            for (year,tier), subset in verified.groupby([verified.month.str[:4], 'quality_tier']):
                extreme = (subset.wind_ms >= 10) | (subset.visibility_m <= 3000)
                weather['strata'].append({'year':year,'quality_tier':tier,'covered':len(subset),
                    'ordinary':mechanics(subset[~extreme]),'high_wind_or_low_visibility':mechanics(subset[extreme])})
            weather['by_year'] = [{'year':year,'edges':len(subset),'covered':int(subset.obs_utc.notna().sum())}
                for year,subset in paired.groupby(paired.month.str[:4])]
            weather['sources'] = json.loads((ROOT / 'data/manifest/noaa.json').read_text(encoding='utf-8'))
    simulated = replay(edges) if not edges.empty else []
    replay_domains = {}
    if not edges.empty:
        for label,axis,year in [('airport','airport','2025'), ('carrier','carrier','2025'), ('joint_2026','joint','2026')]:
            replay_domains[label] = compare_replay(replay(edges, axis=axis, year=year))
        for year in ('2025','2026'):
            # Use identical calendar months for the comparison across these years.
            replay_domains[f'year_{year}'] = compare_replay([r for r in simulated if r['month'][:4]==year and r['month'][5:]<='09'])
    pressure = stress_replay(edges) if not edges.empty else []
    write_json(OUT / 'turns.json', {'snapshot': research['snapshot'], 'coverage': by_month,
        'mechanism': domains, 'weather': weather, 'replay': simulated, 'replay_contrasts': compare_replay(simulated),
        'replay_domains': replay_domains, 'stress_replay':pressure,
        'scope': 'Retrospective exploratory comparison and allocation; no actual capacity or prices.'})


if __name__ == '__main__':
    main()
