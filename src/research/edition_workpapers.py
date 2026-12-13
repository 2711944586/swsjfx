"""Additional evidence notebooks for the four experimental reports, from frozen tables."""

from itertools import groupby

import pandas as pd

from .edition_charts import read
from .editorial_appendix import long_table
from .final_report import dec, integer, table
from .publication import tex


DOMAINS = {'temporal': '时间', 'airport': '机场', 'carrier': '承运人', 'joint': '联合'}
EVENTS = {'Christmas': '圣诞节', 'Independence Day': '独立日', 'Thanksgiving': '感恩节'}


def pct(a, b):
    return 100 * a / b if b else float('nan')


def signed(x):
    return f'{x:+.2f}' if pd.notna(x) else '未报告'


def evidence(group, title, headers, rows, note, *paragraphs, second="", breakable=False):
    rows = list(rows)
    if not rows or len(rows) > 24:
        raise ValueError(f'Unsupported evidence layout: {title} ({len(rows)} rows)')
    grid = (long_table(title, headers, rows, note, spacing=1.02, leading=10.5) if breakable
            else table(title, headers, rows, note, compact=True))
    return group, grid, paragraphs, second


def acquisition():
    a = read('U02').query("product=='reporting'")
    for first, last in [(1987, 1999), (2000, 2007), (2008, 2016), (2017, 2026)]:
        g = a[a.year.between(first, last)]
        blocks = [(yr, z, z.dropna(subset=['observed_zip_bytes','csv_bytes'])) for yr,z in g.groupby('year')]
        q = g.dropna(subset=['observed_zip_bytes','csv_bytes']).copy()
        ratio = q.csv_bytes / q.observed_zip_bytes
        light = q.loc[ratio.idxmin()]; heavy = q.loc[ratio.idxmax()]
        extreme=q.assign(multiplier=ratio).nlargest(6,'csv_bytes').sort_values('csv_bytes',ascending=False)
        yield evidence('归档体积与覆盖', f'{first}—{last} 年：档案覆盖与解压负荷',
            ['年份','登记月','已核长度','双长度','ZIP（GiB）','解压倍数'],
            ((str(y),len(z),z.observed_zip_bytes.count(),len(p),dec(z.observed_zip_bytes.sum()/2**30),dec((p.csv_bytes/p.observed_zip_bytes).median())) for y,z,p in blocks),
            'U02 中有 ZIP 字节记录的月份计入已核数。解压倍数取 ZIP 与 CSV 长度均已记录月份的中位数。',
            f'这一组有 {len(g)} 个归档月，{len(q)} 个月同时保留压缩及解压长度。最小解压倍率出现在 {light.month}（{ratio.min():.2f}），最大出现在 {heavy.month}（{ratio.max():.2f}）。倍率对比是逐包的。存储列则把同一年的观测包长累加。',
            '批量复跑之前，应先从双长度列估算解压峰值，再用压缩合计预估归档占用。某年只有少部分月份登记时，年度小计表示手中实际材料，不适合与完整年度直接比较，更不表示该年航班量较低。',
            second=table('按解压占用排序的六个归档月',['月','压缩（MiB）','解压（MiB）','解压倍数'],
                [(r.month,dec(r.observed_zip_bytes/2**20),dec(r.csv_bytes/2**20),dec(r.multiplier)) for r in extreme.itertuples()],
                '实际并行解压需要累加同时处理的包。高倍率不一定对应最大的落盘文件。'))
    t = read('G13').query("status=='passed'").copy(); t['quarter']=pd.PeriodIndex(t.month,freq='M').asfreq('Q').astype(str)
    for first,last in [(2018,2019),(2020,2021),(2022,2023),(2024,2026)]:
        p=t[t.month.str[:4].astype(int).between(first,last)];g=p.groupby('quarter').sum(numeric_only=True)
        cov=100*g.one_to_one/g.reporting_rows; high=cov.idxmax(); low=cov.idxmin()
        case=p[p.quarter.eq(low)].sort_values('month')
        yield evidence('报告版与营销版', f'{first}—{last} 年：计划键的季度去向',
            ['季度','核对月','报告版（万）','一对一（万）','仅报告（万）','仅营销（万）','配对率'],
            ((k,int(p.quarter.eq(k).sum()),*(dec(v/1e4) for v in (r.reporting_rows,r.one_to_one,r.reporting_only,r.marketing_only)),f'{cov[k]:.2f}%') for k,r in g.iterrows()),
            'G13。仅计通过核对的月份。一对一率＝一对一键数／报告版行数。两侧独有键分列统计。',
            f'按季度累计后，{low} 的报告版一对一率最低，为 {cov[low]:.2f}%。{high} 为 {cov[high]:.2f}%。对照两列独有键能进一步看出，最差季度究竟是报告记录更难连接，还是营销版多出一批计划键。',
            '做联表时先以报告版原表为母体。仅在需要营销字段的分析中切到一对一子集，并在结果页报告切换后的覆盖。若季度的覆盖较低，回到月级明细核查哪个产品或月份产生缺口，不按季度均值补行。',
            second=table(f'{low}：最低配对率季度的月度分解',['月份','报告版行数','一对一','多对一类键','报告版重复键'],
                [(r.month,integer(r.reporting_rows),integer(r.one_to_one),integer(r.one_to_many),integer(r.duplicate_reporting_keys)) for r in case.itertuples()],
                '一对一才进入后续行级连接。重复键及非一对一键单独保留。'))
    t=read('F42')
    for y,g in t.groupby(t.month.str[:4]):
        coverage=100*g.t100_common/g.t100_all; error=100*g.absolute_departure_difference/g.t100_common
        bad=g.loc[error.idxmax()]; low=g.loc[coverage.idxmin()]
        yield evidence('外部总量与单位核对', f'{y} 年：T-100 共同键与量差',
            ['月份','共同键','T-100 独有','BTS 独有','共同覆盖','共同支持绝对差'],
            ((r.month,integer(r.common_pairs),integer(r.t100_only_pairs),integer(r.reporting_only_pairs),f'{coverage[k]:.2f}%',f'{error[k]:.2f}%') for k,r in g.iterrows()),
            'F42。覆盖以 T-100 执行数为分母。绝对差比率以共同支持内 T-100 执行数为分母。',
            f'这一年可对读 {len(g)} 个月。{low.month} 的共同覆盖最低，为 {coverage.min():.2f}%。共同支持内绝对差占比最大的是 {bad.month}（{error.max():.2f}%）。一个月的两项极值可能同月，也可能错开。',
            '覆盖回答共同键能解释多大范围，绝对差回答共同范围内两套量值是否接近。在共同覆盖较低的月，先回查城市对或承运人键。覆盖充足但绝对差较大的月，再核对执行量定义。')
    t=read('china-airports-2025').nsmallest(48,'passenger_rank')
    for i in range(0,len(t),16):
        g=t.iloc[i:i+16].copy();g['change']=g.passengers_2025-g.passengers_2024_as_reported; g['ratio']=g.passengers_2025/g.movements_2025
        high=g.loc[g.change.idxmax()]; first=g.iloc[0]
        yield evidence('外部总量与单位核对', f'中国机场：旅客榜第 {i+1}—{i+len(g)} 位的三种规模',
            ['机场','2025 旅客（万）','同比增量（万）','起降（万）','货邮（万吨）'],
            ((r.airport_name,dec(r.passengers_2025/1e4,1),signed(r.change/1e4),dec(r.movements_2025/1e4,1),dec(r.cargo_tonnes_2025/1e4,1)) for r in g.itertuples()),
            'CAAC 年度机场表。同比增量使用公报表中附列的上年旅客量。货邮按重量计，旅客按人次计。',
            f'本组按 2025 旅客量排列，{first.airport_name} 居本组首位。同比绝对增量最大的则是 {high.airport_name}（{signed(high.change/1e4)} 万人次）。用本年规模决定保障资源，与用新增人次决定增配地点，是两种排序。',
            '两座机场即使旅客量相同，起降频次也会随机型与客座率而变化。按架次安排保障时，应沿用起降表的原始计数。')
    t=read('F44').sort_values(['boardings_rank','year'])
    for i in range(0,len(t),12):
        g=t.iloc[i:i+12].copy();g['delta']=g.minutes_rank-g.boardings_rank; r=g.loc[g.delta.abs().idxmax()]
        yield evidence('外部总量与单位核对', f'美国机场：登机名次第 {g.boardings_rank.min()}—{g.boardings_rank.max()} 位的对应量',
            ['年份','机场','登机（万人次）','晚到（万分钟）','客流排名','时长排名','ARR15'],
            ((z.year,z.airport,dec(z.boardings/1e4,1),dec(z.minutes/1e4,1),z.boardings_rank,z.minutes_rank,f'{z.arrival_late_pct:.2f}%') for z in g.itertuples()),
            '2024、2025 年共同机场。登机量与晚到分钟分别按年排名，ARR15 以有效到港为分母。',
            f'{r.year} 年，{r.airport} 登机量排第 {r.boardings_rank} 位，晚到分钟排第 {r.minutes_rank} 位。两种排名相差 {abs(r.delta)} 位，排查客运保障与机坪运行时的优先顺序由此分开。',
            '检查一个港站时，可先用登机量估计服务影响的可能范围，再用航段数、每报告行负担和实际尾部分钟定位运行场景。估算旅客等待时间还需要每班实际载客人数及联程记录。')


