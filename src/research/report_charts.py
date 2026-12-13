"""Additional workbench views of existing report figures."""

from collections import Counter
from functools import lru_cache
import re

import fitz

from .common import AUDIT, ROOT, load
from .edition_charts import Atlas, BLUE, CYAN, GOLD, GRAY, INK, PURPLE, RED, dot


SOURCE = ROOT / 'docs/publication/course-reports'
# SVG id and zero-based chapter positions in the lab and final workbenches.
ADDITIONS = {
    'E14': ('01-03', (0, 0)),
    'E15': ('01-17', (2, 0)),
    'E16': ('02-16', (2, 0)),
    'E17': ('03-30', (3, 2)),
    'E18': ('04-23', (3, 5)),
}


def lab(key):
    return int(ADDITIONS[key][0][:2])


@lru_cache(maxsize=None)
def source_figure(key):
    ident = ADDITIONS[key][0]
    return next(row for row in load(SOURCE / f'{ident[:2]}.json')['body'] if row.get('id') == ident)


def final_destinations(pdf, *, require_all=True):
    with fitz.open(pdf) as doc:
        names = doc.resolve_names()
        pages = {v['page']: re.sub(r'\s+', '', doc[v['page']].get_text())
                 for name, v in names.items() if re.fullmatch(r'figure\.F\.\d+', name)}
    result = {}
    for key in ADDITIONS:
        figure = source_figure(key)
        title = figure['caption'].partition('。')[0]
        titles = (title, '数据挖掘任务流程') if key == 'E18' else (title,)
        citation = f"（第{lab(key):02}册{figure['number']}）"
        matches = [name for name, value in names.items() if re.fullmatch(r'figure\.F\.\d+', name)
                   and any('图' + name[7:] + label + citation in pages[value['page']] for label in titles)]
        if not matches and not require_all:
            continue
        if len(matches) != 1:
            raise ValueError(f'Cannot locate exact appendix figure for {key} in {pdf.name}: {matches}')
        result[key] = matches[0]
    return result


def add_to_catalog(edition, rows, destinations):
    existing = {row['id'] for row in edition['charts']}
    if existing.intersection(ADDITIONS) or [row['id'] for row in rows] != list(ADDITIONS):
        raise ValueError('Expected one new chart per report plate')
    for key, (_, chapters) in ADDITIONS.items():
        for number, chapter in zip((lab(key), 5), chapters):
            if number == 5 and key not in destinations:
                continue
            chapters_for_volume = edition['reports'][str(number)]['chapters']
            if not any(key in entry['ids'] for entry in chapters_for_volume):
                chapters_for_volume[chapter]['ids'].append(key)
    edition['charts'].extend(rows)
    edition['figureRefs'].update(destinations)
    edition['kinds'] = len({kind for row in edition['charts'] for kind in row['kinds']})


def archive(atlas):
    records = load(AUDIT / 'archive-verification.json')['files']
    months = Counter((row['source'], int(row['month'][:4])) for row in records if row['verification'] == 'validated')
    periods = ((1987, 1999), (2000, 2007), (2008, 2016), (2017, 2026))
    labels = [f'{lo}–{hi}' for lo, hi in periods]
    counts = [sum(months['reporting', year] for year in range(lo, hi + 1)) for lo, hi in periods]
    marketing = sum(n for (product, _), n in months.items() if product == 'marketing')
    if counts != [27, 96, 108, 117] or marketing != 105:
        raise ValueError('Frozen archive results no longer match report figure 01-03')
    figure = source_figure('E14')
    atlas.add('E14', '两类月度归档的覆盖', '分组计数条', '@archive-verification',
              '报告版按年代区间计数。营销版虚线只作总量参照，不代表任一区间的值。', figure['caption'], [
        dict(type='bar', name='报告版', x=labels, y=counts, marker=dict(color=BLUE),
             text=counts, textposition='outside', cliponaxis=False,
             hovertemplate='报告版<br>%{x}：%{y} 个已核验归档月<extra></extra>',
             meta=dict(rows=[['报告版', label, count, '已核验归档月'] for label, count in zip(labels, counts)] +
                            [['报告版', '合计', sum(counts), '已核验归档月'],
                             ['营销版', '合计', marketing, '仅作参照，未按年代细分']]))],
        y='已核验归档月数', height=380, showlegend=False,
        margin=dict(l=56, r=16, t=65, b=58), yaxis=dict(range=[0, 136]),
        xaxis=dict(tickangle=-20, categoryorder='array', categoryarray=labels),
        shapes=[dict(type='line', x0=0, x1=1, xref='paper', y0=marketing, y1=marketing,
                     line=dict(color=RED, width=2, dash='dash'), layer='below')],
        annotations=[dict(x=0, y=1, xref='paper', yref='paper', xanchor='left', yshift=42, showarrow=False,
                          text=f'报告版合计 {sum(counts)} 月', font=dict(size=14, color=BLUE)),
                     dict(x=0, y=1, xref='paper', yref='paper', xanchor='left', yshift=18, showarrow=False,
                          text=f'虚线：营销版总量 {marketing} 月', font=dict(size=13, color=RED))])


