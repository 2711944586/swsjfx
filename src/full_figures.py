"""Generate the F01-F48 core and supplementary publication figure set.

The script deliberately keeps unsupported evidence visible. A status figure is used
when the requested source is unavailable; it is not a fabricated analytical result.
"""

from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import airportsdata
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from matplotlib.path import Path as MplPath
from matplotlib.patches import PathPatch
import numpy as np
import pandas as pd

from project_paths import ROOT, EVIDENCE, DELIVERY as OUT, FIGURES as FIG, SOURCES as SOURCE, REGISTRY as REGISTRY_DIR
from compact_figures import make_compact

REGISTRY = REGISTRY_DIR / 'figure-registry.json'

NAVY = "#172E4B"
TEAL = "#24618D"
OCHRE = "#9D4724"
SLATE = "#4B5968"
MINT = "#D9E5F0"
GRID = "#DEE6ED"
RED = "#A53A4F"
PALETTE = [NAVY, TEAL, OCHRE, "#69487C", "#346957", "#826724"]

CATALOG = {
    "F01": "月度覆盖矩阵", "F02": "数据筛选漏斗", "F03": "延误率与取消率对齐图",
    "F04": "季节子序列", "F05": "固定覆盖指数折线", "F06": "分组差值森林图",
    "F07": "分组留存条", "F08": "数据可用期甘特图", "F09": "流量与风险四象限",
    "F10": "经验累积分布", "F11": "承运人箱线与离群点", "F12": "星期×时段热力图",
    "F13": "漏斗区间图", "F14": "规模与构成瀑布分解", "F15": "分位差图",
    "F16": "排名变化斜率图", "F17": "条件转移热力图", "F18": "航线地理地图",
    "F19": "同机航段时间轴", "F20": "聚合传播路径流图", "F21": "共同事件对齐时间带",
    "F22": "二维密度六边图", "F23": "同机与异机差值森林图", "F24": "传播链长阶梯图",
    "F25": "特征时点泳道", "F26": "基线与模型哑铃图", "F27": "PR曲线",
    "F28": "Top-K累计负担覆盖曲线", "F29": "校准曲线及频数", "F30": "机场规模×时段误差矩阵",
    "F31": "特征贡献与消融点图", "F32": "滚动评估区间带", "F33": "同预算配对收益差",
    "F34": "预算与收益前沿", "F35": "敏感性龙卷风图", "F36": "策略资源分配矩阵",
    "F37": "遗憾值阶梯图", "F38": "候选稳定性点阵", "F39": "仿真可信度压力带",
    "F40": "资源约束填充条", "F41": "报告版与营销版匹配组成", "F42": "BTS与T-100一致性散点",
    "F43": "GHCNh与ISD站点差值图", "F44": "FAA与BTS对齐小倍图", "F45": "天气事件地图与索引",
    "F46": "来源一致性矩阵", "F47": "试点二维矩阵", "F48": "多情景平行坐标图",
    "G01": "机场延误负担帕累托分布", "G02": "机场月风险分布与尾部",
    "G03": "高流量机场年度风险热图", "G04": "全期月份季节热图",
    "G05": "星期晚到率与区间", "G06": "到港与出港风险对应",
    "G07": "航线流量与晚到负担", "G08": "到港延误等级构成",
    "G09": "延误原因分钟构成", "G10": "取消原因结构",
    "G11": "OPSNET与BTS机场月对照", "G12": "BTS与T-100差异分布",
    "G13": "报告版与营销版逐月匹配率", "G14": "传播差异分层森林图",
    "G15": "回放预算与吸收效率响应", "G16": "容量压力情景热图",
}


def turn_edge_files():
    import hashlib
    from turns import SQL
    zones = pd.DataFrame([{'code':c,'tz':r['tz']} for c,r in airportsdata.load('IATA').items()
                          if r['tz'] and r['country'] in {'US','PR','VI','GU','AS','MP'}])
    contract = hashlib.sha256((SQL + json.dumps(zones.to_dict('records'))).encode()).hexdigest()[:10]
    return [ROOT / 'data/warehouse/turns' / f"{r['month']}-{r['sha256'][:12]}-{contract}.parquet"
            for r in load_json('research.json')['audit'] if r['status']=='passed' and r['month'] >= '2024-01'
            and (ROOT / 'data/warehouse/turns' / f"{r['month']}-{r['sha256'][:12]}-{contract}.parquet").exists()]


def turn_density():
    files = turn_edge_files()
    if not files:
        return pd.DataFrame()
    import duckdb
    with duckdb.connect() as conn:
        return conn.execute('''select case when gap<60 then '20–59' when gap<120 then '60–119'
                           else '120–240' end as slack, prior_delay, dep_delay, count(*) as edges
                    from read_parquet($files) where prior_delay>0 group by all order by 1,2,3''',
                    {'files': [str(p) for p in files]}).fetchdf()


def availability_table(audit, research, marketing, t100, opsnet, faa):
    records = []
    def add(source, months, detail):
        for month in sorted(set(months)):
            records.append({'来源':source,'月':month,'口径':detail})
    add('D01 报告承运人', audit.month.tolist(), '通过逐月审计')
    add('ASA 历史聚合', [r['month'] for r in research['legacy']['coverage']], '仅非重叠补档')
    add('D02 营销承运人', [r['month'] for r in marketing.get('months',[]) if r['status']=='passed'], '完成月度配对')
    add('D03 T-100', [r['month'] for r in t100.get('comparison',[])], '共同月份')
    for product in ('ISD','GHCNh'):
        noaa = json.loads((ROOT/'data/manifest/noaa.json').read_text(encoding='utf-8'))
        add(product, [str(m) for r in noaa['files'] if r['status']=='passed' and r['product'].casefold()==product.casefold()
                      for m in pd.period_range(r['first'][:7], r['last'][:7],freq='M')], '至少一个站点的首末观察月之间')
    add('D06 FAA OPSNET', [r['month'] for r in opsnet.get('panel',[])], '机场月共同支持')
    add('FAA 年度登机量', [f"{r['year']}-07" for r in faa.get('annual',[])], '年度观测，标在年中')
    return pd.DataFrame(records)


def turn_flow_table():
    files = turn_edge_files()
    if not files:
        return pd.DataFrame()
    import duckdb
    with duckdb.connect() as conn:
        return conn.execute("""
            select case when prior_delay < 15 then '前序 <15 分钟'
                        when prior_delay < 60 then '前序 15–59 分钟'
                        else '前序 ≥60 分钟' end as inbound,
                   case when dep_delay < 15 then '后序 <15 分钟'
                        when dep_delay < 60 then '后序 15–59 分钟'
                        else '后序 ≥60 分钟' end as outbound,
                   count(*) as edges
            from read_parquet($files)
            where placebo is not null
            group by inbound, outbound
            order by inbound, outbound
        """, {"files": [str(p) for p in files]}).fetchdf()


