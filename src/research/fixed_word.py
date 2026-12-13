"""Flowing native Word export for the final study report."""
from __future__ import annotations
from copy import deepcopy
import json, re, subprocess
from pathlib import Path
import fitz
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from PIL import Image

WIDTH, HEIGHT, PRINT_SCALE = 595.28, 841.89, 4.2
GAP, BODY_PT = 18, 11
SIDE, TOP, BOTTOM = 52, 63, 62
COLUMN = (WIDTH - 2 * SIDE - GAP) / 2
TOC_MARKER, BODY_MARKER, APPENDIX_MARKER = 'WORD_NATIVE_TOC','WORD_NATIVE_BODY_START','WORD_NATIVE_APPENDIX_START'


def end_group(s, start):
    if start>=len(s) or s[start]!='{': raise ValueError(f'Expected TeX group: {s[start:start+40]!r}')
    depth=0; escaped=False
    for i in range(start,len(s)):
        c=s[i]
        if c=='{' and not escaped: depth+=1
        elif c=='}' and not escaped:
            depth-=1
            if depth==0:return i+1
        escaped=(c=='\\' and not escaped)
        if c!='\\':escaped=False
    raise ValueError('Unclosed TeX group')


def arg(s,start):
    while start<len(s) and s[start].isspace():start+=1
    stop=end_group(s,start)
    return s[start+1:stop-1],stop


def defs(s):
    result={}
    for m in re.finditer(r'\\expandafter\\def\\csname\s*(\w+)\\endcsname\s*',s):
        result[m.group(1)],_=arg(s,m.end())
    return result


def replace_args(source,macro,count,render):
    pat=re.compile(r'\\'+re.escape(macro)+r'(?![A-Za-z@])\s*'); out=[];pos=0
    while m:=pat.search(source,pos):
        out.append(source[pos:m.start()]); values=[];stop=m.end()
        for _ in range(count):
            v,stop=arg(source,stop);values.append(v)
        out.append(render(*values));pos=stop
    out.append(source[pos:]);return ''.join(out)


def expand_tables(body,evidence):
    tables=defs(evidence);out=[];pos=0;pat=re.compile(r'\\UseTable\s*')
    while m:=pat.search(body,pos):
        out.append(body[pos:m.start()]);key,pos=arg(body,m.end());name='Evidence'+key.strip()
        if name not in tables:raise KeyError(f'Missing table {name}')
        out.append(r'\StudyWide{'+tables[name]+'}')
    out.append(body[pos:]);return ''.join(out)


def get_figure_paths(build):
    def main(key):return build/'charts'/f'{key}-column.pdf',build/'charts'/f'{key}-column.svg'
    def annex(key):
        return build/'phase-figures'/f'{key}.pdf',build/'phase-figures'/f'{key}.svg'
    return main,annex


