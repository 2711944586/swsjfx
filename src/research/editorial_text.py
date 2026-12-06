"""Data-backed reading notes and reproducible priority tables for the print edition."""

import pandas as pd

from .edition_charts import read, months
from .final_report import dec, integer, table


def chapter_notes(n, index):
    m=months(); t=read('airport-risk'); rep=read('replay-pairs').query('budget_per_100==50 and efficiency==.7')
    za=read('U02'); turn=read('turn-effects'); g=read('G13'); mod=read('model-effects'); ch=read('china-airports-2025')
    if n==1:
        q=za[za['product'].eq('reporting')].dropna(subset=['observed_zip_bytes','csv_bytes']); rr=q.csv_bytes/q.observed_zip_bytes
        return [
          f'覆盖按来源月而不是压缩包修改时间登记。全期有 {m.month.nunique()} 个可读月，其中早期窗口 {int((m.year<1990).sum())} 个月；新窗口包含 {int((m.year>=2000).sum())} 个月。' +
          '年度表若同时显示 1987 与 2026，读者必须区分只含部分月份的年份。不同版本的归档日期可以重合，却不构成同一行的跨版身份。'+
          '交付复核从目录回执做反向抽查：如果某个月没有通过表头与行数一致性核验，应把原因写成“待核”，不将它并入业务量为零的类别。',
          f'报告版观测到双尺寸的归档有 {len(q)} 份。CSV 对 ZIP 比值中位 {rr.median():.2f}、95 分位 {rr.quantile(.95):.2f}，用中位分配并行解压空间会系统性低估大包运行时的存储占用。' +
          '读取行数与空间占用不能仅从网络下载量推回：字段编码、字典和重复值都能改变列式产物。分批复算时应逐包登记压缩长、展开长与仓库长，把失败留在本阶段重试，不让下游推断来源。',
          f'两版逐月对账覆盖 {g.month.nunique()} 个月；一对一记录占报告版行数最低为 {g.one_to_one_report_share.min():.2f}%。重点是核对偏离集而非追求更高的吻合率。' +
          '如果只保留共同键，原来两版独有的市场覆盖就被隐藏；如果把全量直接相加，同一计划航段又可能重复。因此先列共同键、单侧键和多重键，再按问题选对照分母。中国机场表只用于年度规模背景。',
        ][index]
    if n==2:
        states=m[['arrivals','records','cancellations','diversions','arrival_missing']].sum(); b=m.loc[m.tail_missing_pct.idxmax()]; w=read('weather-matching'); observed=w[w.weather_band.ne('missing')];
        return [
          f'有效到港 {integer(states.arrivals)} 条，取消 {integer(states.cancellations)} 条，备降 {integer(states.diversions)} 条。正常但缺结局 {integer(states.arrival_missing)} 条。' +
          '统计到港延误时不为取消赋零，也不删去它对总航段完成率的贡献；两者分别回答已完成风险和任务未完成。可以将账本中六项逐月相加，对比来源行数；失败时先定位状态重叠和异常值。',
          f'{b.month} 缺尾号比例达到 {b.tail_missing_pct:.2f}%，此类月份可以影响同机候选却未必使到港率不可用。' +
          '对候选边必须分别核对当地钟面、服务日、UTC 换算和航段承接。两个时间戳在钟面上均有效不表示时序可连接。边被拒绝后仍按原有条件保留航段的到港或取消状态，避免识别样本的缺配反向污染总账。',
          f'天气配对表共有 {integer(w.edges.sum())} 条边计数，匹配率 {100*w.paired.sum()/w.edges.sum():.2f}%。' +
          '总体率不能替代机场和天气分层。尤其当缺配并非随机时，删去无匹配组会改变分布。出表时分别留存有观测但不利、有观测且其他、以及未匹配，不把观测过程的一次失败解释成天气良好。',
        ][index]
    if n==3:
        y=m.loc[m.year.isin([2019,2025])].groupby('year')[['arrivals','late15','late60','late_minutes']].sum(); r=y.eval('100*late15/arrivals'); tt=t.nlargest(10,'late_minutes');
        return [
          f'用全年同月窗复核，2019 与 2025 加权晚到率分别为 {r.loc[2019]:.2f}% 和 {r.loc[2025]:.2f}%。' +
          '先比较月度峰谷，再比较同一自然月相邻年份。原始时序、季节项和年度构成拆解不可互相替代：同月率差也许成立，但不同承运人在该月的份额改变仍会影响全量结果。平滑只连接观测点，不重新分配权重。',
          f'同口径下，两年晚到至少 60 分钟的次数分别为 {integer(y.loc[2019,"late60"])} 与 {integer(y.loc[2025,"late60"])}。' +
          '中心密度用于定位大量轻微波动，远端分位回答极端，二者应同页对读。小时曲面三个截点能够帮助复查图形，但任何单小时的比率都应返回相应的有效到港分母。分位对分位图用共同概率点比较两年，不把样本量差当作形态差。',
          f'累计分钟前十占全部机场 {100*tt.late_minutes.sum()/t.late_minutes.sum():.1f}%。总分钟可衡量治理规模，却会把班量效应并入优先级。' +
          '同一机场的风险排名、网络位置和班量权重用不同编码分开。气泡矩阵寻找方向不对称，弧图和社区图定位共享枢纽；聚焦网络枢纽后仍要以点位和对照率判断是否存在异常负担。',
          f'中国独立工作表有 {len(ch)} 个机场条目。同比用同一工作表的上年栏，不能把吞吐人次或 FAA 登机人次作为 BTS 有效到港的分母。' +
          'OPSNET 联合位置只提供跨源同向性描述；风暴锚点的事件与对照率即使同时上升也不能识别因果。把单位和分母作为报告的可比范围，能避免将综合图误用成跨源合并的比例表。',
        ][index]
    z=turn[(turn.design.eq('all'))&(turn.contrast.eq('excess'))].iloc[0]; g=mod.query("domain=='temporal' and rule=='gradient' and fraction==.1").iloc[0]; f=read('model-regression').query("domain=='temporal'");
    return [
        f'额外率差为 {z.effect_pp:.2f} 个百分点，四周块区间从 {z.lo:.2f} 到 {z.hi:.2f}。估计分母是可配候选而非所有航段。' +
        '不能直接以 15、60 分钟阈值下的高条件概率当作阈值收益：前序状态会改变飞机调度、后序起飞的选择和候选集合。若用于现场优先复核，应先按间隔层看样本支持与天气失败层是否不同。',
        f'时序留出下固定 10% 名额配对增量为 {g.delta_pp:.2f} 点，区间 {g.lo_pp:.2f} 至 {g.hi_pp:.2f}。' +
        '相同名额还意味着相同发行宇宙；若观察不到某候选实际结局，不能把它默认为低负担。逐月排序曲线和分布表示稳定性，平均值及区间留在复算表。上线前补逐月发布日期与入库日志，重新计算当时合法可见的特征。',
        f'时序留出各规则的 MAE 从 {f.mae.min():,.0f} 到 {f.mae.max():,.0f} 分钟，统计单位是汇总候选。' +
        '误差较低的模型不一定把最值得审核的候选排在前面；而概率靠近对角也不表示所有水平都校准。评估分别保留覆盖率、排序、概率可靠性和尾部偏差，拒绝用其中一个分数包办所有部署需求。',
        f'等预算网格中，风险减均匀的公平比较在 {len(rep)} 个月可算；在 {int((rep.risk_vs_uniform<0).sum())} 个月为负。' +
        '容量约束若影响规则可放置的机会，需核对请求和实际投入各自分母，并记录最集中单元。固定投入只让代理比较更公平，不能推算实际可恢复分钟。优先做影子测试，持续跟踪完成率与取消，事先规定暂停门槛。',
    ][index]