def one_turn_edge():
    files = turn_edge_files()
    if not files:
        return None
    for path in files:
        frame = pd.read_parquet(path, columns=["iata", "operating_day", "scheduled_utc", "prior_delay", "dep_delay", "gap", "inbound_origin", "outbound_dest", "placebo"])
        valid = frame[frame.placebo.notna() & frame.gap.between(20, 240)]
        if not valid.empty:
            return valid.iloc[len(valid) // 2].to_dict()
    return None


def load_json(name, default=None):
    path = EVIDENCE / name
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def finite(df, columns):
    return df.replace([np.inf, -np.inf], np.nan).dropna(subset=columns)


def save_source(fid, data):
    if isinstance(data, pd.DataFrame):
        data.to_csv(SOURCE / f"{fid}.csv", index=False, encoding="utf-8-sig")
    else:
        pd.DataFrame(data).to_csv(SOURCE / f"{fid}.csv", index=False, encoding="utf-8-sig")


def style(ax, grid=True):
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#B8C9C5"); ax.spines["bottom"].set_color("#B8C9C5")
    ax.tick_params(colors=SLATE, labelsize=9)
    if grid:
        ax.grid(axis="y", color=GRID, linewidth=.7, zorder=0)
        ax.set_axisbelow(True)


def finish(ax, title, note=None):
    if title:
        ax.set_title(title, loc="left", fontsize=14, fontweight="bold", color=NAVY, pad=11)
    if note:
        ax._publication_note = note
    style(ax)


def airport_label(ax, code, xy):
    # Separate the New York metro labels while keeping their geographic anchors.
    dx,dy={'EWR':(-23,0),'LGA':(6,10),'JFK':(7,-11)}.get(code,(4,4))
    ax.annotate(code,xy,xytext=(dx,dy),textcoords='offset points',fontsize=10,color=NAVY,
                arrowprops=dict(arrowstyle='-',lw=.6,color=SLATE) if code in {'EWR','LGA','JFK'} else None)


def status_figure(ax, fid, title, message, source):
    ax.axis("off")
    ax.text(.04, .78, fid, fontsize=24, color=OCHRE, fontweight="bold")
    ax.text(.04, .60, title, fontsize=14, color=NAVY, fontweight="bold")
    ax.text(.04, .42, message, fontsize=13, color=SLATE, wrap=True, va="top")
    ax.text(.04, .12, f"状态：证据未取得；来源：{source}", fontsize=10, color=RED)


def save(fid, fig, data, source, status="已完成", limitation=""):
    FIG.mkdir(parents=True, exist_ok=True); SOURCE.mkdir(parents=True, exist_ok=True)
    notes = list(dict.fromkeys(getattr(ax, '_publication_note', '') for ax in fig.axes))
    limitation = ' '.join(filter(None, (limitation, *(n for n in notes if n and n not in limitation))))
    if status != '数据不可得/尚未执行':
        # Matplotlib's constrained layout cannot solve colorbar grids with zero padding.
        fig.set_layout_engine('tight', pad=1.5, w_pad=1.8, h_pad=2.1)
        fig.canvas.draw()
    pdf, png, svg = (FIG / f"{fid}.{ext}" for ext in ('pdf','png','svg'))
    fig.savefig(pdf, facecolor="white", bbox_inches="tight")
    fig.savefig(png, dpi=300, facecolor="white", bbox_inches="tight")
    fig.savefig(svg, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    save_source(fid, data)
    return {"图号": fid, "图名": CATALOG[fid], "状态": status,
            "PDF": pdf.relative_to(OUT).as_posix(), "PNG": png.relative_to(OUT).as_posix(), "SVG": svg.relative_to(OUT).as_posix(),
            "源数据": (SOURCE / f"{fid}.csv").relative_to(OUT).as_posix(),
            "来源": source, "限制": limitation}


def make_status(fid, message, source):
    fig, ax = plt.subplots(figsize=(8, 4.5)); status_figure(ax, fid, CATALOG[fid], message, source)
    return save(fid, fig, pd.DataFrame({"状态": ["未取得"]}), source, "数据不可得/尚未执行", message)


def prediction_diagnostics(d):
    source = 'ranking-diagnostics.json · 2025 固定测试'
    limit = '月度场景分类，仅对已观察且符合候选规则的场景评估；不是逐班 D-1。'
    rules = {'model': 'Ridge 强度', 'ridge_minutes': 'Ridge 总分钟', 'volume': '按量',
             'historical': '历史强度', 'historical_minutes': '历史负担', 'random': '随机期望',
             'raw': '逻辑回归原始概率', 'calibrated': '逻辑回归校准概率'}
    f = pd.DataFrame(d['pr']); metrics = {r['rule']: r for r in d['metrics']}
    fig, ax = plt.subplots(figsize=(8, 4.7))
    for rule, color in zip(['raw', 'volume', 'historical_minutes'], PALETTE):
        g = f[f.rule == rule]
        ax.step(g.recall, g.precision, where='post', lw=1.6, color=color,
                label=f"{rules[rule]} · AP {metrics[rule]['average_precision']:.3f}")
    ax.axhline(d['prevalence'], ls='--', color=SLATE, label='测试阳性比例')
    ax.set(xlabel='召回率', ylabel='精确率', xlim=(0, 1), ylim=(0, 1.03)); ax.legend(frameon=False)
    finish(ax, f"F27 高负担分类：{d['tested_rows']:,} 个场景月")
    yield save('F27', fig, f.assign(n=d['tested_rows'], prevalence=d['prevalence'], threshold=d['cutoff_minutes'],
        average_precision=f.rule.map(lambda r: metrics[r]['average_precision'])), source, '已完成但有限制', limit)

    f = pd.DataFrame(d['coverage']); fig, ax = plt.subplots(figsize=(8, 4.7))
    for (rule, g), color in zip(f.groupby('rule'), PALETTE):
        avg = g.groupby('fraction').coverage.mean()
        ax.plot(100*avg.index, 100*avg, lw=1.7, color=color, label=rules[rule],
                linestyle='--' if rule == 'random' else '-')
    ax.axvline(10, color=SLATE, ls=':', lw=1); ax.legend(frameon=False, ncol=2)
    ax.set(xlabel='各月入选名额（%）', ylabel='各月真实分钟覆盖的均值（%）', xlim=(0, 100), ylim=(0, 103))
    finish(ax, 'F28 候选名额与真实负担覆盖')
    yield save('F28', fig, f, source, '已完成但有限制', '各规则使用共同候选集；统计量按月等权。')

    f = pd.DataFrame(d['reliability']); fig, (ax, counts) = plt.subplots(1, 2, figsize=(9, 4.6))
    ax.plot([0, 1], [0, 1], '--', color=SLATE)
    for (rule, g), color, offset in zip(f.groupby('rule'), PALETTE, [-.18, .18]):
        ax.plot(g.predicted, g.actual, 'o-', color=color,
                label=f"{rules[rule]} · Brier {metrics[rule]['brier']:.5f}")
        counts.bar(g.bin + offset, g.n, width=.34, color=color)
    ax.set(xlabel='平均预测概率', ylabel='观察发生率', xlim=(0, 1), ylim=(0, 1)); ax.legend(frameon=False, fontsize=9)
    counts.set(xlabel='预测概率十分箱（0–9）', ylabel='样本数'); counts.set_yscale('log'); style(counts)
    finish(ax, 'F29 校准与分箱支持')
    yield save('F29', fig, f.assign(brier=f.rule.map(lambda r: metrics[r]['brier'])), source, '已完成但有限制', limit)

    f = pd.DataFrame(d['errors']); mae = f.pivot(index='size', columns='daypart', values='mae')
    n = f.pivot(index='size', columns='daypart', values='observations').reindex_like(mae)
    fig, ax = plt.subplots(figsize=(8, 4.1)); h = ax.imshow(mae.where(n >= 30), cmap='YlGnBu', aspect='auto')
    for i, j in np.ndindex(mae.shape):
        label = f'{mae.iloc[i,j]:,.0f}\nn={n.iloc[i,j]:,.0f}' if n.iloc[i,j] >= 30 else '不足'
        ax.text(j, i, label, ha='center', va='center', color='white' if h.norm(mae.iloc[i,j]) > .64 and n.iloc[i,j] >= 30 else NAVY)
    ax.set(yticks=range(len(mae)), yticklabels=mae.index, xticks=range(len(mae.columns)),
           xticklabels=[f'{4*t:02d}:00' for t in mae.columns], xlabel='当地计划出港四小时段', ylabel='训练期机场规模')
    fig.colorbar(h, ax=ax, label='MAE / 场景月分钟'); finish(ax, 'F30 分组误差与支持'); ax.grid(False)
    yield save('F30', fig, f, source, '已完成但有限制', '仅含有观察记录的候选；每格少于 30 个场景月不显示。')

    f = pd.DataFrame(d['ablations']); base = f[f.variant == 'full'].set_index('month').coverage
    f['difference_pp'] = 100 * (f.coverage - f.month.map(base)); fig, ax = plt.subplots(figsize=(8, 4.1))
    labels = {'no_calendar':'移除月份类别', 'no_daypart':'移除时段类别',
              'no_entity_ids':'移除机场与承运人 ID', 'no_local_history':'移除本地滞后特征'}
    for i, (rule, g) in enumerate(f[f.variant != 'full'].groupby('variant')):
        ax.scatter(g.difference_pp, [i]*len(g), alpha=.40, color=TEAL)
        ax.scatter(g.difference_pp.mean(), i, marker='D', s=65, color=OCHRE, zorder=3)
        ax.text(.99, i-.15, labels[rule], transform=ax.get_yaxis_transform(), ha='right', color=NAVY)
    ax.axvline(0, color=SLATE, ls='--'); ax.set(yticks=[], ylim=(-.5, 3.5), xlabel='相对完整模型覆盖差（百分点）')
    finish(ax, 'F31 特征组消融：逐月差与均值')
    yield save('F31', fig, f, source, '已完成但有限制', '保持训练窗、候选集和总分钟排序口径；不等同单条预测特征解释。')


def supplementary(q, airports, departures, routes, turns, t100, marketing):
    def emit(fid, fig, ax, table, source, limit):
        finish(ax, f'{fid}  {CATALOG[fid]}')
        return save(fid, fig, table, source, '已完成但有限制', limit)

    if not airports.empty:
        a = airports.groupby('airport', as_index=False)[['arrivals','late','minutes']].sum().sort_values('minutes',ascending=False)
        a['airport_share']=np.arange(1,len(a)+1)/len(a)
        a['cum_minutes_share']=a.minutes.cumsum()/a.minutes.sum()
        fig,ax=plt.subplots(figsize=(8,4.4)); ax.fill_between(100*a.airport_share,0,100*a.cum_minutes_share,color=MINT)
        ax.plot(100*a.airport_share,100*a.cum_minutes_share,color=TEAL,lw=2); ax.plot([0,100],[0,100],ls='--',color=SLATE)
        ax.set(xlabel='目的机场累计占比（%）',ylabel='晚到分钟累计占比（%）')
        yield emit('G01',fig,ax,a,'q1.airports','按全期晚到分钟从高到低累积；虚线表示均等份额。')

        d=airports[airports.arrivals.ge(100)].copy(); d['rate']=100*d.late/d.arrivals
        top=a.nlargest(10,'arrivals').airport.tolist(); right=d[d.airport.isin(top)]
        fig,ax=plt.subplots(figsize=(8.6,5.1)); parts=ax.violinplot([right.loc[right.airport==k,'rate'] for k in top],vert=False,showmedians=True)
        for b in parts['bodies']: b.set_facecolor(TEAL); b.set_alpha(.45)
        ax.set(yticks=np.arange(1,len(top)+1),yticklabels=top,xlabel='机场月到港晚到率（%）'); ax.invert_yaxis()
        yield emit('G02',fig,ax,right,'q1.airports','有效到港至少 100 班；每个机场月等权，形状为核密度。')

        t=d.assign(year=d.month.str[:4]).query("year >= '2018' and airport in @top").groupby(['airport','year'],as_index=False)[['arrivals','late']].sum()
        t['rate']=100*t.late/t.arrivals; mat=t.pivot(index='airport',columns='year',values='rate').reindex(top)
        fig,ax=plt.subplots(figsize=(9,5.1)); im=ax.imshow(mat,cmap='YlGnBu',aspect='auto'); fig.colorbar(im,ax=ax,label='晚到率（%）')
        ax.set(xticks=range(len(mat.columns)),xticklabels=mat.columns,yticks=range(len(mat)),yticklabels=mat.index)
        yield emit('G03',fig,ax,t,'q1.airports','目的机场按全期有效到港选取，2026 为不完整年。')

        t=airports.groupby('month',as_index=False)[['arrivals','late']].sum()
        t['year'],t['month_no']=t.month.str[:4],t.month.str[-2:]; t['rate']=100*t.late/t.arrivals
        mat=t.pivot(index='year',columns='month_no',values='rate').reindex([str(i) for i in range(int(t.year.min()),int(t.year.max())+1)])
        fig,ax=plt.subplots(figsize=(8,7.1)); im=ax.imshow(mat,cmap='YlGnBu',aspect='auto'); fig.colorbar(im,ax=ax,label='晚到率（%）')
        ax.set(xticks=range(12),xticklabels=mat.columns,yticks=range(0,len(mat),2),yticklabels=mat.index[::2]); ax.set_xlabel('月份')
        yield emit('G04',fig,ax,t,'q1.airports','只显示原生 BTS 月档，补档和原生分开；空格缺少原生月资料。')

    w=pd.DataFrame(q.get('weekday',[]))
    if not w.empty:
        w['rate']=100*w.late/w.arrivals; w['reference_half_width']=1.96*np.sqrt(w.rate*(100-w.rate)/w.arrivals)
        fig,ax=plt.subplots(figsize=(8,4)); ax.errorbar(w.rate,w.dow,xerr=w.reference_half_width,fmt='o',color=TEAL,capsize=3)
        ax.set(yticks=range(7),yticklabels=['周日','周一','周二','周三','周四','周五','周六'],xlabel='到港晚到率（%）'); ax.invert_yaxis()
        yield emit('G05',fig,ax,w,'q1.weekday','独立二项近似只提供朴素参考区间，不处理机场、航空公司和日期相关。')

    if not departures.empty and not airports.empty:
        v=airports.merge(departures,on=['month','airport_id'],suffixes=('_dest','_origin'),validate='one_to_one').query('arrivals >= 100 and departures >= 100').copy()
        v['arrival_pct']=100*v.late/v.arrivals; v['departure_pct']=100*v.departure_late/v.departures
        fig,ax=plt.subplots(figsize=(8,4.6)); h=ax.hexbin(v.arrival_pct,v.departure_pct,gridsize=48,mincnt=1,bins='log',cmap='YlGnBu')
        fig.colorbar(h,ax=ax,label='机场月计数（对数色阶）'); ax.set(xlabel='到港晚到率（%）',ylabel='出港晚到率（%）')
        yield emit('G06',fig,ax,v[['month','airport_id','arrivals','late','departures','departure_late','arrival_pct','departure_pct']],'q1.airports / q1.departures','同机场月对齐，不代表同一航班的联合结果。')

    if not routes.empty:
        r=routes.copy(); r['minutes_per_record']=r.minutes/r.flights
        fig,ax=plt.subplots(figsize=(8.2,4.7)); h=ax.scatter(r.flights,r.minutes_per_record,c=r.minutes,cmap='YlGnBu',s=50,edgecolor='white'); fig.colorbar(h,ax=ax,label='晚到分钟')
        for z in r.nlargest(6,'minutes').itertuples(): ax.annotate(f'{z.origin}→{z.destination}',(z.flights,z.minutes_per_record),fontsize=8,xytext=(4,4),textcoords='offset points')
        ax.set(xlabel='报告记录',ylabel='每报告记录晚到分钟')
        yield emit('G07',fig,ax,r,'q1.routes','限累计晚到分钟最高的航线，单位负担用报告记录作分母。')

    b=pd.DataFrame(q.get('arrival_bands',[]))
    if not b.empty:
        order=['提前 15 分钟以上','提前 0–14 分钟','准点至晚点 14 分钟','晚点 15–59 分钟','晚点 60–179 分钟','晚点至少 180 分钟']
        b=b.set_index('band').reindex(order).dropna(subset=['flights']).reset_index(); b['share']=100*b.flights/b.flights.sum()
        fig,ax=plt.subplots(figsize=(8.4,4.7)); ax.hlines(b.band,0,b.share,color=GRID,lw=2); ax.scatter(b.share,b.band,c=[TEAL]*3+[OCHRE]*(len(b)-3),s=70)
        ax.invert_yaxis(); ax.set_xlabel('有效到港记录占比（%）')
        yield emit('G08',fig,ax,b,'q1.arrival_bands','早到、准点与重尾分组使用同一有效正常到港分母。')

    reasons=q.get('delay_causes',{})
    if reasons:
        names={'carrier':'承运人','weather':'天气','nas':'国家航空系统','security':'安保','late_aircraft':'前序飞机晚到'}
        r=pd.DataFrame([{'cause':name,'minutes':reasons[k],'observed':reasons[k+'_n'],'late_arrivals':reasons['late_arrivals']} for k,name in names.items()])
        r['mean_reported']=r.minutes/r.observed.where(r.observed>0)
        fig,(ax,bx)=plt.subplots(1,2,figsize=(9,4),sharey=True); y=np.arange(len(r))
        ax.barh(y,r.minutes/1e6,color=TEAL); bx.scatter(r.mean_reported,y,color=OCHRE); ax.set(yticks=y,yticklabels=r.cause,xlabel='累计分钟（百万）'); bx.set_xlabel('每个有字段记录的分钟'); style(bx)
        yield emit('G09',fig,ax,r,'q1.delay_causes','保留逐字段支持量；原因字段缺失不记作零，不用于识别因果。')

    c=pd.DataFrame(q.get('cancellation_codes',[]))
    if not c.empty:
        c['label']=c.reason.map({'A':'承运人','B':'天气','C':'航空系统','D':'安保','Unspecified':'未列原因'}).fillna(c.reason)
        c['share']=100*c.flights/c.flights.sum(); c=c.sort_values('share')
        fig,ax=plt.subplots(figsize=(7.8,4.2)); ax.hlines(c.label,0,c.share,color=GRID,lw=2); ax.scatter(c.share,c.label,s=70,color=TEAL)
        ax.set_xlabel('互斥取消记录的占比（%）')
        yield emit('G10',fig,ax,c,'q1.cancellation_codes','原因未列单独保留，不与已观察原因合并。')

    t=pd.DataFrame(t100.get('comparison',[]))
    if not t.empty:
        t['difference']=100*(t.t100_common-t.bts_common)/t.bts_common
        fig,ax=plt.subplots(figsize=(8,4.3)); y=pd.to_datetime(t.month); ax.hlines(t.difference,y.min(),y,color=GRID,lw=.6); ax.scatter(y,t.difference,c=t.difference,cmap='RdBu',s=45); ax.axhline(0,color=SLATE)
        ax.set(ylabel='T-100 减 BTS / BTS（%）',xlabel='共同月份')
        yield emit('G12',fig,ax,t,'t100.json comparison','只对同键执行量作差，不合并不同来源总量。')

    m=pd.DataFrame([x for x in marketing.get('months',[]) if x['status']=='passed'])
    if not m.empty:
        m['one_to_one_report_share']=100*m.one_to_one/m.reporting_rows
        fig,ax=plt.subplots(figsize=(8.2,4.5)); ax.scatter(pd.to_datetime(m.month),m.one_to_one_report_share,s=25,color=TEAL); ax.set(ylabel='一对一共同键 / 报告记录（%）',xlabel='产品共同月份')
        yield emit('G13',fig,ax,m,'marketing.json months','分子计共同唯一键，分母计报告记录；不是承运量份额。')

    mech=pd.DataFrame([dict(domain=k,**r) for k,v in turns.get('mechanism',{}).items() for r in v if r['band']=='all' and r['ci_pp']])
    if not mech.empty:
        y=np.arange(len(mech)); fig,ax=plt.subplots(figsize=(8,4.1)); ax.hlines(y,mech.ci_pp.str[0],mech.ci_pp.str[1],color=TEAL,lw=2); ax.scatter(mech.excess_pp,y,color=OCHRE,zorder=5)
        ax.set(yticks=y,yticklabels=mech.domain,xlabel='同机差减异机差（百分点）'); ax.axvline(0,color=SLATE)
        yield emit('G14',fig,ax,mech,'turns.json mechanism','各留出域支持量不同；同源外检不是独立数据复制。')

    r=pd.DataFrame([{'month':m['month'],**s} for m in turns.get('replay',[]) for s in m['scenarios']])
    if not r.empty:
        r=r.query("strategy == 'risk'"); mat=r.pivot_table(index='efficiency',columns='budget_per_100',values='proxy_per_100',aggfunc='median')
        fig,ax=plt.subplots(figsize=(8,4.3)); im=ax.imshow(mat,cmap='YlGnBu',aspect='auto'); fig.colorbar(im,ax=ax,label='代理分钟 / 100 投入')
        ax.set(yticks=range(len(mat)),yticklabels=[f'{p:.0%}' for p in mat.index],xticks=range(len(mat.columns)),xticklabels=mat.columns,xlabel='预算 / 百次机会',ylabel='假设效率')
        yield emit('G15',fig,ax,r,'turns.json replay','风险规则，按月效率中位数；零效率未排除。')

    r=pd.DataFrame(turns.get('stress_replay',[]))
    if not r.empty:
        r=r[r.efficiency.eq(.7)].copy(); r['per_100']=100*r.proxy/r.inserted
        mat=r.pivot_table(index='strategy',columns='cap_pct',values='per_100',aggfunc='median')
        fig,ax=plt.subplots(figsize=(8,4.3)); im=ax.imshow(mat,cmap='YlGnBu',aspect='auto'); fig.colorbar(im,ax=ax,label='代理分钟 / 100 投入')
        ax.set(yticks=range(len(mat)),yticklabels=mat.index,xticks=range(len(mat.columns)),xticklabels=[f'{p:.0f}%' for p in mat.columns],xlabel='假设容量份额')
        yield emit('G16',fig,ax,r,'turns.json stress_replay','固定 70% 效率，各格报告月度中位数；容量是情景设定。')


def main():
    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Microsoft YaHei", "SimHei", "Noto Sans SC", "DejaVu Sans"], "axes.unicode_minus": False, "figure.dpi": 140})
    OUT.mkdir(parents=True, exist_ok=True); (OUT / "docs/audit").mkdir(parents=True, exist_ok=True)
    research = load_json("research.json", {}) or {}
    turns = load_json("turns.json", {}) or {}
    t100 = load_json("t100.json", {}) or {}
    marketing = load_json("marketing.json", {}) or {}
    faa = load_json("faa.json", {}) or {}
    opsnet = load_json("opsnet.json", {}) or {}
    diagnostics = load_json('ranking-diagnostics.json', {}) or {}
    distributions = load_json('flight-distributions.json', {}) or {}
    turn_dist = load_json('turn-distributions.json', {}) or {}
    storm = load_json('storm-events.json',{}) or {}
    overlap = load_json('weather-overlap.json',{}) or {}
    if storm.get('snapshot') != research.get('snapshot'): storm = {}
    if overlap.get('snapshot') != research.get('snapshot'): overlap = {}
    if distributions.get('snapshot') != research.get('snapshot'):
        distributions = {}
    if turn_dist.get('snapshot') != research.get('snapshot'):
        turn_dist = {}
    if diagnostics.get('snapshot') != research.get('snapshot'):
        diagnostics = {}
    for name in ('turns', 't100', 'marketing', 'faa', 'opsnet'):
        evidence = {'turns': turns, 't100': t100, 'marketing': marketing, 'faa': faa, 'opsnet': opsnet}[name]
        if evidence.get('snapshot') != research.get('snapshot'):
            evidence.clear()
    q1 = research.get("q1", {})
    audit = pd.DataFrame([r for r in research.get('audit', []) if r['status']=='passed'])
    airports = pd.DataFrame(q1.get("airports", []))
    departures = pd.DataFrame(q1.get("departures", []))
    scenario_path = EVIDENCE / "scenario-monthly.csv"
    scenario = pd.read_csv(scenario_path) if scenario_path.is_file() else pd.DataFrame()
    registry = []

    # F01: complete month-by-month status, including 120 catalog gaps.
    target = pd.period_range("1987-10", "2026-09", freq="M").astype(str)
    passed = set(audit.loc[audit.get("status", pd.Series(dtype=str)) == "passed", "month"]) if not audit.empty else set()
    catalog = research.get("catalogue", [])
    cat_months = {r.get("month") for r in catalog if r.get("source") == "reporting"}
    asa_months = {r['month'] for r in research['legacy']['coverage']}
    rows = []
    for month in target:
        rows.append({"month": month, "year": int(month[:4]), "month_no": int(month[5:]), "status": "报告版通过" if month in passed else ("ASA 聚合补档" if month in asa_months else ("官方目录缺档" if month not in cat_months else "未通过"))})
    cov = pd.DataFrame(rows)
    fig, ax = plt.subplots(figsize=(8.5, 8.0))
    mat = cov.pivot(index="year", columns="month_no", values="status").reindex(columns=range(1, 13))
    cmap = {"报告版通过": TEAL, "ASA 聚合补档": "#D3A872", "官方目录缺档": "#E5E9E8", "未通过": RED}
    for y, row in mat.iterrows():
        for m, value in row.items():
            ax.add_patch(plt.Rectangle((m - 1, y - min(mat.index) - .43), .86, .86, color=cmap.get(value, "white"), ec="white", lw=.5))
    ax.set_xlim(-.1, 12); ax.set_ylim(-.6, len(mat) - .25); ax.set_xticks(np.arange(12) + .43, [str(i) for i in range(1, 13)]); ax.set_yticks(np.arange(len(mat)), mat.index)
    ax.set_xlabel("月份"); ax.set_ylabel("年份"); ax.invert_yaxis(); ax.grid(False)
    for label, color in cmap.items():
        if label in set(cov.status): ax.scatter([], [], s=70, color=color, label=label)
    ax.legend(frameon=False, loc='upper center',bbox_to_anchor=(.5,-.13), ncol=3, fontsize=9); finish(ax, 'F01 月度覆盖矩阵：报告版与独立补档')
    registry.append(save("F01", fig, cov, "BTS PREZIP 官方目录、data/manifest/catalogue.json", "已完成但有限制", "报告承运人版覆盖受官方月档实际可得性限制。"))

    # F02: audited flow.
    totals = {"原始报告记录": int(audit.records.sum()) if "records" in audit else 0,
              "有效正常到港": int(audit.arrivals.sum()) if "arrivals" in audit else 0,
              "可观察出港": int(audit.departures_observed.sum()) if "departures_observed" in audit else 0,
              "同机可配对边": int((turns.get("mechanism", {}).get("all", [{}])[0] or {}).get("edges", 0))}
    fdata = pd.DataFrame({"阶段": list(totals), "记录数": list(totals.values())})
    fig, ax = plt.subplots(figsize=(8, 4.4)); vals = fdata["记录数"].to_numpy(); y = np.arange(len(vals))
    ax.barh(y, vals / max(vals.max(), 1), color=[NAVY, TEAL, OCHRE, "#7A3E73"]); ax.set_yticks(y, fdata["阶段"]); ax.set_xlim(0, 1.12); ax.set_xlabel("相对于原始记录的比例")
    ax.bar_label(ax.containers[0], labels=[f"{n:,}" for n in vals], padding=4, fontsize=8); finish(ax, "F02 数据筛选漏斗", "各阶段分母不同，不能把同机边当作原始航班的随机子样本。")
    registry.append(save("F02", fig, fdata, "BTS 月度审计、turns.json", "已完成但有限制", "衔接边只用于机制与回放，不覆盖未配对航班。"))

    # F03.
    recent = audit[audit.month >= "2024-01"].copy() if not audit.empty else pd.DataFrame()
    fig, axes = plt.subplots(2, 1, figsize=(9, 5.0), sharex=True)
    if not recent.empty:
        dt = pd.to_datetime(recent.month); axes[0].plot(dt, 100 * recent.arrivals_late / recent.arrivals, color=TEAL, lw=1.6); axes[0].scatter(dt, 100 * recent.arrivals_late / recent.arrivals, s=12, color=TEAL)
        axes[1].plot(dt, 100 * recent.cancellations / recent.records, color=OCHRE, lw=1.6); axes[1].scatter(dt, 100 * recent.cancellations / recent.records, s=12, color=OCHRE)
    axes[0].set_ylabel("有效到港晚到率（%）"); axes[1].set_ylabel("取消率（%）"); axes[1].set_xlabel("月份")
    for i, ax in enumerate(axes): finish(ax, "F03 延误率与取消率" if i == 0 else "", None); ax.set_title("", loc="left")
    registry.append(save("F03", fig, recent[[c for c in ["month", "records", "arrivals", "arrivals_late", "cancellations"] if c in recent]], "data/manifest/audit.json", "已完成", "两个指标使用不同分母，不能合并成单一服务质量率。"))

    # F04 seasonal subseries.
    if not airports.empty:
        tmp = airports.groupby([airports.month.str[:4].astype(int), airports.month.str[5:].astype(int)]).agg(arrivals=("arrivals", "sum"), late=("late", "sum")).reset_index(names=["year", "month_no"])
        tmp["rate"] = 100 * tmp.late / tmp.arrivals
        fig, ax = plt.subplots(figsize=(8.5, 4.6))
        for year, group in tmp.groupby("year"):
            if year in {2020, 2021, 2022, 2023, 2024, 2025, 2026}:
                ax.plot(group.month_no, group.rate, marker="o", ms=2.7, lw=.9, alpha=.65, label=str(year))
        med = tmp.groupby("month_no").rate.median(); ax.plot(med.index, med, color=NAVY, lw=2.5, label="全期月中位")
        ax.set_xticks(range(1, 13)); ax.set_xlabel("月份"); ax.set_ylabel("有效到港晚到率（%）"); ax.legend(ncol=4, fontsize=7, frameon=False)
        finish(ax, "F04 季节子序列", "2026 年仅显示可用月份，不视为完整年度。")
        registry.append(save("F04", fig, tmp, "q1.airports", "已完成", "疫情期与不完整年度单独显示。"))
    else: registry.append(make_status("F04", "机场月聚合尚未取得。", "research.json"))

    # F05 fixed-coverage index.
    if distributions:
        x = pd.DataFrame(distributions['volume']); date = pd.to_datetime(x.month)
        common = distributions['common_carriers']
        fig, ax = plt.subplots(figsize=(8.5, 4.5))
        ax.axvspan(pd.Timestamp('2020-01-01'), pd.Timestamp('2022-01-01'), color=MINT, label='2020–2021')
        ax.plot(date, x.full_index, color=NAVY, lw=1.7, label='全部报告记录')
        ax.plot(date, x.fixed_index, color=OCHRE, lw=1.7, ls='--', label=f'{len(common)} 家共同承运人')
        ax.axhline(100, color=SLATE, ls=':', lw=.8); ax.legend(frameon=False, loc='lower right')
        ax.set(ylabel='报告量指数（2019 月均 = 100）', xlabel='报告月份')
        finish(ax,'F05 固定承运人覆盖与全样本量')
        registry.append(save('F05',fig,x.assign(fixed_dot_ids=';'.join(map(str,common))), 'BTS D01；flight-distributions.json',
                             '已完成但有限制','承运人按 2018–2026 每个审计月均有记录固定。保留疫情期；2026 只到 9 月。'))
    else: registry.append(make_status('F05','尚无承运人月统计。','flight-distributions.json'))

    # F06 grouped differences from the standardization audit.
    standard = pd.DataFrame(q1.get("standardization", []))
    if not standard.empty:
        fig, ax = plt.subplots(figsize=(8, 4.3)); y = np.arange(len(standard)); ax.axvline(0, color=SLATE, lw=.8)
        for i, row in standard.iterrows():
            ax.plot([row.raw_diff_pp, row.standardized_pp], [i, i], color=GRID, lw=5); ax.scatter([row.raw_diff_pp, row.standardized_pp], [i, i], color=[OCHRE, TEAL], s=42, zorder=3)
        ax.set_yticks(y, [f"{int(r.year_a)}→{int(r.year_b)}" for _, r in standard.iterrows()]); ax.set_xlabel("晚到率变化（百分点）"); finish(ax, "F06 分组差值森林图", "橙点为原始差，青点为固定构成后的差；不是因果分解。")
        registry.append(save("F06", fig, standard, "q1.standardization", "已完成但有限制", "固定构成仅对共同支持样本成立。"))
    else: registry.append(make_status("F06", "标准化结果尚未取得。", "research.json"))

    if turn_dist:
        raw = pd.DataFrame(turn_dist['retention']); a = raw.groupby('tier').sum(numeric_only=True)
        names = {0:'机场代码缺失',1:'较低报告量机场',2:'中等报告量机场',3:'较高报告量机场'}
        fig,ax = plt.subplots(figsize=(9,4.6)); left = np.zeros(len(a))
        for col,label,color in [('edges','通过',TEAL),('no_tail','缺机尾',RED),('clock_scope','计划时钟或月界',OCHRE),
            ('time_failed','航段时钟校验失败','#7A3E73'),('cancelled','取消',NAVY),('diverted','备降','#9E627B'),('other','不满足衔接条件','#B5C9CB')]:
            width = 100*a[col]/a.records
            ax.barh(range(len(a)),width,left=left,color=color,label=label,height=.58); left += width.to_numpy()
        ax.set(yticks=range(len(a)),yticklabels=[f'{names[t]} · {n:,}' for t,n in a.records.items()],xlim=(0,100),xlabel='占原始出港报告记录（%）')
        ax.legend(ncol=3,loc='upper center',bbox_to_anchor=(.5,-.17),frameon=False)
        finish(ax,'F07 机场规模分组：同机衔接留存')
        registry.append(save('F07',fig,raw,'BTS D01；turn-distributions.json','已完成但有限制',
                             '33 月按出港机场报告量三分组；排除原因互斥。时间、取消、备降及机尾缺失按筛选优先级归类。'))
    else: registry.append(make_status('F07','缺少分机场留存的原始对账。','turn-distributions.json'))

    # F08 availability gantt.
    availability = availability_table(audit,research,marketing,t100,opsnet,faa)
    fig, ax = plt.subplots(figsize=(9,4.25)); names = availability['来源'].unique()
    for i,name in enumerate(names):
        months = pd.PeriodIndex(availability.loc[availability['来源']==name,'月'],freq='M').asi8
        for group in np.split(months, np.flatnonzero(np.diff(months)!=1)+1):
            ax.barh(i,len(group),left=group[0],color=PALETTE[i%len(PALETTE)],height=.58)
    ticks=pd.PeriodIndex([f'{y}-01' for y in range(1990,2027,4)],freq='M')
    ax.set(yticks=range(len(names)),yticklabels=names,xlabel='年份');ax.set_xticks(ticks.asi8,[str(p.year) for p in ticks]);ax.invert_yaxis()
    finish(ax,'F08 已核验来源的月度覆盖与断档')
    registry.append(save("F08", fig, availability, "各来源 manifest 与 evidence JSON", "已完成但有限制", "可用期表示取得和审计范围，不表示每条字段都完全可用。"))

    # F09 quadrant.
    if not airports.empty:
        q=airports.groupby('airport')[['flights','arrivals','late','minutes']].sum().reset_index()
        q=q[q.arrivals.ge(1000)].copy();q['rate']=100*q.late/q.arrivals;q['minutes_per_flight']=q.minutes/q.flights
        q['volume_cut']=q.flights.median();q['rate_cut']=q.rate.median();q['unit_cut']=q.minutes_per_flight.median()
        fig,axs=plt.subplots(1,2,figsize=(10,5.1),sharex=True,gridspec_kw={'wspace':.31})
        for ax,metric,cut,ylabel in zip(axs,['rate','minutes_per_flight'],['rate_cut','unit_cut'],['有效到港晚到率（%）','晚到分钟 / 报告记录']):
            threshold=q[cut].iloc[0];ax.axhspan(threshold,q[metric].max()*1.08,color='#f5ebe1',zorder=0)
            s=13+64*np.sqrt(q.minutes/q.minutes.max());ax.scatter(q.flights,q[metric],s=s,color=TEAL,alpha=.59,edgecolor='white',lw=.35)
            ax.axvline(q.volume_cut.iloc[0],ls='--',color=SLATE,lw=.8);ax.axhline(threshold,ls='--',color=SLATE,lw=.8)
            for r in q.nlargest(2,'minutes').itertuples():ax.annotate(r.airport,(r.flights,getattr(r,metric)),xytext=(-4,5),textcoords='offset points',ha='right',fontsize=8)
            ax.set(xscale='log',xlabel='机场报告记录（对数）',ylabel=ylabel,ylim=(0,q[metric].max()*1.10));style(ax)
        fig.suptitle(f'F09 流量、发生率与单位分钟负担 · {len(q)} 个机场',x=.12,y=1.02,ha='left',fontsize=14,color=NAVY,fontweight='bold')
        registry.append(save('F09',fig,q,'BTS D01；research.json q1.airports','已完成但有限制',
                             '保留全期有效到港不少于 1,000 条的机场；点面积随晚到总分钟单调增加。虚线为机场等权中位数，不是运营阈值。'))
    else: registry.append(make_status("F09", "机场负担数据尚未取得。", "research.json"))

    if distributions:
        d=pd.DataFrame(distributions['arrival_delay']).sort_values(['tier','delay']); labels=['未知','低报告量','中报告量','高报告量']
        fig,(ax,tail)=plt.subplots(1,2,figsize=(9,4.7),gridspec_kw={'wspace':.32})
        for (tier,g),color,ls in zip(d.groupby('tier'),PALETTE,['-','--','-.',':']):
            n=g.flights.sum();p=g.flights.cumsum()/n
            ax.step(g.delay,100*p,where='post',color=color,ls=ls,label=f'{labels[tier]} · {n:,}')
            survival=100*(n-g.flights.cumsum()+g.flights)/n
            tail.step(g.delay,survival,where='pre',color=color,ls=ls)
        ax.axvline(15,color=OCHRE,ls=':',lw=1);ax.legend(frameon=False,fontsize=9)
        ax.set(xlim=(-35,85),ylim=(0,102),xlabel='到港延误（分钟）',ylabel='经验累计比例（%）')
        tail.set(xlim=(15,360),yscale='log',xlabel='到港延误阈值（分钟）',ylabel='达到阈值的比例（% · 对数）')
        finish(ax,'F10 正常到港延误分布');finish(tail,'右尾');
        registry.append(save('F10',fig,d,'BTS D01；flight-distributions.json','已完成但有限制',
                             '仅使用有效正常到港；保留负值和零。按目的机场总报告量三等分。坐标裁切仅影响绘图区，源表保留全尾。'))
    else: registry.append(make_status('F10','等待逐分钟直方对账。','flight-distributions.json'))

    # F11 carrier distribution from scenario monthly.
    if not scenario.empty:
        c = scenario.groupby(["carrier", "month"]).agg(valid=("valid", "sum"), late=("late", "sum")).reset_index(); c["rate"] = 100 * c.late / c.valid.where(c.valid > 0); top = c.groupby("carrier").valid.sum().nlargest(14).index; c = c[c.carrier.isin(top)]
        fig, ax = plt.subplots(figsize=(8.7, 4.9)); data = [g.rate.dropna().to_numpy() for _, g in c.groupby("carrier")]; labels = [str(x) for x in sorted(c.carrier.unique())]; ax.boxplot(data, labels=labels, patch_artist=True, boxprops={"facecolor": MINT, "color": TEAL}, medianprops={"color": OCHRE, "lw": 1.5}, flierprops={"marker": ".", "alpha": .35, "color": SLATE}); ax.set_xlabel("报告承运人 DOT ID（前14个按有效记录量）"); ax.set_ylabel("机场-承运人-时段月晚到率（%）"); finish(ax, "F11 承运人箱线与离群点", "离群点保留；不因极端值好看而删除。")
        registry.append(save("F11", fig, c, "scenario-monthly.csv", "已完成", "DOT ID 是稳定分析键，不直接当作商业品牌名。"))
    else: registry.append(make_status("F11", "场景月聚合尚未取得。", "scenario-monthly.csv"))

    # F12 weekday x departure daypart from the audited flight-date aggregation.
    weekday_daypart = pd.DataFrame(q1.get("weekday_daypart", []))
    if not weekday_daypart.empty:
        weekday_daypart["rate"] = 100 * weekday_daypart.late / weekday_daypart.departures.where(weekday_daypart.departures > 0)
        rate = weekday_daypart.pivot(index="dow", columns="daypart", values="rate").reindex(index=range(7), columns=range(8))
        counts = weekday_daypart.pivot(index="dow", columns="daypart", values="departures").reindex(index=range(7), columns=range(8))
        fig, ax = plt.subplots(figsize=(10, 5.3)); im = ax.imshow(rate.to_numpy(), aspect="auto", cmap="YlOrBr", interpolation="nearest")
        ax.set_xticks(range(8), [f"{i*3:02d}–{(i+1)*3:02d}h" for i in range(8)])
        ax.set_yticks(range(7), ["周日", "周一", "周二", "周三", "周四", "周五", "周六"])
        for i in range(7):
            for j in range(8):
                if pd.notna(rate.iat[i, j]): ax.text(j, i, f"{rate.iat[i, j]:.1f}%\n{counts.iat[i, j]/1e6:.1f} 百万", ha="center", va="center", fontsize=9, color='white' if im.norm(rate.iat[i,j])>.63 else NAVY)
        cb = fig.colorbar(im, ax=ax, fraction=.03, pad=.025); cb.set_label("出港晚到率（%）")
        ax.set_xlabel("当地计划出港时段；仅含有效计划时刻")
        finish(ax, "F12 星期 × 时段：出港延误率与真实样本量", "标注为晚到率与出港记录数；分母为未取消且有 DepDelay 的航班。")
        registry.append(save("F12", fig, weekday_daypart, "research.json q1.weekday_daypart", "已完成", "时间段按出发地当地计划时间分箱；星期按 FlightDate。"))
    else: registry.append(make_status("F12", "逐航班星期×计划出港时段交叉统计尚未写入当前快照；需重跑 analyze.py。", "research.json q1.weekday_daypart"))

    # F13 funnel interval from airport-month sample sizes.
    if not airports.empty:
        d = airports.groupby('airport', as_index=False)[['arrivals','late']].sum().query('arrivals >= 100').sort_values('arrivals')
        mean = d.late.sum()/d.arrivals.sum()
        d['rate'] = 100*d.late/d.arrivals
        def limits(n):
            z=1.96; center=(mean+z*z/(2*n))/(1+z*z/n)
            w=z*np.sqrt(mean*(1-mean)/n+z*z/(4*n*n))/(1+z*z/n)
            return 100*(center-w), 100*(center+w)
        d['lower'],d['upper']=limits(d.arrivals)
        n=np.geomspace(d.arrivals.min(),d.arrivals.max(),150)
        fig,ax=plt.subplots(figsize=(8.3,4.6)); ax.fill_between(n,*limits(n),color=MINT,label='朴素 95% 参考带')
        ax.axhline(100*mean,color=SLATE,ls='--',label='共同晚到率'); ax.scatter(d.arrivals,d.rate,s=18,color=TEAL,alpha=.65)
        ax.set_xscale('log'); ax.legend(frameon=False); ax.set(xlabel='有效到港记录（对数轴）',ylabel='晚到率（%）'); finish(ax,'F13 样本量与晚到风险')
        registry.append(save('F13',fig,d.assign(reference_percent=100*mean),'q1.airports','已完成但有限制','Wilson 参考线假定独立同概率，仅显示样本量标尺；机场和日期相关性使越线不等于显著检验。'))
    else: registry.append(make_status("F13", "机场月聚合尚未取得。", "research.json"))

    # F14: within-composition and mix sum to the observed common-support change.
    if not standard.empty:
        fig, axes = plt.subplots(1, len(standard), figsize=(9.5, 4.0), squeeze=False, sharey=True)
        for ax, row in zip(axes.flat, standard.itertuples()):
            assert np.isclose(row.standardized_pp + row.mix_pp, row.raw_diff_pp)
            vals = [row.standardized_pp, row.mix_pp, row.raw_diff_pp]
            bars = ax.bar(range(3), vals, bottom=[0, vals[0], 0], color=[TEAL, OCHRE, NAVY], width=.63)
            ax.axhline(0, color=SLATE, lw=.8); ax.set_xticks(range(3), ['组内', '构成', '合计']); ax.bar_label(bars, labels=[f'{v:+.2f}' for v in vals], label_type='center', color='white', fontsize=9)
            finish(ax, f'{row.year_a} → {row.year_b}')
        axes.flat[0].set_ylabel('晚到率变化（百分点）')
        registry.append(save('F14', fig, standard, 'q1.standardization', '部分完成', '共同承运人月内的组内与构成变化可加总；此处不做总分钟的独立规模项。'))
    else: registry.append(make_status("F14", "标准化输出尚未取得。", "research.json"))

    # F15 quantile difference.
    if not airports.empty:
        d = airports[airports.arrivals >= 100].copy(); d["rate"] = 100 * d.late / d.arrivals; q = d.groupby("airport").rate.quantile([.5, .9, .95]).unstack().reset_index(); q.columns = ["airport", "p50", "p90", "p95"]; q["tail_gap"] = q.p95 - q.p50; q = q.nlargest(15, "tail_gap").sort_values("tail_gap")
        fig, ax = plt.subplots(figsize=(8.3, 4.6)); ax.hlines(q.airport, q.p50, q.p95, color=GRID, lw=4); ax.scatter(q.p50, q.airport, color=TEAL, label="P50", s=30); ax.scatter(q.p90, q.airport, color=OCHRE, label="P90", s=30); ax.scatter(q.p95, q.airport, color=RED, label="P95", s=30); ax.legend(frameon=False, ncol=3); ax.set_xlabel("机场-月份晚到率（%）"); finish(ax, "F15 分位差图", "尾部差距大的机场需要与流量、取消和共同天气条件并看。")
        registry.append(save("F15", fig, q, "q1.airports", "已完成", "分位数描述分布，不代表单次航班风险。"))
    else: registry.append(make_status("F15", "机场月聚合尚未取得。", "research.json"))

    # F16 rank changes.
    if not airports.empty:
        d = airports.groupby("airport").agg(minutes=("minutes", "sum"), arrivals=("arrivals", "sum"), late=("late", "sum")).reset_index(); d["rate"] = 100 * d.late / d.arrivals; d["rank_total"] = d.minutes.rank(ascending=False, method="min"); d["rank_rate"] = d.rate.rank(ascending=False, method="min"); d = d.nsmallest(15, "rank_total").sort_values("rank_total", ascending=False)
        fig, ax = plt.subplots(figsize=(8, 4.8)); y = np.arange(len(d)); ax.plot(d.rank_total, y, "o-", color=TEAL, label="总分钟排名"); ax.plot(d.rank_rate, y, "D--", color=OCHRE, label="单位率排名"); ax.set_yticks(y, d.airport); ax.invert_yaxis(); ax.set_xlabel("排名（1为最高）"); ax.legend(frameon=False); finish(ax, "F16 排名变化斜率图", "总负担与单位负担排名方向可能不同。")
        registry.append(save("F16", fig, d, "q1.airports", "已完成", "仅展示共同有效到港口径。"))
    else: registry.append(make_status("F16", "机场排名尚未取得。", "research.json"))

    # F17 mechanism transition heatmap from the three mechanism bands.
    mech = turns.get("mechanism", {}).get("all", [])
    transitions = turn_flow_table()
    if not transitions.empty and mech and transitions.edges.sum() == mech[0]['edges']:
        m = transitions.copy(); m['conditional'] = m.edges / m.groupby('inbound').edges.transform('sum')
        panel = m.pivot(index='inbound', columns='outbound', values='conditional')
        count = m.pivot(index='inbound', columns='outbound', values='edges').reindex_like(panel)
        fig, ax = plt.subplots(figsize=(8, 4.1)); im = ax.imshow(panel, cmap='YlGnBu', vmin=0, vmax=1, aspect='auto')
        for i, j in np.ndindex(panel.shape):
            if pd.notna(panel.iloc[i,j]):
                ax.text(j, i, f'{panel.iloc[i,j]:.1%}\n{count.iloc[i,j]:,.0f} 边', ha='center', va='center', color='white' if panel.iloc[i,j]>.57 else NAVY)
        ax.set(yticks=range(len(panel)), yticklabels=panel.index, xticks=range(len(panel.columns)), xticklabels=panel.columns)
        fig.colorbar(im, ax=ax, label='条件占比'); finish(ax, 'F17 给定前序延误，后序落在哪个区间？'); ax.grid(False)
        registry.append(save('F17', fig, m, '通过快照边数对账的同机配对表', '已完成但有限制', '条件占比按行计算，仅限有异机对照的同机边；不是因果概率。'))
    else: registry.append(make_status('F17', '现有差值摘要不含转移单元分母；等待边明细与冻结快照对账。', 'turns.json / turns parquet'))

    # F18 actual origin-destination routes from the audited route aggregation.
    routes = pd.DataFrame(q1.get("routes", []))
    if not routes.empty:
        coords = {k: (float(v["lat"]), float(v["lon"])) for k, v in airportsdata.load("IATA").items() if v.get("lat") is not None}
        routes["o_lon"] = routes.origin.map(lambda x: coords.get(x, (np.nan, np.nan))[1]); routes["o_lat"] = routes.origin.map(lambda x: coords.get(x, (np.nan, np.nan))[0])
        routes["d_lon"] = routes.destination.map(lambda x: coords.get(x, (np.nan, np.nan))[1]); routes["d_lat"] = routes.destination.map(lambda x: coords.get(x, (np.nan, np.nan))[0])
        routes = routes.dropna(subset=["o_lon", "o_lat", "d_lon", "d_lat"])
        fig, ax = plt.subplots(figsize=(10, 5.4))
        mx = max(float(routes.minutes.max()), 1)
        for row in routes.itertuples():
            width = .45 + 2.0 * np.sqrt(max(row.minutes, 0) / mx)
            ax.plot([row.o_lon, row.d_lon], [row.o_lat, row.d_lat], color=TEAL, alpha=.28, linewidth=width, zorder=1)
        node = pd.concat([routes[["origin", "o_lon", "o_lat", "flights", "minutes"]].rename(columns={"origin":"airport","o_lon":"lon","o_lat":"lat"}),
                          routes[["destination", "d_lon", "d_lat", "flights", "minutes"]].rename(columns={"destination":"airport","d_lon":"lon","d_lat":"lat"})])
        node = node.groupby("airport", as_index=False).agg(lon=("lon","first"), lat=("lat","first"), flights=("flights","sum"), minutes=("minutes","sum"))
        ax.scatter(node.lon, node.lat, s=20 + 120 * node.minutes / max(float(node.minutes.max()), 1), c=node.minutes, cmap="YlOrBr", edgecolor="white", linewidth=.6, zorder=2)
        for row in node.nlargest(12, "minutes").itertuples(): airport_label(ax,row.airport,(row.lon,row.lat))
        ax.set_xlim(-128, -65); ax.set_ylim(23, 51); ax.set_aspect(1.4); ax.set_xlabel("经度"); ax.set_ylabel("纬度"); ax.grid(color=GRID, linewidth=.5)
        finish(ax, "F18 真实起讫航线网络与延误分钟", "展示审计汇总中晚到分钟排名靠前的 60 条航线；线宽表示路线晚到分钟，节点面积表示路线端点负担。")
        registry.append(save("F18", fig, routes, "research.json q1.routes; airportsdata IATA coordinates", "已完成但有限制", "路线集合为累计晚到分钟靠前的 60 条，不是全网络；不解释为因果传播。"))
    else: registry.append(make_status("F18", "起点—终点路线汇总尚未取得。", "research.json q1.routes"))

    # F19-F24 mechanism views.
    cov_turns = pd.DataFrame(turns.get("coverage", []))
    sample = one_turn_edge() if mech and not transitions.empty and transitions.edges.sum()==mech[0]['edges'] else None
    if sample:
        gap = float(sample["gap"]); prior = float(sample["prior_delay"]); dep = float(sample["dep_delay"])
        fig, ax = plt.subplots(figsize=(9.5, 4.7))
        ax.hlines(1, -gap, 0, color=GRID, linewidth=8, zorder=1)
        ax.scatter([-gap, -gap + prior], [1, 1], c=[NAVY, OCHRE], s=[80, 100], zorder=3)
        ax.scatter([0, dep], [0, 0], c=[NAVY, TEAL], s=[80, 100], zorder=3)
        ax.vlines(0, -.12, 1.12, color=SLATE, linestyle="--", linewidth=.9)
        ax.annotate(f"计划到港\n前序延误 {prior:.0f} 分", (-gap,1), xytext=(0,18), textcoords="offset points", ha="center", fontsize=10)
        ax.annotate(f"实际到港\n{prior:.0f} 分", (-gap+prior,1), xytext=(0,18), textcoords="offset points", ha="center", fontsize=10)
        ax.annotate("计划出港", (0,0), xytext=(0,-34), textcoords="offset points", ha="center", fontsize=10)
        ax.annotate(f"实际出港\n延误 {dep:.0f} 分", (dep,0), xytext=(0,-38), textcoords="offset points", ha="center", fontsize=10)
        ax.set_yticks([0,1], [f"后序 {sample['iata']} 出港", f"前序 {sample['inbound_origin']}→{sample['iata']} 到港"])
        ax.set_xlabel("相对后序计划出港时刻的分钟数（样例）"); ax.set_xlim(min(-gap-35, -120), max(dep+55, 90)); ax.set_ylim(-.45,1.55)
        finish(ax, "F19 同机相邻航段：计划周转窗口与实际延误", "单条通过连续性、时序和时钟核验的样例，仅说明时间结构；总体效应见 F17、F23。")
        published = {k:v for k,v in sample.items() if k not in ('operating_day','scheduled_utc')}
        registry.append(save('F19',fig,pd.DataFrame([published]),'通过快照边数对账的同机配对表','已完成但有限制','选取单个连接样例，只保留相对时间，不用于推断总体效应。'))
    else: registry.append(make_status("F19", "同机连接明细 Parquet 尚未取得；当前月度边数不能替代航段时间轴。", "data/warehouse/turns/*.parquet"))

    flow = transitions
    if not flow.empty and mech and flow.edges.sum() == mech[0]['edges']:
        order = ["前序 <15 分钟", "前序 15–59 分钟", "前序 ≥60 分钟"]
        matrix = flow.pivot(index="inbound", columns="outbound", values="edges").reindex(index=order, columns=["后序 <15 分钟", "后序 15–59 分钟", "后序 ≥60 分钟"]).fillna(0)
        total = float(matrix.to_numpy().sum()); scale = .78 / total
        left_total = matrix.sum(axis=1).to_numpy() * scale; right_total = matrix.sum(axis=0).to_numpy() * scale
        left_base = np.cumsum(np.r_[.10, left_total[:-1] + .035]); right_base = np.cumsum(np.r_[.10, right_total[:-1] + .035])
        left_offset = np.zeros(3); right_offset = np.zeros(3); fig, ax = plt.subplots(figsize=(10,5.6))
        colors = [NAVY, OCHRE, RED]
        for i in range(3):
            for j in range(3):
                amount = float(matrix.iat[i,j]); height = amount * scale
                if height <= 0: continue
                y0 = left_base[i] + left_offset[i]; y1 = right_base[j] + right_offset[j]
                verts = [(0.20,y0),(0.48,y0),(0.52,y1),(0.80,y1),(0.80,y1+height),(0.52,y1+height),(0.48,y0+height),(0.20,y0+height),(0.20,y0)]
                codes = [MplPath.MOVETO,MplPath.CURVE4,MplPath.CURVE4,MplPath.CURVE4,MplPath.LINETO,MplPath.CURVE4,MplPath.CURVE4,MplPath.CURVE4,MplPath.CLOSEPOLY]
                ax.add_patch(PathPatch(MplPath(verts,codes),facecolor=colors[i],edgecolor="none",alpha=.38,zorder=1))
                left_offset[i] += height; right_offset[j] += height
        for i,label in enumerate(order):
            h=left_total[i]; ax.add_patch(plt.Rectangle((.12,left_base[i]),.08,h,color=colors[i],zorder=2)); ax.text(.09,left_base[i]+h/2,f"{label}\nN={matrix.sum(axis=1).iat[i]:,.0f}",ha="right",va="center",fontsize=9)
        for j,label in enumerate(matrix.columns):
            h=right_total[j]; ax.add_patch(plt.Rectangle((.80,right_base[j]),.08,h,color=PALETTE[j],zorder=2)); ax.text(.91,right_base[j]+h/2,f"{label}\nN={matrix.sum(axis=0).iat[j]:,.0f}",ha="left",va="center",fontsize=9)
        ax.text(.16,.96,"前序到港延误",ha="center",fontweight="bold",color=NAVY); ax.text(.84,.96,"后序出港延误",ha="center",fontweight="bold",color=NAVY)
        ax.set_xlim(-.55,1.42); ax.set_ylim(0,1.04); ax.axis("off")
        finish(ax, "F20 同机边延误等级流向：前序到港 → 后序出港", "流宽按通过异机对照匹配的同机边数；描述性转移，不等于因果传播。")
        registry.append(save("F20", fig, flow, "data/warehouse/turns/*.parquet; turns.py checked edges", "已完成但有限制", "边级样本受同机重建与异机匹配条件约束。"))
    else: registry.append(make_status("F20", "边级前序到港与后序出港交叉表尚未取得；不以机场负担堆叠冒充流向。", "data/warehouse/turns/*.parquet"))

    if storm and storm['alignment']:
        d=pd.DataFrame(storm['alignment']); fig,(ax,support)=plt.subplots(2,1,figsize=(8.8,5.6),sharex=True,
                                                                      gridspec_kw={'height_ratios':[2.7,1],'hspace':.12})
        for field,label,color,ls in [('event','事件时段',OCHRE,'-'),('control','前 7 日同一 UTC 时段',TEAL,'--')]:
            ax.plot(d.k,100*d[f'{field}_late']/d[f'{field}_n'],ls,color=color,marker='o',ms=4,label=label)
        support.bar(d.k,d.paired_hours,color=NAVY,width=.7);support.set(xlabel='距事件开始小时（UTC）',ylabel='配对窗口数')
        for a in (ax,support): a.axvline(0,color=SLATE,ls=':',lw=1);style(a)
        ax.set_ylabel('同机边后序晚到率（%）');ax.legend(frameon=False,loc='best');finish(ax,'F21 事件时点与前一周同小时对照')
        registry.append(save('F21',fig,d,'NOAA Storm Events 2024–2025；BTS 冻结同机边','已完成但有限制',
                             '距机场 50 km 内；对照剔除另一事件窗口重合时段。只比较观察到同机边的小时，不是事件因果估计。'))
    else: registry.append(make_status('F21','缺少可对齐的事件窗或同机边小时面板。','NOAA Storm Events / FAA event records'))

    density = turn_density() if len(turn_edge_files()) == len(turns.get('coverage', [])) else pd.DataFrame()
    if not density.empty:
        fig, axs = plt.subplots(1,3,figsize=(10.2,4.4),sharex=True,sharey=True,gridspec_kw={'wspace':.1})
        handles=[]
        for ax, band in zip(axs,['20–59','60–119','120–240']):
            g=density[density.slack.eq(band)]; visible=g[g.prior_delay.le(240) & g.dep_delay.le(240)]
            hb=ax.hexbin(visible.prior_delay,visible.dep_delay,C=visible.edges,reduce_C_function=np.sum,
                         extent=(0,240,0,240),gridsize=22,cmap='YlGnBu',mincnt=1); handles.append(hb)
            ax.axvline(15,color=OCHRE,ls=':',lw=.8); ax.axhline(15,color=OCHRE,ls=':',lw=.8)
            ax.set_title(f'{band} 分钟\nn = {g.edges.sum():,}',fontsize=10,color=NAVY)
            ax.set_xticks([0,60,120,180,240]);style(ax,False)
        norm=LogNorm(vmin=1,vmax=max(h.get_array().max() for h in handles))
        for h in handles: h.set_norm(norm)
        from acquire import write_json
        write_json(EVIDENCE/'turn-density-hex.json',{'snapshot':research['snapshot'],'max':int(norm.vmax),'panels':[
            {'band':band,'n':int(density.loc[density.slack.eq(band),'edges'].sum()),'bins':[
                [float(x),float(y),int(n)] for (x,y),n in zip(h.get_offsets(),h.get_array()) if n>0]}
            for band,h in zip(['20–59','60–119','120–240'],handles)]})
        axs[0].set_ylabel('后序出港延误（分钟）');axs[1].set_xlabel('前序到港延误（分钟）')
        fig.colorbar(handles[-1],ax=axs,label='同机边数（对数）',fraction=.025)
        fig.suptitle('F22 同机前后序的延误联合分布',x=.12,y=1.02,ha='left',fontsize=14,color=NAVY,fontweight='bold')
        registry.append(save('F22',fig,density,'BTS D01；冻结同机边 33 个月','已完成但有限制',
                             '上游仅正延误，下游早发合并为零；每面板 n 含两轴超过 240 分钟的尾部，完整频数见源表。'))
    else: registry.append(make_status('F22','缺少可与冻结月对账的同机边。','turns.json / turns parquet'))

    # F23 same/other forest.
    if mech:
        m = pd.DataFrame([r for group in turns.get("mechanism", {}).values() for r in group if r.get("band") == "all"]); m = m.drop_duplicates(subset=["excess_pp", "edges"]); m["domain"] = ["全期", "2025", "2026", "留出机场", "留出承运人", "联合留出"][:len(m)]
        fig, ax = plt.subplots(figsize=(8.4, 4.5)); y = np.arange(len(m)); ax.axvline(0, color=SLATE, lw=.8); ax.errorbar(m.excess_pp, y, xerr=[m.excess_pp - m.ci_pp.str[0], m.ci_pp.str[1] - m.excess_pp], fmt="o", color=TEAL, capsize=3); ax.set_yticks(y, m.domain); ax.set_xlabel("同机相对异机的差上加差（百分点）"); finish(ax, "F23 同机与异机差值森林图", "区间为运营周区块重抽样；异机差不为零时仍需保留共同冲击解释。")
        registry.append(save("F23", fig, m, "turns.json mechanism", "已完成但有限制", "不能把差上加差直接写成因果传播效应。"))
    else: registry.append(make_status("F23", "机制分层结果尚未取得。", "turns.json"))

    if turn_dist and turn_dist.get('chains') and 'kind' in turn_dist['chains'][0]:
        d=pd.DataFrame(turn_dist['chains']); fig,ax=plt.subplots(figsize=(8.6,4.6))
        for kind,name,color in [('length','全部连续同机链',NAVY),('late_length','每条边前后均 ≥15 分钟',OCHRE)]:
            g=d[d.kind.eq(kind)].groupby('chain_edges').chains.sum().reindex(range(1,35),fill_value=0)
            all_lengths=d[d.kind.eq(kind)]; n=all_lengths.chains.sum()
            pct=100*(n-g.cumsum().shift(fill_value=0))/n
            pct=pct[pct.gt(0)]; ax.step(pct.index,pct,where='post',color=color,label=f'{name} · {n:,} 链')
        ax.set(xlabel='至少包含的连续边数 k',ylabel='达到链长的链占比（% · 对数）',yscale='log',xlim=(1,20))
        ax.legend(frameon=False); finish(ax,'F24 连续同机与连续晚到链长')
        retained=pd.DataFrame(turn_dist['retention']); d['window_excluded_records']=int(retained.records.sum()-retained.edges.sum())
        registry.append(save('F24',fig,d,'BTS D01；turn-distributions.json','已完成但有限制',
                             '月内观测链长下界；前后各两天及其他未衔接出港记录单列。链可因月界、缺机尾和筛选而截断，不估计完整链分布。'))
    else: registry.append(make_status('F24','缺少可审核的连续延误链汇总。','turn-distributions.json'))

    # F25-F32 prediction evidence.
    q3 = research.get("q3", [])
    if q3:
        domains = pd.DataFrame([{**{k: r[k] for k in ["domain", "training_rows", "scope"]}, "model_minus_volume_pp": r.get("model_minus_volume_pp"), "aligned_minus_volume_pp": r.get("aligned_minus_volume_pp")} for r in q3])
        fig, ax = plt.subplots(figsize=(8.5, 4.0)); y = np.arange(len(domains)); ax.scatter(domains.model_minus_volume_pp, y, color=OCHRE, label="原模型-按量"); ax.scatter(domains.aligned_minus_volume_pp, y, color=TEAL, label="对齐分钟-按量"); ax.axvline(0, color=SLATE, lw=.7); ax.set_yticks(y, domains.domain); ax.set_xlabel("Top-K 覆盖差（百分点）"); ax.legend(frameon=False); finish(ax, "F26 基线与模型哑铃图", "不同目标（强度/总分钟）不合并为“模型普遍胜出”。")
        registry.append(save("F26", fig, domains, "research.json q3", "已完成但有限制", "目标和留出域必须同时阅读。"))
        timeline = pd.DataFrame({"特征": ["历史月度记录", "历史计划出港时段", "历史机场/承运人键", "同机上游晚到", "事后天气观测"], "可用时点": ["T-2月", "T-2月", "T-2月", "不允许用于事前排序", "不允许用于事前排序"], "是否进入主排序": ["是", "是", "是", "否", "否"]})
        fig, ax = plt.subplots(figsize=(7.8, 3.6)); y = np.arange(len(timeline)); ax.hlines(y, 0, [1, 1, 1, .55, .55], color=[TEAL, TEAL, TEAL, RED, RED], lw=10, alpha=.75); ax.set_yticks(y, timeline.特征); ax.set_xticks([0, .5, 1], ["不可用", "边界", "可用"]); ax.set_xlim(-.05, 1.05); finish(ax, "F25 特征时点泳道", "事后字段不回流预测；模型失败结果保留。")
        registry.append(save("F25", fig, timeline, "预测字段合约与research.json q3", "已完成", "主排序只使用登记为事前可得的字段。"))
        monthly = []
        for row in q3:
            for item in row.get("monthly", []): monthly.append({"domain": row["domain"], **item})
        md = pd.DataFrame(monthly)
        if diagnostics:
            registry.extend(prediction_diagnostics(diagnostics))
        else:
            for fid in ('F27','F28','F29','F30','F31'):
                registry.append(make_status(fid, '当前快照尚未复算场景级诊断。', 'ranking-diagnostics.json'))
        series = md[md.domain.isin(["year_2025", "year_2026"])].copy()
        if not series.empty:
            rng = np.random.default_rng(20261203); records=[]; fig, ax = plt.subplots(figsize=(9,5.2))
            for domain, group in series.groupby("domain"):
                group=group.sort_values("month"); vals=100*group.ridge_minutes.to_numpy(); draws=rng.choice(vals,(5000,len(vals)),replace=True).mean(axis=1); lo,hi=np.quantile(draws,[.025,.975]); records.append({"domain":domain,"months":len(vals),"mean_pct":vals.mean(),"ci_low_pct":lo,"ci_high_pct":hi})
                dates=pd.to_datetime(group.month); ax.plot(dates,vals,marker="o",ms=4,lw=1.4,label=f"{domain} 月度值"); ax.fill_between(dates,lo,hi,alpha=.14)
            ax.set_ylabel("固定 Top-K 总分钟覆盖（%）"); ax.set_xlabel("按月时间留出"); ax.legend(frameon=False,ncol=2)
            finish(ax,"F32 滚动测试与月份重抽样区间带","区间为测试月份均值的非参数重抽样区间，不代表单班概率校准或未来运营保证。")
            registry.append(save("F32",fig,pd.DataFrame(records),"research.json q3 monthly","已完成但有限制","重抽样单位为测试月份；未纳入逐班和机场内相关结构。"))
        else: registry.append(make_status("F32","缺少足够测试月计算滚动稳定性区间。","research.json q3"))
    else:
        for fid in ["F25", "F26", "F27", "F28", "F29", "F30", "F31", "F32"]: registry.append(make_status(fid, "预测结果尚未取得。", "research.json q3"))

    # F33-F40 replay.
    replay_contrasts = pd.DataFrame(turns.get("replay_contrasts", []))
    replay = pd.DataFrame([{"month": r["month"], **s} for r in turns.get("replay", []) for s in r.get("scenarios", [])])
    if not replay_contrasts.empty:
        c = replay_contrasts[(replay_contrasts.budget_per_100 == 100) & (replay_contrasts.efficiency == .7)].copy(); c["label"] = c.strategy; c['baseline']='uniform'; c = c.sort_values("proxy_per_100_difference")
        fig, ax = plt.subplots(figsize=(8.0, 4.2)); y = np.arange(len(c)); ax.errorbar(c.proxy_per_100_difference, y, xerr=[c.proxy_per_100_difference - c.paired_month_ci.str[0], c.paired_month_ci.str[1] - c.proxy_per_100_difference], fmt="o", color=TEAL, capsize=3); ax.axvline(0, color=SLATE, lw=.8); ax.set_yticks(y, c.label.map({'volume':'按量分配','risk':'按风险分配'})); ax.set_xlabel("相对均匀分配的代理吸收分钟 / 100投入分钟"); finish(ax, "F33 同预算配对收益差", "同分钟回放；代理收益不等于真实节省，也不转成美元 ROI。")
        registry.append(save("F33", fig, c, "turns.json replay_contrasts", "已完成但有限制", "配对基线为均匀分配。价格、容量和机组约束未取得。"))
        p = replay.groupby(["budget_per_100", "strategy", "efficiency"], as_index=False).proxy_per_100.mean(); fig, ax = plt.subplots(figsize=(8.3, 4.5));
        for strategy, g in p[p.efficiency == .7].groupby("strategy"): ax.plot(g.budget_per_100, g.proxy_per_100, marker="o", label=strategy)
        ax.set_xlabel("每百个机会的预算分钟"); ax.set_ylabel("代理吸收分钟 / 100投入分钟"); ax.legend(frameon=False); finish(ax, "F34 预算与收益前沿", "效率 70% 主情景；横轴是同分钟预算，不是货币预算。")
        registry.append(save("F34", fig, p, "turns.json replay", "已完成但有限制", "不外推真实成本收益。"))
        sens = pd.DataFrame(turns.get("stress_replay", []));
        if not sens.empty:
            s=sens[sens.strategy=='lower_proxy'].groupby(['cap_pct','efficiency'],as_index=False)[['proxy','inserted']].sum()
            s['per_100']=100*s.proxy/s.inserted
            rates=s.set_index(['cap_pct','efficiency']).per_100; s['delta']=s.per_100-rates.loc[(40,.7)]
            changes=s.set_index(['cap_pct','efficiency']).delta
            fig,ax=plt.subplots(figsize=(8.2,4.0)); ax.barh(['效率 70% → 35%','容量 40% → 25%'],[changes.loc[(40,.35)],changes.loc[(25,.7)]],color=[OCHRE,TEAL]); ax.axvline(0,color=SLATE)
            ax.set_xlabel('相对主设定的代理分钟 / 100 投入分钟'); finish(ax,'F35 稳健规则：逐项压力变化')
            registry.append(save('F35',fig,s,'turns.json stress_replay','已完成但有限制','主设定容量 40%、效率 70%；按实投归一，仅改变一个假设，不是实际地面容量。'))
        else: registry.append(make_status("F35", "压力回放尚未取得。", "turns.json"))
        matrix = p[p.efficiency == .7].pivot_table(index="strategy", columns="budget_per_100", values="proxy_per_100", aggfunc="mean"); fig, ax = plt.subplots(figsize=(7.8, 3.9)); im = ax.imshow(matrix, cmap="YlGnBu", aspect="auto"); ax.set_yticks(range(len(matrix)), matrix.index); ax.set_xticks(range(len(matrix.columns)), matrix.columns); ax.set_xlabel("预算分钟"); cb = fig.colorbar(im, ax=ax, fraction=.04); cb.set_label("代理吸收 / 100投入"); finish(ax, "F36 策略资源分配矩阵", "所有策略使用共同测试月份和同分钟预算。")
        registry.append(save("F36", fig, matrix.reset_index(), "turns.json replay", "已完成", "实际使用量和未使用量需结合原始回放表阅读。"))
        # F37 regret and F38 stability.
        monthly = replay[(replay.budget_per_100 == 100) & (replay.efficiency == .7)].copy(); best = monthly.groupby("month").proxy_per_100.transform("max"); monthly["regret"] = best - monthly.proxy_per_100; reg = monthly.groupby("strategy").regret.mean().sort_values(); fig, ax = plt.subplots(figsize=(7.8, 3.9)); ax.step(np.arange(len(reg)), reg.values, where="mid", color=OCHRE, lw=2, marker="o"); ax.set_xticks(range(len(reg)), reg.index); ax.set_ylabel("平均遗憾值（代理分钟）"); finish(ax, "F37 遗憾值阶梯图", "遗憾值相对同月可行策略最佳值计算。")
        registry.append(save("F37", fig, reg.rename("regret").reset_index(), "turns.json replay", "已完成", "不把遗憾值解释为真实货币损失。"))
        stability = monthly.groupby("strategy").agg(月数=("month", "nunique")).reset_index()
        wins = monthly[monthly.proxy_per_100 == monthly.groupby("month").proxy_per_100.transform("max")].groupby("strategy").size(); stability["入选比例"] = (wins / monthly.month.nunique()).reindex(stability["strategy"]).fillna(0).to_numpy(); stability = stability.reset_index(drop=True); fig, ax = plt.subplots(figsize=(7.5, 3.8)); ax.scatter(stability["入选比例"], np.arange(len(stability)), s=90, color=TEAL); ax.set_yticks(np.arange(len(stability)), stability["strategy"]); ax.set_xlim(0, 1); ax.set_xlabel("各月成为最高代理收益策略的比例"); finish(ax, "F38 候选稳定性排序点阵", "只在固定预算和效率情景下呈现，换参数需重新计算。")
        registry.append(save('F38',fig,stability,'turns.json replay','部分完成','策略级胜出月份比例不是机场×承运人×时段的候选入选稳定性。缺少逐候选分配日志。'))
        # F39/F40/F48.
        eff = p[p.budget_per_100 == 100].groupby(["strategy", "efficiency"]).proxy_per_100.mean().reset_index(); fig, ax = plt.subplots(figsize=(8.0, 4.1));
        for strategy, g in eff.groupby("strategy"): ax.plot(g.efficiency * 100, g.proxy_per_100, marker="o", label=strategy)
        ax.set_xlabel("吸收效率（%）"); ax.set_ylabel("代理吸收 / 100投入"); ax.legend(frameon=False); finish(ax, "F39 仿真可信度压力带", "零效率被保留为边界校验；效率不是已观测运营参数。")
        registry.append(save("F39", fig, eff, "turns.json replay", "已完成但有限制", "不是概率仿真可信区间。"))
        usage = replay.groupby(["budget_per_100", "strategy"], as_index=False).agg(投入=("inserted", "mean"), 合格机会=("eligible", "mean"))
        usage["使用率"] = usage.投入 / (usage.budget_per_100 / 100 * usage.合格机会)
        fig, ax = plt.subplots(figsize=(8.2, 4.6))
        strategies=sorted(usage.strategy.unique()); budgets=sorted(usage.budget_per_100.unique()); width=.74/len(strategies)
        for i,strategy in enumerate(strategies):
            u=usage[usage.strategy==strategy].set_index('budget_per_100').reindex(budgets)
            ax.bar(np.arange(len(budgets))+(i-(len(strategies)-1)/2)*width,u.使用率*100,width=width,color=PALETTE[i],hatch=['','//','..'][i%3],label=strategy)
        ax.set_xticks(np.arange(len(budgets)),budgets); ax.set_xlabel('每百合格机会预算（分钟）'); ax.set_ylabel('预算使用率（%）')
        ax.legend(ncol=len(strategies),frameon=False,loc='lower center'); finish(ax, 'F40 资源约束填充条','预算顺延与容量限制按历史机会量构造，不等同真实机位上限。')
        registry.append(save("F40", fig, usage, "turns.json replay", "已完成但有限制", "历史机会容量是代理约束。"))
        coords = sens.copy()
        if not coords.empty and (coords.inserted>0).all():
            coords['efficiency_proxy']=100*coords.proxy/coords.inserted
            coords['regret']=coords.groupby(['month','cap_pct','efficiency']).efficiency_proxy.transform('max')-coords.efficiency_proxy
            coords['max_share']=500*coords.max_unit_blocks/coords.inserted
            coords['requested_rate']=100*coords.requested/coords.eligible
            dimensions=dict(requested_rate='预算 / 百机会',efficiency_proxy='代理收益 / 百投',max_share='最大单元份额（%）',regret='遗憾值 / 百投')
            variables=list(dimensions); coords=coords.groupby(['strategy','cap_pct','efficiency'],as_index=False)[variables].mean()
            fig,ax=plt.subplots(figsize=(8.5,4.5)); normalized=(coords[variables]-coords[variables].min())/(coords[variables].max()-coords[variables].min()).replace(0,1)
            for (strategy,g),color in zip(coords.groupby('strategy'),PALETTE):
                for j,i in enumerate(g.index): ax.plot(range(4),normalized.loc[i],marker='o',ms=3,alpha=.75,color=color,label=strategy if j==0 else None)
            ax.legend(frameon=False,ncol=2); ax.set(xticks=range(4),xticklabels=list(dimensions.values()),ylabel='每轴独立归一（低 → 高）'); finish(ax,'F48 容量与效率压力下的策略对照')
            registry.append(save('F48',fig,coords,'turns.json stress_replay','已完成但有限制','各线为策略×容量×效率，按月均值。预算轴固定；集中度用最重单元份额，不等于真实场站拥堵。'))
        else: registry.append(make_status("F48", "策略情景不足。", "turns.json"))
    else:
        for fid in ["F33", "F34", "F35", "F36", "F37", "F38", "F39", "F40", "F48"]: registry.append(make_status(fid, "固定预算回放尚未取得。", "turns.json"))

    # F41-F46 cross-source evidence.
    if marketing.get("months"):
        m = pd.DataFrame(marketing["months"]); sums = m[["common_keys", "one_to_one", "one_to_many", "duplicate_reporting_keys", "marketing_only", "reporting_only"]].sum(); fdata = sums.rename_axis("类别").rename("记录数").reset_index(); fig, ax = plt.subplots(figsize=(8.5, 4.2)); bars = ax.barh(fdata.类别, fdata.记录数 / 1e6, color=PALETTE[:len(fdata)]); ax.bar_label(bars, labels=[f"{v:.2f}m" for v in fdata.记录数 / 1e6], padding=3, fontsize=8); ax.set_xlabel("记录或键数量（百万）"); finish(ax, "F41 报告版与营销版匹配组成", "营销版是口径核对，不与报告版相加。")
        registry.append(save("F41", fig, fdata, "marketing.json", "已完成", "共同键不等于独立航班样本。"))
    else: registry.append(make_status("F41", "营销版匹配尚未取得。", "marketing.json"))

    tcomp = pd.DataFrame(t100.get("comparison", []))
    if not tcomp.empty:
        fig, ax = plt.subplots(figsize=(8.5, 4.4)); ax.scatter(tcomp.bts_common, tcomp.t100_common, s=28, c=tcomp.correlation, cmap="viridis", edgecolor="white", lw=.3); lim = [min(tcomp.bts_common.min(), tcomp.t100_common.min()), max(tcomp.bts_common.max(), tcomp.t100_common.max())]; ax.plot(lim, lim, ls="--", color=SLATE); ax.set_xlabel("BTS 同键执行班次"); ax.set_ylabel("T-100 同键执行班次"); cb = fig.colorbar(ax.collections[0], ax=ax, fraction=.04); cb.set_label("相关系数"); finish(ax, "F42 BTS 与 T-100 一致性散点", "只在共同键和共同月份画点；两产品总量不直接相加。")
        registry.append(save("F42", fig, tcomp, "t100.json", "已完成", "T-100 与 BTS 定义和覆盖不同。"))
    else: registry.append(make_status("F42", "T-100 对账尚未取得。", "t100.json"))

    if overlap:
        d=pd.DataFrame(overlap['distributions']);codes=sorted(d.airport.unique())
        fig,axs=plt.subplots(1,2,figsize=(10,5.1),sharey=True,gridspec_kw={'wspace':.16}); names=[]
        for ax,metric,unit in zip(axs,['wind_diff_ms','vis_diff_m'],['m/s','km']):
            for idx,code in enumerate(codes):
                g=d[d.metric.eq(metric)&d.airport.eq(code)].sort_values('difference');c=g.pairs.cumsum().to_numpy();n=int(c[-1]);
                if metric=='wind_diff_ms':names.append(f'{code} · {n:,}')
                v=g.difference.to_numpy()[np.searchsorted(c,[.05*n,.5*n,.95*n])] / (1000 if unit=='km' else 1)
                ax.hlines(idx,v[0],v[2],color=TEAL,lw=3);ax.scatter(v[1],idx,color=NAVY,s=32,zorder=3)
            ax.axvline(0,color=OCHRE,ls='--',lw=1);ax.set_xlabel(f'GHCNh − ISD（{unit}）');style(ax)
        axs[0].set_yticks(range(len(names)),names);axs[0].invert_yaxis();finish(axs[0],'风速');finish(axs[1],'能见度')
        fig.suptitle('F43 同站同一时刻的 NOAA 观测差值',x=.12,y=1.02,ha='left',fontsize=14,color=NAVY,fontweight='bold')
        registry.append(save('F43',fig,d,'D04/D05 2025 年同 WBAN、精确 UTC 配对','已完成但有限制',
                             '点为中位数，条为 P05–P95（不是置信区间）；按源产品质量码筛选和去重，重合来源不构成独立外验。'))
    else: registry.append(make_status('F43','尚未取得可复核的双产品同时间配对。','D04/D05 NOAA 站点年采集清单'))

    if faa.get("annual"):
        f = pd.DataFrame(faa["annual"]); fig, axes = plt.subplots(1, 2, figsize=(8.7, 4.0));
        for year, g in f.groupby("year"):
            axes[0].scatter(g.boardings_rank, g.minutes_rank, label=str(year), s=35); axes[1].scatter(g.boardings, g.minutes / 1e6, label=str(year), s=35)
        axes[0].plot([1, 12], [1, 12], ls="--", color=SLATE); axes[0].set_xlabel("FAA 登机量排名"); axes[0].set_ylabel("晚到分钟排名"); axes[1].set_xlabel("FAA 登机量"); axes[1].set_ylabel("晚到分钟（百万）"); axes[0].legend(frameon=False, fontsize=7); finish(axes[0], "(a)"); finish(axes[1], "(b)")
        registry.append(save("F44", fig, f, "faa.json + q1.airports", "已完成但有限制", "FAA 登机量不是延误旅客或逐班外部验证。"))
    else: registry.append(make_status("F44", "FAA 年度登机量对照尚未取得。", "faa.json"))

    if storm:
        d=pd.DataFrame(storm['events']);stations=d.drop_duplicates('airport')
        fig,ax=plt.subplots(figsize=(9.8,5.4));groups=d.groupby('event_type').size().sort_values(ascending=False)
        for i,k in enumerate(groups.index):
            g=d[d.event_type.eq(k)].drop_duplicates('event_id')
            ax.scatter(g.lon,g.lat,s=10,color=PALETTE[i%len(PALETTE)],alpha=.39,marker=['o','s','^','D','v'][i%5])
        ax.scatter(stations.airport_lon,stations.airport_lat,s=34,marker='+',color=NAVY,zorder=4)
        for r in stations.itertuples():airport_label(ax,r.airport,(r.airport_lon,r.airport_lat))
        ax.set(xlabel='经度',ylabel='纬度',xlim=(-127,-66),ylim=(23,51));ax.set_aspect(1.4)
        finish(ax,'F45 带坐标的机场邻近天气事件')
        registry.append(save('F45',fig,d,'D08 NOAA Storm Events 2024–2025','已完成但有限制',
                             f'事件起点距面板机场不超过 50 km；{d.event_id.nunique():,} 个不同事件、{len(d):,} 个机场—事件配对。源表保留时间、类别和距离。'))
    else: registry.append(make_status('F45','缺少事件坐标或机场地理对齐。','D08 NOAA Storm Events'))
    if opsnet.get("panel"):
        o = pd.DataFrame(opsnet["panel"]); o["month_dt"] = pd.to_datetime(o.month); fig, ax = plt.subplots(figsize=(8.6, 4.5));
        for airport, g in o.groupby("airport"):
            ax.plot(g.month_dt, g.system_impact_minutes_per_1000_operations, lw=.7, alpha=.45, color=TEAL)
        avg = o.groupby("month").system_impact_minutes_per_1000_operations.mean(); ax.plot(pd.to_datetime(avg.index), avg, color=NAVY, lw=2.2, label="12机场均值"); ax.set_xlabel("月份"); ax.set_ylabel("OPSNET 系统影响分钟 / 1000运行"); ax.legend(frameon=False); finish(ax, "F45 天气/运行压力索引（机场月版）", "NOAA Storm Events 未取得时，不把 OPSNET 机场月压力写成天气事件。")
        ax.set_title('G11 OPSNET 机场月运行压力', loc='left', color=NAVY)
        registry.append(save('G11', fig, o, 'opsnet.json', '已完成但有限制', '这是机场月运行压力，不是天气事件或航班级因果证据。'))

    # F46 source consistency matrix.
    marketing_months = [x for x in marketing.get('months',[]) if x['status']=='passed']
    faa_years = [x for x in faa.get('comparisons',[]) if x['status']=='passed']
    counts = [('报告版 × 营销版',len(marketing_months),'月','按计划航班键'),
              ('BTS × T-100',len(tcomp),'月','同键执行量'),
              ('GHCNh × ISD',sum(r['pairs'] for r in overlap.get('stations',[])),'站点时次','同站同刻且通过质检'),
              ('BTS × FAA 登机',len(faa_years),'年','机场量级排序'),
              ('BTS × OPSNET',len(opsnet.get('panel',[])),'机场月','发生地与出港口径')]
    source_matrix=pd.DataFrame(counts,columns=['来源对照','支持量','单位','核验口径']); source_matrix['取得对照']=source_matrix.支持量.gt(0)
    fig,ax=plt.subplots(figsize=(9,4.0)); ax.axis('off'); finish(ax,'F46 跨来源证据：共同支持与粒度')
    table=ax.table(cellText=[[s,f'{n:,.0f} {unit}' if n else '未取得',grain,'只作交叉核验' if n else '不可计算'] for s,n,unit,grain in counts],
                   colLabels=['对照','可核验覆盖','匹配粒度','证据用途'],cellLoc='left',loc='center')
    table.auto_set_font_size(False); table.set_fontsize(11); table.scale(1.0,1.8)
    for (row,col),cell in table.get_celld().items():
        cell.set_edgecolor(GRID); cell.set_facecolor(NAVY if not row else MINT if row%2 else 'white'); cell.get_text().set_color('white' if not row else NAVY)
    registry.append(save('F46',fig,source_matrix,'marketing.json / t100.json / weather-overlap.json / faa.json / opsnet.json','已完成但有限制','覆盖表不自动判定方向一致；具体差异见 F41–F45。'))

    # F47 pilot matrix based on actual replay plus explicit operational evidence gaps.
    registry.append(make_status('F47','未形成可审计的机场×承运人×本地时段候选卡。当前只有聚合回放，真实成本、机位、机组和试点对照均待核验。','turns.json 聚合回放 / EC02–EC04 / W32'))

    registry.extend(supplementary(q1,airports,departures,routes,turns,t100,marketing))
    # Re-register missing IDs as explicit status cards.
    done = {r["图号"] for r in registry}
    if len(done) != len(registry):
        raise ValueError('Duplicate figure IDs')
    for fid in CATALOG:
        if fid not in done: registry.append(make_status(fid, "当前快照没有足够的可追溯数据生成该图。", "证据登记"))
    registry = sorted(registry, key=lambda r: r["图号"])
    for record in registry:
        make_compact(record)
    REGISTRY.write_text(json.dumps({"snapshot": research.get("snapshot"), "figures": registry}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"figures: {len(registry)} figure records; completed files in {FIG}")


if __name__ == "__main__":
    main()
