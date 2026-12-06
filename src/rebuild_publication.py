"""Build the Chinese, double-column publication package from one evidence snapshot."""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from project_paths import ROOT, EVIDENCE, DELIVERY, FIGURES, SOURCES, REGISTRY, QA_CACHE, REPORTS, PUBLICATION, SUPPLEMENTS
from project_paths import FINAL_REPORT_NAME
from report_cover import FINAL_TEAM_COLUMNS, FINAL_TEAM_ROWS, add_team_table
from report_dossiers import dossiers, SECTIONS

REPORT = REPORTS
SUMMARY = ATLAS = METHOD = QA = SUPPLEMENTS

NAVY = "173246"
TEAL = "14645F"
GRAY = "5A6B72"
MIST = "F2F6F4"
OCHRE = "A34C1B"


def read_json(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def fmt(value, digits=0):
    if value is None:
        return "未取得"
    if isinstance(value, float) and value != value:
        return "未取得"
    return f"{value:,.{digits}f}"


def pct(num, den, digits=2):
    if den in (None, 0):
        return "未定义"
    return f"{100 * num / den:.{digits}f}%"


def safe(s):
    return str(s).replace("&", r"\&").replace("%", r"\%").replace("#", r"\#").replace("_", r"\_").replace("{", r"\{").replace("}", r"\}")


def latex_text(s):
    return safe(str(s)).replace("\n", " ").replace('/', r'/\allowbreak ')


def dirs():
    for path in (REPORT, PUBLICATION, SUPPLEMENTS, REGISTRY):
        path.mkdir(parents=True, exist_ok=True)


def preamble(title, subtitle, columns=True):
    body = r"""
\documentclass[UTF8,a4paper,zihao=-4]{ctexart}
\usepackage[margin=19mm,top=20mm,bottom=19mm,headsep=6mm,footskip=10mm]{geometry}
\usepackage{amsmath,amssymb,graphicx,booktabs,longtable,array,tabularx,calc,fancyhdr,xcolor,caption,float,hyperref,multicol,tcolorbox,enumitem}
\usepackage{fontspec,xeCJK}
\IfFontExistsTF{Noto Serif SC}{\setCJKmainfont{Noto Serif SC}}{\setCJKmainfont{SimSun}}
\IfFontExistsTF{Noto Sans CJK SC}{\setCJKsansfont{Noto Sans CJK SC}}{\setCJKsansfont{SimHei}}
\setmainfont{Times New Roman}\setsansfont{Arial}
\definecolor{navy}{HTML}{173246}\definecolor{teal}{HTML}{14645F}\definecolor{gray}{HTML}{5A6B72}\definecolor{mist}{HTML}{F2F6F4}\definecolor{ochre}{HTML}{A34C1B}\definecolor{lineg}{HTML}{CBD8D6}
\hypersetup{colorlinks=true,linkcolor=teal,urlcolor=teal,pdftitle={TITLE},pdfauthor={商务数据分析与应用课程项目}}
\setlength{\parindent}{2\ccwd}\setlength{\parskip}{.25em}\setlength{\columnsep}{7mm}\setlength{\emergencystretch}{2em}\setlength{\headheight}{14pt}
\linespread{1.16}\raggedbottom\setcounter{secnumdepth}{-1}
\ctexset{section={format={\sffamily\bfseries\Large\color{navy}},beforeskip=.8em,afterskip=.4em},subsection={format={\sffamily\bfseries\large\color{teal}},beforeskip=.6em,afterskip=.25em},subsubsection={format={\sffamily\bfseries\normalsize\color{navy}},beforeskip=.45em,afterskip=.2em}}
\pagestyle{fancy}\fancyhf{}\fancyhead[L]{\small\sffamily\color{gray}TITLE}\fancyhead[R]{\small\sffamily\color{teal}SUBTITLE}\fancyfoot[C]{\small\sffamily\color{gray}-- \thepage\ --}\renewcommand{\headrulewidth}{.35pt}
\captionsetup{font={small},labelformat=empty,justification=raggedright,singlelinecheck=false,skip=3pt}
\newtcolorbox{finding}{colback=mist,colframe=teal,boxrule=0pt,leftrule=3pt,arc=0pt,left=8pt,right=8pt,top=6pt,bottom=6pt,before skip=4pt,after skip=6pt}
\newtcolorbox{limitation}{colback=white,colframe=lineg,boxrule=.4pt,arc=0pt,left=7pt,right=7pt,top=5pt,bottom=5pt,before skip=4pt,after skip=6pt}
\newcommand{\fig}[3]{\begin{center}\includegraphics[width=\linewidth,height=.32\textheight,keepaspectratio]{#1}\end{center}\noindent\textbf{#2}\par\noindent{\color{gray}来源：#3}\par\medskip}
\newcommand{\widefig}[3]{\begin{center}\includegraphics[width=\linewidth,height=.48\textheight,keepaspectratio]{#1}\end{center}\noindent\textbf{#2}\par\noindent{\color{gray}来源：#3}\par\medskip}
\newcommand{\statusfig}[4]{\begin{limitation}\textbf{#1\quad #2}\par\noindent#3\par\noindent{\color{gray}#4}\end{limitation}}
\newcommand{\tightlist}{\setlength{\itemsep}{1pt}\setlength{\parskip}{0pt}\setlength{\parindent}{0pt}}
"""
    body = body.replace("SUBTITLE", subtitle).replace("TITLE", title)
    if columns:
        body += "\\begin{document}\n"
    else:
        body += "\\begin{document}\n"
    return body


def enddoc(columns=True):
    return ("\\end{multicols*}\n" if columns else "") + "\\end{document}\n"


def figure_line(record, wide=False):
    rel = Path("..") / "figures" / Path(record["PDF"]).name
    title = f"{record['图号']} {record['图名']}"
    source = record.get("来源", "证据登记")
    limitation = record.get("限制", "")
    if record.get("状态") == "数据不可得/尚未执行":
        return f"\\statusfig{{{safe(record['图号'])}}}{{{safe(record['图名'])}}}{{{latex_text(limitation)}}}{{来源：{latex_text(source)}}}\n"
    macro = "widefig" if wide else "fig"
    return f"\\{macro}{{{rel.as_posix()}}}{{{safe(title)}。{latex_text(limitation)}}}{{{latex_text(source)}}}\n"


def readout_table(readout):
    title, columns, rows = readout
    alignment = '@{}>{\\raggedright\\arraybackslash}X' + 'r' * (len(columns) - 1) + '@{}'
    def line(values):
        return ' & '.join(safe(v) for v in values) + r' \\' + '\n'

    return (f'\\medskip\\subsection*{{{safe(title)}}}\n'
            f'\\noindent{{\\renewcommand{{\\arraystretch}}{{1.30}}\\begin{{tabularx}}{{\\linewidth}}{{{alignment}}}\n'
            '\\toprule\n'+' & '.join(r'\textbf{' + safe(label) + '}' for label in columns)+r' \\'+'\n'+
            '\\midrule\n'+''.join(line(row) for row in rows)+'\\bottomrule\n\\end{tabularx}}\\par\n')


def key_values(research, turns, opsnet):
    audit = research.get("audit", [])
    passed = [r for r in audit if r.get("status") == "passed"]
    records = sum(r.get("records", 0) for r in passed)
    arrivals = sum(r.get("arrivals", 0) for r in passed)
    late = sum(r.get("arrivals_late", 0) for r in passed)
    minutes = sum(r.get("late_minutes", 0) for r in passed)
    mech = (turns.get("mechanism", {}).get("all") or [{}])[0]
    q3 = next((r for r in research.get("q3", []) if r.get("domain") == "year_2025"), {})
    q4 = next((r for r in turns.get("replay_contrasts", []) if r.get("budget_per_100") == 100 and r.get("efficiency") == .7 and r.get("strategy") == "risk"), {})
    return {
        "passed_months": len(passed), "target_months": len(research.get("target_months", [])), "records": records,
        "arrivals": arrivals, "late": late, "minutes": minutes, "late_rate": pct(late, arrivals),
        "edges": mech.get("edges", 0), "same_delta": mech.get("same_delta_pp"), "other_delta": mech.get("other_delta_pp"), "excess": mech.get("excess_pp"), "mech_ci": mech.get("ci_pp", [None, None]),
        "q3_model_gap": q3.get("model_minus_volume_pp"), "q3_aligned_gap": q3.get("aligned_minus_volume_pp"), "q4_gain": q4.get("proxy_per_100_difference"),
        "ops_rows": opsnet.get("metrics", {}).get("airport_months", "未取得"),
    }


def chapter_notes(research, turns, opsnet):
    q=research['q1']; key=key_values(research,turns,opsnet)
    airports={}
    for r in q['airports']:
        bucket=airports.setdefault(r['airport'],[0,0,0,0])
        for i,col in enumerate(('flights','arrivals','late','minutes')):
            bucket[i]+=r[col]
    order=sorted(airports,key=lambda a:airports[a][3],reverse=True)
    chosen='；'.join(f'{a} {v[3]/1e6:.1f} 百万分钟、每记录 {v[3]/v[0]:.1f} 分钟（有效到港 {v[1]:,}）'
                    for a in order[:4] for v in [airports[a]])
    share=pct(sum(airports[a][3] for a in order[:10]),key['minutes'])
    tails=sum(r['late_60'] for r in q['airports']); mech=turns.get('mechanism',{}).get('all',[])
    split='；'.join(f'{r["band"]} 分钟：{r["excess_pp"]:.2f} 个百分点（{r["edges"]:,} 边）' for r in mech if r['band']!='all')
    diag=read_json(EVIDENCE/'ranking-diagnostics.json',{})
    metrics={r['rule']:r for r in diag.get('metrics',[])} if diag.get('snapshot')==research['snapshot'] else {}
    analyses=[f'{r["domain"]}：强度模型 {fmt(r.get("model_minus_volume_pp"),2)}，总分钟模型 {fmt(r.get("aligned_minus_volume_pp"),2)}'
              for r in research['q3']]
    main=next((x for x in turns.get('replay_contrasts',[]) if x['strategy']=='risk' and x['budget_per_100']==100 and x['efficiency']==.7),{})
    ci=main.get('paired_month_ci') or [None,None]
    leg=research.get('legacy',{}).get('coverage',[])
    return [
        [f'原生报告承运人月档覆盖 {key["passed_months"]} 月，样本 {key["records"]:,} 条；另有 {len(leg)} 个不重叠 ASA 月档。两者合计 {key["records"]+sum(r["records"] for r in leg):,} 条，仅用于分口径历史描述。',
         '延误率以未取消、未备降且有到港延误时间的记录为分母；取消率以全部报告记录为分母。报告版、营销版和 T-100 的粒度不同，不能相加。相同机场月也不等于相同航班。'],
        [f'容量与单位负担应分别看。累计分钟前四机场：{chosen}。前十个目的机场合计占原生月档累计晚到分钟的 {share}。',
         f'至少晚到 60 分钟的到港有 {tails:,} 班，占全部达到 15 分钟晚到阈值的 {pct(tails,key["late"])}。机场规模、月波动和尾部不能从平均晚到率互相替代。F14 的组内变化与构成项只适用于共同承运人月。'],
        [f'差上加差按计划周转间隔分层：{split or "未取得"}。同机边只在机场连续、机尾匹配、时钟一致且不跨越未验证邻接时入样。',
         '异机在同机场、运营日、承运人、时段和相近周转组内置换，异机差不为零。它提示共同环境压力未被排除；差上加差不是已识别的因果效应。'],
        ['相对按量基线的固定名额月均覆盖差（百分点）：'+'；'.join(analyses)+'。跨年和冷启动域不可用总体平均代替。',
         (f'另作高负担月度分类：固定开发期第 90 百分位阈值 {diag["cutoff_minutes"]:,.0f} 分钟，2025 年观察到的测试候选 {diag["tested_rows"]:,}。AP 为 {metrics["raw"]["average_precision"]:.3f}；概率校准前后 Brier 为 {metrics["raw"]["brier"]:.5f} 和 {metrics["calibrated"]["brier"]:.5f}，校准没有改进这一指标。' if metrics else '场景分类尚未重算。')],
        [f'主回放固定每百机会预算 100 分钟、假设吸收效率 70%。风险规则相对均匀分配的代理差为 {fmt(main.get("proxy_per_100_difference"),2)} 分钟/百实投，按配对月重抽样区间为 [{fmt(ci[0],2)}，{fmt(ci[1],2)}]。',
         '主回放 S1–S3 共实际投入分钟；S4/S5 的分块容量压力使用另一组共同候选，不能跨轨直接比较。零效率代理收益为零。以保守场景推导的分钟盈亏条件不能替代真实成本或等货币预算。'],
        [f'OPSNET 与 BTS 共同覆盖 {len(opsnet.get("panel",[]))} 个机场月。两边的运行分母不同，结果用于交叉核对，不用于给单一航班分配外部原因。',
         '目前没有可核验的实际成本、容量与现场对照，不批准真实增配。建议先登记可调班表、机位、机组与成本，锁定对照组；若取消、出港尾部或资源冲突超过预先设定警戒线则停止。'],
    ]


def tex_team_table():
    header = " & ".join(rf"\textbf{{{safe(col)}}}" for col in FINAL_TEAM_COLUMNS)
    row_end = r"\\" + "\n"
    table = header + row_end + r"\midrule" + "\n" + "".join(
        " & ".join(map(safe, row)) + row_end for row in FINAL_TEAM_ROWS
    )
    return (
        r"{\sffamily\small\color{gray}组员与分工（按实际填写；合计 100\%，单人不少于 20\%）}\par\vspace{4mm}" "\n"
        r"\noindent\begin{tabular}{@{}p{2.6cm}p{3.2cm}p{4.3cm}p{3.2cm}@{}}" "\n"
        + table + "\n" + r"\end{tabular}\par" "\n"
    )


def write_report(research, turns, opsnet, registry):
    k = key_values(research, turns, opsnet)
    snapshot = research.get("snapshot", "未生成")
    title = "美国国内航班延误传播与周转缓冲配置"
    subtitle = f"研究重构版 · 证据快照 {snapshot} · 数据冻结期 2026-09"
    tex = preamble(title, subtitle)
    tex += r"""\thispagestyle{empty}
\vspace*{8mm}
{\sffamily\small\color{teal}\textbf{商务数据分析与应用 / 课程期末研究报告}}\par
\vspace{12mm}
{\sffamily\bfseries\fontsize{24}{30}\selectfont\color{navy}美国国内航班延误传播与周转缓冲配置\par}
\vspace{6mm}\noindent{\color{teal}\rule{\linewidth}{1pt}}\par
\vspace{4mm}{\sffamily\small\color{gray}研究重构版 · 证据快照 SNAPSHOT · 数据冻结期 2026-09\par}
\vfill
{\sffamily\small\color{gray}本报告以大纲要求为主线，保留已完成、有限、阻断与证据不足项；不把计划性分析写成已执行事实。}\par
\vspace{9mm}
""".replace("SNAPSHOT", snapshot) + tex_team_table() + r"""
\vfill{\small\color{gray}2026 年 12 月}\clearpage
"""
    tex += r"""\begin{multicols}{2}
\section{执行摘要}
\begin{finding}
本项目的结论不是“延误越多就应增加周转缓冲”，而是把四个问题拆开：负担位置、同机传播、事前预警和资源配置。当前通过审计的 BTS 报告承运人月档为 """ + fmt(k["passed_months"]) + r""" 个，目标目录共 """ + fmt(k["target_months"]) + r""" 个；通过审计的报告记录为 """ + fmt(k["records"]) + r""" 条，正常到港晚到率为 """ + k["late_rate"] + r"""。官方月档索引当前可核验至 2026 年 9 月，缺失月份不填零。
\end{finding}
\begin{finding}
机制结果显示，在 """ + fmt(k["edges"]) + r""" 条可重建同机边上，同机差为 """ + fmt(k["same_delta"], 2) + r""" 个百分点，异机对照差为 """ + fmt(k["other_delta"], 2) + r""" 个百分点，差上加差为 """ + fmt(k["excess"], 2) + r""" 个百分点，运营周区块重抽样 95\% 区间为 [""" + fmt(k["mech_ci"][0], 2) + r"""，""" + fmt(k["mech_ci"][1], 2) + r"""]。异机差不为零，因此结果支持“同机链路与共同冲击同时存在”的解释，不支持仅凭同机差宣称因果传播。
\end{finding}
\begin{finding}
预测和配置均保留失败与边界：2025 固定测试的强度排序相对按量基线差为 """ + fmt(k["q3_model_gap"], 2) + r""" 个百分点；对齐到总分钟目标的结果为 """ + fmt(k["q3_aligned_gap"], 2) + r""" 个百分点。100 分钟预算、70\% 吸收效率下，风险规则相对按量基线每百投入分钟的代理差为 """ + fmt(k["q4_gain"], 2) + r""" 分钟。该代理量不等于真实节省，真实成本、机位、机组和班表容量未核验，因此本报告不报告美元 ROI，也不批准直接增配。
\end{finding}
\section{研究问题与证据边界}
本报告按大纲的 Q1--Q4 顺序组织。Q1 只回答描述性负担位置；Q2 只回答同机相对异机的机制相容程度；Q3 只在登记的事前字段和时间留出样本内比较排序；Q4 只做固定分钟的历史回放。所有跨源材料都保留粒度、分母和冲突处理，不能把机场月 OPSNET、FAA 登机量或 T-100 执行量换算成逐班因果证据。
\begin{limitation}
数据冻结期是 2026 年 9 月，因为官方 BTS PREZIP 索引没有 2026 年 10 月及之后的月 ZIP。报告承运人版目录实际可用月与目标月不同；早期缺档若由 ASA 补档，只进入总体历史描述，不进入需要稳定机场、承运人和机尾键的逐班机制与配置分析。
\end{limitation}
"""
    # Core analytical narrative and figures.
    sections = [
        ("数据审计与跨源核验", ["F01", "F02", "F07", "F08", "F41", "F42", "F43", "F44", "F45", "F46"]),
        ("Q1 延误负担在哪里", ["F03", "F04", "F05", "F06", "F09", "F10", "F11", "F12", "F13", "F14", "F15", "F16", "F18"]),
        ("Q2 延误怎样传播", ["F17", "F19", "F20", "F21", "F22", "F23", "F24"]),
        ("Q3 哪些场景可以提前预警", ["F25", "F26", "F27", "F28", "F29", "F30", "F31", "F32"]),
        ("Q4 周转缓冲应该投向哪里", ["F33", "F34", "F35", "F36", "F37", "F38", "F39", "F40", "F48"]),
        ("外部验证、经济评价与运营试点", ["F47"]),
    ]
    narrative = {
        "数据审计与跨源核验": "数据底座由 BTS 报告承运人逐月记录、BTS 营销承运人匹配、T-100 月度执行量、NOAA 站点观测、FAA 登机量和 OPSNET 机场月组成。报告版与营销版是不同产品，营销版的更大记录量不能与报告版相加；BTS 与 T-100 只在共同键上对账；NOAA 站点若缺少同小时双产品，不生成伪差值；OPSNET 保留发生地延误、系统影响延误和系统影响分钟，不把它们拆到航班。",
        "Q1 延误负担在哪里": "Q1 同时看总晚到分钟、有效到港晚到率、取消率、尾部和机场规模。高流量高负担、低单位风险与低流量高单位风险是不同管理场景。固定构成标准化只在共同支持样本上比较，2020--2021 年单独保留，2026 年只做可用月份同比。",
        "Q2 延误怎样传播": "同机边需要计划与实际时间、机场连续、机尾唯一和到达先于后序出港等校验。异机置换控制提供共同机场日和时段下的参照，但它同样可能受到天气、设施和运行波动影响。因此“同机差更大”是传播机制相容证据，不是单独的因果识别。",
        "Q3 哪些场景可以提前预警": "主排序采用历史月度场景、机场、报告承运人和本地计划时段等事前可得信息；同机后序实际延误和事后天气不回流。强度排序、总分钟排序、按量基线和历史负担基线分别呈现。若简单基线胜出，报告保留规则基线。",
        "Q4 周转缓冲应该投向哪里": "主回放比较均匀、按量与按风险三种规则；有限容量另作压力测试。两条分析轨各自对齐共同候选与预算，不能跨轨把差值归给策略。",
        "外部验证、经济评价与运营试点": "XV01--XV03 只允许在已验证的机场、年份、承运人和联合留出域内讨论迁移。EC01 是同分钟预算，EC02 才能在真实货币和边际成本取得后计算；当前只给盈亏平衡门槛。推荐试点、暂缓补证和不建议投入分开，当前候选均暂缓补证。",
    }
    tex += '\\end{multicols}\\clearpage\n'
    for chapter, ((section, fids), notes) in enumerate(zip(sections,chapter_notes(research,turns,opsnet)),1):
        tex += f"\\section{{{chapter:02d}　{safe(section)}}}\n\\begin{{multicols}}{{2}}\n{latex_text(narrative[section])}\\par\n"
        for note in notes:
            tex += latex_text(note)+'\\par\n'
        for idx, fid in enumerate(fids):
            rec = next((r for r in registry if r.get("图号") == fid), None)
            if rec:
                if fid in {'F01','F07','F08','F09','F10','F12','F17','F18','F20','F21','F22','F29','F33','F41','F42','F43','F45','F46','F48'} and rec['状态']!='数据不可得/尚未执行':
                    tex += '\\end{multicols}\n' + ('\\clearpage\n' if fid in {'F41','F09','F22','F45'} else '') + figure_line(rec, wide=True) + '\\begin{multicols}{2}\n'
                else:
                    tex += figure_line(rec)
        tex += '\\end{multicols}' + ('\\clearpage' if chapter<=4 else '\\par\\bigskip') + '\n'
    tex += '\\begin{multicols}{2}\n'
    tex += r"""
\section{研究假设、证据交接与结论}
H1 的可检验部分是同机差上加差是否稳定且在短计划间隔下更强；当前结果支持差异存在，但共同冲击和配对选择仍未被完全隔离。H2 的可检验部分是固定名额下风险排序是否稳定超过按量基线；结果随目标定义和留出域变化，因此不能写成模型普遍胜出。H3 的可检验部分是同预算策略差异是否跨越多个效率和容量情景仍保持；当前结果只能支持“回放中存在可讨论的代理差”，不能支持真实投入收益。

R01--R06 的交接已经在要求追踪矩阵、图表登记、证据 JSON 和方法附录中绑定：来源进入审计，审计进入 Q1，Q1 的分层进入 Q2，Q2 的可用机制进入 Q3，Q3 的冻结排序进入 Q4，Q4 和外部验证共同决定试点边界。任何一个交接缺少输入，都不由下游文字补齐。

\begin{finding}
最终建议分三类：第一，保留风险规则作为候选排序，不宣称其优于所有模型；第二，先完成现场成本、机位、机组、班表、容量和对照组登记，再做小规模阶段性验证；第三，在共同冲击主导、外检失败、取消或尾部恶化以及真实成本不合算的场景下不建议投入。下一步需要运营方提供可调整的周转记录、真实资源消耗和预先登记的停止标准。
\end{finding}

\section{复现入口与交付说明}
本版本的报告数字、图表和网页共用同一证据快照。图表源数据位于 data/figure-data/，F01--F48 的来源、状态和限制位于 docs/audit/figure-registry.json，要求追踪矩阵同时提供 CSV、JSON 和 XLSX。原始 ZIP、Parquet、脚本和运行环境说明不在正文中展开，但均通过最终清单和复现说明定位。
"""
    tex += '\\end{multicols}\n\\end{document}\n'
    tex = tex.replace("SNAPSHOT", snapshot)
    path = PUBLICATION / "05-final-report.tex"
    path.write_text(tex, encoding="utf-8")
    compile_tex(path, REPORT, pdf_name=f'{FINAL_REPORT_NAME}.pdf')
    return path


def write_extended_report(research, turns, opsnet, registry, edition):
    snapshot=research['snapshot']; key=key_values(research,turns,opsnet)
    tex=preamble('美国国内航班延误与周转缓冲', '研究正文 / 2026 年 9 月冻结', columns=False)
    tex+=r'''\thispagestyle{empty}
\vspace*{20mm}
{\sffamily\large\color{teal} 航空运营研究 \quad 证据报告}\par\bigskip\hrule\vspace{24mm}
{\sffamily\bfseries\color{navy}\fontsize{33}{46}\selectfont 美国国内航班延误传播\par 与周转缓冲配置}\par\vspace{12mm}
{\Large 从风险定位、同机对照到资源回放}\par\bigskip
\begin{finding}
研究回答四件事：负担在哪里，延误如何延续，哪些场景可以提前排序，以及固定预算下怎样比较周转缓冲。机制证据与运营决策使用不同的门槛。
\end{finding}
\vspace{10mm}
''' + tex_team_table() + r'''
\vfill
'''
    tex+=f"\\noindent 证据快照 \\texttt{{{safe(snapshot)}}}\\quad 冻结至 2026 年 9 月\\par\\noindent 报告月档 {key['passed_months']:,} 个；报告记录 {key['records']:,} 条。\\par\\clearpage\n"
    tex+=r'''\section*{决策摘要与阅读索引}
\begin{multicols}{2}
\subsection*{决策摘要}
'''
    for chapter in chapter_notes(research,turns,opsnet):
        tex+='\\noindent '+latex_text(chapter[0])+'\\par\\medskip\n'
    tex+=r'''\columnbreak
\subsection*{专题索引}
'''
    for group,heading,fids in SECTIONS:
        first=fids.split()[0]; last=fids.split()[-1]
        tex+=f'\\noindent\\hyperlink{{{first}}}{{\\textbf{{{safe(group)}}}}}\\hfill \\pageref{{{first}}}\\par\n'
        tex+=f'\\noindent {safe(heading)}\\par\\noindent {safe(first)} 至 {safe(last)}\\par\\medskip\n'
    tex+=r'''\subsection*{独立交付}
全量图集包含核心图位和诊断补图。要求追踪矩阵、图表源表、方法附录与交互站点分别可查。未取得的证据不视为零。
\end{multicols}\clearpage
'''
    previous=''
    for i, p in enumerate(edition,1):
        fid,rec=p['id'],p['record']
        if fid:
            tex+=f'\\phantomsection\\label{{{fid}}}\\hypertarget{{{fid}}}{{}}\n'
        if previous!=p['group']:
            tex+=f'\\pdfbookmark[1]{{{safe(p["group"])}}}{{part-{i}}}\n'
        previous=p['group']
        tex+=f'\\noindent{{\\sffamily\\color{{teal}}{safe(p["group"])}\\hfill {safe(fid or f"专题 {i:02}")}}}\\par\\smallskip\\hrule\\medskip\n'
        tex+=f'\\section*{{{safe(p["title"])}}}\n'
        if p['first']:
            tex+='\\begin{finding}'+latex_text(p['first'][0])+'\\end{finding}\n'
        compact=rec and rec.get('单栏PDF')
        if compact:
            path=(Path('..')/'figures'/'compact'/Path(rec['单栏PDF']).name).as_posix()
            tex+='\\begin{multicols}{2}\\noindent '+latex_text(p['read'])+'\\par\\medskip '+latex_text(p['boundary'])+'\\par\n'
            tex+='\\medskip\\noindent\\textbf{数据。}'+latex_text(rec['来源'])+'。\\par\n'
            tex+=f'\\columnbreak\\noindent\\includegraphics[width=\\linewidth]{{{path}}}\\par\\end{{multicols}}\n'
        else:
            tex+='\\begin{multicols}{2}\\noindent '+latex_text(p['read'])+'\\par\n'
            tex+='\\columnbreak\\noindent '+latex_text(p['boundary'])+'\\par\\end{multicols}\n'
        if rec and not compact:
            limit=rec['限制']
            if fid=='F47':
                tex+=f'\\begin{{limitation}}\\textbf{{{safe(rec["状态"])}}}\\par {latex_text(limit)}\\end{{limitation}}\n'
            else:
                rel=(Path('..')/'figures'/Path(rec['PDF']).name).as_posix()
                height='.37' if fid=='F01' else '.48'
                tex+=f'\\begin{{center}}\\includegraphics[width=\\linewidth,height={height}\\textheight,keepaspectratio]{{{rel}}}\\end{{center}}\n'
            tex+='\\medskip\\noindent\\textbf{数据。}'+latex_text(rec['来源'])+'。\\par\n'
        if p['first'][1:]:
            tex+='\\begin{limitation}'+ ' \\par '.join(map(latex_text,p['first'][1:]))+'\\end{limitation}\n'
        if p.get('readout'):
            tex+=readout_table(p['readout'])
        if p.get('checks'):
            tex+='\\medskip\\hrule\\medskip\\subsection*{核验读数与下一步}\n\\begin{multicols}{2}\n'
            for heading, paragraph in p['checks']:
                tex+='\\noindent\\textbf{'+safe(heading)+'}\\par '+latex_text(paragraph)+'\\par\\medskip\n'
            tex+='\\end{multicols}\n'
        if i<len(edition):tex+='\\clearpage\n'
    tex+='\\end{document}\n'
    path=PUBLICATION/'05-final-report.tex'
    path.write_text(tex,encoding='utf-8')
    compile_tex(path, REPORT, pdf_name=f'{FINAL_REPORT_NAME}.pdf')
    return path


def compile_tex(tex_path: Path, output: Path, *, pdf_name=None):
    build = QA_CACHE / 'latex' / tex_path.stem
    build.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        proc = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", f"-output-directory={build}", tex_path.name], cwd=tex_path.parent, text=True, encoding="utf-8", errors="replace", capture_output=True)
        if proc.returncode:
            raise RuntimeError(f"xelatex failed for {tex_path.name}:\n{proc.stdout[-3000:]}\n{proc.stderr[-3000:]}")
    pdf = tex_path.with_suffix('.pdf').name
    shutil.copy2(build / pdf, output / (pdf_name or pdf))


def write_short_pdf(research, turns, registry, title, filename, fids, folder, intro):
    tex = preamble(title, "中文交付 / 同一证据快照", columns=False)
    tex += f"\\thispagestyle{{empty}}\\section*{{{safe(title)}}}\n{latex_text(intro)}\n\\begin{{multicols}}{{2}}\n"
    for fid in fids:
        rec = next((r for r in registry if r.get("图号") == fid), None)
        if rec and fid in {'F01','F08','F42','F46'}:
            tex += '\\end{multicols}\n' + figure_line(rec, wide=True) + '\\begin{multicols}{2}\n'
        elif rec:
            tex += figure_line(rec)
    tex += '\\end{multicols}\\end{document}\n'
    path = PUBLICATION / filename
    path.with_suffix(".tex").write_text(tex, encoding="utf-8")
    compile_tex(path.with_suffix(".tex"), folder)
    return path


def create_figure_atlas(registry):
    tex = preamble('研究图集', '核心图位与诊断补图', columns=False)
    tex += '\\section*{图表索引}\n\\begin{multicols}{2}\n'
    for rec in registry:
        fid = rec['图号']
        tex += f'\\noindent\\hyperlink{{{fid}}}{{\\textbf{{{fid}}} {safe(rec["图名"])}}}\\par\n'
    tex += '\\end{multicols}\\clearpage\n'
    for index, rec in enumerate(registry):
        fid = rec['图号']
        heading = latex_text(f'{fid}  {rec["图名"]}')
        state = latex_text(rec['状态'])
        source = latex_text(rec['来源'])
        limit = latex_text(rec['限制'])
        tex += f'\\hypertarget{{{fid}}}{{}}\\section*{{{heading}}}\n'
        tex += f'\\noindent{{\\sffamily\\color{{teal}}{state}}}\\par\\medskip\\hrule\\medskip\n'
        if rec['状态'] == '数据不可得/尚未执行':
            tex += f'\\begin{{limitation}}{limit}\\end{{limitation}}\n'
        else:
            rel = (Path('..') / 'figures' / Path(rec['PDF']).name).as_posix()
            tex += f'\\begin{{center}}\\includegraphics[width=\\linewidth,height=.61\\textheight,keepaspectratio]{{{rel}}}\\end{{center}}\n'
            tex += f'\\noindent\\textbf{{口径与限制}}\\quad {limit}\\par\\medskip\n'
        tex += f'\\noindent\\textbf{{来源}}\\quad {source}\\par\n'
        if index < len(registry) - 1:
            tex += '\\clearpage\n'
    tex += enddoc(False)
    tex_path = PUBLICATION / "figure-atlas.tex"; tex_path.write_text(tex, encoding="utf-8"); compile_tex(tex_path, ATLAS)


def create_method_appendix(research, registry):
    tex = preamble("方法附录与证据登记", "数据字典、指标合约、差距状态和限制", columns=True)
    tex += r"""\begin{multicols*}{2}
\section{数据字典与粒度}
主事实表是 BTS 报告承运人月度逐航班文件。报告记录、有效正常到港、取消、备降、状态冲突、出港延误和到港延误均有独立分母。T-100 是月×航段×承运人；NOAA 是站点×小时；FAA 登机量是机场×年；OPSNET 是机场×月。不同粒度不相加、不拆分到不存在的下级记录。
\section{指标合约}
到港晚到率定义为 ArrDelay>=15 且非取消、非备降且有 ArrDelay 的记录除以有效到港记录。晚到分钟是同一分母内的 ArrDelay 累计。取消率以全部报告记录为分母。周转代理仅对通过时间和机尾校验的同机边回放，按条边去重。
\section{模型与策略}
Q3 保留历史频率、按量、历史负担和 Ridge 基线。Q4 保留 S0 无新增、S1 均匀、S2 按量、S3 按风险、S4 约束优化和 S5 稳健配置；统一记录预算、实际投入、吸收效率、容量和遗憾值。没有真实成本时只报告分钟和盈亏平衡门槛。
\section{差距状态}
"""
    tex += "目标月数：" + fmt(len(research.get("target_months", []))) + "；通过审计报告月：" + fmt(sum(1 for r in research.get("audit", []) if r.get("status") == "passed")) + "。\n"
    tex += "所有大纲编号的逐项状态、影响、所需行动和最终位置见本地审计表 \\texttt{docs/audit/traceability.xlsx}。F01--F48 的状态以图表登记为准。\\par\n"
    for rec in registry:
        tex += f"\\textbf{{{safe(rec['图号'])}}} {safe(rec['图名'])}：{latex_text(rec.get('状态', ''))}；{latex_text(rec.get('限制', ''))}\\par\n"
    tex += enddoc(True)
    path = PUBLICATION / "methods.tex"; path.write_text(tex, encoding="utf-8"); compile_tex(path, METHOD)


def create_xlsx(research, registry):
    # Data dictionary.
    book = Workbook(); sheet = book.active; sheet.title = "数据字典"
    rows = [
        ("D01", "BTS报告承运人", "逐航班/月", "FlightDate, Origin, Dest, Tail_Number, DepDelay, ArrDelay, Cancelled, Diverted", "主事实表；通过月度审计"),
        ("D02", "BTS营销承运人", "逐航班/月", "运营承运人、航班号、机场ID、计划时刻", "跨产品匹配，不与D01相加"),
        ("D03", "T-100 Domestic Segment", "月×航段×承运人", "DEPARTURES_PERFORMED, SEATS, PASSENGERS", "运量对账，不是延误个体"),
        ("D04", "NOAA GHCNh", "站点×小时", "风、能见度及质量旗标", "按站点和质量筛选"),
        ("D05", "NOAA ISD", "站点×小时", "风、能见度及质量旗标", "与GHCNh可能共享观测"),
        ("D06", "FAA OPSNET", "机场×月", "运行量、系统影响延误、分钟", "机场月上下文，不是逐航班验证"),
        ("D07", "FAA/NASR/机场映射", "周期×机场", "机场位置及设施映射", "缺历史版本时记录误差"),
        ("D08", "NOAA Storm Events", "事件×空间", "事件时间、区域、类型", "未取得时不生成天气事件图"),
        ("D09", "IEM TAF", "预报×机场×时点", "D-1历史预报字段", "未取得时不做逐班D-1结论"),
    ]
    sheet.append(["编号", "来源", "粒度", "核心字段", "使用边界"]); [sheet.append(r) for r in rows]
    style_header(sheet, NAVY)
    for col, width in zip("ABCDE", [12, 26, 20, 54, 50]): sheet.column_dimensions[col].width = width
    sheet.freeze_panes = "A2"
    fig_sheet = book.create_sheet("图表登记")
    fig_sheet.append(["图号", "图名", "状态", "来源", "限制", "PDF", "源数据"])
    for r in registry: fig_sheet.append([r.get("图号"), r.get("图名"), r.get("状态"), r.get("来源"), r.get("限制"), r.get("PDF"), r.get("源数据")])
    style_header(fig_sheet, TEAL)
    for col, width in zip("ABCDEFG", [10, 28, 22, 42, 56, 36, 36]): fig_sheet.column_dimensions[col].width = width
    fig_sheet.freeze_panes = "A2"
    book.save(ROOT / 'data/data-dictionary.xlsx')
    # Copy traceability workbook under stable Chinese name.


def style_header(sheet, color):
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF"); cell.fill = PatternFill("solid", fgColor=color); cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for row in sheet.iter_rows(min_row=2):
        for cell in row: cell.alignment = Alignment(vertical="top", wrap_text=True)
    sheet.auto_filter.ref = sheet.dimensions


def create_markdown_docx(report_tex_path, research, turns, opsnet, registry, edition=()):
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Cm, Pt, RGBColor
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    doc = Document()
    cover = doc.sections[0]
    cover.page_width = Cm(21); cover.page_height = Cm(29.7)
    cover.top_margin = Cm(2.2); cover.bottom_margin = Cm(2.0); cover.left_margin = Cm(2.1); cover.right_margin = Cm(2.1)
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_before = Pt(92)
    r = p.add_run("商务数据分析与应用 / 课程期末研究报告"); r.bold = True; r.font.size = Pt(11); r.font.color.rgb = RGBColor(20, 100, 95)
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_before = Pt(24)
    r = p.add_run("美国国内航班延误传播\n与周转缓冲配置"); r.bold = True; r.font.size = Pt(25); r.font.color.rgb = RGBColor(23, 50, 70)
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"研究重构版 · 证据快照 {research.get('snapshot')} · 数据冻结期 2026-09"); r.font.size = Pt(10); r.font.color.rgb = RGBColor(90, 107, 114)
    p = doc.add_paragraph(); p.paragraph_format.space_before = Pt(50)
    p.add_run("研究边界：缺失来源、未执行分析和外推限制均在正文中保留；不以模拟值代替历史观测。")
    p = doc.add_paragraph(); p.paragraph_format.space_before = Pt(54)
    p.add_run("组员与分工（按实际填写；合计 100%，单人不少于 20%）")
    add_team_table(doc, final=True)

    body = doc.add_section(WD_SECTION.NEW_PAGE)
    body.page_width = Cm(21); body.page_height = Cm(29.7)
    body.top_margin = Cm(1.9); body.bottom_margin = Cm(1.8); body.left_margin = Cm(1.8); body.right_margin = Cm(1.8)
    cols = body._sectPr.find(qn('w:cols'))
    if cols is None:
        cols = OxmlElement('w:cols'); body._sectPr.append(cols)
    cols.set(qn('w:num'), '2'); cols.set(qn('w:space'), '420')

    normal = doc.styles['Normal']; normal.font.name = 'Times New Roman'; normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor(34, 51, 59); normal._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    normal.paragraph_format.line_spacing = 1.12; normal.paragraph_format.space_after = Pt(4)
    for name, size, color in [('Heading 1', 16, RGBColor(23,50,70)), ('Heading 2', 12, RGBColor(20,100,95)), ('Heading 3', 10, RGBColor(23,50,70))]:
        st = doc.styles[name]; st.font.name = 'Arial'; st.font.size = Pt(size); st.font.bold = True; st.font.color.rgb = color; st._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')

    header = body.header.paragraphs[0]; header.alignment = WD_ALIGN_PARAGRAPH.LEFT
    hr = header.add_run('美国国内航班延误传播与周转缓冲配置  |  商务数据分析与应用'); hr.font.size = Pt(8); hr.font.color.rgb = RGBColor(90,107,114)
    footer = body.footer.paragraphs[0]; footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr = footer.add_run('证据快照 ' + str(research.get('snapshot')) + '  ·  '); fr.font.size = Pt(8); fr.font.color.rgb = RGBColor(90,107,114)
    fld = OxmlElement('w:fldSimple'); fld.set(qn('w:instr'), 'PAGE'); footer._p.append(fld)

    vals = key_values(research, turns, opsnet)
    doc.add_heading('执行摘要', level=1)
    for text in [
        f"当前通过审计的 BTS 报告承运人月档为 {vals['passed_months']} / {vals['target_months']} 个，报告记录 {vals['records']:,} 条；有效正常到港晚到率为 {vals['late_rate']}。官方目录当前可核验至 2026 年 9 月。",
        f"在 {vals['edges']:,} 条可重建同机边上，同机差 {vals['same_delta']:.2f}pp、异机对照差 {vals['other_delta']:.2f}pp，差上加差 {vals['excess']:.2f}pp（运营周区块 95% 区间 {vals['mech_ci'][0]:.2f}–{vals['mech_ci'][1]:.2f}）。异机差不为零，仍需保留共同冲击解释。",
        f"2025 固定测试的强度排序相对按量基线差 {vals['q3_model_gap']:.2f}pp；对齐总分钟目标差 {vals['q3_aligned_gap']:.2f}pp。100 分钟预算、70% 吸收效率下，风险规则相对均匀分配每百投入分钟的代理差为 {vals['q4_gain']:.2f} 分钟。真实成本和现场容量未取得，不报告美元 ROI，也不建议直接增配。",
        "数据冻结期为 2026-09。报告版目录缺档以可核验的 ASA 聚合补充，不恢复逐航班。IEM TAF、逐航班事前概率校准及现场试点仍为缺口。"
    ]: doc.add_paragraph(text)

    sections = [
        ("数据审计与跨源核验", "数据底座由 BTS 报告承运人逐月记录、BTS 营销承运人匹配、T-100 月度执行量、NOAA 站点观测、FAA 登机量和 OPSNET 机场月组成。报告版与营销版是不同产品，不可相加；T-100 只在共同键上对账；OPSNET 保留机场月粒度，不拆到单个航班。", ["F01","F02","F07","F08","F41","F42","F43","F44","F45","F46"]),
        ("Q1 延误负担在哪里", "Q1 同时看晚到总分钟、有效到港晚到率、取消率、尾部和机场规模。固定构成标准化只在共同支持样本上比较，疫情期单列，2026 年仅作可用月份同比。高流量高负担与高单位风险不是同一管理场景。", ["F03","F04","F05","F06","F09","F10","F11","F12","F13","F14","F15","F16","F18"]),
        ("Q2 延误怎样传播", "同机边需通过机场连续、机尾唯一及计划/实际时间校验。异机置换在相近机场日和时段内提供参照，但也可能受到天气、设施和运行波动影响。“同机差更大”是机制相容证据，不是单独的因果识别。", ["F17","F19","F20","F21","F22","F23","F24"]),
        ("Q3 哪些场景可以提前预警", "主排序使用事前可得的机场、报告承运人、计划时段和历史信息；事后机尾结果与天气不回流。强度排序、总分钟排序、按量基线和历史负担基线分别呈现。简单基线胜出时保留规则。", ["F25","F26","F27","F28","F29","F30","F31","F32"]),
        ("Q4 周转缓冲应该投向哪里", "主回放与有限容量压力测试采用不同候选约束，各自对齐预算和月份。代理收益不是已实现收益；真实机位、机组和排班约束尚未核验。", ["F33","F34","F35","F36","F37","F38","F39","F40","F48"]),
        ("外部验证、经济评价与运营试点", "留出诊断仍来自同一 BTS 报告制度；OPSNET 是 12 个机场、24 个月的机场月交叉核验。真实成本、容量和现场对照组未取得，所有候选暂缓补证；不得把同分钟代理换算为货币 ROI。", ["F47"]),
    ]
    figmap = {r.get('图号'): r for r in registry}
    for (section, narrative, fids), notes in zip(sections,chapter_notes(research,turns,opsnet)):
        doc.add_heading(section, level=1)
        doc.add_paragraph(narrative)
        for note in notes:
            doc.add_paragraph(note)
        if section == "数据审计与跨源核验":
            doc.add_paragraph(f"数据覆盖：目标目录 {vals['target_months']} 月；当前快照通过审计 {vals['passed_months']} 月。跨源数据的粒度、质量旗标、缺失状态和来源差异不作静默填补。")
        if section.startswith("Q2"):
            doc.add_paragraph("估计对象是同机边内的差异减去异机对照差异；运营周是重抽样单位。置信区间量化抽样波动，不消除未观察混杂。")
        if section.startswith("Q3"):
            doc.add_paragraph("预测结果随目标定义而变化：强度覆盖与总分钟覆盖不是同一估计目标，不能合并成一个模型优劣判断。")
        if section.startswith("Q4"):
            doc.add_paragraph("经济评价分同分钟预算与同货币预算两条轨道。缺少边际成本时，只能列出盈亏平衡所需成本阈值，不填写美元 ROI。")
        for fid in fids:
            rec = figmap.get(fid)
            if not rec: continue
            p = doc.add_paragraph(); p.paragraph_format.keep_with_next = True
            r = p.add_run(f"{rec['图号']}  {rec['图名']}  |  {rec.get('状态','')}"); r.bold = True; r.font.size = Pt(10); r.font.color.rgb = RGBColor(23,50,70)
            image = DELIVERY / rec.get('单栏PNG',rec.get('PNG',''))
            if image.is_file() and rec.get('状态')!='数据不可得/尚未执行':
                p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.keep_with_next = True
                p.add_run().add_picture(str(image), width=Inches(3.18))
            p = doc.add_paragraph(); p.paragraph_format.space_after = Pt(6)
            r = p.add_run("来源：" + str(rec.get("来源", "")) + "。限制：" + str(rec.get("限制", ""))); r.font.size = Pt(10); r.font.color.rgb = RGBColor(73,91,97)

    doc.add_heading('研究假设、证据交接与决策边界', level=1)
    doc.add_paragraph("H1 的同机差上加差在当前样本中为正，但共同冲击和配对选择未被完全隔离。H2 的排序表现依目标和留出域变化，不能写成模型普遍胜出。H3 的策略代理差尚未跨越真实成本、容量和现场效果验证。R01--R06 的证据交接由要求追踪矩阵、图表登记、证据 JSON 和方法附录共同定位；任一交接缺少输入时，下游不以文字补齐。")
    doc.add_paragraph("推荐试点：当前无满足真实成本、容量与独立现场验证条件的推荐对象。暂缓补证：具有历史回放候选价值但缺少运营约束和现场成本的机场-承运人-时段单元。不建议投入：共同冲击主导、外检失败、取消或尾部指标恶化、成本高于盈亏平衡阈值的单元。下一步由运营方提供实际可调整周转、机位/机组/班表资源、成本和预登记停止规则。")
    doc.add_heading('证据专题与口径索引', level=1)
    previous=''
    shown={fid for _,_,fids in sections for fid in fids}
    for p in edition:
        if p['group']!=previous:
            doc.add_heading(p['group']+'：'+p['heading'],level=2)
            previous=p['group']
        doc.add_heading(f"{p['id']}  {p['title']}".strip(),level=3)
        for key in ('read','boundary'):
            if p[key]:doc.add_paragraph(p[key])
        rec=p['record']
        if rec:
            if p['id'] not in shown and rec['状态']!='数据不可得/尚未执行':
                image=DELIVERY/rec['PNG']
                pfig=doc.add_paragraph();pfig.alignment=WD_ALIGN_PARAGRAPH.CENTER
                pfig.add_run().add_picture(str(image),width=Inches(3.12))
            if rec['状态']=='数据不可得/尚未执行':
                doc.add_paragraph(rec['状态']+'。'+rec['限制'])
        if p.get('readout'):
            title, headers, rows = p['readout']
            doc.add_heading(title,level=3)
            for row in rows:
                para=doc.add_paragraph()
                para.add_run(f'{row[0]}：').bold=True
                para.add_run('；'.join(f'{key} {value}' for key,value in zip(headers[1:],row[1:])))
        for heading, paragraph in p.get('checks',[]):
            doc.add_heading(heading,level=3);doc.add_paragraph(paragraph)
    out = REPORT / f"{FINAL_REPORT_NAME}.docx"
    doc.save(str(out))
    return out


