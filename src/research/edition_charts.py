"""Shared interactive specifications for the five flight research reports."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from .common import AUDIT, load
from .final_charts import DOM, EVENT, RULE, Plate, read

BLUE, RED, CYAN, PURPLE, GOLD, GRAY = C = ('#2668db','#d84f53','#007da8','#8056be','#a56500','#516986')
INK, GRID, PALE = '#192a42','#e1e8f3','#edf4ff'
SEQ = [[0,'#f0f6ff'],[.33,'#b4d5fe'],[.65,'#568af3'],[1,'#253ba0']]
HOT = [[0,'#fff6e2'],[.35,'#ffc772'],[.65,'#f18167'],[1,'#ac316a']]
DIV = [[0,BLUE],[.5,'#f7f8fc'],[1,RED]]
WEEK = list('一二三四五六日')
STATES = dict(zip(['arrivals','cancellations','diversions','arrival_missing','status_conflict','bad_status'],
                  ['有效到港','取消','备降','缺到港延误','状态冲突','状态异常']))
QUALITY = dict(zip(['tail_missing','bad_dep_clock','missing_ids','wrong_month','arrival_missing','status_conflict','bad_status'],
                   ['缺尾号','起飞时钟异常','缺机场编号','非分区月','缺到港延误','状态冲突','状态异常']))
MODELS = ('historic_minutes','ridge','gradient')


@dataclass(frozen=True)
class Chart(Plate):
    kinds: tuple[str, ...]
    data: list
    layout: dict
    text: str
    height: int


def axis(title='', **kw):
    return dict(title=dict(text=title,standoff=10),gridcolor=GRID,zerolinecolor='#9aabbe',
                automargin=True,tickfont=dict(size=15),**kw)


class Atlas(dict):
    def add(self, ident, title, kinds, sources, note, text, traces, *, x='', y='', height=350, **layout):
        if ident in self or not traces:
            raise ValueError(ident)
        base=dict(template='none',font=dict(family='Microsoft YaHei, SimHei, sans-serif',size=16,color=INK),
                  paper_bgcolor='white',plot_bgcolor='white',margin=dict(l=64,r=28,t=51,b=57),
                  xaxis=axis(x),yaxis=axis(y),colorway=list(C),hovermode='closest',
                  legend=dict(orientation='h',y=1.03,yanchor='bottom',x=0,font=dict(size=15)))
        for k,v in layout.items():
            base[k]={**base[k],**v} if k in base and isinstance(v,dict) else v
        if 'xaxis2' not in base:
            last=max((int(k[5:]) for k in base if k.startswith('yaxis') and k[5:].isdigit()),default=1)
            if last>1:base['xaxis']['anchor']=f'y{last}'
        self[ident]=Chart(ident,title,note,tuple(sources.split()),tuple(kinds.split('/')),traces,base,text,height)


def arr(a):
    if isinstance(a,(str,float,int)): return [a]
    return [None if pd.isna(v) else v.item() if isinstance(v,np.generic) else v for v in a]


def dot(x,y,name='',i=0,mode='markers',**kw):
    color=C[i%len(C)]
    return {**dict(type='scatter',x=arr(x),y=arr(y),name=name,mode=mode,marker=dict(size=8,color=color,
              symbol=['circle','diamond','square','triangle-up','cross','x'][i%6]),line=dict(color=color,width=2.4)),**kw}


def line(x,y,name='',i=0,**kw):
    return dot(x,y,name,i,'lines',**kw)


def heat(z,label,scale=SEQ,**kw):
    return {**dict(type='heatmap',x=arr(z.columns),y=arr(z.index),z=[arr(row) for row in z.to_numpy()],
                   colorscale=scale,xgap=2,ygap=2,colorbar=dict(title=dict(text=label,side='top'),thickness=13),
                   hovertemplate='%{y} / %{x}<br>'+label+' %{z:,.2f}<extra></extra>'),**kw}


def nd(a,z):
    return np.full(len(z),a) if np.isscalar(a) else a


def interval(z,labels,value,lo,hi,i=0,name='',vertical=False):
    err=dict(type='data',symmetric=False,array=arr((z[hi]-z[value]).clip(lower=0)),
             arrayminus=arr((z[value]-z[lo]).clip(lower=0)),width=4,thickness=1.8)
    return dot(labels,z[value],name,i,error_y=err) if vertical else dot(z[value],labels,name,i,error_x=err)


def pair(labels,left,right,keys):
    x,y=[],[]
    for label,l,r in zip(labels,left,right):
        x.extend([l,r,None]); y.extend([label,label,None])
    return [line(x,y,showlegend=False,hoverinfo='skip',line=dict(color='#9baed0',width=2.3)),
            dot(left,labels,keys[0]),dot(right,labels,keys[1],1)]


def series(z,group,x,y,labels=None,mode='lines+markers'):
    return [dot(d[x],d[y],str(labels.get(k,k) if labels else k),i,mode)
            for i,(k,d) in enumerate(z.groupby(group,sort=False))]


def flow(labels,links,**kw):
    src,dst,val=zip(*links)
    return [dict(type='sankey',node=dict(label=labels,color=[C[i%6] for i in range(len(labels))],pad=19,thickness=18,**kw),
                 link=dict(source=src,target=dst,value=val,color=['rgba(92,125,193,.29)']*len(links)),
                 valueformat=',.0f',textfont=dict(size=16,color=INK))]


def band(x,upper,lower,label,i=0):
    rgb=','.join(str(int(C[i%6][j:j+2],16)) for j in (1,3,5))
    return [line(x,lower,showlegend=False,hoverinfo='skip',line=dict(width=0)),
            line(x,upper,label,i,fill='tonexty',fillcolor=f'rgba({rgb},.22)')]


def tree(z,weights,parents=None,root=''):
    labels=list(z)
    return [dict(type='treemap',labels=labels,parents=['']*len(labels) if parents is None else parents,
                 values=arr(weights),textinfo='label+percent root',textfont=dict(size=16),
                 marker=dict(colors=[*C]*((len(labels)+5)//6),line=dict(color='white',width=2)),
                 pathbar=dict(visible=True),root=dict(color='#f4f7fd'))]


def multi(data,labels,*,nticks=4):
    n=len(labels); axes={}
    for i,title in enumerate(labels):
        suffix=str(i+1) if i else ''
        bottom=(n-i-1)/n; top=(n-i)/n
        axes['yaxis'+suffix]=axis(title,domain=[bottom+(0.02 if i<n-1 else 0),top-.045],nticks=nticks)
    for trace,index in data:trace['yaxis']='y'+(str(index+1) if index else '')
    return [t for t,_ in data],axes


@lru_cache(maxsize=1)
def months():
    m=read('month-metrics').copy()
    m['year']=m.month.str[:4].astype(int); m['mo']=m.month.str[-2:].astype(int)
    for name,k,d in [('arr15','late15','arrivals'),('canc','cancellations','records'),('dep15','dep_late15','dep_observed')]:
        m[name]=100*m[k]/m[d]
    assert m[list(STATES)].sum(axis=1).eq(m.records).all()
    return m


@lru_cache(maxsize=1)
def hours():
    q=read('weekday-hour.parquet').query('2024 <= year <= 2026').groupby(['weekday','hour'])[['late15','arrivals','dep_late15','dep_observed']].sum()
    r=(100*q.late15/q.arrivals).unstack(); d=(100*q.dep_late15/q.dep_observed).unstack()
    r.index=d.index=WEEK
    return r,d


def core_time(a):
    m=months(); s=m[list(STATES)].sum()
    a.add('P01','记录、证据与配置的研究路径','证据流程','month-metrics turn-effects model-month replay-pairs',
          '等宽连线只表示研究步骤，不表示样本规模或因果方向。',
          f'归档 {m.records.sum():,} 条报告记录后，先核对分母，再区分配对关联、留出排序和预算回放。各环节样本不能互作分母。',
          flow(['归档','分母与负担','配对与排序','等预算回放'],[(0,1,1),(1,2,1),(2,3,1)],x=[.02,.33,.63,.98],y=[.52]*4),height=150)
    t=m.assign(present=1).pivot(index='year',columns='mo',values='present').reindex(range(1987,2027))
    a.add('P02','报告承运人版月度覆盖','日历矩阵','month-metrics','蓝格已纳入，灰格未纳入；灰格不表示零航班。',
          f'{len(m)} 个可用月。1987 年从 10 月开始，1990 至 1999 年未纳入，2026 年截至 9 月。',
          [heat(t,'覆盖',showscale=False,hovertemplate='%{y} 年 %{x} 月：已收录<extra></extra>')],
          x='自然月',y='年份',plot_bgcolor=GRID,xaxis=dict(dtick=1),yaxis=dict(dtick=4,autorange='reversed'),height=397)
    a.add('P03','全体报告记录的互斥状态','桑基图','month-metrics','连线宽度为记录数；零状态不绘连线。',
          f'有效到港 {s.arrivals:,} 条，占全部 {100*s.arrivals/s.sum():.2f}%；取消 {s.cancellations:,} 条。两者使用不同分母。',
          flow(['全部报告',*STATES.values()],[(0,i+1,int(v)) for i,v in enumerate(s) if v>0]),height=260)
    z=m.query('year>=2000').groupby('year')[['records',*QUALITY]].sum()
    t=100*z[list(QUALITY)].div(z.records,axis=0); t.columns=list(QUALITY.values())
    a.add('P04','同机重建所需字段的可用性','审计热图','month-metrics','每格以该年报告行为分母。字段问题不互斥，不能横向求和。',
          f'2026 年已覆盖月份中缺尾号占 {t.iloc[-1,0]:.2f}%。可计算到港率不意味着可重建同机衔接。',
          [heat(t,'占报告行（%）',HOT)],y='年份',yaxis=dict(dtick=4,autorange='reversed'),xaxis=dict(tickangle=-22),height=386)
    t=m.query('year>=2000'); ds,axes=multi([(line(t.month,t.records/1e4,fill='tozeroy',fillcolor='#dbe9ff'),0),
                                          (line(t.month,t.arr15,i=1),1),(line(t.month,t.canc,i=2),2)],
                                         ['报告量（万）','ARR15（%）','取消率（%）'])
    a.add('P05','报告量、晚到与取消的同步时间轴','时间小多图/面积图','month-metrics',
          '2000 年至 2026 年 9 月；横轴相同，三条纵轴使用不同分母和单位。',
          '报告量反映体量，ARR15 反映完成航班条件风险，取消率反映未完成比重。不要用其中一条序列替代另外两条。',
          ds,showlegend=False,height=409,**axes)
    q=t.query('year>=2010').pivot(index='year',columns='mo',values='arr15')
    a.add('P06','逐年逐月的到港晚点纹理','日历矩阵','month-metrics','每格为该月有效到港 ARR15；空格未进入观测。',
          f'图示月度 ARR15 最低 {q.stack().min():.2f}%，最高 {q.stack().max():.2f}%。相同自然月优先比较。',
          [heat(q,'ARR15（%）',HOT)],x='自然月',y='年份',xaxis=dict(dtick=1),yaxis=dict(dtick=2,autorange='reversed'))
    t=read('stl-arrival'); x=t.date.str[:7]
    ds,axes=multi([(line(x,t.observed,'观测'),0),(line(x,t.trend,'趋势',1),0),
                   (dict(type='bar',x=arr(x),y=arr(t.seasonal),name='季节',marker=dict(color=CYAN)),1),
                   (dot(x,t.residual,'剩余',3),2)],['观测／趋势（%）','季节（百分点）','剩余（百分点）'])
    a.add('P07','近期月度到港率的季节分解','分解图/残差点图','stl-arrival','2021 至 2025 年，稳健 STL，12 个月周期。',
          f'季节分量跨度为 {t.seasonal.max()-t.seasonal.min():.2f} 个百分点。剩余分量不能单独归因于天气或运力冲击。',
          ds,height=416,**axes)
    r,d=hours(); ds,axes=multi([(heat(r,'到港（%）',HOT,coloraxis='coloraxis'),0),(heat(d,'起飞（%）',HOT,coloraxis='coloraxis'),1)],['到港','起飞'])
    a.add('P08','星期与时段的到港、起飞晚点','共享色标矩阵','weekday-hour.parquet','2024 年 1 月至 2026 年 9 月，按计划起飞当地小时；两个面板分母不同。',
          '到港与起飞的高值时段并不总是重合。面板差不能直接解释为单次航班恢复率。',
          ds,height=398,x='计划起飞当地小时',xaxis=dict(dtick=3),
          coloraxis=dict(cmin=0,cmax=45,colorscale=HOT,colorbar=dict(title='%',thickness=13)),**axes)
    t=read('calendar-effects').assign(label=lambda x:x.event.map(EVENT)+' '+x.offset.map(lambda v:f'{v:+d}'))
    a.add('P09','节日前后与同星期日期的配对差','森林图','calendar-effects calendar-pairs',
          '2010 至 2025 年；线为按年重采样 95% 区间，15 项同时检验另作 Holm 校正。',
          f'名义区间跨零 {int(((t.lo<=0)&(t.hi>=0)).sum())} 项。配对日期对齐星期，不控制逐年天气和航线调配的全部变化。',
          [interval(z,z.label,'effect_pp','lo','hi',i,EVENT[k]) for i,(k,z) in enumerate(t.groupby('event'))],
          x='到港晚点率差（百分点）',yaxis=dict(autorange='reversed'),height=448)
    t=read('F06'); ds=[]; axes={}; ann=[]
    for i,r in enumerate(t.itertuples()):
        j='' if not i else str(i+1); n=len(t); dom=[i/n+.015,(i+1)/n-.02]
        ds.append(dict(type='waterfall',x=['标准化','构成','原始'],y=[r.standardized_pp,r.mix_pp,0],
                       measure=['relative','relative','total'],xaxis='x'+j,increasing=dict(marker=dict(color=RED)),
                       decreasing=dict(marker=dict(color=BLUE)),totals=dict(marker=dict(color=PURPLE))))
        axes['xaxis'+j]=axis('',domain=dom); ann.append(dict(x=sum(dom)/2,y=1.06,xref='paper',yref='paper',text=f'{r.year_a} → {r.year_b}',showarrow=False))
    a.add('P10','同月窗口的年度差与构成分解','瀑布图','F06','构成差是原始差减标准化差，不是原因份额；2025 与 2026 只比较 1 至 9 月。',
          '瀑布终点保留原始率差，中间两步展示方向。构成与标准化差同向时会放大原始差，反向时会抵消。',ds,y='百分点',annotations=ann,showlegend=False,**axes)
    ds=[]; d=read('delay-frequency.parquet')
    for i,k in enumerate([2004,2019,2025]):
        z=d[d.year.eq(k)].sort_values('arrival_minutes').copy(); z['pct']=100*z.arrivals[::-1].cumsum()[::-1]/z.arrivals.sum()
        z=z[z.arrival_minutes.between(-30,420)]; ds.append(line(z.arrival_minutes,z.pct,str(k),i,line=dict(color=C[i],width=2.6,shape='hv')))
    a.add('P11','超过延误阈值的概率','生存阶梯图','delay-frequency.parquet','有效到港；纵轴对数，超过 420 分钟的航班仍计入相应尾部概率。',
          '15 分钟便于按规则计数，60 和 180 分钟更能区分尾部。低于图示概率并不意味着没有严重延误。',
          ds,x='到港延误阈值（分钟）',y='达到或超过阈值（%）',yaxis=dict(type='log'))
    t=read('delay-moments').query('2000<=year<=2025'); ds=band(t.year,t.p95,t.p50,'P50 至 P95')
    ds += [line(t.year,t.p90,'P90',2),line(t.year,t.p99,'P99',1),line(t.year,t.p999,'P99.9',3)]
    a.add('P12','到港延误中心与极端尾部的年度分位','分位带','delay-moments','完整自然年，各分位由该年有效正常到港延误分布计算。',
          f'2025 年第 99.9 百分位为 {t.p999.iloc[-1]:.0f} 分钟，第 95 百分位为 {t.p95.iloc[-1]:.0f} 分钟；只看中位数会漏掉这一差距。',ds,x='年份',y='到港延误（分钟）')
    d=read('G09'); t=read('G10'); ds=[]; ann=[]
    causes={'前序飞机晚到':BLUE,'承运人':RED,'天气':GOLD,'国家航空系统':GRAY,'航空系统':GRAY,'安保':PURPLE,'未列原因':CYAN}
    for z,k,v,domain,name in [(d,'cause','minutes',[0,.45],'原因分钟'),(t,'label','flights',[.55,1],'取消记录')]:
        ds.append(dict(type='pie',labels=arr(z[k]),values=arr(z[v]),hole=.55,sort=True,textinfo='percent',
                       marker=dict(colors=[causes[label] for label in z[k]],line=dict(color='white',width=2)),name=name,domain=dict(x=domain)))
        ann.append(dict(x=sum(domain)/2,y=.5,xref='paper',yref='paper',text=name,showarrow=False))
    a.add('P13','已填报的晚到原因与取消原因','双环构成图','G09 G10',
          '左环为已填报原因分钟，右环为取消记录；两环分母不同。',
          f'分钟填报最多的是{d.loc[d.minutes.idxmax(),"cause"]}。报表标签不能当作可通过单项干预消除的因果份额。',
          ds,height=342,annotations=ann,margin=dict(l=18,r=18,t=85,b=30))


def airport_burden():
    return read('airport-risk').sort_values('late_minutes',ascending=False)


def core_places(a):
    t=airport_burden(); q=t[t.arrivals.ge(10000)].copy(); top=t.head(10)
    lor=np.r_[0,t.late_minutes.iloc[::-1].cumsum()/t.late_minutes.sum()*100]; p=np.linspace(0,100,len(lor))
    a.add('P14','高负担机场与机场间集中度','洛伦兹曲线/棒棒糖','airport-risk',
          '2024 年 1 月至 2026 年 9 月；上图累计机场按负担从低到高，下图给出前十名的总分钟。',
          f'{top.airport.iloc[0]} 的累计晚到为 {top.late_minutes.iloc[0]/1e6:.2f} 百万分钟，前十机场占 {100*top.late_minutes.sum()/t.late_minutes.sum():.1f}%。',
          [line(p,p,'均分参考',5,line=dict(color=GRAY,dash='dot')),line(p,lor,'实际分布',0,fill='tonexty',fillcolor='#dce9ff'),
           dict(type='bar',x=arr(top.airport),y=arr(top.late_minutes/1e6),name='前十机场',marker=dict(color=BLUE),xaxis='x2',yaxis='y2',width=.12),
           dot(top.airport,top.late_minutes/1e6,showlegend=False,xaxis='x2',yaxis='y2')],height=453,
          xaxis=axis('累计机场（%）',domain=[0,1],anchor='y'),yaxis=axis('累计分钟（%）',domain=[.61,1]),
          xaxis2=axis('',anchor='y2'),yaxis2=axis('百万分钟',domain=[0,.38]))
    a.add('P15','机场规模、条件风险与尾部负担','气泡图','airport-risk',
          '每点一个机场，有效到港至少 1 万；面积为累计晚到分钟，颜色为 60 分钟晚到率。',
          '同样的到港规模不保证相同的 ARR15。气泡面积大而纵轴居中的机场可能是总量治理重点，却不一定是单位风险异常。',
          [dot(q.arrivals/1e4,q.arr15_pct,text=arr(q.airport),customdata=arr(q.late_minutes/1e6),
               marker=dict(size=arr(q.late_minutes),sizemode='area',sizeref=2*q.late_minutes.max()/47**2,sizemin=4,
                           color=arr(q.arr60_pct),colorscale=HOT,showscale=True,colorbar=dict(title='ARR60（%）',thickness=13),
                           opacity=.82,line=dict(color='white',width=1)),
               hovertemplate='%{text}<br>到港 %{x:.1f} 万<br>ARR15 %{y:.2f}%<br>负担 %{customdata:.2f} 百万分钟<extra></extra>')],
          x='有效到港（万，取对数刻度）',y='ARR15（%）',xaxis=dict(type='log'))
    q['unit']=q.minutes_per_report.rank(ascending=False,method='min'); q['total']=np.arange(1,len(q)+1)
    z=q.head(10)
    a.add('P16','总分钟与单位报告行分钟的排名变化','坡度图','airport-risk',
          '图示同一批总负担靠前机场；右端在有效到港至少一万的机场中排序。',
          '同一机场的两侧名次可能相距很远。配置资源时，先明确目标是压低总负担，还是找出按报告行计的异常。',
          [dot(['总负担','单位报告行'],[r.total,r.unit],r.airport,i,'lines+markers') for i,r in enumerate(z.itertuples())],
          y='名次',yaxis=dict(autorange='reversed'),height=389)
    z=t.head(14).dropna(subset=['lo','hi']).sort_values('diff_pp',ascending=False)
    g=z.assign(adjusted=np.where(z.p_by.lt(.05),'BY 调整后低于 0.05','其余'))
    a.add('P17','高负担机场的同期风险差','森林图','airport-risk',
          '各机场与其余机场同周对比；四周块重采样区间，BY 在全部可检验机场中调整。',
          f'这批机场中 BY 调整后低于 0.05 的有 {int(z.p_by.lt(.05).sum())} 个。效应方向和总负担排名并非同一件事。',
          [interval(w,w.airport,'diff_pp','lo','hi',i,k) for i,(k,w) in enumerate(g.groupby('adjusted'))],
          x='ARR15 差（百分点）',yaxis=dict(categoryorder='array',categoryarray=arr(z.airport),autorange='reversed'),height=420)
    z=read('carrier-standardized').sort_values('standardized_pct',ascending=False)
    ds=pair(z.code,z.observed_common_pct,z.standardized_pct,['共同子样本','标准化'])
    ds += [dot(z.observed_full_pct,z.code,'全样本',3),
           {**interval(z,z.code,'diff_pp','lo','hi',2,'同月配对差'),'xaxis':'x2'}]
    a.add('P18','共同机场月份上的承运人标准化','三点哑铃/区间图','carrier-standardized carrier-common-support',
          '2023 至 2025 年；左侧率为百分比，右侧变化为百分点，三个月块重采样。',
          f'共同样本到共同权重的调整最大为 {z.diff_pp.abs().max():.2f} 个百分点。对比全样本点与共同样本点可以区分筛选和加权。',ds,
          xaxis=axis('ARR15（%）',domain=[0,.51]),xaxis2=axis('差（百分点）',domain=[.64,1]),yaxis=dict(autorange='reversed'),height=361)
    f=read('F18').dropna(); f=f[f.o_lon.between(-126,-65)&f.d_lon.between(-126,-65)&f.o_lat.between(22,52)&f.d_lat.between(22,52)]
    n=read('U11').query('-126 < lon < -65 and 22 < lat < 52').dropna(subset=['lon','lat']); traces=[]
    for r in f.itertuples():
        traces.append(line([r.o_lon,r.d_lon],[r.o_lat,r.d_lat],f'{r.origin} → {r.destination}',showlegend=False,
                           text=[f'{r.origin} → {r.destination} · {r.flights:,} 班']*2,hovertemplate='%{text}<extra></extra>',
                           line=dict(color='rgba(38,104,219,.35)',width=.6+2*np.sqrt(r.flights/f.flights.max()))))
    traces.append(dot(n.lon,n.lat,'机场',1,text=arr(n.airport),customdata=arr(n.records),
                      marker=dict(color=RED,size=arr(n.records),sizemode='area',sizeref=2*n.records.max()/21**2,sizemin=3,
                                  line=dict(color='white',width=1)),hovertemplate='%{text}<br>报告量 %{customdata:,}<extra></extra>'))
    a.add('P19','美国本土主要航线与机场量级','空间网络图','F18 U11',
          '经纬度投影，不绘行政边界；线宽随班量平方根变化，点面积随机场报告量变化。',
          f'图中有 {len(f)} 条源表航线和 {len(n)} 个图幅内机场，不能据线条稀疏断定某地没有航班。',
          traces,x='经度',y='纬度',showlegend=False,height=357,plot_bgcolor='#f1f6ff')
    z=read('network-year').query('2000<=year<=2025').copy()
    vals=[('nodes','机场'),('edges','有向航线'),('density','网络密度'),('route_delay_gini','航线分钟基尼')]
    a.add('P20','网络规模、密度与负担集中度','指数基准图','network-year',
          '各项以 2000 年为 100；密度和基尼使用原始值相对基年变化，不是百分点。',
          f'有向航线数从 {int(z.edges.iloc[0]):,} 增至 {int(z.edges.iloc[-1]):,}。机场数量改变时，潜在连边数也改变，实际边数并不等于密度。',
          [dot(z.year,100*z[k]/z[k].iloc[0],s,i,'lines+markers',customdata=arr(z[k]),
               hovertemplate='%{x}<br>指数 %{y:.1f}<br>原值 %{customdata:,.3f}<extra>%{fullData.name}</extra>') for i,(k,s) in enumerate(vals)],
          x='自然年',y='指数（2000 年 = 100）')


def core_turn(a):
    a.add('P21','同机衔接与异机匹配的观测设计','分支流程','turn-week-strata.parquet turn-effects',
          '连线等宽，表示设计而非样本量；异机对照共享环境，不共享机尾。',
          '同机边要求同机场且计划间隔 20 至 240 分钟。异机匹配能削弱共同环境解释，但未消除换机、机场容量及调度恢复的影响。',
          flow(['先序到港','计划周转','同机后序','异机对照'],[(0,1,2),(1,2,1),(1,3,1)]),height=240)
    u=read('F17'); sort=lambda s:sorted(s,key=lambda k:0 if '<' in k else 1 if '15' in k else 2)
    t=100*u.pivot(index='inbound',columns='outbound',values='conditional').reindex(index=sort(u.inbound.unique()),columns=sort(u.outbound.unique()))
    t.index=t.columns=['低于 15','15 至 59','60 及以上']
    a.add('P22','先序到港与后序起飞的条件转移','标注转移矩阵','F17',
          '冻结同机边，按先序延误档行归一；每行合计 100%，未要求匹配异机。',
          f'先序已晚到至少 60 分钟时，后序仍延误至少 60 分钟的比重为 {t.iloc[2,2]:.1f}%。这是条件比例，不是反事实差。',
          [heat(t,'行内比例（%）',HOT,zmin=0,zmax=100,texttemplate='%{z:.1f}%',textfont=dict(size=17))],
          x='后序起飞延误（分钟）',y='先序到港延误（分钟）',yaxis=dict(autorange='reversed'))
    t=read('turn-effects'); z=t.query("design in ['all','gap']").copy(); z['grp']=z.stratum.replace({'All':'总体'})
    labels={'same':'同机差','other':'异机差','excess':'两差之差'}
    g=z[z.contrast.eq('excess')]
    a.add('P23','计划间隔与同机额外关联','分组森林图','turn-effects',
          '纳入有异机匹配的边；估计先序晚到与否的后序晚点率差，再做同机减异机。区间为四周块重采样。',
          '计划间隔改变时，额外关联量级明显变化。不同计划间隔有不同航班和运行环境，不能把分层差直接当作增加缓冲的处理效果。',
          [interval(p,p.grp,'effect_pp','lo','hi',i,labels[k]) for i,(k,p) in enumerate(z.groupby('contrast'))],
          x='后序起飞率差（百分点）',y='计划间隔（分钟）',yaxis=dict(autorange='reversed'))
    t=read('F22'); ds=[]; layouts={}; ann=[]; b=np.arange(0,151,10)
    for i,k in enumerate(('20–59','60–119','120–240')):
        g=t[t.slack.eq(k)]
        j='' if not i else str(i+1); dom=[i/3+.025,(i+1)/3-.035]
        h,*_=np.histogram2d(g.prior_delay,g.dep_delay,bins=[b,b],weights=g.edges)
        v=np.where(h.T>0,np.log10(np.maximum(1,h.T)),np.nan)
        ds.append(heat(pd.DataFrame(v,index=b[:-1]+5,columns=b[:-1]+5),'log₁₀ 边数',SEQ,xaxis='x'+j,coloraxis='coloraxis',
                       customdata=h.T.tolist(),hovertemplate='先序中心 %{x}<br>后序中心 %{y}<br>%{customdata:,} 条边<extra></extra>'))
        ds.append(line([0,150],[0,150],showlegend=False,hoverinfo='skip',xaxis='x'+j,line=dict(color=RED,dash='dot',width=1.2)))
        layouts['xaxis'+j]=axis('',domain=dom,dtick=50,range=[0,150]); ann.append(dict(x=sum(dom)/2,y=1.08,xref='paper',yref='paper',text=k+' 分钟',showarrow=False))
    a.add('P24','不同周转间隔的前后序延误联合分布','二维分箱密度','F22',
          '10 分钟格、0 至 150 分钟窗口、共享对数边数色标；红虚线为前后序延误相等。',
          '同一先序值在三个计划间隔层对应不同后序分布。色深是边数，不能把样本较多的一组误读为条件风险更大。',
          ds,y='后序起飞延误（分钟）',height=337,annotations=ann,coloraxis=dict(cmin=0,cmax=5,colorscale=SEQ,colorbar=dict(title='log₁₀ 边数',thickness=13)),**layouts)
    t=read('F24').groupby(['kind','chain_edges']).chains.sum().reset_index(); ds=[]
    for i,(k,z) in enumerate(t.groupby('kind')):
        z=z.sort_values('chain_edges'); p=100*z.chains[::-1].cumsum()[::-1]/z.chains.sum()
        ds.append(line(z.chain_edges,p,'连续晚到链' if k=='late_length' else '连续同机链',i,line=dict(color=C[i],width=2.6,shape='hv')))
    a.add('P25','飞机衔接链与连续晚到链的长度尾部','生存阶梯图','F24',
          '2024 年至 2026 年 9 月；超过 26 边仍计入分母，纵轴为对数。',
          '连续晚到链比所有同机链更快结束，但观测边界也可能截断链；不能把尾部缩短全部归因于运行恢复。',
          ds,x='连续连接长度（边）',y='不少于该长度（%）',xaxis=dict(range=[1,26]),yaxis=dict(type='log'))
    z=read('weather-matching').pivot(index='iata',columns='weather_band',values='edges').fillna(0)
    p=z.div(z.sum(axis=1),axis=0)*100; p=p.sort_values('unmatched',ascending=False)
    a.add('P26','机场天气匹配的三种观测状态','百分比堆积条','weather-matching',
          '起飞前不超过 90 分钟匹配；各机场独立归一，未匹配不是晴好。',
          f'图示机场未匹配占比从 {p.unmatched.min():.1f}% 到 {p.unmatched.max():.1f}%。比较天气层前应先看缺配的机场分布。',
          [dict(type='bar',orientation='h',x=arr(p[k]),y=arr(p.index),name=s,marker=dict(color=color))
           for k,s,color in [('adverse','不利',RED),('other-observed','其他已观测',BLUE),('unmatched','未匹配','#9caeca')]],
          x='占机场候选边（%）',height=420,barmode='stack',yaxis=dict(autorange='reversed'))
    z=read('turn-effects').query("design == 'weather product × conditions' and contrast == 'excess'").copy()
    z['label']=z.stratum.str.replace('ghcn_flagged','GHCN 有旗标',regex=False).str.replace('ghcn_unflagged','GHCN 无旗标',regex=False).str.replace('isd_flagged','ISD 有旗标',regex=False).str.replace('other-observed','其他',regex=False).str.replace('adverse','不利',regex=False)
    a.add('P27','天气来源和观测状态下的同机额外关联','森林图','turn-effects',
          '排除未匹配边；点为分层估计，线为四周块重采样 95% 区间。',
          f'已匹配各层估计从 {z.effect_pp.min():.2f} 到 {z.effect_pp.max():.2f} 个百分点；层间差不直接识别天气的因果作用。',
          [interval(z,z.label,'effect_pp','lo','hi')],x='同机差减异机差（百分点）',yaxis=dict(autorange='reversed'),height=332)


def core_models(a):
    a.add('P28','训练窗口、隔离月与时序留出','甘特图','model-month',
          '历史输入按滞后规则选取；实际数据发行日期未核验，不能称为现场可部署。',
          '训练标签止于 2024 年 10 月，2024 年 11 至 12 月作隔离；2025 年 1 月起按月评分，共 21 个目标月。',
          [dot([l,r],[name,name],name,i,'lines+markers',line=dict(color=C[i],width=14)) for i,(l,r,name) in enumerate([
             ('2021-01','2024-10','训练标签'),('2024-11','2024-12','隔离'),('2025-01','2026-09','回测发行')])],
          x='自然月',xaxis=dict(type='date'),showlegend=False,height=245)
    z=read('model-month').query("domain=='temporal' and fraction==.1"); t=z.pivot(index='rule',columns='month',values='coverage').loc[['volume',*MODELS]]
    t.index=t.index.map(RULE)
    a.add('P29','10% 固定名额下的逐月覆盖','热图','model-month',
          '各规则使用同月同候选和同名额。覆盖分母为有结局候选中的可观测晚起飞分钟。',
          '列内比较规则，行内观察月份变化。多月绝对覆盖同时变动时，应回到配对增量而不是直接比较跨月高低。',
          [heat(t,'分钟覆盖（%）',SEQ)],x='回测月',xaxis=dict(type='category',nticks=7),yaxis=dict(autorange='reversed'),height=305)
    t=read('model-effects'); z=t.query('fraction==.1').copy(); z['label']=z.domain.map(DOM)
    a.add('P30','时间与组留出的排序增量','分组森林图','model-effects',
          '21 个月、10% 名额；同月较按量规则，区间基于三个月移动块。组留出仍用目标组滞后历史。',
          '各域比较的是给定可用历史下的排序增量；不把机场或承运人留出解释为完全没有该组记录的新场景。',
          [interval(q,q.label,'delta_pp','lo_pp','hi_pp',i,RULE[k]) for i,(k,q) in enumerate(z.groupby('rule'))],
          x='对按量的覆盖增量（百分点）',yaxis=dict(autorange='reversed'),height=340)
    z=t.query("domain=='temporal'")
    a.add('P31','排序增量随有限名额的变化','点区间响应图','model-effects',
          '各名额均比较同名额按量规则；横向细微错位只为区分区间。',
          '增加名额可以增加绝对覆盖，但相对于按量规则的优势未必同步增大。用计划中的名额评价，避免选对照后挑最有利阈值。',
          [interval(g,g.fraction*100+(i-1)*.38,'delta_pp','lo_pp','hi_pp',i,RULE[k],True) for i,(k,g) in enumerate(z.groupby('rule'))],
          x='候选名额（%）',y='覆盖增量（百分点）',xaxis=dict(tickvals=[5,10,20]))
    z=read('model-pr').query("domain=='temporal'"); r=read('model-reliability').query("domain=='temporal'"); ds=[]
    for i,(k,g) in enumerate(z.groupby('rule')):
        g=g.sort_values('recall'); h=r[r.rule.eq(k)].sort_values('mean_score')
        ds.extend([line(g.recall,g.precision,RULE[k],i),dot(h.mean_score,h.observed_rate,RULE[k],i,'lines+markers',
                   xaxis='x2',yaxis='y2',showlegend=False,customdata=arr(h.n),hovertemplate='评分 %{x:.3f}<br>实际 %{y:.3f}<br>n=%{customdata}<extra></extra>')])
    p=read('model-classification').query("domain=='temporal'").prevalence.iloc[0]
    ds+=[line([0,1],[p,p],showlegend=False,line=dict(color=GRAY,dash='dot')),
         line([0,1],[0,1],showlegend=False,xaxis='x2',yaxis='y2',line=dict(color=GRAY,dash='dot'))]
    a.add('P32','高负担场景的排序与概率校准','精确率召回图/可靠性图','model-pr model-reliability model-classification',
          '时间留出。左虚线为阳性占比，右虚线为完美校准。正类阈值由训练域确定。',
          '精确率和召回率衡量谁排在前面，可靠性衡量概率大小能否直接使用。排序较好不能保证刻度也准。',ds,
          xaxis=axis('召回率',domain=[0,.43],range=[0,1]),yaxis=axis('精确率',range=[0,1]),
          xaxis2=axis('预测概率',domain=[.58,1],anchor='y2',range=[0,1]),yaxis2=axis('观测率',anchor='x2',range=[0,1]),height=357)
    z=read('model-regression').pivot(index='domain',columns='rule',values='mae').reindex(list(DOM)); z.index=z.index.map(DOM); z.columns=z.columns.map(RULE)
    a.add('P33','预测误差的分域对照','标注热图','model-regression',
          '只对发行且结局可观测的候选计算；域间分布不同。',
          '相同域内可比较不同规则的分钟误差；名额覆盖只在排序顶端计分，不能由平均绝对误差替代。',
          [heat(z,'MAE（分钟）',HOT,texttemplate='%{z:.0f}',textfont=dict(size=16))],yaxis=dict(autorange='reversed'),height=303)


def core_replay(a):
    t=read('replay-rebuilt').query('efficiency==.7'); z=t.groupby(['budget_per_100','strategy'],as_index=False).proxy_per_100.mean()
    a.add('P34','不同投入规模下的代理吸收效率','剂量响应图','replay-rebuilt',
          '2025 年至 2026 年 9 月，效率固定 0.70；三策略同月投入相同，月等权。',
          '在相同总投入下，可比较每百实际投入分钟的吸收代理。效率设定和播放分配都不是实地干预。',
          series(z,'strategy','budget_per_100','proxy_per_100',RULE),x='投入（分钟／百合格边）',y='代理分钟／百投入分钟')
    t=read('replay-effects'); ds=[]; ax={}; ann=[]
    for i,(k,g) in enumerate(t.groupby('contrast',sort=False)):
        j='' if not i else '2'; dom=[0,.43] if not i else [.55,.98]
        label='风险减均匀' if k.endswith('uniform') else '风险减按量'
        u=g.pivot(index='budget',columns='efficiency',values='effect')
        ds.append(heat(u,'代理差',HOT,xaxis='x'+j,coloraxis='coloraxis',
                       texttemplate='%{z:.2f}',textfont=dict(size=16)))
        ax['xaxis'+j]=axis('效率',domain=dom,tickvals=[0,.35,.7,1]); ann.append(dict(x=sum(dom)/2,y=1.08,xref='paper',yref='paper',text=label,showarrow=False))
    a.add('P35','效率和预算双维度的配对差','响应矩阵','replay-effects',
          '格内为配对月均差，单位分钟／百投入分钟。零效率是公式核验，不是现场处理组。',
          '效率与投入规模共同改变规则差。比较中等效率下的不同投入，比从最高效率的单格外推更稳妥。',ds,
          y='预算（分钟／百边）',yaxis=dict(tickmode='array',tickvals=arr(sorted(t.budget.unique()))),annotations=ann,
          coloraxis=dict(colorscale=HOT,colorbar=dict(title='代理差',thickness=13)),height=318,**ax)
    t=read('replay-pairs').query('budget_per_100==50 and efficiency==.7'); ds=[]
    for i,(k,n) in enumerate([('risk_vs_uniform','风险减均匀'),('risk_vs_volume','风险减按量'),
                               ('risk_regret','风险差额'),('uniform_regret','均匀差额'),('volume_regret','按量差额')]):
        ds.append(dot(t.month,t[k],n,i,mode='lines+markers',stackgroup=None))
    ds,ax=multi([(d,0 if i<2 else 1) for i,d in enumerate(ds)],['配对差','事后差额'])
    a.add('P36','逐月配对差与事后规则差额','时间小多图','replay-pairs',
          '50 分钟／百边、效率 0.70，纵轴单位为分钟／百投入分钟；事后基准为当月三策略最大值。',
          '固定配置不能预先知道当月最佳。事后差额仅描述可避免差距的上界，不是可直接执行的策略。',ds,height=391,**ax)
    t=read('replay-capacity-rebuilt').query('efficiency==.7').assign(share=lambda z:100*z.max_unit_blocks/(z.inserted/5))
    z=t.groupby(['strategy','cap_pct'],as_index=False)[['proxy_per_100','share']].mean(); ds=[]
    for i,(k,g) in enumerate(z.groupby('strategy')):
        ds.append(dot(g.share,g.proxy_per_100,RULE[k],i,'lines+markers',text=g.cap_pct.map(lambda v:f'{v:g}% 容量').tolist(),
                      hovertemplate='%{text}<br>集中 %{x:.2f}%<br>代理 %{y:.2f}<extra>%{fullData.name}</extra>'))
    a.add('P37','容量约束下的吸收与投入集中','权衡坐标图','replay-capacity-rebuilt',
          '效率 0.70；每点对逐月代理效率与最大单位份额取等权平均，同色线连接同一策略的两个容量设定。',
          '局部集中度与全局代理效率需要一起看。提高容量只改变可配置空间，不保证改善真实完成率。',ds,
          x='最大单位投入块份额（%）',y='代理分钟／百投入分钟')


def core_external(a):
    t=read('G13'); ds,ax=multi([(line(t.month,t.one_to_one_report_share,'一对一',0),0),
                    (line(t.month,t.marketing_only/1e4,'仅营销版',1,fill='tozeroy',fillcolor='#f8dddf'),1),
                    (line(t.month,t.reporting_only/1e4,'仅报告版',2),1)],['一对一（%）','独有（万条）'])
    a.add('P38','营销版与报告版的同键与独有记录','时间小多图/面积图','G13',
          '同月计划键，一对一占比以报告版为分母；独有记录独立展示。',
          f'一对一占比最低为 {t.one_to_one_report_share.min():.2f}%。高重合不能把营销版独有项加到报告版行上。',ds,height=395,**ax)
    t=read('F42'); ds=[]
    for i,(k1,k2,n) in enumerate([('bts_common','t100_common','共同键'),('bts_all','t100_all','各自全量')]):
        ds.append(dot(t[k1]/1e4,t[k2]/1e4,n,i,text=arr(t.month),hovertemplate='%{text}<br>报告版 %{x:.2f} 万<br>T-100 %{y:.2f} 万<extra>%{fullData.name}</extra>'))
    hi=max(t.bts_all.max(),t.t100_all.max())/1e4
    ds+=[line([0,hi],[0,hi],'同量参考',5,line=dict(color=GRAY,dash='dot'))]
    a.add('P39','T-100 与报告版的同键及全量执行量','一致性散点','F42',
          '2024 年至 2026 年 9 月；共同键时间、路线、承运人可比，不验证晚到率。',
          '同键后可检查量级和偏移，比较各自全量时两产品的覆盖范围仍不同。',ds,
          x='报告版（万次）',y='T-100（万次）',xaxis=dict(range=[0,hi*1.04]),yaxis=dict(range=[0,hi*1.04]))
    t=read('F44').query('year==2024').sort_values('boardings_rank')
    a.add('P40','FAA 登机量与 BTS 晚到分钟的机场排名','哑铃图','F44',
          '2024 年；显示全部可对照机场。登机人次不是航段或延误分钟分母。',
          '名次错位可以来自运量、航班结构或单位延误变化，不应把两份榜单直接作为同一优先级。',
          pair(t.airport,t.boardings_rank,t.minutes_rank,['登机量名次','晚到分钟名次']),x='名次（左侧更高）',yaxis=dict(autorange='reversed'),height=365)
    t=read('G11'); x='opsnet_occurrence_per_1000_operations'; y='bts_departure_late_rate'; med=t.groupby('airport')[[x,y]].median().reset_index()
    ds=[dot(t[x],t[y],'机场月份',0,text=arr(t.airport+' '+t.month),marker=dict(color='#91b5fa',size=6,opacity=.52)),
        dot(med[x],med[y],'机场中位',1,'markers+text',text=arr(med.airport),textposition='top center',textfont=dict(size=15))]
    a.add('P41','OPSNET 与 BTS 的机场月份和中位点','散点与分组中心','G11',
          '蓝点为同机场月份；取机场边际中位数形成红点。不同分母，不画等值线。',
          '两口径可对照走势，但数值不能相减。机场中位点有助于从月度波动中分辨长期位置。',ds,
          x='OPSNET 每千次运行的本场延误',y='BTS 起飞晚点率（%）')
    t=read('F21'); e=100*t.event_late/t.event_n; c=100*t.control_late/t.control_n
    ds,ax=multi([(dot(t.k,e,'事件',1,'lines+markers'),0),(dot(t.k,c,'对照',0,'lines+markers'),0),
                 (dict(type='bar',x=arr(t.k),y=arr(t.paired_hours),marker=dict(color=CYAN),showlegend=False),1)],['晚起飞（%）','配对小时'])
    a.add('P42','风暴锚点前后的匹配小时','事件研究图','F21 F45',
          '锚点前后均可能存在预趋势、重复暴露或同期空域影响。只做描述性对照。',
          f'共展示 {len(t)} 个相对小时。比较事件后差距之前，要先检查锚点前是否已存在分离。',ds,
          x='距事件锚点（小时）',xaxis=dict(dtick=4),height=390,
          shapes=[dict(type='line',xref='x',yref='paper',x0=0,x1=0,y0=0,y1=1,line=dict(color=GRAY,dash='dot',width=1))],**ax)
    t=read('china-airports-2025').sort_values('passenger_rank'); s=t.head(14); n=s.airport_name.str.replace('/','·')
    a.add('P43','中国主要机场旅客吞吐量同比','哑铃图','china-airports-2025',
          '2025 年前 14 名；2024 取同份工作表上年同期列。',
          f'{n.iloc[0]} 约 {s.passengers_2025.iloc[0]/1e6:.2f} 百万人次。吞吐量变化不说明航班延误率如何变。',
          pair(n,s.passengers_2024_as_reported/1e6,s.passengers_2025/1e6,['2024','2025']),x='旅客吞吐量（百万人次）',yaxis=dict(autorange='reversed'),height=425)
    q=t.query('movements_2025>0 and passengers_2025>0').copy(); q['cargo']=np.log10(1+q.cargo_tonnes_2025)
    known=q[q.cargo.notna()]; unknown=q[q.cargo.isna()]
    ds=[dot(known.movements_2025/1e4,known.passengers_2025/1e6,'货邮已报',text=arr(known.airport_name),customdata=arr(known.cargo_tonnes_2025),
           marker=dict(size=9,color=arr(known.cargo),colorscale=HOT,showscale=True,colorbar=dict(title='log₁₀(1+吨)',thickness=13)),
           hovertemplate='%{text}<br>起降 %{x:.2f} 万<br>旅客 %{y:.2f} 百万<br>货邮 %{customdata:,.0f} 吨<extra></extra>'),
        dot(unknown.movements_2025/1e4,unknown.passengers_2025/1e6,'货邮缺报',5,text=arr(unknown.airport_name))]
    a.add('P44','中国机场起降、旅客与货邮结构','三变量散点','china-airports-2025',
          '每点一个机场；起降与旅客采用对数轴，颜色表示变换后的货邮吨数。',
          '三种规模的排序并不等价。同等起降量的机场，客运和货运组成可以不同。',
          ds,x='起降（万架次）',y='旅客（百万人次）',xaxis=dict(type='log'),yaxis=dict(type='log'))
