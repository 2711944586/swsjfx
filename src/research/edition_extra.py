"""Additional visual encodings for acquisition, quality, and sensitivity."""

from functools import lru_cache

import numpy as np
import pandas as pd

from .common import AUDIT, load
from .edition_charts import (Atlas, BLUE, RED, CYAN, PURPLE, GOLD, GRAY, C, DIV, HOT, PALE, SEQ,
    DOM, RULE, QUALITY, WEEK, arr, band, core_external,
    core_models, core_places, core_replay, core_time, core_turn, dot, flow, heat, hours,
    interval, line, months, multi, pair, read, series, tree)


def archive(a):
    u=read('U02'); labels={'reporting':'报告版','marketing':'营销版'}
    z=u.dropna(subset=['observed_zip_bytes']).assign(mib=lambda p:p.observed_zip_bytes/2**20,
                                                   raw=lambda p:p.csv_bytes/2**20)
    v=load(AUDIT/'archive-verification.json'); h=pd.DataFrame(v['files'])
    a.add('A01','两类月度归档的载荷分布','雨云图','U02',
          '每点一个已取得月度 ZIP；半小提琴近似显示分布，内部箱体标示中位和四分位。单位 MiB。',
          '报告版覆盖期更长，跨越不同业务规模。营销版包含额外字段，载荷差不能全部归因于压缩方式。',
          [dict(type='violin',y=arr(g.mib),name=labels[k],text=arr(g.month),points='all',jitter=.32,pointpos=-.68,
                 side='positive',box=dict(visible=True),meanline=dict(visible=True),marker=dict(color=C[i],size=4),
                 line=dict(color=C[i]),opacity=.82,spanmode='hard') for i,(k,g) in enumerate(z.groupby('product'))],
          y='ZIP 大小（MiB）',height=308,showlegend=False)
    q=z.dropna(subset=['raw']).copy(); q['ratio']=q.raw/q.mib
    a.add('A02','压缩包与解压后 CSV 的尺寸关系','双对数散点','U02',
          '只用具备两种长度的归档，双轴均为 MiB 对数刻度；参考线为不同解压倍数。',
          f'已知双尺寸的 {len(q)} 个包中，解压倍率的中位数为 {q.ratio.median():.2f}。批量解压的暂存空间不能按 ZIP 大小估算。',
          [dot(g.mib,g.raw,labels[k],i,text=arr(g.month),marker=dict(size=7,color=C[i],opacity=.65)) for i,(k,g) in enumerate(q.groupby('product'))]+
          [line([8,62],[8*v,62*v],f'{v} 倍',i+3,line=dict(color=C[i+3],width=1,dash='dot')) for i,v in enumerate([6,10,14])],
          x='ZIP（MiB）',y='CSV（MiB）',xaxis=dict(type='log'),yaxis=dict(type='log'))
    g=h.assign(year=lambda d:d.month.str[:3]+'0 年代').groupby(['source','year']).size().reset_index(name='n')
    l=[*labels.values(),*g.year.unique()]; ix={k:i for i,k in enumerate(l)}
    a.add('A03','归档验证数量由产品分流至年代','桑基图','@archive-verification',
          '档案核验回执内的 ZIP；流宽为份数，不表示航班量或网络历史下载成功率。',
          f'回执验证 {v["summary"]["validated"]} 份 ZIP，两个产品具有不同表头。更早年份的间断来自当前样本覆盖。',
          flow(l,[(ix[labels[r.source]],ix[r.year],r.n) for r in g.itertuples()]),height=297,margin=dict(l=30,r=88,t=18,b=26))
    g=z[z['product'].eq('reporting')].dropna(subset=['parquet_rows','parquet_bytes']).copy()
    g['mb']=g.parquet_bytes/2**20; g['n']=g.parquet_rows/1e4; g['bpr']=g.parquet_bytes/g.parquet_rows
    a.add('A04','分区行数、体积和每行存储开销','多维气泡图','U02',
          '每点为一个报告版分区；色深为每行字节数，点面积为 ZIP 大小。',
          f'Parquet 的每行字节数中位数为 {g.bpr.median():.1f}。分区大小同时取决于行数、列值的重复性和编码，而非源包字节数一项。',
          [dot(g.n,g.mb,text=arr(g.month),customdata=arr(g.bpr),
            marker=dict(size=arr(g.mib),sizemode='area',sizeref=2*g.mib.max()/32**2,sizemin=4,
                        color=arr(g.bpr),colorscale=HOT,showscale=True,colorbar=dict(title='字节／行',thickness=13),opacity=.8,
                        line=dict(color='white',width=1)),hovertemplate='%{text}<br>%{x:.1f} 万行<br>%{y:.1f} MiB<br>%{customdata:.1f} 字节／行<extra></extra>')],
          x='Parquet 行数（万）',y='Parquet 大小（MiB）',height=309)
    a.add('A05','相同自然月的产品载荷配对','哑铃图','U02',
          '冻结窗口内 ZIP 大小，按 2025 同月配对，两端均已取得。',
          '同月比较能部分对齐航季，但两个产品的记录范围和字段数不同，不能把长度差换算成航班差。',
          pair((p:=z[z.month.str.startswith('2025')].pivot(index='month',columns='product',values='mib')).index,
               p.reporting,p.marketing,['报告版','营销版']),x='ZIP 大小（MiB）',yaxis=dict(autorange='reversed'),height=389)
    vals=[]; labs=[]; parents=[]
    for k,g in z.groupby('product',sort=True):
        name=labels[k]; labs.append(name); parents.append(''); vals.append(0)
        for period,d in g.groupby(g.month.str[:3]+'0 年代'):
            labs.append(name+' '+period); parents.append(name); vals.append(d.mib.sum())
    a.add('A06','归档空间按产品和年代分配','矩形树图','U02',
          '面积为已取得 ZIP 的压缩 MiB，父节点由子项加总。',
          '报告版的年代跨度明显更长；近年两版同时存在。分层面积适合检查存储占用，归档份数仍应从核验回执读取。',tree(labs,vals,parents),height=276)
    q=read('G13'); last=q.iloc[-1]; n=int(last.one_to_one)
    a.add('A07','营销版与报告版：最近月计划键去向','桑基图','G13',
          f'月份 {last.month}；重复或多对一键不会混入已确认一对一。连接按行数编码。',
          f'最近月确认一对一 {n:,}，仅营销版 {int(last.marketing_only):,}，仅报告版 {int(last.reporting_only):,}。共同键是可连接子集，不是合并全量的许可。',
          flow(['报告版','营销版','双方一对一','仅报告版','仅营销版'],[(0,2,n),(1,2,n),(0,3,int(last.reporting_only)),(1,4,int(last.marketing_only))]),height=315)


