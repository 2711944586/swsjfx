'''Build sample-aware factual aggregates, holdout rankings and replay inputs.'''

import argparse
import hashlib
import json
from collections import defaultdict

import duckdb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import Ridge

from acquire import ROOT, write_json

from project_paths import EVIDENCE as OUT
STATE = ROOT / 'data' / 'manifest'


def rows(conn, query, values=None):
    result = conn.execute(query, values) if values else conn.execute(query)
    keys = [col[0] for col in result.description]
    return [dict(zip(keys, row)) for row in result.fetchall()]


def q1(conn, files, audit):
    source = {'files': files}
    airports = rows(conn, '''
        select strftime(FlightDate,'%Y-%m') as month, DestAirportID as airport_id,
          any_value(Dest) as airport, count(*) as flights,
          count(*) filter (where Cancelled=1 and Diverted=0) as cancelled,
          count(*) filter (where Diverted=1 and Cancelled=0) as diverted,
          count(*) filter (where Cancelled=1 and Diverted=1) as ambiguous_status,
          count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay is not null) as arrivals,
          count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=15) as late,
          coalesce(sum(ArrDelay) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=15),0) as minutes,
          count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=60) as late_60
        from read_parquet($files)
        group by month, airport_id order by month, airport_id''', source)
    by_month = defaultdict(lambda: defaultdict(int))
    for row in airports:
        for key in ('flights', 'cancelled', 'diverted', 'ambiguous_status', 'arrivals', 'late', 'minutes'):
            by_month[row['month']][key] += row[key]
    for m in audit:
        for key, original in zip(('flights', 'cancelled', 'diverted', 'ambiguous_status', 'arrivals', 'late', 'minutes'),
                                 ('records', 'cancellations', 'diversions', 'ambiguous_status', 'arrivals', 'arrivals_late', 'late_minutes')):
            if by_month[m['month']][key] != m[original]:
                raise ValueError(f'Airport-to-source reconciliation failed: {m["month"]} {key}')
    departures = rows(conn, '''
        select strftime(FlightDate,'%Y-%m') as month, OriginAirportID as airport_id,
          any_value(Origin) as airport,
          count(*) filter (where Cancelled=0 and DepDelay is not null) as departures,
          count(*) filter (where Cancelled=0 and DepDelay>=15) as departure_late,
          coalesce(sum(DepDelay) filter (where Cancelled=0 and DepDelay>=15),0) as departure_late_minutes
        from read_parquet($files) group by month,airport_id order by month,airport_id''', source)
    route = rows(conn, '''
        select count(*) as flights, Origin as origin, Dest as destination,
         count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=15) as late,
         coalesce(sum(ArrDelay) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=15),0) as minutes
        from read_parquet($files) group by Origin,Dest order by minutes desc limit 60''', source)
    arrival_bands = rows(conn, '''
        select case when ArrDelay < -15 then '提前 15 分钟以上'
                    when ArrDelay < 0 then '提前 0–14 分钟'
                    when ArrDelay < 15 then '准点至晚点 14 分钟'
                    when ArrDelay < 60 then '晚点 15–59 分钟'
                    when ArrDelay < 180 then '晚点 60–179 分钟'
                    else '晚点至少 180 分钟' end as band,
          count(*) as flights,
          count(*) filter (where ArrDelay>=15) as late,
          sum(greatest(ArrDelay,0)) as positive_delay_minutes
        from read_parquet($files)
        where Cancelled=0 and Diverted=0 and ArrDelay is not null group by band''',source)
    cause_rows = rows(conn, '''
        select count(*) as late_arrivals,
          count(CarrierDelay) as carrier_n,coalesce(sum(CarrierDelay),0) as carrier,
          count(WeatherDelay) as weather_n,coalesce(sum(WeatherDelay),0) as weather,
          count(NASDelay) as nas_n,coalesce(sum(NASDelay),0) as nas,
          count(SecurityDelay) as security_n,coalesce(sum(SecurityDelay),0) as security,
          count(LateAircraftDelay) as late_aircraft_n,coalesce(sum(LateAircraftDelay),0) as late_aircraft
        from read_parquet($files) where Cancelled=0 and Diverted=0 and ArrDelay>=15''',source)
    weekday = rows(conn, '''
        select dayofweek(FlightDate) as dow,count(*) as records,
          count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay is not null) as arrivals,
          count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=15) as late,
          coalesce(sum(ArrDelay) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=15),0) as minutes,
          count(*) filter (where Cancelled=1 and Diverted=0) as cancelled
        from read_parquet($files) group by dow order by dow''',source)
    weekday_daypart = rows(conn, '''
        with eligible as (
          select dayofweek(FlightDate) as dow,
            least((try_cast(CRSDepTime as integer)%2400)//300,7) as daypart,
            Cancelled, DepDelay
          from read_parquet($files)
          where try_cast(CRSDepTime as integer) between 0 and 2400
            and try_cast(CRSDepTime as integer)%100<60
        )
        select dow, daypart,
          count(*) filter (where Cancelled=0 and DepDelay is not null) as departures,
          count(*) filter (where Cancelled=0 and DepDelay>=15) as late,
          coalesce(sum(DepDelay) filter (where Cancelled=0 and DepDelay>=15),0) as late_minutes
        from eligible group by dow,daypart order by dow,daypart''', source)
    cancel_codes = rows(conn, '''
        select coalesce(CancellationCode,'Unspecified') as reason,count(*) as flights
        from read_parquet($files) where Cancelled=1 and Diverted=0 group by reason order by flights desc''',source)
    composition = rows(conn, '''
        select cast(extract(year from FlightDate) as integer) as year, month(FlightDate) as calendar_month,
          DOT_ID_Reporting_Airline as carrier, count(*) as flights,
          count(*) filter (where Cancelled=1 and Diverted=0) as cancelled,
          count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay is not null) as arrivals,
          count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=15) as late
        from read_parquet($files)
        where FlightDate between date '2018-01-01' and date '2026-09-30'
        group by all order by year,calendar_month,carrier''', source)
    d = pd.DataFrame(composition)
    timing = []
    for year_a,year_b in [(2019,2020),(2024,2025),(2025,2026)]:
        a = d[d.year==year_a].copy(); b = d[d.year==year_b].copy()
        m = a.merge(b,how='inner',on=['calendar_month','carrier'],suffixes=('_a','_b'))
        m = m[(m.arrivals_a>=100) & (m.arrivals_b>=100)]
        if m.empty:
            continue
        a_d,b_d = m.arrivals_a.sum(),m.arrivals_b.sum()
        a_r,b_r = m.late_a/m.arrivals_a,m.late_b/m.arrivals_b
        std_a,std_b = ((m.arrivals_a/a_d)*a_r).sum(),((m.arrivals_a/a_d)*b_r).sum()
        raw_b = ((m.arrivals_b/b_d)*b_r).sum()
        timing.append({'year_a':year_a,'year_b':year_b,'months':sorted(map(int,m.calendar_month.unique())),
                       'common_carrier_months':len(m),'arrivals_a':int(a_d),'arrivals_b':int(b_d),
                       'raw_diff_pp':float(100*(raw_b-std_a)),'standardized_pp':float(100*(std_b-std_a)),
                       'mix_pp':float(100*(raw_b-std_b))})
    cube = scenario_cube(conn, files)
    cube.to_csv(OUT / 'scenario-monthly.csv', index=False)
    return {'airports': airports, 'departures': departures, 'routes': route, 'standardization':timing,
            'arrival_bands':arrival_bands,'delay_causes':cause_rows[0],
            'weekday':weekday,'weekday_daypart':weekday_daypart,
            'cancellation_codes':cancel_codes}, cube


