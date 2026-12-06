'''Legacy document generator retained for comparison with the audit baseline.'''

import json
import re
import subprocess
from shutil import copyfile

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from acquire import ROOT, write_json
from analyze import OUT
from evidence_snapshot import load
from project_paths import QA_CACHE

REPORT = QA_CACHE / 'legacy' / 'report'
WEB = QA_CACHE / 'legacy' / 'site'
NAVY, TEAL, OCHRE = '#173246', '#14645f', '#a34c1b'
DOMAINS = {'year_2025':'2025 固定测试', 'year_2026':'2026 跨年', 'airport':'留出机场',
           'carrier':'留出承运人', 'joint_2026':'联合留出'}
SCENARIOS = {'uniform':'均匀抽签', 'volume':'按历史周转量', 'risk':'按历史周转负担'}
PRESSURE = {'uniform':'均匀抽签','volume':'按历史周转量','mean_proxy':'历史平均代理','lower_proxy':'历史下四分位代理'}


def figs(x):
    # ---------- publication-grade style ----------
    INK, SLATE = '#20303a', '#5b6d74'
    GRID, LGRAY = '#dde5e3', '#c6d1cf'
    SAND, MIST = '#c8a06a', '#dfe8e6'
    LIGHT_TEAL, LIGHT_OCHRE = '#8fbcb4', '#d9a884'
    plt.rcParams.update({
        'font.family': 'sans-serif',
        'font.sans-serif': ['Microsoft YaHei', 'SimHei', 'Noto Sans SC', 'DejaVu Sans'],
        'axes.unicode_minus': False,
        'font.size': 9,
        'axes.titlesize': 10.5, 'axes.titleweight': 'bold', 'axes.titlecolor': NAVY,
        'axes.labelsize': 9, 'axes.labelcolor': INK, 'axes.labelpad': 5,
        'xtick.labelsize': 8.3, 'ytick.labelsize': 8.3,
        'xtick.color': SLATE, 'ytick.color': SLATE,
        'xtick.major.width': .7, 'ytick.major.width': .7,
        'xtick.major.size': 3, 'ytick.major.size': 3,
        'axes.edgecolor': LGRAY, 'axes.linewidth': .9,
        'axes.spines.top': False, 'axes.spines.right': False,
        'axes.axisbelow': True,
        'grid.color': GRID, 'grid.linewidth': .8,
        'legend.frameon': False, 'legend.fontsize': 8,
        'figure.dpi': 120, 'savefig.bbox': 'tight',
    })
    result = REPORT / 'figures'
    result.mkdir(parents=True, exist_ok=True)

    def save(fig, name):
        fig.savefig(result / f'{name}.pdf', facecolor='white')
        fig.savefig(result / f'{name}.png', dpi=300, facecolor='white')
        plt.close(fig)

    def tag(ax, s):
        ax.text(-0.015, 1.05, s, transform=ax.transAxes, ha='left', va='bottom',
                fontsize=9.5, fontweight='bold', color=NAVY)

    def yg(ax):
        ax.grid(axis='y', color=GRID, lw=.8); ax.set_axisbelow(True)

    W = 6.5

    audit = {r['month']: r for r in x['audit']}
    historic = {r['month']: r for r in x['legacy']['coverage']}
    start = pd.Period('1987-10', 'M')
    months = pd.period_range(start, '2026-09', freq='M')
    grid = np.full((40, 12), np.nan)
    for m in months:
        if str(m) in audit:
            grid[m.year - 1987, m.month - 1] = 2
        elif str(m) in historic:
            grid[m.year - 1987, m.month - 1] = 1
        else:
            grid[m.year - 1987, m.month - 1] = 0
    fig, ax = plt.subplots(figsize=(W, 4.0), layout='constrained')
    cmap = matplotlib.colors.ListedColormap(['#c9d5d3', SAND, TEAL])
    ax.imshow(grid, cmap=cmap, aspect='auto', vmin=0, vmax=2, interpolation='nearest')
    ax.set_xticks(range(12), [f'{i}' for i in range(1, 13)])
    ax.set_yticks(range(0, 40, 3), range(1987, 2027, 3))
    ax.set(xlabel='月份', ylabel='年份')
    ax.set_xticks(np.arange(-.5, 12, 1), minor=True); ax.set_yticks(np.arange(-.5, 40, 1), minor=True)
    ax.grid(which='minor', color='white', lw=1.0); ax.tick_params(which='minor', length=0)
    ax.tick_params(length=0)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=TEAL, label='BTS 报告月档'), Patch(color=SAND, label='ASA 历史补档'),
                       Patch(color='#c9d5d3', label='未入库或未通过')],
              loc='upper center', bbox_to_anchor=(0.5, -0.12), ncol=3, fontsize=8.5, handlelength=1.2)
    save(fig, 'coverage')

    if x['faa']['annual']:
        data = pd.DataFrame(x['faa']['annual'])
        fig, axes = plt.subplots(1, 2, figsize=(W, 3.0), layout='constrained', sharex=True, sharey=True)
        for ax, (year, group) in zip(axes, data.groupby('year')):
            ax.plot([.5, 13], [.5, 13], c='#9aa8aa', ls='--', lw=1, zorder=1)
            ax.scatter(group.boardings_rank, group.minutes_rank, c=TEAL, s=30, zorder=3,
                       edgecolor='white', linewidth=.6)
            for r in group.itertuples():
                ax.annotate(r.airport, (r.boardings_rank, r.minutes_rank), xytext=(4, 4),
                            textcoords='offset points', fontsize=7, color=INK)
            ax.set(title=str(year), xlabel='FAA 登机量名次', xlim=(.3, 13.4), ylim=(.2, 13.2),
                   xticks=[1, 4, 8, 12], yticks=[1, 4, 8, 12])
            yg(ax); yg(ax)
            ax.set_xlim(.3, 13.4)
        axes[0].set_ylabel('BTS 晚到分钟名次')
        tag(axes[0], '(a)'); tag(axes[1], '(b)')
        save(fig, 'faa')

    if x.get('opsnet'):
        panel = pd.DataFrame(x['opsnet']['panel'])
        fig, axes = plt.subplots(2, 1, figsize=(W, 4.6), layout='constrained')
        yc = {'2024': TEAL, '2025': OCHRE}
        for year, color in yc.items():
            part = panel[panel.month.str.startswith(year)]
            rho = next(r['airport_mean_spearman'] for r in x['opsnet']['metrics']['annual'] if r['year'] == year)
            axes[0].scatter(part.bts_departure_late_rate, part.opsnet_occurrence_per_1000_operations,
                            s=15, alpha=.38, c=color, label=f'{year} 月度（12×12）', edgecolor='none')
            avg = part.groupby('airport')[['bts_departure_late_rate', 'opsnet_occurrence_per_1000_operations']].mean()
            axes[1].scatter(avg.bts_departure_late_rate, avg.opsnet_occurrence_per_1000_operations,
                            s=30, alpha=.9, c=color, label=f'{year} 机场年均，ρ={rho:+.2f}', edgecolor='white', linewidth=.5)
            for airport, row in avg.iterrows():
                axes[1].annotate(airport, (row.bts_departure_late_rate, row.opsnet_occurrence_per_1000_operations),
                                 xytext=(3, 2 if year == '2024' else -8), textcoords='offset points',
                                 fontsize=5.6, color=color)
        met = x['opsnet']['metrics']
        axes[0].set(title=f"月度联合：ρ={met['pooled_spearman_occurrence_rate_vs_bts_departure_late_rate']:+.2f}",
                    xlabel='BTS 出港晚到率（%）', ylabel='FAA 发生地延误次数 / 千次 OPSNET 操作')
        axes[1].set(title='机场年均：跨机场排序与月度关联并不相同', xlabel='BTS 出港晚到率（%）',
                    ylabel='FAA 发生地延误次数 / 千次 OPSNET 操作')
        for ax in axes:
            yg(ax); yg(ax); ax.legend(frameon=False, fontsize=7.5, loc='best')
        tag(axes[0], '(a)'); tag(axes[1], '(b)')
        save(fig, 'opsnet')

    if historic:
        fig, axes = plt.subplots(2, 1, figsize=(W, 3.9), layout='constrained', sharex=True)
        for rows, label, color in ((audit, 'BTS 月档', TEAL), (historic, 'ASA 补档', OCHRE)):
            series = pd.DataFrame.from_dict(rows, orient='index').reindex(months.astype(str))
            for ax, num, den, ylabel in ((axes[0], 'arrivals_late', 'arrivals', '晚到率（%）'),
                                        (axes[1], 'cancellations', 'records', '取消率（%）')):
                ax.plot(months.to_timestamp(), 100 * series[num] / series[den], label=label,
                        color=color, lw=1.1)
                ax.set_ylabel(ylabel); ax.set_ylim(bottom=0); yg(ax)
        axes[0].legend(frameon=False, ncol=2, loc='upper left')
        tag(axes[0], '(a)'); tag(axes[1], '(b)')
        save(fig, 'historical')

    if x['t100']:
        tdata = pd.DataFrame(x['t100']['comparison'])
        fig, ax = plt.subplots(figsize=(W, 2.7), layout='constrained')
        for key, label, col, style in [('bts_common', 'BTS 出港执行记录', TEAL, '-'),
                                       ('t100_common', 'T-100 执行班次', OCHRE, '--')]:
            ax.plot(pd.to_datetime(tdata.month), tdata[key] / 10000, label=label, color=col, linestyle=style, lw=1.3)
        ax.set_ylabel('同键执行量（万）'); ax.legend(frameon=False, ncol=2); ax.set_ylim(bottom=0); yg(ax)
        save(fig, 't100')

    df = pd.DataFrame(x['audit'])
    df = df[df.month >= '2024-01'].reset_index(drop=True)
    fig, axes = plt.subplots(2, 1, figsize=(W, 3.9), layout='constrained', sharex=True)
    for ax, pos, num, den, label in [(axes[0], 0, 'arrivals_late', 'arrivals', '晚到率（%）'),
                                     (axes[1], 1, 'cancellations', 'records', '取消率（%）')]:
        yv = 100 * df[num] / df[den]
        ax.plot(pd.to_datetime(df.month), yv, color=[TEAL, OCHRE][pos], lw=1.4)
        ax.scatter(pd.to_datetime(df.month), yv, color=[TEAL, OCHRE][pos], s=14, zorder=3,
                   edgecolor='white', linewidth=.4)
        ax.set_ylabel(label); ax.set_ylim(bottom=0); yg(ax)
    tag(axes[0], '(a)'); tag(axes[1], '(b)')
    save(fig, 'trend')

    tops = pd.DataFrame(x['tops']).sort_values('minutes')
    fig, axes = plt.subplots(1, 2, figsize=(W, 3.5), layout='constrained', sharey=True)
    bars = axes[0].barh(tops.airport, tops.minutes / 1e6, color=TEAL, height=.72)
    axes[0].bar_label(bars, labels=[f'{v:.0f}' for v in tops.minutes / 1e6], padding=3, fontsize=7.2, color=SLATE)
    axes[0].set_xlabel('晚到分钟（百万）'); yg(axes[0]); axes[0].grid(axis='x', color=GRID, lw=.8)
    axes[1].hlines(tops.airport, 0, tops.rate, color=LGRAY, lw=1)
    axes[1].scatter(tops.rate, tops.airport, color=OCHRE, marker='D', s=32, zorder=3, edgecolor='white', linewidth=.5)
    axes[1].set_xlabel('有效到港晚到率（%）'); axes[1].set_xlim(left=0); axes[1].grid(axis='x', color=GRID, lw=.8)
    tag(axes[0], '(a)'); tag(axes[1], '(b)')
    save(fig, 'burden')

    airport_data = pd.DataFrame(x['q1']['airports'])
    grid_airports = list(tops.airport[::-1].head(10))
    by = airport_data[(airport_data.month >= '2025-01') & airport_data.airport.isin(grid_airports)].groupby(['airport', 'month'])[['late', 'arrivals']].sum()
    grid = (100 * by.late / by.arrivals.where(by.arrivals >= 100)).unstack().reindex(grid_airports)
    fig, ax = plt.subplots(figsize=(W, 3.1), layout='constrained')
    color = matplotlib.colormaps['YlGnBu'].copy(); color.set_bad('#d9dddd')
    im = ax.imshow(grid, cmap=color, aspect='auto', vmin=0)
    major = list(range(0, len(grid.columns), 3))
    ax.set_xticks(major, [grid.columns[i] for i in major]); ax.set_yticks(range(len(grid_airports)), grid_airports)
    ax.set_xticks(np.arange(-.5, len(grid.columns), 1), minor=True)
    ax.grid(which='minor', axis='x', color='white', lw=.7); ax.tick_params(which='minor', length=0)
    cb = fig.colorbar(im, ax=ax, fraction=.026, pad=.015); cb.set_label('晚到率（%）'); cb.outline.set_visible(False)
    save(fig, 'heatmap')

    bands = pd.DataFrame(x['q1']['arrival_bands'])
    order = ['提前 15 分钟以上', '提前 0–14 分钟', '准点至晚点 14 分钟', '晚点 15–59 分钟', '晚点 60–179 分钟', '晚点至少 180 分钟']
    bands = bands.set_index('band').reindex(order).fillna(0)
    fig, ax = plt.subplots(figsize=(W, 2.5), layout='constrained')
    colors = ['#9cb5b1', '#bad1c6', '#d9e3da', TEAL, OCHRE, '#6c243d']
    vals = 100 * bands.flights / bands.flights.sum()
    bars = ax.barh(order[::-1], vals.to_numpy()[::-1], color=colors[::-1], height=.74)
    ax.bar_label(bars, labels=[f'{v:.1f}%' for v in vals.to_numpy()[::-1]], padding=3, fontsize=8, color=SLATE)
    ax.set_xlabel('非取消、非备降且有到港延误值的记录比例（%）')
    ax.grid(axis='x', color=GRID, lw=.8); ax.set_axisbelow(True); ax.set_xlim(0, max(vals) * 1.18)
    save(fig, 'delay-bands')

    weekday = pd.DataFrame(x['q1']['weekday']).set_index('dow').reindex(range(7)).fillna(0)
    fig, axes = plt.subplots(2, 1, figsize=(W, 3.2), layout='constrained', sharex=True)
    labels_week = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
    axes[0].bar(range(7), weekday.records / 1e6, color=TEAL, width=.68); axes[0].set_ylabel('报告记录（百万）')
    axes[1].plot(range(7), 100 * weekday.late / weekday.arrivals, marker='o', color=OCHRE, lw=1.4, ms=4)
    axes[1].set_ylabel('正常到港晚到率（%）'); axes[1].set_xticks(range(7), labels_week); axes[1].set_ylim(bottom=0)
    for ax in axes: yg(ax)
    tag(axes[0], '(a)'); tag(axes[1], '(b)')
    save(fig, 'weekday')

    routes = pd.DataFrame(x['q1']['routes']).head(16).sort_values('minutes')
    fig, ax = plt.subplots(figsize=(W, 4.3), layout='constrained')
    route_labels = [f"{r.origin} → {r.destination}" for r in routes.itertuples()]
    bars = ax.barh(route_labels, routes.minutes / 1e6, color=TEAL, height=.72)
    ax.bar_label(bars, labels=[f'{v:.1f}' for v in routes.minutes / 1e6], padding=3, fontsize=7, color=SLATE)
    ax.set_xlabel('阈值以上到港延误分钟（百万）'); ax.grid(axis='x', color=GRID, lw=.8); ax.set_axisbelow(True)
    save(fig, 'routes')

    causes = x['q1']['delay_causes']
    cause_defs = [('carrier', 'carrier_n', '承运人归类'), ('weather', 'weather_n', '天气归类'),
                  ('nas', 'nas_n', '国家航空系统归类'), ('security', 'security_n', '安全归类'),
                  ('late_aircraft', 'late_aircraft_n', '前序飞机归类')]
    cause_rate = sorted([{'name': label, 'minutes': causes[key], 'observed': causes[nkey]}
                         for key, nkey, label in cause_defs], key=lambda r: r['minutes'])
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.9), layout='constrained')
    names = [r['name'] for r in cause_rate]
    bars0 = axes[0].barh(names, [r['minutes'] / 1e6 for r in cause_rate], color=OCHRE, height=.66)
    axes[0].bar_label(bars0, labels=[f"{r['minutes']/1e6:.0f}" for r in cause_rate], padding=3, fontsize=7.2, color=SLATE)
    axes[0].set_xlabel('报告原因分钟（百万）')
    bars1 = axes[1].barh(names, [r['observed'] / 1e6 for r in cause_rate], color=TEAL, height=.66)
    axes[1].set_xlabel('有原因记录的晚到航班（百万）')
    for ax in axes: ax.grid(axis='x', color=GRID, lw=.8); ax.set_axisbelow(True)
    tag(axes[0], '(a)'); tag(axes[1], '(b)')
    save(fig, 'delay-causes')

    m = pd.DataFrame(x['turns']['mechanism']['all'])
    fig, ax = plt.subplots(figsize=(W, 2.8), layout='constrained')
    idx = np.arange(len(m)); ylab = ['合计', '计划间隔 20–59 分', '计划间隔 60–240 分'][:len(m)]
    ax.hlines(idx, m.other_delta_pp, m.same_delta_pp, color=LGRAY, lw=2, zorder=1)
    ax.scatter(m.same_delta_pp, idx, s=64, marker='o', label='同机差', color=TEAL, zorder=3, edgecolor='white', linewidth=.8)
    ax.scatter(m.other_delta_pp, idx, s=54, marker='s', label='异机差', color=OCHRE, zorder=3, edgecolor='white', linewidth=.8)
    for i, r in enumerate(m.itertuples()):
        ax.annotate(f"+{r.excess_pp:.1f}", ((r.same_delta_pp + r.other_delta_pp) / 2, i),
                    xytext=(0, 9), textcoords='offset points', ha='center', fontsize=7.2, color=SLATE)
    ax.set_yticks(idx, ylab); ax.set_xlabel('上游晚到组减准点组的后序出港延误率（百分点）')
    ax.axvline(0, color='#9caaaf', lw=1); ax.legend(loc='lower right', frameon=False)
    ax.set_xlim(left=-4); ax.grid(axis='x', color=GRID, lw=.8); ax.set_axisbelow(True)
    save(fig, 'mechanism')

    fig, ax = plt.subplots(figsize=(W, 3.3), layout='constrained')
    q = [r for obj in x['q3'] if obj['domain'] in {'year_2025', 'year_2026'} for r in obj['monthly'] if r['model'] is not None]
    q = pd.DataFrame(q)
    for key, label, col, sty, mk in [('model', '岭回归强度', TEAL, '-', 'o'), ('volume', '按量', NAVY, '--', 's'),
                                     ('ridge_minutes', '岭回归总分钟', OCHRE, '-.', '^'), ('historical_minutes', '历史总分钟', '#656b79', ':', 'D')]:
        ax.plot(pd.to_datetime(q.month), 100 * q[key], label=label, color=col, linestyle=sty, marker=mk, ms=3, lw=1.3)
    ax.set(ylabel='前 10% 单元覆盖的延误分钟（%）', ylim=(0, 100)); ax.legend(frameon=False, ncol=2)
    yg(ax)
    save(fig, 'ranking')

    forest = [r for r in x['q3'] if r.get('paired_month_ci_pp')]
    if forest:
        fig, ax = plt.subplots(figsize=(W, 3.8), layout='constrained')
        for i, row in enumerate(forest):
            lo, hi = row['paired_month_ci_pp']; delta = row['model_minus_volume_pp']
            ax.hlines(i + .12, lo, hi, color=TEAL, lw=2.2)
            ax.plot(delta, i + .12, 'o', color=TEAL, ms=5.5)
            if row.get('aligned_month_ci_pp'):
                lo2, hi2 = row['aligned_month_ci_pp']; delta2 = row['aligned_minus_volume_pp']
                ax.hlines(i - .12, lo2, hi2, color=OCHRE, lw=2.2)
                ax.plot(delta2, i - .12, 'D', color=OCHRE, ms=4.5)
        ax.axvline(0, color='#9caaaf', lw=1); ax.invert_yaxis()
        ax.set_yticks(range(len(forest)), [DOMAINS[row['domain']] for row in forest])
        ax.set_xlabel('岭回归减按量的覆盖率差（百分点）')
        ax.scatter([], [], marker='o', color=TEAL, label='预测延误强度')
        ax.scatter([], [], marker='D', color=OCHRE, label='预测总分钟')
        ax.legend(frameon=False, loc='lower right', fontsize=8)
        ax.grid(axis='x', color=GRID, lw=.8); ax.set_axisbelow(True)
        save(fig, 'external')

    fig, axes = plt.subplots(1, 2, figsize=(W, 3.0), layout='constrained')
    r = pd.DataFrame([s | {'month': a['month']} for a in x['turns']['replay'] for s in a['scenarios']])
    for (name, g), col, marker in zip(r[r.efficiency == .7].groupby('strategy'), [NAVY, TEAL, OCHRE], ['o', 's', '^']):
        summary = g.groupby('budget_per_100').sum(numeric_only=True)
        axes[0].plot(summary.index, 100 * summary.proxy / summary.inserted, color=col, label=SCENARIOS[name], marker=marker, ms=4, lw=1.4)
        axes[1].plot(summary.index, summary.inserted / summary.proxy.replace({0: np.nan}), color=col, marker=marker, ms=4, lw=1.4)
    axes[0].set(xlabel='每百个周转新增分钟', ylabel='每百投入分钟代理收益', ylim=(0, 35))
    axes[0].legend(frameon=False, loc='upper right', fontsize=8)
    axes[1].set(xlabel='每百个周转新增分钟', ylabel='只覆盖分钟费用时的价值倍数', ylim=(0, None))
    for ax in axes: yg(ax)
    tag(axes[0], '(a)'); tag(axes[1], '(b)')
    save(fig, 'replay')

    pressure = pd.DataFrame(x['turns'].get('stress_replay', []))
    if not pressure.empty:
        stress = pressure.groupby(['strategy', 'cap_pct', 'efficiency'])[['proxy', 'inserted']].sum()
        stress['return'] = 100 * stress.proxy / stress.inserted
        fig, axes = plt.subplots(1, 2, figsize=(W, 2.95), layout='constrained', sharex=True, sharey=True)
        for ax, eff in zip(axes, (.35, .70)):
            for name, col, marker in zip(PRESSURE, [NAVY, '#68716f', TEAL, OCHRE], ['o', 's', '^', 'D']):
                sub = stress.loc[name].xs(eff, level='efficiency')
                ax.plot(sub.index, sub['return'], marker=marker, label=PRESSURE[name], color=col, lw=1.3, ms=5)
            ax.set(title=f'假定吸收效率 {eff:.0%}', xlabel='单元投放上限（%）', xticks=[25, 40]); yg(ax)
        axes[0].set_ylabel('每百投入分钟代理收益'); axes[0].set_ylim(bottom=0)
        axes[1].legend(frameon=False, fontsize=7.5)
        tag(axes[0], '(a)'); tag(axes[1], '(b)')
        save(fig, 'capacity')


