"""Historical issuance replay: targets never determine candidate eligibility or score."""

import numpy as np
import pandas as pd
import duckdb
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import Ridge, LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss, mean_absolute_error,
                             precision_recall_curve, r2_score, roc_auc_score, root_mean_squared_error)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from .common import AUDIT, TABLES, SNAPSHOT, dump

KEY = ['airport_id', 'carrier', 'daypart']
FEATURES = ['log_records', 'log_rate', 'prior3_rate', 'prior12_rate', 'lag3_missing', 'lag12_missing',
            'season_sin', 'season_cos', 'daypart_sin', 'daypart_cos']
TEST_START, TEST_END = '2025-01', '2026-09'
TRAIN_START, TRAIN_END = '2021-01', '2024-10'
BUDGETS = (.05, .10, .20)
RULES = ('volume', 'historic_minutes', 'ridge', 'gradient')


def build_panel(cube):
    # 用 t-2 月记录确定候选。t 月结局在最后连接，避免影响发行集合。
    cube = cube.copy()
    cube['period'] = pd.PeriodIndex(cube['month'], freq='M')
    columns = ['period', *KEY]
    if cube.duplicated(columns).any():
        raise ValueError('Scenario key is not unique')
    eligible = cube[cube['flights'].ge(50)][columns + ['flights', 'minutes']].copy()
    eligible = eligible.rename(columns={'flights': 'lag_records', 'minutes': 'lag_minutes'})
    eligible['source_period'] = eligible['period']
    eligible['period'] += 2
    out = eligible
    for lag in (3, 12):
        c = cube[cube['flights'].ge(50)][columns + ['flights', 'minutes']].copy()
        c[f'lag{lag}_rate'] = np.log1p(c.pop('minutes') / c.pop('flights') * 100)
        c['period'] += lag
        out = out.merge(c, on=columns, how='left', validate='one_to_one')
    out['month'] = out['period'].astype(str)
    assert (out['source_period'] == out['period'] - 2).all()
    out['log_records'] = np.log1p(out['lag_records'])
    out['log_rate'] = np.log1p(out['lag_minutes'] / out['lag_records'] * 100)
    for lag in (3, 12):
        out[f'lag{lag}_missing'] = out[f'lag{lag}_rate'].isna().astype(int)
        out[f'prior{lag}_rate'] = out[f'lag{lag}_rate'].fillna(out['log_rate'])
    for angle, value in {'season': 2*np.pi*out['period'].dt.month/12, 'daypart': 2*np.pi*out['daypart']/6}.items():
        out[f'{angle}_sin'], out[f'{angle}_cos'] = np.sin(value), np.cos(value)
    return out.merge(cube[columns + ['minutes', 'valid']], on=columns, how='left', validate='one_to_one')


def evaluate(scored, label):
    # 名额按全部候选计算，覆盖分钟的分母只取结局可用的候选。
    rows = []
    for month, m in scored.groupby('month', sort=True):
        observed = m['label_observed']
        total, n = m.loc[observed, 'minutes'].sum(min_count=1), len(m)
        if not (total > 0):
            continue
        for rule in RULES:
            sorted_rows = m.sort_values([rule, *KEY], ascending=[False, True, True, True])
            for fraction in BUDGETS:
                k = max(1, int(n*fraction))
                chosen = sorted_rows.iloc[:k]
                mask = chosen['label_observed']
                got = chosen.loc[mask, 'minutes'].sum(min_count=1)
                rows.append(dict(domain=label, month=month, rule=rule, fraction=fraction, issued=n,
                                 selected=k, observed=int(observed.sum()), selected_observed=int(mask.sum()),
                                 total_minutes=total, captured_minutes=got,
                                 coverage=100*got/total, unresolved_pct=100*(~mask).sum()/k))
    return rows