def comparison_tables(n):
    if n==1:
        t=read('U02').dropna(subset=['observed_zip_bytes']).copy();t['mib']=t.observed_zip_bytes/2**20
        return table('归档尺寸的分产品复核',['产品','包数','中位 MiB','90 分位 MiB'],
                     [('报告版' if k=='reporting' else '营销版',len(g),dec(g.mib.median()),dec(g.mib.quantile(.9))) for k,g in t.groupby('product')],
                     '只列有实测包长的归档；尺寸不代表记录范围或班量。')
    if n==2:
        t=read('weather-matching'); labels={'adverse':'不利','other-observed':'其他有观测','unmatched':'无匹配'}
        return table('天气分层的边支持账',['标签','候选边','已配对','匹配比（%）'],[(labels.get(k,k),integer(g.edges.sum()),integer(g.paired.sum()),dec(100*g.paired.sum()/g.edges.sum())) for k,g in t.groupby('weather_band')],
                     '只在相应气象观察合同内对账；不把缺配当作晴天。')
    if n==3:
        t=months(); t=t[t.year.isin([2004,2019,2025])].groupby('year')[['arrivals','late15','late60','late180']].sum()
        return table('三个完整年的延误阈值比较',['年份','有效到港','≥15（%）','≥60（%）','≥180（%）'],
                     [(int(i),integer(r.arrivals),*(dec(100*r[k]/r.arrivals,3) for k in ('late15','late60','late180'))) for i,r in t.iterrows()],
                     '均以有效到港作分母，年内按航段计数加权。')
    t=read('replay-pairs').query('budget_per_100==50 and efficiency==.7'); a=t[['risk','uniform','volume']]
    return table('相同投入下的月度分布复算',['规则','25 分位','中位','75 分位','事后并列领先月'],
                [(n,*(dec(a[k].quantile(p)) for p in (.25,.5,.75)),int(a[k].eq(a.max(axis=1)).sum())) for k,n in [('risk','风险'),('uniform','均匀'),('volume','按量')]],
                '21 个冻结月，单位为代理分钟／百实际投入分钟。“领先月”可能并列，不能以事后最大作为可发布规则。')


