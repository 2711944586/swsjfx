"""Additional evidence plates, using retained aggregate observations only."""
import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator
from scipy.stats import probplot

from .edition_charts import Atlas, arr, dot, line, read

NAVY, BLUE, RUST, PURPLE, LIGHT, GRID = '#173858','#356ca5','#ac5544','#6e598d','#e9f1fb','#d9e3ef'
RAMP=[[0,'#f2f7fd'],[.35,'#c3d9ef'],[.7,'#6996c6'],[1,NAVY]]
WARM=[[0,'#fdf1ec'],[.5,'#dc9c87'],[1,RUST]]

LAB = {
    1:{'P02':['D01'],'A04':['D02'],'A06':['D03'],'A07':['D04']},
    2:{'B03':['D05','D06'],'B05':['D07'],'B06':['D08']},
    3:{'P06':['D09'],'P11':['D10','D11','D21'],'P16':['D12'],'P19':['D13'],'P20':['D14']},
    4:{'P29':['D15','D16'],'P32':['D17'],'P35':['D18','D22'],'P36':['D19'],'P37':['D20']},
}
# Distribute supporting figures among the corresponding findings, not at the back of chapters.
FINAL={'P02':['D01'],'P04':['D06','D07'],'P06':['D09'],'P11':['D10','D11','D21'],'P16':['D12'],
       'P19':['D13'],'P20':['D14'],'P26':['D08'],'P29':['D15','D16'],'P32':['D17'],
       'P35':['D22'],'P36':['D19'],'P37':['D20']}


def parquet(name,columns):
    return read(name+'.parquet')[columns].copy()


def point(x,y,*,color=BLUE,size=6,data=None,tip=None,showlegend=False,**kw):
    return dot(x,y,marker=dict(color=color,size=size),showlegend=showlegend,
               **({'customdata':data} if data is not None else {}),
               **({'hovertemplate':tip+'<extra></extra>'} if tip else {}),**kw)


def model_pairs(m):
    return m.query("domain=='temporal' and fraction==.1").pivot(index='month',columns='rule',values='coverage')


