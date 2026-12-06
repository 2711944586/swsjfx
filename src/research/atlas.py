"""Compile the figure atlas: every registered figure with its evidence caption.

The atlas is the publishing test-bed for the design system.  It uses the same
XeLaTeX preamble, static CJK fonts, physical text width and caption protocol as
the five reports, so a figure that is legible here is legible in the reports.
"""

from __future__ import annotations

import csv
import shutil
import subprocess
from pathlib import Path

from src.visualization import fonts

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / ".build" / "research" / "atlas"
REGISTRY = ROOT / "docs" / "upgrade" / "figure_registry.csv"
DESIGN = ROOT / "docs" / "upgrade" / "latex"
TITLES = {
    "01": "大规模航空运行数据的多源采集、覆盖审计与可复现数据资产构建",
    "02": "超大规模航空运行数据的质量控制、状态识别与同机周转连接",
    "03": "美国国内航班延误的多尺度时空异质性与运行网络统计",
    "04": "航空延误的事前风险排序与固定预算周转缓冲回放",
    "05": "美国国内航班延误传播、机场风险异质性与周转缓冲资源配置",
}


def escape(value: str) -> str:
    table = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
             "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
    return "".join(table.get(char, char) for char in str(value))


def rows() -> list[dict]:
    with REGISTRY.open(encoding="utf-8-sig", newline="") as stream:
        entries = list(csv.DictReader(stream))
    return sorted(entries, key=lambda row: (row["report_id"], row["figure_id"][0], int(row["figure_id"][1:])))


def figure_block(row: dict) -> str:
    caption = (
        rf"\textbf{{{row['figure_id']}\quad {escape(row['title'])}}}\par\vspace{{2pt}}"
        rf"{{\fontsize{{8.6}}{{11.8}}\selectfont "
        rf"\textsf{{\color{{gray}}研究问题：}}\enspace {escape(row['question'])}\quad "
        rf"\textsf{{\color{{gray}}数据与样本：}}\enspace {escape(row['source'])}；{escape(row['sample'])}\quad "
        rf"\textsf{{\color{{gray}}统计口径：}}\enspace {escape(row['denominator'])}\quad "
        rf"\textsf{{\color{{gray}}区间与限制：}}\enspace {escape(row['uncertainty'])}；{escape(row['limitation'])}}}"
    )
    return (
        "\\begin{figure}[!htbp]\n\\centering\n"
        rf"\includegraphics[width=\linewidth]{{\FigurePath/{row['figure_id']}.pdf}}" "\n"
        rf"\caption[{row['figure_id']}\quad {escape(row['title'])}]{{{caption}}}" "\n"
        rf"\label{{fig:{row['figure_id']}}}" "\n\\end{figure}\n"
    )


def registry_table(entries: list[dict]) -> str:
    lines = [
        r"\begin{longtable}{@{}p{.09\linewidth}p{.48\linewidth}p{.09\linewidth}p{.30\linewidth}@{}}",
        r"\toprule 编号 & 图题 & 报告 & 源数据 \\ \midrule",
        r"\endhead",
    ]
    for row in entries:
        lines.append(
            rf"{row['figure_id']} & {escape(row['title'])} & {row['report_id']} & "
            rf"\texttt{{{escape(row['dataset'])}}} \\"
        )
    lines += [r"\bottomrule", r"\end{longtable}"]
    return "\n".join(lines)


