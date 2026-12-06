"""Generate numbered figures together with the actual plotted rows and metadata.

Every figure is drawn through the shared design system (``src.visualization``):
one physical width of 162 mm, one verified font stack, one semantic palette and
one export path.  The plotted rows are written next to the vector files so that
each figure can be traced back to real analysis data.
"""

import csv
import airportsdata
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.dates import DateFormatter, MonthLocator
from matplotlib.ticker import FuncFormatter
import numpy as np
import pandas as pd

from src.visualization import export, palettes, registry as figure_registry, theme
from .common import AUDIT, FIGURES, FIGURE_REGISTRY, SOURCES, TABLES, fingerprint, load, relative

NAVY, BLUE, TEAL, ORANGE, RED, GRAY, MIST = (
    palettes.NAVY, palettes.BLUE, palettes.TEAL, palettes.ORANGE,
    palettes.RED, palettes.GRAY, palettes.LIGHT)
CMAP = palettes.sequential()
STYLE = theme.rcparams()


def read(name):
    p = TABLES/name
    return pd.read_parquet(p) if p.suffix == '.parquet' else pd.read_csv(p)


def series(ax, x, y, color=BLUE, **kw):
    ax.plot(x, y, color=color, lw=1.6, **kw)
    ax.grid(axis='y', lw=.6)


def month_ticks(ax, step=4):
    ax.xaxis.set_major_locator(MonthLocator(bymonth=range(1,13,step)))
    ax.xaxis.set_major_formatter(DateFormatter('%Y-%m'))


def forest(ax, d, label, name, bound=('lo','hi'), xlabel='Difference (percentage points)'):
    d = d.reset_index(drop=True)
    y = np.arange(len(d))
    ax.axvline(0,color=GRAY,lw=.9,ls='--')
    ax.hlines(y,d[bound[0]],d[bound[1]],color=BLUE,lw=1.5)
    ax.scatter(d[name],y,color=NAVY,s=24,zorder=3)
    ax.set(yticks=y,yticklabels=d[label],xlabel=xlabel)
    ax.invert_yaxis()


def heat(fig, ax, d, x, y, value, label, ylabels=None, xstep=1, **kw):
    p = d.pivot(index=y,columns=x,values=value).sort_index()
    im = ax.pcolormesh(np.arange(len(p.columns)+1)-.5,np.arange(len(p.index)+1)-.5,p.to_numpy(),
                       cmap=CMAP,shading='flat',edgecolors='face',linewidth=.05,**kw)
    ax.set_xticks(np.arange(len(p.columns))[::xstep], p.columns[::xstep])
    ax.set_yticks(np.arange(len(p.index)), ylabels if ylabels is not None else p.index)
    ax.invert_yaxis()
    colorbar=fig.colorbar(im,ax=ax,label=label,pad=.025)
    colorbar.solids.set_rasterized(False)


class Registry:
    def __init__(self):
        self.rows = []
        self.snapshot = load(AUDIT/'scan.json')['frozen_snapshot']

    def save(self, ident, lab, title, question, dataset, d, sample, unit, uncertainty, draw, *, height=3.12,
             source='BTS Reporting Carrier', role='empirical', limitation='仅对图示样本与定义成立。'):
        if any(row['figure_id']==ident for row in self.rows) or d.empty:
            raise ValueError(f'No data or duplicate ID: {ident}')
        figs, evidence = FIGURES, SOURCES
        for folder in (figs,evidence):
            folder.mkdir(parents=True,exist_ok=True)
        table = evidence/f'{ident}.csv'
        d.to_csv(table,index=False,encoding='utf-8-sig',float_format='%.12g')
        with plt.rc_context(STYLE):
            fig, ax = plt.subplots(figsize=(162/25.4,height),layout='constrained')
            try:
                draw(fig,ax,d)
                written = export.save(fig, figs, ident, png_dpi=300)
            finally:
                plt.close(fig)
        self.rows.append(dict(figure_id=ident, report_id=lab,title=title,question=question,role=role,
                              source=source,data_snapshot=(self.snapshot if source.startswith('BTS') else 'CAAC-2025'),
                              dataset=dataset, sample=sample, denominator=unit, uncertainty=uncertainty,
                              limitation=limitation, script='src/research/figures.py', data=relative(table),
                              source_sha256=fingerprint(table), pdf=relative(figs/f'{ident}.pdf'),
                              svg=relative(figs/f'{ident}.svg'), bytes_pdf=written['bytes']['pdf']))

    def finish(self):
        summary = figure_registry.write(FIGURE_REGISTRY, self.rows)
        print(f"{summary['rows']} registered figures ({summary['new']} regenerated)")
        return summary


