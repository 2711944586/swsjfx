"""Compile four course reports from canonical text and print-ready SVG assets.

Word prose and tables remain native/editable; each chart is inserted separately.
"""
from __future__ import annotations

import argparse
from itertools import combinations
import json
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import fitz

from src.project_paths import ROOT, BUILD, LAB_REPORT_NAMES, REPORTS
from .course_word import word

SOURCE = ROOT/'docs/publication/course-reports'
FIGURE_SOURCE = SOURCE/'print-figures'
WORK = BUILD/'course-reports'
REPORT_ART = SOURCE.parent/'final-study'/'refined'
# Use the frequency-checked chart for print; leave website assets untouched.
PRINT_REFINEMENTS = {'04-01'}
# These figures were rebuilt from frozen numeric/chart data as true vector art.
DATA_VECTOR_FIGURES = {'01-13','02-05','02-13','03-19','04-03','04-06','04-11','04-16'}
VECTOR_FIGURES = PRINT_REFINEMENTS | DATA_VECTOR_FIGURES
FULL = 491.28
COLUMN_GAP = 18.0
COLUMN = (FULL-COLUMN_GAP)/2-4.0
FIGURE_MAX_HEIGHT = 430.0
BODY_HEIGHT = 704.0
WIDTH, HEIGHT = 595.28, 841.89
HEADINGS = {'chapter', 'heading', 'section'}
LATEX = {'\\':r'\textbackslash{}', '&':r'\&','%':r'\%\hspace{0pt}','$':r'\$', '#':r'\#', '_':r'\_', '{':r'\{', '}':r'\}', '~':r'\textasciitilde{}', '^':r'\textasciicircum{}', '\n': ' '}


def tex(text):
    parts=re.split(r'(https?://[^\s，。；、\]）]+)',str(text))
    return ''.join(r'\url{'+p.rstrip('.,')+'}'+p[len(p.rstrip('.,')):] if i%2 else ''.join(LATEX.get(c,c) for c in p) for i,p in enumerate(parts))


def vector_pdfs(assets):
    from playwright.sync_api import sync_playwright
    # Chromium applies the CJK font fallback specified by the SVG. Cairo's toy
    # font resolver can render both axis titles as empty boxes on Windows.
    if not assets:return
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        page=browser.new_page()
        for source,target in assets:
            raw=source.read_text(encoding='utf-8'); root=ET.fromstring(raw)
            embedded=[e for e in root.iter() if e.tag.rsplit('}',1)[-1]=='image']
            foreign=[e for e in root.iter() if e.tag.rsplit('}',1)[-1]=='foreignObject']
            if foreign or len(embedded) > 1:
                raise ValueError(f'Unsupported SVG content in {source.name}')
            if embedded:
                href=embedded[0].get('href') or embedded[0].get('{http://www.w3.org/1999/xlink}href','')
                if not href.startswith('data:image/png;base64,'):
                    raise ValueError(f'External or non-PNG image in {source.name}')
            def css_length(value):
                if not value:raise ValueError(f'Missing intrinsic size in {source.name}')
                value=value.strip()
                return value if re.fullmatch(r'[0-9.]+(?:px|pt|pc|in|cm|mm)',value) else value+'px' if re.fullmatch(r'[0-9.]+',value) else (_ for _ in ()).throw(ValueError(f'Unsupported SVG size {value!r}'))
            width,height=(css_length(root.get(dim)) for dim in ('width','height'))
            page.set_content(f'<!doctype html><meta charset="utf-8"><style>html,body{{margin:0;padding:0}}'
                f'@page{{size:{width} {height};margin:0}}svg{{display:block}}</style>{raw}')
            page.evaluate('document.fonts.ready')
            page.pdf(path=target,prefer_css_page_size=True,print_background=True,page_ranges='1')
            with fitz.open(target) as pdf:
                if len(pdf)!=1 or bool(pdf[0].get_images()) != bool(embedded):raise ValueError(f'Unexpected image conversion in {source.name}')


