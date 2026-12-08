"""Estimate descriptive, paired and block-resampled statistics from the real analysis tables."""

import calendar
import math
from datetime import date

import duckdb
import networkx as nx
import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests
from statsmodels.tsa.seasonal import STL

from .common import AUDIT, TABLES, SNAPSHOT, dump, load

SEED = 41334
DRAWS = 1999


def get(name):
    return pd.read_parquet(TABLES/f'{name}.parquet')


def save(name, table):
    table.to_csv(TABLES/f'{name}.csv', index=False)
    print(f'{name}: {len(table):,} rows', flush=True)


def rate(num, den):
    return 100 * np.divide(num, np.where(den > 0, den, np.nan))


def bootstrap(matrix, estimator, block=4, periods=None):
    matrix = np.asarray(matrix, dtype=float)
    n = len(matrix)
    result = np.full(2, np.nan)
    if n < max(12, block*3):
        return result, np.nan, 0
    periods = np.arange(n) if periods is None else np.asarray(periods)
    if periods.shape != (n,) or (np.diff(periods) <= 0).any():
        raise ValueError('Bootstrap periods must be unique and strictly increasing')
    starts = np.flatnonzero(periods[block-1:] - periods[:n-block+1] == block-1)
    if len(starts) < 3 or len(np.unique((starts[:,None] + np.arange(block)).ravel())) != n:
        return result, np.nan, 0
    rng = np.random.default_rng(SEED)
    selected = rng.choice(starts, size=(DRAWS, math.ceil(n/block)))
    indices = (selected[:, :, None] + np.arange(block)).reshape(DRAWS, -1)[:, :n]
    draw = np.asarray(estimator(matrix[indices].sum(axis=1)))
    draw = draw[np.isfinite(draw)]
    point = estimator(matrix.sum(axis=0))
    p = (1 + np.count_nonzero(np.abs(draw-point) >= abs(point))) / (1 + len(draw)) if len(draw) else np.nan
    return np.quantile(draw, [.025,.975]) if len(draw) else result, p, len(draw)


def gini(values):
    a = np.sort(np.asarray(values, dtype=float))
    if not len(a) or not a.sum():
        return np.nan
    return (2*np.dot(np.arange(1,len(a)+1),a)/a.sum() - len(a) - 1)/len(a)


def temporal():
    m = get('monthly-audit').rename(columns={'partition_month':'month'})
    m['date'] = pd.PeriodIndex(m.month,freq='M').to_timestamp()
    for metric, numerator, denominator in [
            ('arr15_pct','late15','arrivals'), ('arr60_pct','late60','arrivals'),
            ('arr180_pct','late180','arrivals'), ('cancel_pct','cancellations','records'),
            ('recovery_pct','recovered','originally_late'), ('tail_missing_pct','tail_missing','records')]:
        m[metric] = rate(m[numerator], m[denominator])
    m[['p50','p90','p95','p99']] = pd.DataFrame(m.arrival_quantiles_min.tolist(),index=m.index)
    m['per_record_min'] = m.late_minutes/m.records
    m['p99_minus_p50'] = m.p99-m.p50
    save('month-metrics', m.drop(columns='arrival_quantiles_min'))
    recent = m.set_index('date').loc['2021-01':'2025-12'].asfreq('MS')
    if len(recent) != 60 or recent['arr15_pct'].isna().any():
        raise ValueError('STL support is not the predeclared contiguous 60-month window')
    stl = STL(recent['arr15_pct'], period=12, seasonal=13, robust=True).fit()
    save('stl-arrival', pd.DataFrame({'date': recent.index, 'n': recent.arrivals.to_numpy(),
         'observed': recent.arr15_pct.to_numpy(), 'trend': stl.trend.to_numpy(),
         'seasonal': stl.seasonal.to_numpy(), 'residual': stl.resid.to_numpy()}))
    return m