def legacy_repro_text(snapshot):
    return f"""# 复现说明

证据快照：`{snapshot}`。数据冻结期为 `2026-09`。

```powershell
python -m pip install -r requirements.txt
pwsh -NoProfile -File ./scripts/rebuild-results.ps1
```

在结果包根目录执行。分析代码统一在 `src/`，脚本在 `scripts/`，网页模板在 `web/`。需要 XeLaTeX、ctex、中文字体及 Chromium 或 Edge。若上游文件修订，以来源清单哈希为准；重下载不保证维持原发布快照。离线站点不需要 Python、模型或网络，不要拆散 `10_交互仪表板/` 下的页面和附件。

原始 ZIP 与 Parquet 不进入发布包。包内保留聚合结果、图表源表、来源指纹和脚本，不能从中还原航班级记录。缺失不填零。
"""


def legacy_skill_text():
    return """# 技能执行日志

| Skill 或工具 | 用途 | 输入 | 执行动作 | 输出 | 状态 |
|---|---|---|---|---|---|
| analytics-orchestrator | 技能路由 | 大纲、旧报告和目标交付 | 区分审计、分析、出版、交互和发布 | 交付顺序与验收范围 | 已执行 |
| pdf / documents | A4 双栏与校样 | 证据专题、图表登记及矢量图 | XeLaTeX 构建，编辑版 Word 渲染，按页制图检查 | 主报告、Word、图集及校样 | 已执行 |
| scientific-visualization / matplotlib | 图面重排与单位核验 | 64 个登记图位、真实聚合数据 | 调整轴距、重排标签、引线和纹理，说明移至正文图注 | PDF、SVG、PNG 与源表 | 已执行 |
| DuckDB / pandas | 聚合对账 | 冻结月档审计及分组结果 | 保留粒度、核对 F33 策略基线、F46 气象配对 | 图表源数据与追踪矩阵 | 已执行；未重写研究快照 |
| frontend-ui-engineering / Playwright | 图表交互 | 每图源表、单位、形态和边界 | 加载图位、键盘读数、筛选、导出、断网和触屏复核 | 唯一离线站点 | 已执行 |
| deployment-release-engineering | 发布与回退 | 离线审核构建、独立 Pages 检出 | 白名单校核、非强推发布、线上文件检查 | GitHub Pages 与发布记录 | 运行结果见质量保证 |

采用的编辑规范：参照 Nature Research Figure Guide 的可辨标签、清晰对照、色彩冗余，以及 PLOS One 图形指南的终稿尺寸可读性。中文图统一使用清晰的无衬线字形；纸面版保留矢量，网页附件不依赖在线字体。参考不构成期刊合规认证。

- Nature：<https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/>
- PLOS One：<https://journals.plos.org/plosone/s/figures>

图形与出版设计不改变样本、分母、区间或研究边界。
"""


