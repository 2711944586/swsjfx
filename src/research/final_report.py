"""Build and audit the expanded fifth PDF without rewriting the four experiments."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import shutil
import subprocess

import fitz
import pandas as pd

from src.project_paths import PUBLICATION, REPORTS, REPORT_NAMES
from src.report_cover import TEAM
from .common import AUDIT, OUTPUT, ROOT, TABLES, dump, fingerprint, load, relative
from .final_charts import DOM, EVENT, RULE, build_charts, read
from .publication import references, tex


BUILD_DIR = OUTPUT / 'final'
STEM = 'final-report'
EXPERIMENTS = [REPORTS / (name + '.pdf') for name in REPORT_NAMES[:4]]
TARGET = REPORTS / (REPORT_NAMES[4] + '.pdf')
MODULE = Path(__file__).resolve()


def integer(v):
    return '未报告' if pd.isna(v) else f'{int(v):,}'


def dec(v, digits=2):
    return '未报告' if pd.isna(v) else f'{v:,.{digits}f}'


def ci(lo, hi):
    return f'[{dec(lo)}, {dec(hi)}]'


def command(name, value):
    return '\\expandafter\\def\\csname '+name+'\\endcsname{'+value+'}\n'


def table(title, headers, rows, note, left=1, cols=None, *, compact=False):
    col = '@{}' + (cols or ('Y'*left + 'r'*(len(headers)-left))) + '@{}'
    entries = [' & '.join(r'\textbf{'+tex(item)+'}' for item in headers)+r'\\\midrule']
    for row in rows:
        if len(row) != len(headers):
            raise ValueError(f'Wrong number of cells in {title}: {row}')
        entries.append(' & '.join(tex(item) for item in row)+r'\\')
    leading = r'\fontsize{9.5bp}{12bp}\selectfont\renewcommand{\arraystretch}{1.06}' if compact else r'\fontsize{11bp}{15bp}\selectfont'
    return '\n'.join([
        r'\par\medskip\noindent\begin{minipage}{\linewidth}',
        r'\captionof{table}{'+tex(title)+'}',leading,
        r'\begin{tabularx}{\linewidth}{'+col+'}',r'\toprule',*entries,
        r'\bottomrule\end{tabularx}',r'\ReportNote{'+tex(note)+'}',r'\end{minipage}\par\medskip'])


def declarations(plates):
    m=read('month-metrics'); sums=m.select_dtypes('number').sum()
    turn=read('turn-effects').query("design == 'all'").set_index('contrast')
    g=read('model-effects').query("domain=='temporal' and rule=='gradient' and fraction==.1").iloc[0]
    ap=read('model-classification').query("domain=='temporal' and rule=='gradient'").iloc[0].ap
    r=read('replay-effects').query("budget==50 and efficiency==.7 and contrast=='risk_vs_uniform'").iloc[0]
    cn=load(AUDIT/'china-summary.json'); workbook=load(AUDIT/'china-attachments.json')['airport_workbook']
    airports=read('airport-risk').sort_values('late_minutes',ascending=False)
    receipt=load(AUDIT/'scan.json')
    if (m.month.nunique(),sums.records) != (receipt['partition_count'],receipt['reporting_records']):
        raise ValueError('Frozen report totals differ from the scan receipt')
    values={
        'NMonths':m.month.nunique(),'NRecords':integer(sums.records),'NArrivals':integer(sums.arrivals),
        'NLate':integer(sums.late15),'ArrRate':dec(100*sums.late15/sums.arrivals),
        'CancelRate':dec(100*sums.cancellations/sums.records,3),'NEdges':integer(turn.loc['excess','edges']),
        'SameDiff':dec(turn.loc['same','effect_pp']),'OtherDiff':dec(turn.loc['other','effect_pp']),
        'TurnEffect':dec(turn.loc['excess','effect_pp']),'TurnCI':ci(*turn.loc['excess',['lo','hi']]),
        'ModelEffect':dec(g.delta_pp),'ModelCI':ci(g.lo_pp,g.hi_pp),'ModelAP':dec(ap,4),
        'ReplayEffect':dec(r.effect),'ReplayCI':ci(r.lo,r.hi),'ChinaNormal':dec(cn['normal_rate_pct']),
        'ChinaDelay':dec(cn['mean_delay_minutes'],0),'ChinaPassengers':integer(workbook['reported_totals']['passengers_2025']),
        'TopAirport':airports.airport.iloc[0],'TopMinutes':dec(airports.late_minutes.iloc[0]/1e6,1),
        'TopShare':dec(100*airports.late_minutes.head(10).sum()/airports.late_minutes.sum(),1),
        'SnapshotID':receipt['frozen_snapshot'],
    }
    out=[command(k,tex(v)) for k,v in values.items()]
    team = '\n'.join(' & '.join(tex(v) for v in row)+r'\\' for row in TEAM)
    out.append(command('StudyTeam', team or r'\multicolumn{3}{@{}l}{公开阅读版}\\'))
    for ident,p in sorted(plates.items()):
        out.extend([command('Title'+ident,tex(p.title)),command('Note'+ident,tex(p.note))])
    return ''.join(out), values


def body_tables():
    m=read('month-metrics'); s=m.select_dtypes('number').sum()
    a=read('airport-risk'); t=read('turn-effects'); e=read('replay-effects')
    yield 'EvidenceChain',table('四步分析的结果与现场复核事项',['分析步骤','统计结果','现场复核'],[
        ('航段描述','累计分钟与条件晚点率','高负担时段的保障需求'),('周转配对','同机相对异机的额外关联','换机及地面作业记录'),
        ('名单排序','固定名额下的分钟覆盖率','新增发现与审核耗时'),('配置回放','等额投入下的代理吸收量','起飞改善与资源成本')], '按航段、周转连接、月度场景和投入分钟依次汇总。',3)
    states=['arrivals','cancellations','diversions','arrival_missing','status_conflict','bad_status']
    yield 'States',table('全期互斥状态账',['状态','报告条数','占全部（%）'],[
        (label,integer(s[k]),dec(100*s[k]/s.records,4)) for k,label in zip(states,
            ['有效正常到港','取消','备降','缺到港','状态冲突','状态异常'])], '来源：月度汇总表，逐月分区闭合。')
    recent=m[m.month.ge('2021-01')].groupby(m.month.str[:4]).sum(numeric_only=True)
    yield 'Recent',table('近期描述统计的年度分母',['年份','报告行','有效到港','ARR15（%）','取消（%）'],[
        (str(y)+('（1 至 9 月）' if y=='2026' else ''),integer(d.records),integer(d.arrivals),
         dec(100*d.late15/d.arrivals),dec(100*d.cancellations/d.records)) for y,d in recent.iterrows()], '先合并频数，再求比率。')
    yield 'Decompose',table('年度差与构成项',['年份对','共同格','原始差','标准化差','构成差'],[
        (f'{d.year_a} / {d.year_b}',integer(d.common_carrier_months),dec(d.raw_diff_pp),dec(d.standardized_pp),dec(d.mix_pp))
        for d in read('F06').itertuples()], '单位：百分点。2025／2026 为 1 至 9 月。')
    tail=read('delay-frequency.parquet')
    thresholds=(15,60,180,420)
    yield 'TailThresholds',table('同一分母下的各阈值超越率',
        ['年份','有效到港',*(f'≥{n} 分钟' for n in thresholds)], [
        (year,integer(d.arrivals.sum()),*(dec(100*d.loc[d.arrival_minutes.ge(n),'arrivals'].sum()/d.arrivals.sum(),3)
         for n in thresholds)) for year,d in tail[tail.year.isin([2004,2019,2025])].groupby('year')],
        '各率为百分比；超过绘图上限的记录仍纳入。')
    yield 'AirportTop',table('总负担前六机场的三种指标',['机场','到港次数','晚到（百万分钟）','ARR15（%）','分钟／报告行'],[
        (d.airport,integer(d.arrivals),dec(d.late_minutes/1e6),dec(d.arr15_pct),dec(d.minutes_per_report)) for d in a.head(6).itertuples()], '2024 年 1 月至 2026 年 9 月。')
    roles={'same':'同机差','other':'异机差','excess':'两差之差'}
    yield 'TurnMain',table('总体匹配周转结果',['量','可配边','周数','差（百分点）','95% 区间'],[
        (roles[d.contrast],integer(d.edges),d.weeks,dec(d.effect_pp),ci(d.lo,d.hi)) for d in t[t.design.eq('all')].itertuples()], '三项估计共用同一组配对记录。')
    yield 'TurnContracts',table('衔接字段与不满足时的处理',['核查项','入样要求','失败后的处理'],[
        ('机尾','非缺失、先后相同','仅保留航段描述'),('机场','前序到港等于后序起飞','不建立同机边'),
        ('时间','计划周转 20 至 240 分钟','不进入主间隔样本'),('对照','同期同站、异机且有效','不进入配对率差')], '同机与异机是两条结局路径。',3)
    model=load(AUDIT/'model.json')
    yield 'Domains',table('各测试域发行与结局量',['测试域','训练行','发行候选','有结局','未解决'],[
        (DOM[d['domain']],integer(d['training_rows']),integer(d['issued_rows']),integer(d['observed_rows']),
         integer(d['issued_rows']-d['observed_rows'])) for d in model['domains']], '单元为机场×承运人×时段×月；非独立航班。')
    yield 'Features',table('发行特征与数据时间',['特征族','取值时点','处理方式'],[
        ('历史量与单位晚起飞分钟','目标月前 2 月','至少 50 条报告；对数变换'),('近季单位分钟','目标月前 3 月','缺失标记；回退至前 2 月'),
        ('同期单位分钟','目标月前 12 月','缺失标记；回退至前 2 月'),('月份与时段','发行时可知','周期正弦与余弦')], '目标月的真实分钟只用于留出结局。',3)
    yield 'Classification',table('时间留出域的分类指标',['规则','有结局候选','正类','平均精确率','布赖尔分数'],[
        (RULE[d.rule],integer(d.n),integer(d.positives),dec(d.ap,4),dec(d.brier,4))
        for d in read('model-classification').query("domain=='temporal'").itertuples()],
        '平均精确率衡量排序，布赖尔分数为概率与结局的均方误差（越小越好）。')
    yield 'Regression',table('时间留出域的分钟预测误差',['规则','候选数','MAE','RMSE','R²'],[
        (RULE[d.rule],integer(d.n),dec(d.mae,0),dec(d.rmse,0),dec(d.r2,3))
        for d in read('model-regression').query("domain=='temporal'").itertuples()], '误差以分钟计。评价只使用发行且结局有观测的场景。')
    yield 'ReplayMain',table('固定预算的两项配对差',['对照','回放月数','月均差','95% 区间','负差月数'],[
        ('风险减均匀' if d.contrast.endswith('uniform') else '风险减按量',d.months,dec(d.effect),ci(d.lo,d.hi),d.negative_months)
        for d in e.query('budget == 50 and efficiency == .7').itertuples()], '单位：代理分钟／百实际投入分钟；三个月块重采样。')
    yield 'Crosswalk',table('来源匹配层级',['来源','可以核验','观察单位'],[
        ('BTS 营销版','计划键一对一及独有量','计划航段'),('T-100','共同键执行量','承运人及有向机场对（月）'),('FAA / OPSNET','人次规模、机场月运行','机场年或机场月'),
        ('NOAA','站点观测与近邻事件','站点及观测时刻'),('CAAC','机场年规模与全国正常率','机场年或全国年度')], '各来源按原始统计单位核对。',3)
    yield 'Decision',table('可执行的两阶段复核',['阶段','需锁定的输入','主要回收指标'],[
        ('影子排序','发布日期、候选、名额与基线','覆盖、未解决率、审核工作量'),('等预算试验','预算、容量、规则、例外条件','运营分钟、完成率、机队及旅客代价'),
        ('退出与复盘','异常事件、口径变更、冻结日志','实际投入、失配原因、改规则前后差')], '试点方案按月留存现场记录，分别评价审核与配置。',3)


def appendix_tables(plates, snapshot, *, extra_ids=(), renderer=table, section_groups=None):
    m=read('month-metrics')
    g=m.groupby(m.month.str[:4]).agg(months=('month','size'),records=('records','sum'),
                arrivals=('arrivals','sum'),late=('late15','sum'),cancel=('cancellations','sum'))
    items=[]

    def add(title, lead, headers, rows, note, left=1, cols=None):
        items.append((title,lead,renderer(title,headers,rows,note,left,cols)))

    for a,b in [(1987,2011),(2012,2026)]:
        add(f'{a} 至 {b} 年度状态对账','报告行和有效到港各自合计；只列已取得的自然年。',
            ['年度','月数','报告行','有效到港','晚到 15+','取消'],[
                (y,d.months,integer(d.records),integer(d.arrivals),integer(d.late),integer(d.cancel))
                for y,d in g.loc[str(a):str(b)].iterrows()], '月数少于 12 为部分年度。未取得中的 1990 至 1999 年不插零。')
    z=read('delay-moments').query('2000 <= year <= 2025');
    for a,b in [(2000,2012),(2013,2025)]:
        add(f'{a} 至 {b} 年到港延误分位数','按有效正常到港计数，未舍去提前到港的负值。',
            ['年度','有效到港','P50','P90','P95','P99','P99.9'],[(d.year,integer(d.arrivals),dec(d.p50,0),dec(d.p90,0),
                dec(d.p95,0),dec(d.p99,0),dec(d.p999,0)) for d in z.query('@a <= year <= @b').itertuples()],
            '分位数单位为分钟。P99.9 是分布的第 99.9 百分位。')
    t=read('calendar-effects')
    add('节日配对与多重比较','三组事件共 15 个假设；公布完整校正结果。',
        ['节日','相对日','当日组到港','差（百分点）','95% 区间','Holm p'],[
            (EVENT[d.event],d.offset,integer(d.arrivals),dec(d.effect_pp),ci(d.lo,d.hi),dec(d.p_holm,4)) for d in t.itertuples()],
        '2010 至 2025 年按年等权配对。区间按单项比较计算，多重检验结果另列校正后的概率。')
    t=read('airport-risk').head(22)
    add('高负担机场的同期参照','取总分钟前 22，保留同周比较、到港支持与 BY 校正。',
        ['机场','有效到港','ARR15（%）','同期差','95% 区间','BY p'],[
            (d.airport,integer(d.arrivals),dec(d.arr15_pct),dec(d.diff_pp),ci(d.lo,d.hi),dec(d.p_by,4)) for d in t.itertuples()],
        '同期差单位为百分点；检验族为全部达到样本门槛的机场。')
    t=read('carrier-standardized')
    add('承运人的共同支持与标准化','共同样本和全样本均保留，防止只看率不看支持。',
        ['承运人','全样本到港','共同到港','全样本率','共同率','标准率'],[
            (d.code,integer(d.full_arrivals),integer(d.arrivals),dec(d.observed_full_pct),dec(d.observed_common_pct),dec(d.standardized_pct)) for d in t.itertuples()],
        '率单位为百分比；2023 至 2025 年共同机场月份。权重只作用于共同样本。')
    t=read('turn-effects').query("(design=='gap' or design=='time') and contrast=='excess'")
    add('周转间隔与运营时段的分层估计','仅列差中差式描述量，每一行均以该层可配边为基础。',
        ['分层','可配边','周数','额外关联','95% 区间'],[
            (('间隔 '+d.stratum+' 分钟') if d.design=='gap' else f'当地 {int(d.stratum)*4:02d} 时起',
             integer(d.edges),d.weeks,dec(d.effect_pp),ci(d.lo,d.hi)) for d in t.itertuples()],
        '以百分点计，采用四周移动块重采样。同一组记录分别按周转间隔和运营时段分层。')
    for batch in [('temporal','airport'),('carrier','joint')]:
        t=read('model-effects')[lambda d:d.domain.isin(batch)].sort_values(['domain','fraction','rule'])
        add('排序配对增量：'+'与'.join(DOM[k] for k in batch),'每一行相对本域同月、同名额的按量规则。',
            ['域与规则','名额（%）','增量','95% 区间','胜出月'],[
                (DOM[d.domain]+' · '+RULE[d.rule],dec(d.fraction*100,0),dec(d.delta_pp),ci(d.lo_pp,d.hi_pp),d.win_months) for d in t.itertuples()],
            '增量单位为百分点。各域 21 个回测月；胜出只计增量严格为正的月份。')
    t=read('replay-rebuilt').query('budget_per_100==50 and efficiency==.7'); unique=t.drop_duplicates('month')
    if (t.groupby('month')[['eligible','inserted']].nunique() != 1).any().any():
        raise ValueError('Replay budget mismatch')
    p=t.pivot(index='month',columns='strategy',values='proxy_per_100')
    add('等预算回放的逐月投入与代理对账','50 分钟／百合格边、效率 0.70；同月三规则投入相同。',
        ['月份','合格边','投入分钟','风险','均匀','按量'],[
            (d.month,integer(d.eligible),integer(d.inserted),*(dec(p.loc[d.month,k]) for k in ('risk','uniform','volume'))) for d in unique.itertuples()],
        '后三列单位为代理分钟／百实际投入分钟，非盈利或真实航班恢复分钟。')
    t=read('china-airports-2025').sort_values('passenger_rank').head(20)
    add('中国旅客吞吐量前二十机场','同比采用原工作表“上年同期”列，同时保留起降与货邮。',
        ['机场','2025 百万人次','2024 百万人次','起降（万）','货邮（万吨）'],[
            (d.airport_name,dec(d.passengers_2025/1e6),dec(d.passengers_2024_as_reported/1e6),dec(d.movements_2025/1e4),dec(d.cargo_tonnes_2025/1e4)) for d in t.itertuples()],
        'CAAC 机场年度口径。吞吐量为人次，不与美国报告行作一对一匹配。')
    if section_groups is not None:
        out=[r'\chapter{数据对账与复算表}',
             '报告航段、可配周转边和入选场景分别列表。比较年度总量前应核对月份覆盖；回放各月则需先核对三规则投入是否相同。']
        for title,lead,block in items:
            if title in section_groups:
                out.append(r'\Needspace{28mm}\section{'+tex(section_groups[title])+'}')
            out.append(block)
        return '\n'.join(out)
    for start,stop in [(1,22),(23,44)]:
        add(f'绘图证据索引 {start:02} 至 {stop:02}','每行对应一幅正文图；输入保持为本地冻结证据。',
            ['源图号','图名','本地源表（文件主名）'],[
                (p.ident,p.title,'、'.join(s.removesuffix('.parquet') for s in p.sources))
                for p in (plates[f'P{i:02}'] for i in range(start,stop+1))],
            f'快照 {snapshot}。源表在 data/research/tables 或 data/figure-data；完整文件及指纹随生成审计保留。',
            cols=r'lY>{\raggedright\arraybackslash}p{54mm}')
    if extra_ids:
        add('专题补图证据索引','括号内为审计文件名；其余为分析表或冻结图源主名。',
            ['源图号','图名','本地源表'],[
                (fid,plates[fid].title,'、'.join(f'（{s[1:]}）' if s.startswith('@') else s.removesuffix('.parquet')
                                                for s in plates[fid].sources)) for fid in extra_ids],
            f'快照 {snapshot}。完整路径与文件指纹随构建审计保留。',
            cols=r'lY>{\raggedright\arraybackslash}p{54mm}')
    out=[r'\chapter{数据对账与复算表}']
    for i,(title,lead,block) in enumerate(items):
        if i and not title.startswith('周转间隔'):
            out.append(r'\clearpage')
        out.extend([r'\section{'+tex(title)+'}',r'\Lead{'+tex(lead)+'}',block])
    return '\n'.join(out)


def source_path(name):
    if len(name)==3 and name[1:].isdigit():
        return ROOT/'data'/'figure-data'/f'{name}.csv'
    return TABLES/(name if name.endswith('.parquet') else f'{name}.csv')


def compile_report():
    for name in ('final-study.tex','final-study-body.tex'):
        shutil.copyfile(PUBLICATION/name,BUILD_DIR/name)
    for run in range(3):
        p=subprocess.run(['xelatex','-interaction=nonstopmode','-halt-on-error','-file-line-error',STEM+'.tex'],
                         cwd=BUILD_DIR,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (BUILD_DIR/f'compile-{run+1}.txt').write_bytes(p.stdout)
        if p.returncode:
            raise RuntimeError(p.stdout.decode('utf-8',errors='replace')[-4500:])
    return BUILD_DIR/f'{STEM}.pdf'


def audit_pdf(path, plates, snapshot_id):
    font_rows=subprocess.check_output(['pdffonts',str(path)],text=True,encoding='utf-8').splitlines()[2:]
    if any('Type 3' in row or row.split()[-5] != 'yes' for row in font_rows if row.strip()):
        raise ValueError('Unembedded or Type 3 font in the assembled report')
    sizes={}; small_pages=[]; bounds=[]
    with fitz.open(path) as doc:
        count=len(doc)
        if snapshot_id not in doc[0].get_text():
            raise ValueError('The cover does not identify the frozen snapshot')
        for i,p in enumerate(doc,1):
            payload=p.get_text('dict',flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)
            chars=0
            for b in payload['blocks']:
                for line_data in b.get('lines',[]):
                    for s in line_data['spans']:
                        text=s['text'].strip()
                        chars+=len(text)
                        if text and not p.rect.contains(fitz.Rect(s['bbox'])):
                            bounds.append((i,text))
                        if len(text)>5 and '\ufffd' in text:
                            raise ValueError(f'Unreadable glyph on page {i}')
            if chars<180 and i!=1:
                small_pages.append((i,chars))
        if not 68 <= count <= 82 or bounds or small_pages:
            raise ValueError(f'Unexpected page count, sparse page, or clipped text: {count}, {small_pages}, {bounds[:8]}')
    for ident in sorted(plates):
        with fitz.open(BUILD_DIR/'charts'/f'{ident}.pdf') as d:
            p=d[0]
            fonts=[s['size'] for b in p.get_text('dict',flags=0)['blocks'] for line_data in b.get('lines',[])
                   for s in line_data['spans'] if s['text'].strip()]
            sizes[ident]=round(min(fonts),2)
            if abs(p.rect.width - 172/25.4*72) > .05 or sizes[ident]<10.9:
                raise ValueError(f'{ident} not at final width or label too small: {sizes[ident]}')
    return {'pages':count,'figures':len(plates),'minimum_chart_size_pt':min(sizes.values()),
            'short_pages':small_pages,'text_outside_page':bounds}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish', action='store_true', help='Replace report 05 after building and validating it')
    args=parser.parse_args()
    before={relative(p):fingerprint(p) for p in EXPERIMENTS}
    BUILD_DIR.mkdir(parents=True,exist_ok=True)
    plates=build_charts(BUILD_DIR/'charts')
    blocks,metrics=declarations(plates)
    def write(name,text):
        (BUILD_DIR/name).write_text(text+'\n',encoding='utf-8')
    write('evidence.tex',blocks+''.join(command('Evidence'+k,v) for k,v in body_tables()))
    write('appendices.tex',appendix_tables(plates,metrics['SnapshotID']))
    ref=references().replace('\\begin{thebibliography}{9}',r'\begin{thebibliography}{9}\fontsize{11bp}{16bp}\selectfont')
    write('references.tex',ref)
    write(STEM+'.tex',r'\input{final-study.tex}'+'\n'+r'\input{evidence.tex}'+'\n'+r'\input{final-study-body.tex}')
    pdf=compile_report()
    qa=audit_pdf(pdf,plates,metrics['SnapshotID'])
    if before != {relative(p):fingerprint(p) for p in EXPERIMENTS}:
        raise RuntimeError('An experiment PDF changed; refusing to publish')
    if args.publish:
        staged=TARGET.with_suffix('.pdf.tmp')
        shutil.copyfile(pdf,staged)
        staged.replace(TARGET)
    figure_sources=sorted({name for p in plates.values() for name in p.sources})
    dump(BUILD_DIR/'report-audit.json',{
        **qa,'snapshot':metrics['SnapshotID'],'sha256':fingerprint(pdf),'preserved':before,
        'figure_plates':[asdict(p) for _,p in sorted(plates.items())],
        'source_sha256':{relative(source_path(n)):fingerprint(source_path(n)) for n in figure_sources},
        'published_to':relative(TARGET) if args.publish else None})
    print(json.dumps(qa,ensure_ascii=False),flush=True)
    print(relative(TARGET if args.publish else pdf),flush=True)


if __name__=='__main__':
    main()
