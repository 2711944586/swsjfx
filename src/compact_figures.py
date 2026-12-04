"""Redraw selected figures at the 82 mm column measure; do not shrink originals."""

import json

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd

from project_paths import DELIVERY, FIGURES

BLUE='#174975'
RUST='#9D4724'
INK='#263544'
GRID='#D9E2EB'

PLOTS={
 'F02':('阶段','记录数','报告或留存记录数','stem'),
 'F06':('year_b',('raw_diff_pp','standardized_pp'),'晚到率差（百分点）','pair'),
 'F10':('delay','flights','累计到港比例（%）','ecdf'),
 'F11':('carrier','rate','承运人月晚到率（%）','box'),
 'F13':('arrivals','rate','晚到率（%）','funnel'),
 'F15':('airport',('p50','p90','p95'),'机场月晚到率（%）','pair'),
 'F16':('airport',('rank_total','rank_rate'),'排名（小为靠前）','pair'),
 'F23':('band','excess_pp','同机减异机（百分点）','forest'),
 'F26':('domain',('model_minus_volume_pp','aligned_minus_volume_pp'),'覆盖差（百分点）','pair'),
 'F27':('recall','precision','精确率','pr'),
 'F30':('daypart','mae','平均绝对误差（分钟）','error'),
 'F32':('domain','mean_pct','覆盖率（%）','forest'),
 'F33':('strategy','proxy_per_100_difference','对均匀分配的代理差／百投入','forest'),
 'F37':('strategy','regret','平均遗憾值（代理分钟）','stem'),
 'F38':('strategy','入选比例','月度第一占比（%）','stem'),
 'F39':('efficiency','proxy_per_100','代理吸收／百投入','stress'),
 'F41':('类别','记录数','键或记录数','stem'),
 'F42':('bts_common','t100_common','T-100 同键班次','agreement'),
 'G08':('band','flights','有效到港记录数','stem'),
 'G10':('label','flights','取消记录数','stem'),
 'G14':('domain','excess_pp','同机减异机（百分点）','forest'),
}
LABELS={'year_2025':'2025 固定','year_2026':'2026 跨年','2025':'2025 固定','2026':'2026 跨年',
        'airport':'机场留出','carrier':'承运人留出','airport_split':'机场留出','carrier_split':'承运人留出',
        'joint_2026':'联合留出','all':'全部','risk':'按风险','volume':'按量','uniform':'均匀分配',
        'common_keys':'共同键','one_to_one':'一对一','one_to_many':'一对多','duplicate_reporting_keys':'报告键重复',
        'marketing_only':'营销独有','reporting_only':'报告独有'}
LEGENDS={'F06':['原始','标准化'],'F15':['P50','P90','P95'],'F16':['按分钟','按晚到率'],'F26':['强度','分钟']}