def report_md(x):
    audit = x['audit']
    count = x['flight_count']
    total_a = sum(r['arrivals'] for r in audit)
    total_l = sum(r['arrivals_late'] for r in audit)
    cancellation = sum(r['cancellations'] for r in audit)
    ambiguous = sum(r.get('ambiguous_status',0) for r in audit)
    ambiguous_months = sum(r.get('ambiguous_status',0)>0 for r in audit)
    m = x['turns']['mechanism']['all'][0]
    wx = x['turns'].get('weather',{})
    top = x['tops'][0]
    q3 = {z['domain']:z['monthly'] for z in x['q3']}
    same = m['same_delta_pp']; other = m['other_delta_pp']
    q25_meta = next(z for z in x['q3'] if z['domain'] == 'year_2025')
    q25_intensity_gap = q25_meta['model_minus_volume_pp']
    q4 = [s for z in x['turns']['replay'] for s in z['scenarios'] if s['budget_per_100']==100 and s['efficiency']==.7]
    parts = []

    def p(value):
        parts.append(value.strip())

    p(f'''---
title: 美国国内航班延误传播与周转缓冲配置
subtitle: 商务数据分析与应用课程期末研究报告
date: 2026 年 12 月 3 日 | 证据快照 {x['snapshot']}
lang: zh-CN
---

**组员姓名、学号、专业班级及分工：** 待本组据实填写；分工占比合计 100%，单人不少于 20%。

## 摘要

审计快照包含 {len(audit)} 个通过质检的 BTS 月和 {count:,} 条报告记录，另以 {len(legacy)} 个 ASA 月补足目标期历史描述。可重建的同机衔接边有 {m['edges']:,} 条；同机晚到差 +{m['same_delta_pp']:.2f} 个百分点、异机对照差 +{m['other_delta_pp']:.2f} 个百分点，差上加差 +{m['excess_pp']:.2f} 个百分点（按运营周重抽的 95% 区间 {m['ci_pp'][0]:.2f}–{m['ci_pp'][1]:.2f}）。异机差不为零，仍不能排除共同冲击。预测检验也依赖目标定义：2025 年固定测试中，延误强度排名 Top 10% 覆盖的分钟比按量少 {abs(q25_intensity_gap):.2f} 个百分点；直接预测总分钟的模型相对按量基线为正，但留出和真实决策时点仍受限。100 分钟预算、70% 吸收效率下，历史负担规则较均匀抽签每百个投入分钟增加 {next(r for r in x['turns']['replay_contrasts'] if r['budget_per_100']==100 and r['efficiency']==.7 and r['strategy']=='risk')['proxy_per_100_difference']:.2f} 个代理吸收分钟。代理值不等于已实现收益；因真实机位、机组、班表容量和边际成本尚未核验，本报告建议先补证，不建议直接增配。

**证据完成度与外推边界：** 本稿纳入 BTS 报告版、ASA 历史补档、NOAA 站点观测、T-100、FAA 年度登机量及 OPSNET 机场月数据，并完成逐月审计、来源对账、同机/异机比较、时间与分组留出诊断及固定预算回放。OPSNET 是独立来源的机场月交叉核对，不是逐航班外部验证；留出诊断仍来自同一 BTS 报告制度。真实成本、容量和现场因果试点尚未取得，因此本报告提出有条件的试点验证清单，不建议直接真实增配。历史档案的覆盖与可用范围见第 4.1 节。

# 1 选题背景及问题提出

计划增加周转间隔有运营代价。延误总量高可能只是航班量大；在天气或设施压力同步出现时，观测到的同机延误也不一定能够靠延长周转缓解。本研究依次问：负担在哪里，同机链路能解释多少关联，哪些单元在事前可以排入关注名单，同样资源该怎样分配。管理单元为机场、报告承运人和四小时本地计划出港时段的组合。

# 2 商务数据分析的技术路线

**逐月真实航班和站点观测 → 覆盖与状态审计 → Q1 风险分布 → Q2 同机与异机比较 → Q3 事前信息约束下的排序 → Q4 同分钟回放 → 外部验证范围与试点条件。** 每步保留分母与证据引用；任何一步没有结论时，下游保留规则基线或明确暂缓。

# 3 商务数据分析工具

Python 从原压缩包分块读取，Arrow 和 Parquet 仅保留分析字段，不落地解压 CSV；DuckDB 聚合、对账和同机匹配，pandas 与 scikit-learn 生成回放表和正则化排序。Matplotlib 生成矢量图，Word 和 XeLaTeX PDF 共用正文及证据数值。静态交互页只用聚合数据，可离线核查；可选本地问答通过模型分流主题，数值由同快照的确定性证据返回。

# 4 商务数据分析过程

## 4.1 数据描述与审计

| 材料 | 已有证据 | 不可据此得出的结论 |
|---|---|---|
| BTS 报告承运人 | 审计通过 {len(audit)} 月 / 目标 {x['target']} 月；官方目录见 {x['catalogue']} 个唯一月 | 下载目录不是入库事实；到港晚到不涵盖取消或备降 |
| NOAA ISD / GHCNh | 逐站逐年核验，联结范围及缺口见 Q2 | 只验证有合格观测的交集，不能据此把其余机场视为正常天气 |
| FAA 年度登机量 | 2024–2025 共 12 个机场，与 BTS 到港负担并列 | 登机人次不是延误旅客，不能识别运行冲击 |
| FAA OPSNET | 12 个同站机场 × 24 个月，共 288 个机场月；发生地与系统影响延误分别保留 | FAA 与 BTS 记录制度、结局和分母不同；机场月交叉核对不等于独立逐航班外检 |
| BTS 状态旗标 | {ambiguous:,} 条取消与备降同时为 1 的冲突记录，分布于 {ambiguous_months} 个月 | 冲突记录单列排除；不重复计入取消、备降或到港风险分母 |

![图 1　目标月份覆盖。格子显示审计状态，不以连接线填补空白。](figures/coverage.png)

正常到港晚到率采用有效到港分母。全部报告记录为 {count:,}，其中到达原定目的地且有到港延误值的 {total_a:,} 条，达到 15 分钟晚到阈值的 {total_l:,} 条，晚到率 {100*total_l/total_a:.2f}%；取消 {cancellation:,} 条，全部报告记录取消率 {100*cancellation/count:.2f}%。备降、晚点缺失和状态双标单列，不填 0。全期发现 {ambiguous:,} 条同时标为取消和备降的冲突记录，分布在 {ambiguous_months} 个月；均从互斥运营状态与到港结局分母排除，并逐月披露。逐月机场聚合的报告行、互斥取消、互斥备降、状态冲突、有效到港、晚到数和晚到分钟均与源审计对账。

''')
    legacy = x['legacy']['coverage']
    if legacy:
        p(f'''**早期历史补档。** UC Davis 存档中的 ASA 航班数据，在 1989 和 2000 年共 {len(x['legacy']['overlap'])} 个重叠月份，与 BTS 的记录、有效到港、晚到、取消、备降及晚到分钟六项总量逐月完全一致。仅纳入 1990 至 1999 年的 {len(legacy)} 个非重叠月、{sum(r['records'] for r in legacy):,} 条记录。两层合计 {len(audit)+len(legacy)} / {x['target']} 月、{x['archive_count']:,} 条历史记录。对账不代表逐航班验证；缺少稳定标识的补档只进入总体历史描述，不进入机场排名、周转重建、排序或配置比较。''')
    if x['t100']:
        matched = [r for r in x['t100']['comparison'] if r['common_pairs']]
        bs, ts = [sum(r[k] for r in matched) for k in ('bts_common','t100_common')]
        un = [r['month'] for r in x['t100']['comparison'] if not r['common_pairs']]
        p(f'''**T-100 运量交叉核对。** 按月、DOT 承运人和有向起降机场 ID 对齐，比较 BTS 非取消且有出港延误时间的记录与 T-100 F 类、座位数为正的执行班次。{len(matched)} 个月存在共同键；共同键 BTS 共 {bs:,} 条，T-100 共 {ts:,.0f} 班，相对差 {(ts-bs)/bs*100:+.2f}%。这是总量对账，不能因总差小就略去单元差异。无共同键月份：{'、'.join(un) or '无'}。本对照不校验逐航班延误或旅客时间损失。

![图 1b　BTS 与 T-100 的交集执行量。缺任一来源的月份不补点。](figures/t100.png)''')
    market = [r for r in x['marketing'].get('months',[]) if r['status']=='passed']
    if market:
        mk=pd.DataFrame(market)
        mk['one_to_one_share']=mk.one_to_one/mk.reporting_rows
        p(f"**报告版与营销版：跨产品同键核对。** 对 {len(market)} 个共同月，以本地计划日期/时刻、运营承运人及航班号、方向性机场 ID 匹配。一对一键为 {int(mk.one_to_one.sum()):,}；匹配覆盖占比为 {mk.one_to_one_share.min():.2%}–{mk.one_to_one_share.max():.2%}。一对多键为 {int(mk.one_to_many.sum()):,}，报告版重复键为 {int(mk.duplicate_reporting_keys.sum()):,}；未匹配报告版 {int(mk.reporting_only.sum()):,} 条、营销版 {int(mk.marketing_only.sum()):,} 条。营销版定义范围更大，不与报告版直接加总，也不构成独立样本。为避免窄栏挤压长表，105 个月的逐月对照保留在 `marketing.json` 与离线交互页，按同一键导出复核。")
    p(f'''## 4.2 数据分析过程

### Q1 延误负担在哪里

近年趋势把取消与正常到港晚到拆成上下两轴，避免取消较多的月份因“没有到港延误记录”看起来风险更低。按目的机场比较总分钟及条件晚到率，不在原始分母不同的情况下直接比较大小。

![图 2　近年晚到与取消的月度走势。分母分别为有效正常到港与全部报告记录。](figures/trend.png)

在已审计样本中，{top['airport']} 的合计晚到分钟排名第一（{top['minutes']:,.0f} 分钟，条件晚到率 {top['rate']:.2f}%）。右图保留同批目的机场的条件晚到率。只有掌握流量、单位负担和上游衔接信息后才能把单元送入 Q2，而非按总分钟直接投入。

![图 3　按晚到总分钟选出前 12 个目的机场，再用同一排序并列每个机场的正常到港晚到率。](figures/burden.png)

![图 3b　主要到港机场的单位风险热力图。只比较同一月份，有效到港少于 100 条的格子留空。](figures/heatmap.png)

到港延误分为六个互斥区间，逐档核对有效到港分母；避免只展示平均值或将长尾折叠。航班份额不等同于总分钟损失份额。

![图 4　正常到港的互斥延误区间和样本比例。](figures/delay-bands.png)

日历对照先列报告记录量，再列有效到港晚到率；星期由计划航班日期确定，不使用 UTC 日期替代。

![图 4a　报告记录量与正常到港晚到率的星期分布。](figures/weekday.png)

前 16 条航线按超阈值晚到分钟排序。航班量与单班风险仍需结合机场层分母解读。

![图 4b　到港机场对的累计晚到分钟排序。](figures/routes.png)

原因代码是延误后的报告归类，不是外生冲击；并列有原因记录的航班规模，暴露分类缺失。

![图 4c　BTS 晚到原因报告分钟和有原因记录的航班规模。](figures/delay-causes.png)
''')
    if legacy:
        p('![图 3c　历史晚到率与取消率。按来源分别描线，来源交界及缺月均不连线。](figures/historical.png)')
    faa = [r for r in x['faa']['comparisons'] if r['status']=='passed']
    if faa:
        lead = '；'.join(f"{r['year']} 年为 {r['rank_correlation_with_late_minutes']:.2f} 和 {r['rank_correlation_with_late_rate']:.2f}" for r in faa)
        p(f'''**FAA 对照：规模不是单位风险。** 在与 NOAA 站点匹配共用的 12 个机场内，按 FAA 年度登机量与 BTS 晚到总分钟、条件晚到率分别计算秩相关：{lead}。两个年度的 BTS 均有 12 个完整月份供对照。FAA 数的是出港旅客，BTS 数的是报告承运人的正常到港及晚到分钟；不同总体不直接相除，也不把登机人数当作受延误影响人数。该有限交集不代表全美机场，相关性仅作描述。

![图 3d　登机量名次与晚到分钟名次。每点为一个机场，两轴均为 12 个机场内相对名次，虚线为名次相同。](figures/faa.png)''')
    composition = x['q1'].get('standardization',[])
    if composition:
        p('''**构成校正。** 以较早年份同月份、同承运人的有效到港构成为固定权重。两年均至少有 100 次有效到港的组合才进入共同样本；较晚年份的实际权重与固定权重之差记作构成差。此分解不控制同一航司内部的航线和时段变化。

| 对照年 | 共同月份 | 承运人月 | 原始差 pp | 同构成差 pp | 构成差 pp |
|---|---:|---:|---:|---:|---:|''')
        for r in composition:
            p(f"| {r['year_a']} 至 {r['year_b']} | {len(r['months'])} | {r['common_carrier_months']} | {r['raw_diff_pp']:+.2f} | {r['standardized_pp']:+.2f} | {r['mix_pp']:+.2f} |")
    p(f'''### Q2 同机传播与共同冲击

使用报告记录的机尾、起降机场、计划时刻和签名延误。以 IANA 时区将本地计划出港转换为 UTC，以计划航程推算到港，再用计划和实际本地时分、实际航程及前后机场连续性反查；排除夏令时重复/不存在小时、时间冲突、取消、备降及月界两天。只保留按计划排序相邻、实际不倒序且间隔 20–240 分钟的边。对每条可以配对的记录，在同机场、本地运营日、承运人、四小时出港段和 30 分钟计划间隔桶内，用固定排序选择不同机尾对照。对照检验关联，不能模拟未观测排班和实际配对干预。

![图 5　上游晚到与后序出港延误的同机和异机对照。相同配对样本，不把异机当作无影响。](figures/mechanism.png)

{m['edges']:,} 条可对照边上，差上加差为 {m['excess_pp']:.2f} 个百分点，运营周区块重抽样 95% 区间 [{m['ci_pp'][0]:.2f}, {m['ci_pp'][1]:.2f}]。固定配对中异机差仍不为零，说明不能仅凭原始同机条件率给出传播归因。此处还未完成逐边人工复查、多个时间安慰剂和真实容量控制。
''')
    ops=x['opsnet']; om=ops['metrics']
    annual_ops='；'.join(f"{r['year']} 年 12 个机场的机场年均秩相关 {r['airport_mean_spearman']:+.3f}" for r in om['annual'])
    lo,hi=om['within_airport_cluster_bootstrap_95_ci']
    p(f'''**FAA OPSNET：机场共同压力与机尾传播分别检验。** 在 12 个同站机场的 2024–2025 年完整交集（288 个机场月）中，BTS 出港晚到率与 FAA 每千次运行的“发生地延误次数”总体 Spearman $\\rho$={om['pooled_spearman_occurrence_rate_vs_bts_departure_late_rate']:+.3f}；先在机场内去均值后的月度 Pearson r={om['within_airport_pearson_after_monthly_airport_demeaning']:+.3f}，按机场整群重抽样 95% 区间 [{lo:+.3f}, {hi:+.3f}]。但把月度压缩到机场年均后，{annual_ops}。月度共变不能替代跨机场风险排序；它提供独立来源的背景关联，不证明由何种冲击引起，更不能把机场月关系归因到某架飞机。FAA 发生地延误计数、系统影响延误分钟及 BTS 计划出港晚到采用不同记录制度与分母，所有指标分开保留，不直接换算。OPSNET 仅覆盖该 12 机场交集的 2024–2025 完整月，不外推全美。''')
    p('![图 5a　OPSNET 机场月延误发生率与 BTS 出港晚到率：上图为月度联合，下图为机场年均；不拟合因果线。](figures/opsnet.png)')
    if wx:
        p(f"NOAA 气象最多回看 90 分钟，在 {wx['station_edge_candidates']:,} 条站点机场衔接中覆盖 {wx['covered']:,} 条。先按站点名册的 ICAO 和 WBAN 对接，再把 GHCNh 的能见度由公里转换成米。2024–2025 使用 ISD 已标志记录；2026 的 GHCNh 分为质量码为良好和无质量标志的 METAR 数值筛查两层，后者不是质量确认。按高风（至少 10 m/s）或低能见度（至多 3,000 m）分层；这些事后观测不进入事前模型，也不能排除天气以外的共同冲击。")
        if wx.get('strata'):
            p('''| 观测年 | 观测筛查 | 联结边 | 一般天气差 pp | 高风或低能见度差 pp |
|---|---|---:|---:|---:|''')
            tier_names = {'isd_flagged':'ISD 有质量标志','ghcn_flagged':'GHCNh 良好码',
                          'ghcn_unflagged':'GHCNh 未标志'}
            for s in wx['strata']:
                contrasts = [s[k][0]['excess_pp'] if s[k] else None for k in ('ordinary','high_wind_or_low_visibility')]
                contrasts = [f'{v:+.2f}' if v is not None else '支持不足' for v in contrasts]
                p(f"| {s['year']} | {tier_names[s['quality_tier']]} | {s['covered']:,} | {' | '.join(contrasts)} |")
        for label,key in [('常态或未达到设定阈值','ordinary'),('高风或低能见度','high_wind_or_low_visibility')]:
            if wx[key]:
                z=wx[key][0]
                p(f"- {label}：可配对边 {z['edges']:,}，同机相对异机差 {z['excess_pp']:.2f} 个百分点。")
    p(f'''### Q3 事前排序与规则基线

目标是机场 × 报告承运人 × 四小时本地出港段在评估月的延误分钟贡献。训练结局截止 2024 年 12 月，含 {next(r for r in x['q3'] if r['domain']=='year_2025')['training_rows']:,} 条场景观测；特征按假设两个月滞后构造。岭回归系数固定为 `alpha=40`，机场、承运人、时段、季节作为 OneHotEncoder 分类特征，历史强度和航班量标准化，按场景班量平方根加权。未核实所有输入历史表的真实发布日期，因此结论限于滞后特征诊断，不称为真实 D-1 或可部署预测。按月选同一候选集前 10%，与按量、历史单位强度和预测总分钟规则对比；指标为候选场景覆盖到的观察延误分钟份额，不是逐航班准确率或概率校准。月配对区间以月份为单位，以固定随机种子 `20261203` 重抽 2,000 次。

![图 6　固定 Top 10% 的负担覆盖。纵轴是候选集可观测到的出港延误分钟份额。](figures/ranking.png)

| 评估域 | 月数 | 岭回归覆盖 | 按量 | 历史负担 | 相对按量差 95% 区间 pp |
|---|---:|---:|---:|---:|---|
''')
    qmeta = {z['domain']:z for z in x['q3']}
    for name in DOMAINS:
        rows = [r for r in q3[name] if r['model'] is not None]
        avg = [f'{100*np.mean([r[key] for r in rows]):.2f}%' if rows else '未评估' for key in ('model','volume','historical')]
        ci = qmeta[name].get('paired_month_ci_pp')
        interval = f'{ci[0]:+.2f} 至 {ci[1]:+.2f}' if ci else '样本不足'
        p(f"| {DOMAINS[name]} | {len(rows)} | {' | '.join(avg)} | {interval} |")
    p('区间以同月策略差为基础重抽样，保留共同月份；不代表不同机场或未来年份的预测区间。冷启动评分排除留组信息的开发聚合，但仍以事后可观测名单定义候选，不作实际可用承诺。')
    p('''**改用总分钟排序。** 预估总分钟 = 每百班强度预测 × 滞后航班量 ÷ 100。冷启动用开发侧同四小时时段的通用量，不查看目标组历史或实际执行量。以相同候选、名额及月份重算；历史总分钟规则只用同口径的历史强度和量。这个目标对照是在已有分析基础上补做的，不称为未接触的盲测。

<!--TEX_PAGEBREAK_TOTAL_MINUTE_TABLE-->

| 评估域 | 总分钟模型 | 历史总分钟 | 模型减按量 pp | 95% 配对月区间 pp |
|---|---:|---:|---:|---|''')
    for name in DOMAINS:
        rows = [r for r in q3[name] if r['ridge_minutes'] is not None]
        if not rows:
            continue
        avg = [100*np.mean([r[key] for r in rows]) for key in ('ridge_minutes','historical_minutes')]
        obj = qmeta[name]
        ci = obj['aligned_month_ci_pp']
        interval = ' 至 '.join(f'{v:+.2f}' for v in ci) if ci else '样本不足'
        p(f"| {DOMAINS[name]} | {avg[0]:.2f}% | {avg[1]:.2f}% | {obj['aligned_minus_volume_pp']:+.2f} | {interval} |")
    if any(z.get('paired_month_ci_pp') for z in x['q3']):
        p('![图 6a　以延误强度和直接预测总分钟为目标的模型，各自相对按量规则的覆盖差及配对月 95% 区间。跨零表示该目标下未能稳定优于按量。](figures/external.png)')
    fixed = q3['year_2025']
    if fixed:
        pred, vol = [100*np.mean([r[key] for r in fixed if r['model'] is not None]) for key in ('model','volume')]
        p(f'2025 固定测试的月均覆盖率：岭回归 {pred:.2f}%，按量 {vol:.2f}%，差 {pred-vol:+.2f} 个百分点。每个单元的延误强度与对系统总分钟的贡献不是同一个目标；即使模型能推断强度，也不能据此推断在本目标下比按量配置更好。')
        w = qmeta['year_2025'].get('without_2020_minus_volume_pp')
        if w is not None:
            p(f'删去 2020 年训练结局再拟合后，2025 年相对按量的覆盖差为 {w:+.2f} 个百分点；候选和测试月未变。该对照评估特殊年份对拟合的影响，不删减真实测试样本。')
    if q3['year_2026']:
        calendar = set(r['month'][5:] for r in q3['year_2026'])
        peer = [r for r in fixed if r['month'][5:] in calendar]
        if peer:
            a, b = [100*np.mean([r['model']-r['volume'] for r in g if r['model'] is not None]) for g in (peer, q3['year_2026'])]
            p(f'同期比较：2025 与 2026 共同覆盖月份里，岭回归相对按量的覆盖差分别为 {a:+.2f} 和 {b:+.2f} 个百分点。留出机场、承运人与联合域要分别复核，不能把某个域胜出理解为连续年份都能改善。')
    p('''没有事前候选清单、观测发布日期、块区间和校准验收前，不用模型替换规则。本轮 Q4 使用冻结历史周转负担规则，并保留按量基线，不接入未经放行的模型。

### Q4 同预算回放与经济阈值

对计划间隔内的已观测合格周转，历史计划间隔第 20 分位代理最短周转；用上游正晚到减去原有余量，并以上游超余量、后序实际正晚到和新增 5 分钟的最小值作为可吸收量上限。用零、35%、70%、100% 效率假设；每百个合格周转预算设 50、100、200 分钟，策略按相同实际消耗打平。该回放依赖事后可重建的周转，未建模机位、机组和航班频次约束。

![图 7　效率 70% 的代理收益率和每避免一代理分钟所需的最低单位价值。右图不含固定费和机会成本，不能作运营价格。](figures/replay.png)

| 策略 | 实际新增分钟 | 可吸收代理分钟 | 每百投入分钟代理收益 |
|---|---:|---:|---:|''')
    for name,label in SCENARIOS.items():
        inserted = sum(r['inserted'] for r in q4 if r['strategy']==name)
        proxy = sum(r['proxy'] for r in q4 if r['strategy']==name)
        if inserted:
            p(f'| {label} | {inserted:,} | {proxy:,.0f} | {100*proxy/inserted:.2f} |')
    delta = next((r for r in x['turns'].get('replay_contrasts',[]) if r['budget_per_100']==100 and r['efficiency']==.7 and r['strategy']=='risk'), None)
    if delta and delta['paired_month_ci']:
        lo,hi = delta['paired_month_ci']
        p(f"按历史周转负担相对均匀抽签，每百个新增分钟的代理吸收量差为 {delta['proxy_per_100_difference']:+.2f} 分钟，配对月 95% 区间 [{lo:+.2f}, {hi:+.2f}]。区间不含效率、运营容量及真实成本的不确定性。")
    p('''上表为每百个合格周转 100 分钟、吸收效率 70% 的聚合复算。零效率输出为 0，任何代理收益不超过投入。实际净收益须以核验成本计算：每个方案的盈亏平衡单位延误价值为（缓冲分钟成本 + 固定启用成本 + 机会成本）÷ 代理可吸收分钟；吸收量为 0 时没有有限盈亏平衡价。当前缺少可核验价格与真实容量，等货币预算和美元净收益均不作排名。''')
    risk_b = sum(r['inserted'] for r in q4 if r['strategy']=='risk')
    risk_d = sum(r['proxy'] for r in q4 if r['strategy']=='risk')
    if risk_d:
        p(f'即便暂不计固定费和机会成本（仅作为下限），按负担方案每减少一代理分钟的价值也需至少达到新增缓冲单位成本的 {risk_b/risk_d:.2f} 倍，才能覆盖分钟成本。实际投入应使用上面的完整阈值。')
    pressure=pd.DataFrame(x['turns'].get('stress_replay',[]))
    if not pressure.empty:
        example=pressure[(pressure.cap_pct==25)&(pressure.efficiency==.70)]
        totals=example.groupby('strategy')[['inserted','proxy']].sum()
        best=totals.proxy.idxmax()
        p(f'''**假设容量压力测试。** 每月预算仍为每百个周转 100 分钟，5 分钟为一个投放块。每个机场、承运人、时段单元分别最多投放当月合格边的 25% 或 40%，向下取整；这是用事后候选构造的假设上限，不是机位容量。各策略使用同一固定次序抽取单元内候选，实际投入取预算与可投容量中的较小值。均值策略按 2024 年历史代理均值给单元排序，保守规则按历史月均值的下四分位数排序，仅使用至少 6 个各有至少 10 条边的历史月份。相同块成本和单元上限下，按冻结分数依次分配可最大化该分数对应的代理目标，不代表运营最优。25% 上限、70% 效率时，{PRESSURE[best]}观察期代理产出最高，每百投入分钟为 {100*totals.loc[best,'proxy']/totals.loc[best,'inserted']:.2f} 分钟；这只是历史回放比较。

![图 7a　假设单元容量与吸收效率下的策略对照。与图 6 的资格集合不同，只在本图内比较。](figures/capacity.png)''')
    p('''## 4.3 跨域验证与结论边界

| 迁移轴 | 机制比较 | 排序 | 策略与放行 |
|---|---|---|---|
| 换年份 | 2025 和 2026 分开重算同机/异机差 | 固定开发截止；2026 与 2025 按相同月份另比 | 新年度价格、容量未核验，气象只覆盖站点交集 |
| 换机场 | ID 预定分组，按可配对边单独统计 | 留出组诊断，未证明冷启动时有同等候选集 | 不跨机场批准部署 |
| 换承运人 | 按报告承运人 ID 分组 | 未确认共享代码和合并集团映射 | 不跨承运人推广 |
| 联合留出 | 给出实际支持和区间条件 | 仅离线诊断 | 独立新域未放行 |

下表报告各域的机制诊断，不代表这些域通过运营放行。

| 机制域 | 可配对边 | 同机相对异机差 | 运营周数 |
|---|---:|---:|---:|''')
    for name in ('2025','2026','airport_split','carrier_split','joint_2026'):
        z = x['turns']['mechanism'].get(name,[])
        if z:
            row=z[0]
            domain_name = {'airport_split':'留出机场','carrier_split':'留出承运人','joint_2026':'2026 联合留出'}.get(name,name)
            p(f"| {domain_name} | {row['edges']:,} | {row['excess_pp']:.2f} pp | {row['weeks']} |")
    block = x['turns'].get('replay_domains',{})
    if block:
        p('''同分钟策略另在各域回放，历史周转负担相对抽签；预算每百周转 100 分钟，效率 70%。跨年行统一仅比较 1–9 月。留出机场、承运人时开发侧排除触及留出组的周转边，以未留出的维度重建规则；候选仍是事后可重建的周转，故不等于已验证冷启动部署。

| 回放域 | 月数 | 每百投入分钟差 | 配对月 95% 区间 |
|---|---:|---:|---:|''')
        for name,entries in block.items():
            z = next((r for r in entries if r['strategy']=='risk' and r['budget_per_100']==100 and r['efficiency']==.7),None)
            if z:
                interval = ' 至 '.join(f'{v:+.2f}' for v in z['paired_month_ci']) if z['paired_month_ci'] else '样本不足'
                p(f"| {DOMAINS[name]} | {z['months']} | {z['proxy_per_100_difference']:+.2f} | {interval} |")
    p('''同一 BTS 报告制度下的留组不是在另一数据生成系统上的独立验证；NOAA 数据只用于复核部分共同冲击。缺容量、价格或联合样本时，不用总体平均掩盖这些限制。

# 5 结果分析与讨论

**本轮结论：暂缓真实投放。** 试点候选须同时具备决策时点真实可得的排序、经负对照的周转信号、同样本同预算回放、现场容量与可核验成本。当前应先检查原始排班、机位/机组占用、航班频次及已有恢复政策，判断错峰是否比增加周转缓冲更可行。真实试点需锁定对照运营日，预登记分钟成本、尾部晚点、取消与后续拥堵保护指标及停止阈值。研究不直接改动机场调度。

**复核入口。** 数据月档与每个 SHA-256 位于 `research.json`，衔接覆盖、异机比较、天气和回放归 `turns.json`，T-100、FAA 对照分别位于 `t100.json`、`faa.json`。交互页面的覆盖、趋势、迁移和沙盘均链接到该快照。一键重新计算须先恢复月档；聚合结果本身不能重建逐航班历史。

**参考与外部数据。** [FAA OPSNET 查询页与标准报告](https://www.aspm.faa.gov/opsnet/sys/Delays.asp)；[OPSNET 数据使用及报告字段手册](https://aspmhelp.faa.gov/index/OPSNET_Manual.html)；[BTS 报告字段字典](https://www.transtats.bts.gov/Fields.asp?gnoyr_VQ=FGJ)；[BTS 月档入口](https://www.transtats.bts.gov/PREZIP/)；[UC Davis ASA 历史档案](https://www.stat.ucdavis.edu/~duncan/Data/rdatasciencecases/Airline)；[BTS T-100 源](https://www.transtats.bts.gov/)；[NOAA ISD 产品](https://www.ncei.noaa.gov/products/land-based-station/integrated-surface-database)；[NOAA GHCNh 字段与质量说明](https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcnh_DOCUMENTATION.pdf)；[FAA 登机量统计](https://www.faa.gov/airports/planning_capacity/passenger_allcargo_stats/passenger)；[FAA 年度机场登机量来源及经济评价参考](https://www.faa.gov/regulations_policies/policy_guidance/benefit_cost)（未当作本场真实价格）；[Fleurquin 等（2013）的延误传播网络研究](https://doi.org/10.1038/srep01159)；[Brueckner、Czerny 与 Gaggero（2021）的航班缓冲研究](https://doi.org/10.1016/j.tre.2021.102333)；[Roberts 等的空间分块交叉验证研究](https://doi.org/10.1111/ecog.02881)。图表、报告生成与复核中的可复现流程原则亦参考 Kassis、Agarwal、He、Patel 与 Brueckner（2026），*Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents*，arXiv:2609.00065，DOI: 10.48550/arXiv.2609.00065。

## 小组分工

| 组员 | 工作内容 | 工作占比 |
|---|---|---|
|  |  |  |
|  |  |  |
|  |  |  |
|  |  |  |
|  |  |  |

请在「组员」列填写姓名、学号与专业班级；按实际人数增减表格行，合计 100%，单人不少于 20%。''')
    # Keep contiguous pipes and bullets in one Pandoc syntactic block.
    text = '\n\n'.join(parts)
    return text.replace('|\n\n|', '|\n|') + '\n'