def cleanup():
    t=read('month-metrics').copy();t['year']=t.month.str[:4].astype(int)
    for a,b in [(1987,1989),(2000,2004),(2005,2009),(2010,2014),(2015,2019),(2020,2026)]:
        g=t[t.year.between(a,b)].groupby('year').sum(numeric_only=True)
        rate=100*g.tail_missing/g.records; gap=100*(g.records-g.arrivals)/g.records
        z=t[t.year.between(a,b)].assign(share=lambda m:100*(m.records-m.arrivals)/m.records).nlargest(6,'share')
        yield evidence('预处理后的分母轨迹',f'{a}—{b} 年：报告、到港与机尾支持',
            ['年','报告（万）','有效到港（万）','取消（万）','缺到港字段（万）','缺尾号率','双时钟（万）'],
            ((y,dec(r.records/1e4),dec(r.arrivals/1e4),dec(r.cancellations/1e4),dec(r.arrival_missing/1e4),f'{rate[y]:.2f}%',dec(r.dual_observed/1e4)) for y,r in g.iterrows()),
            'month-metrics 按实际覆盖月份汇总。缺尾号率以全部报告为分母，单独计算。',
            f'{gap.idxmax()} 年有 {gap.max():.2f}% 的报告未计入有效到港，为本期最高值。缺尾号率在 {rate.idxmax()} 年达到峰值，约为 {rate.max():.2f}%。',
            f'逐月看，{z.iloc[0].month} 的分母差距最大，当月有 {integer(z.iloc[0].cancellations)} 班取消、{integer(z.iloc[0].diversions)} 班备降。',
            second=table('报告至有效到港分母落差最大的六个月',['月','分母落差','取消（万）','备降（万）','字段缺测（万）'],
                [(r.month,f'{r.share:.2f}%',dec(r.cancellations/1e4),dec(r.diversions/1e4),dec(r.arrival_missing/1e4)) for r in z.itertuples()],
                '以航段报告为起点定位窗口。取消、备降及缺到港字段的定义见本册预处理流程。'))
    t=read('turn-airport-month.parquet')
    for a,b in [('2024-01','2024-12'),('2025-01','2025-06'),('2025-07','2025-12'),('2026-01','2026-09')]:
        g=t[t.month.between(a,b)].groupby('month')[['edges','paired','short_edges','prior_late','subsequent_late']].sum()
        pr=100*g.paired/g.edges; short=100*g.short_edges/g.edges; cand=g.edges.idxmax(); best=pr.idxmax()
        airport=t[(t.month==cand)&t.iata.notna()].groupby('iata')[['edges','paired','short_edges']].sum().nlargest(6,'edges')
        yield evidence('周转候选与可比支路',f'{a} 至 {b}：同机入样与异机配对',
            ['月','候选边（万）','已配对（万）','已配比例','短间隔比重','前序晚点（万）','后序晚点（万）'],
            ((m,dec(r.edges/1e4),dec(r.paired/1e4),f'{pr[m]:.2f}%',f'{short[m]:.2f}%',dec(r.prior_late/1e4),dec(r.subsequent_late/1e4)) for m,r in g.iterrows()),
            'turn-airport-month。同一月机场合计。短间隔与已配对均以候选边为分母。',
            f'{cand} 有 {integer(g.loc[cand,"edges"])} 条候选连接，居本期首位。{best} 的异机配对率最高，达到 {pr[best]:.2f}%。短间隔占比从 {short.idxmin()} 的 {short.min():.2f}% 到 {short.idxmax()} 的 {short.max():.2f}%，相差 {short.max()-short.min():.2f} 个百分点。',
            f'{cand} 候选量居前的六座机场合计占当月候选量的 {pct(airport.edges.sum(),g.loc[cand,"edges"]):.2f}%。其中 {airport.index[0]} 有 {integer(airport.iloc[0].edges-airport.iloc[0].paired)} 条连接缺少异机参照，可按时段与周转间隔进一步排查。',
            second=table(f'{cand}：候选量居前六机场',['机场','候选边','已配对','短间隔比重','配对率'],
                [(k,integer(r.edges),integer(r.paired),f'{pct(r.short_edges,r.edges):.2f}%',f'{pct(r.paired,r.edges):.2f}%') for k,r in airport.iterrows()],
                '按候选边数定位支配汇总的大机场。比率以机场自身的候选边数计算。'))
    t=read('weather-matching'); names={'adverse':'不利天气','other-observed':'其他有观测','unmatched':'无可用匹配'}
    for mode,g in t.groupby('weather_band'):
        g=g.sort_values('edges',ascending=False); top=g.iloc[0]; portion=pct(g.paired.sum(),g.edges.sum()); gap=g.assign(unpaired=g.edges-g.paired).nlargest(4,'unpaired')
        yield evidence('气象与时钟观测支持',f'{names[mode]}：天气和异机条件分别核验',
            ['机场','候选边','已配异机','未配异机','异机配对率'],
            ((r.iata,integer(r.edges),integer(r.paired),integer(r.edges-r.paired),f'{pct(r.paired,r.edges):.2f}%') for r in g.itertuples()),
            'weather-matching。12 机场对读。这里的匹配比例指异机对照，不表示天气覆盖率。',
            f'本层合计 {integer(g.edges.sum())} 条边，异机配对率 {portion:.2f}%。候选量居首的 {top.iata} 单站有 {integer(top.edges)} 条。因此汇总率主要反映候选贡献较高的机场，各机场的配对率另列。',
            '对每条候选连接分别登记天气观测与异机配对状态。缺少天气记录而有可比飞机的连接仍可进入总体对照。',
            second=table('本天气层未配对边的集中程度',['机场','未配对数','占本层未配对'],
                [(r.iata,integer(r.unpaired),f'{pct(r.unpaired,(g.edges-g.paired).sum()):.2f}%') for r in gap.itertuples()],
                '按未配对总量排列，与上表的候选边总量是不同的核查队列。'))
    t=read('weekday-hour.parquet').query('year>=2024')
    for a,b,title in [(0,7,'凌晨至早班'),(8,15,'日间'),(16,23,'晚间')]:
        h=t[t.hour.between(a,b)]; g=h.groupby('hour').sum(numeric_only=True); overlap=100*g.dep_observed/g.records; arrivals=100*g.arrivals/g.records
        byday=h.groupby('weekday')[['records','dep_observed','arrivals']].sum()
        yield evidence('气象与时钟观测支持',f'{title}：起飞字段与到港结局的两套支持',
            ['计划离港当地时','报告（万）','有效起飞（万）','有效到港（万）','起飞支持率','到港支持率'],
            ((f'{h:02d}:00',*(dec(v/1e4) for v in (r.records,r.dep_observed,r.arrivals)),f'{overlap[h]:.2f}%',f'{arrivals[h]:.2f}%') for h,r in g.iterrows()),
            'weekday-hour。2024 年 1 月至 2026 年 9 月。两种支持率均除以报告行。双端观测量按航段取交集。',
            f'{title}到港支持率最低的格为 {arrivals.idxmin():02d}:00（{arrivals.min():.2f}%）。起飞支持率最低的格为 {overlap.idxmin():02d}:00（{overlap.min():.2f}%）。覆盖率差反映两端可观测班次的差别。',
            '准备日内恢复分析时，取同一航段上两类结局皆可观测的集合，再检查状态和跨午夜处理。单独画起飞率、到港率则可以使用各自分母。',
            second=table('同一时段按星期汇总的支持量',['星期编码','报告（万）','起飞支持率','到港支持率'],
                [(k,dec(r.records/1e4),f'{pct(r.dep_observed,r.records):.2f}%',f'{pct(r.arrivals,r.records):.2f}%') for k,r in byday.iterrows()],
                '星期编码 1 至 7 对应周一至周日。此表用实际报告量加权，不平均小时百分率。'))