def scenario_cube(conn, files, exclude='true'):
    # 审核场景按出发机场和当地计划起飞时段分组，结局来自起飞延误。
    # exclude is one of the static, predeclared holdout predicates below.
    return conn.execute(f'''
        select strftime(FlightDate,'%Y-%m') as month, OriginAirportID as airport_id,
          any_value(Origin) as airport, DOT_ID_Reporting_Airline as carrier,
          (try_cast(CRSDepTime as integer)%2400)//400 as daypart,
          count(*) as flights, count(DepDelay) filter (where Cancelled=0) as valid,
          count(*) filter (where Cancelled=0 and DepDelay>=15) as late,
          coalesce(sum(DepDelay) filter (where Cancelled=0 and DepDelay>=15),0) as minutes
        from read_parquet($files) where not (Cancelled=1 and Diverted=1)
          and try_cast(CRSDepTime as integer) between 0 and 2400
          and try_cast(CRSDepTime as integer)%100<60 and ({exclude})
        group by month, airport_id, carrier, daypart order by month,airport_id,carrier,daypart''',
        {'files':files}).fetchdf()


KEY = ['airport_id', 'carrier', 'daypart']
FLAGS = ['airport_id', 'carrier', 'daypart', 'season']
FLOATS = ['lag_rate', 'lag_volume', 'generic_rate', 'generic_volume']


def features(cube):
    # Each candidate derives from month t-2 only; realised month t is never a feature.
    prior = cube[cube['flights'] >= 50].copy()
    prior['month'] = (pd.PeriodIndex(prior['month'], freq='M') + 2).astype(str)
    prior['lag_rate'] = 100 * prior['minutes'] / prior['flights']
    prior.rename(columns={'flights': 'lag_volume'}, inplace=True)
    wide = prior[['month', *KEY, 'lag_rate', 'lag_volume']].merge(
        cube[['month', *KEY, 'minutes', 'flights', 'valid']], how='left', on=['month', *KEY], validate='one_to_one')
    pooled = prior.groupby(['month', 'daypart'], as_index=False).agg(
        generic_rate=('lag_rate', 'median'), generic_volume=('lag_volume', 'median'))
    wide = wide.merge(pooled, on=['month', 'daypart'], validate='many_to_one')
    wide['season'] = wide['month'].str[-2:].astype(int)
    return wide