def run(args):
    proc = subprocess.run(args,cwd=REPORT, text=True, encoding='utf-8',errors='replace',capture_output=True)
    if proc.returncode:
        raise RuntimeError(f'{args[0]} failed: {proc.stdout[-4500:]}\n{proc.stderr[-4500:]}')
    return proc.stdout


def slides(x):
    m = x['turns']['mechanism']['all'][0]
    q = next(r for r in x['q3'] if r['domain']=='year_2025')
    md = f'''---
title: 美国国内航班延误与周转缓冲
subtitle: 商务数据分析与应用 · 快照 {x['snapshot']}
---

## 同样的缓冲分钟应该投向哪里

- 先区分负担、传播、事前可见风险和可干预的分钟。
- 目前建议补证，不直接增加机场周转缓冲。

## 样本覆盖与跨源对账

![通过审计 {len(x['audit'])} 月，{x['flight_count']:,} 条报告记录](figures/coverage.png){{width=72%}}

## 总分钟与条件晚到率的排序不同

![同一批目的机场的总量与单航班风险](figures/burden.png){{width=87%}}

## 拥堵不能都归因于同机传播

![同机及异机差，含 {m['edges']:,} 条可对照边](figures/mechanism.png){{width=90%}}

## FAA OPSNET 机场月交叉核验

![同站 12 机场、2024–2025 共 288 个机场月](figures/opsnet.png){{width=78%}}

- 月度相关不等于机场年均排序，更不能归因到同机传播。
- FAA 延误定义和 BTS 出港分母不同；不换算、不作因果结论。

## 保留按量基线

![同候选集、固定前 10% 名额、相同观察月份](figures/ranking.png){{width=82%}}

## 固定分钟比较配置效率

![预算前沿，代理收益不等于实际节省](figures/replay.png){{width=85%}}

## 决策仍限在验证范围内

- 年份、机场、报告承运人及联合留出分别评分。
- 价格、机位、机组和航班频次限制未核验，暂不批准真实增配。
- 下一步核对现场台账、预登记对照组与停止条件。

## 演示与答疑

- 从机场筛选到同机对照，切换预算和效率并导出结果。
- 区分数据对账、OPSNET 机场月交叉核对、同源留出与运营因果验证。
'''
    (REPORT / 'briefing.md').write_text(md, encoding='utf-8')
    run(['pandoc','briefing.md','--slide-level=2','-o','briefing.pptx'])
    (REPORT / 'briefing-notes.md').write_text('''# 汇报提纲

10 分钟：问题 1 分钟，来源及缺口 1.5 分钟，Q1 与 Q2 2.5 分钟，Q3 与外检 2 分钟，Q4 与试点 2 分钟，网页演示 1 分钟。另留 2 分钟问答。重要反例：异机差不为零；按量规则在固定测试中胜过模型；分钟收益不等于盈利。
''',encoding='utf-8')


