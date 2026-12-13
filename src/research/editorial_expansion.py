"""Evidence-backed case studies inserted into the first four volumes and the synthesis."""

from pathlib import Path
import re
from functools import lru_cache

import numpy as np
import pandas as pd

from .common import ROOT
from .edition_charts import read, months
from .final_report import table
from .publication import tex

ESSAYS=ROOT/'docs'/'publication'/'case-studies'
BASELINE_CJK={1:1344,2:1173,3:1777,4:1525}


def pct(a,b,d=2):
    return f'{100*a/b:.{d}f}%'


def n(x):
    return f'{int(x):,}'


def pp(v):
    return f'{v:+.2f}'


@lru_cache(maxsize=1)
def numbers():
    d={}; m=months().sort_values('month'); q=read('U02'); g=read('G13'); u=read('U06').sort_values('month'); t=read('turn-effects'); groups=m.groupby('year')
    for k in ('reporting','marketing'):
        o=q[q['product'].eq(k)]; d[k+'_start']=o.month.min(); d[k+'_end']=o.month.max()
        v=o.dropna(subset=['observed_zip_bytes','csv_bytes']); d[k+'_median']=f'{v.observed_zip_bytes.median()/2**20:.1f}'; d[k+'_p90']=f'{(v.csv_bytes/v.observed_zip_bytes).quantile(.90):.1f}'
    for y in [2019,2020,2025,2026]:
        u0=groups.get_group(y); z=u0.sum(numeric_only=True)
        for name,value in [('rows',n(z.records)),('arr',pct(z.late15,z.arrivals)),('cancel',pct(z.cancellations,z.records)),
                           ('heavy',pct(z.late60,z.late15)),('rate180',pct(z.late180,z.arrivals,3))]:d[f'y{y}_{name}']=value
    paired=q.query("month.str.startswith('2025')",engine='python').pivot(index='month',columns='product',values='observed_zip_bytes').dropna()
    v=paired.marketing-paired.reporting;d['archive_bigger']=str((v>0).sum()); d['archive_diff']=f'{v.median()/2**20:.2f}'
    bad=g.loc[g.one_to_one_report_share.idxmin()]; d.update(key_low_month=bad.month,key_low=f'{bad.one_to_one_report_share:.2f}%',key_low_dup=n(bad.duplicate_reporting_keys))
    v=read('F42');d['T100_shared']=pct(v.t100_common.sum(),v.t100_all.sum());d['T100_gap']=pct(v.absolute_departure_difference.sum(),v.t100_common.sum())
    cur=m[m.year>=2024];s=cur.sum(numeric_only=True); d['tail_missing']=pct(s.tail_missing,s.records);d['clock_missing']=pct(s.bad_dep_clock,s.records,6);d['arr_missing']=pct(s.arrival_missing,s.records,6)
    for name in ['tail_missing','bad_dep_clock','arrival_missing']:
        h=m.loc[m.year>=2000,['month',name,'records']].assign(r=lambda v:100*v[name]/v.records).nlargest(1,'r').iloc[0]; d[name+'_max']=f'{h.r:.6f}%' if h.r<.001 else f'{h.r:.3f}%';d[name+'_month']=h.month
    d['pair_share']=pct(u.paired.sum(),u.edges.sum());d['pair_edges']=n(u.edges.sum());d['short_share']=pct(u.short_edges.sum(),u.edges.sum());lo=u.loc[(u.paired/u.edges).idxmin()];hi=u.loc[(u.paired/u.edges).idxmax()];d['pair_min']=pct(lo.paired,lo.edges);d['pair_max']=pct(hi.paired,hi.edges);d['pair_min_month']=lo.month;d['pair_max_month']=hi.month
    wx=read('weather-matching').groupby('weather_band')[['edges','paired']].sum();d['wx_missing']=pct(wx.loc['unmatched','edges'],wx.edges.sum());d['wx_paired_missing']=n(wx.loc['unmatched','paired']);d['wx_adverse']=pct(wx.loc['adverse','edges'],wx.edges.sum())
    t0=t[t.design.eq('all')].set_index('contrast');d.update({f'turn_{k}':f'{t0.loc[k,"effect_pp"]:.2f}' for k in ('same','other','excess')})
    tgap=t[(t.design=='gap')&(t.contrast=='excess')].sort_values("stratum",key=lambda x:x.str.split("-").str[0].astype(int)); d['gap_values']='、'.join(f'{r.stratum} 分钟档 {r.effect_pp:.2f} 点' for r in tgap.itertuples())
    ap=read('airport-risk');top=ap.nlargest(10,'late_minutes');a=top.iloc[0];b=top.loc[top.minutes_per_report.idxmin()];d.update(airport_top=a.airport,airport_top_minutes=f'{a.late_minutes/1e6:.1f}',airport_top_share=pct(top.late_minutes.sum(),ap.late_minutes.sum()),airport_unit=b.airport,airport_unit_minutes=f'{b.minutes_per_report:.1f}',airport_top_per=f'{a.minutes_per_report:.1f}')
    nn=read('network-year').set_index('year');d.update(network_early=n(nn.loc[2000,'edges']),network_late=n(nn.loc[2025,'edges']),network_density_early=f'{100*nn.loc[2000,"density"]:.2f}%',network_density_late=f'{100*nn.loc[2025,"density"]:.2f}%')
    week=read('weekday-hour.parquet').groupby('hour').agg({'arrivals':'sum','late15':'sum'}); s=week.loc[6:23]; rate=s.late15/s.arrivals; d.update(hour_high=f'{rate.idxmax():02d}:00',hour_low=f'{rate.idxmin():02d}:00',hour_high_rate=f'{100*rate.max():.2f}%',hour_low_rate=f'{100*rate.min():.2f}%')
    ranks=read('F44');f=ranks.iloc[(ranks.boardings_rank-ranks.minutes_rank).abs().argmax()];d.update(rank_airport=f.airport,rank_min=str(f.minutes_rank),rank_people=str(f.boardings_rank))
    china=read('china-airports-2025');cn=(china.passengers_2025-china.passengers_2024_as_reported).nlargest(2);d.update(cn_head=pct(china.nlargest(10,'passengers_2025').passengers_2025.sum(),china.passengers_2025.sum()),cn_growth=f'{cn.iloc[0]/1e6:.2f}')
    model=read('model-month').query('fraction==.1');cmp=read('model-effects').query("rule=='gradient' and fraction==.1").set_index('domain'); tmp=model.query("domain=='temporal' and rule=='gradient'"); d.update(model_candidates=n(tmp.issued.sum()),model_slots=n(tmp.selected.sum()),model_incomplete=n((tmp.selected-tmp.selected_observed).sum()))
    for k in cmp.index:d[k+'_gain']=pp(cmp.loc[k,'delta_pp']);d[k+'_win']=str(cmp.loc[k,'win_months'])
    pr=read('model-classification').query("domain=='temporal'").set_index('rule');d.update(grad_ap=f'{pr.loc["gradient","ap"]:.3f}',volume_ap=f'{pr.loc["volume_probability","ap"]:.3f}',grad_brier=f'{pr.loc["gradient","brier"]:.3f}',volume_brier=f'{pr.loc["volume_probability","brier"]:.3f}')
    r=read('replay-pairs').query('budget_per_100==50 and efficiency==.7');low=r.loc[r.risk_vs_uniform.idxmin()];high=r.loc[r.risk_vs_uniform.idxmax()]
    d.update(replay_gain=pp(r.risk_vs_uniform.mean()),replay_negative=str((r.risk_vs_uniform<0).sum()),replay_lo=pp(low.risk_vs_uniform),replay_hi=pp(high.risk_vs_uniform),replay_lo_month=low.month,replay_hi_month=high.month,regret=f'{r.risk_regret.mean():.2f}')
    return d


def blocks(vol,chapter):
    path=ESSAYS/f'{vol:02}.txt'; src=path.read_text(encoding='utf-8'); sections=re.split(r'(?m)^#\s+\d+\s*\n',src)[1:]
    if chapter>=len(sections):return []
    text=re.sub(r'\{([A-Za-z0-9_]+)\}',lambda m:numbers()[m[1]],sections[chapter])
    return [(line.startswith('## '),line.removeprefix('## ').strip()) for line in text.splitlines() if line.strip()]


def prose(vol,chapter):
    return '\n'.join(r'\EvidenceTopic{'+tex(text)+'}' if header else tex(text)+r'\par' for header,text in blocks(vol,chapter))


def added_cjk(vol):
    return sum(len(re.findall(r'[\u3400-\u9fff]',x)) for i in range(8) for is_head,x in blocks(vol,i) if not is_head)


def check_prose():
    counts={n:added_cjk(n) for n in range(1,6)}
    for n,start in BASELINE_CJK.items():
        if counts[n] < 2*start:raise ValueError(f'Volume {n} needs at least {2*start} new CJK prose characters; got {counts[n]}')
    return counts
