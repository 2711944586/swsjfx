"""Column-native mechanisms and data-dense replacement plates."""

import numpy as np
from scipy.stats import gaussian_kde

from .edition_charts import Atlas, arr, months, read, axis
from .editorial_charts import trace

from .review_colors import BLUE, INK, RUST
from .distribution_plates import holiday, hex_pairs, circle_packing

GREY='#626976'


def mechanism(a, old, nodes, edges, note):
    # Coordinates are independent of screen width. Edge tips meet rectangle boundaries.
    pos={name:(x,y) for name,x,y,_ in nodes}; shapes=[]; labels=[]
    dx,dy=.218,.295
    for label,x,y,detail in nodes:
        shapes.append(dict(type='rect',x0=x-dx,x1=x+dx,y0=y-dy,y1=y+dy,
            line=dict(color=INK,width=1.2),fillcolor='white'))
    for first,last in edges:
        (x,y),(xx,yy)=pos[first],pos[last]
        u,v=xx-x,yy-y
        frac=min(dx/abs(u) if u else np.inf,dy/abs(v) if v else np.inf)
        labels.append(dict(x=xx-u*frac,y=yy-v*frac,ax=x+u*frac,ay=y+v*frac,
            xref='x',yref='y',axref='x',ayref='y',showarrow=True,text='',arrowhead=3,
            arrowwidth=1.25,arrowsize=1,arrowcolor=INK,standoff=2,startstandoff=2))
    for label,x,y,d in nodes:
        labels.append(dict(x=x,y=y,text=label,showarrow=False,font=dict(size=16,color=INK),captureevents=False))
    names=[n[0] for n in nodes]; memo=[n[3] for n in nodes]
    ds=[trace([n[1] for n in nodes],[n[2] for n in nodes],text=names,customdata=memo,
        marker=dict(size=38,color='rgba(0,0,0,0)'),
        hovertemplate='%{text}<br>%{customdata}<extra></extra>',
        meta={'rows':[[n,'节点','',d] for n,d in zip(names,memo)]+[[u,v,'连接',''] for u,v in edges]})]
    ymax=max(p[1] for p in pos.values()); ymin=min(p[1] for p in pos.values())
    a.add(old.ident,old.title,'流程图',' '.join(old.sources),note,old.text,ds,shapes=shapes,annotations=labels,
          xaxis=dict(visible=False,range=[0,1],fixedrange=True),yaxis=dict(visible=False,range=[ymin-.37,ymax+.37],fixedrange=True),
          showlegend=False,margin=dict(l=4,r=4,t=5,b=5),height=round(68*(ymax-ymin+1)))