def style_docx(path):
    '''Give the Pandoc Word export a designed, journal-like look (fonts, headings, margins, footer).'''
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    d = Document(str(path))
    idx = {}
    for s in d.styles:
        if s.name:
            idx.setdefault(s.name.lower(), s)

    def sty(*names):
        for nm in names:
            if nm.lower() in idx:
                return idx[nm.lower()]
        return None

    NAVY = RGBColor(0x17, 0x32, 0x46); TEAL = RGBColor(0x14, 0x64, 0x5F)
    GRAY = RGBColor(0x5A, 0x6B, 0x72); INK = RGBColor(0x22, 0x33, 0x3B)
    for sec in d.sections:
        sec.top_margin = Cm(2.3); sec.bottom_margin = Cm(2.2)
        sec.left_margin = Cm(2.3); sec.right_margin = Cm(2.3)

    def setfonts(style, latin='Times New Roman', cjk='宋体'):
        try:
            rf = style.element.get_or_add_rPr().get_or_add_rFonts()
            rf.set(qn('w:ascii'), latin); rf.set(qn('w:hAnsi'), latin); rf.set(qn('w:eastAsia'), cjk)
        except Exception:
            pass

    for name in ('Normal', 'Body Text', 'First Paragraph', 'Compact'):
        s = sty(name)
        if not s:
            continue
        setfonts(s); s.font.size = Pt(10.5); s.font.color.rgb = INK
        try:
            s.paragraph_format.line_spacing = 1.4; s.paragraph_format.space_after = Pt(4)
        except Exception:
            pass
    for name in ('Body Text', 'First Paragraph', 'Compact'):
        s = sty(name)
        if not s:
            continue
        try:
            pf = s.paragraph_format
            pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY; pf.first_line_indent = Pt(21)
        except Exception:
            pass

    def head(names, sz, col, before):
        s = sty(*names)
        if not s:
            return
        setfonts(s, 'Arial', '黑体'); s.font.size = Pt(sz); s.font.bold = True
        try:
            s.font.color.rgb = col
            pf = s.paragraph_format; pf.space_before = Pt(before); pf.space_after = Pt(6); pf.keep_with_next = True
        except Exception:
            pass

    s = sty('Title')
    if s:
        setfonts(s, 'Arial', '黑体'); s.font.size = Pt(20); s.font.bold = True
        try:
            s.font.color.rgb = NAVY
            s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            s.paragraph_format.space_before = Pt(26); s.paragraph_format.space_after = Pt(6)
        except Exception:
            pass
    s = sty('Subtitle')
    if s:
        setfonts(s, 'Arial', '黑体'); s.font.size = Pt(12)
        try:
            s.font.color.rgb = TEAL; s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            s.paragraph_format.space_after = Pt(2)
        except Exception:
            pass
    s = sty('Date')
    if s:
        setfonts(s); s.font.size = Pt(10)
        try:
            s.font.color.rgb = GRAY; s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        except Exception:
            pass
    head(('Heading 1',), 16, NAVY, 14)
    head(('Heading 2',), 13.5, TEAL, 10)
    head(('Heading 3',), 11.5, NAVY, 9)
    for name in ('Image Caption', 'Caption', 'Table Caption'):
        s = sty(name)
        if not s:
            continue
        setfonts(s); s.font.size = Pt(9)
        try:
            s.font.color.rgb = GRAY; s.paragraph_format.space_before = Pt(2); s.paragraph_format.space_after = Pt(8)
        except Exception:
            pass
    for p in d.paragraphs:
        if p.style.name in ('Figure', 'Captioned Figure'):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    try:
        sec = d.sections[0]
        fp = sec.footer.paragraphs[0] if sec.footer.paragraphs else sec.footer.add_paragraph()
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = fp.add_run()
        f1 = OxmlElement('w:fldChar'); f1.set(qn('w:fldCharType'), 'begin')
        it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = 'PAGE'
        f2 = OxmlElement('w:fldChar'); f2.set(qn('w:fldCharType'), 'end')
        run._r.append(f1); run._r.append(it); run._r.append(f2)
    except Exception:
        pass
    d.save(str(path))


