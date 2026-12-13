"""Editorial chart encodings built from the frozen analytical tables."""

from collections import Counter
from dataclasses import replace
from math import acos, pi, sqrt
import re

import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator
from scipy.stats import gaussian_kde

from .edition_charts import Atlas, arr, band, dot, heat, hours, interval, line, months, read, DOM, RULE, WEEK

INK, RULELINE, PAPER = '#252925', '#dedbd2', '#f7f5ef'
INKS = ['#385a66', '#a16b55', '#646c79', '#827746', '#81748a', '#53635a']
RAMP = [[0,'#f5f1e8'],[.35,'#cbd4ce'],[.68,'#7f9b9b'],[1,'#335361']]
WARM = [[0,'#f8f3e8'],[.35,'#ded1b1'],[.7,'#b48970'],[1,'#744941']]
MONO = ['#242620','#5d6057','#85867a']
CHAPTER_EXTRA = {
    1: {'P02':['E02'], 'A02':['E01']},
    2: {'P04':['E04'], 'B05':['E07']},
    3: {'P05':['E10'], 'P08':['E11'], 'P11':['E05'], 'P15':['E09','E12'], 'P19':['E03'], 'P20':['E08']},
    4: {'P33':['E13'], 'P35':['E06']},
}
FINAL_EXTRA = {'P02':['E01','E02'],'P04':['E04','E07'],'P05':['E10'],'P08':['E11'],'P11':['E05'],
               'P15':['E09','E12'],'P19':['E03'],'P20':['E08'],'P33':['E13'],'P35':['E06']}
COMPACT = {'A01','A04','A06','B01','B07','P13','P15','P25','P27','P33','S05','M03','M07','E01','E05','E07','E08','E10','E12','E13'}


def trace(x,y,name='',i=0,mode='markers',**kw):
    return dot(x,y,name,i,mode,**{'marker':dict(color=INKS[i%6],size=8),
        'line':dict(color=INKS[i%6],width=2.1),**kw})


def shade(i, alpha=.22):
    return 'rgba('+','.join(str(int(INKS[i%6][j:j+2],16)) for j in (1,3,5))+f',{alpha})'


def join(x, y, steps=6):
    """PCHIP evaluated inside observed runs only, retaining the original knots."""
    x=np.asarray(x,float); y=np.asarray(y,float)
    if len(x)<2:return x,y
    xx=np.r_[np.concatenate([np.linspace(u,v,steps,endpoint=False) for u,v in zip(x,x[1:])]),x[-1]]
    return xx,PchipInterpolator(x,y,extrapolate=False)(xx)


def temporal(t, *, monthly=False):
    rawx=t.get('x',[]); rawy=t.get('y',[])
    if len(rawx)<5 or len(rawx)!=len(rawy):return [t]
    try:
        x=np.array([pd.Timestamp(v).timestamp() for v in rawx]) if monthly else np.array(rawx,float)
        y=np.array(rawy,float)
    except (ValueError,TypeError):return [t]
    if not np.isfinite(x).all() or np.any(np.diff(x)<=0):return [t]
    steps=np.diff(x); gap=43*86400 if monthly else 1.5*np.median(steps)
    xs=[];ys=[]; start=0
    for end in range(len(x)+1):
        if end==len(x) or not np.isfinite(y[end]) or end>0 and x[end]-x[end-1]>gap:
            if end>start:
                xx,yy=join(x[start:end],y[start:end]); xs.extend(xx.tolist()+[None]);ys.extend(yy.tolist()+[None])
            start=end+int(end<len(x) and not np.isfinite(y[end]))
    if not xs:return [t]
    if monthly:xs=[pd.Timestamp(v,unit='s').isoformat() if v is not None else None for v in xs]
    color=t.get('line',{}).get('color',INKS[0]); name=t.get('name','观测')
    markers={k:v for k,v in t.items() if k not in ('fill','fillcolor','line','hoverinfo')}
    markers.update(mode='markers',showlegend=False,marker=dict(color=color,size=4,opacity=.56),legendgroup=name)
    curve={k:v for k,v in t.items() if k not in ('text','customdata','hovertemplate','marker')}
    curve.update(x=xs,y=ys,mode='lines',hoverinfo='skip',legendgroup=name,meta={'displayOnly':True})
    return [curve,markers]


def diagram(a,k,title,nodes,edges,sources,note,interpretation):
    pos={name:(x,y) for name,x,y,detail in nodes}; annotations=[]; shapes=[]; width=1.65;height=.59
    for n,x,y,d in nodes:
        shapes.append(dict(type='rect',x0=x-width/2,x1=x+width/2,y0=y-height/2,y1=y+height/2,
                           line=dict(color=MONO[0],width=1.25),fillcolor='white'))
    for src,dst in edges:
        x,y=pos[src]; xx,yy=pos[dst]
        if abs(xx-x)>.1:
            u=(x+width/2,y); v=(xx-width/2,yy)
        else:
            s=np.sign(yy-y);u=(x,y+s*height/2);v=(xx,yy-s*height/2)
        annotations.append(dict(x=v[0],y=v[1],ax=u[0],ay=u[1],xref='x',yref='y',axref='x',ayref='y',
                                text='',showarrow=True,arrowhead=3,arrowsize=1,arrowwidth=1.3,arrowcolor=MONO[0]))
    for name,x,y,_ in nodes:annotations.append(dict(x=x,y=y,text=name,showarrow=False,font=dict(size=17,color=MONO[0]),captureevents=False))
    a.add(k,title,'流程图',sources,note,interpretation,
          [trace([x for _,x,_,_ in nodes],[y for _,_,y,_ in nodes],text=[n for n,_,_,_ in nodes],
           customdata=[d for _,_,_,d in nodes],marker=dict(size=39,color='rgba(0,0,0,0)'),
           hovertemplate='%{text}<br>%{customdata}<extra></extra>',meta={'rows':[[n,'节点','',d] for n,_,_,d in nodes]+[[s,t,'有向边',''] for s,t in edges]})],
          showlegend=False,shapes=shapes,annotations=annotations,xaxis=dict(visible=False,range=[-.05,8.48],fixedrange=True),
          yaxis=dict(visible=False,range=[-.5,2.52],fixedrange=True),height=223,margin=dict(l=5,r=5,t=9,b=10))