def workflow(atlas, key, nodes, links):
    figure = source_figure(key)
    arrows = []
    for left, right in links:
        x, y, *_ = nodes[right]
        ax, ay, *_ = nodes[left]
        arrows.append(dict(x=x, y=y, ax=ax, ay=ay, xref='x', yref='y', axref='x', ayref='y',
                           text='', showarrow=True, arrowhead=2, arrowsize=.85, arrowwidth=1.4,
                           standoff=9, startstandoff=8, arrowcolor=GRAY))
    traces = []
    for i, (x, y, label, detail, color) in enumerate(nodes):
        plain = label.replace('<br>', '')
        rows = [['节点', '', plain, detail.replace('<br>', '；')]]
        rows.extend(['流程', plain, nodes[to][2].replace('<br>', ''), ''] for start, to in links if start == i)
        traces.append(dot(x, y, plain, marker=dict(size=14, color=color, line=dict(color='white', width=1)),
                          hovertemplate=f'{label}<br>{detail}<extra></extra>', meta=dict(rows=rows), showlegend=False))
        arrows.append(dict(x=x, y=y, xanchor='center', yanchor='bottom', yshift=10, text=label,
                           showarrow=False, bgcolor='white', borderpad=1, font=dict(size=13, color=INK)))
    atlas.add(key, figure['caption'].partition('。')[0], '流程图', f"{figure['id']}.svg",
              '箭头表示报告中的步骤与分支，不表示流量。', figure['caption'], traces, height=322,
              xaxis=dict(visible=False, range=[-.46, 3.46]), yaxis=dict(visible=False, range=[-.32, 3.55]),
              annotations=arrows, margin=dict(l=8, r=8, t=14, b=10))


def build_report_charts():
    atlas = Atlas()
    archive(atlas)
    workflow(atlas, 'E15', [
        (0, 2.98, '公开数据源', 'BTS 报告版、BTS 营销版、ASA 历史航班<br>NOAA 站点小时、T-100 航段月、FAA 登机量<br>OPSNET 机场月、CAAC 年度公报<br>分来源核对，不强行合并口径。', GRAY),
        (1, 2.98, '采集与校验', 'acquire.py / legacy.py<br>长度核验、ZIP 内 CSV 非空<br>表头一致性、SHA-256 去重复用。', BLUE),
        (2, 2.98, '来源台账', 'data/manifest<br>来源月、文件与状态。', CYAN),
        (3, 2.98, '冻结快照', '8c153046166b；四份实验报告共同引用。', BLUE),
        (1, .4, '04 数据挖掘', '第四册实验报告。', GOLD),
        (2, .4, '03 统计分析', '第三册实验报告。', GOLD),
        (3, .4, '02 预处理', '第二册实验报告。', GOLD),
    ], [(0, 1), (1, 2), (2, 3), (3, 4), (3, 5), (3, 6)])
    workflow(atlas, 'E16', [
        (0, 1.54, '航段报告', '183,494,601 条。', GRAY),
        (1, 1.54, '互斥状态账', '到港、取消、备降、冲突。', BLUE),
        (2, 2.95, '有效到港', '有效到港分母：179,579,871 条。', CYAN),
        (2, 1.54, '同机候选边', '按机尾 × 机场重建。', GOLD),
        (2, .13, '天气分层', '天气可见性分层：干净、其他、未匹配。', PURPLE),
        (3, 2.95, '月度 ARR15', '第三册：月度 ARR15 口径。', CYAN),
        (3, 1.54, '异机配对边', '第四册主样本。', GOLD),
        (3, .13, '气象对账', '第四册气象分层配对账。', PURPLE),
    ], [(0, 1), (1, 2), (1, 3), (1, 4), (2, 5), (3, 6), (4, 7)])
    workflow(atlas, 'E17', [
        (0, 2.42, '有效到港<br>分母', '月度 ARR15 口径。', CYAN),
        (1, 2.94, '周期与<br>极端月份', '第一章：周期与极端月份。', BLUE),
        (1, 1.65, '星期时段<br>与尾部深度', '第二章：星期时段与尾部深度。', BLUE),
        (2, 2.42, '规模、风险<br>与网络位置', '第三章：规模、风险与网络位置。', GOLD),
        (3, 2.42, '外部对照', '第四章：只做方向性对照，不合并分母。', PURPLE),
        (1.65, .03, '专题复算与分组对照', '第五章：分布与尾部、日历配对、机场与网络、日内放大。', BLUE),
    ], [(0, 1), (0, 2), (1, 3), (2, 3), (3, 4), (1, 5), (2, 5), (3, 5), (4, 5)])
    workflow(atlas, 'E18', [
        (0, 2.42, '同机候选边<br>异机对照', '先用异机对照确定关联量级。', CYAN),
        (1, 2.42, '周转关联<br>同异机差', '第一章：周转关联的同异机差。', BLUE),
        (2, 2.94, '固定名额<br>排序覆盖', '第二章：固定名额排序覆盖。', GOLD),
        (2, 1.65, '概率校准<br>与误差', '第三章：概率校准与误差。', GOLD),
        (3, 2.42, '预算、效率<br>与容量回放', '第四章：预算、效率与容量回放。', PURPLE),
        (1.65, .03, '专题复算与分组对照', '第五章：席位固定逐月账、名额与概率检查、回放预算与容量配置。', BLUE),
    ], [(0, 1), (1, 2), (1, 3), (2, 4), (3, 4), (1, 5), (2, 5), (3, 5), (4, 5)])
    return atlas
