"""Recalculate diagnostics on the audited scenario-month aggregate."""

import json

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import average_precision_score, brier_score_loss, precision_recall_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from acquire import write_json
from analyze import FLAGS, FLOATS, KEY, OUT, features


def estimator(model, flags=FLAGS, numeric=FLOATS):
    return make_pipeline(ColumnTransformer([
        ('cat', OneHotEncoder(handle_unknown='ignore'), flags),
        ('num', StandardScaler(), numeric),
    ]), model)


def coverage(test, rules):
    for month, part in test.groupby('month'):
        total = part.minutes.sum()
        if not total:
            continue
        for rule in rules:
            ranked = (part.sort_values([rule, *KEY], ascending=[False, True, True, True])
                      .minutes.fillna(0).cumsum().to_numpy()) if rule != 'random' else None
            for fraction in (0, .01, .02, .05, .10, .15, .20, .30, .40, .50, .60, .75, .90, 1):
                k = int(np.ceil(fraction * len(part)))
                value = k / len(part) if ranked is None else ranked[k-1] / total if k else 0
                yield dict(month=month, rule=rule, fraction=fraction, k=k,
                           candidates=len(part), minutes=float(total), coverage=float(value))


def build(cube, reference):
    observed = cube.groupby('month').flights.sum()
    totals = {r['month']: r['records'] for r in reference['audit'] if r['status'] == 'passed'}
    if set(observed.index) != set(totals) or any(observed[m] > n for m, n in totals.items()):
        raise ValueError('Scenario months or counts do not match frozen reporting audit')
    data = features(cube)
    train = data[data.month.between('2018-01', '2024-12') & data.flights.gt(0)]
    test = data[data.month.between('2025-01', '2025-12')].copy()
    if train.empty or test.empty:
        raise ValueError('Fixed development and test windows are required')
    test['volume'] = test.lag_volume
    test['historical'] = test.lag_rate
    test['historical_minutes'] = test.lag_rate * test.lag_volume / 100
    ablations = []
    for label, flags, numeric in (
        ('full', FLAGS, FLOATS), ('no_local_history', FLAGS, FLOATS[2:]),
        ('no_entity_ids', FLAGS[2:], FLOATS), ('no_calendar', FLAGS[:-1], FLOATS),
        ('no_daypart', [c for c in FLAGS if c != 'daypart'], FLOATS),
    ):
        model = estimator(Ridge(alpha=40), flags, numeric)
        model.fit(train, 100 * train.minutes / train.flights, ridge__sample_weight=np.sqrt(train.flights))
        part = test.assign(model=model.predict(test).clip(min=0))
        part['ridge_minutes'] = part.model * part.lag_volume / 100
        selected = [r for r in coverage(part, ['ridge_minutes']) if r['fraction'] == .10]
        if label == 'full':
            test = part
            original = next(r for r in reference['q3'] if r['domain'] == 'year_2025')
            by_month = {r['month']: r for r in original['monthly']}
            if set(by_month) != {r['month'] for r in selected}:
                raise ValueError('Frozen test month support differs')
            for row in selected:
                check = by_month[row['month']]
                if (row['candidates'] != check['candidates'] or row['k'] != check['k']
                        or row['minutes'] != check['minutes']
                        or abs(row['coverage'] - check['ridge_minutes']) > 1e-8):
                    raise ValueError(f'Cannot reproduce frozen ranking row: {row["month"]}')
        ablations.extend(dict(month=r['month'], variant=label, coverage=r['coverage'], candidates=r['candidates'])
                         for r in selected)

    matched = test[test.flights.gt(0)].copy()
    airport_size = train.groupby('airport_id').lag_volume.sum()
    tier = pd.qcut(airport_size, 3, labels=['小', '中', '大'])
    matched['size'] = matched.airport_id.map(tier).astype(object).fillna('未见')
    matched['absolute_error'] = abs(matched.ridge_minutes - matched.minutes)
    errors = matched.groupby(['size', 'daypart'], as_index=False).agg(
        observations=('absolute_error', 'size'), mae=('absolute_error', 'mean'))

    dev = train[train.month.le('2023-12')]
    cal = train[train.month.between('2024-01', '2024-06')]
    cutoff = float(dev.minutes.quantile(.90))
    class_model = estimator(LogisticRegression(max_iter=800, C=.5, solver='liblinear'))
    class_model.fit(dev, dev.minutes.ge(cutoff))
    calibrator = LogisticRegression(solver='lbfgs').fit(
        class_model.decision_function(cal).reshape(-1, 1), cal.minutes.ge(cutoff))
    raw = class_model.predict_proba(matched)[:, 1]
    prob = calibrator.predict_proba(class_model.decision_function(matched).reshape(-1, 1))[:, 1]
    actual = matched.minutes.ge(cutoff).to_numpy()
    scores = {'raw': raw, 'calibrated': prob, 'volume': matched.volume.to_numpy(),
              'historical_minutes': matched.historical_minutes.to_numpy()}
    pr, metrics, reliability = [], [], []
    for rule, score in scores.items():
        p, r, _ = precision_recall_curve(actual, score)
        pr.extend(dict(rule=rule, recall=float(y), precision=float(x)) for x, y in zip(p, r))
        metrics.append(dict(rule=rule, average_precision=float(average_precision_score(actual, score)),
                            brier=float(brier_score_loss(actual, score)) if rule in ('raw', 'calibrated') else None))
        if rule in ('raw', 'calibrated'):
            for b in range(10):
                mask = np.minimum((score * 10).astype(int), 9) == b
                if mask.any():
                    reliability.append(dict(rule=rule, bin=b, n=int(mask.sum()),
                                            predicted=float(score[mask].mean()), actual=float(actual[mask].mean())))
    return dict(snapshot=reference['snapshot'], scope='2025 matched scenario-months; not flight-level D-1',
                training_rows=len(dev), calibration_rows=len(cal), tested_rows=len(matched),
                cutoff_minutes=cutoff, prevalence=float(actual.mean()), metrics=metrics, pr=pr,
                reliability=reliability, coverage=list(coverage(test, ('model', 'volume', 'historical',
                    'ridge_minutes', 'historical_minutes', 'random'))), errors=errors.to_dict('records'),
                ablations=ablations)


if __name__ == '__main__':
    reference = json.loads((OUT / 'research.json').read_text(encoding='utf-8'))
    result = build(pd.read_csv(OUT / 'scenario-monthly.csv'), reference)
    write_json(OUT / 'ranking-diagnostics.json', result)
    print(result['snapshot'], result['tested_rows'], result['metrics'])
