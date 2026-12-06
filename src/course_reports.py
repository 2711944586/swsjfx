"""Compile four course reports from canonical text and SVG art.

PDF figures remain vector; the Word companion contains editable text and tables,
with independent chart images rather than page screenshots.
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
WORK = BUILD/'course-reports'
REPORT_ART = SOURCE.parent/'final-study'/'refined'
# Use the frequency-checked chart for print; leave website assets untouched.
PRINT_REFINEMENTS = {'04-01'}
FULL = 491.28
BODY_HEIGHT = 704.0
WIDTH, HEIGHT = 595.28, 841.89
HEADINGS = {'chapter', 'heading', 'section'}
LATEX = {'\\':r'\textbackslash{}', '&':r'\&','%':r'\%','$':r'\$', '#':r'\#', '_':r'\_', '{':r'\{', '}':r'\}', '~':r'\textasciitilde{}', '^':r'\textasciicircum{}', '\n': ' '}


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
            if any(e.tag.rsplit('}',1)[-1] in {'image','foreignObject'} for e in root.iter()):
                raise ValueError(f'Nonvector content in {source.name}')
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
                if len(pdf)!=1 or pdf[0].get_images():raise ValueError(f'Rasterized chart {source.name}')


def build_figures(files):
    assets=[]
    for file in files:
        refined=file in PRINT_REFINEMENTS
        svg=(REPORT_ART if refined else SOURCE/'figures')/f'{file}.svg'
        root=ET.parse(svg).getroot()
        if any(node.tag.rsplit('}',1)[-1] in {'image','foreignObject'} for node in root.iter()):
            raise ValueError(f'Nonvector content in {svg.name}')
        out=WORK/'figures'/f'{file}.pdf'
        stamp=out.with_suffix('.vector-v3')
        if not out.exists() or out.stat().st_mtime<svg.stat().st_mtime or not stamp.exists():
            assets.append((svg,out,stamp))
    vector_pdfs([(svg,out) for svg,out,_ in assets])
    for _,_,stamp in assets:stamp.touch()


def figure_pdf(file):
    build_figures([file])
    return WORK/'figures'/f'{file}.pdf'


def cover_files(key, mode, job):
    # The same public-safe cover is used by local deliverables and Pages.
    for side in ('front', 'back'):
        shutil.copyfile(SOURCE/'covers'/f'{key}-{side}.jpg',job/f'{side}.jpg')


def table_widths(rows):
    # Width follows label density; give longer Chinese headers room without squeezing
    # the middle columns of wide numeric tables to a single digit per line.
    visual=lambda s: sum(1 if ord(c)>255 else .50 for c in s)
    width=[]
    for i,col in enumerate(zip(*rows)):
        m=max([visual(col[0])]+[visual(t) for t in col[1:]])
        width.append(max(5,min(m,30))**.64)
    return [(FULL-11*(len(width)-1))*w/sum(width) for w in width]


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
    lines=[r'\vskip7bp',r'\TableTitle{'+tex(title)+'}{'+tex(header)+'}',
        r'\begingroup\fontsize{9.5bp}{13.5bp}\selectfont\setlength{\tabcolsep}{5.5bp}\renewcommand{\arraystretch}{1.18}',
        r'\begin{tabular}{@{}'+''.join(r'>{\raggedright\arraybackslash}p{%.3fbp}'%w for w in table_widths(rows))+r'@{}}\toprule',
        r'\rowcolor{tabfill} '+' & '.join(r'{\heiti '+tex(s)+'}' for s in rows[0])+r' \\\midrule']
    lines.extend(' & '.join(tex(s) for s in row)+r' \\' for row in rows[1:]);lines+= [r'\bottomrule\end{tabular}\par\endgroup']
    if tail: lines.append(r'\TableNote{'+tex(tail)+'}')
    return '\n'.join(lines)+r'\vskip10bp'


def units(report):
    """Normalize source headings to chapter.section order without altering exhibit IDs."""
    res = []
    chapter = section = 0
    for source in report['body']:
        b = dict(source)
        if b.get('id') in PRINT_REFINEMENTS:
            art=ET.parse(REPORT_ART/f'{b["id"]}.svg').getroot()
            b.update(width=int(art.get('width')),height=int(art.get('height')))
        kind = b['kind']
        if kind == 'chapter':
            section = 0
            label = re.match(r'^(第\S+?章|附录[A-Z])\s+(.+)$', b['text'])
            b['number'], b['title'] = label.groups() if label else (b['text'], '')
            if b['number'].startswith('第'):
                chapter += 1
        elif kind in HEADINGS:
            section += 1
            b['number'] = f'{chapter}.{section}'
            b['title'] = re.sub(r'^\d+\.\d+\s+', '', b['text'])
        if kind == 'table' and len(b['rows']) > 25:
            for i in range(1, len(b['rows']), 18):
                res.append({**b, 'rows': [b['rows'][0], *b['rows'][i:i+18]], 'continuation': i > 1})
        else:
            res.append(b)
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
        return nav + rf'\{cmd}{{{tex(b["number"])}}}{{{tex(b["title"])}}}'
    if kind == 'paragraph': return rf'\Body{{{text}}}'
    if kind == 'reference': return rf'\Reference{{{text}}}'
    if kind == 'table': return table_tex(b)
    if kind == 'figure':
        title, note = split_caption(b['caption'])
        w = min(FULL, 430 * b['width'] / b['height']) * b.get('scale', 1)
        return (rf'\vskip6bp\centerline{{\href{{https://2711944586.github.io/swsjfx/course-reports.html\#{b["id"]}}}'
                rf'{{\includegraphics[width={w:.3f}bp]{{../figures/{b["id"]}.pdf}}}}}}'
                rf'\FigureCaption{{{tex(b["number"])}}}{{{tex(title)}}}{{{tex(note)}}}')
    raise ValueError(kind)


def box(b, navigation=False):
    return rf'\Unit{{{unit_tex(b, navigation=navigation)}}}'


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


def layout(blocks):
    """Fit measured single-column units within each mandatory chapter start.

    Never strand a heading; keep each graphic with its caption. Try the
    compact figure variant only when it permits an otherwise impossible break.
    """
    def paginate(chapter):
        n = len(chapter)
        best = {n: (0, n, ())}
        for i in range(n-1, -1, -1):
            height = floor = 0
            charts = []
            options = []
            for j in range(i+1, n+1):
                b = chapter[j-1]
                height += b['h']
                compact = b.get('compact')
                floor += (compact or b)['h']
                if floor > BODY_HEIGHT:
                    break
                if compact:
                    charts.append((j-1, b['h']-compact['h'], 1-compact['scale']))
                if j not in best or b['kind'] in HEADINGS:
                    continue
                if height <= BODY_HEIGHT:
                    fits = [(0, height, ())]
                else:
                    fits = []
                    for count in range(1, len(charts)+1):
                        for chosen in combinations(charts, count):
                            h = height - sum(savings for _, savings, _ in chosen)
                            if h <= BODY_HEIGHT:
                                fits.append((sum(loss for _, _, loss in chosen), h,
                                             tuple(k for k, _, _ in chosen)))
                for loss, h, chosen in fits:
                    short = (BODY_HEIGHT-h)/BODY_HEIGHT
                    cost = 4 + short**2 * (1.45 if j == n else 1.8) + loss*1.6
                    options.append((cost+best[j][0], j, chosen))
            if options:
                best[i] = min(options)
        if 0 not in best:
            raise RuntimeError(f'Cannot fit chapter units starting with {chapter[0]}')
        pages = []
        i = 0
        while i < n:
            _, j, chosen = best[i]
            pages.append([b['compact'] if k in chosen else b for k, b in enumerate(chapter[i:j], i)])
            i = j
        return pages

    starts = [i for i, b in enumerate(blocks) if b['kind'] == 'chapter']
    if not starts or starts[0] != 0:
        raise ValueError('Body must start with a chapter')
    return [page for start, end in zip(starts, [*starts[1:], len(blocks)])
            for page in paginate(blocks[start:end])]


def write_job(job, report, pages):
    title = tex(report['title'])
    lines = [r'\input{layout}', r'\hypersetup{pdftitle={'+title+'}}',
             r'\begin{document}', r'\Card{front.jpg}',
             r'\Footer{2}\hypertarget{abstract}{}\pdfbookmark[0]{摘要}{abstract-nav}\FrontHeading{'+title+r'}{摘\enspace 要}']
    for p in report['abstract'][:-1]:
        lines.append(r'\AbstractParagraph{'+tex(p)+'}')
    lines.extend([r'\Keywords{'+tex(report['abstract'][-1])+r'}\newpage',
                  r'\Footer{3}\pdfbookmark[0]{目录}{toc-nav}\FrontHeading{'+title+r'}{目\enspace 录}',
                  r'\ContentsChapter{abstract}{摘要}{}{2}'])
    for i, page in enumerate(pages, 4):
        for b in page:
            if b['kind'] in HEADINGS:
                cmd = 'ContentsChapter' if b['kind'] == 'chapter' else 'ContentsSection'
                lines.append(rf'\{cmd}{{{b["anchor"]}}}{{{tex(b["number"])}}}{{{tex(b["title"])}}}{{{i}}}')
    lines.append(r'\newpage')
    for i, page in enumerate(pages, 4):
        lines.append(rf'\Header{{{title}}}\Footer{{{i}}}\noindent\vbox{{\offinterlineskip')
        lines.extend(box(b, navigation=True) for b in page)
        lines.append(r'}\par\newpage')
    lines.extend([r'\Card{back.jpg}',r'\end{document}'])
    (job/'report.tex').write_text('\n'.join(lines)+'\n', encoding='utf-8')



def build_one(key,mode,write_word):
    report=json.loads((SOURCE/f'{key}.json').read_text(encoding='utf-8'))
    blocks=units(report)
    job=WORK/f'{mode}-{key}';job.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(SOURCE/'course-layout.tex',job/'layout.tex');cover_files(key,mode,job)
    measure(blocks,job); pages=layout(blocks);write_job(job,report,pages)
    for _ in range(2): run_tex(job,'report')
    pdf=job/'report.pdf'
    with fitz.open(pdf) as f:
        if len(f)!=len(pages)+4 or 'XeTeX' not in f.metadata.get('producer','') and 'dvipdfmx' not in f.metadata.get('producer',''):
            raise RuntimeError((pdf,len(f),len(pages),f.metadata))
    output=REPORTS/LAB_REPORT_NAMES[int(key)-1] if mode=='local' else WORK/'public'/key
    output.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(pdf,output.with_suffix('.pdf'))
    if write_word:
        report['key']=key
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
    files=[f.stem for f in (SOURCE/'figures').glob('*.svg') if f.stem[:2] in a.report]
    build_figures(files)
    for key in a.report: build_one(key,'public' if a.public else 'local',not a.pdf_only)


if __name__=='__main__': main()



