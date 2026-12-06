"""Distribution-first replacements: paired observations, occupancy tiling and area packing."""

from itertools import combinations
import numpy as np

from .edition_charts import arr, axis, months, read
from .editorial_charts import trace
from .final_charts import EVENT
from .review_colors import BLUE, INK, RUST


def holiday(a):
    pairs=read('calendar-pairs'); estimates=read('calendar-effects'); ds=[]; annotations=[]; ticks=[]; ticktext=[]
    for i,(event,label) in enumerate(EVENT.items()):
        ybase=16-6*i
        current=pairs[pairs.event.eq(event)]; summary=estimates[estimates.event.eq(event)]
        for d in summary.sort_values('offset').itertuples():
            v=ybase-(d.offset+2); ticks.append(v); ticktext.append(f'{d.offset:+d}' if d.offset else '当天')
            g=current[current.offset.eq(d.offset)].sort_values('year'); pos=v+.18+np.linspace(.02,.18,len(g))
            ds.append(trace(g.arrivals_diff_pp,pos,name='年度配对',marker=dict(color='#748299',size=5.8,opacity=.56),
                            showlegend=False,text=[str(y)+' 年 · '+label for y in g.year],
                            customdata=arr(g.observations),hovertemplate='%{text}<br>年度差 %{x:+.2f} 点<br>%{customdata:,.0f} 个到港<extra></extra>',
                            meta={'rows':[[label,f'{y} 年 · {d.offset:+d} 日','年度差（点）',float(x)] for x,y in zip(g.arrivals_diff_pp,g.year)]}))
            mark=RUST if d.p_holm<.05 else BLUE
            ds.append(trace([d.effect_pp],[v-.11],name=label,marker=dict(color=mark,size=8,symbol='diamond' if d.p_holm<.05 else 'circle'),
                error_x=dict(type='data',array=[d.hi-d.effect_pp],arrayminus=[d.effect_pp-d.lo],symmetric=False,color=mark,width=2.8,thickness=1.35),
                showlegend=False,text=[label],customdata=[[d.lo,d.hi,d.p_holm]],
                hovertemplate='%{text}<br>合计差 %{x:+.2f} 点<br>区间 [%{customdata[0]:.2f}, %{customdata[1]:.2f}]<br>Holm p=%{customdata[2]:.4f}<extra></extra>',
                meta={'rows':[[label,f'汇总 · {d.offset:+d} 日','差与区间（点）',f'{d.effect_pp:.2f} [{d.lo:.2f}, {d.hi:.2f}]']]}))
        annotations.append(dict(x=0,xref='paper',xanchor='left',y=ybase+.70,text=f'<b>{label}</b>',font=dict(size=15),showarrow=False))
    a.add('P09','节日配对：逐年差与合计估计','分层点带与估计条','calendar-pairs calendar-effects',
        '浅点为各年的配对差；实点和横臂为合计差及 95% 区间，菱形通过 15 项 Holm 校正（p＜0.05）。',
        '同一相对日可同时观察逐年离散程度和合计差。不因少数年份偏离就把全年平均差解释为节日的直接作用。',ds,
        x='相对同星期日期的差（百分点）',xaxis=dict(zeroline=True,zerolinecolor=INK,zerolinewidth=1.15),
        yaxis=dict(tickmode='array',tickvals=ticks,ticktext=ticktext,range=[-.60,17.22],showgrid=False,zeroline=False),
        annotations=annotations,height=459,showlegend=False,margin=dict(l=50,r=17,t=12,b=51))