def descriptive():
    t=read('month-metrics').copy();t['year']=t.month.str[:4].astype(int)
    q=read('delay-moments').set_index('year')
    for a,b in [(1987,2004),(2005,2014),(2015,2026)]:
        g=t[t.year.between(a,b)].groupby('year')[['arrivals','late15','late60','late180','late_minutes']].sum().join(q[['p95','p999']]); long=100*g.late180/g.arrivals
        top=g.late_minutes.idxmax(); maxlong=long.idxmax()
        yield evidence('分布与尾部',f'{a}—{b} 年：同一分母下的尾部阈值与分位数',
            ['年','有效到港（万）','≥15 分','≥60 分','≥180 分','P95（分）','P99.9（分）'],
            ((y,dec(r.arrivals/1e4),*(f'{pct(v,r.arrivals):.2f}%' for v in (r.late15,r.late60,r.late180)),dec(r.p95,0),dec(r.p999,0)) for y,r in g.iterrows()),
            'month-metrics、delay-moments。阈值率均除以各年有效到港。缺月不补。年度分位直接来自频数分布，不平均月分位。',
            f'这一组累计晚到分钟最高的年份是 {top} 年。重尾率峰值则在 {maxlong} 年，至少晚 180 分钟的比例为 {long.max():.2f}%。总分钟跟班量有关，重尾率更适合衡量在相同有效到港规模下需要关注多少极端尾部。',
            '如果 ARR15 相近但 P99.9 变化很大，优先把分钟审计转向少数大事件。若 P95 也沿同方向变化，再核查是否是更普遍的日常排班问题。年际比较只对本年已覆盖月份成立。')
    for k,g in read('calendar-pairs').query('offset==0').groupby('event'):
        effect=read('calendar-effects').query('event==@k and offset==0').iloc[0]; g=g.sort_values('year'); lo=g.loc[g.arrivals_diff_pp.idxmin()]
        yield evidence('日历配对与日内变化',f'{EVENTS[k]}当天：配对结果逐年展开',
            ['年','事件有效到港','参照有效到港','事件晚到','参照晚到','ARR15 差（点）'],
            ((r.year,integer(r.observations),integer(r.control_arrivals),integer(r.exposed),integer(r.unexposed),signed(r.arrivals_diff_pp)) for r in g.itertuples()),
            'calendar-pairs。offset=0，参照为前后一周同星期。事件和参照各用自身有效到港分母。',
            f'总体差为 {signed(effect.effect_pp)} 点。{g.arrivals_diff_pp.lt(0).sum()} 个年度点估计为负，最负的是 {lo.year} 年（{signed(lo.arrivals_diff_pp)} 点）。图 P09 展示的是总体估计及按年重采样区间，表中保留的是年度组成。',
            f'同时考虑三个节日的多个相对日时，当天的 Holm 校正值为 {effect.p_holm:.3f}。跨年一致性和多重性约束是两件事。客流、排班和天气仍可能共同变化，适合把较明显的年作为运行复盘案例。')
    t=read('airport-risk').nlargest(45,'late_minutes')
    for i in range(0,len(t),15):
        g=t.iloc[i:i+15].copy(); low=g.loc[g.minutes_per_report.idxmin()]; high=g.loc[g.minutes_per_report.idxmax()]
        yield evidence('机场与网络位置',f'累计延误负担第 {i+1}—{i+len(g)} 位：总量与单位负担',
            ['机场','报告行（万）','晚到（万分钟）','ARR15','ARR60','分钟／行','同期差（点）'],
            ((r.airport,dec(r.records/1e4),dec(r.late_minutes/1e4),f'{r.arr15_pct:.2f}%',f'{r.arr60_pct:.2f}%',dec(r.minutes_per_report),signed(r.diff_pp)) for r in g.itertuples()),
            'airport-risk。机场风险和尾部率以有效到港为分母，每报告行分钟另使用报告行。同期差是估计值，非跨行显著性检验。',
            f'本组高低单位负担分别是 {high.airport}（{high.minutes_per_report:.2f} 分钟／行）和 {low.airport}（{low.minutes_per_report:.2f} 分钟／行）。两者处在临近的总量区间，却有不同的平均负担，进一步核查时段与航司构成比继续放大总量榜更有用。',
            '机场规模较大时，ARR15 的小幅波动也可能对应大量分钟。规模近似时，再用 ARR60 与每报告行负担找最需要复盘的单元。同期差应与图 P17 的区间或源表的多重性结果一同读。')
    t=read('network-year').sort_values('year')
    for g in (t.iloc[:15],t.iloc[15:]):
        peak=g.loc[g.density.idxmax()]; first=g.iloc[0]; last=g.iloc[-1]
        yield evidence('机场与网络位置',f'{first.year}—{last.year} 年：连接、密度与流量集中度',
            ['年','机场','有向边','密度','互惠率','航线班量 HHI','延误 Gini'],
            ((r.year,integer(r.nodes),integer(r.edges),f'{100*r.density:.2f}%',f'{100*r.reciprocity:.2f}%',dec(r.route_volume_hhi,5),dec(r.route_delay_gini,3)) for r in g.itertuples()),
            'network-year。机场和航线为各年有记录的聚合观察，有向密度用可能有向边数标准化。HHI、Gini 为分布指标。',
            f'本段密度峰值在 {peak.year} 年，为 {100*peak.density:.2f}%。末期边数为 {integer(last.edges)}，期初为 {integer(first.edges)}。随节点进入样本，可能边数比实际边数增长更快，实际航线增加时，网络密度仍可能下降。',
            '班量集中度比较航班在路线间的分配，延误 Gini 比较负担的不均匀程度。两者同时变化时，再按起讫方向检查班量和延误分钟。')
    t=read('weekday-hour.parquet').query('year>=2024')
    for a, b in [(0, 11), (12, 23)]:
        g = t[t.hour.between(a, b)].groupby('hour').sum(numeric_only=True)
        arr, dep = 100 * g.late15 / g.arrivals, 100 * g.dep_late15 / g.dep_observed
        peak = (f'本时段到港率峰值为 {arr.idxmax():02d}:00（{arr.max():.2f}%），'
                f'起飞率峰值为 {dep.idxmax():02d}:00（{dep.max():.2f}%）。')
        yield evidence('日内放行与到港结果',f'{a:02d}:00—{b:02d}:00：同一计划时段的晚点率与尾部',
            ['当地计划离港','有效到港（万）','ARR15','ARR60','有效起飞（万）','起飞晚点率'],
            ((f'{h:02d}:00',dec(r.arrivals/1e4),f'{arr[h]:.2f}%',f'{pct(r.late60,r.arrivals):.2f}%',dec(r.dep_observed/1e4),f'{dep[h]:.2f}%') for h,r in g.iterrows()),
            'weekday-hour，2024 年 1 月至 2026 年 9 月。按当地计划起飞小时分组。' + peak,
            *(['判断晚间高值是否连续出现，可以在图 P08 按星期查看。估计同一航段追回的分钟，需要同时有起飞与到港结局，再按出发机场和计划间隔比较。'] if a == 0 else []))