def _renumber_figs(text):
    '''Sequential figure numbering (captions + in-text cross references).'''
    fig_map = {'1b': '2', '2': '3', '3': '4', '3b': '5', '3c': '10', '3d': '11',
               '4': '6', '4a': '7', '4b': '8', '4c': '9', '5': '12', '5a': '13',
               '6': '14', '6a': '15', '7': '16', '7a': '17', '1': '1'}
    keys = sorted(fig_map, key=len, reverse=True)
    pat = re.compile('图 (' + '|'.join(re.escape(k) for k in keys) + ')')
    return pat.sub(lambda m: '图 ' + fig_map[m.group(1)], text)


def main():
    x = load(include_top_airports=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    WEB.mkdir(parents=True, exist_ok=True)
    figs(x)
    md = report_md(x)
    md = _renumber_figs(md)
    (REPORT / 'report.md').write_text(md, encoding='utf-8')
    run(['pandoc','report.md','-o','report.docx'])
    try:
        style_docx(REPORT / 'report.docx')
    except Exception as _e:
        print('docx style warning:', _e)
    texmd = (md.replace('<!--TEX_PAGEBREAK_TOTAL_MINUTE_TABLE-->', '')
             .replace('figures/coverage.png','figures/coverage.pdf').replace('.png)', '.pdf)'))
    # author line moves to the designed cover; drop it from the body for the PDF/TeX build only
    texmd = texmd.replace('**组员姓名、学号、专业班级及分工：** 待本组据实填写；分工占比合计 100%，单人不少于 20%。\n\n', '')
    texmd = texmd.replace('**组员姓名、学号、专业班级及分工：** 待本组据实填写；分工占比合计 100%，单人不少于 20%。', '')
    (REPORT / 'print.md').write_text(texmd, encoding='utf-8')
    run(['pandoc','print.md','--standalone','--template',str(ROOT / 'docs/publication/report-template.tex'),'-o','report.tex'])
    texfile = REPORT / 'report.tex'
    tex = texfile.read_text(encoding='utf-8')
    wrapped = {'lrrrrl':r'p{.20\linewidth}rrrrp{.20\linewidth}',
               'lrrrll':r'p{.08\linewidth}rrrp{.18\linewidth}p{.24\linewidth}',
               'lll':r'p{.23\linewidth}p{.34\linewidth}p{.34\linewidth}',
               'llll':r'p{.14\linewidth}p{.25\linewidth}p{.24\linewidth}p{.24\linewidth}'}
    tex = re.sub(r'(\\begin\{longtable\}\[\]\{\@\{\})([lr]+)(\@\{\}\})',
                 lambda m:m[1]+wrapped.get(m[2],m[2])+m[3], tex)
    anchor='\\textbf{改用总分钟排序。}'
    anchor_at=tex.find(anchor)
    table_at=tex.find(r'\begin{longtable}', anchor_at)
    if anchor_at < 0 or table_at < 0:
        raise ValueError('Cannot locate total-minute results table for page-aware layout')
    tex=tex[:table_at]+'\\clearpage\n'+tex[table_at:]
    # wrap the abstract in a framed box and append keywords (typeset PDF only)
    am = '\\subsection{摘要}\\label{ux6458ux8981}}'
    if am in tex:
        s = tex.index(am) + len(am)
        e = tex.index('\\hypertarget{ux9009ux9898', s)
        body = tex[s:e].strip()
        kw = '\n\n\\textbf{关键词：}航班延误传播；周转缓冲；同机—异机对照；分块重抽样；预算回放'
        tex = tex[:s] + '\n\\begin{abstractbox}\n' + body + kw + '\n\\end{abstractbox}\n\n' + tex[e:]
    texfile.write_text(tex,encoding='utf-8')
    for _ in range(2):
        run(['xelatex','-interaction=nonstopmode','-halt-on-error','report.tex'])
    slides(x)
    template = (ROOT / 'web/index.html').read_text(encoding='utf-8')
    compact = {k:v for k,v in x.items() if k != 'tops'}
    compact['q1'].pop('routes',None)
    (WEB / 'index.html').write_text(template.replace('/* SNAPSHOT */ null',
        json.dumps(compact, ensure_ascii=False, allow_nan=False).replace('<','\\u003c')),encoding='utf-8')
    for file in ('research.json','turns.json','faa.json','opsnet.json', *(['t100.json'] if x['t100'] else []), *(['marketing.json'] if x['marketing'] else []), *(['ai-review.json'] if x['ai_review'] else [])):
        copyfile(OUT / file, WEB / file)
    print(f'Published offline: {x["snapshot"]} · {x["flight_count"]:,} records')


if __name__ == '__main__':
    main()