def summarize(panel):
    summaries = []
    groups = panel.groupby(['domain', 'fraction'], sort=True)
    for (domain, fraction), block in groups:
        pairs = block.pivot(index='month', columns='rule', values='coverage').dropna().sort_index()
        for rule in RULES[1:]:
            d = (pairs[rule] - pairs['volume']).to_numpy()
            if not len(d):
                continue
            # 每月先作同名额差值。连续月份组成重采样块。
            from .estimate import bootstrap
            interval,_,_=bootstrap(d[:,None],lambda z:z[...,0]/len(d),3,periods=pd.PeriodIndex(pairs.index,freq='M').asi8)
            lo, hi = interval
            summaries.append(dict(domain=domain, fraction=fraction, rule=rule, months=len(d),
                                  delta_pp=float(d.mean()), lo_pp=float(lo), hi_pp=float(hi),
                                  win_months=int((d>0).sum())))
    return pd.DataFrame(summaries)


def binary_diagnostics(train, test, domain):
    # The event threshold is fitted to training labels only; it is not guaranteed
    # to be the 90th percentile or the same numeric threshold in the test domains.
    threshold=float(train.minutes.quantile(.9))
    observed=test[test.label_observed].copy()
    y=train.minutes.ge(threshold)
    target=observed.minutes.ge(threshold)
    if y.nunique()!=2 or target.nunique()!=2:
        raise ValueError(f'No binary support in {domain}')
    specs={
        'volume_probability':(make_pipeline(StandardScaler(),LogisticRegression()),['log_records']),
        'logistic':(make_pipeline(StandardScaler(),LogisticRegression()),FEATURES),
        'gradient':(HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=15,min_samples_leaf=100,
                   l2_regularization=1.5,early_stopping=False,random_state=42),FEATURES),
    }
    bins=np.linspace(0,1,11)
    metrics=[]; curves=[]; reliability=[]
    for rule,(est,fields) in specs.items():
        with threadpool_limits(limits=3):
            est.fit(train[fields],y)
            p=est.predict_proba(observed[fields])[:,1]
        frame=pd.DataFrame({'p':p,'y':target.to_numpy()})
        frame['bin']=pd.cut(frame.p,bins,include_lowest=True,labels=False)
        stats=frame.groupby('bin').agg(n=('y','size'),mean_score=('p','mean'),observed_rate=('y','mean')).reset_index()
        reliability.append(stats.assign(domain=domain,rule=rule))
        metrics.append(dict(domain=domain, rule=rule,threshold_minutes=threshold,n=len(target), positives=int(target.sum()),
               prevalence=target.mean(), ap=average_precision_score(target,p), roc_auc=roc_auc_score(target,p), brier=brier_score_loss(target,p)))
        precision,recall,thresholds=precision_recall_curve(target,p,drop_intermediate=True)
        curves.append(pd.DataFrame(dict(domain=domain,rule=rule,precision=precision,recall=recall,
                                        probability_threshold=np.r_[thresholds,np.nan])))
    return metrics, curves, reliability