def inference():
    full=read('model-month')
    for domain,label in DOMAINS.items():
        g=full.query('domain==@domain and fraction==.1'); a=g[g.rule.eq('gradient')].set_index('month'); b=g[g.rule.eq('volume')].set_index('month'); delta=a.coverage-b.coverage
        yield evidence('席位固定后的逐月表现',f'{label}留出：前 10% 审核席位的逐月账',
            ['月','发行','席位','缺结局','梯度覆盖','按量覆盖','差（点）'],
            ((m,integer(r.issued),integer(r.selected),integer(r.selected-r.selected_observed),f'{r.coverage:.2f}%',f'{b.loc[m,"coverage"]:.2f}%',signed(delta[m])) for m,r in a.iterrows()),
            'model-month。梯度规则的席位及未观测数。基准为按量。覆盖以当月可观测晚点分钟为基础。',
            f'梯度相对按量在 {delta.gt(0).sum()}／{len(delta)} 个月覆盖较高，最弱月 {delta.idxmin()} 为 {signed(delta.min())} 点。{integer((a.selected-a.selected_observed).sum())} 个入选场景缺少观测结果，按原有席位保留。',
            '席位保持固定时，月内差才是规则之间的直接比较。跨域更换候选集合后，绝对覆盖率不再具有相同基准。将最低月定位到同域同窗，再检查新机场或新承运人的候选构成。')
    g=read('model-effects'); rules={'gradient':'梯度提升','ridge':'岭回归','historic_minutes':'历史分钟'}
    for quota,x in g.groupby('fraction'):
        best=x.loc[x.delta_pp.idxmax()]; low=x.loc[x.delta_pp.idxmin()]
        yield evidence('名额变化与概率检查',f'前 {quota:.0%} 审核名额：四种留出与三条规则',
            ['留出域','规则','月份','胜出月','平均差（点）','区间下限','区间上限'],
            ((DOMAINS[r.domain],rules[r.rule],r.months,r.win_months,signed(r.delta_pp),signed(r.lo_pp),signed(r.hi_pp)) for r in x.itertuples()),
            'model-effects。比较同一域、同一名额下相对按量的覆盖率差。区间按月份重采样。',
            f'这个名额下，点估计最高的是{DOMAINS[best.domain]}留出的{rules[best.rule]}（{signed(best.delta_pp)} 点），最低的是{DOMAINS[low.domain]}留出的{rules[low.rule]}（{signed(low.delta_pp)} 点）。各档名额分别比较。',
            '同一规则若覆盖均值靠前但多月未胜，应先检查月度风险波动与跨域构成。名额小的应用更在意前端稳定性。名额扩大后，审查成本上升，也需要并看未能取得结局的席位。')
    t=read('model-reliability')
    for domain in ('temporal','joint'):
        g=t.query("domain==@domain and rule in ['gradient','volume_probability']").copy(); g['signed_gap']=g.mean_score-g.observed_rate; r=g.loc[g.signed_gap.abs().idxmax()]
        yield evidence('名额变化与概率检查',f'{DOMAINS[domain]}留出：校准分箱中预测与实测的差',
            ['模型','箱','数量','平均预测','实测频率','预测减实测'],
            (({'gradient':'梯度提升','volume_probability':'按量概率'}[z.rule],z.bin,integer(z.n),dec(z.mean_score,3),dec(z.observed_rate,3),signed(z.signed_gap*100)) for z in g.itertuples()),
            'model-reliability。展示梯度与按量的概率分箱。概率列为 0—1，差列为百分点。',
            f'{DOMAINS[domain]}留出内，两条规则的最大绝对箱差为 {abs(r.signed_gap)*100:.2f} 点。偏差涉及的场景数可从相应的分箱频数查得。',
            '资源排查按相对顺序，解释“某类航班有多大风险”则需要概率与实测频率相符。拿校准表时先读箱内样本量，避免把小箱极值当成普遍偏差。换机场域或换承运人域后重新监测高分段。')
    t=read('replay-pairs').query('efficiency==.7')
    for budget,g in t.groupby('budget_per_100'):
        lo=g.loc[g.risk_vs_uniform.idxmin()]; hi=g.loc[g.risk_vs_uniform.idxmax()]
        yield evidence('回放预算、容量与放置',f'{budget:g} 分钟／百边：等投入下的三规则月账',
            ['月','风险','均匀','按量','风险减均匀','风险减按量'],
            ((r.month,dec(r.risk),dec(r.uniform),dec(r.volume),signed(r.risk_vs_uniform),signed(r.risk_vs_volume)) for r in g.itertuples()),
            'replay-pairs。效率固定 0.70，各值均为代理分钟／百实际投入分钟。',
            f'风险相对均匀的月均差为 {signed(g.risk_vs_uniform.mean())}。{lo.month} 最小（{signed(lo.risk_vs_uniform)}），{hi.month} 最大（{signed(hi.risk_vs_uniform)}）。换按量作参照时，均差为 {signed(g.risk_vs_volume.mean())}。',
            '同一预算下，比较三种规则各自吸收的总分钟数。调高预算后，再看每投入一分钟能多吸收多少延误，同时记录新增投入占用的机位和机组时间。')
    t=read('replay-capacity-rebuilt').query('efficiency==.7')
    for cap,g in t.groupby('cap_pct'):
        m=g[g.strategy.eq('mean_proxy')].set_index('month'); lower=g[g.strategy.eq('lower_proxy')].set_index('month'); diff=lower.proxy_per_100-m.proxy_per_100; u=m.spent_pct.idxmin()
        yield evidence('回放预算、容量与放置',f'局部容量 {cap:g}%：请求、实际投入与两个打分规则',
            ['月','请求分钟','实际分钟','投入率','均值代理','保守代理','保守减均值'],
            ((z,integer(r.requested),integer(r.inserted),f'{r.spent_pct:.2f}%',dec(r.proxy_per_100),dec(lower.loc[z,'proxy_per_100']),signed(diff[z])) for z,r in m.iterrows()),
            'replay-capacity-rebuilt。效率 0.70。请求、实际、投入率列为均值打分规则，末三列单位为代理分钟／百实际投入分钟。',
            f'容量上限为 {cap:g}% 时，均值规则的最低投入率为 {m.spent_pct.min():.2f}%。保守方案在 {diff.gt(0).sum()} 个月略占优势，差额最大值为 {signed(diff.max())}，出现在 {diff.idxmax()}。', breakable=True)


