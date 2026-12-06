"""Build four course labs from the frozen snapshot and the canonical figures."""

import argparse
import os
import shutil
import subprocess
from tempfile import TemporaryDirectory

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

from evidence_snapshot import load
from project_paths import FIGURES, LAB_REPORT_NAMES, REPORTS, QA_CACHE
from report_cover import add_team_table


def content(x):
    audit = x['audit']
    q, t = x['q1'], x['turns']
    records, arrivals, late, cancelled, diverted, ambiguous, missing = (
        sum(r[k] for r in audit) for k in ('records', 'arrivals', 'arrivals_late', 'cancellations',
                                          'diversions', 'ambiguous_status', 'arrival_missing'))
    n_asa = len(x['legacy']['coverage'])
    asa_rows = sum(r['records'] for r in x['legacy']['coverage'])
    interval = lambda ci: f'[{ci[0]:.2f}, {ci[1]:.2f}]'
    n_late = next(r['flights'] for r in q['arrival_bands'] if r['band'] == '晚点至少 180 分钟')
    airport = x['tops'][0]
    s = next(r for r in q['standardization'] if r['year_a'] == 2024 and r['year_b'] == 2025)
    m = t['mechanism']['all'][0]
    rank = next(r for r in x['q3'] if r['domain'] == 'year_2025')
    contrast = next(r for r in t['replay_contrasts'] if r['strategy'] == 'risk'
                    and r['budget_per_100'] == 100 and r['efficiency'] == .7)
    return [
        (LAB_REPORT_NAMES[0], '商务数据采集', '构建可审计的航班档案', (
            ('1 选题概述', '机场延误管理需要区分延误总负担、单班风险与可以分配缓冲的周转机会。因此，采集既要覆盖长期月份，又要获得部分航班的计划时刻和机尾信息，另取外部资料核对口径。'),
            ('2 数据采集的目的及规划', f'目标期为 1987 年 10 月至 2026 年 9 月，共 {x["target"]} 个月。报告版保留月档和逐行字段；历史补档用于接续总体描述；外部数据按各自粒度并列核对。'),
            ('3 数据源及数据内容', 'BTS 报告版提供航班、机场、承运人、机尾和延误等字段；营销版仅作重叠期对照。ASA 提供历史航班；NOAA 为站点小时，T-100 为航段月，FAA 登机量为机场年，OPSNET 为机场月。'),
        ), 'F08', '各来源可用期；时间覆盖不代表同一记录粒度。', (
            ('4 数据采集方法及过程', 'acquire.py 从 BTS 目录按产品前缀和年月建立候选清单。下载先写临时文件，检查长度、ZIP 中唯一非空 CSV、表头和 SHA-256 后入库；已有合格文件可复用。data/manifest 中按月记录来源、文件和状态。'),
            ('5 数据采集的结果', f'通过质检的 BTS 报告版有 {len(audit)} 个月、{records:,} 条记录。另选 {n_asa} 个非重叠 ASA 月、{asa_rows:,} 条记录补足总体历史描述；{len(x["legacy"]["overlap"])} 个重叠月只用于口径对账。'),
            ('6 实验总结与讨论', '覆盖期说明取得并审计的月份，不代表所有外部源都能匹配到逐班。ASA 不参与需要稳定机场标识或机尾的下游分析。源站修订后，应重新核对文件指纹。'),
        ), 'F01', 'BTS 月档覆盖与不同来源状态。', 'src/acquire.py、src/legacy.py；data/manifest/acquisition.json'),
        (LAB_REPORT_NAMES[1], '商务数据预处理', '统一状态、分母与周转连接口径', (
            ('1 原始数据概述及分析', f'{len(audit)} 个 BTS 报告月共有 {records:,} 条记录。月档含取消、备降、到港延误缺失、机尾缺失和各机场本地时刻；这些记录不能用一种删除规则处理。'),
            ('2 数据预处理的目的及原则', '保留月档原始口径；分别建立总报告记录、有效正常到港与可构造同机连接的集合。将缺失和冲突作为可审计状态，不把缺失当成零或正常。'),
            ('3 数据预处理的方法、工具及过程', 'PyArrow 按字段类型流式解压 CSV 并写 Parquet；DuckDB 查验月份、状态及缺失。构造同机边时以机尾、机场与有序时刻核对，转换本地时区，剔除时间异常及不满足周转窗口的连接。'),
        ), 'F02', '筛选漏斗与审计分母。', (
            ('4 数据预处理的结果', f'有效正常到港 {arrivals:,} 条，其中晚到至少 15 分钟 {late:,} 条。全部报告记录中取消 {cancelled:,} 条；备降标记 {diverted:,} 条、冲突状态 {ambiguous:,} 条，正常状态下到港时差缺失 {missing:,} 条。报告分别登记各项，不把统计列机械相加。'),
            ('5 实验总结与讨论', '晚到用有效正常到港作分母，取消用全部报告记录作分母。机尾、时区及机场连续规则进一步缩小同机分析范围，不能把周转样本的结果直接推广至全体航班。'),
        ), 'F07', '分组留存用于核对处理范围。', 'src/ingest.py、src/turns.py；data/manifest/audit.json'),
        (LAB_REPORT_NAMES[2], '商务数据统计分析', '从五种角度解释航班延误', (
            ('1 预处理后的数据简介', f'机场月、承运人月、航线和星期时段汇总来自 {records:,} 条报告记录；有效正常到港 {arrivals:,} 条。ASA 仅补充总体历史，不与细粒度 BTS 样本混合。'),
            ('2 数据统计分析的目的', '把高风险、总延误负担和结构变化分开，判断应优先核对哪些运营场景。'),
            ('3 数据统计分析方法及过程', f'① 时间：按月追踪晚到与取消，再分季节比较（F03–F04）。② 机场：比较总分钟和条件晚到率，{airport["airport"]} 的总负担为 {airport["minutes"]:,.0f} 分钟，条件晚到率为 {airport["rate"]:.2f}%（F09）。③ 承运人：在共同月份和承运人支持集固定构成，2024 至 2025 年原始差 {s["raw_diff_pp"]:+.2f} 个百分点，标准化差 {s["standardized_pp"]:+.2f} 个百分点（F05/F14）。'),
        ), 'F09', '机场总负担和条件风险不是同一个排序。', (
            ('3 数据统计分析方法及过程（续）', f'④ 日历时段：用星期和当地计划出港四小时段做交叉热力图，保留每组支持量（F12）。⑤ 尾部：在有效到港记录内按延误分钟分档，晚到至少 180 分钟的航班有 {n_late:,} 架次；用分布与分位差对照均值（F10/F15）。'),
            ('4 数据统计分析结果', f'BTS 样本内晚到率为 {late / arrivals:.2%}，取消率为 {cancelled / records:.2%}，分母不同。机场总负担适合确定排查规模，条件率适合比较观察风险；时段热力图和尾部分布用于定位总体平均会掩盖的差异。'),
            ('5 实验总结与讨论', '未观察的单元不视为零。固定构成与分层描述用于可比性核对，不证明特定承运人、时段或天气是延误原因。'),
        ), 'F12', '星期与当地出港时段联合分层。', 'src/analyze.py、src/flight_distributions.py；data/figure-data/'),
        (LAB_REPORT_NAMES[3], '商务数据挖掘分析', '场景排序与同预算周转决策', (
            ('1 数据简介', f'排序单位是机场、报告承运人、本地四小时时段与月份的组合。2025 年留出使用 {rank["training_rows"]:,} 条训练场景记录；同机回放另使用满足时间、机尾与机场连续约束的连接。'),
            ('2 数据挖掘的目的及方法', '方法一：用 Ridge 回归估计强度或总分钟，与按量等基线比较。方法二：固定缓冲预算，在同一候选集上回放均匀、按量、风险等配置规则，比较代理吸收分钟。'),
            ('3 数据挖掘过程', '排序固定前 10% 名额，用滞后特征并按时间留出，另做机场、承运人和联合留出；不使用当月结果作为输入。回放固定预算、效率与配置规则，报告实际投放而非仅比较名义预算。'),
        ), 'F28', '固定候选份额下的观察负担覆盖。', (
            ('4 数据挖掘结果', f'2025 年固定留出：以强度排序时，相对按量覆盖差 {rank["model_minus_volume_pp"]:+.2f} 个百分点；按对齐的总分钟任务比较为 {rank["aligned_minus_volume_pp"]:+.2f} 个百分点。预算 100 分钟/百机会、效率 70% 时，风险规则相对均匀每百实际投入多吸收 {contrast["proxy_per_100_difference"]:.2f} 个代理分钟，{contrast["months"]} 个配对月的 95% 区间为 {interval(contrast["paired_month_ci"])}。'),
            ('5 实验总结与讨论', f'同机与异机对照差仍存在，差上加差为 {m["excess_pp"]:.2f} 个百分点，但不能排除共同冲击。留出不等于独立逐班外验，代理分钟不等于现金收益。缺实际排班、资源约束及成本，暂缓真实增配。'),
        ), 'F33', '同预算比较以均匀分配为基线。', 'src/analyze.py、src/ranking_diagnostics.py、src/turns.py；data/snapshot/'),
    ]