def build_figures(files, *, print_ready=False):
    assets=[]
    for file in files:
        refined=file in PRINT_REFINEMENTS
        svg=(REPORT_ART if refined else (FIGURE_SOURCE if print_ready else SOURCE/'figures'))/f'{file}.svg'
        root=ET.parse(svg).getroot()
        embedded=[node for node in root.iter() if node.tag.rsplit('}',1)[-1]=='image']
        if any(node.tag.rsplit('}',1)[-1]=='foreignObject' for node in root.iter()) or len(embedded)>1:
            raise ValueError(f'Unsupported SVG content in {svg.name}')
        if print_ready and (file in VECTOR_FIGURES) == bool(embedded):
            raise ValueError(f'Unexpected raster/vector source for {svg.name}')
        if embedded:
            href=embedded[0].get('href') or embedded[0].get('{http://www.w3.org/1999/xlink}href','')
            if not href.startswith('data:image/png;base64,'):
                raise ValueError(f'Figure image must be embedded PNG data: {svg.name}')
        folder=WORK/('print-figures' if print_ready else 'figures')
        folder.mkdir(parents=True,exist_ok=True)
        out=folder/f'{file}.pdf'
        stamp=out.with_suffix('.svg-source-v4' if print_ready else '.vector-v3')
        if not out.exists() or out.stat().st_mtime<svg.stat().st_mtime or not stamp.exists():
            assets.append((svg,out,stamp))
    vector_pdfs([(svg,out) for svg,out,_ in assets])
    for _,_,stamp in assets:stamp.touch()


def figure_pdf(file, *, print_ready=False):
    build_figures([file],print_ready=print_ready)
    return WORK/('print-figures' if print_ready else 'figures')/f'{file}.pdf'


def cover_source(key, side, mode):
    if mode == 'local':
        path=ROOT/'封面封底'/f'{LAB_REPORT_NAMES[int(key)-1]}-封{"面" if side=="front" else "底"}.png'
    else:
        path=SOURCE/'covers'/f'{key}-{side}.jpg'
    if not path.is_file():
        raise FileNotFoundError(f'Required {mode} {side} cover not found: {path}')
    return path


def cover_files(key, mode, job):
    # Personal roster artwork is local-only; public builds retain the sanitized cards.
    for side in ('front', 'back'):
        source=cover_source(key,side,mode)
        shutil.copyfile(source,job/f'{side}{source.suffix}')
    background=ROOT/'封面封底'/'背景.png'
    if not background.is_file():
        raise FileNotFoundError(background)
    shutil.copyfile(background,job/'background.png')


def figure_width(block, *, available=COLUMN, native=False):
    scale=block.get('scale',1)
    if native and block.get('_chapter_index')==3:
        # Word's PDF export downsamples inline raster images by display width;
        # retain enough pixels while still making the charts modestly smaller.
        scale=max(scale,.94)
    return min(available, FIGURE_MAX_HEIGHT*block['width']/block['height'])*scale


def table_widths(rows, *, wide=False, compact=False, available=None):
    # Width follows label density; give longer Chinese headers room without squeezing
    # the middle columns of wide numeric tables to a single digit per line.
    visual=lambda s: sum(1 if ord(c)>255 else .50 for c in s)
    width=[]
    for i,col in enumerate(zip(*rows)):
        m=max([visual(col[0])]+[visual(t) for t in col[1:]])
        width.append(max(5,min(m,30)))
    available = available if available is not None else (FULL if wide else COLUMN)
    pad = 1.0 if compact else (11 if wide else min(5.5, max(2.0, (available-120)/(2*max(1,len(width)-1)))))
    return [(available-2*pad*(len(width)-1))*w/sum(width) for w in width]


def split_caption(text):
    title, _, note = text.partition('。')
    return title.strip(), note.strip()


def table_tex(b):
    rows=b['rows']; cap=b['caption']
    m=re.match(r'(表[A-Z\d]+\.\d+)\s*(.*)',cap)
    title, note = (m[1], m[2]) if m else ('',cap)
    # The number/title travel with the table; interpretation follows the rows.
    header, tail = split_caption(note)
    if b.get('continuation'):
        header += '（续）'
        tail = ''
    compact=b.get('compact_table',False)
    roomy=b.get('wide_readable',False)
    title_cmd='WideTableTitle' if roomy else 'CompactTableTitle' if compact else 'TableTitle'
    note_cmd='WideTableNote' if roomy else 'CompactTableNote' if compact else 'TableNote'
    size,leading=('8.5bp','11.2bp') if roomy else ('7.4bp','9.3bp') if compact else ('9.5bp','13.5bp')
    pad='1bp' if roomy else '0.8bp' if compact else ('5.5bp' if b.get('wide') else '2bp')
    widths=table_widths(rows,wide=b.get('wide',False),compact=compact)
    centered=b.get('center_table',False)
    align=r'>{\centering\arraybackslash}' if centered else r'>{\raggedright\arraybackslash}'
    table_align=r'\centering' if centered else ''
    lines=[r'\vskip4bp' if compact else r'\vskip7bp',
           '\\'+title_cmd+'{'+tex(title)+'}{'+tex(header)+'}',
           r'\begingroup\fontsize{'+size+'}{'+leading+r'}\selectfont\setlength{\tabcolsep}{'+pad+r'}\renewcommand{\arraystretch}{'+('1.13' if roomy else '1.08' if compact else '1.18')+'}',
           table_align+r'\begin{tabular}{@{}'+''.join(align+r'p{%.3fbp}'%w for w in widths)+r'@{}}\toprule',
           r'\rowcolor{tabfill} '+' & '.join(r'{\heiti '+tex(s)+'}' for s in rows[0])+r' \\\midrule']
    lines.extend(' & '.join(tex(s) for s in row)+r' \\' for row in rows[1:])
    lines.append(r'\bottomrule\end{tabular}\par\endgroup')
    if tail: lines.append('\\'+note_cmd+'{'+tex(tail)+'}')
    return '\n'.join(lines)+(r'\vskip7bp' if roomy else r'\vskip5bp' if compact else r'\vskip10bp')