def supplement(volume, title='专题复算与分组对照'):
    generator = {1:acquisition,2:cleanup,3:descriptive,4:inference}[volume]
    opener = r'\ContinuedChapter' if volume in (1, 3) else r'\chapter'
    chunks = []
    if volume in (1, 3):
        chunks.append(r'\Needspace{50mm}')
    chunks.append(opener+'{'+tex(title)+'}')
    # Keep the full time-series evidence, with targeted examples of extreme months.
    # Repeated subgroup grids can be recovered from the frozen source tables.
    secondary_examples = {1: {0, 5}, 2: {0, 5, 6, 10, 12, 15}, 3: set(), 4: set()}
    summarized = {
        1: {}, 2: {},
        3: {4: ('独立日当天', 'calendar-pairs'),
            7: ('累计延误负担第 16—30 位', 'airport-risk'),
            8: ('累计延误负担第 31—45 位', 'airport-risk')},
        4: {1: ('机场留出（前 10%）', 'model-month'),
            2: ('承运人留出（前 10%）', 'model-month'),
            9: ('50 分钟／百边，效率 0.70', 'replay-pairs'),
            11: ('200 分钟／百边，效率 0.70', 'replay-pairs')},
    }
    sources = {
        1: 'U02、报告与营销版匹配账及机场外部参照源表',
        2: '年度状态、周转候选、气象及本地时钟的冻结源表',
        3: '节日配对与机场负担的冻结源表，见本册图注及线上图录',
        4: 'model-month、model-effects、model-reliability、replay-pairs、replay-capacity-rebuilt',
    }
    chunks.append(r'\BodyCols{'+tex('本章集中列示核心复算结果与代表性分组，其余分组的主要发现以文字概括。完整数据可通过'+sources[volume]+'核对。')+'}')
    index = 0
    for group, items in groupby(generator(), key=lambda p:p[0]):
        chunks.append(r'\section{'+tex(group)+'}')
        for _, grid, paragraphs, second in items:
            if index in summarized[volume]:
                label, source = summarized[volume][index]
                finding = paragraphs[0].replace('表中保留的是年度组成。', '年度组成可由源表逐年核对。')
                chunks.append(r'\BodyCols{\textbf{'+tex(label)+'}。'+tex(finding+' 详见 '+source+'。')+'}')
            else:
                chunks.append(grid)
                if paragraphs:
                    chunks.append(r'\SideReading{'+r'\par '.join(tex(p) for p in paragraphs)+'}')
                if index in secondary_examples[volume] and second:
                    chunks.append(second)
            index += 1
    return '\n'.join(chunks)