def fit_score(train, test, cold=False):
    if cold:
        train = train.copy()
        test = test.copy()
        # No target-group historical features enter the strict cold-start model.
        numeric = ['generic_rate', 'generic_volume']
        base = 'generic_volume'
    else:
        numeric = FLOATS
        base = 'lag_volume'
    if train.empty or test.empty:
        return []
    pipeline = make_pipeline(ColumnTransformer([
        ('cat', OneHotEncoder(handle_unknown='ignore'), FLAGS),
        ('num', StandardScaler(), numeric),
    ]), Ridge(alpha=40))
    pipeline.fit(train, 100 * train['minutes'] / train['flights'], ridge__sample_weight=np.sqrt(train['flights']))
    test = test.copy()
    test['score'] = np.maximum(0, pipeline.predict(test))
    test['estimated_minutes'] = test['score']*test[base]/100
    test['historical_minutes'] = test['generic_rate' if cold else 'lag_rate']*test[base]/100
    score_rows = []
    for month, part in test.groupby('month'):
        k = max(1, int(np.ceil(len(part) * .10)))
        total = part['minutes'].fillna(0).sum()
        chosen = part.sort_values(['score', *KEY], ascending=[False, True, True, True]).head(k)
        quantity = part.sort_values([base, *KEY], ascending=[False, True, True, True]).head(k)
        simple = part.sort_values(['generic_rate' if cold else 'lag_rate', *KEY],
                                  ascending=[False, True, True, True]).head(k)
        aligned = part.sort_values(['estimated_minutes', *KEY],ascending=[False,True,True,True]).head(k)
        historical_total = part.sort_values(['historical_minutes', *KEY],ascending=[False,True,True,True]).head(k)
        score_rows.append({'month': month, 'candidates': len(part), 'k': k,
            'observed_candidates': int(part['flights'].notna().sum()), 'minutes': float(total),
            'model': float(chosen['minutes'].sum()/total) if total else None,
            'volume': float(quantity['minutes'].sum()/total) if total else None,
            'historical': float(simple['minutes'].sum()/total) if total else None,
            'ridge_minutes': float(aligned['minutes'].sum()/total) if total else None,
            'historical_minutes': float(historical_total['minutes'].sum()/total) if total else None})
    return score_rows


def q3(cube, months, cv):
    spec = [('year_2025', None, None, '2025'), ('year_2026', None, None, '2026'),
            ('airport', 'airport_id', 0, '2025'), ('carrier', 'carrier', 0, '2025'),
            ('joint_2026', 'both', 0, '2026')]
    results = []
    for domain, left, mod, year in spec:
        if left == 'both':
            select = lambda d: (d.airport_id % 5 == mod) & (d.carrier % 5 == mod)
        elif left:
            select = lambda d: d[left] % 5 == mod
        training = cv.get(left, cube)
        train = features(training)
        train = train[(train.month >= '2018-01') & (train.month < '2025-01') & train.flights.notna() & (train.flights > 0)]
        if left:
            # A cold target has no local history: use only development-domain daypart coverage.
            # Candidate availability is realised in this offline diagnostic; not deployable.
            generic = features(training)[['month', 'daypart', 'generic_rate', 'generic_volume']].drop_duplicates()
            test = cube.loc[select(cube) & (cube['flights'] >= 50)].merge(generic, on=['month', 'daypart'])
            test['season'] = test.month.str[-2:].astype(int)
        else:
            test = features(cube)
        test = test[test.month.str.startswith(year) & test.month.isin(months)]
        scores = fit_score(train, test, cold=bool(left))
        no_2020 = None
        if not left and train.month.str.startswith('2020').any():
            no_2020_scores = fit_score(train[~train.month.str.startswith('2020')], test)
            d0 = [100*(r['model']-r['volume']) for r in no_2020_scores if r['model'] is not None]
            no_2020 = float(np.mean(d0)) if d0 else None
        diffs = np.array([100*(r['model']-r['volume']) for r in scores if r['model'] is not None])
        aligned_diffs = np.array([100*(r['ridge_minutes']-r['volume']) for r in scores if r['model'] is not None])
        ci = aligned_ci = None
        if len(diffs) >= 8:
            rng = np.random.default_rng(20261203)
            indices = rng.integers(len(diffs),size=(2000,len(diffs)))
            ci = list(map(float,np.quantile(diffs[indices].mean(axis=1),[.025,.975])))
            aligned_ci = list(map(float,np.quantile(aligned_diffs[indices].mean(axis=1),[.025,.975])))
        results.append({'domain': domain, 'scope': 'offline_restricted' if left else 'lag_assumed',
            'training_rows': len(train), 'model': 'Ridge(alpha=40)',
            'monthly': scores, 'model_minus_volume_pp':float(diffs.mean()) if len(diffs) else None,
            'aligned_minus_volume_pp':float(aligned_diffs.mean()) if len(aligned_diffs) else None,
            'aligned_month_ci_pp':aligned_ci,
            'paired_month_ci_pp':ci, 'without_2020_minus_volume_pp':no_2020})
    return results


