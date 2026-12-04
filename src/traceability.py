"""Build the auditable requirement, figure and evidence registry for the rebuild."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from project_paths import ROOT, EVIDENCE, REGISTRY as OUT, BASELINE, PUBLICATION


FIGURE_CATALOG = {
    "F01": "月度覆盖矩阵", "F02": "数据筛选漏斗", "F03": "延误率与取消率对齐图",
    "F04": "季节子序列", "F05": "固定覆盖指数折线", "F06": "分组差值森林图",
    "F07": "分组留存条", "F08": "数据可用期甘特图", "F09": "流量与风险四象限",
    "F10": "经验累积分布", "F11": "承运人箱线与离群点", "F12": "星期×时段热力图",
    "F13": "漏斗区间图", "F14": "规模与构成瀑布分解", "F15": "分位差图",
    "F16": "排名变化斜率图", "F17": "条件转移热力图", "F18": "航线地理地图",
    "F19": "同机航段时间轴", "F20": "聚合传播路径流图", "F21": "共同事件对齐时间带",
    "F22": "二维密度六边图", "F23": "同机与异机差值森林图", "F24": "传播链长阶梯图",
    "F25": "特征时点泳道", "F26": "基线与模型哑铃图", "F27": "PR曲线",
    "F28": "Top-K累计负担覆盖曲线", "F29": "校准曲线及频数", "F30": "机场规模×时段误差矩阵",
    "F31": "特征贡献与消融点图", "F32": "滚动评估区间带", "F33": "同预算配对收益差",
    "F34": "预算与收益前沿", "F35": "敏感性龙卷风图", "F36": "策略资源分配矩阵",
    "F37": "遗憾值阶梯图", "F38": "候选稳定性点阵", "F39": "仿真可信度压力带",
    "F40": "资源约束填充条", "F41": "报告版与营销版匹配组成", "F42": "BTS与T-100一致性散点",
    "F43": "GHCNh与ISD站点差值图", "F44": "FAA与BTS对齐小倍图", "F45": "天气事件地图与索引",
    "F46": "来源一致性矩阵", "F47": "试点二维矩阵", "F48": "多情景平行坐标图",
}

STATUS_TEXT = {
    "completed": "已完成",
    "limited": "已完成但有限制",
    "partial": "部分完成",
    "blocked": "数据不可得/尚未执行",
    "insufficient": "证据不足",
}


def read_json(path: Path, default=None):
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def parse_rows(text: str):
    rows = []
    for match in re.finditer(r"\\(?:Row|Handoff)\{([^{}]+)\}\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}", text):
        ident, description = match.groups()
        rows.append((ident.replace("\\newline", " ").strip(), re.sub(r'\s+', ' ', description).strip()))
    for match in re.finditer(r"\\textbf\{(H[1-3])：\}([^\n]+)",text):
        rows.append(match.groups())
    return rows


def expand_ids(token: str):
    ids = []
    for prefix, start, end in re.findall(r"([A-Z]{1,3})(\d{1,2})--(\d{1,2})", token):
        ids.extend(f"{prefix}{i:02d}" for i in range(int(start), int(end) + 1))
    for prefix, number in re.findall(r"\b([A-Z]{1,3})(\d{1,2})\b", token):
        ident = f"{prefix}{int(number):02d}" if prefix != 'H' else f'H{number}'
        if ident not in ids:
            ids.append(ident)
    return ids


def evidence_status(ident, figure_files):
    if ident in figure_files:
        rec = figure_files[ident]
        reverse = {value: key for key, value in STATUS_TEXT.items()}
        return reverse[rec['状态']], f"{rec['来源']}。{rec['限制']}"
    if ident in {"F43", "F45"} and not (ROOT / "data" / "warehouse" / "noaa.parquet").is_file():
        return "blocked", "NOAA 站点或天气事件数据尚未恢复；保留图位，不以缺失填零。"
    if ident.startswith("F"):
        return "partial", "图位已登记，当前快照尚未生成对应图；需要补充源表或完成新增计算。"
    if ident.startswith("D"):
        if ident=='D07':
            return 'blocked','当前机场定位使用 airportsdata；FAA 登机量对照不等于历史 NASR。'
        if ident=='D08' and (ROOT/'data/snapshot/storm-events.json').is_file():
            return 'limited','已核验 NOAA 事件行和地理支持；只覆盖面板和 50 公里范围。见 F21/F45 与 data/manifest/storm-events.json。'
        if ident in ('D04','D05'):
            return ('limited','站点风及能见度按质量标记筛选；双产品对账仅限共同站点、共同时间，不是独立外验。') if (ROOT/'data/snapshot/weather-overlap.json').is_file() else ('limited','现有站点观测尚缺同时间双产品对账。')
        paths = {
            "D01": ROOT / "data" / "warehouse" / "reporting",
            "D02": ROOT / "data" / "warehouse" / "marketing",
            "D03": ROOT / "data" / "warehouse" / "t100",
            "D04": ROOT / "data" / "warehouse" / "noaa.parquet",
            "D05": ROOT / "data" / "warehouse" / "noaa.parquet",
            "D06": EVIDENCE / "opsnet.json",
            "D07": EVIDENCE / "faa.json",
            "D08": ROOT / "data" / "raw" / "storm-events",
            "D09": ROOT / "data" / "raw" / "iem-taf",
        }
        if paths.get(ident) and paths[ident].exists():
            return "limited", f"已有输入或聚合：{paths[ident].relative_to(ROOT)}；以对应来源清单中的审计和配对范围为准。"
        return "blocked", "输入源或历史版本尚未取得；不把计划性描述写成已完成。"
    if ident.startswith("U"):
        notes = {
          'U01':'覆盖、机场、年份、承运人及本地时段可筛；未做趋势框选。',
          'U02':'起讫表与地图联动，可筛选与导出；未做全航线年度钻取。',
          'U03':'可切换同机对照域、查月度支持及样例；未实现逐段自由复盘。',
          'U04':'跨来源证据可切换，天气事件提供机场与年份索引；不支持航班级因果复盘。',
          'U05':'可切留出域，校准、消融及 Top-K 扫描在图档中；未提供逐班 D-1。',
          'U06':'固定预算、效率及容量情景可切换，不外插至未计算点。',
          'U07':'图表档案及静态证据直接查询；模型问答仅限可选本地服务。',
          'U08':'按筛选导出 CSV 和矢量图，网址保存筛选；尚未全量联动工作包。'}
        return 'limited',notes.get(ident,'交互证据不足。')
    if ident.startswith("EC"):
        return ('blocked' if ident in ('EC02','EC04') else 'limited'), '只报告同分钟回放与盈亏平衡门槛；真实成本、容量和货币 ROI 未取得。'
    if ident.startswith("XV"):
        return "limited", "留出结果来自同一 BTS 制度；OPSNET 为机场月交叉核验，不是逐航班独立外部验证。"
    if ident.startswith("R"):
        return "partial", "已有研究快照和图表源表；候选级配置、现场实施或独立验证等下游交接尚未全部通过。"
    if ident.startswith("H"):
        return "limited", "假设已预先登记；结论按测试指标和反例降级，不自动视为因果成立。"
    if ident.startswith("T"):
        return "partial", "验收项已登记；最终版本需在全量重建后重新执行并保留日志。"
    if ident.startswith("W"):
        return "partial", "工作包已从大纲映射到数据和图表；状态随源表恢复与重算更新。"
    return "partial", "已登记，待最终证据快照确认。"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    outline = (PUBLICATION / "outline.tex").read_text(encoding="utf-8")
    report_text = ""
    report_txt = BASELINE / 'original-report-pages.txt'
    if report_txt.is_file():
        report_text = report_txt.read_text(encoding="utf-8", errors="ignore")
    rows = parse_rows(outline)
    evidence = read_json(EVIDENCE / "research.json", {}) or {}
    registry = read_json(OUT/'figure-registry.json',{})
    figure_files = {r['图号']:r for r in registry.get('figures',[])} if registry.get('snapshot')==evidence.get('snapshot') else {}
    audit = [r for r in evidence.get("audit", []) if r.get("status") == "passed"]
    target = len(evidence.get("target_months", []))
    actual = len(audit)
    snapshot = evidence.get("snapshot", "未生成")
    requirement_rows = []
    seen = set()
    for raw_id, description in rows:
        ids = expand_ids(raw_id) or [raw_id]
        for ident in ids:
            if ident in seen:
                continue
            seen.add(ident)
            status, note = evidence_status(ident, figure_files)
            pages=[str(i) for i, page in enumerate(report_text.split('\f'),1) if re.search(rf'(?<![A-Z0-9]){re.escape(ident)}(?![0-9])',page)]
            requirement_rows.append({
                "要求编号": ident,
                "大纲原始要求": description,
                "现有证据": note,
                "当前报告证据": '有明确编号（不等于已完成）' if pages else '旧报告未检出明确编号',
                "旧报告页码": ', '.join(pages) or '未定位',
                "旧图号": ident if ident in FIGURE_CATALOG and pages else '未定位',
                "缺口": note if status != 'completed' else '当前图位已按口径验收，仍需匹配出版快照',
                "影响": "高" if ident.startswith(("F", "W", "R", "EC", "XV")) else "中",
                "执行状态": STATUS_TEXT[status],
                "数据可得性": "已取得" if status == "completed" else ("有限" if status == "limited" else "待补"),
                "所需行动": "重新运行全量 ETL、图表和出版验收；保留缺口说明" if status not in {"completed", "limited"} else "保留源表、参数、图注和复跑指纹",
                "最终位置": figure_files[ident]['PDF'] if ident in figure_files else 'docs/supplements/methods.pdf',
                "快照": snapshot,
            })

    extra = {**FIGURE_CATALOG,'R01':'冻结范围、字段及发布规则，移交审计。',
              'R06':'移交同预算、外检与运营试点准入条件。'}
    for ident, title in extra.items():
        if ident not in seen:
            status, note = evidence_status(ident, figure_files)
            requirement_rows.append({
                "要求编号": ident, "大纲原始要求": title, "现有证据": note,
                "当前报告证据": "旧报告有部分相关图表" if ident in report_text else "未覆盖",
                "旧报告页码": '未定位', "旧图号": '未定位', "缺口": note,
                "影响": "高", "执行状态": STATUS_TEXT[status],
                "数据可得性": "已取得" if status == "completed" else "待补",
                "所需行动": "完成正式图位并通过视觉、数值和来源验收",
                "最终位置": figure_files[ident]['PDF'] if ident in figure_files else 'docs/audit', "快照": snapshot,
            })

    payload = {
        "项目": "航班延误传播与周转缓冲配置",
        "生成时间": "2026-12-03",
        "官方月档最新可用月份": "2026-09",
        "目标月份": target,
        "当前通过审计报告月": actual,
        "当前快照": snapshot,
        "数据真实性声明": "缺失月、不可得源和未执行实验保留为状态，不以零值或模拟值代替。",
        "requirements": requirement_rows,
        "figures": [{"图号": k, "图名": v, "状态": next((r["执行状态"] for r in requirement_rows if r["要求编号"] == k), "未登记")} for k, v in FIGURE_CATALOG.items()],
    }
    (OUT / "traceability.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    with (OUT / "traceability.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(requirement_rows[0]))
        writer.writeheader(); writer.writerows(requirement_rows)

    workbook = Workbook()
    sheet = workbook.active; sheet.title = "要求追踪矩阵"
    headers = list(requirement_rows[0])
    sheet.append(headers)
    for row in requirement_rows: sheet.append([row[h] for h in headers])
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF"); cell.fill = PatternFill("solid", fgColor="173246")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for row in sheet.iter_rows(min_row=2):
        for cell in row: cell.alignment = Alignment(vertical="top", wrap_text=True)
    widths = [12, 48, 54, 25, 16, 12, 48, 8, 23, 12, 44, 37, 16]
    for idx, width in enumerate(widths, 1): sheet.column_dimensions[chr(64 + idx)].width = width
    sheet.freeze_panes = "A2"; sheet.auto_filter.ref = sheet.dimensions
    fig_sheet = workbook.create_sheet("图表目录")
    fig_headers = ["图号", "图名", "状态"]
    fig_sheet.append(fig_headers)
    for row in payload["figures"]: fig_sheet.append([row[h] for h in fig_headers])
    for cell in fig_sheet[1]: cell.font = Font(bold=True, color="FFFFFF"); cell.fill = PatternFill("solid", fgColor="14645F")
    fig_sheet.column_dimensions["A"].width = 12; fig_sheet.column_dimensions["B"].width = 34; fig_sheet.column_dimensions["C"].width = 22
    fig_sheet.freeze_panes = "A2"
    workbook.save(OUT / "traceability.xlsx")

    summary = [
        "# 第一轮全量审计登记",
        "- 官方 BTS 月档索引当前可用至：2026-09。",
        f"- 目标月份：{target}；报告承运人版通过审计：{actual}。",
        "- 旧报告中的计划性要求不自动视为已完成；每个要求均有独立状态。",
        "- F01-F48、W01-W32、R01-R06、EC01-EC04、XV01-XV03、U01-U08、H1-H3、D01-D09、T01-T28 均以编号形式登记。",
        "- 数据缺口不会被填成零；不能取得的来源保留为阻断或有限证据。",
    ]
    (OUT / "traceability-notes.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"traceability: {len(requirement_rows)} requirements; snapshot={snapshot}; audited={actual}/{target}")


if __name__ == "__main__":
    main()