def units(report):
    """Normalize source headings to chapter.section order without altering exhibit IDs."""
    res = []
    first_report = report.get('title') == '商务数据采集实验报告'
    main_chapters=sum(1 for item in report['body'] if item['kind']=='chapter' and item['text'].startswith('第'))
    backmatter = False
    chapter = section = 0
    for source in report['body']:
        b = dict(source)
        if b.get('id') in PRINT_REFINEMENTS:
            art=ET.parse(REPORT_ART/f'{b["id"]}.svg').getroot()
            b.update(width=int(art.get('width')),height=int(art.get('height')))
        kind = b['kind']
        if kind == 'chapter':
            section = 0
            backmatter = b['text'].startswith(('附录', '参考文献'))
            label = re.match(r'^(第\S+?章|附录[A-Z])\s+(.+)$', b['text'])
            b['number'], b['title'] = label.groups() if label else (b['text'], '')
            if b['number'].startswith('第'):
                chapter += 1
            if backmatter:
                # Appendix and references each begin on a fresh page in both
                # the print edition and the editable Word companion.
                b['page_start'] = True
        elif kind in HEADINGS:
            section += 1
            b['number'] = f'{chapter}.{section}'
            b['title'] = re.sub(r'^\d+\.\d+\s+', '', b['text'])
        if kind == 'table':
            b['wide']=len(b['rows'][0])>=5
        if first_report:
            if kind == 'chapter' and not backmatter:
                b['compact_heading']=True
            # Chapter 4 contains a continuous run of compact comparison tables.
            # Keep its headings, explanatory prose, and charts in the same
            # single-column flow so captions are not stranded on sparse pages.
            if not backmatter and chapter == 4:
                b['wide']=True
                b['single_column']=True
                if kind == 'figure':
                    b['scale']=.92
            if kind == 'table':
                b['compact_table']=not backmatter
                b['native_grid']=True
                b['center_table']=True
                # Ordinary tables stay within one text column; only genuinely
                # wide tables span the page. Back matter remains one-column.
                b['wide']=backmatter or b.get('wide',False)
                b['single_column']=bool(b['wide'])
            elif kind == 'figure':
                # Third-chapter charts remain single-column figures in the
                # two-column body; only chapter 4 and back matter span a page.
                b['wide']=backmatter or (not backmatter and chapter==4)
                if b['wide']:
                    b['single_column']=True
                else:
                    b.pop('single_column',None)
            elif backmatter:
                b['wide']=True
                b['single_column']=True
            if chapter == 3:
                # Reduce Chapter 3 exhibits to keep the final comparison chart
                # with the surrounding analysis on a dense two-page spread.
                b['_chapter_index']=chapter
                if kind == 'figure':
                    b['scale']=.82
        if not first_report:
            if kind == 'table':
                # Keep ordinary data tables inside a text column; only genuinely
                # wide grids use the full page width. Smaller type keeps headers
                # and numeric fields legible without forcing needless wrapping.
                b['compact_table']=True
                b['center_table']=True
                b['native_grid']=True
                # Compact five-column comparison grids still fit within one
                # reading column; reserve full-width pages for genuinely wide tables.
                b['wide']=len(b['rows'][0]) >= 6
                if b['wide']:
                    b['single_column']=True
            elif kind == 'figure':
                # Figures stay in the two-column reading flow; wide source art
                # is scaled to one column rather than consuming a sparse page.
                b['wide']=False
                b.pop('single_column',None)
                b['scale']=min(b.get('scale',1),.90)
            b['_chapter_index']=chapter
            if kind == 'table' and b.get('wide'):
                b['wide_readable']=True
            if not backmatter and chapter==main_chapters:
                # Keep the data-heavy closing chapter in one continuous page-width
                # column, so its compact tables and short explanations share pages.
                b['wide']=True
                b['single_column']=True
            if backmatter:
                # Appendix and references are one-column sections, each starting
                # on a fresh page in both PDF and Word.
                b['wide']=True
                b['single_column']=True
                if kind == 'chapter':
                    b['page_start']=True
        if not first_report and kind == 'table' and b.get('wide'):
            b['wide_readable']=True
        if kind == 'table' and first_report and chapter == 4 and not backmatter and len(b['rows']) > 15:
            # Long chapter-4 data tables continue in compact, header-repeating
            # segments so a short page remainder is not left unused.
            step=8
            for i in range(1,len(b['rows']),step):
                piece={**b,'rows':[b['rows'][0],*b['rows'][i:i+step]],'continuation':i>1}
                # Begin the U.S.-airport comparison on a clean continuation
                # page after the Chinese-airport ranking table; Word and PDF
                # then share the same native table break.
                if b.get('caption','').startswith('表4.15') and i>1:
                    piece['page_start']=True
                res.append(piece)
        elif kind == 'table' and len(b['rows']) > 25:
            step=20 if b['wide'] else 8
            for i in range(1, len(b['rows']), step):
                res.append({**b, 'rows': [b['rows'][0], *b['rows'][i:i+step]], 'continuation': i > 1})
        else:
            res.append(b)
    if not first_report:
        for i, b in enumerate(res[:-1]):
            if b['kind'] in {'heading', 'section'} and res[i+1].get('wide'):
                b['wide']=True
                b['single_column']=res[i+1].get('single_column', False)
    for i, b in enumerate(res):
        b['anchor'] = f'u{i}'
    return res


