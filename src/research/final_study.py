"""Selective integration of the supplied final-study plates into the full frozen report."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from base64 import b64decode
from bisect import bisect_right
import json
import re
from pathlib import Path
import shutil
from urllib.parse import unquote
import xml.etree.ElementTree as ET

import fitz

from src.course_reports import SOURCE, WORK, split_caption, tex, vector_pdfs
from .fixed_word import PRINT_SCALE, word
from src.project_paths import PUBLICATION, REPORTS, FINAL_REPORT_NAME

FOLDER = PUBLICATION / 'final-study'
ANNEX_GROUPS = (
    ('来源归档与版本核对', frozenset({'01-03','01-04','01-06','01-11','01-12','01-16'})),
    ('预处理规则与样本筛选', frozenset({'02-02','02-04','02-05','02-06','02-07','02-10'})),
    ('月度分布的补充核对', frozenset({'03-02'})),
    ('排序回放与事后参照', frozenset({'04-18','04-19'})),
)
GROUPS = tuple(title for title, _ in ANNEX_GROUPS)
ANNEX_KEEP = frozenset().union(*(ids for _, ids in ANNEX_GROUPS))
SUPPLEMENT_CHARTS = {
    '01-03': 'E14', '01-04': 'A05', '01-06': 'A02', '01-11': 'D03',
    '01-12': 'A07', '01-16': 'D04', '02-02': 'B07', '02-04': 'E04',
    '02-05': 'B03', '02-06': 'B01', '02-07': 'B04', '02-10': 'B06',
    '03-02': 'S02', '04-18': 'M06', '04-19': 'D18',
}
SUPPLEMENT_PLACEMENTS = {
    '数据到决策的核查顺序': ('02-02', '02-06'),
    '报告承运人版月度覆盖': ('01-03', '01-04', '01-16'),
    '从归档到配置的证据机制': ('01-06', '01-11'),
    '全体报告记录的互斥状态': ('01-12',),
    '同机重建字段缺失的月度序列': ('02-05',),
    '同机与异机对照的构造': ('02-04',),
    '为什么同时保留极端阈值和分位数': ('02-07',),
    '同月参照下的逐年晚点点阵': ('03-02',),
    '机场天气匹配的三种观测状态': ('02-10',),
    '代理吸收并非运营实验结果': ('04-19',),
    '等预算回放的四联诊断': ('04-18',),
}
# New artwork wins where it answers the same question, even with a different encoding.
REPLACE = json.loads((FOLDER / 'matches.json').read_text(encoding='utf-8'))
RELABELED = {'D01', 'A06', 'P35'}
# The fifth report keeps every chart within one text column.
READING = {
    'A06': '报告版覆盖的年代更长。柱高用于比较归档空间；需估算文件数时，应另查核验清单。',
    'E10': '对齐自然月后，可以看出不同年份的高点并不固定在同一个月。',
    'E11': '低流量时段的晚点率更易受少数记录影响，应同时核对该小时的有效到港数。',
    'M03': '每个留出域内的三根柱可直接比较排序能力；判断概率是否可靠，仍需回到分箱校准。',
    'S04': '深色格标出较高风险的时段。各格对应实际观测组合，不能在相邻星期之间插值。',
}


def study_column(plate, exhibit):
    return True
SUMMARY = ('本报告保留完整期末研究的四步证据链：先定位延误负担，再对照同机与异机衔接，随后检验月度固定名额排序，最后比较等分钟投入。'
           '归档、样本筛选、时序分布和预算回放的补充图，分别放在对应分析段落之后。')


def plates():
    out = []
    index = json.loads((FOLDER / 'artwork.json').read_text(encoding='utf-8'))
    for key in ('01', '02', '03', '04'):
        report = json.loads((SOURCE / f'{key}.json').read_text(encoding='utf-8'))
        out.extend(f for f in report['body'] if f['kind'] == 'figure')
    if list(index) != [f['id'] for f in out] or len(out) != 86:
        raise ValueError('The source-package plate map must account for all 86 figures')
    if len(set(REPLACE.values())) != len(REPLACE) or not set(REPLACE.values()) <= set(index):
        raise ValueError('Each matched figure must have one distinct input')
    if any(f['ref'] != ref for ref, key in REPLACE.items() if ref not in RELABELED for f in out if f['id'] == key):
        raise ValueError('The source-package plate-to-study mappings have changed')
    return out


def supplement_command(plate):
    title, note = split_caption(plate['caption'])
    source = f"第{plate['id'][:2]}册 {tex(plate['number'])}"
    return (r'\StudySupplement{' + plate['id'] + '}{' + tex(source) + '}{'
            + tex(title) + '}{' + tex(note) + '}')


def supplement_pair_command(first, second):
    plates_by_id={plate['id']:plate for plate in plates()}
    arguments=[]
    for ident in (first,second):
        plate=plates_by_id[ident]
        title,note=split_caption(plate['caption'])
        source=f"第{ident[:2]}册 {tex(plate['number'])}"
        arguments.extend((ident,tex(source),tex(title),tex(note)))
    return r'\StudySupplementPair{'+'}{'.join(arguments)+'}'


def supplement_page_index(pdf, *, require_all=False):
    """Locate the printed supplement labels in this exact PDF edition."""
    chart_by_plate = SUPPLEMENT_CHARTS
    entries = {}
    with fitz.open(pdf) as paper:
        chapter_pages = [page for level, title, page in paper.get_toc()
                         if level == 1 and re.match(r'^第[一二三四五六七八]章', title)]
        for page in paper:
            text = re.sub(r'\s+', '', page.get_text())
            for match in re.finditer(r'补充图(0[1-4]-\d{2})（第0[1-4]册图\d+\.\d+）', text):
                ident = match[1]
                if ident not in chart_by_plate:
                    continue
                key = chart_by_plate[ident]
                if key in entries:
                    raise ValueError(f'Supplement {ident} appears more than once in {pdf.name}')
                page_number = page.number + 1
                chapter = bisect_right(chapter_pages, page_number) - 1
                if chapter < 0:
                    raise ValueError(f'Supplement {ident} has no numbered chapter in {pdf.name}')
                entries[key] = {'id': ident, 'page': page_number, 'chapter': chapter}
    if require_all and entries.keys() != set(chart_by_plate.values()):
        raise ValueError(f'Incomplete supplement PDF page index: {pdf.name}')
    return {'sha256': sha256(pdf.read_bytes()).hexdigest(), 'charts': entries}


def integrate_supplements(body):
    by_id = {plate['id']: plate for plate in plates() if plate['id'] in ANNEX_KEEP}
    placed = [key for keys in SUPPLEMENT_PLACEMENTS.values() for key in keys]
    if len(placed) != len(set(placed)) or set(placed) != ANNEX_KEEP:
        raise ValueError('Every unused source figure must be placed once in a relevant chapter')
    for heading, keys in SUPPLEMENT_PLACEMENTS.items():
        marker = r'\section{' + heading + '}'
        start = body.find(marker)
        if start < 0:
            raise ValueError(f'Missing supplement insertion section: {heading}')
        section_end = start + len(marker)
        # Insert each source-plate supplement after its matching figure and
        # interpretation, not at the end of a chapter with otherwise empty space.
        next_unit = re.search(r'\\(?:StudyEvidencePair|section|chapter)(?:\{|\b)', body[section_end:])
        end = section_end + next_unit.start() if next_unit else len(body)
        if heading=='数据到决策的核查顺序' and len(keys)==2:
            entries=[supplement_pair_command(*keys)]
        else:
            entries=[supplement_command(by_id[key]) for key in keys]
        figures = '\n' + '\n'.join(entries) + '\n'
        body = body[:end] + figures + body[end:]
    return body


def turn_on_layout(body):
    body = integrate_supplements(body)
    body = body.replace(r'\Cover{\StudyTeam}'+'\n'+r'\pagenumbering{arabic}\setcounter{page}{2}',
        r'\StudyJacket{study-front.png}\pagenumbering{Roman}\setcounter{page}{1}', 1)
    body = body.replace(r'\chapter{研究问题', r'\clearpage\pagenumbering{arabic}\chapter{研究问题', 1)
    # Keep a chapter's ordinary paragraphs and chart boxes in the same column
    # stream. Wide evidence tables suspend the stream and then resume it.
    start = body.index(r'\chapter{研究问题')
    end = body.index(r'\Needspace{52mm}', start)
    chapters = re.sub(r'(?m)^(\\chapter\{[^{}]+\})', r'\1\n\\StartFlow', body[start:end])
    chapters = re.sub(r'(?m)^(\\chapter\{)', r'\\StopFlow\n\1', chapters)
    chapters = chapters.replace(r'\Needspace{72mm}', r'\Needspace{3\baselineskip}')
    body = body[:start] + chapters.removeprefix('\\StopFlow\n') + '\\StopFlow\n' + body[end:]
    return body.replace(r'\end{document}', r'\StudyJacket{study-back.png}'+'\n'+r'\end{document}',1)


def install_art(job, ids, atlas, *, cover_mode="local"):
    entries = plates()
    if not REPLACE.keys() <= set(ids):
        raise ValueError('A matched figure has no corresponding main-text chart')
    (WORK / 'figures').mkdir(parents=True, exist_ok=True)
    selected=[f for f in entries if f['id'] in ANNEX_KEEP]
    if set(SUPPLEMENT_CHARTS) != ANNEX_KEEP:
        raise ValueError('Every integrated supplement must have one readable SVG chart')
    dest=job / 'phase-figures'; dest.mkdir(exist_ok=True)
    chart_dir=job/'charts'
    for f in selected:
        chart=SUPPLEMENT_CHARTS[f['id']]
        for suffix in ('.pdf','.svg'):
            source=chart_dir/f'{chart}-column{suffix}'
            if not source.is_file():raise FileNotFoundError(source)
            shutil.copyfile(source,dest/(f['id']+suffix))
    from src.project_paths import ROOT
    background = ROOT / '封面封底' / '背景.png'
    if not background.is_file():
        raise FileNotFoundError(background)
    shutil.copyfile(background, job / 'study-background.png')
    for side in ('front', 'back'):
        if cover_mode == 'public':
            source=SOURCE/'covers'/f'05-{side}.jpg'
        else:
            suffix='封面' if side=='front' else '封底'
            source=ROOT/'封面封底'/f'05-期末研究报告-航班延误传播与周转缓冲配置-{suffix}.png'
        if not source.is_file(): raise FileNotFoundError(source)
        shutil.copyfile(source,job/f'study-{side}{source.suffix}')
    (job / 'study-art.tex').write_text(r'\newcommand{\AllStudySVG}{}'+'\n',encoding='utf-8')
    (job / 'phase-plates.tex').write_text('',encoding='utf-8')


def finish(pdf, qa, *, publish=False):
    output = pdf.parent / FINAL_REPORT_NAME
    companion = output.with_suffix('.docx')
    # Embed each chart as a separate high-resolution PNG with its original alpha.
    word(pdf, companion, '期末研究报告：航班延误传播与周转缓冲配置', scale=PRINT_SCALE)
    qa['word_sha256'] = sha256(companion.read_bytes()).hexdigest()
    if publish:
        for source in (pdf, companion):
            target = (REPORTS / FINAL_REPORT_NAME).with_suffix(source.suffix)
            staged = target.with_suffix(source.suffix+'.tmp')
            shutil.copyfile(source,staged); staged.replace(target)
    return companion



# In ordinary 2-D plots the page can show through the paper and plotting area.
# Keep the panels of maps, heatmaps and other diagrams where fill carries meaning.
TRANSPARENT_TRACES = frozenset({'bar', 'scatter', 'scattergl', 'box', 'violin', 'histogram'})
VECTOR_STYLE = 'single-column-transparent-v1'


def vectorize_study_charts(atlas, ids, chart_dir, *, only=None):
    """Print fifth-volume charts from vector SVG, expanding Plotly heatmap tiles."""
    from src.course_reports import vector_pdfs
    from .edition import LIB, WIDTH, compact, json_text, write
    from .final_vectors import vector_cells
    from playwright.sync_api import sync_playwright

    chart_dir.mkdir(parents=True, exist_ok=True)
    shell=chart_dir/'vector-export.html'
    write(shell,'<!doctype html><meta charset="utf-8"><div id="plot"></div><script src="plotly.min.js"></script>')
    shutil.copyfile(LIB,chart_dir/'plotly.min.js')
    assets=[]
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        page=browser.new_page(viewport={'width':WIDTH,'height':650})
        page.goto(shell.as_uri(),wait_until='load')
        for fid in ids:
            if only is not None and fid not in only:continue
            plate=atlas[fid]
            if any(trace.get('type') in {'surface','scatter3d','mesh3d','volume','isosurface'} for trace in plate.data):
                raise ValueError(f'{fid}: 3-D/WebGL artwork must be replaced by a readable 2-D vector plate')
            data,layout,height=compact(plate)
            if (all(trace.get('type') in TRANSPARENT_TRACES for trace in data)
                    and not layout.get('shapes') and not layout.get('images')
                    and layout.get('plot_bgcolor') in (None, 'white', '#fff', '#ffffff')):
                layout.update(paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)')
            # Print chart labels at a true single-column reading size. The SVG
            # paths, scales and data remain vector; only the typography grows.
            minimum_label_size=10 if fid=='B01' else 16
            def promote_labels(node):
                if isinstance(node,dict):
                    for role in ('font','tickfont','textfont','labelfont','rangefont'):
                        value=node.get(role)
                        if isinstance(value,dict) and 'size' in value:
                            value['size']=max(minimum_label_size,float(value['size']))
                    for value in node.values():promote_labels(value)
                elif isinstance(node,list):
                    for value in node:promote_labels(value)
            promote_labels(layout);promote_labels(data)
            uri=page.evaluate("""async ({data,layout,w,h})=>{
                const node=document.getElementById('plot'); Plotly.purge(node);
                data.forEach(t=>{if(t.type==='scattergl')t.type='scatter';if(t.type==='heatmap')t.zsmooth=false;});
                await Plotly.newPlot(node,data,{...layout,width:w,height:h,autosize:false,
                    uniformtext:{minsize:15,mode:'hide'}},{staticPlot:true,displayModeBar:false});
                await document.fonts.ready;
                return Plotly.toImage(node,{format:'svg',width:w,height:h});
            }""",json.loads(json_text(dict(data=data,layout=layout,w=310,h=height))))
            head,payload=uri.split(',',1)
            raw=b64decode(payload) if ';base64' in head else unquote(payload).encode('utf-8')
            svg=vector_cells(raw,max_raster=1200)
            svg_path=chart_dir/f'{fid}-column.svg'
            pdf_path=chart_dir/f'{fid}-column.pdf'
            svg_path.write_bytes(svg)
            assets.append((svg_path,pdf_path))
            print(f'Vector chart {fid}',flush=True)
    vector_pdfs(assets)
    for svg_path,pdf_path in assets:
        root=ET.parse(svg_path).getroot()
        if any(node.tag.rsplit('}',1)[-1] in {'image','foreignObject'} for node in root.iter()):
            raise ValueError(f'Raster or foreign SVG content remains in {svg_path.name}')
        with fitz.open(pdf_path) as proof:
            if len(proof)!=1 or proof[0].get_images(full=True):
                raise ValueError(f'Printed chart is not purely vector: {pdf_path.name}')


def main():
    from src.research import edition as e
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reuse-charts',action='store_true',help='Reuse complete single-column SVG/PDF chart cache')
    p.add_argument('--refresh-vectors',action='store_true',help='Re-export unique study SVGs from the frozen data')
    p.add_argument('--publish',action='store_true',help='Replace both local files under reports/ (does not deploy)')
    p.add_argument('--public',action='store_true',help='Compile a separate copy with anonymized covers for Pages')
    p.add_argument('--pdf-only',action='store_true');a=p.parse_args()
    if a.public and a.publish:p.error('The public proof must not replace the authored local edition')
    chart_dir=e.BUILD/'charts'
    if a.public:e.BUILD=e.BUILD/'public'
    if a.pdf_only and a.publish:p.error('The PDF and Word must be updated together')
    e.BUILD.mkdir(parents=True, exist_ok=True)
    atlas=e.build_dense(e.build_review_plates(e.build_plates(e.editorialize(e.build_atlas()))))
    content,docs,ids,body=e.catalog(atlas)
    if a.refresh_vectors:
        from .final_vectors import export
        from .final_refined_art import write_refined
        export(atlas,REPLACE,ids[5],FOLDER/'figures')
        write_refined(atlas,FOLDER/'refined')
    snapshot=e.load(e.AUDIT/'scan.json')['frozen_snapshot']
    from .report_charts import build_report_charts
    chart_atlas=dict(atlas)
    chart_atlas.update(build_report_charts())
    vector_ids=set(ids[5]) | set(SUPPLEMENT_CHARTS.values())
    style_stamp = chart_dir / 'study-vector-style.txt'
    cached = (a.reuse_charts and style_stamp.is_file()
              and style_stamp.read_text(encoding='utf-8').strip() == VECTOR_STYLE
              and all((chart_dir / f'{key}-column.{suffix}').is_file()
                      for key in vector_ids for suffix in ('svg', 'pdf')))
    if not cached:
        style_stamp.unlink(missing_ok=True)
        vectorize_study_charts(chart_atlas, sorted(vector_ids), chart_dir, only=vector_ids)
        style_stamp.write_text(VECTOR_STYLE + '\n', encoding='utf-8')
    if a.public:
        import os
        job_charts=e.BUILD/'charts';job_charts.mkdir(exist_ok=True)
        for key in vector_ids:
            for ext in ('svg','pdf'):
                src=chart_dir/f'{key}-column.{ext}';dst=job_charts/src.name
                dst.unlink(missing_ok=True)
                try:os.link(src,dst)
                except OSError:shutil.copyfile(src,dst)
    metrics=e.document_sources(atlas,{},body,snapshot,ids,cover_mode='public' if a.public else 'local')
    qa=e.build_pdfs(atlas,{5:ids[5]},metrics)['05']
    qa.update(stage_artwork=len(plates()), integrated_supplement_artwork=len(ANNEX_KEEP), main_replacements=REPLACE, study_only=len(ids[5])-len(REPLACE))
    if not a.pdf_only:finish(e.BUILD/'05.pdf',qa,publish=a.publish)
    (e.BUILD/'final-study-audit.json').write_text(json.dumps(qa,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    main()