def quality(a):
    m=months().query('year>=2000').copy(); p=m[list(QUALITY)].div(m.records,axis=0).mul(100); p.columns=list(QUALITY.values())
    z=p.corr(method='spearman').dropna(how='all').dropna(how='all',axis=1)
    a.add('B01','月度质量指标的同升同降','相关矩阵','month-metrics',
          '基于各月异常占比的 Spearman 秩相关，不是逐航班异常共现。常量列不参与。',
          '成对缺失率相关可以提示版本变更或分区问题，不能凭聚合相关判断同一条记录同时缺哪些字段。',
          [heat(z,'秩相关',DIV,zmin=-1,zmax=1,texttemplate='%{z:.2f}',textfont=dict(size=15))],
          yaxis=dict(autorange='reversed'),xaxis=dict(tickangle=-25),height=410)
    s=m[['records','arrivals','late15','late60','late180']].sum(); vals=100*s/s.records
    a.add('B02','分母收缩与延误阈值的递进','漏斗图','month-metrics',
          '全部以第一层报告条数为 100%；与到港晚点率的有效到港分母不同。',
          f'近年窗口有效到港 {s.arrivals:,} 行，迟到至少 180 分钟 {s.late180:,} 行。后者是有效到港的子集，不再从全部报告行回补取消。',
          [dict(type='funnel',y=['报告行','有效到港','晚到 ≥15','晚到 ≥60','晚到 ≥180'],x=arr(vals),
                texttemplate='%{x:.2f}%',textposition='auto',textfont=dict(size=16),marker=dict(color=list(C)),
                connector=dict(line=dict(color='#a2b3cc',width=1)))],x='占全部报告行（%）',height=343)
    g=m[['year','mo','tail_missing','records']].copy(); g['pct']=100*g.tail_missing/g.records
    z=g.pivot(index='year',columns='mo',values='pct'); z=z.loc[2012:]
    a.add('B03','缺尾号的分区时间分布','日历矩阵','month-metrics',
          '2012 年至冻结边界；每月按全报告行计算。未覆盖月不填值。',
          f'图示最大月为 {z.stack().max():.2f}%。缺尾号对普通到港描述影响与对同机连接影响不同。',
          [heat(z,'缺尾号（%）',HOT)],x='月份',y='年份',xaxis=dict(dtick=1),yaxis=dict(dtick=2,autorange='reversed'),height=379)
    g=m.query('year>=2021').copy(); traces=[]
    for i,k in enumerate(['arr15','dep15']):
        q=g[k].rolling(12,min_periods=12); qq=q.quantile(.9); ll=q.quantile(.1)
        name=['到港','起飞'][i]; traces+=band(g.month,qq,ll,name+'滚动范围',i)
        traces+=[line(g.month,q.median(),name+'中位',i)]
    a.add('B04','两类延误率的滚动分布带','滚动分位带','month-metrics',
          '12 个连续月的经验 10 至 90 分位与中位；不是均值的置信区间。',
          '缺到港结局、取消和备降不应自动进入起飞与到港共同分母。两条带同时上升也不说明每一班都顺延。',
          traces,x='滚动窗口末月',y='月度晚点率（%）',height=348)
    z=read('U06'); p=z.short_edges/z.edges*100; q=z.paired/z.edges*100
    a.add('B05','短间隔占比与异机匹配率的逐月位置','连接散点轨迹','U06',
          '每个点为一个月，线按时间相连，颜色从早至晚；分母均为源表同机候选边。',
          f'匹配比例跨月在 {q.min():.1f}% 至 {q.max():.1f}% 之间变化。低匹配月份不能自动当作没有传播。',
          [dot(p,q,'逐月轨迹',0,'lines+markers',text=arr(z.month),
               marker=dict(size=9,color=list(range(len(z))),colorscale=SEQ,line=dict(color=BLUE,width=1)),
               hovertemplate='%{text}<br>短间隔 %{x:.1f}%<br>已匹配 %{y:.1f}%<extra></extra>')],
          x='短间隔边（%）',y='异机匹配（%）')
    t=read('weather-matching'); p=t.groupby('weather_band')[['edges','paired']].sum(); names={'adverse':'不利','other-observed':'其他观测','unmatched':'未匹配'}
    labs=['候选边',*(names[k] for k in p.index),'已配异机','未配异机']; links=[]
    for i,r in enumerate(p.itertuples(),1):
        links.extend([(0,i,int(r.edges)),(i,4,int(r.paired)),(i,5,int(r.edges-r.paired))])
    a.add('B06','天气状态与异机匹配的分流','桑基图','weather-matching',
          '只在天气表列出的机场汇总；天气缺配与异机缺配是两件事。',
          '流宽能同时保留天气观测覆盖和异机匹配覆盖。未匹配的一侧不能填入晴空，也不能在配对估计中用零差代替。',flow(labs,[x for x in links if x[2]>0]),height=322)
    r=load(AUDIT/'fact-schema.json')['fields']; g=pd.Series(r).map(lambda x:'字符' if 'CHAR' in x else '日期' if 'DATE' in x else '数值').value_counts()
    a.add('B07','航班事实投影的字段类型构成','环形构成图','@fact-schema',
          '按事实投影字段的存储类型归类，不按行数加权；HHMM 仍是当地时钟字段。',
          '数据类型不是业务语义。数值型时刻字段也需要按机场时区解析，编号不能用大小关系解释。',
          [dict(type='pie',labels=arr(g.index),values=arr(g),hole=.58,textinfo='label+value',marker=dict(colors=list(C),line=dict(color='white',width=2)))],
          height=233,showlegend=False,margin=dict(l=20,r=20,t=12,b=20))