def collection(r, monthly):
    a = pd.DataFrame(load(AUDIT/'acquisition-inventory.json'))
    a['year'] = a.month.str[:4].astype(int); a['calendar_month'] = a.month.str[-2:].astype(int)
    a['archive_mib'] = a.observed_zip_bytes/1048576
    cover = a.groupby(['product','year'],as_index=False).month.nunique().rename(columns={'month':'months'})
    def cover_draw(f,x,d):
        heat(f,x,d,'year','product','months','Local downloaded months',xstep=4,vmin=0,vmax=12)
        x.set(xlabel='Calendar year',ylabel='BTS product')
    r.save('U01','01','两种 BTS 产品的本地月档覆盖','产品口径的覆盖何时重叠？','acquisition-inventory.json',cover,
           f'{len(a):,} 个产品月档','产品年度内实际下载的月份数；灰色为无本地档', '本地存量普查，不构造抽样区间',cover_draw,height=2.3,
           source='BTS Reporting Carrier + Marketing Carrier')
    def archive_draw(f,x,d):
        for (k,g),c in zip(d.groupby('product'),[TEAL,BLUE]):
            x.scatter(pd.to_datetime(g.month),g.archive_mib,s=9,color=c,label=k,alpha=.72,marker='o' if k=='reporting' else '^')
        x.set(xlabel='Archive month',ylabel='Observed ZIP size (MiB)',ylim=(0,None)); x.legend()
    r.save('U02','01','归档文件体积随时间的变化','压缩文件体积能否直接代表记录规模？','acquisition-inventory.json',a,
           f'{a.archive_mib.notna().sum():,} 个有本地长度的 ZIP','实际文件字节数除以 1,048,576', '文件属性，不构造抽样区间',archive_draw,
           source='BTS Reporting Carrier + Marketing Carrier',
           limitation='用观察字节数绘图；长度吻合不等于本轮逐档重新验哈希。')
    def counts_draw(f,x,d):
        dates=pd.to_datetime(d.month)
        monthly=d.set_index(dates).records.asfreq('MS')/1e6
        series(x,monthly.index,monthly); x.set(xlabel='Flight month',ylabel='Reported records (million)',ylim=(0,None))
    r.save('U03','01','逐月核算的报告记录规模','档案完整是否意味着每月规模稳定？','month-metrics.csv',monthly,
           f'{len(monthly)} 个月、{monthly.records.sum():,} 条','全部本地报告行', '分区完整枚举',counts_draw)