def write_manifest(research, registry):
    files = []
    paths = [ROOT / 'README.md', ROOT / 'requirements.txt', ROOT / 'data/data-dictionary.xlsx']
    for folder in (REPORTS, ROOT / 'docs', SOURCES, EVIDENCE, ROOT / 'data/manifest',
                   ROOT / 'src', ROOT / 'scripts', ROOT / 'tests', ROOT / 'web'):
        paths.extend(folder.rglob('*'))
    for path in sorted(paths):
        if (path.is_file() and path.name not in {'release-manifest.json','final-signoff.json','prior-assignment.pdf'}
                and '__pycache__' not in path.parts
                and path.suffix not in {'.aux','.log','.out','.toc','.xdv','.fls','.fdb_latexmk','.pyc'}):
            with path.open("rb") as stream: digest = hashlib.file_digest(stream, "sha256").hexdigest()
            files.append({"path": path.relative_to(DELIVERY).as_posix(), "bytes": path.stat().st_size, "sha256": digest})
    payload = {"项目": "航班延误传播与周转缓冲配置", "证据快照": research.get("snapshot"),
               "官方数据冻结期": max(research['target_months']), "图表数量": len(registry), "文件": files}
    (REGISTRY / "release-manifest.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    dirs()
    research = read_json(EVIDENCE / "research.json", {}) or {}
    turns = read_json(EVIDENCE / "turns.json", {}) or {}
    opsnet = read_json(EVIDENCE / "opsnet.json", {}) or {}
    registry_payload = read_json(REGISTRY / "figure-registry.json", {"figures": []}) or {"figures": []}
    registry = registry_payload.get("figures", [])
    edition=list(dossiers(registry,DELIVERY,chapter_notes(research,turns,opsnet),research,turns))
    write_extended_report(research, turns, opsnet, registry, edition)
    create_figure_atlas(registry)
    create_method_appendix(research, registry)
    write_short_pdf(research, turns, registry, "执行摘要", "executive-summary.tex", ["F01", "F09", "F23", "F28", "F33", "F47"], SUMMARY, "面向管理决策的短版摘要：先区分负担、机制、预警和配置，再明确哪些证据足以进入试点，哪些仍需现场补证。")
    write_short_pdf(research, turns, registry, "质量保证报告", "quality-report.tex", ["F01", "F02", "F41", "F42", "F46"], QA, "本报告列出数据快照、全量图位、跨源口径、失败结果和出版检查；状态卡不是伪结果。")
    create_xlsx(research, registry)
    create_markdown_docx(PUBLICATION / "05-final-report.tex", research, turns, opsnet, registry, edition)
    write_manifest(research, registry)
    print(f"publication: {research.get('snapshot')} -> {DELIVERY}")


if __name__ == "__main__":
    raise SystemExit('Historical generator disabled. Use scripts/update-publication.ps1 for the five reports.')