def weather_estimates():
    z=read('turn-effects').query("design == 'weather product × conditions' and contrast == 'excess'")
    products={'ghcn_flagged':'GHCN 带旗标','ghcn_unflagged':'GHCN 无旗标','isd_flagged':'ISD 带旗标'}
    rows=[]
    for i,r in enumerate(z.itertuples(),1):
        product,state=r.stratum.split(' / ')
        rows.append((i,products[product],'不利' if state=='adverse' else '其他观测',integer(r.edges),r.weeks,
                     dec(r.effect_pp),f'{r.lo:.2f} 至 {r.hi:.2f}'))
    return table('气象分组的配对估计与样本支持',
                 ['组号','产品与质量层','天气状态','可配边','周数','额外关联','95% 区间'],rows,
                 '估计和区间单位为百分点。按周做移动块重采样；本表区间不用于直接检验两天气层之差。',cols='rYYrrrr')


def supporting_reading(fid):
    if fid=='A01':
        t=read('U02').dropna(subset=['observed_zip_bytes']); q=t.groupby('product').observed_zip_bytes.median()/2**20
        return f'报告版包长中位 {q["reporting"]:.1f} MiB，营销版为 {q["marketing"]:.1f} MiB。两者覆盖年代不同；若为下一批同步估算带宽，先看 A05 的同月配对，再参考本图尾部预留峰值。'
    if fid=='B06':
        t=read('weather-matching').groupby('weather_band')[['edges','paired']].sum()
        missing=t.loc['unmatched']; eligible=t.loc['adverse','edges']+t.loc['other-observed','edges']
        return (f'有天气观测的候选边共 {int(eligible):,} 条；无天气匹配的 {int(missing.edges):,} 条中仍有 {int(missing.paired):,} 条找到异机对照。'
                '因此两种失败要分开记。按天气层给出配对比例，可防止把“没有天气值”和“没有异机对照”当作同一个剔除条件。')
    if fid=='E12':
        t=read('airport-risk').query('arrivals>=10000'); q=pd.qcut(t.arrivals,4,duplicates='drop'); mids=t.groupby(q,observed=True).arr15_pct.median()
        return f'机场等权时，低班量组中位 {mids.iloc[0]:.1f}%，高班量组中位 {mids.iloc[-1]:.1f}%。这不是旅客或航班等权的总体变化；做具体机场排查还要核验有效到港数。'
    if fid=='M07':
        t=read('replay-pairs').query('budget_per_100==50 and efficiency==.7'); n=int((t.risk_vs_uniform<0).sum())
        return f'同口径回放的 {len(t)} 个月里有 {n} 个月风险规则低于均匀规则。面对余量靠近零的月份，优先核对请求、实际放置和不能放置的分钟，不能从均值倒推每月都可实施。'
    return ''