def source_ast(build):
    from src.research.final_study import FOLDER
    body=(build/'final-study-body.tex').read_text(encoding='utf-8')
    evidence=(build/'evidence.tex').read_text(encoding='utf-8')
    body=expand_tables(body,evidence).replace(r'\begin{document}','')
    for name in ('references','appendices','phase-plates'):
        body=body.replace(r'\input{'+name+r'.tex}',(build/f'{name}.tex').read_text(encoding='utf-8'))
    body=replace_args(body,'StudyJacket',1,lambda _path: '')
    body=body.replace(r'\let\clearpage\relax','')
    body=body.replace(r'\StartFlow','').replace(r'\StopFlow','')
    body=re.sub(r'\\\[(.*?)\\\]',lambda m:'$'+m.group(1)+'$',body,flags=re.S)
    body=body.replace(r'\StudyContents',r'\chapter*{目录}'+'\n'+r'\textbf{'+TOC_MARKER+'}')
    body=body.replace(r'\clearpage\pagenumbering{arabic}',r'\textbf{'+BODY_MARKER+'}')
    body=body.replace(r'\appendix',r'\textbf{'+APPENDIX_MARKER+'}')
    body=body.replace(r'\ContinuedChapter{',r'\chapter{').replace(r'\subsection*{',r'\section{')
    main,annex=get_figure_paths(build); image_map={};image_dir=build/'native-word-figures';image_dir.mkdir(exist_ok=True)
    def image(key,appendix=False):
        if key not in image_map:
            pdf,svg=(annex(key) if appendix else main(key))
            if not pdf.is_file() or not svg.is_file():raise FileNotFoundError((key,pdf,svg))
            target=image_dir/f'{key}.png'
            if not target.is_file() or target.stat().st_mtime < pdf.stat().st_mtime:
                with fitz.open(pdf) as source:
                    if len(source)!=1:raise ValueError((pdf,len(source)))
                    source[0].get_pixmap(matrix=fitz.Matrix(PRINT_SCALE,PRINT_SCALE),alpha=True).save(target)
            image_map[key]=(target,svg)
        return image_map[key][0]
    def chart(key,title,note):
        image(key);cap='图 '+key+'：'+title+('。'+note if note else '')
        return r'\begin{figure}\centering\includegraphics[width=.84\linewidth]{'+str((image_dir/f'{key}.png').as_posix())+'}'+r'\caption{'+cap+r'}\end{figure}'
    body=replace_args(body,'ColumnChart',3,chart);body=replace_args(body,'Chart',3,chart)
    def phase(key,volume,title,note):
        image(key,True);cap='补充图 '+key+'（'+volume+'）：'+title+('。'+note if note else '')
        return r'\begin{figure}\centering\includegraphics[width=.84\linewidth]{'+str((image_dir/f'{key}.png').as_posix())+'}'+r'\caption{'+cap+r'}\end{figure}'
    def phase_pair(k1,v1,t1,n1,k2,v2,t2,n2):
        return phase(k1,v1,t1,n1)+'\n'+phase(k2,v2,t2,n2)
    body=replace_args(body,'StudySupplementPair',8,phase_pair)
    body=replace_args(body,'StudySupplement',4,phase)
    body=replace_args(body,'PhasePlate',4,phase).replace(r'\end{document}','')
    body=re.sub(r'\\Needspace\s*\{[^{}]*\}','',body)
    body=re.sub(r'\\(?:pagenumbering|setcounter)\s*\{[^{}]*\}(?:\s*\{[^{}]*\})?','',body)
    body=re.sub(r'\\(?:vspace|hspace|medskip|smallskip|bigskip|clearpage)\b(?:\s*\{[^{}]*\})?','\n',body)
    body=re.sub(r'\\(?:begingroup|endgroup|appendix|bibliographystyle)\b(?:\s*\{[^{}]*\})?','',body)
    body=re.sub(r'\\renewcommand\s*\{[^{}]*\}\s*\{[^{}]*\}','',body)
    body=re.sub(r'\\setlength\s*\{[^{}]*\}\s*\{[^{}]*\}','',body)
    for key,value in sorted(defs(evidence).items(),key=lambda item:-len(item[0])):
        body=re.sub(r'\\'+re.escape(key)+r'(?:\{\})?',lambda _m,v=value:v,body)
    def import_longtable(match):
        title, header, rows = match.groups()
        # Word repeats the first native row automatically. Drop TeX's separate
        # continuation header before Pandoc reads the cells and numeric values.
        return ('\n'+r'\textbf{'+title+'}\n\n'+r'\begin{tabular}{}'+'\n'
                +header+rows+r'\end{tabular}')

    body = re.sub(
        r'(?ms)^\\begin\{longtable\}[^\n]+\n\\caption\{([^\n]*)\}\\\\\n'
        r'(.*?)\\endfirsthead.*?\\endlastfoot(.*?)^\\end\{longtable\}',
        import_longtable, body,
    )
    body=body.replace(r'\begin{tabularx}{\linewidth}',r'\begin{tabular}').replace(r'\end{tabularx}',r'\end{tabular}')
    body=re.sub(r'\\begin\{tabular\}\s*\{[^{}]*\}', lambda _: r'\begin{tabular}{}', body)
    body=re.sub(r'\\(?:toprule|midrule|bottomrule|hline|endhead|endfirsthead|endfoot|endlastfoot)\b(?:\[[^]]*\])?','',body)
    body=re.sub(r'\\multicolumn\s*\{\d+\}\s*\{[^{}]*\}\s*','',body)
    prefix=r"""\documentclass{ctexrep}
\usepackage{graphicx,booktabs,longtable,tabularx,array,hyperref,amsmath,url}
\newcommand{\BodyCols}[1]{#1}\newcommand{\StudyWide}[1]{#1}
\newcommand{\EvidenceTopic}[1]{\subsection{#1}}
\newcommand{\StudyEvidencePair}[3]{#1\par#2\par#3\par}
\newcommand{\EvidencePair}[3]{#1#2#3}\newcommand{\EvidenceBrief}[3]{#1#2#3}
\newcommand{\EvidenceSplit}[3]{#1#2#3}\newcommand{\EvidenceWide}[3]{#1#2#3}
\newcommand{\SideReading}[1]{#1}\newcommand{\ReportNote}[1]{\par #1\par}
\begin{document}
"""
    source=prefix+body+'\n\\end{document}\n'
    (image_dir/'word-import.tex').write_text(source,encoding='utf-8')
    parsed=subprocess.run(['pandoc','-f','latex','-t','json','--wrap=none'],input=source,text=True,encoding='utf-8',capture_output=True)
    if parsed.returncode:raise RuntimeError('Pandoc import failed:\n'+parsed.stderr[-5000:])
    return json.loads(parsed.stdout),image_map