def hex_pairs(a):
    opts=[('tail_missing','缺尾号'),('bad_dep_clock','时钟异常'),('arrival_missing','到港缺值'),('status_conflict','状态冲突')]
    m=months().query('year>=2000').copy(); values=m[[k for k,_ in opts]].div(m.records,axis=0).mul(100)
    percent=(values.rank(method='average')-.5)*100/len(m)
    s=11.; v=s*(3**.5)/2
    centers=np.array([(k*s+(j%2)*s/2,j*v) for j in range(12) for k in range(10)])
    ds=[]; layout={'margin':dict(l=40,r=20,t=46,b=42),'showlegend':False,'annotations':[]}
    for i,((x,xl),(y,yl)) in enumerate(combinations(opts,2)):
        ix=str(i+1) if i else ''; st=(i%3)*.338; hi=1-(i//3)*.57
        layout['xaxis'+ix]=axis('',domain=[st,st+.275],anchor='y'+ix,range=[-7,107],showgrid=False,zeroline=False,tickvals=[0,50,100])
        layout['yaxis'+ix]=axis('',domain=[hi-.41,hi],anchor='x'+ix,range=[-7,107],showgrid=False,zeroline=False,tickvals=[0,50,100])
        layout['annotations'].append(dict(x=st,y=hi,xref='paper',yref='paper',xanchor='left',yshift=9,yanchor='bottom',
          showarrow=False,font=dict(size=15),text=f'<b>{"abcdef"[i]}</b>　{yl} / {xl}'))
        uv=percent[[x,y]].to_numpy(); closest=((uv[:,None]-centers[None,:,:])**2).sum(axis=2).argmin(axis=1)
        loc,n=np.unique(closest,return_counts=True); point=centers[loc]
        ds.append(trace(point[:,0],point[:,1],name=f'{yl} / {xl}',xaxis='x'+ix,yaxis='y'+ix,customdata=arr(n),
            marker=dict(symbol='hexagon',size=13,color=arr(np.log2(n+1)),cmin=1,cmax=np.log2(len(m)+1),
                        colorscale=[[0,'#e7eaf0'],[.54,'#7292ac'],[1,BLUE]],line=dict(color='white',width=.55)),
            hovertemplate='%{customdata} 个报告月<extra>占用分箱</extra>',meta={'displayOnly':True}))
        ds.append(trace(uv[:,0],uv[:,1],name=f'{yl} / {xl}',xaxis='x'+ix,yaxis='y'+ix,
            marker=dict(color=INK,size=3.0,opacity=.38),text=arr(m.month),customdata=values[[x,y]].to_numpy().tolist(),
            hovertemplate='%{text}<br>'+xl+' %{customdata[0]:.5f}%<br>'+yl+' %{customdata[1]:.5f}%<extra></extra>',
            meta={'rows':[[f'{xl} / {yl}',month,f'{vx:.5f}%',f'{vy:.5f}%'] for month,(vx,vy) in zip(m.month,values[[x,y]].to_numpy())]}))
    a.add('B01','四项质量指标的成对月份密度','六边形分箱散点矩阵','month-metrics',
        '点为报告月，两轴为各指标异常占比的百分位秩（并列取平均秩）；深色分箱内月份较多。各格标题按“纵轴／横轴”写。',
        '先找高秩同时出现的位置，也能识别成串的零值和报送异常集中在哪些月份。单月并排不表示同一航段同时缺字段。',ds,
        height=388,**layout)


def circle_packing(a):
    t=read('china-airports-2025'); g=t.nlargest(7,'passengers_2025'); total=t.passengers_2025.sum()
    v=g.passengers_2025.to_numpy()/total; remainder=1-v.sum(); r=np.sqrt(v); big=remainder**.5
    theta=np.linspace(0,2*np.pi,len(g),endpoint=False)+np.pi*.5
    # The published list of neighbors is derived from the same table as circle areas.
    ns=[n.split('/')[-1] for n in g.airport_name]; loc=np.c_[(big+r+.055)*np.cos(theta),(big+r+.055)*np.sin(theta)]
    rows=[(x,y,rr,name,float(n),float(fr)) for (x,y),rr,name,n,fr in zip(loc,r,ns,g.passengers_2025,v)]
    rows.append((0,0,big,'其他机场',total*remainder,remainder)); shapes=[]; notes=[]
    for i,(x,y,rad,name,n,fr) in enumerate(rows):
        shapes.append(dict(type='circle',x0=x-rad,x1=x+rad,y0=y-rad,y1=y+rad,
            fillcolor='#e8edf2' if i<7 else '#f0ebe5',line=dict(color=BLUE if i<7 else RUST,width=1.20),layer='below'))
        notes.append(dict(x=x,y=y,text=f'{name}<br><b>{100*fr:.1f}%</b>' if i==7 else name,
            showarrow=False,font=dict(size=16 if i==7 else 15,color=INK),captureevents=False))
    ds=[trace([x for x,*_ in rows],[y for _,y,*_ in rows],text=[name for _,_,_,name,*_ in rows],
        marker=dict(size=[32]*7+[70],color='rgba(0,0,0,0)',line=dict(width=0)),customdata=[[n,fr] for _,_,_,_,n,fr in rows],
        hovertemplate='%{text}<br>%{customdata[0]:,.0f} 人次<br>占 %{customdata[1]:.2%}<extra></extra>',
        meta={'rows':[[name,'旅客吞吐量（人次）',round(n),f'{fr:.2%}'] for _,_,_,name,n,fr in rows]})]
    a.add('S10','中国机场旅客吞吐量：前七与其余','圆形面积装箱图','china-airports-2025',
        '圆面积与 2025 年旅客吞吐量成比，中央圆合计其余机场；周边位置不表示地理方位。',
        f'排名前七的机场占全年工作表合计 {100*v.sum():.1f}%。其余 {len(t)-7} 个机场合计超过三分之二。',ds,showlegend=False,
        xaxis=dict(visible=False,range=[-1.42,1.42],fixedrange=True,constrain='domain'),
        yaxis=dict(visible=False,range=[-1.44,1.44],scaleanchor='x',scaleratio=1,fixedrange=True,constrain='domain'),
        margin=dict(l=0,r=0,t=0,b=0),height=345,shapes=shapes,annotations=notes)
