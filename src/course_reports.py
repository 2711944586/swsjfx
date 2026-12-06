"""Compile the four course reports from canonical text and SVG art with XeLaTeX.

The Word companion intentionally uses fixed-layout PNG pages exported from the same
TeX job; this is the only mode that promises the same line and page breaks in Word.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import cairosvg
from docx import Document
from docx.oxml import OxmlElement
from docx.shared import Emu, Pt
import fitz
from PIL import Image

from src.project_paths import ROOT, BUILD, LAB_REPORT_NAMES, REPORTS

SOURCE = ROOT/'docs/publication/course-reports'
WORK = BUILD/'course-reports'
FULL, COL, GAP = 491.28, 234.14, 23.0
BODY_HEIGHT = 704.0
WIDTH, HEIGHT = 595.28, 841.89
COLBREAK = {'heading','section'}
LATEX = {'\\':r'\textbackslash{}', '&':r'\&','%':r'\%','$':r'\$', '#':r'\#', '_':r'\_', '{':r'\{', '}':r'\}', '~':r'\textasciitilde{}', '^':r'\textasciicircum{}', '\n': ' '}


def tex(text):
    parts=re.split(r'(https?://[^\s，。；、\]）]+)',str(text))
    return ''.join(r'\url{'+p.rstrip('.,')+'}'+p[len(p.rstrip('.,')):] if i%2 else ''.join(LATEX.get(c,c) for c in p) for i,p in enumerate(parts))


def figure_pdf(file):
    svg=SOURCE/'figures'/f'{file}.svg'
    root=ET.parse(svg).getroot()
    if list(root.iter('{http://www.w3.org/2000/svg}image')):
        raise ValueError(f'Unexpected raster object in {svg.name}')
    out=WORK/'figures'/f'{file}.pdf'
    if not out.exists() or out.stat().st_mtime<svg.stat().st_mtime:
        cairosvg.svg2pdf(url=str(svg),write_to=str(out))


def cover_files(key, mode, job):
    local=ROOT/'封面封底'
    files=sorted(local.glob('*.png')) if local.exists() else []
    for i,side in enumerate(('front','back')):
        fname=f'{key}-{side}'
        if files and mode == 'local':
            if len(files)!=8: raise ValueError('Expected the four supplied front/back pairs')
            Image.open(files[(int(key)-1)*2+i]).convert('RGB').save(job/f'{side}.jpg',quality=96,subsampling=0,optimize=True)
        else:
            shutil.copyfile(SOURCE/'covers'/f'{fname}.jpg',job/f'{side}.jpg')


def table_widths(rows):
    # Width follows label density; give longer Chinese headers room without squeezing
    # the middle columns of wide numeric tables to a single digit per line.
    visual=lambda s: sum(1 if ord(c)>255 else .50 for c in s)
    width=[]
    for i,col in enumerate(zip(*rows)):
        m=max([visual(col[0])]+[visual(t) for t in col[1:]])
        width.append(max(5,min(m,30))**.64)
    return [(FULL-11*(len(width)-1))*w/sum(width) for w in width]


def table_tex(b):
    rows=b['rows']; cap=b['caption']
    m=re.match(r'(表[A-Z\d]+\.\d+)\s*(.*)',cap)
    title, note = (m[1], m[2]) if m else ('',cap)
    # The number/title travel with the table; interpretation follows the rows.
    parts=re.split(r'(?<=。)\s*',note,maxsplit=1)
    header=(parts[0].removesuffix('。')+('（续）' if b.get('continuation') else '')) if parts else ''
    tail=parts[1] if len(parts)>1 and not b.get('continuation') else ''
    lines=[r'\vskip5bp',r'\TableTitle{'+tex(title)+'}{'+tex(header)+'}',
        r'\begingroup\fontsize{9bp}{12.7bp}\selectfont\setlength{\tabcolsep}{5.5bp}\renewcommand{\arraystretch}{1.2}',
        r'\begin{tabular}{@{}'+''.join(r'>{\raggedright\arraybackslash}p{%.3fbp}'%w for w in table_widths(rows))+r'@{}}\toprule',
        r'\rowcolor{tabfill} '+' & '.join(r'{\heiti '+tex(s)+'}' for s in rows[0])+r' \\\midrule']
    lines.extend(' & '.join(tex(s) for s in row)+r' \\' for row in rows[1:]);lines+= [r'\bottomrule\end{tabular}\par\endgroup']
    if tail: lines.append(r'\TableNote{'+tex(tail)+'}')
    return '\n'.join(lines)+r'\vskip10bp'


def units(report):
    res=[]
    for b in report['body']:
        if b['kind']=='table' and len(b['rows'])>23:
            for i in range(1,len(b['rows']),20):
                res.append({**b,'rows':[b['rows'][0],*b['rows'][i:i+20]],'continuation':i>1})
        else:
            res.append(dict(b))
    for i,b in enumerate(res):
        b['anchor']=f'u{i}'
        if b['kind']=='figure': b['width_px'],b['height_px']=b['width'],b['height']
        b['width']=FULL if b.get('wide') or b['kind']=='chapter' else COL
    return res


def unit_tex(b):
    kind=b['kind']; text=tex(b.get('text','')); a=b['anchor']
    if kind=='chapter': return rf'\hypertarget{{{a}}}{{}}\Chapter{{{text}}}'
    if kind=='section': return rf'\hypertarget{{{a}}}{{}}\Section{{{text}}}'
    if kind=='heading': return rf'\Minor{{{text}}}'
    if kind=='paragraph': return rf'\Body{{{text}}}'
    if kind=='reference': return rf'\Reference{{{text}}}'
    if kind=='table': return table_tex(b)
    if kind=='figure':
        w=min(b['width']-8,(264 if b['width']==FULL else 208)*b['width_px']/b['height_px'])
        return (rf'\vskip5bp\centerline{{\href{{https://2711944586.github.io/swsjfx/course-reports.html\#{b["id"]}}}'
            rf'{{\includegraphics[width={w:.3f}bp]{{../figures/{b["id"]}.pdf}}}}}}'
            rf'\FigureCaption{{{tex(b["number"])}}}{{{tex(b["caption"])}}}')
    raise ValueError(kind)


def box(b):
    return rf'\Unit{{{FULL if b["width"]==FULL else COL} }}{{{unit_tex(b)}}}'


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
    for i,b in enumerate(blocks):
        lines.append(rf'\setbox0={box(b)}\BlockHeight=\dimexpr\ht0+\dp0\relax\typeout{{CPHEIGHT:{i}:\the\BlockHeight}}')
    lines+= [r'\null\end{document}']
    (job/'measure.tex').write_text('\n'.join(lines),encoding='utf-8')
    run_tex(job,'measure')
    matches=re.findall(r'CPHEIGHT:(\d+):([\d.]+)pt',(job/'measure.log').read_text(encoding='utf-8',errors='replace'))
    assert len(matches)==len(blocks)
    for idx,h in matches:
        blocks[int(idx)]['h']=float(h)*72/72.27


def col_band(bs):
    if len(bs)==1:
        return ([bs[0]],[],bs[0]['h'])
    ht=[0]
    for b in bs: ht.append(ht[-1]+b['h'])
    splits=[i for i in range(1,len(bs)) if bs[i-1]['kind'] not in COLBREAK]
    if bs[-1]['kind'] in COLBREAK: return None
    if not splits: return (bs,[],ht[-1])
    i=min(splits,key=lambda i:(max(ht[i],ht[-1]-ht[i]),abs(i-len(bs)/2)))
    return bs[:i],bs[i:],max(ht[i],ht[-1]-ht[i])


def layout(blocks):
    # Break whole logical units; evaluate candidate pages to avoid a thin trailing page
    # before appendices, and prevent headings from landing alone at a column/page foot.
    def bandify(bs):
        bands=[]; narrow=[]
        for b in bs:
            if b['width']==COL: narrow.append(b); continue
            if narrow:
                band=col_band(narrow); narrow=[]
                if band is None: return None
                bands.append(band)
            bands.append(([b],None,b['h']))
        if narrow:
            band=col_band(narrow)
            if band is None: return None
            bands.append(band)
        return bands
    n=len(blocks); best={n:(0,[])}
    for i in range(n-1,-1,-1):
        options=[]
        for j in range(i+1,min(n+1,i+55)):
            group=blocks[i:j]; bands=bandify(group)
            if bands is None: continue
            h=sum(b[2] for b in bands)
            if h>BODY_HEIGHT: break
            if j not in best or group[-1]['kind'] in COLBREAK|{'chapter'}: continue
            if j<n and group[-1]['kind']=='section': continue
            # A modest imbalance within a page is preferable to a separate widow page.
            imbal=sum(abs(sum(v['h'] for v in l)-sum(v['h'] for v in r)) for l,r,_ in bands if r is not None)
            short=(BODY_HEIGHT-h)/BODY_HEIGHT
            cost=8+short*short*(2.5 if j==n else 10)+imbal/700
            options.append((cost+best[j][0],[bands,*best[j][1]]))
        if options: best[i]=min(options,key=lambda o:o[0])
    if 0 not in best: raise RuntimeError(f'Cannot lay out units around {[i for i in range(n) if i not in best][:12]}')
    return best[0][1]


def write_job(job, report, pages):
    title=tex(report['title']); lines=['\\input{layout}',r'\hypersetup{pdftitle={'+title+'}}',r'\begin{document}',r'\Card{front.jpg}',r'\Footer{2}\hypertarget{abstract}{}\pdfbookmark[0]{摘要}{abstract-nav}\FrontHeading{摘\quad 要}']
    for p in report['abstract'][:-1]: lines.append(r'\AbstractParagraph{'+tex(p)+'}')
    lines.extend([r'\vspace{9bp}\noindent\fontsize{10.5bp}{17bp}\selectfont{\heiti 关键词：}'+tex(report['abstract'][-1])+r'\par\newpage',
        r'\Footer{3}\pdfbookmark[0]{目录}{toc-nav}\FrontHeading{目\quad 录}',r'\fontsize{11bp}{15bp}\selectfont',r'\ContentsRow{abstract}{摘要}{2}'])
    for i,bands in enumerate(pages,4):
        for l,r,h in bands:
            for b in l+(r or []):
                if b['kind'] not in {'chapter','section'}: continue
                label=tex(re.sub(r'\s{2,}',' ',b['text']))
                style=r'{\heiti '+label+'}' if b['kind']=='chapter' else r'\hspace{1.6em}'+label
                lines.append(rf'\ContentsRow{{{b["anchor"]}}}{{{style}}}{{{i}}}')
    lines.append(r'\newpage')
    for i,bands in enumerate(pages,4):
        lines.append(rf'\Header{{{title}}}\Footer{{{i}}}\noindent\vbox{{\offinterlineskip')
        for l,r,h in bands:
            for b in l+(r or []):
                if b['kind'] in {'chapter','section'}:
                    level=int(b['kind']=='section')
                    # PDF outline entries are independent of their on-page labels.
                    lines.append(rf'\pdfbookmark[{level}]{{{tex(b["text"])}}}{{nav-{b["anchor"]}}}')
            if r is None:
                lines.append(box(l[0]))
            else:
                col=lambda bs: r'\vtop to %.3fbp{\offinterlineskip\kern0pt '%h+''.join(box(b) for b in bs)+r'\vss}'
                lines.append(r'\hbox to %.2fbp{'%FULL+col(l)+r'\hfil '+col(r)+r'}')
        lines.append(r'}\par\newpage')
    lines.extend([r'\Card{back.jpg}',r'\end{document}'])
    (job/'report.tex').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def word(pdf, result, title):
    # Fixed-layout companion: exactly one image span per page, anchored at the
    # paper origin (not at the paragraph margin) and never recompressed by Word.
    doc=Document(); doc.core_properties.title=title
    doc.core_properties.subject='固定版式｜与 XeLaTeX PDF 逐页同版'
    doc.core_properties.author=''
    sect=doc.sections[0];sect.page_width=Pt(WIDTH);sect.page_height=Pt(HEIGHT)
    for margin in ('top_margin','bottom_margin','left_margin','right_margin','header_distance','footer_distance'):
        setattr(sect,margin,Pt(0))
    doc.settings.element.append(OxmlElement('w:doNotAutoCompressPictures'))
    with fitz.open(pdf) as paper:
        for i,page in enumerate(paper):
            p=doc.add_paragraph(); fmt=p.paragraph_format;fmt.space_after=Pt(0);fmt.space_before=Pt(0);fmt.line_spacing=Pt(1);fmt.page_break_before=i>0
            run=p.add_run();run.font.size=Pt(1)
            cover=i in {0,len(paper)-1}
            pix=page.get_pixmap(matrix=fitz.Matrix(3,3),alpha=False)
            im=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
            if not cover:
                im=im.quantize(256,method=Image.Quantize.FASTOCTREE,dither=Image.Dither.NONE)
            buf=BytesIO(); im.save(buf,'PNG',optimize=True); buf.seek(0)
            sh=run.add_picture(buf,width=Pt(WIDTH),height=Pt(HEIGHT)); inline=sh._inline
            anchor=OxmlElement('wp:anchor')
            for k,v in dict(distT='0',distB='0',distL='0',distR='0',simplePos='0',relativeHeight='0',behindDoc='0',locked='0',layoutInCell='0',allowOverlap='1').items(): anchor.set(k,v)
            sp=OxmlElement('wp:simplePos');sp.set('x','0');sp.set('y','0');anchor.append(sp)
            for face in ('H','V'):
                pos=OxmlElement('wp:position'+face); pos.set('relativeFrom','page');val=OxmlElement('wp:posOffset');val.text='0';pos.append(val);anchor.append(pos)
            prop=inline.docPr;prop.set('descr',f'{title}，第{i+1}页。'+('封面' if i==0 else '封底' if cover else re.sub(r'\s+',' ',page.get_text())[:9500]))
            anchor.append(deepcopy(inline.extent));anchor.append(OxmlElement('wp:wrapNone'))
            for child in list(inline)[1:]: anchor.append(deepcopy(child))
            inline.getparent().replace(inline,anchor)
    result.parent.mkdir(parents=True,exist_ok=True);doc.save(result)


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
    if write_word: word(pdf,output.with_suffix('.docx'),report['title'])
    print(f'{mode} {key}: {len(pages)+4} pages',flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--report',nargs='+',choices=['01','02','03','04'],default=['01','02','03','04'])
    p.add_argument('--public',action='store_true');p.add_argument('--pdf-only',action='store_true');a=p.parse_args()
    (WORK/'figures').mkdir(parents=True,exist_ok=True)
    files=[f.stem for f in (SOURCE/'figures').glob('*.svg') if f.stem[:2] in a.report]
    with ThreadPoolExecutor(max_workers=5) as pool: list(pool.map(figure_pdf,files))
    for key in a.report: build_one(key,'public' if a.public else 'local',not a.pdf_only)


if __name__=='__main__': main()