def text_of(nodes):
    parts=[]
    for node in nodes:
        kind,value=node.get('t'),node.get('c')
        if kind=='Str':parts.append(value)
        elif kind in ('Space','SoftBreak'):parts.append(' ')
        elif kind=='LineBreak':parts.append('\n')
        elif kind in ('Strong','Emph','SmallCaps'):parts.append(text_of(value))
        elif kind=='Span':parts.append(text_of(value[1]))
        elif kind=='Quoted':
            opening, closing = ('‘', '’') if value[0]['t'] == 'SingleQuote' else ('“', '”')
            parts.append(opening + text_of(value[1]) + closing)
        elif kind=='Math':parts.append(value[1])
        elif kind=='Code':parts.append(value[1])
        elif kind=='Link':parts.append(text_of(value[1]))
        elif kind=='Image':parts.append(text_of(value[1]))
        elif kind=='RawInline' and value[0] not in ('latex','tex'):parts.append(value[1])
    return ''.join(parts)


def math_text(value):
    symbols={r'\Delta':'Δ',r'\eta':'η',r'\Pr':'Pr',r'\neg':'¬',r'\subseteq':'⊆',r'\cap':'∩',r'\times':'×',r'\mid':'|',r'\sum':'Σ',r'\qquad':'  ',r'\quad':' '}
    for old,new in symbols.items():value=value.replace(old,new)
    value=re.sub(r'\\text\{([^{}]*)\}',r'\1',value)
    value=re.sub(r'\\frac\{([^{}]*)\}\{([^{}]*)\}',r'\1/\2',value)
    value=re.sub(r'\\(?:left|right)\b','',value)
    value=re.sub(r'_\{([^{}]+)\}',r'\1',value)
    value=re.sub(r'\\(?:lfloor|rfloor)','',value)
    value=value.replace('\\,',' ').replace('\\;',' ')
    return value.replace('{','').replace('}','').strip()

def setfont(run,size=BODY_PT,bold=False,color='192D3A',east='SimSun',latin='Times New Roman'):
    run.font.name=latin;run.font.size=Pt(size);run.font.bold=bold;run.font.color.rgb=RGBColor.from_string(color)
    run._r.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),east);return run


def set_style(style,size,bold=False,east='SimSun',color='192D3A'):
    style.font.name='Times New Roman';style.font.size=Pt(size);style.font.bold=bold;style.font.color.rgb=RGBColor.from_string(color)
    style._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),east)


def columns(section,count,gap=GAP):
    cols=section._sectPr.find(qn('w:cols'))
    if cols is None:cols=OxmlElement('w:cols');section._sectPr.append(cols)
    cols.set(qn('w:num'),str(count));cols.set(qn('w:space'),str(round(gap*20)));cols.set(qn('w:equalWidth'),'1')