def reconcile_legacy(audit, file):
    # Validate exactly against overlapping months, then admit only absent target months.
    if not file.is_file():
        return {'coverage': [], 'overlap': [], 'sources': []}
    items = json.loads(file.read_text(encoding='utf-8'))
    native = {r['month']:r for r in audit}
    sources, combined, overlap = [], [], []
    keys = {'flights':'records','arrivals':'arrivals','late':'arrivals_late',
            'cancelled':'cancellations','diverted':'diversions','minutes':'late_minutes'}
    for item in items:
        sources.append({k:v for k,v in item.items() if k != 'airports'})
        if item['status'] != 'passed':
            continue
        grouped = defaultdict(lambda: defaultdict(int))
        for r in item['airports']:
            for name in keys:
                grouped[r['month']][name] += r[name]
        for month, r in sorted(grouped.items()):
            if month in native:
                diffs = {k:r[k]-native[month][v] for k,v in keys.items()}
                overlap.append({'month':month, 'matches':not any(diffs.values()), 'differences':diffs})
            elif '1990-01' <= month <= '1999-12':
                combined.append({'month':month, **{alias:r[name] for name,alias in keys.items()},
                                 'source':'asa','sha256':item['sha256'],'url':item['url']})
    expected = {f'{year}-{month:02d}' for year in (1989,2000) for month in range(1,13)}
    validated = {r['month'] for r in overlap} == expected and len(overlap)==len(expected) and all(r['matches'] for r in overlap)
    return {'coverage':combined if validated else [],'overlap':overlap,'sources':sources}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--to-month', default='2026-09')
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    raw = json.loads((STATE / 'audit.json').read_text(encoding='utf-8'))
    audit = [row for row in raw if row['status'] == 'passed' and row['month'] <= args.to_month]
    if not audit:
        raise SystemExit('No audited reporting months available')
    files = [str(ROOT / row['path']) for row in audit]
    legacy = reconcile_legacy(audit,STATE/'legacy.json')
    legacy['coverage'] = [r for r in legacy['coverage'] if r['month'] <= args.to_month]
    archive_rows = sorted(audit+legacy['coverage'],key=lambda r:r['month'])
    snapshot = hashlib.sha256('\n'.join(f'{r["month"]} {r["sha256"]}' for r in archive_rows).encode()).hexdigest()[:12]
    with duckdb.connect() as conn:
        result, cube = q1(conn, files, audit)
        air = 'OriginAirportID%5<>0 and DestAirportID%5<>0'
        car = 'DOT_ID_Reporting_Airline%5<>0'
        recent = [str(ROOT / row['path']) for row in audit if row['month'] >= '2018-01']
        cv = {key:scenario_cube(conn, recent, clause) for key,clause in
              [('airport_id',air),('carrier',car),('both',f'{air} and {car}')]}
    months = [r['month'] for r in audit]
    catalogue = json.loads((STATE / 'catalogue.json').read_text(encoding='utf-8'))
    write_json(OUT / 'research.json', {
        'snapshot': snapshot, 'target_months': catalogue['target_months'],
        'catalogue_missing': catalogue['missing_reporting'],
        'catalogue': catalogue['files'],
        'audit': [{k: v for k, v in r.items() if k != 'path'} for r in raw if r['month'] <= args.to_month],
        'legacy': legacy,
        'definitions': {
            'arrival_delay_rate': 'ArrDelay >= 15 / operated non-diverted arrivals with recorded ArrDelay',
            'late_minutes': 'sum ArrDelay where operated, non-diverted and ArrDelay >= 15',
            'cancel_rate': 'mutually exclusive cancelled / all reporting rows; simultaneous Cancelled=1 and Diverted=1 flags are separately audited and excluded',
            'ranking': 'origin airport × reporting DOT carrier × local four-hour departure block; shares of observed eligible-scenario departure delay minutes'},
        'q1': result, 'q3': q3(cube, months, cv),
    })
    print(f'{snapshot}: {len(audit)} reporting months, {len(legacy["coverage"])} supplemental months, '
          f'{sum(r["records"] for r in archive_rows):,} archive rows')


if __name__ == '__main__':
    main()
