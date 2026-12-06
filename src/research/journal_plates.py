"""Four-panel evidence plates shared by the paper and the interactive catalogue."""

from .edition_charts import Atlas, axis, arr, months, read
from .editorial_charts import INK, INKS, RULELINE, trace, shade, temporal
import pandas as pd
import numpy as np


def grid(labels, fmt):
    layout={'margin':dict(l=44,r=22,t=58,b=48),'showlegend':True,'legend':dict(x=0,y=1.16,tracegroupgap=3),
            'annotations':[]}
    for i,title in enumerate(labels):
        suffix=str(i+1) if i else ''; x,y='x'+suffix,'y'+suffix
        bounds=[(0,.438),(.562,1)][i%2]; vertical=[(.60,1),(0,.40)][i//2]
        layout['xaxis'+suffix]=axis('',domain=bounds,anchor=y,nticks=4,tickformat=fmt[i],
                        showline=True,linecolor='#495259',linewidth=.65,ticks='outside',ticklen=3)
        layout['yaxis'+suffix]=axis('',domain=vertical,anchor=x,nticks=4,showline=True,linecolor='#495259',linewidth=.65,ticks='outside',ticklen=3)
        layout['annotations'].append(dict(x=bounds[0],y=vertical[1],xanchor='left',yanchor='bottom',yshift=9,xref='paper',yref='paper',
             text=f'<b>{"abcd"[i]}</b>　{title}',showarrow=False,font=dict(size=15),name='panel-title'))
    return layout


def curve(x,y,name,color,i,axis_no,*,legend=False,fill=False):
    s='' if axis_no==1 else str(axis_no)
    t=trace(x,y,name,i,'lines',line=dict(color=INKS[color],width=1.55,dash=['solid','dash','dot','dashdot'][i%4]),
            showlegend=legend,xaxis='x'+s,yaxis='y'+s,hovertemplate='%{x|%Y-%m}<br>%{y:,.2f}<extra>'+name+'</extra>')
    cc=temporal(t,monthly=True)
    if fill:cc[0].update(fill='tozeroy',fillcolor=shade(color,.16))
    return cc


def build_plates(original):
    a=Atlas()
    t=months().query('year>=2000').sort_values('month'); data=[]
    for j,(k,y) in enumerate(zip(['报告量','到港晚点','取消','严重晚点占比'],[t.records/1e4,t.arr15,t.canc,100*t.late60/t.late15])):
        data+=curve(t.month,y,k,[0,1,2,0][j],0,j+1,fill=j in (0,2))
    a.add('P05','航班量、晚点与取消的四联诊断','时间小多图/面积图','month-metrics',
          'a 报告行；b 以有效到港为分母；c 以报告行为分母；d 为晚点至少 60 分钟占晚点至少 15 分钟的比例。四格使用同一日期范围。',
          '晚点总率与晚点严重程度是不同的问题。把取消和总量放在同一时间轴后，才可判断异常月份的到港率是在什么运行规模下形成的。',
          data,height=446,**{**grid(['报告量（万）','ARR15（%）','取消率（%）','严重晚点占比（%）'],['%Y']*4),'showlegend':False})
    t=read('replay-pairs').query('budget_per_100==50 and efficiency==.7').sort_values('month'); ds=[]
    for i,(k,label) in enumerate(zip(['risk','uniform','volume'],['风险','均匀','按量'])):
        ds+=curve(t.month,t[k],label,i,i,1,legend=True)
        ds+=curve(t.month,t[f'{k}_regret'],label,i,i,3)
    for i,(k,label) in enumerate(zip(['risk_vs_uniform','risk_vs_volume'],['风险－均匀','风险－按量'])):
        ds+=curve(t.month,t[k],label,[0,2][i],i,2,legend=True)
    edges=np.histogram_bin_edges(t.risk_vs_uniform,bins=8); n,_=np.histogram(t.risk_vs_uniform,bins=edges)
    ds.append(dict(type='bar',x=arr((edges[:-1]+edges[1:])/2),y=arr(n),width=arr(np.diff(edges)*.94),xaxis='x4',yaxis='y4',name='风险－均匀',
        marker=dict(color=['#9d573c' if hi<=0 else '#486d8e' for hi in edges[1:]]),showlegend=False,
        customdata=np.c_[edges[:-1], edges[1:]].tolist(),hovertemplate='%{customdata[0]:.2f} 至 %{customdata[1]:.2f}<br>%{y} 个月<extra></extra>'))
    z=grid(['三规则代理吸收','风险规则相对增量','与当月最好规则的差额','风险减均匀：月数分布'],['%y.%m']*3+['.1f'])
    z['yaxis2'].update(rangemode='tozero',zeroline=True,zerolinecolor=INK,zerolinewidth=1.1)
    a.add('P36','等预算回放的四联诊断','时间小多图/直方图','replay-pairs',
          'a–c 使用同一月份；纵轴为每百实际投入分钟对应的代理分钟。d 为风险减均匀在观测月份的直方图。预算 50 分钟／百边，效率 0.70。',
          '图 b 保留零基准；本设定的风险优势在各月均为正，但幅度并不恒定。图 c 的参照取当月三规则的最大值，供事后分解；图 d 显示平均差由多少个月共同支撑。',
          ds,height=449,**z)
    return {**original,**a}