def heading_label(b):
    return ' '.join(filter(None, (b['number'], b['title'])))


def unit_tex(b, navigation=False):
    kind = b['kind']
    text = tex(b.get('text',''))
    if kind in HEADINGS:
        cmd = 'Chapter' if kind == 'chapter' else 'Section'
        a = b['anchor']
        nav = (rf'\hypertarget{{{a}}}{{}}\pdfbookmark[{int(kind != "chapter")}]'
               rf'{{{tex(heading_label(b))}}}{{nav-{a}}}') if navigation else ''
        if kind == 'chapter' and b.get('compact_heading'):
            cmd = 'CompactChapter'
        return nav + rf'\{cmd}{{{tex(b["number"])}}}{{{tex(b["title"])}}}'
    if kind == 'paragraph': return rf'\Body{{{text}}}'
    if kind == 'reference': return rf'\Reference{{{text}}}'
    if kind == 'table': return table_tex(b)
    if kind == 'figure':
        title, note = split_caption(b['caption'])
        w = figure_width(b, available=FULL if b.get('wide') else COLUMN)
        return (rf'\vskip6bp\centerline{{\href{{https://2711944586.github.io/swsjfx/course-reports.html\#{b["id"]}}}'
                rf'{{\includegraphics[width={w:.3f}bp]{{../print-figures/{b["id"]}.pdf}}}}}}'
                rf'\FigureCaption{{{tex(b["number"])}}}{{{tex(title)}}}{{{tex(note)}}}')
    raise ValueError(kind)


def box(b, navigation=False):
    return (rf'\WideUnit{{{unit_tex(b, navigation=navigation)}}}' if b.get('wide') else rf'\Unit{{{unit_tex(b, navigation=navigation)}}}')