def quality(r, m):
    denom=f'{m.records.sum():,} 条报告记录'
    last=m[m.month.between('2018-01','2026-09')]
    def clocks(f,x,d):
        for field,label,c,ls in [('tail_missing','Tail number missing',BLUE,'-'),('bad_dep_clock','Invalid scheduled clock',RED,'--'),
                                 ('missing_ids','Key ID missing',TEAL,':')]:
            series(x,pd.to_datetime(d.month),100*d[field]/d.records,c,label=label,ls=ls)
        x.legend(loc='best'); x.set(xlabel='Flight month',ylabel='Flagged records (%)',ylim=(0,None))
    r.save('U04','02','机尾、计划时刻和键字段质量','哪些字段限制后续匹配？','month-metrics.csv',last,
           f'{last.records.sum():,} 条（2018-01 至 2026-09）','各字段标志数除以全体当月报告行；标志可重叠','分区枚举',clocks)
    state={'Normal observed':'arrivals','Cancelled only':'cancellations','Diverted only':'diversions',
           'Missing arrival delay':'arrival_missing','Conflicting flags':'status_conflict','Invalid flags':'bad_status'}
    s=pd.DataFrame({'state':list(state),'records':[m[col].sum() for col in state.values()]})
    def states(f,x,d):
        y=np.arange(len(d)); x.barh(y,d.records,color=[BLUE,TEAL,TEAL,TEAL,RED,RED]); x.set(xscale='symlog',
             yticks=y,yticklabels=d.state,xlabel='Reported records (symlog scale)'); x.invert_yaxis()
        x.xaxis.set_major_formatter(FuncFormatter(lambda q,_:f'{q/1e6:g}M' if q>=1e6 else f'{q/1000:g}k' if q>=1000 else f'{q:g}'))
    r.save('U05','02','互斥航班状态分布','哪些记录不进入有效正常到港分母？','month-metrics.csv',s,denom,
           '互斥状态的记录数；对数风格轴保留零', '分区枚举',states)
    t=read('turn-airport-month.parquet').groupby('month',as_index=False)[['edges','paired','short_edges']].sum()
    def turns(f,x,d):
        xx=pd.to_datetime(d.month)
        for col,label,c,ls in [('paired','Different-tail match available',TEAL,'-'),('short_edges','Scheduled gap <60 min',ORANGE,'--')]:
            series(x,xx,100*d[col]/d.edges,c,ls=ls,label=label)
        x.legend(loc='best'); x.set(xlabel='Operating month',ylabel='Eligible same-aircraft edges (%)',ylim=(0,105))
        month_ticks(x)
    r.save('U06','02','合格周转边的对照留存与短周转构成','同机边资格与异机对照资格是否相同？','turn-airport-month.parquet',t,
           f'{t.edges.sum():,} 条边、{len(t)} 个月','各月合格同机边，不是报告航段','缓存支持范围的完整枚举',turns)