def mechanisms(a):
    diagram(a,'P01','从归档到配置的证据机制',[
        ('档案核验',.92,1.9,'核对归档、表头和月度行数'),('状态对账',3.08,1.9,'先闭合全量，再分有效到港'),
        ('负担定位',5.23,1.9,'全量与有效样本分别定义率'),('机尾与时刻',5.23,.86,'构造可连接航段，而非所有记录'),
        ('同机／异机',7.4,.86,'同场景配对估计额外关联'),('名额排序',7.4,1.9,'未来期同一候选和固定名额'),
        ('等预算回放',7.4,-.14,'代理效率与容量约束下的配置')],
        [('档案核验','状态对账'),('状态对账','负担定位'),('负担定位','名额排序'),('负担定位','机尾与时刻'),
         ('机尾与时刻','同机／异机'),('同机／异机','等预算回放')],
        'month-metrics turn-effects model-month replay-pairs','黑白线稿。箭头表示证据加工或适用顺序，不代表估计出的因果方向。',
        '全量状态、同机边、事前候选和可分配机会是四种不同对象。改变分母或预算时必须返回相应的观察层。')
    diagram(a,'P21','同机与异机对照的构造',[
        ('前序到港',.92,1.0,'保留可解析时刻和尾号'),('场景约束',3.08,1.0,'匹配机场、时段及计划衔接'),
        ('同机后序',5.23,1.75,'共享同一尾号'),('异机后序',5.23,.25,'共享场景而不共享该飞机'),
        ('率差之差',7.4,1.0,'在同一可配支持内比较两类差')],
        [('前序到港','场景约束'),('场景约束','同机后序'),('场景约束','异机后序'),('同机后序','率差之差'),('异机后序','率差之差')],
        'turn-week-strata.parquet turn-effects','空心方框是样本处理或对照节点；两支箭头不表示影响大小。',
        '异机支路保留可能共用的机场运行压力，却不沿用前序飞机。即便两支差值不同，也不能排除调度选择。')
    diagram(a,'E04','本地时钟到合格周转边',[
        ('当地 HHMM',.92,1.2,'源字段不是绝对时间'),('确定服务日',3.08,1.2,'处理跨午夜及 2400'),
        ('时区换算',5.23,1.2,'当地时区和夏令时'),('候选连接',7.4,1.2,'尾号一致、起讫连续'),
        ('拒绝入边',5.23,.12,'缺字段、冲突或间隔不合法')],
        [('当地 HHMM','确定服务日'),('确定服务日','时区换算'),('时区换算','候选连接'),('时区换算','拒绝入边')],
        'month-metrics turn-week-strata.parquet','不合法时钟不填为零。不合格记录仍可在其满足条件的月度分母中使用。',
        '把服务日判定放在时区换算之前，避免将跨午夜航班错接为负间隔；拒绝一条边不等于删除两个航段。')


def horizon(a):
    t=months().query('year>=2000').copy(); fields=['tail_missing','bad_dep_clock','missing_ids','arrival_missing']
    labels=['缺尾号','异常时钟','缺机场编号','缺到港延误']; ds=[]; annotations=[]
    dates=pd.to_datetime(t.month); x=dates.map(lambda d:d.timestamp()).to_numpy()
    for i,(field,key) in enumerate(zip(fields,labels)):
        raw=100*t[field]/t.records; center=float(raw.median()); offset=len(fields)-1-i
        xx,y=join(x,raw); date=[pd.Timestamp(v,unit='s').isoformat() for v in xx]
        step=max(.01,float(np.quantile(abs(raw-center),.96))/3)
        for sign,palette in [(1,WARM),(-1,RAMP)]:
            for k in range(3):
                height=np.clip((sign*(y-center)/step-k),0,1)*.83
                ds.append(trace(date[:-1],offset+height[:-1],mode='lines',name=key,
                    line=dict(width=0,shape='hv'),fill='tozeroy' if offset==0 else None,showlegend=False,hoverinfo='skip',meta={'displayOnly':True}))
                if offset:
                    ds.pop();ds.append(trace([date[0],date[-1]],[offset,offset],mode='lines',line=dict(width=0),hoverinfo='skip',showlegend=False,meta={'displayOnly':True}))
                ds[-1].update(fillcolor=palette[k+1][1]) if not offset else ds.append(trace(date[:-1],offset+height[:-1],mode='lines',line=dict(width=0),fill='tonexty',fillcolor=palette[k+1][1],showlegend=False,hoverinfo='skip',meta={'displayOnly':True}))
        ds.append(trace(t.month,np.full(len(t),offset+.35),key,i,customdata=arr(raw),marker=dict(size=6,color='rgba(0,0,0,0)'),
             hovertemplate=key+'<br>%{x}<br>%{customdata:.3f}%<extra></extra>',meta={'rows':[[key,m,'记录占比（%）',float(v)] for m,v in zip(t.month,raw)]}))
        annotations.append(dict(x=.01,xref='paper',y=offset+.62,text=f'{key} · 中位 {center:.3g}% / 每层 {step:.3g} 点',showarrow=False,xanchor='left',bgcolor='rgba(255,255,255,.92)',font=dict(size=15)))
    a.add('P04','同机重建字段缺失的地平线图','地平线图','month-metrics',
        '2000 年起的逐月记录率，以各字段中位数为零线，正偏米棕、负偏灰蓝；每行标明分层宽度，第三层封顶。',
        '线形界面压缩了极端值，突发异常在窄带中仍可对齐；不以跨行同一色深替代百分点比较。精确比率读取原始月度点。',ds,
        yaxis=dict(visible=False,range=[-.08,4]),x='报告月',xaxis=dict(type='date'),showlegend=False,annotations=annotations,height=316)


def mosaic(a):
    t=read('F17'); total=t.edges.sum(); ds=[]; x=0; shapes=[]; ann=[]
    order=['<15 分钟','15–59 分钟','≥60 分钟']
    for name in order:
        g=t.loc[t.inbound.eq('前序 '+name)].set_index('outbound').loc[['后序 '+n for n in order]]
        mass=g.edges.sum(); width=mass/total; y=0
        for i,r in enumerate(g.itertuples()):
            h=r.edges/mass; x1=x+width;y1=y+h
            shapes.append(dict(type='rect',x0=x,x1=x1,y0=y,y1=y1,line=dict(color='white',width=1.5),fillcolor=shade(i,.35+i*.10)))
            if h>(.24 if width<.075 else .072):
                ann.append(dict(x=x+width/2,y=y+h/2,text=f'{100*r.conditional:.1f}%',
                    textangle=-90 if width<.075 else 0,showarrow=False,font=dict(size=15)))
            cols=['前序 '+name,r.Index,int(r.edges),100*r.conditional]
            # Invisible polygons give the whole tile a hover target, including short strata.
            ds.append(trace([x,x1,x1,x,x],[y,y,y1,y1,y],r.Index,i,'lines',line=dict(width=0),
                fill='toself',fillcolor='rgba(0,0,0,0)',hoveron='fills',
                hovertemplate=f'{cols[0]}<br>{r.Index}<br>{int(r.edges):,} 条 · {100*r.conditional:.2f}%<extra></extra>',
                meta={'rows':[cols]}))
            y=y1
        ann.append(dict(x=x+width/2,y=-.11 if name==order[-1] else -.048,text=name,showarrow=False,font=dict(size=15)))
        x+=width
    for i,name in enumerate(order):
        ann.append(dict(x=.01+i*.26,y=1.083,xanchor='left',text=f'<span style="color:{INKS[i]}">■</span> 后序 {name}',showarrow=False,font=dict(size=15)))
    a.add('P22','前后序延误档的联合马赛克','马赛克图','F17',
          '列宽为前序档的边数份额，每列高度为后序条件分布。格面积对应联合份额；每列由下到上依次为后序不足 15、15–59、至少 60 分钟。',
          '比较列内高度可读条件比例，比较面积才是全体边的联合频数。调度不随机，格面积不能告诉我们人为改变间隔的影响。',ds,
          shapes=shapes,annotations=ann,showlegend=False,xaxis=dict(visible=False,range=[-.015,1.015]),yaxis=dict(visible=False,range=[-.17,1.16]),height=305)