def add_figure(doc, fid, caption):
    path = FIGURES / f'{fid}.png'
    with Image.open(path) as image:
        width = min(15.7, 7.3 * image.width / image.height)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=Cm(width))
    p = doc.add_paragraph(f'{fid}  {caption}', 'Caption')
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER


def make_doc(row, key, path):
    slug, title, subject, first, fig1, cap1, second, fig2, cap2, sources = row
    doc = Document()
    doc.core_properties.title = f'{title}实验报告'
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(1.9)
    for name, font, pt in (('Normal','SimSun',11), ('Title','Microsoft YaHei',25),
                           ('Heading 1','Microsoft YaHei',13), ('Caption','Microsoft YaHei',9)):
        style = doc.styles[name]
        style.font.name, style.font.size = 'Times New Roman', Pt(pt)
        style.font.color.rgb = RGBColor.from_string('263341')
        style.element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), font)
    normal = doc.styles['Normal'].paragraph_format
    normal.space_after, normal.line_spacing = Pt(6), 1.15
    header = sec.header.paragraphs[0]
    header.text = f'商务数据分析与应用  /  实验 {slug[:2]}  /  证据快照 {key}'
    header.runs[0].font.size = Pt(9)
    doc.add_heading(f'{title}实验报告', 0)
    doc.add_paragraph(f'航班延误传播与周转缓冲配置：{subject}')
    add_team_table(doc)
    for i, (sections, fig, caption) in enumerate(((first, fig1, cap1), (second, fig2, cap2))):
        if i:
            doc.add_page_break()
        for heading, paragraph in sections:
            doc.add_heading(heading, level=1)
            doc.add_paragraph(paragraph)
        add_figure(doc, fig, caption)
    doc.add_paragraph(f'复核入口：{sources}。与期末报告共用冻结快照 {key}。')
    doc.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--soffice', default=os.getenv('SOFFICE'), help='LibreOffice command or executable path')
    parser.add_argument('--output', type=type(REPORTS), default=QA_CACHE / 'historical-labs')
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(REPORTS.resolve()):
        parser.error('Historical Word/PDF must not be written to the current reports directory')
    office = args.soffice or shutil.which('soffice')
    if not office and os.name == 'nt':
        from pathlib import Path
        candidate = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'LibreOffice/program/soffice.com'
        office = str(candidate) if candidate.is_file() else None
    if not office:
        parser.error('LibreOffice is required to generate PDF; supply --soffice or set SOFFICE')
    x = load(include_top_airports=True)
    with TemporaryDirectory(prefix='flight-labs-') as scratch:
        from pathlib import Path
        stage = Path(scratch)
        slugs = []
        for row in content(x):
            slugs.append(row[0])
            make_doc(row, x['snapshot'], stage / f'{row[0]}.docx')
        subprocess.run([office, f'-env:UserInstallation={(stage / "profile").as_uri()}', '--headless',
                        '--convert-to', 'pdf', '--outdir', str(stage),
                        *(str(stage / f'{slug}.docx') for slug in slugs)], check=True)
        args.output.mkdir(parents=True, exist_ok=True)
        for slug in slugs:
            pdf = stage / f'{slug}.pdf'
            if not pdf.is_file() or pdf.stat().st_size == 0:
                raise RuntimeError(f'No PDF exported for {slug}')
        for slug in slugs:
            for ext in ('.docx','.pdf'):
                name = slug + ext
                shutil.copy2(stage / name, args.output / name)
        print(f'{x["snapshot"]}: four labs, PDF + DOCX -> {args.output}')


if __name__ == '__main__':
    main()