def preamble(entries: list[dict]) -> str:
    reports = sorted({row["report_id"] for row in entries})
    body = [
        r"\documentclass[UTF8,fontset=none,a4paper,11pt]{ctexart}",
        r"\newcommand{\FlightTitle}{航空运行研究图表体系与图集}",
        r"\newcommand{\FlightShort}{图表体系}",
        r"\newcommand{\FlightNumber}{ATLAS}",
        r"\newcommand{\FlightSnapshot}{8c153046166b}",
        r"\input{fonts.tex}",
        r"\input{styles.tex}",
        r"\input{typography.tex}",
        r"\begin{document}",
        r"\thispagestyle{empty}",
        r"\noindent{\sffamily\color{teal}\bfseries\fontsize{11}{15}\selectfont 商务数据分析与应用}\par",
        r"\vspace{10mm}",
        r"\noindent{\color{navy}\sffamily\bfseries\fontsize{26}{34}\selectfont 航空运行研究图表体系与图集\par}",
        r"\vspace{6mm}",
        r"\noindent{\color{linegray}\rule{\linewidth}{.65pt}}\par",
        r"\noindent{\fontsize{9.5}{13}\selectfont\sffamily\color{gray}科学可视化与学术出版系统 · 校样\quad 快照 8c153046166b}\par",
        r"\vspace{10mm}",
        r"\noindent\textbf{摘要}\par",
        r"\vspace{2mm}",
        r"{\fontsize{10.5}{15}\selectfont 本图集把五份研究报告中使用的全部实证图集中到一套视觉规范之下：统一的 162\,mm 正文宽度、"
        r"经静态实例化并嵌入 PDF 的中文字体、固定语义的配色、六字段图注协议，以及可追溯到源表与脚本的登记信息。"
        r"图集中的每一幅图都由 \texttt{data/research/tables} 中的真实分析结果生成，不使用示意曲线或手工数字。\par}",
        r"\vspace{6mm}",
        r"\noindent\begin{tabular}{@{}p{26mm}p{112mm}@{}}\toprule",
        rf"登记图数 & {len(entries)}\\",
        rf"覆盖报告 & {len(reports)} 份\\",
        r"正文宽度 & 162\,mm（A4，24\,mm 边距）\\",
        r"正文字体 & Noto Serif SC（中文）；TeX Gyre Termes（西文）\\",
        r"图表字体 & Noto Sans SC（中文、数字与单位）\\",
        r"图注字号 & 9\,pt；图中最小文字 8.5\,pt\\",
        r"\bottomrule\end{tabular}\par",
        r"\vspace{7mm}",
        r"\noindent\textbf{系统组成}\par\vspace{2mm}",
        r"{\fontsize{9.6}{14}\selectfont",
        r"\begin{itemize}\setlength{\itemsep}{1pt}",
        r"\item 主题与版式：A4 正文区 162\,mm，固定画布模板（单幅、双栏、四面板、地图、网络）。",
        r"\item 配色语义：观测、基线、模型、风险状态与缺失各有固定颜色，并辅以形状与线型。",
        r"\item 字体系统：可变字体静态实例化后嵌入 PDF，杜绝 Thin 默认实例与 Type 3 字体。",
        r"\item 图表工程：\texttt{src/visualization} 统一导出 PDF/SVG/PNG 并校验文件完整性。",
        r"\item 图表登记：每图登记研究问题、样本、分母、不确定性、限制、脚本与源表指纹。",
        r"\item 视觉验收：PDF 逐页渲染检查字号、留白、图注与字体嵌入，而不是只看编译日志。",
        r"\end{itemize}}\par",
        r"\vfill",
        r"\noindent{\fontsize{9}{12}\selectfont\sffamily\color{gray}图表为研究证据，不是装饰；所有坐标轴、分母与限制见图注。}\par",
        r"\clearpage",
        r"\tableofcontents",
        r"\clearpage",
        r"\section{图表登记目录}",
        r"下列登记表是图集的唯一编号来源。每行对应一幅独立图；跨报告复用的图号只登记一次。",
        registry_table(entries),
        r"\clearpage",
        r"\section{视觉规范摘要}",
        r"本图集与五份报告共用一套设计令牌。颜色不是装饰：同一研究对象在所有图中保持同一颜色；"
        r"颜色同时配合标记形状、线型与直接标注，避免仅靠色相编码。连续变量使用单色阶，"
        r"零中心效应使用发散色阶，分类变量使用色盲友好的离散色。",
        r"\par\vspace{3mm}",
        r"\noindent\begin{tabular}{@{}lll@{}}\toprule 语义 & 色值 & 用途\\ \midrule",
        r"\colorbox{navy}{\hspace{2.2em}} & \texttt{\#18324A} & 实际观测、核心研究对象\\",
        r"\colorbox{blue}{\hspace{2.2em}} & \texttt{\#3978A8} & 主要数据系列\\",
        r"\colorbox{teal}{\hspace{2.2em}} & \texttt{\#168B83} & 风险模型、改善指标\\",
        r"\colorbox{orange}{\hspace{2.2em}} & \texttt{\#D99536} & 中间风险、对照\\",
        r"\colorbox{red}{\hspace{2.2em}} & \texttt{\#C45B55} & 高风险、严重延误\\",
        r"\colorbox{purple}{\hspace{2.2em}} & \texttt{\#7566A7} & 情景、反事实\\",
        r"\colorbox{gray}{\hspace{2.2em}} & \texttt{\#66717D} & 基线、辅助信息\\",
        r"\bottomrule\end{tabular}\par",
        r"\vspace{4mm}",
        r"字号以最终印刷尺寸定义：正文 10.5\,pt / 行距 1.30；图注 9\,pt；坐标轴标签 9.5\,pt；"
        r"刻度与图例 8.8\,pt；图中最小文字不低于 8.5\,pt。图片按 162\,mm 物理宽度绘制后原尺寸置入，"
        r"不采用先画大图再缩小的方法。",
        r"\vspace{4mm}",
        r"\noindent\textbf{图表选择矩阵}\par\vspace{2mm}",
        r"{\fontsize{9.2}{13}\selectfont",
        r"\begin{tabularx}{\linewidth}{@{}p{34mm}Y@{}}\toprule",
        r"研究问题 & 采用的图形（并非全部同时使用）\\ \midrule",
        r"时间趋势 & 时间序列、季节子序列、STL 分解、滚动均值/方差、CUSUM、日历热力图 \\",
        r"分布与尾部 & ECDF、核密度、岭线、箱线/小提琴、分位图、平均超额函数、生存曲线 \\",
        r"组间异质性 & 森林图、点须图、哑铃图、斜率图、收缩估计、构成标准化 \\",
        r"空间结构 & 机场分级符号图、风险四象限、取消—晚到散点、OD 矩阵 \\",
        r"网络结构 & 度分布、中心性—风险散点、主干网络图、社群构成 \\",
        r"传播机制 & 同机时间轴、状态转移、Sankey/Alluvial、差中差森林图 \\",
        r"模型评估 & PR 曲线、校准图、Brier、提升与 Top-K 覆盖、泛化热力图 \\",
        r"资源配置 & Pareto 前沿、预算曲线、龙卷风图、平行坐标、Regret 曲线 \\",
        r"\bottomrule\end{tabularx}}\par",
        r"\vspace{4mm}",
        r"\noindent\textbf{图注协议}\par\vspace{2mm}",
        r"所有图注必须回答六件事：图号与图题、研究问题、数据与样本、统计口径与分母、"
        r"区间或不确定性、适用范围与限制。图注不得只重复图题；正文不得用图注承担论证。",
        r"\clearpage",
    ]
    return "\n".join(body)