def add_field(p,instruction,placeholder):
    run=p.add_run();begin=OxmlElement('w:fldChar');begin.set(qn('w:fldCharType'),'begin')
    instr=OxmlElement('w:instrText');instr.set(qn('xml:space'),'preserve');instr.text=instruction
    sep=OxmlElement('w:fldChar');sep.set(qn('w:fldCharType'),'separate')
    t=OxmlElement('w:t');t.text=placeholder;end=OxmlElement('w:fldChar');end.set(qn('w:fldCharType'),'end')
    for node in (begin,instr,sep,t,end):run._r.append(node)
    setfont(run,9,color='59636A')


def page_number(section,roman=False,*,restart=True):
    section.footer.is_linked_to_previous=False;p=section.footer.paragraphs[0];p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    add_field(p,' PAGE ','I' if roman else '1')
    pg=section._sectPr.find(qn('w:pgNumType'))
    if pg is None:pg=OxmlElement('w:pgNumType');section._sectPr.append(pg)
    pg.set(qn('w:fmt'),'upperRoman' if roman else 'decimal')
    if restart:pg.set(qn('w:start'),'1')
    else:pg.attrib.pop(qn('w:start'),None)


def cover(doc,path,label):
    p=doc.add_paragraph();p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(1)
    pic=p.add_run().add_picture(str(path),width=Pt(WIDTH),height=Pt(HEIGHT));inline=pic._inline
    anchor=OxmlElement('wp:anchor')
    for k,v in dict(distT='0',distB='0',distL='0',distR='0',simplePos='0',relativeHeight='0',behindDoc='1',locked='0',layoutInCell='0',allowOverlap='1').items():anchor.set(k,v)
    sp=OxmlElement('wp:simplePos');sp.set('x','0');sp.set('y','0');anchor.append(sp)
    for axis in ('H','V'):
        pos=OxmlElement('wp:position'+axis);pos.set('relativeFrom','page');off=OxmlElement('wp:posOffset');off.text='0';pos.append(off);anchor.append(pos)
    anchor.append(deepcopy(inline.extent));anchor.append(OxmlElement('wp:wrapNone'))
    for child in list(inline)[1:]:anchor.append(deepcopy(child))
    inline.getparent().replace(inline,anchor);anchor.find(qn('wp:docPr')).set('descr',label)



def page_background(section, path):
    section.different_first_page_header_footer = False
    section.header_distance = Pt(29)
    section.header.is_linked_to_previous = False
    p = section.header.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = Pt(1)
    inline = p.add_run().add_picture(str(path), width=Pt(WIDTH), height=Pt(HEIGHT))._inline
    anchor = OxmlElement('wp:anchor')
    for key, value in dict(distT='0', distB='0', distL='0', distR='0', simplePos='0',
                           relativeHeight='0', behindDoc='1', locked='0', layoutInCell='0',
                           allowOverlap='1').items():
        anchor.set(key, value)
    simple = OxmlElement('wp:simplePos'); simple.set('x', '0'); simple.set('y', '0'); anchor.append(simple)
    for axis in ('H', 'V'):
        pos = OxmlElement('wp:position' + axis); pos.set('relativeFrom', 'page')
        offset = OxmlElement('wp:posOffset'); offset.text = '0'; pos.append(offset); anchor.append(pos)
    anchor.append(deepcopy(inline.extent)); anchor.append(OxmlElement('wp:wrapNone'))
    for child in list(inline)[1:]: anchor.append(deepcopy(child))
    inline.getparent().replace(inline, anchor)
    anchor.find(qn('wp:docPr')).set('descr', '浅蓝航空主题背景')
    # The image anchor is page-relative. The running head stays in the text frame.
    p.paragraph_format.line_spacing = Pt(11)
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.tab_stops.add_tab_stop(Pt(WIDTH - SIDE * 2), WD_TAB_ALIGNMENT.RIGHT)
    setfont(p.add_run('期末研究报告\t商务数据分析与应用'), 8.5, color='395568')
    border = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    for name, value in {'val': 'single', 'sz': '4', 'space': '5', 'color': 'A3BFCD'}.items():
        bottom.set(qn('w:' + name), value)
    border.append(bottom)
    p._p.get_or_add_pPr().append(border)