def main():
    TABLES.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(config={'threads': 2}) as conn:
        cube = conn.execute('''SELECT month, airport_id, carrier, daypart, flights, valid, minutes
                              FROM read_csv_auto(?) WHERE month BETWEEN '2019-12' AND '2026-09'
                              AND airport_id IS NOT NULL AND carrier IS NOT NULL''',
                            [str(SNAPSHOT / 'scenario-monthly.csv')]).fetchdf()
    panel = build_panel(cube)
    panel['label_observed'] = panel['minutes'].notna() & panel['valid'].gt(0)
    train = panel[panel['month'].between(TRAIN_START, TRAIN_END) & panel['label_observed']]
    test = panel[panel['month'].between(TEST_START, TEST_END)].copy()
    assert train['period'].max()+2 < test['period'].min()
    masks = {
        'temporal': (train['airport_id'].notna(), test['airport_id'].notna()),
        'airport': (train['airport_id']%5 != 0, test['airport_id']%5 == 0),
        'carrier': (train['carrier']%5 != 0, test['carrier']%5 == 0),
        'joint': ((train['airport_id']%5 != 0) & (train['carrier']%5 != 0),
                  (test['airport_id']%5 == 0) & (test['carrier']%5 == 0)),
    }
    rows, diagnostics, counts = [], [], []
    classification,pr,reliability,regression=[],[],[],[]
    for label, (in_train, in_test) in masks.items():
        tr, te = train.loc[in_train], test.loc[in_test].copy()
        if tr.empty or te.empty:
            raise ValueError(f'No support for held-out domain {label}')
        te['volume'] = te['lag_records']
        te['historic_minutes'] = te['lag_minutes']
        counts.append({'domain': label, 'training_rows': len(tr), 'issued_rows': len(te),
                       'observed_rows': int(te['label_observed'].sum())})
        model = {'ridge': make_pipeline(StandardScaler(), Ridge(alpha=10)),
                 'gradient': HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=15,
                                  min_samples_leaf=100, l2_regularization=1.5, early_stopping=False, random_state=42)}
        with threadpool_limits(limits=3):
            for rule, estimator in model.items():
                estimator.fit(tr[FEATURES], np.log1p(tr['minutes']))
                te[rule] = np.expm1(estimator.predict(te[FEATURES])).clip(0)
        for rule in ('historic_minutes', 'ridge', 'gradient'):
            obs = te[te['label_observed']].copy()
            obs['abs_error'] = (obs[rule]-obs['minutes']).abs()
            error = obs.groupby(['month', 'daypart']).agg(n=('minutes','size'), mae=('abs_error','mean'),
                                            actual=('minutes','mean'), predicted=(rule,'mean')).reset_index()
            diagnostics.append(error.assign(domain=label, rule=rule))
            p=obs[rule]; y=obs.minutes
            regression.append(dict(domain=label,rule=rule,n=len(obs),mae=mean_absolute_error(y,p),
                                   rmse=root_mean_squared_error(y,p),r2=r2_score(y,p)))
        binary,curves,bins=binary_diagnostics(tr,te,label)
        classification.extend(binary); pr.extend(curves); reliability.extend(bins)
        rows.extend(evaluate(te, label))
        print(f'{label}: {len(tr):,} training; {len(te):,} issued', flush=True)
    metrics = pd.DataFrame(rows)
    metrics.to_csv(TABLES/'model-month.csv', index=False)
    pd.concat(diagnostics, ignore_index=True).to_csv(TABLES/'model-diagnostics.csv', index=False)
    summarize(metrics).to_csv(TABLES/'model-effects.csv', index=False)
    pd.DataFrame(regression).to_csv(TABLES/'model-regression.csv',index=False)
    pd.DataFrame(classification).to_csv(TABLES/'model-classification.csv',index=False)
    pd.concat(pr,ignore_index=True).to_csv(TABLES/'model-pr.csv',index=False)
    pd.concat(reliability,ignore_index=True).to_csv(TABLES/'model-reliability.csv',index=False)
    dump(AUDIT/'model.json', {'train': [TRAIN_START, TRAIN_END], 'test': [TEST_START, TEST_END],
         'features': FEATURES, 'candidate_min_t2_records': 50, 'domains': counts,
         'publication_timestamp_verified': False, 'bootstrap_month_block': 3, 'bootstrap_draws': 1999,
         'historical_context_available_for_heldout_groups': True,
         'feature_missing': 't-3/t-12 missing indicators with t-2 fallback; no missing outcome substituted',
         'coverage': 'Share of realized minutes among issued keys with observed outcomes; unresolved selected keys counted separately.',
         'score_target': 'log1p observed monthly total departure delay minutes (late threshold 15); eligible universe not conditioned on outcomes.',
         'binary_target': 'Training-domain 90th percentile cutoff; evaluation restricted to issued candidates with observed outcomes. Calibration is diagnostic only.'})


if __name__ == '__main__':
    main()