def main() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    fonts.latex_config(BUILD)
    for design in DESIGN.glob("*.tex"):
        shutil.copyfile(design, BUILD / design.name)
    entries = rows()
    parts = [preamble(entries)]
    labels = {"01": "数据采集", "02": "数据预处理", "03": "统计分析", "04": "数据挖掘", "05": "综合研究"}
    for report in sorted({row["report_id"] for row in entries}):
        subset = [row for row in entries if row["report_id"] == report]
        parts.append(rf"\section{{报告 {report}：{labels.get(report, report)}}}")
        parts.append(rf"{{\small\color{{gray}}{escape(TITLES.get(report, ''))}\par}}\vspace{{2mm}}")
        parts.append("本图集按报告归组，不改变报告内的图号与图注。每组图前不重复正文论证，只保留研究问题、样本、分母与限制。")
        parts.extend(figure_block(row) for row in subset)
        parts.append(r"\clearpage")
    parts.append(r"\end{document}")
    (BUILD / "atlas.tex").write_text("\n".join(parts), encoding="utf-8")

    flags = ["-interaction=nonstopmode", "-halt-on-error"]
    for attempt in range(1, 4):
        result = subprocess.run(["xelatex", *flags, "atlas.tex"], cwd=BUILD,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (BUILD / f"pass-{attempt}.log").write_bytes(result.stdout)
        if result.returncode:
            print(result.stdout.decode("utf-8", errors="replace")[-5000:])
            raise SystemExit(f"atlas compilation failed on pass {attempt}")
    pdf = BUILD / "atlas.pdf"
    print(f"atlas.pdf: {pdf.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
