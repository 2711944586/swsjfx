"""Compare NOAA products at common, uniquely observed station instants in 2025."""

import json
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from acquire import ROOT, write_json
from analyze import OUT
from weather import load_ghcn, load_weather


def main():
    manifest=ROOT/'data/manifest/noaa.json'
    base=json.loads(manifest.read_text(encoding='utf-8'))
    research=json.loads((OUT/'research.json').read_text(encoding='utf-8'))
    ghcn={r['airport']:r['station'] for r in base['files'] if r['product']=='GHCNh' and r['status']=='passed'}
    isd={r['airport']:r['station'] for r in base['files'] if r['product']=='ISD' and r['year']==2025 and r['status']=='passed'}
    codes=sorted(ghcn.keys() & isd.keys())
    metadata, frames=[],[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        g=list(pool.map(load_ghcn,[(a,ghcn[a],2025) for a in codes]))
        i=list(pool.map(load_weather,[(a,isd[a],2025) for a in codes]))
    for (mg,x),(mi,y) in zip(g,i):
        code=mg['airport']
        if not ghcn[code].endswith(isd[code][-5:]):raise ValueError(f'No common WBAN at {code}')
        trial={'airport':code,'isd':mi,'ghcnh':mg,'pairs':0}
        if x is not None and y is not None:
            x=x[x.quality_tier.eq('ghcn_flagged')].copy(); y=y.drop_duplicates('obs_utc',keep=False).copy()
            for f in (x,y):f['obs_utc']=pd.to_datetime(f['obs_utc']).astype('datetime64[us]')
            p=x.merge(y,on='obs_utc',validate='one_to_one',suffixes=('_g','_i'))
            p['airport']=code;p['wind_diff_ms']=p.wind_ms_g-p.wind_ms_i;p['vis_diff_m']=p.visibility_m_g-p.visibility_m_i
            trial.update(ghcn_screened=len(x),isd_unique=len(y),pairs=len(p))
            frames.append(p[['airport','wind_diff_ms','vis_diff_m']])
        metadata.append(trial);print(code,trial['pairs'],flush=True)
    if not frames or not sum(m['pairs'] for m in metadata):raise ValueError('No common timestamps')
    f=pd.concat(frames,ignore_index=True)
    f['wind_diff_ms']=f.wind_diff_ms.round(4);f['vis_diff_m']=f.vis_diff_m.round(2)
    write_json(OUT/'weather-overlap.json',{'snapshot':research['snapshot'],'stations':metadata,'distributions':[
        {'airport':a,'metric':metric,'difference':float(v),'pairs':int(n)}
        for metric in ('wind_diff_ms','vis_diff_m') for (a,v),n in f.groupby(['airport',metric]).size().items()],
        'contract':'Same WBAN, exact UTC minute, GHCNh source 223 good quality only; remove entire duplicated ISD timestamps; GHCNh minus ISD. Shared archival lineage does not establish independence.'})


if __name__=='__main__':
    main()