def image_inline(nodes):
    for n in nodes:
        if n.get('t')=='Image':return Path(n['c'][2][0]),text_of(n['c'][1])
    return None


def table_rows(div):
    rows=[];cells=[];cell=[]
    def emit():
        value=text_of(cell).strip();cell.clear()
        if value.startswith('@') and value.endswith('@'):return
        cells.append(value)
    for block in div['c'][1]:
        if block.get('t') not in ('Para','Plain'):continue
        for node in block['c']:
            if node.get('t')=='Span' and not cell and '@' in text_of(node['c'][1]):continue
            if node.get('t')=='Str' and node['c']=='&':emit()
            elif node.get('t')=='LineBreak':
                emit()
                if cells and any(cells):rows.append(cells)
                cells=[]
            else:cell.append(node)
        if cell or cells:
            emit()
            if cells and any(cells):rows.append(cells)
            cells=[]
    if len(rows)>1 and rows[0]==rows[1]:rows.pop(1)
    n=max((len(r) for r in rows),default=0)
    return [r+['']*(n-len(r)) for r in rows if n]


def border(cell):
    props=cell._tc.get_or_add_tcPr();edges=props.find(qn('w:tcBorders'))
    if edges is None:edges=OxmlElement('w:tcBorders');props.append(edges)
    for edge in ('top','left','bottom','right','insideH','insideV'):
        node=OxmlElement('w:'+edge);node.set(qn('w:val'),'single');node.set(qn('w:sz'),'4');node.set(qn('w:color'),'B3CAD3');edges.append(node)


def add_table(doc,rows,*,appendix=False):
    if not rows:return
    ncol=max(len(r) for r in rows);table=doc.add_table(rows=len(rows),cols=ncol);table.alignment=WD_TABLE_ALIGNMENT.CENTER;table.autofit=True
    size = 8.5 if appendix else (8 if ncol <= 3 else 7.2 if ncol <= 5 else 6.6)
    row_padding = Pt(0.35 if appendix else 1)
    # Reprint the column headings when a native table flows onto another page.
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
    for i,row in enumerate(rows):
        for j,value in enumerate(row):
            cell=table.cell(i,j);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER;cell.text='';p=cell.paragraphs[0]
            p.paragraph_format.space_before=row_padding;p.paragraph_format.space_after=row_padding;p.paragraph_format.line_spacing=Pt(size+2)
            p.paragraph_format.first_line_indent=Pt(0)
            p.alignment=WD_ALIGN_PARAGRAPH.LEFT if j==0 else WD_ALIGN_PARAGRAPH.CENTER
            setfont(p.add_run(value),size,i==0,'123F5D' if i==0 else '25292D')
            border(cell)
            if i==0:
                sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E8EEF2');cell._tc.get_or_add_tcPr().append(sh)
    gap = doc.add_paragraph().paragraph_format
    gap.space_after = Pt(1)
    if appendix:
        gap.line_spacing = Pt(2)


def toc(doc):
    p=doc.add_paragraph();p.paragraph_format.left_indent=Pt(4);p.paragraph_format.line_spacing=Pt(16);p.paragraph_format.space_after=Pt(0)
    add_field(p,' TOC \\o "1-1" \\h \\z \\u ','目录正在更新')