def run_tex(job, name):
    logfile=job/f'{name}.log'
    result=subprocess.run(['xelatex','-interaction=nonstopmode','-halt-on-error','-file-line-error',f'{name}.tex'],cwd=job,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(result.stdout.decode('utf-8','replace')[-6500:])
    log=logfile.read_text(encoding='utf-8',errors='replace')
    issues=re.findall(r'Overfull \\hbox \((\d+(?:\.\d+)?)pt too wide\)',log)
    if any(float(x)>2 for x in issues) or 'Missing character:' in log:
        raise RuntimeError(f'{logfile}: inspect overflow (>2 pt) or missing characters')


def measure(blocks, job):
    lines=['\\input{layout}',r'\begin{document}\newdimen\BlockHeight']
    variants = list(blocks)
    for b in blocks:
        if b['kind'] == 'figure':
            # Limit reductions to 8% for dense/wide originals and 15% for other charts.
            b['compact'] = {**b, 'scale': .92 if b.get('wide') else .85}
            variants.append(b['compact'])
    for i, b in enumerate(variants):
        lines.append(rf'\setbox0={box(b)}\BlockHeight=\dimexpr\ht0+\dp0\relax\typeout{{CPHEIGHT:{i}:\the\BlockHeight}}')
    lines += [r'\null\end{document}']
    (job/'measure.tex').write_text('\n'.join(lines), encoding='utf-8')
    run_tex(job, 'measure')
    matches = re.findall(r'CPHEIGHT:(\d+):([\d.]+)pt', (job/'measure.log').read_text(encoding='utf-8', errors='replace'))
    assert len(matches) == len(variants)
    for idx, h in matches:
        variants[int(idx)]['h'] = float(h)*72/72.27


def layout(blocks, *, flow_chapters=False):
    """Flow prose and figures in two columns; let genuinely wide tables span a page."""
    if flow_chapters:
        return flow_layout(blocks)
    starts=[i for i,b in enumerate(blocks) if b['kind']=='chapter']
    if not starts or starts[0]!=0: raise ValueError('Body must start with a chapter')
    pages=[]
    for start,end in zip(starts,[*starts[1:],len(blocks)]):
        chapter=blocks[start:end]; columns=[]; current=[]; used=0.0; i=0
        def close_columns():
            nonlocal columns
            if current: columns.append(list(current));current.clear()
            for j in range(0,len(columns),2):
                pages.append({'columns':[columns[j],columns[j+1] if j+1<len(columns) else []]})
            columns=[]
        while i<len(chapter):
            b=chapter[i]
            if b.get('wide'):
                close_columns(); used=0.0
                group=[]; group_height=0.0
                while i<len(chapter) and chapter[i].get('wide'):
                    nxt=chapter[i]
                    if group and group_height+nxt['h']>BODY_HEIGHT:
                        pages.append({'wide':group,'single_column':all(x.get('single_column') for x in group)});group=[];group_height=0.0
                    if nxt['h']>BODY_HEIGHT:
                        raise RuntimeError(f"A wide table block exceeds page height: {nxt.get('caption')}")
                    group.append(nxt);group_height+=nxt['h'];i+=1
                if group: pages.append({'wide':group,'single_column':all(x.get('single_column') for x in group)})
                continue
            if current and used+b['h']>BODY_HEIGHT:
                if current[-1]['kind'] in HEADINGS and len(current)>1:
                    heading=current.pop();used-=heading['h'];i-=1
                columns.append(list(current));current=[];used=0.0
                continue
            if b['h']>BODY_HEIGHT: raise RuntimeError(f"A single column block exceeds page height: {b.get('id',b.get('text',''))}")
            current.append(b);used+=b['h'];i+=1
        close_columns()
    return pages


def flow_layout(blocks):
    """Start every major chapter on a fresh page and pack only within chapters."""
    pages=[]; columns=[]; current=[]; used=0.0; i=0

    def close_column():
        nonlocal current,used,columns
        if current:
            columns.append(list(current));current=[];used=0.0
        if len(columns)==2:
            pages.append({'columns':[columns[0],columns[1]]})
            columns=[]

    def close_page():
        nonlocal current,used,columns
        if current:
            columns.append(list(current));current=[];used=0.0
        if columns:
            pages.append({'columns':[columns[0],columns[1] if len(columns)>1 else []]})
            columns=[]

    while i<len(blocks):
        b=blocks[i]
        if b.get('wide'):
            close_page()
            group=[];group_height=0.0
            while i<len(blocks) and blocks[i].get('wide'):
                nxt=blocks[i]
                if group and nxt.get('page_start'):
                    break
                if group and group_height+nxt['h']>BODY_HEIGHT:
                    # Keep an attached heading with the next table after the
                    # current page fills; reprocess it instead of dropping it.
                    if group[-1]['kind'] in HEADINGS:
                        heading=group.pop();group_height-=heading['h'];i-=1
                    if group:
                        pages.append({'wide':group,'single_column':all(x.get('single_column') for x in group)})
                    group=[];group_height=0.0
                    continue
                if nxt['h']>BODY_HEIGHT:
                    raise RuntimeError(f"A wide table block exceeds page height: {nxt.get('caption',nxt.get('text',''))}")
                group.append(nxt);group_height+=nxt['h'];i+=1
            if group:pages.append({'wide':group,'single_column':all(x.get('single_column') for x in group)})
            continue
        if b['kind']=='chapter':
            close_page()
            # The marker also prevents the later density rebalancers from
            # pulling this chapter back onto the preceding chapter's page.
            b['page_start']=True
            current.append(b);used=b['h'];i+=1
            continue
        if current and used+b['h']>BODY_HEIGHT:
            if current[-1]['kind'] in HEADINGS and len(current)>1:
                heading=current.pop();used-=heading['h'];i-=1
            close_column()
            continue
        if b['h']>BODY_HEIGHT:
            raise RuntimeError(f"A single column block exceeds page height: {b.get('id',b.get('text',''))}")
        current.append(b);used+=b['h'];i+=1
    close_page()
    # If the final two-column page has only one short column, rebalance a
    # suffix from the preceding right column. This keeps the last exhibit
    # from being stranded on a mostly blank page while preserving reading order.
    normal_pages=(pages[-2:] if len(pages)>=2 and all('wide' not in page for page in pages[-2:]) else [])
    if (len(normal_pages)==2
            and len(normal_pages[-2].get('columns',[]))==2
            and len(normal_pages[-1].get('columns',[]))==2
            and not normal_pages[-1]['columns'][1]
            and {b.get('_chapter_index') for col in normal_pages[-2]['columns'] for b in col}
                == {b.get('_chapter_index') for col in normal_pages[-1]['columns'] for b in col}):
        previous,last=normal_pages
        left,right=previous['columns']
        tail=last['columns'][0]
        best=None
        for count in range(1,len(right)):
            moved=right[-count:]+tail
            heights=[sum(b['h'] for b in col) for col in (left,right[:-count])]
            if heights[0]<BODY_HEIGHT*.25 or heights[1]<BODY_HEIGHT*.25:
                continue
            for split in range(1,len(moved)):
                h1=sum(b['h'] for b in moved[:split]);h2=sum(b['h'] for b in moved[split:])
                if max(h1,h2)>BODY_HEIGHT or min(h1,h2)<BODY_HEIGHT*.24:
                    continue
                score=min(h1,h2)
                if best is None or score>best[0]:best=(score,count,split,moved)
        if best:
            _,count,split,moved=best
            previous['columns'][1]=right[:-count]
            last['columns']=[moved[:split],moved[split:]]
    # Rebalance each normal page after a chapter transition or a tall chart
    # has forced a greedy split. Keep every heading attached to its next block.
    for page in pages:
        columns=page.get('columns',[])
        if 'wide' in page or len(columns)!=2 or not columns[0] or not columns[1]:
            continue
        sequence=[*columns[0],*columns[1]]
        heights=[b['h'] for b in sequence]
        total=sum(heights)
        best=None
        for split in range(1,len(sequence)):
            if sequence[split-1]['kind'] in HEADINGS:
                continue
            left=sum(heights[:split]);right=total-left
            if max(left,right)>BODY_HEIGHT:
                continue
            score=min(left,right)
            if best is None or score>best[0]:best=(score,split)
        if best:
            split=best[1]
            page['columns']=[sequence[:split],sequence[split:]]
    # Rebalance adjacent pages at block boundaries. This moves a small number
    # of blocks across page/column boundaries instead of leaving a short final
    # column or reserving a large blank area before a table continuation.
    page_index=0
    while page_index<len(pages)-1:
        first,second=pages[page_index:page_index+2]
        if 'wide' in first and 'wide' in second:
            if (first.get('single_column') and second.get('single_column')
                    and not second['wide'][0].get('page_start')
                    and not any(b.get('page_start') for b in first['wide']+second['wide'])):
                sequence=[*first['wide'],*second['wide']]
                n=len(sequence);total=sum(b['h'] for b in sequence)
                candidates=[]
                for split in range(1,n):
                    if sequence[split-1]['kind'] in HEADINGS or sequence[split].get('page_start'):
                        continue
                    left=sum(b['h'] for b in sequence[:split]);right=total-left
                    if max(left,right)>BODY_HEIGHT or min(left,right)<BODY_HEIGHT*.25:
                        continue
                    score=(min(left,right),-((left-total/2)**2+(right-total/2)**2))
                    candidates.append((score,split))
                if candidates:
                    _,split=max(candidates)
                    first['wide']=sequence[:split];second['wide']=sequence[split:]
            page_index+=1
            continue
        if 'wide' in first or 'wide' in second:
            page_index+=1
            continue
        first_columns=first.get('columns',[[],[]]);second_columns=second.get('columns',[[],[]])
        if len(first_columns)!=2 or len(second_columns)!=2:
            page_index+=1
            continue
        sequence=[b for column in (*first_columns,*second_columns) for b in column]
        heights=[b['h'] for b in sequence];total=sum(heights)
        if BODY_HEIGHT*1.2<=total<=BODY_HEIGHT*2:
            best=None
            for split in range(1,len(sequence)):
                if sequence[split-1]['kind'] in HEADINGS:
                    continue
                left=sum(heights[:split]);right=total-left
                if max(left,right)>BODY_HEIGHT:
                    continue
                score=min(left,right)
                if best is None or score>best[0]:best=(score,split)
            if best:
                split=best[1]
                pages[page_index]={'columns':[sequence[:split],sequence[split:]]}
                del pages[page_index+1]
                continue
        # Only rebalance inside one chapter; never pull an appendix or a new
        # chapter across its intentional page boundary. Empty trailing columns
        # are allowed here so a lone figure can share the spread with preceding
        # material rather than leave an otherwise blank half-page.
        if any(b.get('page_start') for b in sequence):
            page_index+=1
            continue
        # Distribute the sequence over four similarly filled columns. Each
        # heading remains attached to what it introduces; tables and figures
        # remain indivisible native blocks.
        avg=total/4;best=None
        allowed=[cut for cut in range(1,len(sequence))
                 if sequence[cut-1]['kind'] not in HEADINGS]
        for cuts in combinations(allowed,3):
            bounds=(0,*cuts,len(sequence))
            groups=[sequence[a:b] for a,b in zip(bounds,bounds[1:])]
            hs=[sum(b['h'] for b in group) for group in groups]
            if max(hs)>BODY_HEIGHT or min(hs)<BODY_HEIGHT*.25:
                continue
            score=(min(hs),-sum((h-avg)**2 for h in hs))
            if best is None or score>best[0]:best=(score,cuts,groups)
        if best:
            groups=best[2]
            current=[sum(b['h'] for b in col) for col in
                     (first_columns[0],first_columns[1],second_columns[0],second_columns[1])]
            old_spread=max(current)-min(current)
            new_heights=[sum(b['h'] for b in col) for col in groups]
            if max(new_heights)-min(new_heights)<old_spread:
                pages[page_index]={'columns':groups[:2]}
                pages[page_index+1]={'columns':groups[2:]}
        page_index+=1
    # Repack short multi-page runs from one chapter into balanced columns.
    # First try fewer pages; if indivisible exhibits prevent that, retain the
    # original page count but distribute the material evenly across its columns.
    run=[]
    runs=[]
    for page_index,page in enumerate(pages):
        blocks=[b for column in page.get('columns',[]) for b in column] if 'wide' not in page else []
        chapter_ids={b.get('_chapter_index') for b in blocks}
        eligible=(blocks and len(chapter_ids)==1
                  and not any(b.get('page_start') for b in blocks))
        chapter_id=next(iter(chapter_ids)) if eligible else None
        if eligible and (not run or page_index==run[-1][0]+1 and chapter_id==run[-1][1]):
            run.append((page_index,chapter_id))
        else:
            if run:runs.append([item[0] for item in run])
            run=[]
            if eligible:run.append((page_index,chapter_id))
    if run:runs.append([item[0] for item in run])
    for page_ids in reversed(runs):
        if len(page_ids)<2 or len(page_ids)>3 or any('wide' in pages[i] for i in page_ids):
            continue
        sequence=[b for i in page_ids for column in pages[i]['columns'] for b in column]
        total=sum(b['h'] for b in sequence)
        reduced_pages=1 if total<=BODY_HEIGHT*2 else 2 if total<=BODY_HEIGHT*4 else 0
        targets=[]
        if reduced_pages and reduced_pages<len(page_ids):targets.append(reduced_pages*2)
        targets.append(len(page_ids)*2)
        allowed=[cut for cut in range(1,len(sequence))
                 if sequence[cut-1]['kind'] not in HEADINGS
                 and not sequence[cut].get('page_start')]
        best=None
        for target_columns in targets:
            for cuts in combinations(allowed,target_columns-1):
                bounds=(0,*cuts,len(sequence))
                groups=[sequence[a:z] for a,z in zip(bounds,bounds[1:])]
                heights=[sum(b['h'] for b in group) for group in groups]
                minimum=BODY_HEIGHT*(.30 if target_columns< len(page_ids)*2 else .20)
                if max(heights)>BODY_HEIGHT or min(heights)<minimum:
                    continue
                score=(min(heights),-sum((height-total/target_columns)**2 for height in heights))
                if best is None or score>best[0]:best=(score,groups)
            if best:break
        if best:
            groups=best[1]
            rebuilt=[{'columns':groups[i:i+2]} for i in range(0,len(groups),2)]
            pages[page_ids[0]:page_ids[-1]+1]=rebuilt
    return pages


def write_job(job, report, pages):
    title = tex(report['title'])
    lines = [r'\input{layout}', r'\hypersetup{pdftitle={'+title+'}}',
             r'\begin{document}', r'\Card{front'+Path(job/'front.png' if (job/'front.png').exists() else job/'front.jpg').suffix+r'}']
    lines.append(r'\AddToShipoutPictureBG{\AtPageLowerLeft{\includegraphics[width=\paperwidth,height=\paperheight]{background.png}}}')
    lines.append(r'\Footer{2}\hypertarget{abstract}{}\pdfbookmark[0]{摘要}{abstract-nav}\FrontHeading{'+title+r'}{摘\enspace 要}')
    for p in report['abstract'][:-1]:
        lines.append(r'\AbstractParagraph{'+tex(p)+'}')
    lines.extend([r'\Keywords{'+tex(report['abstract'][-1])+r'}\newpage',
                  r'\Footer{3}\pdfbookmark[0]{目录}{toc-nav}\FrontHeading{'+title+r'}{目\enspace 录}',
                  r'\ContentsChapter{abstract}{摘要}{}{2}'])
    for i, page in enumerate(pages, 4):
        page_blocks=(page.get('wide',[]) if 'wide' in page else [b for column in page.get('columns',[]) for b in column]) if report.get('title')=='商务数据采集实验报告' else [b for column in page.get('columns',[]) for b in column]
        for b in page_blocks:
            if b['kind'] in HEADINGS:
                cmd = 'ContentsChapter' if b['kind'] == 'chapter' else 'ContentsSection'
                lines.append(rf'\{cmd}{{{b["anchor"]}}}{{{tex(b["number"])}}}{{{tex(b["title"])}}}{{{i}}}')
    lines.append(r'\newpage')
    for i, page in enumerate(pages, 4):
        lines.append(rf'\Header{{{title}}}\Footer{{{i}}}')
        if 'wide' in page:
            lines.append(r'\noindent\vbox{\hsize=\textwidth\linewidth=\textwidth\offinterlineskip')
            lines.extend(box(b, navigation=True) for b in page['wide'])
            lines.append(r'}\par\newpage')
        else:
            lines.append(r'\noindent\hbox to \textwidth{')
            for j,column in enumerate(page['columns']):
                # Match the first report's top-aligned column composition. A
                # bottom-aligned \vbox makes short columns float downward and
                # creates artificial whitespace above them.
                column_box=r'\vtop'
                lines.append(column_box+r'{\hsize=\CourseColumnWidth\linewidth=\CourseColumnWidth\offinterlineskip')
                # The zero-height first box makes \vtop align the actual
                # column edges even when the first items have different heights.
                lines.append(r'\null\nointerlineskip')
                lines.extend(box(b, navigation=True) for b in column)
                lines.append('}')
                if j==0: lines.append(r'\hskip\columnsep plus 1fil minus 8pt')
            lines.append(r'}\par\newpage')
    lines.append(r'\ClearShipoutPictureBG')
    lines.extend([r'\Card{back'+Path(job/'back.png' if (job/'back.png').exists() else job/'back.jpg').suffix+r'}',r'\end{document}'])
    (job/'report.tex').write_text('\n'.join(lines)+'\n', encoding='utf-8')



def build_one(key,mode,write_word):
    report=json.loads((SOURCE/f'{key}.json').read_text(encoding='utf-8'))
    blocks=units(report)
    job=WORK/f'{mode}-{key}';job.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(SOURCE/'course-layout.tex',job/'layout.tex');cover_files(key,mode,job)
    measure(blocks,job); pages=layout(blocks,flow_chapters=True);write_job(job,report,pages)
    for _ in range(2): run_tex(job,'report')
    pdf=job/'report.pdf'
    with fitz.open(pdf) as f:
        if len(f)!=len(pages)+4 or 'XeTeX' not in f.metadata.get('producer','') and 'dvipdfmx' not in f.metadata.get('producer',''):
            raise RuntimeError((pdf,len(f),len(pages),f.metadata))
    output=REPORTS/LAB_REPORT_NAMES[int(key)-1] if mode=='local' else WORK/'public'/key
    output.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(pdf,output.with_suffix('.pdf'))
    if write_word:
        report['key']=key;report['cover_mode']=mode
        companion=output.with_suffix('.docx')
        staged=companion.with_suffix('.tmp.docx')
        word(staged,report,pages)
        staged.replace(companion)
    print(f'{mode} {key}: {len(pages)+4} pages',flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--report',nargs='+',choices=['01','02','03','04'],default=['01','02','03','04'])
    p.add_argument('--public',action='store_true');p.add_argument('--pdf-only',action='store_true');a=p.parse_args()
    (WORK/'figures').mkdir(parents=True,exist_ok=True)
    files=[f.stem for f in FIGURE_SOURCE.glob('*.svg') if f.stem[:2] in a.report]
    build_figures(files,print_ready=True)
    for key in a.report: build_one(key,'public' if a.public else 'local',not a.pdf_only)


if __name__=='__main__': main()