def holidays(daily):
    # Three predeclared calendar families; controls have the same day of week.
    idx = daily.set_index('day')
    rows = []
    for y in range(2010, 2026):
        thurs = [day for day in calendar.Calendar().itermonthdates(y, 11) if day.month == 11 and day.weekday()==3]
        for event, when in {'Thanksgiving': thurs[3], 'Christmas': date(y,12,25), 'Independence Day': date(y,7,4)}.items():
            when = pd.Timestamp(when)
            for offset in range(-2,3):
                t = when+pd.Timedelta(days=offset)
                controls = [t+pd.Timedelta(days=d) for d in (-7,7)]
                if t not in idx.index or any(d not in idx.index for d in controls):
                    continue
                x, c = idx.loc[t], idx.loc[controls].sum(numeric_only=True)
                rows.append(dict(year=y,event=event,offset=offset, observations=x.arrivals,
                                 control_arrivals=c.arrivals, exposed=x.late15, unexposed=c.late15,
                                 arrivals_diff_pp=rate(x.late15,x.arrivals)-rate(c.late15,c.arrivals)))
    result = pd.DataFrame(rows)
    save('calendar-pairs', result)
    stats = []
    for (event,offset), group in result.groupby(['event','offset']):
        x = group.sort_values('year').arrivals_diff_pp.to_numpy()
        interval, p, draws = bootstrap(x[:, None], lambda z: z[...,0]/len(x), block=1)
        stats.append(dict(event=event,offset=offset,years=len(x),arrivals=group.observations.sum(),
                          effect_pp=x.mean(),lo=interval[0],hi=interval[1],p=p,draws=draws))
    out = pd.DataFrame(stats)
    valid = out.p.notna()
    out.loc[valid,'p_holm'] = multipletests(out.loc[valid,'p'],method='holm')[1] if valid.any() else []
    save('calendar-effects',out)


def airport_risk():
    with duckdb.connect(config={'threads':4}) as conn:
        w = conn.execute('''SELECT date_trunc('week', day)::DATE AS operating_week, airport_id, min(airport) AS airport,
                  sum(records)::BIGINT AS records, sum(arrivals)::BIGINT AS arrivals, sum(late15)::BIGINT AS late15,
                  sum(late60)::BIGINT AS late60, sum(late180)::BIGINT AS late180,
                  sum(cancellations)::BIGINT AS cancellations, sum(late_minutes) AS late_minutes
                  FROM read_parquet(?) WHERE day BETWEEN '2024-01-01' AND '2026-09-30'
                  GROUP BY operating_week,airport_id ORDER BY operating_week,airport_id''',
                  [str(TABLES/'airport-day.parquet')]).fetchdf()
        daily = conn.execute('''SELECT day, sum(arrivals)::BIGINT AS arrivals, sum(late15)::BIGINT AS late15
                     FROM read_parquet(?) WHERE day BETWEEN '2010-01-01' AND '2026-01-31' GROUP BY day ORDER BY day''',
                     [str(TABLES/'airport-day.parquet')]).fetchdf()
    holidays(daily)
    all_weeks = w.groupby('operating_week')[['arrivals','late15']].sum()
    baseline = all_weeks.late15.sum()/all_weeks.arrivals.sum()
    rows = []
    for aid, block in w.groupby('airport_id'):
        sums = block.select_dtypes('number').sum().drop('airport_id')
        if not sums.arrivals:
            continue
        pair = block.set_index('operating_week')[['arrivals','late15']].join(all_weeks,rsuffix='_all')
        pair[['arrivals_all','late15_all']] -= pair[['arrivals','late15']].to_numpy()
        estimator = lambda x: rate(x[...,1],x[...,0])-rate(x[...,3],x[...,2])
        weeks = pair.index.to_numpy(dtype='datetime64[D]').astype('int64') // 7
        ci,p,draws = (bootstrap(pair.to_numpy(),estimator,4,periods=weeks) if sums.arrivals >= 10000 and len(pair)>=52
                       else (np.full(2,np.nan),np.nan,0))
        # A fixed 1,000-arrival prior is a sensitivity display, not a posterior variance claim.
        rows.append(dict(airport_id=aid,airport=block.airport.mode().iat[0], weeks=len(pair), **sums.to_dict(),
                         arr15_pct=rate(sums.late15,sums.arrivals), canc_pct=rate(sums.cancellations,sums.records),
                         arr60_pct=rate(sums.late60,sums.arrivals),arr180_pct=rate(sums.late180,sums.arrivals),
                         minutes_per_report=sums.late_minutes/sums.records,
                         risk_shrunk_pct=100*(sums.late15+1000*baseline)/(sums.arrivals+1000),
                         diff_pp=estimator(pair.to_numpy().sum(axis=0)),lo=ci[0],hi=ci[1],p=p,draws=draws))
    out = pd.DataFrame(rows)
    valid = out.p.notna()
    out.loc[valid,'p_bh'] = multipletests(out.loc[valid,'p'],method='fdr_bh')[1]
    out.loc[valid,'p_by'] = multipletests(out.loc[valid,'p'],method='fdr_by')[1]
    save('airport-risk',out.sort_values('late_minutes',ascending=False))