def build_review_plates(original):
    a=Atlas()
    mechanism(a,original['P01'],[
        ('归档查验',.24,2.4,'核对月份、表头和原件'),('互斥状态账',.76,2.4,'报告行与有效到港分别核对'),
        ('01　负担定位',.24,1.2,'以航段标定时间与空间的负担'),('02　同机对照',.76,1.2,'由机尾和时钟得到周转边'),
        ('03　事前排序',.24,0,'以有限名额选择运行场景'),('04　等预算回放',.76,0,'按合格周转边配置分钟')],
        [('归档查验','互斥状态账'),('互斥状态账','01　负担定位'),('01　负担定位','02　同机对照'),
         ('02　同机对照','03　事前排序'),('03　事前排序','04　等预算回放')],
        '编号为正文的四段分析：航段、周转边、场景和分钟的分母依次改变。')
    mechanism(a,original['P21'],[
        ('前序到港',.50,3,'确定前序晚到状态'),('共用机场与时段',.50,2,'在机场、时段及计划衔接内匹配'),
        ('同尾号后序',.24,1,'同一架飞机继续执行'),('异尾号后序',.76,1,'同一场景、其他飞机执行'),
        ('同机率差 − 异机率差',.50,0,'分别按前序是否晚到计算后序率差，再比较两个率差')],
        [('前序到港','共用机场与时段'),('共用机场与时段','同尾号后序'),('共用机场与时段','异尾号后序'),
         ('同尾号后序','同机率差 − 异机率差'),('异尾号后序','同机率差 − 异机率差')],
        '两支都按前序是否晚到算后序率差；异机支路不继承前序飞机。')
    mechanism(a,original['E04'],[
        ('当地 HHMM',.24,2.4,'原始字段不是绝对时间'),('确定服务日',.76,2.4,'处理跨午夜及 2400'),
        ('时区换算',.24,1.2,'结合当地时区和夏令时'),('同机连续检查',.76,1.2,'尾号一致且起讫连续'),
        ('不入周转样本',.24,0,'缺字段、冲突或间隔不合法'),('合格周转边',.76,0,'进入计划间隔与匹配分析')],
        [('当地 HHMM','确定服务日'),('确定服务日','时区换算'),('时区换算','同机连续检查'),
         ('同机连续检查','不入周转样本'),('同机连续检查','合格周转边')],
        '先还原服务日，再判定时区和连续性。不入边的航段仍可能计入月度分母。')
    # Allow wider central nodes without changing the branch geometry.
    for key in ('P21',):
        for sh in a[key].layout['shapes']:
            if abs((sh['x0']+sh['x1'])/2-.5)<1e-8:
                sh.update(x0=.15,x1=.85)
    t=months().query('year>=2000').copy(); t['slot']=t.month.str[-2:].astype(int)
    t['typical']=t.slot.map(t[t.year<2026].groupby('slot').arr15.median()); t['gap']=t.arr15-t.typical
    data=[]
    for sgn,name,color,symbol in [(False,'低于同月中位',BLUE,'circle-open'),(True,'不低于同月中位',RUST,'circle')]:
        g=t[(t.gap>=0)==sgn]; sizes=np.sqrt(12+28*abs(g.gap))
        data.append(trace(g.slot,g.year,name,marker=dict(size=arr(sizes),color=color,symbol=symbol,
            opacity=.84,line=dict(width=1.15,color=color)),customdata=np.c_[g.arr15,g.typical,g.gap,g.records].tolist(),text=arr(g.month),
            hovertemplate='%{text}<br>ARR15 %{customdata[0]:.2f}%<br>同月中位 %{customdata[1]:.2f}%<br>差 %{customdata[2]:+.2f} 点<br>%{customdata[3]:,.0f} 报告行<extra></extra>'))
    a.add('P06','同月参照下的逐年晚点点阵','日历矩阵','month-metrics',
        '参照为 2000–2025 年各同月 ARR15 的中位数；圆面积随绝对率差增大。空心为低于参照，实心为达到或高于参照。',
        '把季节性较强的月份各自对齐后，更容易区分整个年份的位移与少数异常月份。2026 年只呈现已经入档的月份。',data,
        x='自然月',xaxis=dict(tickmode='array',tickvals=[1,3,5,7,9,12],range=[.35,12.65]),
        yaxis=dict(tickmode='array',tickvals=[2000,2005,2010,2015,2020,2026],range=[2026.8,1999.05]),height=475)
    t=read('network-year').query('2000<=year<=2025').copy(); x=100*t.density; y=t.route_delay_gini
    ds=[trace(x,y,'完整年度',text=arr(t.year),customdata=np.c_[t.nodes,t.edges,t.route_volume_hhi].tolist(),
              marker=dict(size=arr(8+9*(t.edges-t.edges.min())/(t.edges.max()-t.edges.min())),color=arr(t.year),
                          colorscale=[[0,'#a8b8c5'],[.60,'#4e7395'],[1,'#243b5a']],line=dict(color='white',width=.7)),
              hovertemplate='%{text} 年<br>密度 %{x:.2f}%<br>基尼 %{y:.3f}<br>%{customdata[0]} 个节点 · %{customdata[1]} 条边<extra></extra>')]
    tags=[]; base=t.index[t.year==2000][0]
    for year,ax,ay in [(2000,22,-24),(2019,-25,19),(2020,22,-21),(2025,-19,20)]:
        k=t.index[t.year==year][0]
        if k!=base:tags.append(dict(x=x[k],y=y[k],ax=x[base],ay=y[base],xref='x',yref='y',axref='x',ayref='y',text='',
                      showarrow=True,arrowhead=3,arrowwidth=.85,arrowcolor='#676d77',standoff=7,startstandoff=6))
        tags.append(dict(x=x[k],y=y[k],ax=ax,ay=ay,text=str(year),font=dict(size=15),
            showarrow=True,arrowhead=0,arrowwidth=.75,arrowcolor='#676d77',bgcolor='rgba(255,255,255,.92)',borderpad=1))
    a.add('P20','网络密度与延误不均等的年度位移','基准位移向量图','network-year',
        '三支箭头从 2000 年出发；圆大小随航线边数增加，颜色由浅至深为年份。只纳入完整自然年。',
        '向左表示已观察连接占潜在连接的比例变小，向上表示分钟分配更不均。箭头比较首年与标注年份，不是年度连线。',ds,
        x='有向网络密度（%）',y='航线延误分钟基尼',showlegend=False,annotations=tags,height=350)
    t=read('replay-pairs').query('efficiency==.7'); a1=[]; tags=[]
    colors=[BLUE,GREY,RUST]; labels=['风险','均匀','按量']; ticks=[]; ticks_text=[]
    for j,(budget,g) in enumerate(t.groupby('budget_per_100',sort=False)):
        for i,k in enumerate(('risk','uniform','volume')):
            y=9.4-j*3.35-i*.86; v=g[k].to_numpy(); xs=np.linspace(v.min(),v.max(),90); den=gaussian_kde(v)(xs); den*=.67/max(den)
            col=colors[i]; name=f'{int(budget)} · {labels[i]}'; ticks.append(y); ticks_text.append(labels[i]);
            rgba='rgba('+','.join(str(int(col[z:z+2],16)) for z in [1,3,5])+',.20)'
            a1.append(trace(np.r_[xs,xs[::-1]],np.r_[y+den,np.full(len(xs),y)],name,mode='lines',fill='toself',fillcolor=rgba,
                line=dict(color=col,width=1.15),showlegend=False,meta={'displayOnly':True},hoverinfo='skip'))
            a1.append(trace(v,np.full(len(v),y),name,marker=dict(color=col,size=5,opacity=.85,line=dict(color='white',width=.45)),
                showlegend=False,text=arr(g.month),customdata=[[int(budget),float(x)] for x in v],
                hovertemplate='%{text}<br>'+name+'<br>%{x:.2f} 代理分钟／百投入分钟<extra></extra>'))
        tags.append(dict(x=.01,xref='paper',y=10.14-j*3.35,text=f'<b>{int(budget)} 分钟／百边</b>',showarrow=False,
                         yanchor='bottom',xanchor='left',font=dict(size=15)))
    a.add('P34','三档预算下的回放效率分布','山脊密度图','replay-pairs',
        '效率参数为 0.70；每点为一个月。轮廓为样本范围内的核密度，峰高归一化，不表示月数。',
        '预算扩大时，各规则的效率分布整体往左移动。同样的合格边与实际投入下，风险规则的多数月份仍位于其他规则右侧。',a1,
        x='代理分钟／百实际投入分钟',yaxis=dict(tickmode='array',tickvals=ticks,ticktext=ticks_text,
        range=[.5,10.65],showgrid=False,zeroline=False),annotations=tags,showlegend=False,height=460)
    holiday(a); hex_pairs(a); circle_packing(a)
    return {**original,**a}
