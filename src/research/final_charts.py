"""Vector plates for report 05, drawn at finished size from local evidence."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import matplotlib as mpl
mpl.use('Agg')
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib import font_manager, ticker
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap, LogNorm, TwoSlopeNorm
from matplotlib.patches import FancyBboxPatch
import numpy as np
import pandas as pd

from .common import ROOT, TABLES


WIDTH = 172 / 25.4
INK, BLUE, TEAL, AMBER, RED = '#203542', '#215B86', '#167F76', '#AF6724', '#AD473C'
SLATE, GRID, PALE = '#506572', '#DBE4E9', '#EEF4F7'
COLORS = (BLUE, TEAL, AMBER, RED)
SEQ = LinearSegmentedColormap.from_list('sea', ['#f5f2e9', '#a8d5c9', '#31888a', '#184568'])
DIV = LinearSegmentedColormap.from_list('balance', ['#245983', '#f8f6ee', '#a44132'])
DOM = {'temporal':'时间留出', 'airport':'机场留出', 'carrier':'承运人留出', 'joint':'联合留出'}
RULE = {'volume':'按量', 'historic_minutes':'历史分钟', 'ridge':'岭回归', 'gradient':'梯度提升',
        'volume_probability':'按量分类', 'logistic':'逻辑回归', 'risk':'风险', 'uniform':'均匀',
        'mean_proxy':'均值代理', 'lower_proxy':'保守代理'}
EVENT = {'Christmas':'圣诞节', 'Independence Day':'独立日', 'Thanksgiving':'感恩节'}


@lru_cache(maxsize=None)
def read(name):
    if name.endswith('.parquet'):
        return pd.read_parquet(TABLES / name)
    directory = ROOT / 'data' / 'figure-data' if len(name) == 3 and name[1:].isdigit() else TABLES
    return pd.read_csv(directory / f'{name}.csv')


def configure():
    paths = [Path('C:/Windows/Fonts/simhei.ttf'), *sorted((ROOT / '.build').glob('**/*Sans*Regular*.ttf'))]
    for path in paths:
        if path.is_file():
            font_manager.fontManager.addfont(path)
            family = font_manager.FontProperties(fname=path).get_name()
            break
    else:
        family = 'Noto Sans CJK SC'
        font_manager.findfont(family, fallback_to_default=False)
    mpl.rcParams.update({
        'font.family': [family, 'DejaVu Sans'], 'font.size': 11, 'axes.titlesize': 12,
        'axes.titleweight': 'bold', 'axes.titlelocation': 'left', 'axes.labelsize': 11,
        'axes.edgecolor': '#8699A5', 'axes.labelcolor': INK, 'text.color': INK,
        'xtick.color': SLATE, 'ytick.color': SLATE, 'xtick.labelsize': 11, 'ytick.labelsize': 11,
        'axes.spines.top': False, 'axes.spines.right': False, 'axes.unicode_minus': False,
        'axes.axisbelow': True, 'grid.color': GRID, 'grid.linewidth': .65,
        'lines.linewidth': 1.7, 'legend.fontsize': 11, 'legend.frameon': False,
        'pdf.fonttype': 42, 'figure.facecolor': 'white', 'savefig.dpi': 240, 'mathtext.fontset': 'dejavusans',
    })


@dataclass(frozen=True)
class Plate:
    ident: str
    title: str
    note: str
    sources: tuple[str, ...]


class Charts:
    def __init__(self, directory):
        self.directory = directory
        self.items = {}
        self.directory.mkdir(parents=True, exist_ok=True)

    def make(self, height=3.55, rows=1, cols=1, **kwargs):
        return plt.subplots(rows, cols, figsize=(WIDTH,height), layout='constrained', **kwargs)

    def put(self, ident, title, note, sources, fig):
        if ident in self.items:
            raise ValueError(f'Duplicate figure {ident}')
        if fig.get_layout_engine() is not None:
            fig.get_layout_engine().set(w_pad=.12, h_pad=.10, wspace=.09, hspace=.12)
        fig.savefig(self.directory / f'{ident}.pdf')
        plt.close(fig)
        self.items[ident] = Plate(ident, title, note, tuple(sources.split()))


def grid(ax, axis='y'):
    ax.grid(axis=axis)


def calendar(ax, step=1):
    ax.xaxis.set_major_locator(mdates.YearLocator(step))
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
    grid(ax)


def key(ax, **kwargs):
    ax.legend(handlelength=1.7, columnspacing=1.2, **kwargs)


def decimal_log(axis, count=5, scale=1):
    axis.set_major_locator(ticker.LogLocator(numticks=count))
    axis.set_major_formatter(ticker.FuncFormatter(lambda v, _: f'{v/scale:g}'))
    axis.set_minor_formatter(ticker.NullFormatter())


def line(ax, x, y, color=BLUE, **kwargs):
    ax.plot(x, y, color=color, **kwargs)


def heat(fig, ax, frame, label, *, cm=SEQ, norm=None, every_x=1, every_y=1):
    cm = cm.copy()
    cm.set_bad('#e4e7e9')
    z = ax.imshow(frame.to_numpy(dtype=float), aspect='auto', cmap=cm,
                  norm=norm, interpolation='nearest')
    ax.set_xticks(np.arange(frame.shape[1])[::every_x], frame.columns[::every_x])
    ax.set_yticks(np.arange(frame.shape[0])[::every_y], frame.index[::every_y])
    ax.tick_params(length=0)
    ax.spines[['bottom','left']].set_visible(False)
    cb = fig.colorbar(z, ax=ax, shrink=.87, pad=.035, aspect=22)
    cb.set_label(label)
    return z


def bars(ax, labels, values, color=BLUE, xlabel=None):
    y = np.arange(len(values))
    ax.barh(y, values, color=color, height=.65)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlabel(xlabel or '')
    grid(ax, 'x')


def intervals(ax, y, value, lo, hi, color=BLUE, marker='o', label=None):
    ax.hlines(y, lo, hi, lw=1.6, color=color)
    ax.plot(value, y, linestyle='none', marker=marker, ms=5.5, color=color, label=label)


def flow(c, ident, title, note, sources, steps):
    fig, ax = c.make(2.65)
    ax.set(xlim=(0,1), ylim=(0,1)); ax.axis('off')
    centers = np.linspace(.12,.88,len(steps))
    for i,(xx,(tag,name,details)) in enumerate(zip(centers,steps)):
        color = COLORS[i % len(COLORS)]
        ax.add_patch(FancyBboxPatch((xx-.104,.24),.208,.55,boxstyle='round,pad=.012',
                                    facecolor=PALE, edgecolor=color, linewidth=1.1))
        ax.text(xx,.67,tag,ha='center',va='center',color=color,weight='bold')
        ax.text(xx,.52,name,ha='center',va='center',fontsize=13,weight='bold')
        ax.text(xx,.34,details,ha='center',va='center',linespacing=1.35)
        if i:
            ax.annotate('',(xx-.114,.51),(centers[i-1]+.114,.51),
                        arrowprops=dict(arrowstyle='->',color=SLATE,shrinkA=0,shrinkB=0))
    c.put(ident,title,note,sources,fig)


def routes(c):
    df = read('F18').dropna(subset=['o_lon','o_lat','d_lon','d_lat'])
    df = df[df.o_lon.between(-126,-65) & df.d_lon.between(-126,-65)
            & df.o_lat.between(22,52) & df.d_lat.between(22,52)]
    nodes = read('U11').query('-126 < lon < -65 and 22 < lat < 52').dropna(subset=['lon','lat'])
    for cover in (True, False):
        if cover:
            fig, ax = plt.subplots(figsize=(WIDTH,3.70), facecolor='#102A40')
            fig.subplots_adjust(left=.04,right=.97,bottom=.13,top=.98)
            ax.set_facecolor('#102A40')
            line_color, node_color = '#83D6DC', '#D8F9F6'
        else:
            fig, ax = c.make(4.3)
            ax.set_facecolor('#f3f7f9')
            line_color, node_color = BLUE, AMBER
        a = df[['o_lon','o_lat']].to_numpy(); b = df[['d_lon','d_lat']].to_numpy()
        t = np.linspace(0,1,36)[None,:,None]
        xy = a[:,None,:] * (1-t) + b[:,None,:] * t
        if cover:
            xy[:,:,1] += np.sin(np.pi*t[0,:,0]) * np.abs(a[:,0]-b[:,0])[:,None] * .08
        strength = np.sqrt(df.flights/df.flights.max()).to_numpy()
        ax.add_collection(LineCollection(xy, colors=line_color, linewidths=.35+1.5*strength,
                                         alpha=.24 if cover else .30))
        ax.scatter(nodes.lon,nodes.lat,s=6+np.sqrt(nodes.records/nodes.records.max())*90,c=node_color,
                   alpha=.82,edgecolors='white',linewidths=.3,zorder=3)
        shifts = {'DFW':(4,-9),'ORD':(3,6),'ATL':(5,-9),'DEN':(4,6),'LAX':(1,-13),'SEA':(5,4),'JFK':(6,2)}
        for row in nodes[nodes.airport.isin(shifts)].itertuples():
            ax.annotate(row.airport,(row.lon,row.lat),xytext=shifts[row.airport],textcoords='offset points',
                        color='#F1FCFB' if cover else INK,weight='bold',fontsize=11)
        ax.set(xlim=(-126,-65),ylim=(22,52))
        if cover:
            ax.set_xticks([]); ax.set_yticks([]); ax.spines[:].set_visible(False)
            fig.text(.045,.045,'美国本土机场与样本主要航线｜经纬度示意',color='#DEEDFA',fontsize=12)
            fig.savefig(c.directory/'cover.pdf'); plt.close(fig)
        else:
            ax.set(xlabel='经度（度）',ylabel='纬度（度）'); ax.grid(alpha=.55)
            c.put('P19','主要航线与机场量级的经纬度投影',
                  '线宽随源表航线班量平方根变化，点面积随机场报告量平方根变化；仅展示源表中位于图幅的航线和机场，不绘行政边界。', 'F18 U11',fig)


def scope(c):
    m = read('month-metrics').assign(year=lambda t:t.month.str[:4].astype(int),
                                     mo=lambda t:t.month.str[-2:].astype(int), present=1)
    flow(c,'P01','从记录到配置决策的证据链','各步以各自可用样本为分母，箭头表示工作流，不表示因果关系。','month-metrics turn-effects model-month replay-pairs',[
        ('01','归档与清洗','逐月分区\n状态闭合'),('02','定位负担','机场与时段\n延误分布'),
        ('03','验证风险','同机与异机\n时序留出'),('04','评估规则','等投入回放\n容量检验')])
    fig, ax = c.make(4.8)
    t=m.pivot(index='year',columns='mo',values='present').reindex(range(1987,2027))
    ax.imshow(t.notna(),cmap=mpl.colors.ListedColormap(['#e4e7e9',TEAL]),aspect='auto',interpolation='nearest')
    ax.set_xticks(range(12),range(1,13)); ax.set_yticks(range(0,40,4),range(1987,2027,4))
    ax.set(xlabel='自然月',ylabel='年份'); ax.tick_params(length=0); ax.spines[:].set_visible(False)
    handles=[mpl.patches.Patch(color=TEAL,label='有报告版分区'),mpl.patches.Patch(color='#e4e7e9',label='未纳入')]
    ax.legend(handles=handles,loc='upper center',bbox_to_anchor=(.5,1.12),ncol=2)
    c.put('P02','报告承运人版月度覆盖','每格对应一个自然月；灰格不等于零航班，2026 年仅纳入 1 至 9 月。','month-metrics',fig)

    s=m.select_dtypes('number').sum()
    fields=['arrivals','cancellations','diversions','arrival_missing','status_conflict','bad_status']
    if not m[fields].sum(axis=1).eq(m.records).all():
        raise ValueError('Reporting states do not close')
    fig, ax = c.make(3.5)
    v=s[fields]/s.records*100
    left=0
    for i,(name,pct) in enumerate(zip(['有效正常到港','取消','备降','缺到港','状态冲突','状态异常'],v)):
        ax.barh([0],[pct],left=left,height=.32,color=COLORS[i%4]); left+=pct
        if i == 0:
            ax.text(2,0,f'{name}  {pct:.2f}%',color='white',va='center',fontsize=14,weight='bold')
        else:
            ax.text(1+50*((i-1)//3),-.48-.23*((i-1)%3),f'{name}：{pct:.4f}%',fontsize=12)
    ax.set(xlim=(0,100),ylim=(-1.14,.37),yticks=[],xlabel='占全部报告记录（%）'); ax.spines['left'].set_visible(False)
    c.put('P03','互斥状态及全体报告分母','有效正常到港为取消、备降均为否，且到港延误可用。小类别用数值标注，不按最小宽度夸大。','month-metrics',fig)

    n=m[m.year.ge(2000)].copy(); x=pd.to_datetime(n.month)
    fig, axs=c.make(4.7,2,1,sharex=True)
    line(axs[0],x,n.tail_missing_pct); axs[0].set(ylabel='机尾缺失率（%）',title='(a) 机尾标识')
    line(axs[1],x,n.arrival_missing/n.records*100,TEAL,label='缺到港状态')
    line(axs[1],x,n.bad_dep_clock/n.records*100,AMBER,label='计划起飞时刻异常')
    axs[1].set(ylabel='占报告行（%）',title='(b) 到港记录与计划时刻'); key(axs[1],loc='upper right')
    for ax in axs: calendar(ax,4)
    c.put('P04','字段可用性与同机配对前提','2000 年 1 月至 2026 年 9 月。字段审计比例均以该月报告行作分母；字段异常与状态口径不能相加。','month-metrics',fig)


def times(c):
    m=read('month-metrics').query("month >= '2000-01'").assign(x=lambda t:pd.to_datetime(t.month))
    fig,axs=c.make(5.15,3,1,sharex=True)
    for ax,y,title,color in zip(axs,[m.records/1e4,m.arr15_pct,m.cancel_pct],
                                ['(a) 报告记录（万条）','(b) 有效到港晚点率（%）','(c) 全体报告取消率（%）'],COLORS):
        line(ax,m.x,y,color); ax.set_title(title); calendar(ax,4)
        ax.axvspan(pd.Timestamp('2020-03'),pd.Timestamp('2020-06'),color='#c4d4e0',alpha=.62)
    c.put('P05','报告量、条件晚到与取消的长时序','2000 年 1 月至 2026 年 9 月；阴影指 2020 年 3 至 5 月，仅标记观察窗。三轴各自使用相应分母与单位。','month-metrics',fig)

    t=m.assign(year=m.x.dt.year,mo=m.x.dt.month).query('year >= 2010').pivot(index='year',columns='mo',values='arr15_pct')
    fig,ax=c.make(4.65); heat(fig,ax,t,'有效到港晚点率（%）',every_y=2)
    ax.set(xlabel='自然月',ylabel='年份')
    c.put('P06','逐年逐月的晚到率日历','2010 年至 2026 年 9 月；颜色为月内有效到港 ARR15，灰格未进入观测。','month-metrics',fig)

    t=read('stl-arrival'); x=pd.to_datetime(t.date)
    fig,axs=c.make(5.15,3,1,sharex=True)
    line(axs[0],x,t.observed,SLATE,label='观测'); line(axs[0],x,t.trend,BLUE,label='趋势'); key(axs[0],ncol=2)
    axs[0].set_title('(a) 观测与趋势（%）')
    for ax,k,label,col in zip(axs[1:],['seasonal','residual'],['(b) 季节分量（百分点）','(c) 剩余分量（百分点）'],[TEAL,AMBER]):
        line(ax,x,t[k],col); ax.axhline(0,color=SLATE,lw=.7); ax.set_title(label)
    for ax in axs: calendar(ax)
    c.put('P07','近期月度晚到率的季节分解','2021 至 2025 年连续月；稳健 STL、12 个月周期，分解描述系列结构，不外推为未来预测。','stl-arrival',fig)

    t=read('weekday-hour.parquet').query('2024 <= year <= 2026').groupby(['weekday','hour'])[['late15','arrivals','dep_late15','dep_observed']].sum()
    fig,axs=c.make(5.1,2,1)
    for ax,z,title in zip(axs,[(t.late15/t.arrivals*100).unstack(),(t.dep_late15/t.dep_observed*100).unstack()],
                           ['(a) 到港（按计划起飞当地小时分组）','(b) 起飞（按计划起飞当地小时分组）']):
        z.index=list('一二三四五六日'); heat(fig,ax,z,'晚点率（%）',norm=mpl.colors.Normalize(5,40),every_x=3)
        ax.set_title(title)
    axs[1].set_xlabel('计划起飞当地小时');
    c.put('P08','星期与时段的到港、起飞晚点热图','2024 年 1 月至 2026 年 9 月。上下共享色标；上图分母是有效到港，下图是起飞延误可用记录。','weekday-hour.parquet',fig)

    t=read('calendar-effects'); fig,axs=c.make(5.6,3,1,sharex=True)
    for ax,(event,z),color in zip(axs,t.groupby('event'),COLORS):
        ax.errorbar(z.offset,z.effect_pp,yerr=[z.effect_pp-z.lo,z.hi-z.effect_pp],fmt='o',color=color,capsize=3)
        ax.axhline(0,color=SLATE,lw=.7); ax.set(ylim=(-16,15),title=EVENT[event],yticks=[-10,0,10]); grid(ax)
    axs[-1].set(xticks=range(-2,3),xlabel='相对节日日期（天）'); fig.supylabel('ARR15 差（百分点）',fontsize=11)
    c.put('P09','节日前后与同星期日期的配对差','2010 至 2025 年；点是年度等权差，线为按年重采样的 95% 区间。15 项同时检验另作 Holm 校正。','calendar-effects calendar-pairs',fig)

    t=read('F06'); x=np.arange(len(t)); fig,ax=c.make(3.55)
    for idx,(k,label) in enumerate([('raw_diff_pp','原始差'),('standardized_pp','共同权重标准化'),('mix_pp','构成差')]):
        ax.bar(x+(idx-1)*.24,t[k],.22,label=label,color=COLORS[idx])
    ax.set(xticks=x,xticklabels=[f'{a} 到 {b}' for a,b in zip(t.year_a,t.year_b)],ylabel='ARR15 差（百分点）'); grid(ax); key(ax,ncol=3)
    c.put('P10','同月窗口的年度差与构成分解','承运人×月份共同支持；2025 与 2026 仅比较 1 至 9 月。构成差等于原始差减标准化差，不是机制的因果份额。','F06',fig)

    t=read('delay-frequency.parquet'); fig,ax=c.make(4.5)
    for year,color,style in zip((2004,2019,2025),COLORS,('-','--','-.')):
        z=t[t.year.eq(year)].sort_values('arrival_minutes'); total=z.arrivals.sum()
        share=z.arrivals.iloc[::-1].cumsum().iloc[::-1]/total*100
        mask=z.arrival_minutes.between(-30,420)
        line(ax,z.arrival_minutes[mask],share[mask],color,ls=style,label=str(year),drawstyle='steps-post')
    for v in (15,60,180): ax.axvline(v,ls=':',lw=.85,color=SLATE)
    ax.set(yscale='log',xlabel='到港延误阈值（分钟）',ylabel='达到或超过阈值（%）',xticks=[0,15,60,120,180,300,420]); grid(ax); key(ax)
    decimal_log(ax.yaxis)
    c.put('P11','延误阈值的超越概率','三组选定完整年，有效正常到港；纵轴对数尺度，展示区间不改变分母，尾部超过 420 分钟的航班仍计入概率。','delay-frequency.parquet',fig)

    t=read('delay-moments').query('2000 <= year <= 2025'); fig,axs=c.make(4.5,2,1,sharex=True)
    for ax,cols in zip(axs,[('p50','p90','p95'),('p99','p999')]):
        for i,k in enumerate(cols): line(ax,t.year,t[k],COLORS[i],label=k.upper(),ls=('-','--','-.')[i])
        ax.set_ylabel('到港延误（分钟）'); key(ax,ncol=len(cols)); grid(ax)
    axs[-1].set(xticks=np.arange(2000,2026,5),xlabel='完整自然年')
    c.put('P12','到港延误中心和尾部的年度分位数','2000 至 2025 年，有效正常到港；上下使用不同纵轴，P999 指第 99.9 百分位。','delay-moments',fig)

    t=read('G09'); u=read('G10').sort_values('share',ascending=False)
    fig,axs=c.make(4.1,2,1)
    names=t.cause.replace({'国家航空系统':'航空系统','前序航班到晚':'前序晚到'}); x=np.arange(len(t))
    axs[0].bar(x,t.minutes/1e8,color=BLUE,width=.6); axs[0].set(xticks=x,xticklabels=names,ylabel='亿分钟',title='(a) 已报告晚到原因分钟')
    x=np.arange(len(u)); axs[1].bar(x,u.share,color=TEAL,width=.6); axs[1].set(xticks=x,xticklabels=u.label,ylabel='占取消（%）',title='(b) 取消原因构成')
    for ax in axs: grid(ax)
    c.put('P13','已报告晚到原因与取消原因','两面板采用不同统计对象。原因分钟只来自观测到归因字段的晚到；取消原因保留未列类别。','G09 G10',fig)


def places(c):
    t=read('airport-risk').sort_values('late_minutes',ascending=False).copy(); top=t.head(12)
    fig,axs=c.make(4.5,1,2,gridspec_kw={'width_ratios':[1.12,1]})
    bars(axs[0],top.airport,top.late_minutes/1e6,xlabel='累计晚到（百万分钟）')
    z=t.sort_values('late_minutes'); s=np.r_[0,z.late_minutes.cumsum()/z.late_minutes.sum()*100]
    p=np.linspace(0,100,len(s)); line(axs[1],p,p,SLATE,ls=':',label='均分参考')
    line(axs[1],p,s,TEAL,label='实际分布'); axs[1].fill_between(p,s,p,color=PALE)
    axs[1].set(xlabel='累计机场比例（%）',ylabel='累计晚到分钟（%）',xlim=(0,100),ylim=(0,100)); grid(axs[1]); key(axs[1],loc='upper left')
    c.put('P14','高负担机场与机场间集中度','2024 年 1 月至 2026 年 9 月；左图为累计晚到分钟前 12，右图为全部有有效到港的机场，按分钟从小到大排列。','airport-risk',fig)

    fig,ax=c.make(4.9); q=t[t.arrivals.ge(10000)].copy()
    ax.scatter(q.arrivals,q.arr15_pct,s=20,c=TEAL,alpha=.62,edgecolors='none')
    ref=100*t.late15.sum()/t.arrivals.sum()
    ax.axhline(ref,c=SLATE,ls='--',lw=.9,label='全机场加权值')
    wide=t.head(6); offsets=[(7,-5),(7,8),(6,-12),(7,3),(-26,5),(-26,-12)]
    for row,offset in zip(wide.itertuples(),offsets):
        ax.annotate(row.airport,(row.arrivals,row.arr15_pct),xytext=offset,textcoords='offset points',weight='bold')
    ax.set(xscale='log',xlabel='有效到港（万次，对数刻度）',ylabel='ARR15（%）'); grid(ax); key(ax)
    decimal_log(ax.xaxis, scale=10000)
    c.put('P15','机场规模与条件晚到风险','近 33 个月，显示有效到港至少 1 万次的机场，每点一个机场；标注的是累计晚到分钟靠前的六个机场。','airport-risk',fig)

    t['burden_rank']=t.late_minutes.rank(ascending=False,method='min')
    q=t[t.arrivals.ge(10000)].copy(); q['unit_rank']=q.minutes_per_report.rank(ascending=False,method='min')
    fig,ax=c.make(4.25); ax.set_xlim(-.24,1.23)
    z=q.nsmallest(10,'burden_rank'); lim=int(z.unit_rank.max())+8
    ax.set_ylim(lim,0)
    for i,r in enumerate(z.itertuples()):
        color=TEAL if r.unit_rank<=r.burden_rank else BLUE
        line(ax,[0,1],[r.burden_rank,r.unit_rank],color,marker='o',alpha=.76)
        label_y=3+(.95*lim-3)*i/9
        ax.annotate(r.airport,(0,r.burden_rank),xytext=(-.15,label_y),ha='left',va='center',
                    arrowprops=dict(arrowstyle='-',color='#9baeb8',lw=.7))
    ax.set(xticks=[0,1],xticklabels=['总分钟排名','每报告行分钟排名'],ylabel='名次（越靠上越高）'); grid(ax)
    c.put('P16','同一批机场的总量与单位负担名次','以总负担前十为展示对象；右侧在到港至少一万次的机场中排序。每报告行分钟含取消、备降等报告行作分母。','airport-risk',fig)

    z=t.iloc[:14].dropna(subset=['lo','hi']).sort_values('diff_pp',ascending=False).reset_index(drop=True)
    fig,ax=c.make(4.75); y=np.arange(len(z))
    for yy,r in enumerate(z.itertuples()): intervals(ax,yy,r.diff_pp,r.lo,r.hi,TEAL if r.p_by<.05 else BLUE,'D' if r.p_by<.05 else 'o')
    ax.axvline(0,color=SLATE,lw=.9,ls='--'); ax.set(yticks=y,yticklabels=z.airport,xlabel='相对其余机场 ARR15 差（百分点）'); ax.invert_yaxis(); grid(ax,'x')
    c.put('P17','高负担机场的同期率差与区间','每个机场与其余机场在同周比较；线为四周块重采样 95% 区间，菱形表示在全部可检验机场的 BY 调整后仍小于 0.05。','airport-risk',fig)

    t=read('carrier-standardized').sort_values('standardized_pct',ascending=False)
    fig,axs=c.make(4.75,1,2,sharey=True,gridspec_kw={'width_ratios':[1.2,1]}); y=np.arange(len(t))
    for i,(k,label) in enumerate([('observed_full_pct','全样本'),('observed_common_pct','共同子样本'),('standardized_pct','标准化')]):
        axs[0].scatter(t[k],y+(i-1)*.18,c=COLORS[i],marker=('o','s','D')[i],label=label,s=32)
    axs[0].set(yticks=y,yticklabels=t.code,xlabel='ARR15（%）',title='(a) 组成调整'); axs[0].invert_yaxis()
    axs[0].set_ylim(len(t)-.4,-1.05); key(axs[0],loc='upper left',ncol=1,bbox_to_anchor=(.02,.95))
    intervals(axs[1],y,t.diff_pp,t.lo,t.hi,TEAL,marker='D'); axs[1].axvline(0,ls=':',color=SLATE)
    axs[1].set(xlabel='标准化减共同样本（百分点）',title='(b) 同月配对差')
    for a in axs: grid(a,'x')
    c.put('P18','共同机场月份上的承运人标准化','2023 至 2025 年；纳入五家承运人共同可观察的机场月份，共用权重；右图为三个月块重采样 95% 区间。','carrier-standardized carrier-common-support',fig)

    routes(c)
    t=read('network-year').query('2000 <= year <= 2025'); fig,axs=c.make(4.75,2,2)
    for ax,k,name,color in zip(axs.flat,['nodes','edges','density','route_delay_gini'],['(a) 机场节点数','(b) 有向航线数','(c) 有向网络密度（%）','(d) 航线延误分钟基尼'],COLORS):
        line(ax,t.year,t[k]*(100 if k=='density' else 1),color); ax.set(title=name,xticks=[2000,2008,2016,2025]); grid(ax)
    c.put('P20','有向网络覆盖与延误集中随时间变化','完整年，每年报告量至少 52 的有向航线进入图结构；密度分母随节点数变化，基尼描述入图航线分钟不均等。','network-year',fig)


def turns(c):
    flow(c,'P21','同机配对与异机对照的观测设计','示意不代表实际数量。对照匹配仍不能完全识别换机、机场容量和调度恢复的影响。','turn-week-strata.parquet turn-effects',[
        ('入港','先序航段','有效时刻\n同一机尾'),('连接','计划周转','同一机场\n20 至 240 分钟'),
        ('起飞','后序航段','同机结局\n起飞晚点'),('对照','异机候选','同机场同窗\n异机结局')])
    t=read('F17'); a=['<15','15–59','60+']
    inbound=sorted(t.inbound.unique(),key=lambda s: 0 if '<' in s else 1 if '15' in s else 2)
    outbound=sorted(t.outbound.unique(),key=lambda s: 0 if '<' in s else 1 if '15' in s else 2)
    z=t.pivot(index='inbound',columns='outbound',values='conditional').reindex(index=inbound,columns=outbound)*100
    z.index=a; z.columns=a
    fig,ax=c.make(3.7); heat(fig,ax,z,'同一先序组内占比（%）',norm=mpl.colors.Normalize(0,100))
    for i,j in np.ndindex(z.shape):
        ax.text(j,i,f'{z.iloc[i,j]:.1f}%',ha='center',va='center',color='white' if z.iloc[i,j]>=53 else INK,fontsize=14)
    ax.set(xlabel='后序起飞延误（分钟）',ylabel='先序到港延误（分钟）')
    c.put('P22','先序到港与后序起飞的条件转移矩阵','冻结同机边，按先序延误档行归一；同行三格之和为 100%，没有异机对照的筛选要求。','F17',fig)

    t=read('turn-effects'); x=t.query("design == 'all' or design == 'gap'").copy()
    x['grp']=x.stratum.map({'All':'总体','20-59':'20 至 59','60-119':'60 至 119','120-240':'120 至 240'})
    order=['总体','20 至 59','60 至 119','120 至 240']; y=np.arange(len(order))
    fig,ax=c.make(4.1)
    for idx,(k,label) in enumerate([('same','同机差'),('other','异机差'),('excess','两差之差')]):
        z=x[x.contrast.eq(k)].set_index('grp').loc[order]; intervals(ax,y+(idx-1)*.20,z.effect_pp,z.lo,z.hi,COLORS[idx],('o','s','D')[idx],label)
    ax.set(yticks=y,yticklabels=order,xlabel='起飞晚点率差（百分点）',xlim=(0,88)); ax.invert_yaxis(); ax.set_ylim(4.05,-.55); grid(ax,'x'); key(ax,ncol=3,loc='lower right')
    c.put('P23','计划间隔不同，同机额外关联的量级也不同','仅含可配边；每组先做先序晚到与未晚到的后序率差，再作同机减异机。线为四周块重采样 95% 区间。','turn-effects',fig)

    t=read('F22').copy(); bounds=np.arange(0,151,10); norm=LogNorm(vmin=1,vmax=100000)
    fig,axs=c.make(4.75,1,3,sharey=True)
    for ax,name in zip(axs,('20–59','60–119','120–240')):
        z=t[t.slack.eq(name)]
        h,_,_=np.histogram2d(z.prior_delay,z.dep_delay,bins=[bounds,bounds],weights=z.edges)
        img=ax.pcolormesh(bounds,bounds,np.ma.masked_equal(h.T,0),cmap=SEQ,norm=norm)
        ax.plot([0,150],[0,150],color=RED,ls='--',lw=.85); ax.set(title=name+' 分钟',xticks=[0,50,100,150])
    fig.supxlabel('先序正到港延误（分钟）',fontsize=11); axs[0].set_ylabel('后序非负起飞延误（分钟）')
    cb=fig.colorbar(img,ax=axs,shrink=.85,pad=.02); cb.set_label('格内边数（对数）'); decimal_log(cb.ax.yaxis)
    c.put('P24','不同周转间隔的前后序延误联合分布','冻结源表中先序为正延误、后序起飞延误截零的边；每格 10 分钟，显示 0 至 150 分钟窗口，三图同色标，虚线为相等。','F22',fig)

    t=read('F24').groupby(['kind','chain_edges']).chains.sum().reset_index(); fig,ax=c.make(4.8)
    for (k,z),color,style in zip(t.groupby('kind'),COLORS,('--','-')):
        z=z.sort_values('chain_edges'); y=z.chains.iloc[::-1].cumsum().iloc[::-1]/z.chains.sum()*100
        line(ax,z.chain_edges,y,color,ls=style,drawstyle='steps-post',label='连续晚到链' if k=='late_length' else '连续同机链')
    ax.set(xlim=(1,26),yscale='log',xlabel='连续连接长度（边）',ylabel='不少于该长度的占比（%）'); grid(ax); key(ax)
    decimal_log(ax.yaxis)
    c.put('P25','飞行衔接链与连续晚到链的长度尾部','2024 年 1 月至 2026 年 9 月；各曲线以本类链或链段为分母。横轴展示至 26 边，分母仍包含更长记录。','F24',fig)

    t=read('weather-matching').pivot(index='iata',columns='weather_band',values='edges').fillna(0)
    frac=t.div(t.sum(axis=1),axis=0).mul(100).sort_values('unmatched',ascending=False)
    fig,ax=c.make(4.35); left=np.zeros(len(frac))
    for k,label,color in [('adverse','不利观测',AMBER),('other-observed','其他已观测',TEAL),('unmatched','未匹配','#c9d5dd')]:
        ax.barh(frac.index,frac[k],left=left,color=color,label=label,height=.65); left+=frac[k].to_numpy()
    ax.invert_yaxis(); ax.set(xlim=(0,100),xlabel='占该机场候选边（%）'); key(ax,loc='upper center',bbox_to_anchor=(.5,1.12),ncol=3)
    c.put('P26','天气观测覆盖和未匹配样本','仅显示有可用天气层的机场；按计划起飞前不超过 90 分钟匹配，未匹配不按晴好处理。','weather-matching',fig)

    t=read('turn-effects').query("design == 'weather product × conditions' and contrast == 'excess'").copy()
    t['label']=t.stratum.str.replace('ghcn_flagged','GHCN 有旗标',regex=False).str.replace('ghcn_unflagged','GHCN 无旗标',regex=False).str.replace('isd_flagged','ISD 有旗标',regex=False).str.replace('other-observed','其他',regex=False).str.replace('adverse','不利',regex=False)
    fig,ax=c.make(4.7); y=np.arange(len(t)); intervals(ax,y,t.effect_pp,t.lo,t.hi,TEAL,'D')
    ax.set(yticks=y,yticklabels=t.label,xlabel='同机差减异机差（百分点）'); ax.invert_yaxis(); grid(ax,'x')
    c.put('P27','天气来源和观测状态分层下的同机额外关联','排除天气未匹配边；点为各层估计、线为四周块重采样区间。跨层差不等价于天气的因果效应。','turn-effects',fig)


def models(c):
    t=read('model-month').query("domain=='temporal' and fraction==.1").copy()
    fig,ax=c.make(2.85)
    ax.hlines([1,0],pd.to_datetime(['2021-01','2025-01']),pd.to_datetime(['2024-10','2026-09']),color=[BLUE,TEAL],linewidth=16)
    ax.axvspan(pd.Timestamp('2024-11'),pd.Timestamp('2025-01'),color='#f1e1d3')
    ax.set(yticks=[1,0],yticklabels=['训练标签期','回测发行期'],ylim=(-.6,1.6),xlim=pd.to_datetime(['2020-10','2027-01'])); calendar(ax)
    ax.text(pd.Timestamp('2024-12'),.48,'隔离月',ha='center',color=AMBER,weight='bold')
    c.put('P28','训练、隔离与时序留出','2025 年 1 月至 2026 年 9 月按月发行；候选按滞后历史记录确定，实际上游发行时点未核验。','model-month',fig)

    fig,ax=c.make(4.3)
    for (k,z),color,style in zip(t.groupby('rule'),COLORS,('-','--','-.',':')):
        line(ax,pd.to_datetime(z.month),z.coverage,color,ls=style,label=RULE[k],marker='o',ms=3.1)
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=4)); ax.xaxis.set_major_formatter(mdates.DateFormatter('%y-%m'))
    ax.set(ylabel='可观测分钟覆盖（%）',xlabel='回测月份（年-月）'); grid(ax); key(ax,ncol=2)
    c.put('P29','10% 固定名额下的逐月覆盖','各规则在同月使用同一发行候选集合；覆盖分母是这些候选中结局可观测的晚起飞分钟。','model-month',fig)

    t=read('model-effects').query('fraction == .1'); fig,ax=c.make(4.15); y=np.arange(4)
    for i,k in enumerate(['historic_minutes','ridge','gradient']):
        z=t[t.rule.eq(k)].set_index('domain').loc[list(DOM)]
        intervals(ax,y+(i-1)*.18,z.delta_pp,z.lo_pp,z.hi_pp,COLORS[i],('o','s','D')[i],RULE[k])
    ax.axvline(0,color=SLATE,ls=':',lw=.9); ax.set(yticks=y,yticklabels=list(DOM.values()),xlabel='较按量规则的覆盖增量（百分点）')
    ax.invert_yaxis(); ax.set_ylim(4.15,-.7); grid(ax,'x'); key(ax,ncol=3,loc='lower right')
    c.put('P30','时序与组留出的排序增量','21 个目标月、10% 名额；区间基于配对的三个月移动块。组留出仍允许从目标组读取滞后历史。','model-effects',fig)

    t=read('model-effects').query("domain == 'temporal'"); fig,ax=c.make(4.55)
    for i,k in enumerate(['historic_minutes','ridge','gradient']):
        z=t[t.rule.eq(k)]; x=z.fraction*100+(i-1)*.45
        ax.errorbar(x,z.delta_pp,[z.delta_pp-z.lo_pp,z.hi_pp-z.delta_pp],fmt=('--o','--s','-D')[i],
                    color=COLORS[i],ms=5,capsize=3,label=RULE[k]);
    ax.axhline(0,color=SLATE,lw=.8,ls=':'); ax.set(xticks=[5,10,20],xlabel='名额占发行候选（%）',ylabel='覆盖增量（百分点）'); grid(ax); key(ax,ncol=3)
    c.put('P31','排序增量对筛选名额的敏感性','时间留出；5%、10%、20% 分别与同名额按量规则对比。横向小错位仅为防止区间遮挡。','model-effects',fig)

    t=read('model-pr').query("domain == 'temporal'"); rel=read('model-reliability').query("domain == 'temporal'")
    base=read('model-classification').query("domain == 'temporal'").prevalence.iloc[0]
    fig,axs=c.make(4.4,1,2)
    for i,k in enumerate(['volume_probability','logistic','gradient']):
        z=t[t.rule.eq(k)].sort_values('recall'); r=rel[rel.rule.eq(k)].sort_values('mean_score')
        line(axs[0],z.recall,z.precision,COLORS[i],ls=('--',':','-')[i],label=RULE[k]);
        line(axs[1],r.mean_score,r.observed_rate,COLORS[i],ls=('--',':','-')[i],marker=('o','s','D')[i],ms=3.5)
    axs[0].axhline(base,ls=':',color=SLATE,lw=.8)
    axs[0].set(title='(a) 精确率与召回率',xlabel='召回率',ylabel='精确率')
    key(axs[0],loc='lower left',bbox_to_anchor=(0,.21))
    line(axs[1],[0,1],[0,1],SLATE,ls=':'); axs[1].set(title='(b) 预测分箱与观测率',xlabel='平均预测概率',ylabel='实际高负担率')
    for ax in axs: ax.set(xlim=(0,1.02),ylim=(0,1.02)); grid(ax)
    c.put('P32','高负担场景的分类和校准诊断','时间留出、仅有结局候选；正类阈值由训练域确定。左图虚线为阳性占比，右图斜直线是完美校准参考。','model-pr model-reliability model-classification',fig)

    t=read('model-regression'); fig,ax=c.make(3.7); x=np.arange(4)
    for i,k in enumerate(['historic_minutes','ridge','gradient']):
        z=t[t.rule.eq(k)].set_index('domain').loc[list(DOM)]
        ax.bar(x+(i-1)*.23,z.mae,.21,label=RULE[k],color=COLORS[i]);
    ax.set(xticks=x,xticklabels=list(DOM.values()),ylabel='平均绝对误差（分钟／场景）'); grid(ax)
    key(ax,ncol=3,loc='lower left',bbox_to_anchor=(0,1),borderaxespad=0)
    c.put('P33','绝对误差的分域比较','只对发行且有结局的候选计算分钟误差；不同域的分布和样本数不同，不把域间误差差异单独归因于模型。','model-regression',fig)


def replay(c):
    t=read('replay-rebuilt'); group=t.query('efficiency==.7').groupby(['budget_per_100','strategy']).proxy_per_100.mean()
    fig,ax=c.make(3.85)
    for i,k in enumerate(['risk','uniform','volume']):
        z=group.xs(k,level='strategy'); line(ax,z.index,z.values,COLORS[i],marker=('D','s','o')[i],label=RULE[k],ls=('-','--',':')[i]);
    ax.set(xticks=sorted(t.budget_per_100.unique()),xlabel='预算（分钟／百合格边）',ylabel='代理吸收（分钟／百投入分钟）'); grid(ax); key(ax,ncol=3)
    c.put('P34','不同投入规模的代理吸收效率','2025 年 1 月至 2026 年 9 月，效率设为 0.70；点为逐月投入效率的等权均值，同月三策略投入相同。','replay-rebuilt',fig)

    t=read('replay-effects'); fig,axs=c.make(4.15,1,2,sharex=True,sharey=True)
    for ax,contrast,title in zip(axs,['risk_vs_uniform','risk_vs_volume'],['(a) 风险减均匀','(b) 风险减按量']):
        for i,(budget,z) in enumerate(t[t.contrast.eq(contrast)].groupby('budget')):
            ax.errorbar(z.efficiency,z.effect,[z.effect-z.lo,z.hi-z.effect],color=COLORS[i],
                        fmt=('-D','--s',':o')[i],ms=4,capsize=3,label=f'{budget:.0f} 分钟')
        ax.set(xticks=[0,.35,.7,1],title=title,xlabel='代理效率参数'); ax.axhline(0,color=SLATE,ls=':',lw=.8); grid(ax)
    axs[0].set_ylabel('配对差（分钟／百投入分钟）'); key(axs[0],loc='upper left')
    c.put('P35','效率和预算双维度的配对差','每个预算单位均为分钟／百合格边；点为月等权差，区间为三个月块重采样。效率零是公式核验，不是现场处理组。','replay-effects',fig)

    t=read('replay-pairs').query('budget_per_100 == 50 and efficiency == .7'); fig,axs=c.make(4.7,2,1,sharex=True)
    x=pd.to_datetime(t.month)
    for i,(field,label) in enumerate([('risk_vs_uniform','风险减均匀'),('risk_vs_volume','风险减按量')]):
        line(axs[0],x,t[field],COLORS[i],ls=('-','--')[i],marker='o',ms=3,label=label)
    for i,k in enumerate(['risk','uniform','volume']):
        line(axs[1],x,t[f'{k}_regret'],COLORS[i],ls=('-','--',':')[i],label=RULE[k]);
    axs[0].set_title('(a) 相同预算的配对差'); axs[1].set_title('(b) 相对当月三规则最优的差额')
    for ax in axs:
        ax.xaxis.set_major_locator(mdates.MonthLocator(interval=4)); ax.xaxis.set_major_formatter(mdates.DateFormatter('%y-%m'))
        grid(ax); key(ax,ncol=3); ax.set_ylim(bottom=0)
    fig.supylabel('分钟／百投入分钟',fontsize=11); axs[1].set_xlabel('回放月份（年-月）')
    c.put('P36','逐月收益代理差与事后规则差额','50 分钟／百边、效率 0.70；事后基准为当月三个规则中的最大值，不是可执行的先验策略。','replay-pairs',fig)

    t=read('replay-capacity-rebuilt').query('efficiency == .7').assign(
        max_share=lambda d:100*d.max_unit_blocks/(d.inserted/5), spent=lambda d:100*d.inserted/d.requested)
    t=t.groupby(['cap_pct','strategy'])[['proxy_per_100','max_share']].mean().reset_index()
    fig,axs=c.make(4.45,2,1,sharex=True); labels=['volume','uniform','mean_proxy','lower_proxy']; x=np.arange(4)
    for i,(cap,z) in enumerate(t.groupby('cap_pct')):
        z=z.set_index('strategy').loc[labels]; xx=x+(i-.5)*.24
        axs[0].bar(xx,z.proxy_per_100,.22,color=COLORS[i],label=f'{cap}% 容量')
        axs[1].scatter(xx,z.max_share,s=40,c=COLORS[i],marker=('o','s')[i])
    axs[0].set_ylabel('代理吸收效率'); axs[1].set(ylabel='最大单位投入份额（%）',xticks=x,xticklabels=[RULE[k] for k in labels],ylim=(0,None))
    key(axs[0],ncol=2); grid(axs[0]); grid(axs[1])
    c.put('P37','局部容量约束下的代理表现与投入集中','效率 0.70；上图为分钟／百实际投入分钟。下图逐月求最大单位投入块占全体投入块比例，再对月平均。','replay-capacity-rebuilt',fig)


def external(c):
    t=read('G13').copy(); x=pd.to_datetime(t.month)
    fig,axs=c.make(5.0,2,1,sharex=True)
    line(axs[0],x,t.one_to_one_report_share,BLUE); axs[0].set_ylabel('一对一／报告版（%）')
    axs[0].yaxis.set_major_locator(ticker.MaxNLocator(4)); axs[0].yaxis.set_major_formatter(ticker.FormatStrFormatter('%.2f'))
    line(axs[1],x,t.marketing_only/1e4,TEAL,label='仅营销版'); line(axs[1],x,t.reporting_only/1e4,AMBER,label='仅报告版'); axs[1].set_ylabel('独有记录（万条）'); key(axs[1],ncol=2)
    for ax in axs: calendar(ax,2)
    c.put('P38','营销版与报告版的计划键重合及独有记录','同月计划键口径；一对一比例以报告行作分母。只跟进一对一子集，不把两版独有记录删除后称为全样本一致。','G13',fig)

    t=read('F42'); fig,axs=c.make(5.25,2,1,sharex=True); x=pd.to_datetime(t.month)
    for ax,k1,k2,title in [(axs[0],'bts_common','t100_common','(a) 共同键执行量'),(axs[1],'bts_all','t100_all','(b) 各自全量')]:
        line(ax,x,t[k1]/1e4,BLUE,label='BTS 报告版'); line(ax,x,t[k2]/1e4,AMBER,label='T-100',ls='--'); ax.set(title=title,ylabel='万次'); calendar(ax)
    key(axs[0],ncol=2)
    c.put('P39','T-100 与报告版的同键及全量对照','2024 年 1 月至 2026 年 9 月；共同键时间、路线和承运人支持可比较执行量，不验证晚到率。','F42',fig)

    t=read('F44').query('year == 2024').sort_values('boardings_rank'); fig,ax=c.make(4.6)
    z=np.arange(len(t));
    for i,r in enumerate(t.itertuples()):
        ax.hlines(i,r.boardings_rank,r.minutes_rank,color='#91a8b6',lw=1.2)
    ax.scatter(t.boardings_rank,z,c=BLUE,s=26,label='登机量名次'); ax.scatter(t.minutes_rank,z,c=AMBER,s=29,marker='D',label='晚到分钟名次')
    ax.set(yticks=z,yticklabels=t.airport,xlabel='名次（越靠左越高）'); ax.invert_yaxis(); grid(ax,'x'); key(ax,ncol=1)
    c.put('P40','FAA 登机量与 BTS 晚到分钟的机场排名',f'2024 年；显示源表全部 {len(t)} 个可对照机场，名次使用冻结源表；旅客登机不是航班或延误分钟分母。','F44',fig)

    t=read('G11'); fig,ax=c.make(4.1)
    for i,(code,z) in enumerate(t.groupby('airport')):
        ax.scatter(z.opsnet_occurrence_per_1000_operations,z.bts_departure_late_rate,
                   c=COLORS[i%4],marker=('o','s','D','^','v','P','X')[i%7],s=20,alpha=.68,label=code)
    ax.set(xlabel='OPSNET 每千次运行的本场延误次数',ylabel='BTS 起飞晚点率（%）'); grid(ax); key(ax,ncol=3,loc='upper right')
    c.put('P41','OPSNET 与 BTS 指标的机场月份分布','每点为已对齐机场月份；OPSNET 以运行次数、BTS 以可观测起飞航段为分母；不画 45 度等值线。','G11',fig)

    t=read('F21'); fig,axs=c.make(5.2,2,1,sharex=True)
    line(axs[0],t.k,100*t.event_late/t.event_n,RED,marker='o',ms=3,label='事件小时'); line(axs[0],t.k,100*t.control_late/t.control_n,TEAL,ls='--',marker='s',ms=3,label='对照小时')
    axs[0].set_ylabel('起飞晚点率（%）'); axs[1].bar(t.k,t.paired_hours,color=BLUE,width=.70); axs[1].set(ylabel='配对小时数',xlabel='距事件锚点（小时）',xticks=t.k[::2])
    for ax in axs: ax.axvline(0,color=SLATE,ls=':',lw=.8); grid(ax)
    key(axs[0],ncol=2)
    c.put('P42','风暴事件锚点前后的描述性对照','按冻结分析的机场近邻事件与配对小时聚合；可能包含预趋势、重复暴露及同期空域影响，不作因果事件研究。','F21 F45',fig)

    t=read('china-airports-2025').sort_values('passenger_rank'); z=t.head(14).reset_index(drop=True); y=np.arange(len(z))
    fig,ax=c.make(4.85)
    ax.hlines(y,z.passengers_2024_as_reported/1e6,z.passengers_2025/1e6,color='#9bb4bf',lw=1.5)
    ax.scatter(z.passengers_2024_as_reported/1e6,y,c=BLUE,s=26,label='2024（原表同期）')
    ax.scatter(z.passengers_2025/1e6,y,c=AMBER,s=29,marker='D',label='2025')
    ax.set(xlabel='旅客吞吐量（百万人次）',yticks=y,yticklabels=z.airport_name.str.replace('/','·')); ax.invert_yaxis(); grid(ax,'x'); key(ax,loc='lower right')
    c.put('P43','中国主要机场旅客吞吐量同比','按 2025 年吞吐量的前 14 名；2024 年使用同一官方工作表的上年同期列，不据此推断延误。','china-airports-2025',fig)

    z=t[(t.movements_2025>0)&(t.passengers_2025>0)]; fig,axs=c.make(4.25,1,2)
    axs[0].scatter(z.movements_2025,z.passengers_2025,s=17,c=TEAL,alpha=.57,edgecolors='none')
    axs[0].set(title='(a) 机场规模结构',xscale='log',yscale='log',xlabel='起降（万架次）',ylabel='吞吐量（万人次）')
    for axis in (axs[0].xaxis,axs[0].yaxis): decimal_log(axis,scale=10000)
    u=t.nlargest(10,'cargo_tonnes_2025'); bars(axs[1],u.airport_name.str.replace('/','·'),u.cargo_tonnes_2025/1e4,AMBER,'货邮（万吨）'); axs[1].set_title('(b) 货邮前十')
    grid(axs[0]); c.put('P44','中国机场起降、旅客和货邮结构','仅使用同一 CAAC 机场年度工作表。左图双对数，绘制起降与旅客吞吐量皆为正的机场；右图独立按货邮排序。','china-airports-2025',fig)


def build_charts(directory):
    configure()
    c=Charts(directory)
    for build in (scope,times,places,turns,models,replay,external):
        build(c)
    if sorted(c.items) != [f'P{i:02}' for i in range(1,45)]:
        raise ValueError('Incomplete final report plates')
    return c.items