def frequencies():
    data = get('delay-frequency')
    bounds = [-np.inf,0,1,15,30,60,120,180,360,720,np.inf]
    data['bucket'] = pd.cut(data.arrival_minutes, bounds, right=False).astype(str)
    save('delay-buckets',data.groupby(['year','bucket'],as_index=False).arrivals.sum())
    rows = []
    for year, block in data.groupby('year'):
        x = block.sort_values('arrival_minutes'); n = int(x.arrivals.sum())
        values = x.arrival_minutes.to_numpy(); count = x.arrivals.to_numpy()
        mean = np.average(values,weights=count); center = values-mean
        var = np.average(center**2,weights=count)
        quant = values[np.searchsorted(count.cumsum(), np.ceil(n*np.array([.50,.75,.90,.95,.99,.999])))]
        rows.append({'year':year,'arrivals':n,'mean':mean,'sd':np.sqrt(var),
                     'skewness':np.average(center**3,weights=count)/var**1.5,
                     'excess_kurtosis':np.average(center**4,weights=count)/var**2-3,
                     'max_delay_min':values.max(),**dict(zip(['p50','p75','p90','p95','p99','p999'],quant))})
    save('delay-moments',pd.DataFrame(rows))


def network():
    data = get('route-year')
    stats, nodes = [], []
    for y, part in data.groupby('year'):
        relevant = part[(part.records>=52) & (part.origin!=part.dest)]
        graph = nx.from_pandas_edgelist(relevant,'origin','dest',['records','late_minutes'],create_using=nx.DiGraph)
        if not graph:
            continue
        shares = relevant.records/relevant.records.sum()
        undirected = graph.to_undirected()
        components = list(nx.connected_components(undirected))
        stats.append(dict(year=y,nodes=len(graph),edges=len(relevant),records=relevant.records.sum(),
            observed_records=part.records.sum(), density=nx.density(graph), reciprocity=nx.reciprocity(graph),
            largest_component=max(map(len,components)),route_volume_hhi=float((shares**2).sum()),
            route_delay_gini=gini(relevant.late_minutes)))
        if 2023 <= y <= 2025:
            bc = nx.betweenness_centrality(graph,normalized=True)
            pr = nx.pagerank(graph,weight='records')
            community = {k:i for i, group in enumerate(nx.community.louvain_communities(undirected,weight=None,seed=SEED),1) for k in group}
            names = (part[['origin','origin_code']].drop_duplicates('origin').set_index('origin').origin_code.to_dict()
                     | part[['dest','dest_code']].drop_duplicates('dest').set_index('dest').dest_code.to_dict())
            nodes.extend(dict(year=y,airport_id=k,iata=names[k],in_degree=graph.in_degree(k),out_degree=graph.out_degree(k),
                              in_records=graph.in_degree(k,weight='records'),out_records=graph.out_degree(k,weight='records'),
                              pagerank=pr[k],betweenness=bc[k],community=community[k]) for k in sorted(graph))
    save('network-year',pd.DataFrame(stats))
    save('network-nodes',pd.DataFrame(nodes))


def carrier_standardization():
    raw=get('airport-carrier-month')
    raw=raw[raw.month.between('2023-01','2025-12')]
    selected=raw.groupby('carrier').arrivals.sum().nlargest(5).index
    keys=['month','airport_id']
    cube=raw[raw.carrier.isin(selected)].copy()
    support=cube[cube.arrivals.ge(50)].groupby(keys).carrier.nunique()
    cube=cube.merge(support[support.eq(len(selected))].rename('carriers').reset_index(),on=keys,validate='many_to_one')
    if cube.empty:
        raise ValueError('Selected carriers have no shared airport-month support')
    cube['weight']=cube.groupby(keys).arrivals.transform('sum')
    cube['weighted_late']=cube.weight*cube.late15/cube.arrivals
    save('carrier-common-support',cube[['month','airport_id','carrier','code','arrivals','late15','weight','weighted_late']])
    rows=[]
    for carrier,subset in cube.groupby('carrier'):
        full=raw[raw.carrier==carrier]
        x=subset.groupby('month')[['late15','arrivals','weighted_late','weight']].sum().sort_index()
        estimate=lambda z:rate(z[...,2],z[...,3])-rate(z[...,0],z[...,1])
        ci,_,draws=bootstrap(x.to_numpy(),estimate,3,periods=pd.PeriodIndex(x.index,freq='M').asi8)
        rows.append(dict(carrier=carrier,code=subset.code.mode().iat[0],arrivals=int(subset.arrivals.sum()),
                         full_arrivals=int(full.arrivals.sum()),airport_months=len(subset),time_months=len(x),
                         observed_full_pct=rate(full.late15.sum(),full.arrivals.sum()),
                         observed_common_pct=rate(subset.late15.sum(),subset.arrivals.sum()),
                         standardized_pct=rate(subset.weighted_late.sum(),subset.weight.sum()),
                         diff_pp=estimate(x.to_numpy().sum(axis=0)),lo=ci[0],hi=ci[1],draws=draws))
    save('carrier-standardized',pd.DataFrame(rows))