def make_compact(record):
    fid=record['图号']
    if fid not in PLOTS or record['状态']=='数据不可得/尚未执行':
        return
    x,y,unit,kind=PLOTS[fid]
    d=pd.read_csv(DELIVERY/record['源数据'])
    if fid=='F23':
        d=d[d.domain=='全期']
    if d.empty:
        return
    row_chart=kind in {'pair','stem','forest'}
    height=max(2.42,.20*len(d)+.82) if row_chart else 2.45
    with plt.rc_context({'font.size':8.3,'axes.labelsize':8.8,'xtick.labelsize':8.1,'ytick.labelsize':8.1,
                         'legend.fontsize':8.1,'axes.unicode_minus':False,'axes.spines.top':False,
                         'axes.spines.right':False,'axes.edgecolor':'#A5B6C5'}):
        fig,ax=plt.subplots(figsize=(3.19,height),layout='constrained')
        ax.tick_params(length=2.8,pad=3,labelcolor=INK)
        ax.grid(axis='x' if row_chart else 'y',color=GRID,linewidth=.55); ax.set_axisbelow(True)
        if row_chart:
            i=np.arange(len(d)); ax.set_yticks(i,[LABELS.get(str(v),str(v)) for v in d[x]]); ax.invert_yaxis()
            ax.set_xlabel(unit); ax.xaxis.set_major_locator(mticker.MaxNLocator(4))
            if kind=='pair':
                ax.hlines(i,d[list(y)].min(axis=1),d[list(y)].max(axis=1),color='#ACBBC9',lw=1.1)
                for j,k in enumerate(y):
                    ax.scatter(d[k],i,color=[BLUE,RUST,'#346957'][j],marker=['o','D','^'][j],s=19,label=LEGENDS[fid][j],zorder=3)
                ax.legend(ncol=len(y),frameon=False,loc='lower center',bbox_to_anchor=(.5,1.01),handletextpad=.2,columnspacing=.8)
                if fid in {'F06','F26'}: ax.axvline(0,color='#8794A0',ls='--',lw=.8)
            elif kind=='forest':
                if fid=='F32':
                    lo,hi=d.ci_low_pct,d.ci_high_pct
                else:
                    bounds=d['paired_month_ci' if fid=='F33' else 'ci_pp'].map(json.loads)
                    lo,hi=bounds.str[0],bounds.str[1]
                ax.hlines(i,lo,hi,color=BLUE,lw=1.2); ax.scatter(d[y],i,s=21,color=BLUE,zorder=3)
                if fid=='F33': ax.axvline(0,color='#8794A0',ls='--',lw=.8)
            else:
                v=d[y]*(100 if fid=='F38' else 1)
                ax.hlines(i,0,v,color='#9FB6CA',lw=1.25); ax.scatter(v,i,s=22,color=BLUE,zorder=3); ax.set_xlim(left=0)
                if fid in {'F02','F41','G08','G10'}: ax.xaxis.set_major_formatter(mticker.EngFormatter(sep=''))
        elif kind=='ecdf':
            for j,(name,g) in enumerate(d.groupby('tier')):
                g=g.sort_values(x); ax.step(g[x],g[y].cumsum()/g[y].sum()*100,where='post',color=[BLUE,RUST][j%2],ls=['-','--'][j%2],label=name)
            ax.set(xlabel='到港延误（分钟）',ylabel=unit,xlim=(-60,240)); ax.axvline(15,color=RUST,ls=':',lw=.8)
            ax.legend(frameon=False,loc='lower right')
        elif kind=='box':
            groups=list(d.groupby(x,sort=True)); ax.boxplot([g[y] for _,g in groups],orientation='horizontal',tick_labels=[str(a) for a,_ in groups],
                patch_artist=True,boxprops={'facecolor':'#CFDBE7','edgecolor':BLUE},medianprops={'color':RUST},flierprops={'markersize':1.6,'alpha':.42})
            ax.set_xlabel(unit); fig.set_figheight(3.35)
        elif kind=='funnel':
            order=d.sort_values(x); ax.fill_between(order[x],order.lower,order.upper,color='#D5E4F0'); ax.scatter(d[x],d[y],s=7,color=BLUE,alpha=.72)
            ax.set(xscale='log',xlabel='有效到港数（对数轴）',ylabel=unit)
        elif kind=='pr':
            for j,(name,g) in enumerate(d.groupby('rule')):ax.plot(g[x],g[y],color=[BLUE,RUST,'#346957'][j%3],ls=['-','--',':'][j%3],lw=1.1,label=name)
            ax.axhline(d.prevalence.iloc[0],color='#7F8F9D',lw=.8,ls='--'); ax.legend(frameon=False,loc='lower left'); ax.set(xlabel='召回率',ylabel=unit,xlim=(0,1),ylim=(0,1.02))
        elif kind=='stress':
            for j,(name,g) in enumerate(d.groupby('strategy')):
                ax.plot(g[x]*100,g[y],color=[BLUE,RUST,'#346957'][j%3],ls=['-','--',':'][j%3],marker=['o','D','^'][j%3],ms=3.1,label=LABELS.get(name,name))
            ax.set(xlabel='假设效率（%）',ylabel=unit); ax.legend(frameon=False)
        elif kind=='agreement':
            b=max(d[x].max(),d[y].max()); ax.plot([0,b],[0,b],color='#8295A8',ls='--',lw=.8); ax.scatter(d[x],d[y],s=14,color=BLUE,alpha=.76)
            ax.set(xlabel='BTS 同键班次',ylabel=unit)
            for axis in (ax.xaxis,ax.yaxis):axis.set_major_formatter(mticker.EngFormatter(sep=''))
        elif kind=='error':
            for j,(name,g) in enumerate(d.groupby('size')):ax.scatter(g[x],g[y],s=18,marker=['o','D','^','s'][j%4],color=[BLUE,RUST,'#346957','#69487C'][j%4],label=name)
            ax.set(xlabel='本地计划时段',ylabel=unit); ax.legend(frameon=False,ncol=2)
        ax.margins(y=.10)
        folder=FIGURES/'compact';folder.mkdir(exist_ok=True)
        path=folder/f'{fid}.pdf'
        fig.savefig(path,pad_inches=.045)
        fig.savefig(path.with_suffix('.png'),dpi=300)
        plt.close(fig)
    record['单栏PDF']=path.relative_to(DELIVERY).as_posix()
    record['单栏PNG']=path.with_suffix('.png').relative_to(DELIVERY).as_posix()