def build_dense(a):
    a=Atlas(a)
    def add(i,t,k,s,n,p,traces,**kw):
        a.add(f'D{i:02}',t,k,s,n,p,traces,height=kw.pop('height',325),**kw)
    u=read('U02').dropna(subset=['observed_zip_bytes']).copy();u['mib']=u.observed_zip_bytes/2**20
    r=u[u['product'].eq('reporting')].sort_values('month').copy();r['yearnum']=r.month.str[:4].astype(int)
    m=read('month-metrics').copy();m['yearnum']=m.month.str[:4].astype(int)
    m['calendar']=m.month.str[-2:].astype(int)
    highest=r.nlargest(1,'mib').iloc[0]
    # Range-frequency glyph: one open-low/close-high OHLC-style mark per source year.
    q=r.groupby('yearnum').mib.agg(lo='min',q1=lambda s:s.quantile(.25),q3=lambda s:s.quantile(.75),hi='max',n='size')
    add(1,'归档大小的年内跨度','开高低收式区间','U02','每年一符号：竖线为最小至最大，左右刻度分别为第 25、75 分位；空年无归档。',
        f'实测单包最大值在 {highest.month}，{highest.mib:.1f} MiB。年内配额不能只按中位包长估算；有些年份只有部分月份，也不能把它们的极差与整年直接相比。',
        [dict(type='ohlc',x=arr(q.index),open=arr(q.q1),close=arr(q.q3),high=arr(q.hi),low=arr(q.lo),
              increasing=dict(line=dict(color=BLUE,width=1.6)),showlegend=False,
              meta=dict(rows=[[str(i),round(v.lo,2),round(v.hi,2),f'{v.q1:.2f} / {v.q3:.2f} MiB'] for i,v in q.iterrows()]))],
        y='ZIP（MiB）',xaxis=dict(rangeslider=dict(visible=False),tickvals=[1988,2000,2012,2026]))
    # Wilkinson-style dot histogram with non-overlapping unit cells.
    bins=np.floor(r.mib/2)*2; ranks=r.groupby(bins).cumcount()+1
    add(2,'每份 ZIP 在尺寸分布中的位置','单位堆叠点阵','U02','一个点等于一个报告版实测归档；横轴以 2 MiB 分箱，悬停显示原始包长。',
        f'{len(r)} 个包的中位数为 {r.mib.median():.1f} MiB，第 90 分位为 {r.mib.quantile(.9):.1f} MiB。高频带和稀疏的大包应分别用于估算常态传输和峰值空间。',
        [point(bins+1,ranks,data=[[s,round(v,3)] for s,v in zip(r.month,r.mib)],size=5,
               tip='%{customdata[0]} · %{customdata[1]:.3f} MiB')],x='ZIP 尺寸（MiB）',y='箱内累计包数')
    # Sizing area against archive byte share, separately from record counts.
    t=r.dropna(subset=['parquet_bytes','csv_bytes']).query('csv_bytes>0 and parquet_bytes>0').copy()
    t['zipratio']=100*t.observed_zip_bytes/t.csv_bytes;t['pqratio']=100*t.parquet_bytes/t.csv_bytes
    t['ratio']=t.pqratio/t.zipratio
    xs=np.geomspace(t.zipratio.min()*.9,t.zipratio.max()*1.08,150)
    add(3,'ZIP 与列式分区的压缩比','比率参考等值网','U02','横纵轴同用解压后的 CSV 字节作分母（%）；斜线为列式分区／ZIP 的固定倍数。',
        f'{len(t)} 个两端均有实测值的月中，列式分区相对 ZIP 的中位倍数为 {t.ratio.median():.2f}。压缩表现相近不等于扫描性能相同，后者还取决于读取哪些列。',
        [line(xs,xs*k,str(k)+'×',line=dict(color=GRID,width=1),meta=dict(displayOnly=True),hoverinfo='skip') for k in (.5,1,1.5,2)]+
        [point(t.zipratio,t.pqratio,opacity=.55,data=arr(t.month),tip='%{customdata}<br>ZIP %{x:.2f}% · 列式 %{y:.2f}%')],
        x='ZIP／CSV（%）',y='列式／CSV（%）',yaxis=dict(range=[0,t.pqratio.max()*1.15]),
        legend=dict(y=1.02,entrywidthmode='fraction',entrywidth=.24))
    r['calendar']=r.month.str[-2:].astype(int)
    t=u[u['product'].eq('marketing')][['month','mib']].merge(r[['month','mib']],on='month',suffixes=('_m','_r'))
    d=(t.mib_m-t.mib_r).sort_values();n=len(d)
    add(4,'同期两个产品的包长级差','有序正负差值条','U02','仅含两个产品都有实测包长的月份。每一竖棱为同月营销版减报告版，按差值排序。',
        f'{n} 个可比月份中，包长差的中位数为 {d.median():.1f} MiB。负值和正值都应按原产品解释，不能把字节差转译成航班记录差。',
        [dict(type='bar',x=list(range(1,n+1)),y=arr(d),customdata=arr(t.loc[d.index,'month']),
          marker=dict(color=[RUST if v<0 else BLUE for v in d]),hovertemplate='%{customdata}<br>%{y:+.2f} MiB<extra></extra>')],
        x='同期月份的差值次序',y='营销版减报告版（MiB）',showlegend=False,bargap=.12)
    # Decimal ternary was already covered; here each horizontal length is a count by radix band.
    s=m[['arrival_missing','status_conflict','bad_status']].replace(0,np.nan)
    traces=[]
    for i,(name,field) in enumerate(zip(['缺延误','冲突','异常'],s)):
        v=s[field].dropna(); exponent=np.floor(np.log10(v)).astype(int); counts=exponent.value_counts().sort_index()
        traces.append(dict(type='bar',name=name,x=arr(counts),y=[f'{10**int(e):,} 起' for e in counts.index],orientation='h',
                           marker=dict(color=[BLUE,RUST,PURPLE][i]),hovertemplate=name+'<br>%{y}：%{x} 月<extra></extra>'))
    add(5,'低频异常的数量级','数量级频谱','month-metrics','月计数为零的月份不进十进数量级分组；“10 起”一档为 10 至 99 条。',
        '异常的数量级判断返查范围，而不是决定剔除多少比例。状态异常、状态冲突与有效到港中的晚到观测是不同概念；本图不把三种异常按每条记录相加。',traces,x='月份数',barmode='group',legend=dict(y=1.02,entrywidthmode='fraction',entrywidth=.46))
    z=m.loc[m.records.gt(0)].copy()
    fields=['tail_missing','bad_dep_clock','missing_ids']; probes=['缺尾号','时钟异常','缺机场号']
    panel=[]
    for i,(key,label) in enumerate(zip(fields,probes)):
        v=100000*z[key]/z.records; d=np.diff(v,prepend=np.nan); d[z.month.str[:4].astype(int).diff().gt(1)]=np.nan
        panel.append(point(np.arcsinh(v),np.arcsinh(d),color=[BLUE,RUST,PURPLE][i],data=[[s,round(a,2),round(b,2)] if np.isfinite(b) else [s,round(a,2),None] for s,a,b in zip(z.month,v,d)],size=5,name=label,
                           showlegend=True,tip=label+' · %{customdata[0]}<br>当月 %{customdata[1]:.2f}<br>环比差 %{customdata[2]:+.2f}'))
    bounds=[-10000,-100,0,100,10000]
    xbounds=[0,1,100,10000]
    def symaxis(values):
        return dict(tickmode='array',tickvals=np.arcsinh(values).tolist(),ticktext=[f'{i:,}' for i in values])
    add(6,'字段异常的水平与变动','相位差分图','month-metrics','横轴为当月每十万报告行的异常计数，纵轴为同一指标相对上月的差；双轴使用保留零点的反双曲正弦尺度，跨覆盖缺口不计算。',
        '长期维持高水平与单月突然跳升需分别处理。前者应查版本和上游填报口径，后者从分区切换和解析日志追踪。即便两种字段同月跳升，也不知道是否发生在同一行。',
        panel,x='当月（条／十万行）',y='环比（条／十万行）',xaxis=symaxis(xbounds),yaxis=symaxis(bounds),legend=dict(entrywidthmode='fraction',entrywidth=.46))
    tm=parquet('turn-airport-month',['month','iata','edges','paired']);tm=tm[tm.edges.ge(100)]
    tm['p']=100*tm.paired/tm.edges
    ptiles=np.arange(.05,1,.05); q=tm.groupby('month').p.quantile(ptiles).unstack()
    traces=[]
    for j in range(9):
        low=q.iloc[:,j];high=q.iloc[:,-1-j]
        # Fill exactly between the lower and upper observed monthly quantile knots.
        paths=[];grid=np.linspace(0,len(q)-1,4*(len(q)-1)+1); labels=q.index.astype(str).to_numpy()
        dates=pd.to_datetime(labels).to_numpy().astype('datetime64[D]').astype(int)
        stamps=pd.to_datetime(np.interp(grid,np.arange(len(q)),dates),unit='D').strftime('%Y-%m-%d')
        for v in (low,high):paths.append(PchipInterpolator(np.arange(len(q)),v)(grid))
        traces.append(dict(type='scatter',x=[*stamps,*stamps[::-1]],y=arr(np.r_[paths[0],paths[1][::-1]]),fill='toself',
                      fillcolor='rgba(53,108,165,0.10)',mode='none',hoverinfo='skip',showlegend=False,meta=dict(displayOnly=True)))
    traces.append(point(pd.to_datetime(q.index).strftime('%Y-%m-%d'),q.iloc[:,9],size=5,data=arr(tm.groupby('month').size()),
                 tip='%{x|%Y-%m}<br>中位 %{y:.2f}% · %{customdata} 个机场',
                 meta=dict(rows=[[i,f'{p:.0%}',round(v,4),'可配比例（%）'] for i,row in q.iterrows() for p,v in row.items()])))
    add(7,'可配比例的机场分位扇','分位扇形图','turn-airport-month.parquet','仅纳入同机边至少 100 条的机场月。带从第 5／95 分位向中位收拢；每月机场等权。',
        f'入图共 {len(tm):,} 个机场月。深带反映中段机场共同移动，浅带反映两端机场的差异；圆点是实算中位数。分位间涂色不是置信区间。',traces,y='可配比例（%）',xaxis=dict(type='date',tickformat='%y.%m'))
    t=parquet('turn-week-strata',['weather_band','gap_band','operating_week','edges','paired'])
    z=t.groupby(['operating_week','weather_band'],as_index=False)[['edges','paired']].sum();z['p']=100*z.paired/z.edges
    bands=[('adverse','不利'),('other-observed','有观测'),('unmatched','未配')]
    # Tukey average-shift across sample weeks is displayed as an interval ladder.
    traces=[]
    for i,(key,label) in enumerate(bands):
        g=z[z.weather_band.eq(key)]; v=g.p.to_numpy(); v=v[np.isfinite(v)];
        if not len(v):continue
        vr=np.sort(v); half=np.arange(1,(len(v)+1)//2+1)
        traces.append(point(100*half/len(v),vr[-half]-vr[half-1],color=[BLUE,RUST,PURPLE][i],name=label,
                            showlegend=True,tip=label+'<br>尾部边际 %{x:.1f}% · 跨距 %{y:.2f} 点'))
    add(8,'天气层可配比例的对称跨距','外向深度跨距图','turn-week-strata.parquet','同一天气层按周汇总可配率；横轴为两端各去除的比例，纵轴为对称百分位之差。',
        '纵轴衡量可配率在周际的异质性。它不用天气强弱解释可配性；若某层外侧张开而中心紧凑，应先查少数异常周的记录数和匹配支持。',traces,x='每端百分位（%）',y='上分位减下分位（点）',legend=dict(entrywidthmode='fraction',entrywidth=.32))
    # One ordered tile per month's record share, not twelve independent means.
    z=m.query('yearnum>=2000').copy();z['decade']=(z.yearnum//10)*10;z['rate']=z.late15/z.arrivals*100
    v=z.groupby(['decade','calendar'],as_index=False)[['arrivals','late15']].sum();v['r']=100*v.late15/v.arrivals
    ts=[]
    for i,(yr,g) in enumerate(v.groupby('decade')):
        g=g.sort_values('calendar');e=g.arrivals.cumsum()/g.arrivals.sum()*100;width=e.diff().fillna(e)
        ts.append(dict(type='bar',orientation='h',x=arr(width),y=[f'{yr}年代']*len(g),base=arr(e-width),
                       marker=dict(color=arr(g.r),coloraxis='coloraxis',line=dict(width=.65,color='white')),
                       customdata=[list(row) for row in zip(g.calendar,g.r,g.arrivals)],name='',showlegend=False,
                       hovertemplate='%{y} · %{customdata[0]} 月<br>ARR15 %{customdata[1]:.2f}% · %{customdata[2]:,} 次<extra></extra>'))
    add(9,'年代内的班量与月度风险','变宽月份带','month-metrics','年代内每月格宽为有效到港占比，色深为该月加权晚到率，按 1–12 月排序。',
        '同一行的宽度加总为 100%。深而宽的区段会抬高年度加权率；深但窄的月未必主导全年。2020 年代只覆盖已经观察到的月份。',ts,
        x='年代内有效到港（%）',xaxis=dict(range=[0,100]),barmode='overlay',
        coloraxis=dict(colorscale=RAMP,colorbar=dict(title=dict(text='ARR15 %',side='top'),thickness=9,len=.76)),height=300)
    f=parquet('delay-frequency',['year','arrival_minutes','arrivals']);f=f[f.arrival_minutes.ge(15)]
    f['era']=np.where(f.year<2000,'早期窗口',np.where(f.year<2020,'2000–19','2020–26'))
    ts=[]
    for i,(key,g) in enumerate(f.groupby('era')):
        d=g.groupby('arrival_minutes').arrivals.sum().sort_index();den=d.iloc[::-1].cumsum().iloc[::-1]; keep=d.index.to_numpy()<360
        ix=d.index.to_numpy()[keep]; val=100*d.to_numpy()[keep]/den.to_numpy()[keep]
        ts.append(point(ix,val,color=[BLUE,RUST,PURPLE][i],name=key,size=4,showlegend=True,
                        tip=key+'<br>第 %{x} 分钟 · %{y:.3f}%'))
    add(10,'晚到尾部在各分钟的退出率','离散风险率图','delay-frequency.parquet','条件于延误至少到达横轴分钟，显示恰在该分钟结束的百分比；显示 15–359 分钟，分母含更长延误。',
        '生存曲线会把局部集中抹平。逐分钟退出率保留整点或整数分钟附近的起伏，这些起伏可能来自记录口径；不宜把每个齿形都归为旅客经历的变化。',
        ts,x='累计延误（分钟）',y='当分钟退出率（%）',legend=dict(entrywidthmode='fraction',entrywidth=.32))
    t=m.loc[m.yearnum.ge(2000),['month','p50','p90','p95','p99']].sort_values('month')
    traces=[]
    for i,(label,v) in enumerate([('50–90',t.p90-t.p50),('90–95',t.p95-t.p90),('95–99',t.p99-t.p95)]):
        traces.append(dict(type='scatter',x=arr(t.month),y=arr(v),stackgroup='tail',name=label,mode='lines',line=dict(width=.65,color=[BLUE,PURPLE,RUST][i]),
                           fillcolor=['#cddff1','#ada3c8','#d18c77'][i],hovertemplate=label+' · %{x}<br>%{y:.1f} 分钟<extra></extra>'))
    add(11,'中心至尾端的分位跨度','分位间距堆叠图','month-metrics','各层厚度是两个相邻分位数之差，顶边为 P99 − P50。每条边用月度观测。',
        f'2000 年起，最外层 P99−P95 的月度中位跨度为 {(t.p99-t.p95).median():.0f} 分钟。比较层厚可以定位到是哪段分布拉开，而不是把右尾拉长当作中心整体右移。',
        traces,y='分位间距（分钟）',xaxis=dict(type='date',tickformat='%Y'),legend=dict(entrywidthmode='fraction',entrywidth=.32))
    ap=read('airport-risk').query('arrivals>0').sort_values('late_minutes',ascending=False).copy(); top=ap.head(15).copy()
    v=top.late_minutes/top.late_minutes.sum()*100; cum=v.cumsum(); burden=top.airport.tolist()
    # A spiral cumulative rank uses radius for cumulative burden and angle for ordered airports.
    theta=np.linspace(0,336,len(top)); ang=np.radians(theta); radius=.26+.67*np.sqrt(cum/100)
    x=radius*np.sin(ang); y=radius*np.cos(ang)
    traces=[dot(x,y,mode='lines+markers',showlegend=False,marker=dict(color=[BLUE]*5+[PURPLE]*5+[RUST]*5,size=8),
                 customdata=[[k,round(vv,2),round(cc,2)] for k,vv,cc in zip(burden,v,cum)],
                 hovertemplate='%{customdata[0]} · 份额 %{customdata[1]:.2f}%<br>到该位累计 %{customdata[2]:.2f}%<extra></extra>',
                 meta=dict(rows=[[k,i+1,round(vv,4),round(cc,4)] for i,(k,vv,cc) in enumerate(zip(burden,v,cum))]))]
    ann=[dict(x=x.iloc[i]*1.17,y=y.iloc[i]*1.17,text=burden[i],showarrow=False,font=dict(size=15)) for i in (0,3,6,9,12,14)]
    add(12,'高负担机场的累积次序','累积秩旋线','airport-risk','仅排总晚到分钟最高的 15 座机场；角度等距表示秩，半径随十五机场内部累计占比增加。',
        f'前五座贡献这 15 座机场晚到分钟的 {cum.iloc[4]:.1f}%。这里的 100% 是头部十五座而非全网；切换到全机场洛伦兹图才可讨论全网不均。',
        traces,xaxis=dict(visible=False,range=[-1.28,1.28]),yaxis=dict(visible=False,range=[-1.25,1.25],scaleanchor='x'),annotations=ann,height=325,
        margin=dict(l=12,r=12,t=12,b=12))
    route=parquet('route-year',['year','origin_code','dest_code','records','arrivals','late15','late_minutes'])
    z=route.query('year==2025 and arrivals>=100').copy();z['r']=100*z.late15/z.arrivals;z['m']=z.late_minutes/z.records
    z['balance']=np.log10(z.records)
    # Rank-size profile is a Zipf comparison against each exact ordered observation.
    d=z.sort_values('records',ascending=False);rk=np.arange(1,len(d)+1); coef=np.polyfit(np.log10(rk),np.log10(d.records),1)
    add(13,'航线班量的秩与长尾','秩规模双对数图','route-year.parquet','2025 年有效到港至少 100 次的有向航线。实点为真实班量；浅线为对数坐标下的描述拟合。',
        f'{len(d):,} 条方向航线横跨约 {np.log10(d.records.max()/d.records.min()):.1f} 个数量级。点云在两侧对拟合线的偏离比单个指数更值得读；右端由纳入门槛截断。',
        [line(rk,10**np.polyval(coef,np.log10(rk)),showlegend=False,line=dict(color=GRID,width=2),meta=dict(displayOnly=True),hoverinfo='skip'),
         point(rk,d.records,size=4,opacity=.7,data=arr(d.origin_code+'→'+d.dest_code),tip='%{customdata}<br>秩 %{x:,} · %{y:,} 条')],
        x='航线班量秩（对数）',y='航段报告（对数）',xaxis=dict(type='log'),yaxis=dict(type='log'))
    dims=['balance','r','m']; M=z[dims].rank(pct=True).to_numpy();theta=np.arange(3)*2*np.pi/3;xy=M@np.stack([np.cos(theta),np.sin(theta)],axis=1)/M.sum(axis=1)[:,None]
    ann=[dict(x=np.cos(t)*1.12,y=np.sin(t)*1.08,text=name,showarrow=False,font=dict(size=15)) for t,name in zip(theta,['班量','发生率','分钟'])]
    add(14,'航线高负担来自哪个方向','径向投影图','route-year.parquet','以航线班量、ARR15 和每报告行晚到分钟的各自百分位作权重，投影到三个固定端点。',
        '靠近一端表示某项在全体航线中的相对位次更高，而不是三个原指标可相加。几乎所有排名都相近的航线也可能落在图心；需用悬停数据区分三项都高与都低。',
        [line(np.r_[np.cos(theta),1],np.r_[np.sin(theta),0],showlegend=False,line=dict(color=GRID,width=1),hoverinfo='skip',meta=dict(displayOnly=True)),
         point(xy[:,0],xy[:,1],size=4,opacity=.35,data=[[a,b,round(c,2),round(e,2)] for a,b,c,e in zip(z.origin_code+'→'+z.dest_code,z.records,z.r,z.m)],
         tip='%{customdata[0]}<br>%{customdata[1]:,} 条 · %{customdata[2]:.2f}% · %{customdata[3]:.2f} 分钟／行')],
        xaxis=dict(visible=False,range=[-1,.99+0.29]),yaxis=dict(visible=False,range=[-1.15,1.15],scaleanchor='x'),annotations=ann,margin=dict(l=6,r=14,t=15,b=12))
    mp=model_pairs(read('model-month')); delta=mp.gradient-mp.volume
    # CUSUM as a diagnostic of the sequence, not a significance threshold.
    da=delta-delta.mean(); cumulative=da.cumsum(); xx=np.arange(len(mp)); grid=np.linspace(0,len(mp)-1,6*len(mp)); ticks=mp.index.tolist()
    add(15,'排序增量的累积偏离','累积和曲线','model-month','月增量为梯度模型覆盖减按量覆盖；先减各月增量的等权平均再依时间累加。',
        f'高于留出期平均值 {delta.mean():.2f} 点的月份推高曲线，低于平均则压低。起终归零由中心化决定，不能把回到零解释为模型自行恢复。',
        [line(grid,PchipInterpolator(xx,cumulative)(grid),line=dict(color=BLUE,width=2.2),showlegend=False,hoverinfo='skip',meta=dict(displayOnly=True)),
         point(xx,cumulative,data=[[k,round(d,3)] for k,d in delta.items()],tip='%{customdata[0]}<br>当月差 %{customdata[1]:+.2f} 点<br>累计偏离 %{y:+.2f}')],
        y='累计偏离（点）',xaxis=dict(tickvals=xx[::6].tolist(),ticktext=[s[2:] for s in ticks[::6]]))
    m0=read('model-month').query("domain=='temporal' and rule=='gradient'"); z=m0.pivot(index='month',columns='fraction',values='coverage')
    t=z.columns.to_numpy()*100; zz=z.to_numpy()
    add(16,'名额增加后的覆盖斜率','离散边际响应阶梯','model-month','只用模型实际评估的名额。阶梯高度等于相邻名额格点的覆盖增量除以增加的名额百分点；不估计格点之间的形状。',
        '同一月份是同一横向路径。向右阶梯变低意味着追加一个百分点名额带来的覆盖增量变小；不同月份的初段位置区分同额审核在不同月份的收益。',
        [line(t,np.r_[d/np.diff(t),(d/np.diff(t))[-1]],name=str(k),line=dict(color=BLUE,width=1.05,shape='hv'),opacity=.42,showlegend=False,
              hovertemplate='%{fullData.name}<br>边际值 %{y:.2f} 点／点<extra></extra>',
              meta=dict(rows=[[str(k),float(l),float(r),round(float(v),4)] for l,r,v in zip(t[:-1],t[1:],d/np.diff(t))])) for k,d in zip(z.index,np.diff(zz,axis=1))],x='名额（%）',xaxis=dict(tickvals=t.tolist()),y='覆盖增量（点／点）')
    cv=read('model-reliability').query("domain=='temporal'").copy();cv['delta']=100*(cv.observed_rate-cv.mean_score);cv['label']=cv.rule.map({'volume_probability':'按量','logistic':'逻辑','gradient':'梯度'}).fillna(cv.rule)
    traces=[]
    for i,(name,g) in enumerate(cv.groupby('label')):
        g=g.sort_values('mean_score'); traces.append(dict(type='bar',base=0,x=arr(100*g.mean_score),y=arr(g.delta),width=1.1,
                marker=dict(color=[BLUE,RUST,PURPLE][i%3]),name=name,opacity=.64,customdata=arr(g.n),
                hovertemplate=name+'<br>预测 %{x:.2f}% · 偏差 %{y:+.2f} 点 · n=%{customdata:,}<extra></extra>'))
    add(17,'概率箱对校准偏差的贡献','校准残差齿谱','model-reliability','横轴为箱内平均预测风险，竖棱为观察率减预测率；箱按来源规则划分，不能跨模型逐箱相减。',
        '零线上方表示风险被低估，零线下方表示高估。偏差大小与箱内人数一起读；分类排序即使较好，概率仍可能在少数风险区间失准。',traces,
        x='平均预测风险（%）',y='观察减预测（点）',barmode='overlay',legend=dict(entrywidthmode='fraction',entrywidth=.32))
    rep=read('replay-pairs'); d=rep[rep.efficiency.gt(0)].copy();d['label']=d.budget_per_100.astype(str)+'／'+d.efficiency.astype(str)
    traces=[]
    for i,(k,g) in enumerate(d.groupby('label')):
        zz=g.risk_vs_uniform.to_numpy(); srt=np.argsort(zz)
        th,_=probplot(zz,fit=False)
        traces.append(point(th,zz[srt],color=[BLUE,RUST,PURPLE,NAVY,'#6089bb','#cf8067'][i%6],size=5,
                             data=arr(g.month.iloc[srt]),name=k,showlegend=True,tip=k+' · %{customdata}<br>差 %{y:+.3f}'))
    add(18,'回放月差值偏离理论分布的位置','正态概率图','replay-pairs','每条点带对应一个正效率预算格；横轴是同样本大小下的理论正态次序位置。',
        '这是偏斜和极值诊断，不是假定回放收益正态，也不用于重新构造区间。横向位置用于对齐组内次序，纵向差异才是代理收益差量级。',traces,x='理论正态次序',y='风险减均匀（代理分钟）',legend=dict(entrywidthmode='fraction',entrywidth=.32))
    v=rep.query('budget_per_100==50 and efficiency==.7').sort_values('month').copy()
    t=v[['risk','uniform','volume']];base=t.median();dev=t-base
    ts=[];names=['风险','均匀','按量']
    for i,(k,y) in enumerate(dev.items()):
        ts.append(dict(type='bar',x=arr(v.month),y=arr(y),name=names[i],marker=dict(color=[BLUE,'#7f9cbd',RUST][i]),
                       hovertemplate=names[i]+' · %{x}<br>偏离 %{y:+.2f}<extra></extra>'))
    add(19,'主设定各规则的共同波动','镜像偏差簇','replay-pairs','预算 50、效率 0.7；各规则减各自留出期月中位数再并列。正负值互不抵消。',
        f'{len(v)} 月共同覆盖。规则都在零线上方时，三种规则在该月的代理值均高于各自通常水平；相对领先不能用这张去中位图比较，需回到同月配对差。',ts,
        xaxis=dict(type='date',tickformat='%y.%m',nticks=4),y='相对本规则中位',barmode='group',legend=dict(entrywidthmode='fraction',entrywidth=.32))
    # An Andrews projection encodes all three regret values in an analytic basis, not chronological time.
    d=rep.query('budget_per_100==50 and efficiency==.7').sort_values('month');t=np.linspace(-np.pi,np.pi,121)
    M=d[['risk_regret','uniform_regret','volume_regret']].to_numpy(); med=np.median(M,axis=0); scale=np.ptp(M,axis=0); Z=(M-med)/np.where(scale==0,1,scale)
    ts=[]
    for j,(k,w) in enumerate(zip(d.month,Z)):
        ts.append(line(t,w[0]/np.sqrt(2)+w[1]*np.sin(t)+w[2]*np.cos(t),name=k,showlegend=False,
                       line=dict(color=RUST if j in np.argsort(np.linalg.norm(Z,axis=1))[-3:] else BLUE,width=1.35),opacity=.53,
                       hovertemplate=k+'<br>投影值 %{y:.3f}<extra></extra>',
                       meta=dict(rows=[[k,round(M[j,0],4),round(M[j,1],4),round(M[j,2],4)]])))
    add(20,'三种规则的遗憾联合形状','安德鲁斯曲线','replay-pairs','固定预算 50、效率 0.7；每月三个遗憾值各自中心化并除以全距，再投影到三项正交函数。横轴不是日期。',
        '赭红曲线对应与三项中位数组合相距最远的三个月。逐月对照三种规则的吸收量，就能找出偏离主要来自哪条规则。各月的遗憾值在结局揭晓后，按事后上界与实际回放值的差额计算。',ts,
        x='基函数自变量',xaxis=dict(tickvals=[-np.pi,0,np.pi],ticktext=['−π','0','π']),y='联合投影值')
    # Hanging rootogram: observed bars hang down from the square-root reference.
    raw=parquet('delay-frequency',['year','arrival_minutes','arrivals']).query('year in [2019,2025] and arrival_minutes>=15')
    edges=np.r_[np.arange(15,301,15),np.inf]
    raw['bucket']=pd.cut(raw.arrival_minutes,edges,right=False,labels=False)
    t=raw.groupby(['bucket','year']).arrivals.sum().unstack(fill_value=0)
    e=t[2019].to_numpy()*t[2025].sum()/t[2019].sum();o=t[2025].to_numpy(); ul=np.sqrt(e)
    captions=[f'{15*(i+1)}–{15*(i+2)-1}' for i in range(len(t)-1)]+['300+']
    add(21,'二〇二五年尾部相对基准的偏离','悬垂平方根图','delay-frequency.parquet',
        '纳入至少晚到 15 分钟的到港；以 2019 年各档份额乘 2025 年全部晚到数求期望。柱从期望平方根向下悬垂，柱长为观察计数的平方根。',
        f'比较的起点不是两年班量相等，而是两年晚到样本规模已对齐。2025 年有 {int(o[-1]):,} 次达到 300 分钟，按 2019 年形状期望约 {e[-1]:,.0f} 次。柱底低于零即观测多于基准；这里只把固定时期的形状当参照，不假定基准抽样误差为零。',
        [dict(type='bar',x=list(range(len(t))),y=arr(-np.sqrt(o)),base=arr(ul),marker=dict(color=[RUST if a>b else BLUE for a,b in zip(o,e)]),
              showlegend=False,customdata=[[k,int(i),round(j,1)] for k,i,j in zip(captions,o,e)],
              hovertemplate='%{customdata[0]} 分钟<br>观察 %{customdata[1]:,}<br>期望 %{customdata[2]:,.1f}<extra></extra>',
              meta=dict(rows=[[k,int(i),round(j,1),round(np.sqrt(j)-np.sqrt(i),2)] for k,i,j in zip(captions,o,e)])),
         line(range(len(t)),ul,showlegend=False,line=dict(color=NAVY,width=1.5),meta=dict(displayOnly=True),hoverinfo='skip')],
        x='到港延误（分钟）',y='计数平方根',xaxis=dict(tickvals=[0,5,11,19],ticktext=['15','90','180','300+']))
    # Finite differences on a dimensionless budget × efficiency grid. Each arrow
    # uses four measured corner values; it does not interpolate policy effects.
    grid=rep.groupby(['budget_per_100','efficiency']).risk_vs_uniform.mean().unstack().sort_index().sort_index(axis=1)
    bx=grid.index.to_numpy(dtype=float);ex=grid.columns.to_numpy(dtype=float); values=grid.to_numpy(); vectors=[]
    for i in range(len(bx)-1):
        for j in range(len(ex)-1):
            c=values[i:i+2,j:j+2]
            du=float((c[1].mean()-c[0].mean())/(bx[i+1]-bx[i])*(bx[-1]-bx[0]))
            dv=float((c[:,1].mean()-c[:,0].mean())/(ex[j+1]-ex[j])*(ex[-1]-ex[0]))
            vectors.append(((bx[i:i+2].mean()-bx[0])/(bx[-1]-bx[0]),(ex[j:j+2].mean()-ex[0])/(ex[-1]-ex[0]),du,dv,
                            f'{bx[i]:g}–{bx[i+1]:g}／{ex[j]:g}–{ex[j+1]:g}'))
    peak=max(np.hypot(u,v) for _,_,u,v,_ in vectors); arrows=[]
    for x,y,u,v,_ in vectors:
        arrows.append(dict(ax=x,ay=y,x=x+.115*u/peak,y=y+.115*v/peak,showarrow=True,text='',xref='x',yref='y',axref='x',ayref='y',
                           arrowhead=3,arrowsize=1,arrowwidth=2.1,arrowcolor=BLUE if u>=0 else RUST))
    add(22,'配置优势在相邻格点间的变化方向','有限差分向量场','replay-pairs',
        '每个箭头以实际预算和效率四角格均值为输入。两轴按试验范围归一，再计算同方向两侧均值差除以格宽；箭长以最大梯度归一。',
        '向左表示在该格内增加预算会压低风险减均匀的单位优势；向上表示提高效率会拉大优势。箭头描述已观察格点的差分，不是在格内另做回放，也不支持外推至效率超过 1 的情景。',
        [point([p[0] for p in vectors],[p[1] for p in vectors],size=7,
               data=[[k,round(u,2),round(v,2)] for x,y,u,v,k in vectors],
               tip='%{customdata[0]}<br>预算方向 %{customdata[1]:+.2f}<br>效率方向 %{customdata[2]:+.2f}',
               meta=dict(rows=[[k,round(u,4),round(v,4),'格点边际方向'] for x,y,u,v,k in vectors]))],
        x='预算（分钟／百边）',y='代理效率',annotations=arrows,
        xaxis=dict(range=[-.035,1.05],tickvals=((bx-bx[0])/(bx[-1]-bx[0])).tolist(),ticktext=[f'{v:g}' for v in bx]),
        yaxis=dict(range=[-.035,1.10],tickvals=((ex-ex[0])/(ex[-1]-ex[0])).tolist(),ticktext=[f'{v:g}' for v in ex]))
    return a
