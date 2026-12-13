"""Re-run the original allocation engine from the identified, frozen edge caches."""

import sys

import numpy as np
import pandas as pd

from .assets import turns_files
from .common import AUDIT, ROOT, TABLES, dump, fingerprint, relative


def canonical(out, key, values):
    t=pd.DataFrame(out)
    if t.empty or t.duplicated(key).any():
        raise ValueError('Replay output is empty or has duplicate scenarios')
    return t.sort_values(key)[key+values].reset_index(drop=True)


def main():
    sys.path.insert(0,str(ROOT/'src'))
    try:
        from turns import replay, stress_replay
    finally:
        sys.path.pop(0)
    files=turns_files()
    # Preserve the physical row order and dtypes used by the frozen tie-breaking hash.
    columns=['airport','carrier','daypart','operating_day','scheduled_utc','prior_delay','dep_delay','gap']
    edges=pd.concat((pd.read_parquet(p,columns=columns).assign(month=(ROOT/p).name[:7]) for p in files),ignore_index=True)
    keys=['month','budget_per_100','efficiency','strategy']
    value=['eligible','inserted','proxy','proxy_per_100']
    rebuilt=canonical([r|{'month':m['month']} for m in replay(edges) for r in m['scenarios']],keys,value)
    frozen=canonical(pd.read_csv(TABLES/'replay-scenarios.csv'),keys,value)
    matches=rebuilt[keys].equals(frozen[keys]) and np.allclose(rebuilt[value],frozen[value],rtol=0,atol=1e-8)
    rebuilt.to_csv(TABLES/'replay-rebuilt.csv',index=False)
    capped=canonical(stress_replay(edges),['month','cap_pct','efficiency','strategy'],
                     ['eligible','capacity_blocks','requested','inserted','proxy','max_unit_blocks'])
    capped['spent_pct']=100*capped.inserted/capped.requested
    capped['proxy_per_100']=100*capped.proxy/capped.inserted
    # 同月各规则共享容量和预算，检查实际放置量后再比较代理分数。
    paired=capped.groupby(['month','cap_pct','efficiency'])[['eligible','inserted','requested']].nunique()
    if paired.max().max()!=1 or (capped.inserted>capped.requested).any() or (capped.proxy>capped.inserted).any():
        raise ValueError('Capacity scenarios do not share the same feasible resources')
    capped.to_csv(TABLES/'replay-capacity-rebuilt.csv',index=False)
    dump(AUDIT/'replay-rebuild.json', {'cached_edges':len(edges),'cached_months':edges.month.nunique(),
         'equal_budget_rows':len(rebuilt),'capacity_rows':len(capped),'matches_frozen':bool(matches),
         'max_abs_proxy_delta':float((rebuilt.proxy-frozen.proxy).abs().max()) if rebuilt[keys].equals(frozen[keys]) else None,
         'script':'src/turns.py','cache_sha256':{relative(ROOT/p):fingerprint(ROOT/p) for p in files},
         'limitation':'Rebuilt from existing eligible edges, not raw rotations. Test eligibility includes realized data quality. Not a real-time policy evaluation.'})
    if not matches:
        raise ValueError('Equal-budget replay did not exactly reproduce frozen results; inspect audit')
    print(f'{len(edges):,} cached edges: {len(rebuilt)} exact replay scenarios; {len(capped)} capacity scenarios')


if __name__ == '__main__':
    main()