def distribution(a):
    d=read('delay-frequency.parquet'); years=[2004,2010,2019,2022,2025]; ds=[]
    for i,k in enumerate(years):
        q=d[d.year.eq(k)]; h,e=np.histogram(q.arrival_minutes,bins=np.arange(-42.5,163,5),weights=q.arrivals)
        v=100*h/q.arrivals.sum(); base=np.full(len(v)+2,i*22); x=np.r_[e[0],e[:-1]+2.5,e[-1]]
        ds+=band(x,base+np.r_[0,v,0],base,str(k),i)
    a.add('S01','延误分布的年度山脊','山脊密度图','delay-frequency.parquet',
          '5 分钟格内占该年全部有效到港的比重，按年垂直偏移；图外尾部不删分母。',
          '主要概率集中在接近准点的区间。把同样的分箱和比例刻度用于各年，中央峰的位置和肩部厚度才有可比性。',ds,
          x='到港到达相对计划（分钟）',yaxis=dict(tickvals=list(range(0,110,22)),ticktext=list(map(str,years))),height=423,showlegend=False)
    z=months().query('2010<=year<=2025'); ds=[]
    for i,(name,g) in enumerate(z.groupby(pd.cut(z.year,[2009,2014,2019,2025],labels=['2010–14','2015–19','2020–25']),observed=True)):
        ds.append(dict(type='box',x=arr(g.mo),y=arr(g.arr15),name=name,marker=dict(color=C[i],size=5),boxpoints=False))
    a.add('S02','同月跨年到港晚点的箱体分布','分组箱线图','month-metrics',
          '每个观测为一个月的率，按三个年份窗和自然月分组。最后一组包含疫情冲击期。',
          '同样位于暑期的月份仍有跨年离散。箱体宽度不代表航班数，某组中位差也不是按班量加权的全期水平。',ds,
          x='自然月',y='月度 ARR15（%）',boxmode='group',xaxis=dict(dtick=1),height=372)
    z=read('delay-moments').query('2000<=year<=2025'); ks=['p50','p75','p90','p95','p99','p999']; ds=[]
    for i,k in enumerate([2004,2019,2025]):
        q=z[z.year.eq(k)].iloc[0]; ds.append(dot(['50','75','90','95','99','99.9'],q[ks],str(k),i,'lines+markers'))
    a.add('S03','分位剖面：中位相近时尾部相差多少','分位剖面','delay-moments',
          '分位格按顺序等距绘出，不代表概率间隔等宽；纵轴为到港延误分钟。',
          '曲线右端的距离不应被中位数掩盖。用第 99 或 99.9 百分位描述高成本尾部，比从平均值推断更直接。',ds,
          x='百分位',y='到港延误（分钟）',xaxis=dict(type='category'))
    r,_=hours(); y=np.arange(7); xx=arr(r.columns); zz=[arr(v) for v in r.values]
    a.add('S04','星期与计划时段的到港风险曲面','三维曲面','weekday-hour.parquet',
          '格网值与 P08 到港热图完全相同；网格间连片只为读形状，星期是离散类别。',
          '以星期为切片、以计划起飞小时为横向，曲面可定位高值带；需要读具体时段或相邻星期差时，以平面图为准。',
          [dict(type='surface',x=xx,y=y.tolist(),z=zz,meta=dict(yLabels=WEEK),colorscale=HOT,colorbar=dict(title='ARR15（%）',thickness=13),
                cmin=0,cmax=45,contours=dict(z=dict(show=True,usecolormap=True,project=dict(z=True))),
                hovertemplate='小时 %{x}<br>星期序号 %{y}<br>ARR15 %{z:.2f}%<extra></extra>')],
          height=391,margin=dict(l=12,r=45,t=17,b=8),scene=dict(xaxis=dict(title='当地小时',tickvals=[6,12,18]),
               yaxis=dict(title='星期',tickvals=[0,2,4,6],ticktext=[WEEK[i] for i in (0,2,4,6)]),
               zaxis=dict(title='ARR15（%）',range=[0,45],tickvals=[10,20,30,40]),
               camera=dict(eye=dict(x=1.65,y=-1.72,z=1.28)),aspectmode='manual',aspectratio=dict(x=1.52,y=1,z=.61)))
    t=read('calendar-pairs'); z=t.query("event=='Thanksgiving'").pivot(index='year',columns='offset',values='arrivals_diff_pp')
    zz=z.abs().stack().max()
    a.add('S05','感恩节率差的逐年剖面','发散热图','calendar-pairs',
          '各格为当年相对节日的到港率差；蓝负、红正，中心为零。',
          '把年度格与总体区间相邻摆放，可以区分反复出现的方向和少数高影响年份。日历对齐不等价于共同冲击已消除。',
          [heat(z,'差（百分点）',DIV,zmin=-zz,zmax=zz)],x='距节日（天）',y='年份',yaxis=dict(autorange='reversed'),xaxis=dict(dtick=1),height=386)


