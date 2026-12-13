"""Second figure series (N01-N32): coverage, distribution, network, model and
optimisation evidence generated from the real analysis tables.

The series complements ``src/research/figures.py`` (U01-U24).  Every panel is
built from an existing table under ``data/research/tables``; nothing is
simulated.  Captions follow the same six-field protocol as the reports.
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm, Normalize
from matplotlib.patches import Patch
from matplotlib.dates import DateFormatter, MonthLocator
import numpy as np
import pandas as pd

from src.visualization import annotations, export, layouts, palettes, plots, theme
from src.visualization import registry as figure_registry
from src.visualization.typography import pt
from .common import AUDIT, FIGURES, FIGURE_REGISTRY, SOURCES, TABLES, fingerprint, load, relative

NAVY, BLUE, TEAL, ORANGE, RED, GRAY, LIGHT = (
    palettes.NAVY, palettes.BLUE, palettes.TEAL, palettes.ORANGE,
    palettes.RED, palettes.GRAY, palettes.LIGHT)
MUTED = palettes.MUTED
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def read(name):
    path = TABLES / name
    return pd.read_parquet(path) if path.suffix == ".parquet" else pd.read_csv(path)


def month_ticks(ax, step=24):
    ax.xaxis.set_major_locator(MonthLocator(bymonth=[1], interval=step // 12))
    ax.xaxis.set_major_formatter(DateFormatter("%Y"))


class Registry:
    """Collect N-series rows and merge them into the shared figure registry."""

    def __init__(self):
        self.rows = []
        self.snapshot = load(AUDIT / "scan.json")["frozen_snapshot"]

    def save(self, ident, report, title, question, dataset, frame, sample, denominator, uncertainty,
             draw, *, template="single", height_mm=None, source="BTS Reporting Carrier",
             role="empirical", limitation="仅对图示样本与定义成立。"):
        if any(row["figure_id"] == ident for row in self.rows):
            raise ValueError(f"duplicate figure id {ident}")
        if not isinstance(frame, pd.DataFrame) or frame.empty:
            raise ValueError(f"no plotted rows for {ident}")
        SOURCES.mkdir(parents=True, exist_ok=True)
        table = SOURCES / f"{ident}.csv"
        frame.to_csv(table, index=False, encoding="utf-8-sig", float_format="%.12g")

        width, height = layouts.size(template, height_mm)
        with plt.rc_context(theme.rcparams()):
            fig = plt.figure(figsize=(width, height), layout="constrained")
            try:
                draw(fig)
                written = export.save(fig, FIGURES, ident, png_dpi=300)
            finally:
                plt.close(fig)
        self.rows.append(dict(
            figure_id=ident, report_id=report, title=title, question=question, role=role,
            source=source, data_snapshot=(self.snapshot if source.startswith("BTS") else "CAAC-2025"),
            dataset=dataset, sample=sample, denominator=denominator, uncertainty=uncertainty,
            limitation=limitation, script="src/research/figures_extra.py", data=relative(table),
            source_sha256=fingerprint(table), pdf=relative(FIGURES / f"{ident}.pdf"),
            svg=relative(FIGURES / f"{ident}.svg"), bytes_pdf=written["bytes"]["pdf"]))

    def finish(self):
        summary = figure_registry.write(FIGURE_REGISTRY, self.rows)
        print(f"{summary['rows']} registered figures ({summary['new']} new/updated)")
        return summary


# ---------------------------------------------------------------------------
# 01 data coverage and quality
# ---------------------------------------------------------------------------
def coverage(r: Registry, m: pd.DataFrame):
    m = m.copy()
    m["year"] = m.month.str[:4].astype(int)
    m["mon"] = m.month.str[5:7].astype(int)
    matrix = m.pivot(index="year", columns="mon", values="records").reindex(
        index=range(m.year.min(), m.year.max() + 1), columns=range(1, 13))
    plotted = matrix.stack().rename("records").reset_index()

    def draw(fig):
        ax = fig.subplots()
        image = plots.heatmap(fig, ax, matrix.to_numpy(), matrix.index, MONTHS,
                              norm=LogNorm(vmin=np.nanmin(matrix.to_numpy()), vmax=np.nanmax(matrix.to_numpy())),
                              label="Reported records (log scale)", ystep=2)
        ax.set(ylabel="Calendar year", xlabel="")
        ax.set_title("Monthly reported-record volume, 1987-10 to 2026-09")
        annotations.n_note(ax, f"{len(m):,} months; blank = no local archive")
        return image

    r.save("N01", "01", "报告记录规模的月度覆盖日历",
           "348 个本地月份中，记录规模在哪些年份出现异常或断档？",
           "month-metrics.csv", plotted, f"{len(m)} 个月、{int(m.records.sum()):,} 条报告记录",
           "各月报告记录行数，不是有效正常到港", "分区完整枚举，不构造抽样区间", draw,
           template="single_tall")


def field_quality(r: Registry, m: pd.DataFrame):
    flags = ["tail_missing", "bad_dep_clock", "missing_ids", "arrival_missing",
             "status_conflict", "bad_status", "wrong_month", "dual_observed"]
    m = m.copy()
    m["year"] = m.month.str[:4].astype(int)
    yearly = m.groupby("year")[flags + ["records"]].sum()
    rates = 100 * yearly[flags].div(yearly.records, axis=0)
    plotted = rates.rename_axis("year").reset_index()

    def draw(fig):
        ax = fig.subplots()
        plots.heatmap(fig, ax, rates.to_numpy(), [str(y) for y in rates.index],
                      ["Tail\nmissing", "Bad dep.\nclock", "Key ID\nmissing", "Arrival\ndelay missing",
                       "Status\nconflict", "Invalid\nstatus", "Wrong\nmonth", "Dual\nobserved"],
                      cmap=palettes.sequential(), norm=Normalize(0, float(np.nanmax(rates.to_numpy()))),
                      label="Flagged share of monthly records (%)", ystep=2)
        ax.set(ylabel="Calendar year")
        ax.set_title("Field-level quality flags by year")

    r.save("N02", "02", "字段质量标志的年度矩阵",
           "哪些字段的质量随时间恶化，从而限制同机匹配与延误统计？",
           "month-metrics.csv", plotted, f"{len(m)} 个月、{int(m.records.sum()):,} 条记录",
           "各标志计数除以当月全部报告记录；标志之间可重叠",
           "分区枚举；标志口径见数据字典", draw, template="single_tall")


def retention(r: Registry, m: pd.DataFrame):
    steps = [("Reported records", m.records.sum()), ("Valid normal arrivals", m.arrivals.sum()),
             ("At least 15 min late", m.late15.sum()), ("At least 60 min late", m.late60.sum()),
             ("At least 180 min late", m.late180.sum())]
    frame = pd.DataFrame(steps, columns=["step", "records"])

    def draw(fig):
        ax = fig.subplots()
        y = np.arange(len(frame))
        colors = [NAVY, "#2F5C80", BLUE, ORANGE, RED]
        ax.barh(y, frame.records / 1e6, color=colors, height=0.66)
        for i, value in enumerate(frame.records):
            share = 100 * value / frame.records.iloc[0]
            ax.text(value / 1e6 + frame.records.max() / 1e6 * 0.012, i,
                    f"{value/1e6:,.1f} M  ({share:.1f}%)", va="center",
                    fontsize=pt("annotation"), color=palettes.INK)
        ax.set_yticks(y, frame.step)
        ax.invert_yaxis()
        ax.set_xlabel("Records retained (million)")
        ax.set_xlim(0, frame.records.max() / 1e6 * 1.28)
        ax.set_title("From reported records to the effective arrival denominator")
        ax.grid(axis="x", linewidth=0.5, color=palettes.SEMANTIC["grid"])

    r.save("N03", "02", "分析分母的保留漏斗",
           "从全部报告记录到 180 分钟晚到样本，各延误阈值的样本量如何收缩？",
           "month-metrics.csv", frame, f"{int(frame.records.iloc[0]):,} 条报告记录",
           "各层为不同延误阈值下的记录数；百分比以报告记录为分母", "全集枚举，不是抽样估计；层次不可相加", draw,
           template="single_short")


def archive_gantt(r: Registry):
    records = pd.DataFrame(load(AUDIT / "acquisition-inventory.json"))
    records["month"] = pd.to_datetime(records.month)
    records["product"] = records["product"].map({"reporting": "Reporting Carrier", "marketing": "Marketing Carrier"})
    plotted = records[["product", "month", "status", "archive_path"]].copy()

    def draw(fig):
        ax = fig.subplots()
        products = ["Reporting Carrier", "Marketing Carrier"]
        for row, product in enumerate(products):
            span = records[records["product"] == product]
            if span.empty:
                continue
            lo, hi = span.month.min(), span.month.max()
            ax.broken_barh([(lo, hi - lo + pd.Timedelta(days=31))], (row - 0.28, 0.56),
                           facecolor=LIGHT, edgecolor="none")
            months = sorted(span.month.unique())
            runs, start, previous = [], months[0], months[0]
            for value in months[1:]:
                if (value.to_period("M") - previous.to_period("M")).n != 1:
                    runs.append((start, previous))
                    start = value
                previous = value
            runs.append((start, previous))
            for start, end in runs:
                ax.broken_barh([(start, end - start + pd.Timedelta(days=31))], (row - 0.28, 0.56),
                               facecolor=TEAL if product.startswith("Reporting") else BLUE, edgecolor="none")
        ax.set_yticks(range(len(products)), products)
        ax.set_xlabel("Archive month")
        ax.xaxis.set_major_locator(MonthLocator(bymonth=[1], interval=4))
        ax.xaxis.set_major_formatter(DateFormatter("%Y"))
        ax.set_ylim(-0.6, len(products) - 0.4)
        ax.grid(axis="x", linewidth=0.5, color=palettes.SEMANTIC["grid"])
        handles = [Patch(color=TEAL, label="Reporting months present"),
                   Patch(color=BLUE, label="Marketing months present"),
                   Patch(color=LIGHT, label="Product span with a missing month")]
        fig.legend(handles=handles, loc="outside lower center", ncol=3, frameon=False,
                   fontsize=pt("source"))
        ax.set_title("Local archive coverage by product")

    r.save("N04", "01", "两类 BTS 产品的本地归档连续性",
           "在产品的有效年代内，哪些月份没有本地归档？",
           "acquisition-inventory.json", plotted,
           f"{len(records)} 个产品月档、{records['product'].nunique()} 类产品",
           "每个产品×月份是否有本地归档；不以插值补齐", "存量归档清点，不估计历史请求成功率", draw,
           template="single_short", source="BTS Reporting Carrier + Marketing Carrier")


def volume_and_denominator(r: Registry, m: pd.DataFrame):
    m = m.copy()
    m["date"] = pd.to_datetime(m.month)
    full = m.set_index("date").reindex(pd.date_range(m.date.min(), m.date.max(), freq="MS"))
    plotted = m[["month", "records", "arrivals", "late15"]].copy()

    def draw(fig):
        top, bottom = fig.subplots(2, 1, sharex=True)
        top.plot(full.index, full.records / 1e6, color=NAVY, linewidth=1.2)
        top.set_ylabel("Records (million)")
        top.set_title("Reported volume and effective arrival denominator")
        top.grid(axis="y", linewidth=0.5, color=palettes.SEMANTIC["grid"])
        bottom.plot(full.index, full.arrivals / 1e6, color=BLUE, linewidth=1.2)
        bottom.fill_between(full.index, 0, full.arrivals / 1e6, color=BLUE, alpha=0.12, linewidth=0)
        bottom.set_ylabel("Valid arrivals (million)")
        bottom.set_xlabel("Flight month")
        bottom.grid(axis="y", linewidth=0.5, color=palettes.SEMANTIC["grid"])
        month_ticks(bottom, 48)
        for value in (pd.Timestamp("1990-01-01"), pd.Timestamp("2000-01-01")):
            for ax in (top, bottom):
                ax.axvline(value, color=RED, linewidth=0.7, linestyle=":")
        annotations.source(fig, "Gap 1990–1999: ASA historical series, not merged into BTS monthly records.")

    r.save("N05", "01", "记录规模与有效到港分母的同步性",
           "归档规模扩大时，可用作延误分析的有效到港是否同比例变化？",
           "month-metrics.csv", plotted, f"{len(m)} 个月", "记录行与有效正常到港分别计数",
           "两条曲线共享时间轴但不共享分母", draw, template="single_tall",
           limitation="1990–1999 为 ASA 历史补档，与 BTS 报告版不合并。")


# ---------------------------------------------------------------------------
# 02 preprocessing
# ---------------------------------------------------------------------------
def status_composition(r: Registry, m: pd.DataFrame):
    m = m.copy()
    m["date"] = pd.to_datetime(m.month)
    parts = pd.DataFrame({
        "Delay missing": m.arrival_missing,
        "Cancelled": m.cancellations,
        "Diverted": m.diversions,
        "Invalid / conflicting": m.bad_status + m.status_conflict + m.wrong_month,
    })
    normal = 100 * m.arrivals / m.records
    plotted = pd.concat([m[["month"]].reset_index(drop=True),
                         (100 * parts.div(m.records, axis=0)).reset_index(drop=True)], axis=1)

    def draw(fig):
        top, bottom = fig.subplots(2, 1, sharex=True, gridspec_kw={"height_ratios": [1.0, 1.15]})
        series = pd.Series(normal.to_numpy(), index=m.date).reindex(
            pd.date_range(m.date.min(), m.date.max(), freq="MS"))
        top.plot(series.index, series, color=NAVY, linewidth=1.1)
        top.set_ylabel("Normal arrivals (%)")
        top.set_ylim(max(85, float(np.nanmin(series)) - 2), 100)
        top.set_title("Record states: normal arrivals (top) and non-normal records (bottom)")
        top.grid(axis="y", linewidth=0.5, color=palettes.SEMANTIC["grid"])
        bottom.bar(m.date, parts["Delay missing"] / 1e3, width=25, color=MUTED,
                   label="Delay missing")
        bottom.bar(m.date, parts["Cancelled"] / 1e3, width=25, bottom=parts["Delay missing"] / 1e3,
                   color=GRAY, label="Cancelled")
        offset = (parts["Delay missing"] + parts["Cancelled"]) / 1e3
        bottom.bar(m.date, parts["Diverted"] / 1e3, width=25, bottom=offset, color=ORANGE, label="Diverted")
        offset = offset + parts["Diverted"] / 1e3
        bottom.bar(m.date, parts["Invalid / conflicting"] / 1e3, width=25, bottom=offset,
                   color=RED, label="Invalid / conflicting")
        bottom.set_ylabel("Non-normal records (thousand)")
        bottom.set_xlabel("Flight month")
        bottom.set_xlim(pd.Timestamp("1987-09-01"), pd.Timestamp("2026-11-01"))
        bottom.grid(axis="y", linewidth=0.5, color=palettes.SEMANTIC["grid"])
        handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (MUTED, GRAY, ORANGE, RED)]
        fig.legend(handles, ["Delay missing", "Cancelled", "Diverted", "Invalid / conflicting"],
                   loc="outside lower center", ncol=4, frameon=False, fontsize=pt("source"))
        month_ticks(bottom, 48)

    r.save("N06", "02", "互斥航班状态的月度构成",
           "有效到港、取消、备降与无效状态在记录中的比例如何随时间变化？",
           "month-metrics.csv", plotted, f"{int(m.records.sum()):,} 条报告记录",
           "非正常状态计数除以当月全部报告记录；上图为有效正常到港占比",
           "分区枚举；1990–1999 无 BTS 月度记录，图中断开", draw,
           template="single_tall", height_mm=104)


def turnaround_gap(r: Registry):
    d = read("turn-week-strata.parquet")
    d["year"] = pd.to_datetime(d.operating_week).dt.year
    order = ["<20", "20-59", "60-119", "120-179", "180+"]
    grouped = d.groupby(["year", "gap_band"], as_index=False).edges.sum()
    pivot = grouped.pivot(index="year", columns="gap_band", values="edges").fillna(0)
    pivot = pivot[[c for c in order if c in pivot.columns]]
    shares = 100 * pivot.div(pivot.sum(axis=1), axis=0)
    plotted = shares.rename_axis("year").reset_index()

    def draw(fig):
        ax = fig.subplots()
        left = np.zeros(len(shares))
        colors = [NAVY, BLUE, TEAL, ORANGE, RED][: shares.shape[1]]
        for column, color in zip(shares.columns, colors):
            ax.barh(shares.index, shares[column], left=left, color=color, height=0.6, label=f"{column} min")
            left += shares[column].to_numpy()
        ax.set(xlabel="Share of eligible same-aircraft edges (%)", ylabel="Operating year", xlim=(0, 100))
        ax.set_yticks(shares.index, [str(v) for v in shares.index])
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.18), ncol=5, fontsize=pt("source"))
        ax.set_title("Planned turnaround gap composition")

    r.save("N07", "02", "合格同机边的计划周转间隔构成",
           "可配同机边的计划周转间隔结构是否随年份变化？",
           "turn-week-strata.parquet", plotted,
           f"{int(d.edges.sum()):,} 条合格边、{d.year.nunique()} 个运营年",
           "各间隔带的合格边数除以当年全部合格边", "缓存边口径；不含未通过资格检查的航段", draw,
           template="single_short")


def control_chart(r: Registry, m: pd.DataFrame):
    m = m[m.arrivals >= 5000].copy()
    m["date"] = pd.to_datetime(m.month)
    p = m.late15 / m.arrivals
    pbar = m.late15.sum() / m.arrivals.sum()
    sigma = np.sqrt(pbar * (1 - pbar) / m.arrivals)
    z = (p - pbar) / sigma
    plotted = pd.DataFrame({"month": m.month, "arrivals": m.arrivals, "late15": m.late15,
                            "rate": 100 * p, "z": z})

    def draw(fig):
        ax = fig.subplots()
        ax.plot(m.date, z, color=NAVY, linewidth=0.9)
        ax.axhline(0, color=palettes.SEMANTIC["baseline"], linewidth=0.8)
        for value, label in ((3, "+3 sigma"), (-3, "-3 sigma")):
            ax.axhline(value, color=RED, linewidth=0.7, linestyle="--")
            ax.text(m.date.iloc[0], value, label, va="bottom", ha="left",
                    fontsize=pt("source"), color=RED)
        outside = np.abs(z) > 3
        ax.scatter(m.date[outside], z[outside], s=18, color=RED, zorder=4)
        ax.set(ylabel="Standardised deviation (z)", xlabel="Flight month")
        month_ticks(ax, 48)
        ax.set_title("p-chart of the monthly late-arrival rate")
        annotations.n_note(ax, f"{int(outside.sum())} of {len(m)} months beyond 3 sigma")

    r.save("N08", "02", "月度晚到率的统计控制图",
           "月度晚到率的波动是否超出固定样本量下的二项抽样范围？",
           "month-metrics.csv", plotted, f"{len(m)} 个月（有效到港 ≥ 5,000）",
           "各月晚到 15 分钟以上者除以当月有效正常到港", "p-chart 二项近似；不校正序列相关", draw,
           template="single_short")


# ---------------------------------------------------------------------------
# 03 time structure and distribution
# ---------------------------------------------------------------------------
def seasonal_subseries(r: Registry, m: pd.DataFrame):
    m = m.copy()
    m["year"] = m.month.str[:4].astype(int)
    m["mon"] = m.month.str[5:7].astype(int)

    def draw(fig):
        axes = fig.subplots(3, 4, sharex=True, sharey=True)
        years = pd.Index(range(m.year.min(), m.year.max() + 1), name="year")
        for index, ax in enumerate(axes.ravel()):
            month = index + 1
            part = m[m.mon == month].set_index("year").reindex(years)
            ax.plot(part.index, part.arr15_pct, color=BLUE, linewidth=1.1)
            ax.axhline(np.nanmean(part.arr15_pct), color=GRAY, linewidth=0.8, linestyle="--")
            ax.set_title(MONTHS[index], fontsize=pt("annotation"), color=NAVY, loc="left")
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
            ax.grid(axis="y", linewidth=0.4, color=palettes.SEMANTIC["grid"])
            ax.tick_params(labelsize=pt("source"))
        for ax in axes[-1]:
            ax.set_xlabel("Year")
        for ax in axes[:, 0]:
            ax.set_ylabel("ARR15 (%)")
        fig.suptitle("Seasonal subseries of the late-arrival rate", x=0.005, ha="left",
                     fontsize=pt("figure_title"), color=NAVY)

    r.save("N09", "03", "到港晚点率的季节子序列",
           "各日历月的长期变化是否一致，还是存在月份特有的趋势？",
           "month-metrics.csv", m[["month", "arr15_pct"]], f"{len(m)} 个月、按日历月分组",
           "每月有效正常到港中的晚到 15 分钟比例", "描述性序列；未做季节检验", draw,
           template="single_tall", height_mm=118)


def calendar_heatmap(r: Registry, m: pd.DataFrame):
    m = m.copy()
    m["year"] = m.month.str[:4].astype(int)
    m["mon"] = m.month.str[5:7].astype(int)
    matrix = m.pivot(index="year", columns="mon", values="arr15_pct")
    plotted = m[["month", "arr15_pct"]]

    def draw(fig):
        ax = fig.subplots()
        plots.heatmap(fig, ax, matrix.to_numpy(), matrix.index, MONTHS,
                      label="ARR15 (%)", norm=Normalize(np.nanmin(matrix.to_numpy()), np.nanmax(matrix.to_numpy())),
                      ystep=2)
        ax.set(ylabel="Calendar year")
        ax.set_title("Late-arrival rate by calendar year and month")

    r.save("N10", "03", "年×月晚点率日历热力图",
           "季节性与年度趋势如何叠加，哪些年月组合异常偏高？",
           "month-metrics.csv", plotted, f"{len(m)} 个月", "各月有效正常到港的晚到比例",
           "描述性矩阵；空格为无本地归档", draw, template="single_tall")


def rolling_stability(r: Registry, m: pd.DataFrame):
    m = m.copy()
    m["date"] = pd.to_datetime(m.month)
    series = m.set_index("date").arr15_pct.asfreq("MS")
    mean = series.rolling(12, min_periods=12).mean()
    sd = series.rolling(12, min_periods=12).std()
    plotted = pd.DataFrame({"month": series.index.strftime("%Y-%m"), "arr15": series.to_numpy(),
                            "rolling_mean": mean.to_numpy(), "rolling_sd": sd.to_numpy()}).dropna()

    def draw(fig):
        top, bottom = fig.subplots(2, 1, sharex=True)
        top.plot(mean.index, mean, color=NAVY, linewidth=1.3)
        top.set_ylabel("12-month mean (%)")
        top.set_title("Rolling level and dispersion of the late-arrival rate")
        top.grid(axis="y", linewidth=0.5, color=palettes.SEMANTIC["grid"])
        bottom.plot(sd.index, sd, color=TEAL, linewidth=1.3)
        bottom.set_ylabel("12-month SD (pp)")
        bottom.set_xlabel("Flight month")
        bottom.grid(axis="y", linewidth=0.5, color=palettes.SEMANTIC["grid"])
        month_ticks(bottom, 48)

    r.save("N11", "03", "晚点率的滚动水平与离散度",
           "去除月度噪声后，晚点率的水平与波动是否同步变化？",
           "month-metrics.csv", plotted, "至少 24 个连续月份", "12 个月滚动均值与滚动标准差",
           "滚动窗口重叠，不构造独立区间", draw, template="single_tall")


def cusum(r: Registry, m: pd.DataFrame):
    m = m.copy()
    m["date"] = pd.to_datetime(m.month)
    values = m.arr15_pct.to_numpy()
    center = np.nanmean(values)
    cumulative = np.nancumsum(values - center)
    plotted = pd.DataFrame({"month": m.month, "deviation": values - center, "cusum": cumulative})

    def draw(fig):
        ax = fig.subplots()
        ax.plot(m.date, cumulative, color=NAVY, linewidth=1.3)
        ax.axhline(0, color=GRAY, linewidth=0.8, linestyle="--")
        peak = int(np.nanargmax(np.abs(cumulative)))
        ax.scatter([m.date.iloc[peak]], [cumulative[peak]], s=26, color=RED, zorder=4)
        ax.annotate(m.month.iloc[peak], (m.date.iloc[peak], cumulative[peak]), xytext=(6, 8),
                    textcoords="offset points", fontsize=pt("annotation"), color=RED)
        ax.set(ylabel="Cumulative deviation (pp-months)", xlabel="Flight month")
        month_ticks(ax, 48)
        ax.set_title("CUSUM of deviations from the long-run late-arrival rate")

    r.save("N12", "03", "晚点率偏离的累积和诊断",
           "晚点率相对长期均值的偏离在何时发生持续性结构变化？",
           "month-metrics.csv", plotted, f"{len(m)} 个月", "相对全期均值的累积偏差",
           "诊断性曲线；未给出变点的显著性检验", draw, template="single_short")


def year_on_year(r: Registry, m: pd.DataFrame):
    m = m.copy()
    m["year"] = m.month.str[:4].astype(int)
    counts = m.groupby("year").size()
    complete = counts[counts == 12].index
    yearly = m[m.year.isin(complete)].groupby("year").apply(
        lambda d: 100 * d.late15.sum() / d.arrivals.sum(), include_groups=False)
    diff = yearly.diff().dropna()
    plotted = pd.DataFrame({"year": diff.index, "change_pp": diff.to_numpy(),
                            "level": yearly.reindex(diff.index).to_numpy()})

    def draw(fig):
        ax = fig.subplots()
        colors = [TEAL if value < 0 else RED for value in diff]
        ax.bar(diff.index, diff, color=colors, width=0.72)
        ax.axhline(0, color=GRAY, linewidth=0.8)
        ax.set(ylabel="Change in ARR15 (percentage points)", xlabel="Complete calendar year")
        ax.grid(axis="y", linewidth=0.5, color=palettes.SEMANTIC["grid"])
        ax.set_title("Year-on-year change in the late-arrival rate")
        annotations.n_note(ax, f"{len(complete)} complete calendar years")

    r.save("N13", "03", "完整年份的晚点率同比变化",
           "在完整日历年内，晚点率改善或恶化的年份如何分布？",
           "month-metrics.csv", plotted, f"{len(complete)} 个 12 个月完整年份",
           "各年有效正常到港的晚到比例；逐年作差", "年度聚合；不控制构成变化", draw,
           template="single_short")


def delay_ecdf(r: Registry):
    d = read("delay-frequency.parquet")
    years = [y for y in (2019, 2022, 2025) if y in set(d.year)]
    plotted = d[d.year.isin(years) & d.arrival_minutes.between(0, 240)].copy()

    def draw(fig):
        ax = fig.subplots()
        for year, color, ls in zip(years, [GRAY, ORANGE, NAVY], [":", "--", "-"]):
            part = d[(d.year == year) & (d.arrival_minutes <= 240)]
            plots.ecdf(ax, part.arrival_minutes, part.arrivals, label=str(year), color=color, ls=ls, percent=True)
        ax.set(xlabel="Arrival delay (minutes)", ylabel="Cumulative share of valid arrivals (%)",
               xlim=(0, 240), ylim=(0, 100))
        ax.legend(title="Year", loc="lower right")
        ax.set_title("ECDF of arrival delay across reference years")

    r.save("N14", "03", "到港延误分布的跨年 ECDF",
           "不同年份的延误分布形状在常见延误区间内是否稳定？",
           "delay-frequency.parquet", plotted, f"{int(plotted.arrivals.sum()):,} 次有效到港（2019、2022、2025）",
           "各年有效正常到港为分母；仅显示 0–240 分钟", "精确频数加权；尾部另见图 U13", draw,
           template="single")


def delay_ridgeline(r: Registry):
    d = read("delay-frequency.parquet")
    years = [y for y in range(2015, 2026) if y in set(d.year)]
    groups = []
    for year in years:
        part = d[(d.year == year) & (d.arrival_minutes <= 240)]
        groups.append((year, part.arrival_minutes.to_numpy(), part.arrivals.to_numpy()))
    plotted = d[d.year.isin(years) & d.arrival_minutes.between(0, 240)]

    def draw(fig):
        ax = fig.subplots()
        plots.ridgeline(ax, groups, xlabel="Arrival delay (minutes)", overlap=1.35, bw=0.55)
        ax.set_xlim(0, 240)
        ax.set_title("Distribution of arrival delay by year")

    r.save("N15", "03", "到港延误分布的年度岭线",
           "延误分布的众数与右尾在 2015–2025 年间如何移动？",
           "delay-frequency.parquet", plotted, f"{int(plotted.arrivals.sum()):,} 次有效到港",
           "各年有效正常到港为权重；显示 0–240 分钟", "加权核密度，带宽固定；不拟合参数分布", draw,
           template="single_tall", height_mm=105)


def quantile_trend(r: Registry):
    d = read("delay-moments.csv")
    years = [y for y in range(2015, 2026) if y in set(d.year)]
    part = d[d.year.isin(years)].sort_values("year")
    plotted = part[["year", "p50", "p75", "p90", "p95", "p99"]]

    def draw(fig):
        ax = fig.subplots()
        for column, color, label in (("p50", NAVY, "P50"), ("p75", BLUE, "P75"), ("p90", TEAL, "P90"),
                                      ("p95", ORANGE, "P95"), ("p99", RED, "P99")):
            ax.plot(part.year, part[column], color=color, marker="o", markersize=3.2, linewidth=1.2, label=label)
        ax.set(xlabel="Year", ylabel="Arrival delay quantile (minutes)")
        ax.legend(ncol=5, loc="upper center", bbox_to_anchor=(0.5, 1.16))
        ax.set_title("Quantiles of arrival delay, 2015–2025")

    r.save("N16", "03", "到港延误分位数的年度趋势",
           "分布中心与右尾的分位数是否以相同速度变化？",
           "delay-moments.csv", plotted, f"{len(part)} 个完整年份", "各年有效正常到港的分位数",
           "分位数估计；未给抽样区间", draw, template="single_short")


def mean_excess(r: Registry):
    d = read("delay-frequency.parquet")
    years = [2019, 2022, 2025]
    thresholds = np.arange(15, 241, 5)
    rows = []
    for year in years:
        part = d[d.year == year]
        values = part.arrival_minutes.to_numpy()
        weights = part.arrivals.to_numpy()
        for threshold in thresholds:
            mask = values > threshold
            if weights[mask].sum() == 0:
                continue
            excess = np.average(values[mask] - threshold, weights=weights[mask])
            rows.append({"year": year, "threshold": threshold, "mean_excess": excess})
    plotted = pd.DataFrame(rows)

    def draw(fig):
        ax = fig.subplots()
        for year, color, ls in zip(years, [GRAY, ORANGE, NAVY], [":", "--", "-"]):
            part = plotted[plotted.year == year]
            ax.plot(part.threshold, part.mean_excess, color=color, linestyle=ls, linewidth=1.3, label=str(year))
        ax.set(xlabel="Threshold t (minutes)", ylabel="E[X - t | X > t] (minutes)")
        ax.legend(title="Year", loc="upper left")
        ax.set_title("Mean excess function of arrival delay")

    r.save("N17", "03", "到港延误的平均超额函数",
           "超过阈值后的平均剩余延误随阈值如何变化，是否呈现厚尾？",
           "delay-frequency.parquet", plotted, f"{len(years)} 个参考年", "各年有效正常到港的条件均值",
           "经验平均超额；阈值以上样本逐步减少", draw, template="single_short")


def airport_quadrant(r: Registry):
    d = read("airport-risk.csv")
    part = d[(d.arrivals >= 5000) & d.arr15_pct.notna() & d.records.notna()].copy()
    plotted = part[["airport", "records", "arrivals", "arr15_pct", "late_minutes", "minutes_per_report", "canc_pct"]]

    def draw(fig):
        ax = fig.subplots()
        size = 8 + 70 * np.sqrt(part.late_minutes / part.late_minutes.max())
        scatter = ax.scatter(part.records, part.arr15_pct, s=size, c=part.minutes_per_report,
                             cmap=palettes.sequential(), edgecolor=NAVY, linewidth=0.35, alpha=0.9)
        ax.set_xscale("log")
        ax.axvline(part.records.median(), color=GRAY, linewidth=0.8, linestyle="--")
        ax.axhline(part.arr15_pct.median(), color=GRAY, linewidth=0.8, linestyle="--")
        for _, row in part.nlargest(6, "late_minutes").iterrows():
            ax.annotate(row.airport, (row.records, row.arr15_pct), xytext=(4, 4),
                        textcoords="offset points", fontsize=pt("source"), color=NAVY)
        bar = fig.colorbar(scatter, ax=ax, pad=0.012, fraction=0.035)
        bar.set_label("Late minutes per reported record")
        bar.outline.set_visible(False)
        ax.set(xlabel="Reported records (log scale)", ylabel="ARR15 (%)")
        ax.set_title("Airport scale against unit late-arrival risk")
        annotations.n_note(ax, f"{len(part)} airports with ≥ 5,000 arrivals")

    r.save("N18", "03", "机场规模与单位风险的联合分布",
           "高流量机场是否同时具有更高的单位晚到风险？",
           "airport-risk.csv", plotted, f"{len(part)} 个机场、{int(part.arrivals.sum()):,} 次有效到港",
           "横轴为报告记录数、纵轴为有效到港晚到比例；气泡为总晚到分钟", "横截面描述；未控制航线与班表", draw,
           template="single")


def cancellation_scatter(r: Registry):
    d = read("airport-risk.csv")
    part = d[(d.arrivals >= 5000) & d.arr15_pct.notna() & d.canc_pct.notna()].copy()
    plotted = part[["airport", "arrivals", "arr15_pct", "canc_pct", "late_minutes"]]

    def draw(fig):
        ax = fig.subplots()
        ax.scatter(part.arr15_pct, part.canc_pct, s=6 + 40 * np.sqrt(part.arrivals / part.arrivals.max()),
                   color=BLUE, alpha=0.55, edgecolor="white", linewidth=0.3)
        for _, row in part.nlargest(5, "canc_pct").iterrows():
            ax.annotate(row.airport, (row.arr15_pct, row.canc_pct), xytext=(4, 3),
                        textcoords="offset points", fontsize=pt("source"), color=RED)
        ax.set(xlabel="ARR15 (%)", ylabel="Cancellation rate (%)")
        ax.set_title("Delay risk and cancellation risk are not the same dimension")

    r.save("N19", "03", "机场晚到风险与取消风险的正交性",
           "晚到率高的机场是否也是取消率高的机场？",
           "airport-risk.csv", plotted, f"{len(part)} 个机场", "有效到港晚到比例与取消比例各自计算",
           "描述性相关；不推断共同机制", draw, template="single")


# ---------------------------------------------------------------------------
# network
# ---------------------------------------------------------------------------
def degree_distribution(r: Registry):
    d = read("network-nodes.csv")
    latest = int(d.year.max())
    part = d[d.year == latest].copy()
    degree = (part.in_degree + part.out_degree).sort_values(ascending=False).to_numpy()
    ccdf = 100 * np.arange(1, len(degree) + 1) / len(degree)
    plotted = pd.DataFrame({"degree": degree, "ccdf_pct": ccdf})

    def draw(fig):
        ax = fig.subplots()
        ax.plot(degree, ccdf, color=NAVY, linewidth=1.3)
        ax.set(xscale="log", yscale="log", xlabel="Total degree (log scale)",
               ylabel="Share of airports with degree ≥ x (%)")
        ax.grid(which="both", linewidth=0.4, color=palettes.SEMANTIC["grid"])
        ax.set_title(f"Degree distribution of the directed airport network ({latest})")

    r.save("N20", "03", "机场有向网络的度分布",
           "机场连接度是均匀分布还是少数枢纽主导的厚尾分布？",
           "network-nodes.csv", plotted, f"{len(part)} 个机场节点（{latest} 年）",
           "入度与出度之和；分母为当年全部节点", "单年快照；阈值见网络构建规则", draw,
           template="single_short")


def centrality_risk(r: Registry):
    nodes = read("network-nodes.csv")
    latest = int(nodes.year.max())
    nodes = nodes[nodes.year == latest]
    risk = read("airport-risk.csv")
    merged = nodes.merge(risk[["airport_id", "arr15_pct", "arrivals", "records"]], on="airport_id", how="inner")
    merged = merged[merged.arrivals >= 5000].copy()
    plotted = merged[["iata", "betweenness", "pagerank", "arr15_pct", "records"]]

    def draw(fig):
        ax = fig.subplots()
        ax.scatter(merged.betweenness + 1e-9, merged.arr15_pct,
                   s=8 + 50 * np.sqrt(merged.records / merged.records.max()),
                   color=TEAL, alpha=0.55, edgecolor="white", linewidth=0.3)
        ax.set_xscale("log")
        for _, row in merged.nlargest(6, "betweenness").iterrows():
            ax.annotate(row.iata, (row.betweenness + 1e-9, row.arr15_pct), xytext=(4, 3),
                        textcoords="offset points", fontsize=pt("source"), color=NAVY)
        ax.set(xlabel="Betweenness centrality (log scale)", ylabel="ARR15 (%)")
        ax.set_title(f"Network brokerage against arrival risk ({latest})")

    r.save("N21", "03", "网络中介中心性与到港风险的联合分布",
           "网络枢纽机场是否承担更高的晚到风险？",
           "network-nodes.csv + airport-risk.csv", plotted, f"{len(merged)} 个可匹配机场（{latest} 年）",
           "中心性来自有向网络；风险分母为有效正常到港", "横截面相关；中心性与风险不构成因果", draw,
           template="single")


def od_matrix(r: Registry):
    d = read("route-year.parquet")
    latest = 2025  # last complete calendar year in the analysis window
    part = d[d.year == latest]
    origins = part.groupby("origin_code").records.sum().nlargest(10).index
    dests = part.groupby("dest_code").records.sum().nlargest(10).index
    matrix = (part[part.origin_code.isin(origins) & part.dest_code.isin(dests)]
              .pivot_table(index="origin_code", columns="dest_code", values="records", aggfunc="sum")
              .reindex(index=origins, columns=dests).fillna(0))
    plotted = matrix.reset_index()

    def draw(fig):
        ax = fig.subplots()
        plots.heatmap(fig, ax, matrix.to_numpy(), matrix.index, matrix.columns,
                      norm=LogNorm(vmin=max(1, np.nanmin(matrix.to_numpy())), vmax=np.nanmax(matrix.to_numpy())),
                      label="Reported records (log scale)")
        ax.set(xlabel="Destination airport", ylabel="Origin airport")
        ax.set_title(f"OD volume matrix among the ten busiest endpoints ({latest})")

    r.save("N22", "03", "前十大起降机场的 OD 流量矩阵",
           "航线的方向性有多强，主要机场之间是否互为对飞枢纽？",
           "route-year.parquet", plotted, f"{len(part):,} 条有向航线（{latest} 年）",
           "起点×终点报告记录数；仅含前十大起点与前十大终点", "单年；矩阵外航线未显示", draw,
           template="single")


def network_graph(r: Registry):
    import networkx as nx

    d = read("route-year.parquet")
    nodes = read("network-nodes.csv")
    latest = max(set(d.year).intersection(set(nodes.year)))
    part = d[(d.year == latest) & (d.records >= 250)]
    nodes = nodes[nodes.year == latest].nlargest(35, "pagerank")
    keep = set(nodes.iata)
    edges = part[part.origin_code.isin(keep) & part.dest_code.isin(keep)]
    graph = nx.DiGraph()
    for _, row in nodes.iterrows():
        graph.add_node(row.iata, pagerank=row.pagerank, community=int(row.community))
    for _, row in edges.iterrows():
        graph.add_edge(row.origin_code, row.dest_code, weight=float(row.records))
    layout = nx.spring_layout(graph, seed=7, k=0.42, iterations=120, weight="weight")
    plotted = pd.DataFrame({"iata": list(graph.nodes),
                            "x": [layout[n][0] for n in graph.nodes],
                            "y": [layout[n][1] for n in graph.nodes],
                            "community": [graph.nodes[n]["community"] for n in graph.nodes],
                            "pagerank": [graph.nodes[n]["pagerank"] for n in graph.nodes]})

    def draw(fig):
        ax = fig.subplots()
        for u, v in graph.edges:
            ax.plot([layout[u][0], layout[v][0]], [layout[u][1], layout[v][1]],
                    color=palettes.SEMANTIC["grid"], linewidth=0.4, zorder=1)
        communities = sorted({graph.nodes[n]["community"] for n in graph.nodes})
        colors = {c: palettes.CATEGORICAL[i % len(palettes.CATEGORICAL)] for i, c in enumerate(communities)}
        sizes = 16 + 150 * np.sqrt(plotted.pagerank / plotted.pagerank.max())
        ax.scatter(plotted.x, plotted.y, s=sizes, c=[colors[c] for c in plotted.community],
                   edgecolor="white", linewidth=0.5, zorder=3)
        for _, row in plotted.iterrows():
            ax.annotate(row.iata, (row.x, row.y), xytext=(0, 7), textcoords="offset points",
                        fontsize=pt("source"), color=palettes.INK, ha="center", va="bottom",
                        zorder=4, bbox=dict(boxstyle="round,pad=0.10", facecolor="white",
                                           edgecolor="none", alpha=0.70))
        handles = [Patch(color=colors[c], label=f"Community {c}") for c in communities]
        fig.legend(handles=handles, loc="outside lower center", ncol=3, frameon=False,
                   fontsize=pt("source"))
        ax.set_axis_off()
        ax.set_title(f"Airport network backbone, {latest} ({graph.number_of_nodes()} nodes, edges ≥ 250 records)")

    r.save("N23", "03", "航空网络主干结构",
           "网络是否呈明显的社群结构，核心枢纽之间如何连接？",
           "route-year.parquet + network-nodes.csv", plotted,
           f"{graph.number_of_nodes()} 个节点、{graph.number_of_edges()} 条有向边（{latest} 年）",
           "边为报告记录数 ≥ 250 的航线；节点取 PageRank 前 35", "布局为力导向示意，不表示地理距离", draw,
           template="network")


# ---------------------------------------------------------------------------
# models and optimisation
# ---------------------------------------------------------------------------
def model_generalisation(r: Registry):
    d = read("model-effects.csv")
    part = d[d.fraction == 0.1].copy()
    matrix = part.pivot(index="domain", columns="rule", values="delta_pp")
    labels = {"temporal": "Temporal hold-out", "airport": "Airport hold-out",
              "carrier": "Carrier hold-out", "joint": "Joint hold-out"}
    rules = {"gradient": "Gradient", "ridge": "Ridge", "historic_minutes": "Historical min"}
    matrix.index = [labels.get(i, i) for i in matrix.index]
    matrix.columns = [rules.get(c, c) for c in matrix.columns]
    plotted = matrix.reset_index()

    def draw(fig):
        ax = fig.subplots()
        plots.heatmap(fig, ax, matrix.to_numpy(), matrix.index, matrix.columns,
                      cmap=palettes.diverging(), norm=Normalize(-6, 6), label="Coverage gain (pp)",
                      annotate=True, fmt="{:+.1f}")
        ax.set_title("Top-10% coverage gain over the volume rule")
        ax.set_xlabel("")

    r.save("N24", "04", "模型在四类留出域上的覆盖增益",
           "相对按量规则，模型的分钟覆盖优势能否跨留出域保持？",
           "model-effects.csv", plotted,
           f"{int(part.months.max())} 个测试月；四个留出域", "同一候选集合、同一名额下的观察分钟覆盖率差",
           "95% 三月块边际区间见源表；域之间不互斥", draw, template="single_short")


def classification_metrics(r: Registry):
    d = read("model-classification.csv")
    part = d.copy()
    rules = {"gradient": "Gradient", "ridge": "Ridge", "logistic": "Logistic"}
    part["label"] = part.domain.str.title() + " / " + part.rule.map(rules)
    plotted = part[["domain", "rule", "ap", "roc_auc", "brier", "n", "positives"]]

    def draw(fig):
        axes = fig.subplots(1, 3, sharey=True)
        order = part.sort_values("ap", ascending=True)
        y = np.arange(len(order))
        for ax, column, title in zip(axes, ("ap", "roc_auc", "brier"),
                                     ("Average precision", "ROC AUC", "Brier score")):
            values = order[column].to_numpy()
            color = [TEAL if domain == "temporal" else BLUE for domain in order.domain]
            ax.hlines(y, 0, values, color=LIGHT, linewidth=2.0)
            ax.scatter(values, y, color=color, s=20, zorder=3)
            ax.set_title(title, fontsize=pt("annotation"), loc="left")
            ax.set_xlim(0, max(0.75, float(np.nanmax(values)) * 1.12))
            ax.grid(axis="x", linewidth=0.4, color=palettes.SEMANTIC["grid"])
            ax.tick_params(labelsize=pt("source"))
        axes[0].set_yticks(y, order.label)
        fig.suptitle("Classification diagnostics by hold-out domain", x=0.005, ha="left",
                     fontsize=pt("figure_title"), color=NAVY)

    r.save("N25", "04", "分类诊断在不同留出域上的对照",
           "概率模型在不同留出域上的区分度与校准是否一致？",
           "model-classification.csv", plotted, f"{len(part)} 个域×规则组合",
           "高负担事件阈值以下同一测试集；AP、ROC AUC 与 Brier", "测试诊断；未给跨月区间", draw,
           template="single_tall", height_mm=98)


def budget_curve(r: Registry):
    d = read("replay-rebuilt.csv")
    part = d[d.efficiency == 0.7]
    agg = part.groupby(["strategy", "budget_per_100"], as_index=False).proxy_per_100.mean()
    plotted = agg

    def draw(fig):
        ax = fig.subplots()
        labels = {"risk": "Risk-ranked", "volume": "Volume-ranked", "uniform": "Uniform"}
        for strategy, color, marker in (("risk", TEAL, "o"), ("volume", BLUE, "s"), ("uniform", GRAY, "^")):
            part = agg[agg.strategy == strategy].sort_values("budget_per_100")
            if part.empty:
                continue
            ax.plot(part.budget_per_100, part.proxy_per_100, color=color, marker=marker,
                    markersize=4, linewidth=1.5, label=labels.get(strategy, strategy))
        ax.set(xlabel="Inserted minutes per 100 eligible edges", ylabel="Proxy minutes absorbed per 100 edges")
        ax.legend(title="Strategy")
        ax.set_title("Budget-performance curve at 70% absorption efficiency")

    r.save("N26", "04", "固定预算下的代理吸收曲线",
           "增加单位投入时，三种配置规则的边际代理收益如何变化？",
           "replay-rebuilt.csv", plotted, f"{part.month.nunique()} 个测试月、效率 0.70",
           "同一候选集合；投入与代理均按 100 条合格边归一", "代理分钟不是现金收益；只连接已有预算格点", draw,
           template="single_short")


def tornado(r: Registry):
    d = read("replay-effects.csv")
    part = d[(d.efficiency == 0.7)].copy()
    part["label"] = part.contrast.str.replace("risk_vs_", "vs ", regex=False) + " / budget " + part.budget.astype(str)
    plotted = part[["label", "effect", "min", "max", "months"]]

    def draw(fig):
        ax = fig.subplots()
        order = part.sort_values("effect")
        y = np.arange(len(order))
        ax.hlines(y, order["min"], order["max"], color=LIGHT, linewidth=5.0)
        ax.scatter(order["min"], y, color=RED, s=20, zorder=3, label="Worst month")
        ax.scatter(order["max"], y, color=TEAL, s=20, zorder=3, label="Best month")
        ax.scatter(order.effect, y, color=NAVY, s=26, zorder=4, label="Mean effect")
        ax.axvline(0, color=GRAY, linewidth=0.8, linestyle="--")
        ax.set_yticks(y, order.label)
        ax.set_xlabel("Proxy minutes per 100 inserted minutes")
        ax.legend(loc="lower right", fontsize=pt("source"))
        ax.set_title("Across-month range of the risk-configuration effect")

    r.save("N27", "04", "配置效应的月度区间（龙卷风图）",
           "风险配置相对基线的优势在不同月份之间有多稳定？",
           "replay-effects.csv", plotted, f"{int(part.months.max())} 个测试月、效率 0.70",
           "每 100 分钟实际投入的代理吸收差；点为月均值与极值", "代理口径；不是经营收益", draw,
           template="single_short")


def parallel_scenarios(r: Registry):
    d = read("replay-scenarios.csv")
    part = d[d.efficiency == 0.7].groupby(["strategy", "budget_per_100"], as_index=False).agg(
        inserted=("inserted", "sum"), eligible=("eligible", "sum"), proxy=("proxy", "sum"))
    part["inserted_per_100"] = 100 * part.inserted / part.eligible
    part["proxy_per_100"] = 100 * part.proxy / part.eligible
    plotted = part[["strategy", "budget_per_100", "inserted_per_100", "proxy_per_100"]]

    def draw(fig):
        ax = fig.subplots()
        frame = part.set_index(["strategy", "budget_per_100"])[["inserted_per_100", "proxy_per_100"]]
        frame.columns = ["Inserted / 100 edges", "Proxy absorbed / 100 edges"]
        color_map = {"risk": TEAL, "volume": BLUE, "uniform": GRAY}
        plots.parallel(ax, frame.reset_index(drop=True), group=part.strategy,
                       color_map=color_map, xlabels=list(frame.columns))
        ax.set_title("Resource-allocation scenarios in two normalised dimensions")

    r.save("N28", "04", "资源配置情景的平行坐标",
           "不同预算与规则组合在投入与产出两个维度上如何取舍？",
           "replay-scenarios.csv", plotted, f"{part.shape[0]} 个策略×预算情景、效率 0.70",
           "投入与代理产出均除以合格边数", "仅含已有格点；平行坐标不表示距离", draw,
           template="single_short")


def regret(r: Registry):
    d = read("replay-pairs.csv")
    part = d.copy()
    agg = part.groupby(["budget_per_100", "efficiency"], as_index=False).risk_regret.mean()
    plotted = agg

    def draw(fig):
        ax = fig.subplots()
        for efficiency, color, marker in zip(sorted(agg.efficiency.unique()), [GRAY, ORANGE, TEAL], ["^", "s", "o"]):
            part = agg[agg.efficiency == efficiency].sort_values("budget_per_100")
            ax.plot(part.budget_per_100, part.risk_regret, color=color, marker=marker,
                    markersize=4, linewidth=1.3, label=f"efficiency {efficiency:.0%}")
        ax.set(xlabel="Inserted minutes per 100 eligible edges", ylabel="Mean regret vs oracle (proxy min / 100 edges)")
        ax.legend(title="Absorption")
        ax.set_title("Regret of the risk rule relative to the oracle allocation")

    r.save("N29", "04", "相对 oracle 的配置后悔值",
           "在不知道真实吸收结果时，风险规则的配置离最优有多远？",
           "replay-pairs.csv", plotted, f"{part.month.nunique()} 个测试月",
           "各月相对 oracle 的代理分钟损失，按 100 条合格边归一", "oracle 使用事后信息，仅作上界参照", draw,
           template="single_short")


def capacity_matrix(r: Registry):
    d = read("replay-capacity-rebuilt.csv")
    part = d[(d.strategy == "uniform") & (d.efficiency == 0.7)]
    matrix = part.pivot_table(index="cap_pct", columns="month", values="spent_pct", aggfunc="mean")
    plotted = part[["month", "cap_pct", "spent_pct", "capacity_blocks", "requested"]]

    def draw(fig):
        ax = fig.subplots()
        plots.heatmap(fig, ax, matrix.to_numpy(), [f"{int(v)}%" for v in matrix.index], matrix.columns,
                      cmap=palettes.sequential(), norm=Normalize(0, 100), label="Capacity used (%)",
                      xstep=6)
        ax.set(xlabel="Test month", ylabel="Unit capacity cap")
        ax.set_title("Capacity utilisation under the uniform strategy")

    r.save("N30", "04", "单元容量约束下的利用率矩阵",
           "在不同容量上限与月份下，可行容量是否被耗尽？",
           "replay-capacity-rebuilt.csv", plotted, f"{part.month.nunique()} 个测试月×{part.cap_pct.nunique()} 个容量档",
           "已用容量除以请求分钟；同一候选集合", "等成本复算；不推断其他容量制度", draw,
           template="single_tall")


# ---------------------------------------------------------------------------
# China comparison
# ---------------------------------------------------------------------------
def china_dumbbell(r: Registry):
    d = read("china-airports-2025.csv")
    part = d.dropna(subset=["passengers_2025"]).nlargest(20, "passengers_2025").copy()
    part["passengers_2024"] = pd.to_numeric(part.passengers_2024_as_reported, errors="coerce")
    part = part.dropna(subset=["passengers_2024"])
    plotted = part[["airport_name", "passengers_2024", "passengers_2025"]]

    def draw(fig):
        ax = fig.subplots()
        labels = [f"{name} ({rank})" for name, rank in zip(part.airport_name, part.passenger_rank)]
        plots.dumbbell(ax, labels, part.passengers_2024 / 1e6, part.passengers_2025 / 1e6,
                       left_label="2024 (as reported)", right_label="2025",
                       xlabel="Passengers handled (million)")
        legend = ax.get_legend()
        handles, legend_labels = ax.get_legend_handles_labels()
        legend.remove()
        fig.legend(handles, legend_labels, loc="outside lower center", ncol=2, frameon=False,
                   fontsize=pt("source"))
        ax.set_title("Top-20 Chinese airports: 2024 to 2025")

    r.save("N31", "05", "中国前二十大机场吞吐量的年度变化",
           "中国主要机场的规模增长在 2024–2025 年间是否同步？",
           "china-airports-2025.csv", plotted, f"{len(part)} 个机场（2025 年旅客吞吐量前二十）",
           "机场年度旅客吞吐人次；不是逐航班记录", "官方表内描述统计；两年口径以原表为准", draw,
           template="single_tall", height_mm=112, source="CAAC airport traffic statistics")


def china_structure(r: Registry):
    d = read("china-airports-2025.csv")
    part = d.dropna(subset=["passengers_2025", "movements_2025"]).copy()
    part = part[(part.passengers_2025 > 0) & (part.movements_2025 > 0)]
    plotted = part[["airport_name", "passengers_2025", "movements_2025", "cargo_tonnes_2025"]]

    def draw(fig):
        ax = fig.subplots()
        ax.scatter(part.movements_2025, part.passengers_2025, s=10, color=TEAL, alpha=0.55,
                   edgecolor="white", linewidth=0.3)
        for _, row in part.nlargest(6, "passengers_2025").iterrows():
            ax.annotate(row.airport_name, (row.movements_2025, row.passengers_2025), xytext=(4, 3),
                        textcoords="offset points", fontsize=pt("source"), color=NAVY)
        ax.set(xscale="log", yscale="log", xlabel="Aircraft movements (log scale)",
               ylabel="Passengers handled (log scale)")
        ax.set_title("Airport scale structure in China, 2025")
        annotations.n_note(ax, f"{len(part)} airports with both measures reported")

    r.save("N32", "05", "中国机场吞吐量与起降架次的结构",
           "中国机场的旅客规模与起降架次是否呈稳定的规模关系？",
           "china-airports-2025.csv", plotted, f"{len(part)} 个机场",
           "年度旅客吞吐人次与起降架次；两列分别来自官方表", "横截面描述；平均载客量差异未分解", draw,
           template="single", source="CAAC airport traffic statistics")


def main():
    r = Registry()
    m = read("month-metrics.csv")
    coverage(r, m)
    field_quality(r, m)
    retention(r, m)
    archive_gantt(r)
    volume_and_denominator(r, m)
    status_composition(r, m)
    turnaround_gap(r)
    control_chart(r, m)
    seasonal_subseries(r, m)
    calendar_heatmap(r, m)
    rolling_stability(r, m)
    cusum(r, m)
    year_on_year(r, m)
    delay_ecdf(r)
    delay_ridgeline(r)
    quantile_trend(r)
    mean_excess(r)
    airport_quadrant(r)
    cancellation_scatter(r)
    degree_distribution(r)
    centrality_risk(r)
    od_matrix(r)
    network_graph(r)
    model_generalisation(r)
    classification_metrics(r)
    budget_curve(r)
    tornado(r)
    parallel_scenarios(r)
    regret(r)
    capacity_matrix(r)
    china_dumbbell(r)
    china_structure(r)
    r.finish()


if __name__ == "__main__":
    main()