def seasons(a):
    t=read('G13').sort_values('month').reset_index(drop=True)
    columns=['reporting_only','one_to_one','marketing_only']; labels=['报告版独有键','一对一记录','营销版独有键']; colors=[1,0,2]
    ds=[]; dots=[]
    periods=pd.PeriodIndex(t.month,freq='M').asi8
    has_values=np.isfinite(t[columns]).all(axis=1)
    run=(pd.Series(periods).diff().ne(1) | ~has_values | ~has_values.shift(fill_value=False)).cumsum()
    for run_no,(_,r) in enumerate(t.loc[has_values].groupby(run)):
        xs=r.month.apply(lambda x:pd.Timestamp(x).timestamp()); values=r[columns].to_numpy(float)/1e4
        x=join(xs,values[:,0])[0]; curves=[join(xs,v)[1] for v in values.T]
        lower=-np.sum(curves,axis=0)/2; exact=-values.sum(axis=1)/2
        dates=[pd.Timestamp(v,unit='s').isoformat() for v in x]
        for i,(v,c) in enumerate(zip(values.T,curves)):
            top=lower+c; name=labels[i]; color=colors[i]
            # Each layer closes on its own lower boundary; readout traces do not affect fill.
            if len(x)>1:
                ds.append(trace(dates+dates[::-1],np.r_[top,lower[::-1]],name,color,'lines',
                    line=dict(width=.45,color=INKS[color]),fill='toself',fillcolor=shade(color,.45),
                    showlegend=run_no==0,legendgroup=name,hoverinfo='skip',meta={'displayOnly':True}))
            dots.append(trace(r.month,exact+v/2,name,color,showlegend=False,legendgroup=name,
                marker=dict(color='rgba(0,0,0,0)' if len(x)>1 else INKS[color],size=12),
                customdata=arr(v),hovertemplate=name+'<br>%{x}: %{customdata:.3f} 万<extra></extra>',
                meta={'rows':[[name,m,'万',float(j)] for m,j in zip(r.month,v)]}))
            lower=top; exact=exact+v
    a.add('P38','计划键对账的中心河流', '河流图','G13',
          '厚度以万为单位：中央为一对一记录，外缘为两版分别独有的键，不同于报告行数。中心线为版式基准；月间为保形连接。',
          '比较增减看河层厚度。比较一对一率仍应以报告行数为分母；报告版独有键较薄时可在数据视图读取，不从像素宽度估算。',ds+dots,
          xaxis=dict(type='date'),x='来源月',y='相对中心（万）',yaxis=dict(zeroline=False),height=305)
    t=read('F21'); e=100*t.event_late/t.event_n;c=100*t.control_late/t.control_n; cap=int(np.ceil(max(e.max(),c.max())/10))*10
    a.add('P42','风暴锚点两侧：事件与配对时段','镜像蝴蝶图','F21 F45',
        '同一相对小时的两侧长度分别为事件与对照晚起飞率；左边用镜像排版，不表示负比例。悬停保留有效样本量。',
        '相同刻度允许直接比较两侧；锚点之前已经存在率差，不应把之后的差全部解释为风暴造成。',
        [dict(type='bar',orientation='h',x=arr(sign*v),y=arr(t.k),name=name,customdata=np.c_[v,t[f'{field}_n'],t.paired_hours].tolist(),marker=dict(color=INKS[i]),
         hovertemplate='%{y} 时<br>%{customdata[0]:.2f}% · n=%{customdata[1]:,}<br>配对小时 %{customdata[2]}<extra>'+name+'</extra>')
         for i,(v,sign,field,name) in enumerate([(e,-1,'event','事件'),(c,1,'control','对照')])],barmode='relative',height=437,
         xaxis=dict(range=[-cap,cap],tickvals=[-cap,-cap/2,0,cap/2,cap],ticktext=[str(cap),str(cap//2),'0',str(cap//2),str(cap)]),
         x='晚起飞率（%）',y='相对小时',yaxis=dict(dtick=2,autorange='reversed'))


def networks(a):
    g=read('F18').nlargest(22,'flights'); allnodes=sorted(set(g.origin)|set(g.destination)); count=len(allnodes)
    pos={n:i for i,n in enumerate(allnodes)}; ds=[]
    for r in g.itertuples():
        x,y=pos[r.origin],pos[r.destination]; tt=np.linspace(0,pi,38); rad=abs(y-x)/2
        ds.append(trace((x+y)/2+rad*np.cos(tt),np.sign(y-x)*rad*np.sin(tt),mode='lines',
            line=dict(color=shade(0 if y>x else 1,.53),width=.9+3*sqrt(r.flights/g.flights.max())),
            text=[f'{r.origin} → {r.destination} · {r.flights:,} 班']*len(tt),hovertemplate='%{text}<extra></extra>',
            meta={'rows':[[r.origin,r.destination,'航班数',int(r.flights)]]}))
    ds.append(trace(range(count),np.zeros(count),text=allnodes,mode='markers+text',textposition='middle center',
              marker=dict(color='white',size=30,line=dict(color=INK,width=1)),textfont=dict(size=15),hovertemplate='%{text}<extra></extra>',meta={'displayOnly':True}))
    # Alternate label elevations to preserve print-sized labels.
    ds[-1].update(y=[.28 if i%2 else -.28 for i in range(count)],textposition='top center',mode='markers+text',marker=dict(color=INK,size=4))
    a.add('E03','高频航线的方向弧图','弧图','F18',
          '22 条最大班量有向边；机场按字母排序，蓝灰弧从左到右，棕弧从右到左。跨度不是距离。',
          '同一机场的两侧可分开核对入边和出边；多条长弧共享端点时，值得返回地理图检查是否集中在少数跨区线路。',
          ds,xaxis=dict(visible=False,range=[-1,count]),yaxis=dict(visible=False),height=244,showlegend=False,margin=dict(l=12,r=12,t=22,b=14))
    g=read('F18').nlargest(16,'flights'); ds=[]; paths=[]; theta={n:2*pi*i/len(set(g.origin)|set(g.destination)) for i,n in enumerate(sorted(set(g.origin)|set(g.destination)))}
    pos={k:np.array([np.cos(v),np.sin(v)]) for k,v in theta.items()}; tt=np.linspace(0,1,36)[:,None]
    for r in g.itertuples():
        p,q=pos[r.origin],pos[r.destination]; temp=(1-tt)**3*p+3*(1-tt)**2*tt*p*.2+3*(1-tt)*tt**2*q*.2+tt**3*q
        w=.01+.021*sqrt(r.flights/g.flights.max()); perp=np.gradient(temp,axis=0); norm=np.c_[-perp[:,1],perp[:,0]]; norm/=np.linalg.norm(norm,axis=1)[:,None]
        poly=np.vstack([temp+w*norm,(temp-w*norm)[::-1]])
        ds.append(trace(poly[:,0],poly[:,1],mode='lines',fill='toself',fillcolor=shade(0,.27),line=dict(color=shade(0,.46),width=.7),
              text=[f'{r.origin} → {r.destination} · {r.flights:,} 班']*len(poly),hovertemplate='%{text}<extra></extra>',
              meta={'rows':[[r.origin,r.destination,'航班数',int(r.flights)]]}))
    for n,p in pos.items():
        paths.append(dict(x=p[0]*1.18,y=p[1]*1.14,text=n,showarrow=False,font=dict(size=16)))
    a.add('S09','机场环上的班量弦图','弦图','F18',
          '前 16 条有向边；同机场只占一个圆周位置，弦带按班量平方根缩放，方向悬停或查数据。',
          '相比按左右分列的流向图，机场环更便于定位共享枢纽。圆周位置不是经纬度，物理连通仍要回到地理图。',ds,
          xaxis=dict(visible=False,range=[-1.42,1.42]),yaxis=dict(visible=False,range=[-1.23,1.23],scaleanchor='x'),annotations=paths,
          showlegend=False,height=361,margin=dict(l=8,r=8,t=6,b=6))
    ox,dy,qty='origin_code','destination','flights'
    g=read('N22').melt(id_vars=ox,var_name=dy,value_name=qty).dropna(subset=[qty])
    g=g[g[qty]>0]; top=sorted(set(g[ox])|set(g[dy])); raw=g[qty].to_numpy()
    a.add('S06','主要机场对的班量气泡矩阵','气泡矩阵','N22',
        '横为终点，纵为起点；每格气泡面积表示班量，共用一套面积比例，空格不补零。',
        '横纵交换即可对照两向，不需要把相反方向的班量相加。高班量格是网络组织的描述，不是晚点风险大小。',
        [trace(g[dy],g[ox],customdata=arr(raw),marker=dict(sizemode='area',size=arr(raw),sizeref=2*max(raw)/44**2,color=INKS[0],opacity=.7,
          line=dict(width=.7,color='white')),hovertemplate='%{y} → %{x}<br>%{customdata:,} 班<extra></extra>')],
        x='终点',y='起点',xaxis=dict(type='category',categoryarray=top),yaxis=dict(type='category',categoryarray=top,autorange='reversed'),height=385,showlegend=False)


def archive(a):
    t=read('U02'); z=t.dropna(subset=['observed_zip_bytes']).copy();z['mib']=z.observed_zip_bytes/2**20
    ds=[]; n=100
    counts=z.groupby('product').size(); cut=round(n*counts['reporting']/counts.sum()); axes=[np.arange(i*10,i*10+10) for i in range(10)]
    labels={'reporting':'报告版','marketing':'营销版'}
    for i,(l,q) in enumerate([('reporting',np.arange(cut)),('marketing',np.arange(cut,100))]):
        m=int(counts[l]); ds.append(trace(q%10,q//10,f'{labels[l]} · {m} 份',i,marker=dict(symbol='square',color=INKS[i],size=16),
          customdata=[m]*len(q),hovertemplate=labels[l]+'：%{customdata} 份<extra></extra>',
          meta={'rows':[[labels[l],m,'取得 ZIP 份额（%）',100*m/counts.sum()]]}))
    a.add('A03','两类已取得 ZIP 的百格构成','华夫图','U02',
          '100 个等面积单元近似表示取得份额，四舍五入只用于绘图；图例保留包数。',
          '这一构成以取得的 ZIP 为分母，不与给定年代内的请求次数混用；报告版覆盖更早，格数不反映下载成功率。',
          ds,xaxis=dict(visible=False,range=[-1.2,10.2]),yaxis=dict(visible=False,range=[-.8,9.8],scaleanchor='x'),height=306)
    g=z[z['product'].eq('reporting')].dropna(subset=['csv_bytes']).copy();g['raw']=g.csv_bytes/2**20; ratio=g.raw/g.mib
    bins=np.arange(np.floor(ratio.min()),np.ceil(ratio.max())+.5,.5); centers=(bins[1:]+bins[:-1])/2; weights,_=np.histogram(ratio,bins=bins)
    a.add('E01','解压倍率的半倍分箱直方图','直方图','U02',
          '报告版双尺寸归档；每格宽 0.5 倍，倍率为 CSV 字节除以 ZIP 字节。柱高为归档数。',
          f'双尺寸可用的 {len(g)} 个归档中，倍率中位为 {ratio.median():.2f}，90 分位为 {ratio.quantile(.9):.2f}。用较高分位估暂存余量，比直接使用平均倍率稳妥。',
          [dict(type='bar',x=arr(centers),y=arr(weights),width=.47,marker=dict(color=INKS[0]),name='归档数')],x='解压倍率',y='归档数',height=240,showlegend=False)
    z=z.sort_values('month'); data=[]
    for i,(k,g) in enumerate(z.groupby('product',sort=False)):
        data.append(trace(g.month,[-i]*len(g),labels[k],i,marker=dict(symbol='line-ns-open',size=25,color=INKS[i],line=dict(width=1)),
           customdata=arr(g.mib),hovertemplate='%{x}<br>%{customdata:.2f} MiB<extra>'+labels[k]+'</extra>'))
    a.add('E02','两版归档取得时间条码','时间条码','U02',
          '每一道竖划是一个有实测包长的自然月；无划线表示不在当前双产品归档调查内。',
          '条码把长时段的覆盖中断和两产品的起始位置分开。版本相邻、日期接近，并不能证明记录可拼接。',
          data,x='来源月',xaxis=dict(type='date'),yaxis=dict(tickvals=[0,-1],ticktext=[data[0]['name'],data[1]['name']],range=[-1.6,.6]),height=212,showlegend=False)
    t=read('F42'); ds=[]
    for i,(x,y,label) in enumerate([('bts_common','t100_common','共同键'),('bts_all','t100_all','各自全量')]):
        avg=(t[x]+t[y])/2e4; diff=(t[y]-t[x])/1e4
        ds.append(trace(avg,diff,label,i,text=arr(t.month),marker=dict(color=INKS[i],size=8,opacity=.75),
           hovertemplate='%{text}<br>平均 %{x:.2f} 万次<br>差 %{y:.2f} 万次<extra>'+label+'</extra>'))
    a.add('P39','两源执行量的均值—差值一致性图','均值差值图','F42',
          '横轴为两源执行次数的均值，纵轴为 T-100 减报告版，均以万次计。零基准表示相同执行量；不将两套覆盖视作同一总体。',
          '相比两轴都画原始次数，差值位置直接标出偏移的方向及量级。共同键收窄差值后，仍应逐月查单侧键和执行字段。',ds,x='两源均值（万次）',y='T-100 减报告版（万次）')


def comparisons(a):
    t=read('model-regression'); ds=[]; caps=t.groupby('domain').mae.max(); rules=['historic_minutes','ridge','gradient']
    for i,k in enumerate(rules):
        q=t[t.rule.eq(k)]; pc=100*q.mae/q.domain.map(caps)
        ds.append(dict(type='bar',orientation='h',x=arr(pc),y=arr(q.domain.map(DOM)),name=RULE[k],customdata=q[['mae','rmse']].values.tolist(),
                      marker=dict(color=INKS[i]),hovertemplate='%{y}<br>MAE %{customdata[0]:,.1f}<br>RMSE %{customdata[1]:,.1f}<extra>'+RULE[k]+'</extra>'))
    a.add('P33','模型误差相对本域上限的子弹图','子弹图','model-regression',
          '每域最大 MAE 定为 100%，细竖线标出共同参考 100%；点读实际 MAE、RMSE，而非用跨域相对条长读绝对误差。',
          '同一域内三规则用共同分母比较；较短的条是较低 MAE。跨域绝对 MAE 仍须看分钟值。',ds,
          barmode='group',bargap=.33,shapes=[dict(type='line',x0=100,x1=100,y0=0,y1=1,yref='paper',line=dict(color=INK,width=1.5))],
          x='域内相对 MAE（%）',xaxis=dict(range=[0,112]),height=288)
    t=read('turn-effects'); z=t[t.design.astype(str).str.contains('weather')].copy()
    if len(z)==0: z=t[t.design.ne('all')].tail(18).copy()
    q=z[z.contrast.eq('excess')].reset_index(drop=True)
    products={'ghcn_flagged':'GHCN 带旗标','ghcn_unflagged':'GHCN 无旗标','isd_flagged':'ISD 带旗标'}
    states={'adverse':'不利','other-observed':'其他观测'}
    q[['product','state']]=q.stratum.str.split(' / ',expand=True)
    labels=[products.get(p,p)+'<br>'+states.get(k,k) for p,k in zip(q['product'],q.state)]
    angles=np.linspace(30,390,len(q),endpoint=False); values=q.effect_pp.to_numpy()
    a.add('P27','气象分组的额外关联极坐标点列','极坐标点列','turn-effects',
          '半径为同机减异机的率差百分点，每一轴为产品与天气状态的组合；菱形为不利，圆点为其他观测。组号、区间和样本量见配表或悬停。',
          '匹配资格可能随产品与质量层变化。宜在同一产品内比对条件差，不能把未匹配组当作晴天。',
          [dict(type='scatterpolar',theta=arr(angles),r=arr(values),mode='markers',text=labels,
                customdata=q[['lo','hi','edges']].values.tolist(),marker=dict(color=[INKS[i//2%6] for i in range(len(q))],size=13,symbol=['diamond' if k=='adverse' else 'circle' for k in q.state]),
                hovertemplate='%{text}<br>差 %{r:.2f} 点<br>95% 区间 %{customdata[0]:.2f} 至 %{customdata[1]:.2f}<br>边数 %{customdata[2]:,.0f}<extra></extra>')],
          polar=dict(radialaxis=dict(range=[min(0,q.lo.min()),q.hi.max()*1.08],tickvals=[0,10,20,30,40],tickangle=0,tickfont=dict(size=15)),angularaxis=dict(tickvals=arr(angles),ticktext=labels,tickfont=dict(size=15))),height=350,showlegend=False)
    t=read('model-month').query('fraction==.1').copy(); g=t.pivot_table(index=['domain','month'],columns='rule',values='coverage').reset_index().dropna(subset=['volume','gradient']);g['diff']=g.gradient-g.volume
    ds=[]; bounds=[]
    for i,(name,q) in enumerate(g.groupby('domain',sort=False)):
        v=q['diff'].to_numpy(); f=gaussian_kde(v); x=np.linspace(v.min()-.55,v.max()+.55,110); y=f(x); y=.65*y/y.max(); level=len(DOM)-1-i
        ds.append(trace(np.r_[x,x[::-1]],np.r_[level+y,np.full(len(x),level)],DOM[name],i,'lines',fill='toself',fillcolor=shade(i,.24),line=dict(color=INKS[i],width=1.25),hoverinfo='skip',meta={'displayOnly':True}))
        ds.append(trace(v,np.full(len(v),level-.07),DOM[name],i,text=arr(q.month),marker=dict(color=INKS[i],size=6,opacity=.55),showlegend=False,hovertemplate='%{text}<br>增量 %{x:.2f} 点<extra>'+DOM[name]+'</extra>'))
        bounds.append((level,DOM[name]))
    a.add('P30','留出域的配对月覆盖增量：半密度与观测带','山脊密度图','model-month',
          '同域同月 10% 名额，梯度提升减按量。平滑为月度差的核密度，域内最高密度统一高度；点为原月差，不是区间端点。',
          '每域的支持宽度比一条平均率能显示更多不利月份。用于显著性判断的是配对重采样区间，仍在数表保留。',ds,
          x='固定名额覆盖增量（百分点）',yaxis=dict(tickvals=[x for x,_ in bounds],ticktext=[t for _,t in bounds]),height=358,showlegend=False)
    t=read('model-month').query("domain=='temporal' and fraction==.1"); rules=list(t.rule.unique()); ds=[]
    for i,k in enumerate(rules):
        g=t[t.rule.eq(k)].sort_values('month'); v=g.coverage*(100 if g.coverage.max()<=1 else 1); mid=float(v.median()); level=len(rules)-1-i
        xx,yy=join([pd.Timestamp(m).timestamp() for m in g.month],v); rad=max(abs(v-mid).max(),1)
        dt=[pd.Timestamp(v,unit='s').isoformat() for v in xx]
        for mask, sign, color in [(yy>=mid,1,INKS[0]),(yy<mid,-1,INKS[1])]:
            ds.append(trace(dt,np.full(len(yy),level),mode='lines',showlegend=False,line=dict(width=0),hoverinfo='skip',meta={'displayOnly':True}))
            ds.append(trace(dt,level+np.where(mask,(yy-mid)/rad*.39,0),mode='lines',line=dict(width=.9,color=color),
               fill='tonexty',fillcolor=shade(0 if sign==1 else 1,.45),showlegend=False,hoverinfo='skip',meta={'displayOnly':True}))
        ds.append(trace(g.month,level+(v-mid)/rad*.39,RULE[k],i,marker=dict(color=INKS[i],size=4),customdata=arr(v),
           hovertemplate='%{x}<br>%{customdata:.2f}%<extra>'+RULE[k]+'</extra>',meta={'rows':[[RULE[k],m,'覆盖（%）',float(w)] for m,w in zip(g.month,v)]}))
    a.add('P29','同名额逐月覆盖的盈亏带','基线偏离带','model-month',
          '每行采用本规则月度中位数为基线，灰蓝在上、陶棕在下；高度按本规则最大绝对偏离归一。原值通过点读或数据表获取。',
          '规则间应比较同月原值或配对差，不用各自归一后的视觉高度替代。偏离带定位跨规则同步下探的月份。',ds,
          xaxis=dict(type='date'),x='留出月',yaxis=dict(tickvals=list(range(len(rules)))[::-1],ticktext=[RULE[k] for k in rules]),height=302,showlegend=False)


def added_forms(a):
    z=read('delay-frequency.parquet'); ds=[]
    qs=np.r_[np.linspace(.025,.975,39),.98,.99,.995,.999]
    def empirical(yr):
        y=z[z.year.eq(yr)].sort_values('arrival_minutes'); c=y.arrivals.cumsum()/y.arrivals.sum()
        return y.arrival_minutes.to_numpy()[np.searchsorted(c,qs)]
    x=empirical(2019);y=empirical(2025)
    a.add('E05','2019 与 2025 到港延误的分位对分位','分位对分位图','delay-frequency.parquet',
        '匹配两年经验分位；横轴 2019、纵轴 2025，单位分钟。对角参考为同一分位数相等。',
        f'两年延误分布的差可随分位变化。99.9 分位分别为 {x[-1]:.0f} 与 {y[-1]:.0f} 分钟，不能用中段的差代替极端。',
        [trace([min(x.min(),y.min()),max(x.max(),y.max())],[min(x.min(),y.min()),max(x.max(),y.max())],mode='lines',line=dict(dash='dot',width=1,color=INK)),
         trace(x,y,customdata=arr(qs*100),hovertemplate='第 %{customdata:.2f} 分位<br>2019 %{x} 分钟<br>2025 %{y} 分钟<extra></extra>')],
        x='2019（分钟）',y='2025（分钟）',height=271,showlegend=False)
    t=read('replay-pairs').query('budget_per_100==50 and efficiency==.7'); ds=[]; axes=['risk','uniform','volume']; raw=t[axes].to_numpy(); tot=raw.sum(axis=1)
    for i,k in enumerate(axes):
        g=t[raw.argmax(axis=1)==i]; vals=g[axes].to_numpy(); f=vals.sum(axis=1)
        ds.append(dict(type='scatterternary',mode='markers',a=arr(vals[:,0]/f),b=arr(vals[:,1]/f),c=arr(vals[:,2]/f),text=arr(g.month),
              name=['风险','均匀','按量'][i],marker=dict(color=INKS[i],size=8,opacity=.77),customdata=vals.tolist(),
              hovertemplate='%{text}<br>风险 %{customdata[0]:.2f}<br>均匀 %{customdata[1]:.2f}<br>按量 %{customdata[2]:.2f}<extra></extra>',
              meta={'rows':[[m,*v] for m,v in zip(g.month,vals)]}))
    a.add('E06','三规则月度代理构成的三元坐标','三元图','replay-pairs',
        '每点一个冻结月，固定预算 50、效率 0.70；将三规则正代理分数除以其和作为坐标。三规则互为替代，和不具运行含义。',
        '三元位置回答某月哪项规则相对占优，不回答当月总负担或三项策略可否一起实施。浏览器保留三规则原数值。',ds,
        ternary=dict(sum=1,aaxis=dict(title=dict(text='风险'),min=.21),baxis=dict(title=dict(text='均匀'),min=.21),
                     caxis=dict(title=dict(text='按量'),min=.21)),height=338,margin=dict(l=32,r=32,b=33,t=37))
    t=read('U06').copy(); t['segment']=t.month.str[:4]; t['paired_pct']=100*t.paired/t.edges
    f='paired_pct'; source='U06'; unit='异机匹配率（%）'
    t=t.dropna(subset=[f]); ds=[]; labs=[]
    for i,(k,g) in enumerate(t.groupby('segment',sort=True)):
        v=g[f].to_numpy(); order=np.argsort(v); bins=np.floor((v-v.min())/(max(v.max()-v.min(),.01)/26)).astype(int); used=Counter(); y=np.zeros(len(v))
        for j in order:
            index=used[bins[j]];used[bins[j]]+=1;y[j]=i+(.035*((index+1)//2)*(1 if index%2 else -1))
        ds.append(trace(v,y,str(k),i,text=arr(g.month),marker=dict(color=INKS[i],size=5,opacity=.77),hovertemplate='%{text} · %{x:.3f}<extra></extra>'))
        labs.append(str(k))
    a.add('E07','月度质量分布的蜂群对照','蜂群图',source,
        '每点一个月；横向保留原始数值，纵向错位仅用于缓解重叠。组内不是按行数加权。',
        '相比只报平均比率，蜂群可以暴露少数异常月份和密集区；异常月沿图号回查退样规则。',ds,
        x=unit,yaxis=dict(tickvals=list(range(len(labs))),ticktext=labs),height=249,showlegend=False)
    t=months().query('year>=2000'); cols=['arr15','arr60_pct','cancel_pct','tail_missing_pct','recovery_pct']; labels=['ARR15','ARR60','取消','缺尾号','恢复']; c=t[cols].corr(method='spearman').to_numpy(); ds=[]
    for i,row in enumerate(c):
        for j,v in enumerate(row):
            if i>=j:
                theta=np.linspace(0,2*pi,32); radi=.34*sqrt(abs(v)); ds.append(trace(j+radi*np.cos(theta),i+radi*np.sin(theta),mode='lines',
                    line=dict(color=INKS[0 if v>=0 else 1],width=1),fill='toself',fillcolor=shade(0 if v>=0 else 1,.31),
                    text=[f'{labels[i]} / {labels[j]} · ρ={v:.2f}']*len(theta),hovertemplate='%{text}<extra></extra>',meta={'rows':[[labels[i],labels[j],'Spearman ρ',float(v)]]}))
    a.add('E08','月度指标的秩相关圆阵','气泡矩阵','month-metrics',
        '使用 2000 年起的完整字段对；圆面积表示 Spearman 秩相关绝对值，棕为负、蓝灰为正。主对角为 1。',
        '缺尾号属于数据生成过程；与运营率相关不表示它造成晚点。圆阵提示哪些月度指标需要分别解释。',ds,
        xaxis=dict(tickvals=list(range(len(labels))),ticktext=labels,tickangle=-20,range=[-.55,4.55],showgrid=False),
        yaxis=dict(tickvals=list(range(len(labels))),ticktext=labels,range=[4.55,-.55],showgrid=False,scaleanchor='x'),height=305,showlegend=False)
    t=read('airport-risk').query('arrivals>=10000'); xx=np.log10(t.arrivals); yy=t.arr15_pct; f=gaussian_kde([xx,yy]); x=np.linspace(xx.min(),xx.max(),64);y=np.linspace(yy.min(),yy.max(),64);mx,my=np.meshgrid(x,y);zz=f(np.vstack([mx.ravel(),my.ravel()])).reshape(mx.shape)
    a.add('E09','机场规模与晚点率的二维核密度','二维核密度图','airport-risk',
        '对机场等权，横轴为 log10 到港数；二维高斯核估计，在样本包络内绘制，色阶为密度，不是按班量加权的风险率。',
        '密度脊指出样本最常见的规模—率组合，边缘机场仍可能承受较大延误分钟。精查个别机场回到点图。',
        [dict(type='contour',x=arr(x),y=arr(y),z=zz.tolist(),colorscale=RAMP,showscale=False,contours=dict(coloring='fill',showlines=True),
              line=dict(color='#6b8585',width=1),hoverinfo='skip',meta={'displayOnly':True}),
         trace(xx,yy,text=arr(t.airport),marker=dict(color=INKS[0],size=4,opacity=.42),hovertemplate='%{text}<br>ARR15 %{y:.2f}%<extra></extra>')],
         x='log10 有效到港数',y='ARR15（%）',height=305,showlegend=False)
    t=months(); t=t[t.year.isin([2004,2019,2025])]; ds=[]
    for i,(k,g) in enumerate(t.groupby('year')):
        x=g.mo.to_numpy()-1; y=g.arr15.to_numpy(); tt,v=join(np.r_[x,12],np.r_[y,y[0]])
        ds.append(dict(type='scatterpolar',theta=arr(tt*30),r=arr(v),mode='lines',name=str(k),line=dict(color=INKS[i],width=2.3),hoverinfo='skip',meta={'displayOnly':True}))
        ds.append(dict(type='scatterpolar',theta=arr(x*30),r=arr(y),mode='markers',name=str(k),text=[f'{int(m)} 月' for m in g.mo],marker=dict(color=INKS[i],size=6),
                 showlegend=False,hovertemplate='%{text} · %{r:.2f}%<extra>'+str(k)+'</extra>'))
    a.add('E10','三个完整年的环形季节轨迹','极坐标周期图','month-metrics',
        '角度是自然月，径向是 ARR15；每个点为月度观测。接回一月只表示月份周期，不是额外的下一年观测。',
        '同一方向上的半径便于比较三年同月表现；径向峰值的角度不同，表明晚点高点并不固定在同一月份。',ds,
        polar=dict(angularaxis=dict(tickvals=list(range(0,360,60)),ticktext=[f'{i} 月' for i in [1,3,5,7,9,11]],direction='clockwise',rotation=90),radialaxis=dict(range=[0,37],angle=28,tickvals=[10,20,30],ticktext=['10%','20%','30%'],tickangle=0)),height=285)
    r,_=hours(); t=read('weekday-hour.parquet').groupby('hour').agg({'arrivals':'sum','late15':'sum'}); vals=100*t.late15/t.arrivals
    a.add('E11','一天内计划时段的晚到玫瑰','极坐标扇形图','weekday-hour.parquet',
        '各扇角等宽，半径平方与到港晚点率成比例，使面积可比。局部小时按机场时钟；悬停查率及有效到港数。',
        '玫瑰图突出时钟两端的周期接续，但午夜低量小时可能变化较剧烈；需与有分母的格网表共同解读。',
        [dict(type='barpolar',theta=arr(t.index*15),r=arr(np.sqrt(vals)),width=[13]*len(t),marker=dict(color=[INKS[1] if v>=vals.median() else INKS[0] for v in vals],line=dict(color='white',width=1)),
              text=[f'{k:02} 时' for k in t.index],customdata=t.assign(rate=vals)[['rate','arrivals']].values.tolist(),hovertemplate='%{text}<br>%{customdata[0]:.2f}%<br>%{customdata[1]:,.0f} 次<extra></extra>')],
        polar=dict(angularaxis=dict(tickvals=list(range(0,360,45)),ticktext=[f'{i:02} 时' for i in range(0,24,3)],rotation=90,direction='clockwise'),radialaxis=dict(tickvals=np.sqrt([10,20,30,40]).tolist(),ticktext=['10%','20%','30%','40%'])),height=365,showlegend=False)
    t=read('airport-risk').query('arrivals>=10000').copy(); t['dom']=pd.qcut(t.arrivals,4,labels=['低','中低','中高','高']); ds=[]
    for i,(g,d) in enumerate(t.groupby('dom',observed=True)):
        v=d.arr15_pct; med=float(v.median());
        for j,p in enumerate([.0625,.125,.25]):
            lo,hi=v.quantile([p,1-p]); w=.19+j*.105
            ds.append(trace([lo,hi,hi,lo,lo],[i-w,i-w,i+w,i+w,i-w],str(g),i,'lines',line=dict(color=INKS[i],width=1),fill='toself',fillcolor=shade(i,.16+j*.07),
              hovertemplate=f'{g}班量档 · {100*p:g}–{100*(1-p):g} 分位<br>{lo:.2f}% 至 {hi:.2f}%<extra></extra>',meta={'rows':[[str(g),float(lo),float(hi),f'{100*p:g}–{100*(1-p):g} 分位']]}))
        ds.append(trace([med],[i],str(g),i,marker=dict(color=INK,size=7,symbol='line-ns-open',line=dict(width=2))))
    a.add('E12','机场班量四分组的字母值箱','字母值箱','airport-risk',
        '有效到港至少一万的机场按班量四等分。内至外为 25–75、12.5–87.5、6.25–93.75 分位，点为中位；机场等权。',
        '层叠区间能比较分布的肩部和较远尾部；该图不代表置信区间，较宽也不证明组均值有显著差异。',ds,
        x='机场 ARR15（%）',yaxis=dict(tickvals=list(range(4)),ticktext=['低','中低','中高','高']),height=247,showlegend=False)
    t=read('model-regression'); ds=[]
    for i,(k,g) in enumerate(t.groupby('rule',sort=False)):
        ratio=g.rmse/g.mae
        ds.append(trace(ratio,g.domain.map(DOM),RULE[k],i,marker=dict(color=INKS[i],size=10,symbol=['circle','diamond','square'][i]),
             customdata=g[['mae','rmse']].values.tolist(),hovertemplate='%{y}<br>RMSE/MAE %{x:.2f}<br>MAE %{customdata[0]:.1f}<extra>'+RULE[k]+'</extra>'))
    a.add('E13','不同留出域的误差尾部点列','克利夫兰点图','model-regression',
        '四个留出域各一行，以共同数轴比较三规则的 RMSE/MAE。比值没有分钟单位；保留实际 MAE、RMSE。',
        '在实际 MAE 相近时，比值较高提示部分预测出现更大的误差；不能依比值单独决定哪种模型用于定量预算。',ds,
        x='RMSE／MAE',height=259)


def residual_replacements(a):
    t=read('china-airports-2025').nsmallest(12,'passenger_rank').copy(); new=t.passengers_2025/1e6; old=t.passengers_2024_as_reported/1e6; y=np.arange(len(t)); names=t.airport_name.str.replace('/', '·')
    diff=new-old; ds=[]; bounds=max(abs(diff).max(),1); k=np.array(np.sign(diff),int)
    for i,sgn in enumerate([-1,0,1]):
        sel=k==sgn
        if sel.any():ds.append(dict(type='bar',orientation='h',x=arr((new-old)[sel]),y=arr(y[sel]),name=['减少','持平','增加'][i],
           customdata=np.c_[old[sel],new[sel]].tolist(),text=arr(names[sel]),marker=dict(color=INKS[[1,2,0][i]]),
           hovertemplate='%{text}<br>增量 %{x:.2f} 百万<br>2024 %{customdata[0]:.2f}<br>2025 %{customdata[1]:.2f}<extra></extra>'))
    a.add('P43','中国头部机场旅客吞吐量的同比净增减','发散差值条','china-airports-2025',
        '按 2025 年排名取前十二，长度为 2025 减表列上年，左右使用同一零点；两年绝对值保留在数据。',
        '机场排名与增量排名不是同一个概念。绝对增量受机场基数影响，比较增长强度还需以各自上年为分母。',ds,
        x='净增减（百万人次）',xaxis=dict(range=[min(0,float(diff.min()))-bounds*.055,max(0,float(diff.max()))+bounds*.10],zeroline=True,zerolinecolor=INK,zerolinewidth=1),yaxis=dict(tickvals=arr(y),ticktext=arr(names),autorange='reversed'),height=373)
    t=read('calendar-pairs').query("event=='Thanksgiving'"); groups=t.groupby('offset').arrivals_diff_pp
    ds=[]
    for i,(day,v) in enumerate(groups):
        q=np.quantile(v,[0,.25,.5,.75,1]); ds.append(dict(type='candlestick',x=[int(day)],open=[q[1]],high=[q[4]],low=[q[0]],close=[q[3]],
             name=str(day),increasing=dict(line=dict(color=INKS[0],width=1.6),fillcolor=shade(0,.27)),decreasing=dict(line=dict(color=INKS[1])),
             showlegend=False,meta={'rows':[[f'{day} 天',float(q[0]),float(q[-1]),f'Q1={q[1]:.2f} · Q3={q[3]:.2f}']]}))
        ds.append(trace([int(day)],[q[2]],marker=dict(color=INK,size=7),name='中位数',showlegend=False))
    # The geometry is a quartile box with range whiskers, so it remains in the box family.
    a.add('S05','感恩节周边年度差值的箱体','箱线图','calendar-pairs',
        '每格一个相对天；中位点和中间 50% 箱体，须为年度最小最大，而非 1.5 IQR 或置信区间。',
        '箱体与原总体区间的统计含义不同：用于看跨年度的离散，不是对单一年份做推断。',ds,
        x='距节日（天）',y='晚到率差（百分点）',xaxis=dict(dtick=1,rangeslider=dict(visible=False)),height=279,showlegend=False)
    t=read('G11'); ds=[]; labels={'DFW':'top center','LAX':'bottom right','MIA':'top right'}
    for i,(key,g) in enumerate(t.groupby('airport')):
        xx=g.opsnet_occurrence_per_1000_operations.to_numpy(); yy=g.bts_departure_late_rate.to_numpy()
        m=np.array([xx.mean(),yy.mean()]); s,V=np.linalg.eigh(np.cov(xx,yy)); theta=np.linspace(0,2*pi,64); curves=(V@np.diag(np.sqrt(np.maximum(s,0)))@np.array([np.cos(theta),np.sin(theta)])).T+m
        ds.append(trace(curves[:,0],curves[:,1],key,i,'lines',line=dict(color=INKS[i%6],width=1.5),fill='toself',fillcolor=shade(i,.075),hoverinfo='skip',meta={'displayOnly':True}))
        ds.append(trace([m[0]],[m[1]],key,i,text=[key],mode='markers+text' if key in labels else 'markers',textposition=labels.get(key,'top center'),showlegend=False,marker=dict(color=INKS[i%6],size=6),meta={'rows':[[key,round(float(x),4),round(float(y),4),str(dt)] for x,y,dt in zip(xx,yy,g.month)]}))
    a.add('P41','机场月度两口径的协方差椭圆','协方差椭圆','G11',
        '椭圆按各机场经验协方差画出一标准差尺度，中心为均值；标出三个对照位置：DFW、LAX 和 MIA；椭圆不是均值置信域。',
        '椭圆方向说明两口径同一机场的月度变动关系。单位不同，不能用几何斜率直接换算运行延误率。',ds,
        x='OPSNET 每千次运行的本场延误',y='BTS 起飞晚点率（%）',height=354,showlegend=False)


def editorialize(original):
    changes=Atlas()
    for f in (mechanisms,horizon,mosaic,seasons,networks,archive,comparisons,added_forms,residual_replacements):f(changes)
    a={**original,**changes}
    for key in ('P05','P07','P20','P36'):
        p=a[key]; ds=[]
        for t in p.data:
            smooth=(t.get('type')=='scatter' and 'lines' in t.get('mode','') and t.get('line',{}).get('shape','linear')=='linear'
                    and not t.get('fill') and not t.get('error_y') and key not in {'P11','S03','P12','B04'})
            ds.extend(temporal(t,monthly=key in {'P05','P07','P36'}) if smooth else [t])
        if ds!=p.data:a[key]=replace(p,data=ds,note=p.note+' 贯穿原始观测点的曲线采用保形分段插值；空缺不跨接。')
    return a