def network(a):
    t=read('N22').set_index('origin_code'); t=t.loc[:,t.columns[:10]]
    a.add('S06','主要机场对的有向报告量','起讫矩阵','N22',
          '2025 年，行是出发机场、列是抵达机场；格为报告行数。保留方向，不对称化。',
          '起点与终点各取报告量最大的十个机场。矩阵让同一对机场的去返程可精确定位，不必在地图上的交叉线中寻找。',
          [heat(t/1e4,'报告量（万）',SEQ)],x='抵达机场',y='出发机场',yaxis=dict(autorange='reversed'),height=419)
    t=read('N23').dropna(); places=t.set_index('iata'); d=read('route-year.parquet'); n=read('network-nodes')
    year=max(set(d.year).intersection(n.year)); mask=d.origin_code.isin(places.index)&d.dest_code.isin(places.index)
    edges=d[mask & d.year.eq(year) & d.records.ge(250)]; xx=[]; yy=[]
    for u,v in edges[['origin_code','dest_code']].itertuples(index=False,name=None):
        xx.extend([places.at[u,'x'],places.at[v,'x'],None]); yy.extend([places.at[u,'y'],places.at[v,'y'],None])
    ds=[line(xx,yy,showlegend=False,hoverinfo='skip',line=dict(color='rgba(91,123,176,.24)',width=1))]
    for i,(k,z) in enumerate(t.groupby('community')):
        ds.append(dot(z.x,z.y,f'社区 {k}',i,text=arr(z.iata),customdata=arr(z.pagerank),
                      marker=dict(size=arr(z.pagerank),sizemode='area',sizeref=2*t.pagerank.max()/36**2,sizemin=4,
                                  color=C[i%6],opacity=.82,line=dict(color='white',width=1)),
                      hovertemplate='%{text}<br>PageRank %{customdata:.4f}<extra>%{fullData.name}</extra>'))
    a.add('S07','航线网络的社区布局','力导向社区图','N23 route-year.parquet network-nodes',
          f'{year} 年、节点之间至少 250 条报告的航线；坐标不是经纬度，点面积表示 PageRank。',
          '居中的节点是布局结果，不等于地理或干预中心。社区用来查看连接结构，随后应对照航线方向和机场延误规模。',ds,
          xaxis=dict(visible=False),yaxis=dict(visible=False,scaleanchor='x'),height=370,plot_bgcolor=PALE)
    t=read('N21').dropna(); t=t[t.records.gt(0)].nlargest(95,'records')
    dims=[('records','报告量（万）',1e4),('arr15_pct','ARR15（%）',1),('pagerank','PageRank × 千',.001),('betweenness','中介中心性 × 千',.001)]
    a.add('S08','流量、风险与两类中心性','平行坐标','N21',
          '绘前 95 个有完整数据的报告量较大节点，每条线为一个机场；轴量纲不共用。',
          '机场可以有较高流量但不处于大量最短路径上。联看规模、网络中心性与晚点率比单用任何一个排名稳妥。',
          [dict(type='parcoords',labelfont=dict(size=16),tickfont=dict(size=16),rangefont=dict(size=16),
                dimensions=[dict(label=label,values=arr(t[k]/factor),tickformat='.1f') for k,label,factor in dims],
                line=dict(color=arr(t.arr15_pct),colorscale=SEQ,showscale=True,colorbar=dict(title='ARR15（%）',thickness=13,tickfont=dict(size=16))))],
          height=373,margin=dict(l=64,r=81,t=53,b=45))
    t=read('F18').nlargest(16,'flights'); l=['出发 '+s for s in t.origin.unique()]+['到达 '+s for s in t.destination.unique()]
    ix={k:i for i,k in enumerate(l)}
    a.add('S09','主要航线组合中的流向','有向冲积图','F18',
          '只选冻结源表班量最大的 16 条航线，线宽为班次数；两边同一机场不合并为循环图。',
          '这幅图适合比较入边与出边由哪些机场组成，不适合估计所有目的地的市场份额。与空间网络图一起读可核对地理联系。',
          flow(l,[(ix['出发 '+r.origin],ix['到达 '+r.destination],int(r.flights)) for r in t.itertuples()]),height=394)
    g=read('china-airports-2025'); z=g.nlargest(7,'passengers_2025').copy(); z['other']=z.airport_name.str.replace('/','·');
    vals=z.passengers_2025.tolist(); labs=z['other'].tolist(); vals.append(g.passengers_2025.sum()-sum(vals)); labs.append('其他机场')
    a.add('S10','中国机场旅客吞吐量的头部与其余','矩形树图','china-airports-2025',
          '面积为 2025 年工作表机场旅客吞吐量；其余机场为除前七以外的合计。',
          f'前七机场占绘图表合计约 {100*sum(vals[:-1])/sum(vals):.1f}%。这是人次总体结构，不是航班运行规模或延误分布。',
          tree(labs,vals),height=340)