def styles(doc):
    normal=doc.styles['Normal'];set_style(normal,BODY_PT);normal.paragraph_format.line_spacing=Pt(17.8);normal.paragraph_format.space_after=Pt(4);normal.paragraph_format.first_line_indent=Pt(22);normal.paragraph_format.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    for name,size,before,after in [('Heading 1',19,0,15),('Heading 2',12.5,10,4),('Heading 3',10.8,7,3)]:
        st=doc.styles[name];set_style(st,size,True,'SimHei','123F5D' if name=='Heading 1' else '086C73');st.paragraph_format.space_before=Pt(before);st.paragraph_format.space_after=Pt(after);st.paragraph_format.keep_with_next=True;st.paragraph_format.first_line_indent=Pt(0);st.paragraph_format.line_spacing=Pt(size+6)
    doc.styles['Heading 1'].paragraph_format.page_break_before=True
    cap=doc.styles['Caption'];set_style(cap,8.5,False,'SimSun','284B61');cap.paragraph_format.line_spacing=Pt(11.5);cap.paragraph_format.space_after=Pt(7);cap.paragraph_format.first_line_indent=Pt(0)
    for name in ('TOC 1','TOC 2','TOC 3'):
        if name in doc.styles:set_style(doc.styles[name],10 if name=='TOC 1' else 9.3,name=='TOC 1','SimSun','253540')
    update=doc.settings.element.find(qn('w:updateFields'))
    if update is None:update=OxmlElement('w:updateFields');doc.settings.element.append(update)
    update.set(qn('w:val'),'true');doc.settings.element.append(OxmlElement('w:doNotAutoCompressPictures'))


def add_figure(doc, entry, caption, key):
    """Keep the image and caption in one column, without locking the next paragraph."""
    png, _ = entry
    with Image.open(png) as image:
        width, height = image.size
    height_mm = {"P36": 77, "P05": 67}.get(key, 39 if "-" in key else 55)
    scale = min(Pt(min(COLUMN, 216)) / width, Pt(height_mm * 72 / 25.4) / height)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fmt = p.paragraph_format
    fmt.first_line_indent = Pt(0)
    fmt.space_before, fmt.space_after = Pt(4), Pt(3)
    # The body uses exact leading, which would clip an inline drawing.
    fmt.line_spacing = 1.0
    fmt.keep_together = fmt.keep_with_next = True
    pic = p.add_run().add_picture(str(png), width=int(width * scale), height=int(height * scale))
    pic._inline.docPr.set('descr', key + '. ' + caption)
    c = doc.add_paragraph(caption, style='Caption')
    c.alignment = WD_ALIGN_PARAGRAPH.LEFT
    c.paragraph_format.keep_together = True