def statistics(r, m):
    stl=read('stl-arrival.csv')
    def decomp(f,a,d):
        f.delaxes(a)
        aa=f.subplots(3,1,sharex=True)
        date=pd.to_datetime(d.date)
        series(aa[0],date,d.observed,BLUE,label='Observed'); series(aa[0],date,d.trend,TEAL,ls='--',label='Trend')
        aa[0].legend(ncol=2); aa[0].set_ylabel('ARR15 (%)')
        for ax,k in zip(aa[1:],('seasonal','residual')):
            series(ax,date,d[k]); ax.set_ylabel(k.title()+' (pp)'); ax.axhline(0,color=GRAY,lw=.8)
        aa[-1].set_xlabel('Month')
    r.save('U07','03','到港晚点率的季节分解','近期趋势、季节项和残差如何区分？','stl-arrival.csv',stl,
           f'{stl.n.sum():,} 次有效到港、60 个月','月 ARR15／有效正常到港；12 月周期 STL','平滑分解，不是结构突变或因果检验',decomp,height=4.35)
    d=read('weekday-hour.parquet').query('2023 <= year <= 2025').groupby(['weekday','hour'],as_index=False)[['arrivals','late15']].sum()
    d['pct']=100*d.late15/d.arrivals
    def hourly(f,a,d):
        heat(f,a,d,'hour','weekday','pct','ARR15 (%)',['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],xstep=2)
        a.set(xlabel='Scheduled departure hour (origin local time)',ylabel='Day of week')
    r.save('U08','03','星期与计划起飞小时的联合风险','周内差异与当地计划时段怎样交叉？','weekday-hour.parquet',d,
           f'{d.arrivals.sum():,} 次有效到港（2023–2025，有合规计划时刻）','每一星期×时段格的有效正常到港','描述性样本比例，不构造单航班独立区间',hourly)
    c=read('calendar-effects.csv'); c['name']=c.event+' '+c.offset.map(lambda x:f'{x:+d} d')
    r.save('U09','03','节假日窗口与同星期对照','相隔一周的基准下哪些日期偏离较大？','calendar-effects.csv',c,
           f'{int(c.years.max())} 个历年；每事件偏移量的到港数见源表','事件日与前后七日合并对照的年内百分比差；年度等权',
           '95% 年份重抽样边际区间；15 项 Holm 校正结果另存于源表',lambda f,a,d:forest(a,d,'name','effect_pp'),height=4.7)
    ap=read('airport-risk.csv'); risk=ap.dropna(subset=['lo','hi']).nlargest(14,'arrivals')
    r.save('U10','03','主要机场相对其余机场的晚点率差异','高流量机场的到港风险偏离多少？','airport-risk.csv',risk,
           f'{int(risk.arrivals.sum()):,} 次入选机场到港；另配同周其余机场对照','同一运营周支持下的有效正常到港风险差',
           '95% 运营周四周块区间；不是同时区间。BH/BY 校正列见源表',lambda f,a,d:forest(a,d,'airport','diff_pp'),height=4.45)
    code = airportsdata.load('IATA')
    xy = ap.assign(lon=ap.airport.map(lambda x:code.get(x,{}).get('lon')),lat=ap.airport.map(lambda x:code.get(x,{}).get('lat')))
    xy = xy.query('-125 <= lon <= -66 and 24 <= lat <= 50').dropna(subset=['lon','lat']).copy()
    xy['size']=6+65*np.sqrt(xy.late_minutes/xy.late_minutes.max())
    def geo(f,a,d):
        p=a.scatter(d.lon,d.lat,s=d['size'],c=d.minutes_per_report,cmap=CMAP,edgecolors=NAVY,linewidths=.4)
        a.set(xlabel='Longitude (°)',ylabel='Latitude (°)',xlim=(-126,-65),ylim=(23,51),aspect=1.22)
        a.grid(lw=.55)
        f.colorbar(p,ax=a,label='Late min / reported record',shrink=.83).solids.set_rasterized(False)
    r.save('U11','03','美国本土机场延误负担的坐标分布','空间上总负担与单位负担是否重合？','airport-risk.csv + airportsdata IATA',xy,
           f'{len(xy)} 个坐标可匹配机场、{int(xy.records.sum()):,} 条报告行','点面积随总晚到分钟单调增加；颜色为每报告行负担',
           '覆盖范围内描述统计',geo,height=3.55,limitation='经纬度坐标图不是边界底图；IATA 参考表为现行时点，缺配及非本土站点不画。')
    lor=ap.sort_values('late_minutes').reset_index(drop=True)
    lor['airport_fraction']=(np.arange(len(lor))+1)/len(lor); lor['minute_fraction']=lor.late_minutes.cumsum()/lor.late_minutes.sum()
    def lorenz(f,a,d):
        a.plot([0,100],[0,100],'--',color=GRAY,lw=1,label='Equal burden')
        series(a,np.r_[0,100*d.airport_fraction],np.r_[0,100*d.minute_fraction],label='Observed'); a.legend()
        a.set(xlabel='Cumulative airports (%)',ylabel='Cumulative late minutes (%)',xlim=(0,100),ylim=(0,100))
    r.save('U12','03','晚到分钟在机场间的集中度','少数机场承担了多大比例的总负担？','airport-risk.csv',lor,
           f'{len(lor)} 个机场；{int(lor.late_minutes.sum()):,} 分钟','2024-01–2026-09、有可观测到港的机场与晚到分钟','观察期机场横截面普查',lorenz)
    fq=read('delay-frequency.parquet').query('year in [2019,2022,2025]').sort_values(['year','arrival_minutes'])
    fq['prob']=fq.groupby('year').arrivals.transform(lambda x:x.iloc[::-1].cumsum().iloc[::-1]/x.sum())
    ff=fq.query('15 <= arrival_minutes <= 720').copy()
    def tail(f,a,d):
        for (y,g),c,ls in zip(d.groupby('year'),[BLUE,TEAL,RED],['-','--',':']):
            a.step(g.arrival_minutes,100*g.prob,where='pre',color=c,ls=ls,label=y,lw=1.6)
        a.set(xlabel='Arrival delay threshold (min)',ylabel='At or above threshold (%)',yscale='log',xlim=(15,720)); a.legend()
        a.yaxis.set_major_formatter(FuncFormatter(lambda q,_:f'{q:g}'))
        a.grid(axis='y',lw=.6)
    r.save('U13','03','跨年度的到港延误尾部生存曲线','尾部风险是否随观察年度变化？','delay-frequency.parquet',ff,
           f'{fq.arrivals.sum():,} 次有效到港（2019、2022、2025）','各年有效正常到港为分母；显示 15–720 分钟',
           '精确频数计算，不拟合尾部分布',tail)
    full_years=m.groupby(m.month.str[:4].astype(int)).size().loc[lambda n:n.eq(12)].index
    nn=read('network-year.csv').query('year in @full_years')
    def density(f,a,d):
        contiguous=d.set_index('year').density.reindex(range(d.year.min(),d.year.max()+1))
        series(a,contiguous.index,100*contiguous,marker='o',ms=2.7); a.set(xlabel='Complete calendar year',ylabel='Directed edge density (%)',ylim=(0,None))
    r.save('U14','03','年度航线网络密度','机场覆盖增加是否意味着网络更稠密？','network-year.csv',nn,
           f'{len(nn)} 个有报告记录的完整年；各年节点与航线数见源表','年度有向弧至少 52 条记录；节点为合格航线端点',
           '固定阈值下描述；无因果或跨频段外推',density)
    cs=read('carrier-standardized.csv').sort_values('diff_pp')
    r.save('U22','03','承运人在共同机场月支持上的构成修正','按共同机场月权重，晚到率会向什么方向修正？',
           'carrier-standardized.csv',cs,f'{cs.arrivals.sum():,} 次共同支持有效到港；5 个报告承运人',
           '标准化风险减同一支持集内原始风险；共用五家合计到港的机场月权重',
           '95% 三月块边际区间；共同机场月不控制航线、班表或天气',lambda f,a,d:forest(a,d,'code','diff_pp'),height=2.65)


def mechanisms(r):
    t=read('turn-effects.csv'); p=t[t.design.isin(['all','gap'])].copy()
    p['name']=p.stratum+' / '+p.contrast
    r.save('U15','05','按计划周转间隔分层的同机与异机对照','相同环境对照下是否仍有同机差异？','turn-effects.csv',p,
           f'{int(p.query("design==\'all\'").edges.iloc[0]):,} 条可配边；分层不可与总计叠加',
           '同一可配边集合内先序是否晚到15分钟的后序晚起飞率差，减去异机差','95% 四运营周块区间；不消除内生分组',
           lambda f,a,d:forest(a,d,'name','effect_pp'),height=4.25)
    w=read('weather-matching.csv'); w['pct']=100*w.edges/w.groupby('iata').edges.transform('sum')
    def match(f,a,d):
        p=d.pivot(index='iata',columns='weather_band',values='pct'); left=np.zeros(len(p))
        for k,c,h in [('adverse',ORANGE,'///'),('other-observed',TEAL,''),('unmatched','#C5CFD8','...')]:
            vals=p[k].reindex(p.index).fillna(0); a.barh(p.index,vals,left=left,label=k,color=c,hatch=h,edgecolor=NAVY,lw=.35); left+=vals
        a.legend(ncol=3,loc='lower center',bbox_to_anchor=(.5,1.0)); a.set(xlabel='Share of eligible same-aircraft edges (%)',xlim=(0,100)); a.invert_yaxis()
    r.save('U16','05','天气观测匹配率与有效覆盖范围','天气缺配能否忽略？','weather-matching.csv',w,
           f'{w.iata.nunique()} 个观测可配机场、{w.edges.sum():,} 条边','每个有天气配对的机场的全部合格边；未匹配不等于良好天气',
           '匹配审核，无抽样区间',match,height=3.85,source='BTS Reporting Carrier + NOAA')


def models(r):
    e=read('model-effects.csv'); mm=read('model-month.csv'); labels={'gradient':'Gradient','ridge':'Ridge','historic_minutes':'Historical min'}
    e['label']=e.domain+' / '+e.rule.map(labels)
    q=e[e.fraction.eq(.10)]
    u=mm.query("domain=='temporal' and rule=='volume' and fraction==.1")
    r.save('U17','04','10% 名额下模型超越按量规则的覆盖差','常规时间留出和分组留出的增量是否一致？','model-effects.csv',q,
           f'{len(u)} 个测试月；时间场景候选 {u.issued.sum():,} 个；其他域见 model.json','每月同一候选集、同一名额，观察到的总延误分钟覆盖差',
           '95% 三月块边际区间；域之间不互斥',lambda f,a,d:forest(a,d,'label','delta_pp',('lo_pp','hi_pp')),height=4.25)
    z=mm.query("domain=='temporal'").groupby(['fraction','rule'],as_index=False).agg(coverage=('coverage','mean'),months=('month','size'))
    def topk(f,a,d):
        for (rule,g),c,mark,ls in zip(d.groupby('rule'),[TEAL,ORANGE,BLUE,GRAY],['o','^','s','D'],['-','--','-.',':']):
            series(a,100*g.fraction,g.coverage,c,marker=mark,ms=5,ls=ls,label=labels.get(rule,rule.title()))
        a.set(xlabel='Capacity (% of monthly issued scenarios)',ylabel='Mean observed minute coverage (%)',xticks=[5,10,20],ylim=(0,90)); a.legend(loc='lower right')
    r.save('U18','04','名额扩张与分钟覆盖回报','覆盖优势是否只出现在单一名额？','model-month.csv',z,
           f'{len(u)} 个月、{u.issued.sum():,} 个时间留出候选','覆盖为已观测分钟分母；跨月等权平均；候选不按结果筛选',
           '策略配对差的区间另见 U17 和 model-effects.csv',topk)
    e=read('replay-effects.csv'); x=e[e.efficiency.isin([.35,.70])].copy()
    x['label']=x.contrast.str.replace('risk_vs_','vs. ',regex=False)+' / '+x.budget.astype(str)+' / '+x.efficiency.astype(str)
    r.save('U19','04','预算和吸收效率的敏感性','风险配置优势对投入和效率有多敏感？','replay-effects.csv',x,
           f'{x.months.max()} 个等投入测试月','每实际投入 100 分钟的代理吸收差；月等权',
           '95% 三月块区间，基于旧回放明细复算',lambda f,a,d:forest(a,d,'label','effect',xlabel='Proxy minutes per 100 inserted min'),height=3.55)
    s=read('replay-scenarios.csv').query('efficiency==.7')
    agg=s.groupby(['strategy','budget_per_100'],as_index=False)[['eligible','inserted','proxy']].sum()
    agg['in_per_100']=100*agg.inserted/agg.eligible; agg['proxy_per_eligible_100']=100*agg.proxy/agg.eligible
    def frontier(f,a,d):
        for (rule,g),c,mark,ls in zip(d.groupby('strategy'),[TEAL,GRAY,BLUE],['o','^','s'],['-','--','-.']):
            series(a,g.in_per_100,g.proxy_per_eligible_100,c,ls=ls,marker=mark,label=rule.title())
        a.set(xlabel='Inserted minutes per 100 eligible edges',ylabel='Proxy absorbed min / 100 edges',ylim=(0,None)); a.legend()
    r.save('U20','04','同等投入下的代理吸收前沿','更高总投入是否带来更高单位候选代理吸收？','replay-scenarios.csv',agg,
           f'{s.month.nunique()} 个测试月；各规则和预算候选边数见源表','同一候选集合；实际投入与代理均除以合格边数，效率 0.70',
           f'只连接已有的 {s.budget_per_100.nunique()} 个预算格点，不外推最优曲线',frontier,
           limitation='代理分钟不是现金收益；使用冻结回放明细，不是逐边重跑。')
    cap=read('replay-capacity-rebuilt.csv').query("strategy=='uniform' and efficiency==.7").copy()
    cap['capacity_per_request']=5*cap.capacity_blocks/cap.requested
    def utilization(f,a,d):
        for (c,g),color,ls in zip(d.groupby('cap_pct'),[ORANGE,TEAL],['--','-']):
            series(a,pd.to_datetime(g.month),g.capacity_per_request,color,label=f'{c}% unit cap',ls=ls,marker='o',ms=2.8)
        a.axhline(1,color=NAVY,ls=':',label='Request met'); a.legend(loc='best')
        a.set(xlabel='Test month',ylabel='Feasible capacity / requested minutes',ylim=(0,None))
        month_ticks(a)
    r.save('U23','04','单元容量约束下的可行容量余量','配平投入后容量约束离耗尽预算还有多远？','replay-capacity-rebuilt.csv',cap,
           f'{cap.month.nunique()} 个测试月；逐月候选数见源表','可用容量分钟 / 请求分钟；三类资源量在月与容量内对所有策略一致',
           '等成本、给定可用候选下的复算；不推断其他容量制度',utilization)
    m=read('model-classification.csv').query("domain=='temporal'")
    a=read('model-pr.csv').query("domain=='temporal'").assign(panel='PR')
    b=read('model-reliability.csv').query("domain=='temporal'").assign(panel='Reliability')
    diagnostic=pd.concat([a,b],ignore_index=True).merge(m,on=['domain','rule'],suffixes=('_bin','_all'),validate='many_to_one')
    def show_diagnostics(fig, ax, d):
        fig.delaxes(ax); p,q=fig.subplots(1,2)
        for key,label,color,ls,mark in [('volume_probability','Volume only',GRAY,':','s'),('logistic','Logistic',BLUE,'--','^'),
                                         ('gradient','Gradient',TEAL,'-','o')]:
            pr=d.query("panel=='PR' and rule==@key")
            cal=d.query("panel=='Reliability' and rule==@key")
            series(p,pr.recall,pr.precision,color,ls=ls,label=label)
            series(q,cal.mean_score,cal.observed_rate,color,ls=ls,marker=mark,ms=3)
        p.axhline(d.prevalence.iloc[0],color=RED,lw=1,ls='-.',label='Test prevalence')
        q.plot([0,1],[0,1],color=GRAY,lw=.8,ls=':')
        p.set(xlabel='Recall',ylabel='Precision',xlim=(0,1.02),ylim=(0,1.03),title='(a) Precision–recall')
        q.set(xlabel='Mean predicted probability',ylabel='Observed event frequency',xlim=(0,1.02),ylim=(0,1.03),title='(b) Reliability')
        p.legend(loc='center left',bbox_to_anchor=(0,.34))
    r.save('U24','04','高负担事件的区分能力与概率诊断','两个概率模型能否识别高负担场景并保持可用的概率尺度？',
           'model-classification.csv + model-pr.csv + model-reliability.csv',diagnostic,
           f'{int(m.n.iloc[0]):,} 个时间留出有标签候选；其中 {int(m.positives.iloc[0]):,} 个高负担事件',
           '阈值为训练场景分钟数 P90；同一测试集；概率分箱边界为 0、0.1 至 1',
           '测试诊断；未对单个场景视作独立随机样本给区间，分箱样本数见源表',show_diagnostics,height=3.45)


def china(r):
    file=TABLES/'china-airports-2025.csv'
    if not file.exists():
        return
    d=read(file.name).nlargest(15,'passengers_2025').copy()
    iata={'上海/浦东':'PVG','广州/白云':'CAN','北京/首都':'PEK','深圳/宝安':'SZX','成都/天府':'TFU',
          '北京/大兴':'PKX','杭州/萧山':'HGH','上海/虹桥':'SHA','重庆/江北':'CKG','昆明/长水':'KMG',
          '西安/咸阳':'XIY','成都/双流':'CTU','南京/禄口':'NKG','武汉/天河':'WUH','长沙/黄花':'CSX'}
    d['airport_code']=d.airport_name.map(iata)
    if d.airport_code.isna().any():
        raise ValueError('New CAAC top-15 airport requires a checked code mapping')
    def airport(f,a,d):
        a.barh(d.airport_code,d.passengers_2025/1e6,color=BLUE); a.invert_yaxis()
        a.set(xlabel='Passengers handled in 2025 (million)',ylabel='Airport (IATA)',xlim=(0,None)); a.grid(axis='x',lw=.6)
    r.save('U21','01','中国机场旅客吞吐量前十五','机场规模聚合资料能回答什么问题？',file.name,d,
           f'{len(d)} 个机场；筛选自官方机场统计表','机场年度旅客吞吐量（人次），不是逐航班、国内航段或独立旅客',
           '官方表内描述统计',airport,height=4.1,source='CAAC airport traffic statistics')


def main():
    r=Registry(); m=read('month-metrics.csv')
    collection(r,m); quality(r,m); statistics(r,m); mechanisms(r); models(r); china(r)
    r.finish()


if __name__ == '__main__':
    main()