def turn_effects():
    data = get('turn-week-strata')
    cols = ['prior_ok','prior_late','same_ok','same_late','other_ok','other_late']
    rows = []
    specs = [('all', 'All', data)]
    specs += [('gap', k, x) for k,x in data.groupby('gap_band')]
    specs += [('time', str(k),x) for k,x in data.groupby('daypart')]
    obs = data[data.weather_band!='unmatched']
    specs += [('weather product × conditions', f'{k[0]} / {k[1]}',x) for k,x in obs.groupby(['weather_quality_tier','weather_band'])]
    weather = data.groupby(['iata','weather_band'],as_index=False)[['edges','paired']].sum()
    weather = weather[weather.iata.isin(obs.iata.unique())]
    save('weather-matching',weather)
    for design, label, subset in specs:
        by_week = subset.groupby('operating_week')[cols].sum().sort_index()
        weeks = pd.DatetimeIndex(by_week.index).to_numpy(dtype='datetime64[D]').astype('int64') // 7
        weekly = by_week.to_numpy()
        # 同机和异机共享同一批先序晚到、准点分母。
        def eval3(x):
            same = rate(x[...,3],x[...,1])-rate(x[...,2],x[...,0])
            other = rate(x[...,5],x[...,1])-rate(x[...,4],x[...,0])
            return same,other,same-other
        for i,k in enumerate(['same','other','excess']):
            fn = lambda x: eval3(x)[i]
            ci,p,draws = bootstrap(weekly,fn,4,periods=weeks)
            rows.append(dict(design=design,stratum=label,contrast=k,edges=weekly[:,:2].sum(),weeks=len(weekly),
                             effect_pp=fn(weekly.sum(axis=0)),lo=ci[0],hi=ci[1],draws=draws))
    save('turn-effects',pd.DataFrame(rows))


def replay():
    data = pd.read_csv(TABLES/'replay-scenarios.csv')
    keys=['month','budget_per_100','efficiency']
    if data.groupby(keys).inserted.nunique().max()!=1 or data.groupby(keys).eligible.nunique().max()!=1:
        raise ValueError('Fixed-budget scenarios are not paired by minutes and eligibility')
    if (data.proxy>data.inserted).any() or (data.loc[data.efficiency.eq(0),'proxy']!=0).any():
        raise ValueError('Proxy violates physical or zero-efficiency checks')
    # 先按月、预算和效率配对，再计算各规则的分钟差。
    table = data.pivot(index=keys,columns='strategy',values='proxy_per_100').reset_index()
    table['risk_vs_uniform'] = table.risk-table.uniform
    table['risk_vs_volume'] = table.risk-table.volume
    table['oracle_proxy'] = table[['risk','uniform','volume']].max(axis=1)
    for k in ('risk','uniform','volume'):
        table[f'{k}_regret'] = table.oracle_proxy-table[k]
    save('replay-pairs',table)
    summaries = []
    for (budget,eff), part in table.groupby(['budget_per_100','efficiency']):
        for c in ('risk_vs_uniform','risk_vs_volume'):
            ordered = part.sort_values('month')
            x = ordered[c].to_numpy()
            ci,p,draws = bootstrap(x[:,None],lambda z: z[...,0]/len(x),3,
                                   periods=pd.PeriodIndex(ordered.month,freq='M').asi8)
            summaries.append(dict(budget=budget,efficiency=eff,contrast=c,months=len(x),effect=x.mean(),lo=ci[0],hi=ci[1],
                                  negative_months=int((x<0).sum()),min=x.min(),max=x.max()))
    save('replay-effects',pd.DataFrame(summaries))


def main():
    temporal()
    airport_risk()
    frequencies()
    network()
    carrier_standardization()
    turn_effects()
    replay()
    dump(AUDIT/'statistical-design.json', {'bootstrap_seed':SEED,'draws':DRAWS,'airport_weeks_block':4,
         'turn_weeks_block':4, 'replay_month_block':3, 'holiday_year_block':1,
         'airport_min_arrivals':10000,'airport_min_weeks':52,'airport_multiplicity':['BH exploratory','BY for arbitrary dependence'],
         'holiday_multiplicity':'Holm across three events x five offsets',
         'network_minimum_annual_records':52, 'status':'observational; no causal identification',
         'weather':'quality-screened observations no later than scheduled departure, maximum lag 90 minutes; missing separate'})


if __name__ == '__main__':
    main()