def _chapter_name(n):
    numerals='零一二三四五六七八九'
    if n<10:return numerals[n]
    if n==10:return '十'
    if n<20:return '十'+numerals[n%10]
    return numerals[n//10]+'十'+(numerals[n%10] if n%10 else '')


def to_word(ast,images,build,result,title):
    doc=Document();doc.core_properties.title=title;doc.core_properties.subject='可编辑双栏正文、原生表格与逐幅单栏插图';doc.core_properties.author=''
    styles(doc);section=doc.sections[0];section.page_width=Pt(WIDTH);section.page_height=Pt(HEIGHT)
    section.left_margin=section.right_margin=Pt(SIDE);section.top_margin=Pt(TOP);section.bottom_margin=Pt(BOTTOM);section.header_distance=Pt(24);section.footer_distance=Pt(24);section.different_first_page_header_footer=True;page_number(section,True)
    ext='jpg' if r'\StudyJacket{study-front.jpg}' in (build/'final-study-body.tex').read_text(encoding='utf-8') else 'png'
    front=build/f'study-front.{ext}';back=build/f'study-back.{ext}';background=build/'study-background.png'
    if not front.is_file() or not back.is_file() or not background.is_file():raise FileNotFoundError('Local covers/background are missing')
    cover(doc,front,'第五册封面，满版原图')
    frontmatter=doc.add_section(WD_SECTION.NEW_PAGE);frontmatter.page_width=Pt(WIDTH);frontmatter.page_height=Pt(HEIGHT)
    frontmatter.left_margin=frontmatter.right_margin=Pt(SIDE);frontmatter.top_margin=Pt(TOP);frontmatter.bottom_margin=Pt(BOTTOM);frontmatter.header_distance=Pt(24);frontmatter.footer_distance=Pt(24);frontmatter.different_first_page_header_footer=False;page_number(frontmatter,True)
    state={'chap':0,'sect':0,'sub':0,'app':0,'appendix':False,'body':False,'images':0,'tables':0,'paragraphs':0,'toc':False}
    body_section=None
    def flow_section(count):
        sec=doc.add_section(WD_SECTION.CONTINUOUS);sec.page_width=Pt(WIDTH);sec.page_height=Pt(HEIGHT);sec.left_margin=sec.right_margin=Pt(SIDE);sec.top_margin=Pt(TOP);sec.bottom_margin=Pt(BOTTOM);sec.header_distance=Pt(24);sec.footer_distance=Pt(24);columns(sec,count);return sec
    def start_appendices():
        # Consecutive audit tables can share pages without balancing short
        # runs of two-column text between each pair of tables.
        if not state['appendix']:
            state['appendix'] = True
            page_number(flow_section(1), False, restart=False)

    def handle(block):
        nonlocal body_section
        kind=block['t']
        if kind=='Header':
            level,_,inlines=block['c'];text=text_of(inlines).strip()
            if APPENDIX_MARKER in text:start_appendices();return
            if text in ('摘要','Abstract','目录') or text.lower().startswith('references'):
                sty='Heading 1';display=text
            elif level<=1:
                if state['appendix']:
                    state['app']+=1;state['sect']=state['sub']=0;sty='Heading 1';display=f"附录{chr(64+state['app'])}　{text}"
                else:
                    state['chap']+=1;state['sect']=state['sub']=0;sty='Heading 1';display=f"第{_chapter_name(state['chap'])}章　{text}"
            elif not state['body']:
                sty='Heading 1';display=text
            elif level==2 or state['sect']==0:
                state['sect']+=1;state['sub']=0;sty='Heading 2';prefix=f"{chr(64+state['app']) if state['appendix'] else state['chap']}.{state['sect']}";display=prefix+'　'+text
            else:
                state['sub']+=1;sty='Heading 3';display=f"{state['chap']}.{state['sect']}.{state['sub']}　{text}"
            if text=='研究问题与运行数据基础' and body_section is None:
                body_section=doc.add_section(WD_SECTION.NEW_PAGE);body_section.page_width=Pt(WIDTH);body_section.page_height=Pt(HEIGHT)
                body_section.left_margin=body_section.right_margin=Pt(SIDE);body_section.top_margin=Pt(TOP);body_section.bottom_margin=Pt(BOTTOM);body_section.header_distance=Pt(24);body_section.footer_distance=Pt(24);body_section.different_first_page_header_footer=False
                columns(body_section,2);page_number(body_section,False);state['body']=True
            if text=='目录':
                p=doc.add_paragraph()
                p.paragraph_format.page_break_before=True
                p.paragraph_format.space_before=Pt(0)
                p.paragraph_format.space_after=Pt(14)
                p.paragraph_format.keep_with_next=True
                p.paragraph_format.first_line_indent=Pt(0)
                setfont(p.add_run(display),19,True,'123F5D','SimHei')
            elif text=='从哪一个问题开始读':
                p=doc.add_paragraph();p.paragraph_format.space_before=Pt(6);p.paragraph_format.space_after=Pt(7);p.paragraph_format.keep_with_next=True;setfont(p.add_run(display),12,True,'086C73','SimHei')
            else:
                p=doc.add_paragraph(style=sty);p.paragraph_format.keep_with_next=True
                if text == 'Abstract':
                    p.paragraph_format.page_break_before = True
                if sty=='Heading 1' and text not in ('摘要','Abstract','目录') and text.lower()!='references':p.paragraph_format.page_break_before=True
                if text=='研究问题与运行数据基础':p.paragraph_format.page_break_before=False
                if sty == 'Heading 1' and state['appendix'] and state['app'] in (2, 3, 4):
                    p.paragraph_format.page_break_before = False
                setfont(p.add_run(display),19 if sty=='Heading 1' else 12.5 if sty=='Heading 2' else 10.8,True,'123F5D' if sty=='Heading 1' else '086C73','SimHei')
            if text=='目录' and not state['toc']:
                toc(doc);state['toc']=True
            return
        if kind=='Div':
            attr,children=block['c']
            if any(c in ('tabular','longtable','tabularx') for c in attr[1]):
                rows=table_rows(block)
                if rows:
                    wide=len(rows[0])>=5 and state['body'] and not state['appendix']
                    if wide:
                        # Reserve the full text width only for genuinely wide evidence tables.
                        section=flow_section(1);page_number(section,False,restart=False)
                    add_table(doc,rows,appendix=state['appendix']);state['tables']+=1
                    if wide:
                        section=flow_section(2);page_number(section,False,restart=False)
                return
            for child in children:handle(child)
            return
        if kind in ('Para','Plain'):
            nodes=block['c'];text=text_of(nodes).strip()
            if BODY_MARKER in text:
                if body_section is None:
                    body_section=doc.add_section(WD_SECTION.NEW_PAGE);columns(body_section,2);page_number(body_section,False)
                state['body']=True;return
            if APPENDIX_MARKER in text:start_appendices();return
            if TOC_MARKER in text:
                if not state['toc']:toc(doc);state['toc']=True
                return
            pic=image_inline(nodes)
            if pic:
                path,caption=pic;key=path.stem
                if key not in images:raise KeyError(f'Figure not found in vector index: {path}')
                add_figure(doc,images[key],caption,key)
                state['images']+=1;return
            if not text:return
            p=doc.add_paragraph()
            if not state['body']:
                p.paragraph_format.line_spacing = Pt(15)
                p.paragraph_format.space_after = Pt(3)
            elif state['appendix']:
                p.paragraph_format.line_spacing = Pt(14)
                p.paragraph_format.space_after = Pt(3)
            for node in nodes:
                t=node['t'];val=node.get('c')
                if t in ('Space','SoftBreak','LineBreak'):p.add_run(' ')
                elif t in ('Str',):setfont(p.add_run(val))
                elif t=='Strong':setfont(p.add_run(text_of(val)),bold=True)
                elif t=='Emph':p.add_run(text_of(val)).italic=True
                elif t=='Quoted':setfont(p.add_run(text_of([node])))
                elif t=='Math':setfont(p.add_run(math_text(val[1])),size=9.5,latin='Cambria Math')
                elif t=='Code':setfont(p.add_run(val[1]),size=9,latin='Consolas')
                elif t=='Link':setfont(p.add_run(text_of(val[1])),color='1D526D')
                elif t=='Image':
                    key=Path(val[2][0]).stem
                    if key in images:add_figure(doc,images[key],text_of(val[1]),key);state['images']+=1
            state['paragraphs']+=1;return
        if kind in ('BlockQuote',):
            for child in block['c']:handle(child)
        elif kind=='BulletList':
            for item in block['c']:
                for child in item:handle(child)
        elif kind=='OrderedList':
            for item in block['c'][1]:
                for child in item:handle(child)
    for block in ast['blocks']:handle(block)
    last=doc.add_section(WD_SECTION.NEW_PAGE);last.page_width=Pt(WIDTH);last.page_height=Pt(HEIGHT)
    for side in ('top_margin','bottom_margin','left_margin','right_margin'):setattr(last,side,Pt(0))
    last.different_first_page_header_footer=True;columns(last,1);cover(doc,back,'第五册封底，满版原图')
    for content_section in doc.sections[1:-1]:
        page_background(content_section, background)
    Path(result).parent.mkdir(parents=True,exist_ok=True);doc.save(result)
    return {k:v for k,v in state.items()}


def word(pdf,result,title,*,scale=PRINT_SCALE):
    build=Path(pdf).resolve().parent;ast,images=source_ast(build);state=to_word(ast,images,build,Path(result),title)
    print('Native Word:',state,flush=True)
    import win32com.client
    app=win32com.client.DispatchEx('Word.Application');app.DisplayAlerts=0;app.Visible=False
    try:
        opened=app.Documents.Open(str(Path(result).resolve()),ReadOnly=False,AddToRecentFiles=False,Visible=False)
        try:
            opened.Repaginate()
            opened.Fields.Update()
            for toc_entry in opened.TablesOfContents:
                toc_entry.Update()
                toc_entry.UpdatePageNumbers()
            opened.Repaginate()
            opened.Fields.Update()
            opened.Save()
        finally:opened.Close(False)
        from src.word_fonts import embed_fonts
        embed_fonts(result, app, study=True)
    finally:app.Quit()