def sensitivity(a):
    m=read('model-month').query("domain=='temporal' and fraction==.1"); p=m.pivot(index='month',columns='rule',values='coverage')
    z=p[list(['volume','historic_minutes','ridge','gradient'])].rank(axis=1,method='average',ascending=False)
    a.add('M01','固定名额下各规则的逐月名次','排名轨迹','model-month',
          '时间留出、选取 10%；覆盖高者名次靠上，同值取平均名次。每月候选集合一致。',
          '按月排序能暴露偶发反转，但会舍弃百分点差的大小；名次高不代表运行价值或收益足以覆盖成本。',
          [dot(z.index,z[k],RULE[k],i,'lines+markers') for i,k in enumerate(z.columns)],
          x='目标月',y='覆盖名次',yaxis=dict(autorange='reversed',dtick=1),height=341)
    t=read('model-diagnostics').query("domain=='temporal' and rule=='gradient'").copy(); t['bias']=t.predicted-t.actual
    g=t.groupby('daypart').filter(lambda z:len(z)>2); ds=[]
    for i,(k,z) in enumerate(g.groupby('daypart')):
        ds.append(dict(type='violin',y=arr(z.bias),name=f'{4*k:02d} 时',points='outliers',spanmode='hard',
                       box=dict(visible=True),line=dict(color=C[i%6]),marker=dict(color=C[i%6])))
    a.add('M02','各当地时段的预测偏差分布','小提琴图','model-diagnostics',
          '梯度提升、时间留出；每样本是已汇总诊断单元，误差为预测减实际分钟，不是逐航班残差。',
          '偏差中心检验系统性高估或低估，宽度展示同一时段内部异质性。两者均不足以代替候选顶端的覆盖评价。',ds,
          x='时段起点',y='预测减实际（分钟）',showlegend=False,height=379)
    t=read('model-classification'); z=t.pivot(index='domain',columns='rule',values='ap').reindex(list(DOM)); z.index=z.index.map(DOM); z.columns=z.columns.map(RULE)
    categories=list(z.index); ds=[]
    for i,k in enumerate(z.columns):
        ds.append(dict(type='scatterpolar',r=arr(z[k])+[z[k].iloc[0]],theta=categories+[categories[0]],name=k,
                       mode='lines+markers',line=dict(color=C[i],width=2.6),marker=dict(size=8)))
    a.add('M03','同一排名指标在四种留出域的轮廓','雷达图','model-classification',
          '四轴都使用 AP、范围 0 至 1；面积不作为性能统计量，域的正类占比可能不同。',
          '雷达轮廓用来识别模型在哪些域的表现偏弱。判断概率是否可靠仍需重新看分箱校准。',ds,height=375,
          polar=dict(radialaxis=dict(range=[0,1],dtick=.25,tickfont=dict(size=15)),angularaxis=dict(tickfont=dict(size=15))))
    t=read('replay-effects').query("contrast=='risk_vs_uniform'").copy(); z=t.pivot(index='budget',columns='efficiency',values='effect')
    a.add('M04','风险规则相对均匀规则的预算响应面','三维曲面','replay-effects',
          '节点是实际回放过的预算与效率组合，节点之间的面片不是额外的回放样本；与 P35 配对。',
          '零效率端提供公式锚点；曲面描绘给定代理机制的敏感性，不是现实效果曲面。统计不确定性回到逐点区间。',
          [dict(type='surface',x=arr(z.columns),y=arr(z.index),z=[arr(row) for row in z.to_numpy()],colorscale=HOT,
                contours=dict(z=dict(show=True,usecolormap=True,project=dict(z=True))),
                colorbar=dict(title='代理差',thickness=13),hovertemplate='效率 %{x}<br>预算 %{y}<br>代理差 %{z:.3f}<extra></extra>')],
          height=396,margin=dict(l=16,r=47,t=16,b=12),scene=dict(xaxis=dict(title='效率',tickvals=[.35,.7,1]),
               yaxis=dict(title='预算',tickvals=[50,100,200]),zaxis=dict(title='代理差',tickvals=[5,10,15]),
               camera=dict(eye=dict(x=1.64,y=-1.5,z=1.16)),aspectmode='manual',aspectratio=dict(x=1.4,y=1,z=.7)))
    a.add('M05','给定效率与预算下的相同代理差','等值线图','replay-effects',
          '色块及等值线为冻结网格的插值导览，黑点为实际回放组合；轴没有外推。',
          '等值线用于查找原始格之间的大致变化方向。不能在插值位置报出经试验验证的数字，也不能把横轴效率当作可控观测变量。',
          [dict(type='contour',x=arr(z.columns),y=arr(z.index),z=[arr(row) for row in z.to_numpy()],colorscale=HOT,
                colorbar=dict(title='代理差',thickness=13),contours=dict(showlabels=True,labelfont=dict(size=16))),
           dot(t.efficiency,t.budget,'回放格点',5,marker=dict(color='#17263c',size=7,line=dict(color='white',width=1)))],
          x='代理效率',y='预算（分钟／百边）',height=356)
    p=read('replay-pairs').query('budget_per_100==50 and efficiency==.7'); z=p[['risk_regret','uniform_regret','volume_regret']].copy(); z.index=p.month; z.columns=['风险','均匀','按量']
    ds=[]
    for i,k in enumerate(z):
        v=np.sort(z[k]); ds.append(line(v,np.arange(1,len(v)+1)*100/len(v),k,i,line=dict(color=C[i],width=2.6,shape='hv')))
    a.add('M06','和事后最优的差额：累积概率','经验累积分布','replay-pairs',
          '50 分钟／百边、效率 0.70；同月三策略最大值作为事后基准。每月等权。',
          '零处的阶跃表示当月达到事后最优的频率。向右拖长的尾部表示在部分月份与事后规则差额较大。',ds,
          x='事后差额（分钟／百投入分钟）',y='不超过该差额的月份（%）')
    w=read('replay-capacity-rebuilt').query('efficiency==.7').copy(); w['fill']=100*w.inserted/w.requested
    gg=w.groupby(['cap_pct','strategy'],as_index=False).agg(lo=('fill','min'),hi=('fill','max'),mid=('fill','median'))
    gg['label']=gg.strategy.map(RULE)+' · '+gg.cap_pct.map(lambda v:f'{v:g}%')
    w['headroom']=100*w.capacity_blocks/(w.requested/5)
    gg=w.groupby('cap_pct',as_index=False).agg(lo=('headroom','min'),hi=('headroom','max'),mid=('headroom','median'))
    gg['label']=gg.cap_pct.map(lambda v:f'{v:g}% 容量')
    a.add('M07','容量相对于请求投入的月度余量','极差点图','replay-capacity-rebuilt',
          '各月容量块除以请求投入块；点为月度中位，线为最小至最大，不是置信区间。',
          f'冻结回放中请求完成度最低为 {w.fill.min():.3f}%。总容量充足不表示每个单位都充足：局部上限仍可能改变投入位置和代理分数。',
          [interval(gg,gg.label,'mid','lo','hi',2,'中位及月度极差')],x='容量／请求（%）',yaxis=dict(autorange='reversed'),height=268)


@lru_cache(maxsize=1)
def build_atlas():
    a=Atlas()
    for f in (core_time,core_places,core_turn,core_models,core_replay,core_external,archive,quality,distribution,network,sensitivity):
        f(a)
    return a
