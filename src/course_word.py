"""Editable Word companions for the four experiment reports."""
from copy import deepcopy
import base64
import re
import xml.etree.ElementTree as ET

from PIL import Image

import fitz
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor


def xml(parent, tag, **attrs):
    node=OxmlElement(tag)
    prefix=tag.split(':')[0]
    for key,value in attrs.items():
        node.set(qn(f'{prefix}:{key}'),str(value))
    parent.append(node)
    return node


def run(p, text, size, *, heading=False, muted=False):
    r=p.add_run(text)
    r.font.name='Arial' if heading else 'Times New Roman';r.font.size=Pt(size)
    r.font.bold=heading;r.font.italic=False
    r.font.color.rgb=RGBColor.from_string('395568' if muted else '123F5D' if heading else '192D3A')
    fonts=r._r.get_or_add_rPr().rFonts
    fonts.set(qn('w:eastAsia'),'SimHei' if heading else 'SimSun')
    return r


def para(p, lead, before=0, after=0, indent=0, *, justify=False):
    f=p.paragraph_format
    f.line_spacing=Pt(lead);f.space_before=Pt(before);f.space_after=Pt(after)
    f.first_line_indent=Pt(indent);f.keep_together=True;f.widow_control=False
    f.keep_with_next=False;f.page_break_before=False
    p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY if justify else WD_ALIGN_PARAGRAPH.LEFT
    return p


def rule(p, space=7):
    prop=p._p.get_or_add_pPr()
    border=xml(prop,'w:pBdr')
    xml(border,'w:bottom',val='single',sz=4,color='A3BFCD',space=space)


def mark(p, name, ident):
    a=xml(p._p,'w:bookmarkStart',name=name,id=ident)
    p._p.remove(a);p._p.insert(1 if p._p.pPr is not None else 0,a)
    xml(p._p,'w:bookmarkEnd',id=ident)


def contents(p, anchor, title, page, heading):
    from .course_reports import FULL
    para(p,21 if heading else 16.2)
    f=p.paragraph_format
    f.left_indent=Pt(0 if heading else 21)
    f.tab_stops.add_tab_stop(Pt(FULL),WD_TAB_ALIGNMENT.RIGHT,WD_TAB_LEADER.DOTS)
    link=xml(p._p,'w:hyperlink',anchor=anchor,history=1)
    link.append(run(p,title,11 if heading else 10.5,heading=heading)._r)
    link.append(run(p,'\t',10.5)._r)
    field=xml(link,'w:fldSimple',instr=f' PAGEREF {anchor} \\h ')
    field.append(run(p,str(page),10.5)._r)


def cover(doc, path):
    from .course_reports import WIDTH, HEIGHT
    with Image.open(path) as image:
        width,height=image.size
    picture_width=WIDTH
    picture_height=HEIGHT
    top=0
    p=para(doc.add_paragraph(),1)
    picture=p.add_run().add_picture(str(path),width=Pt(picture_width),height=Pt(picture_height))
    inline=picture._inline
    anchor=OxmlElement('wp:anchor')
    for key,value in dict(distT='0',distB='0',distL='0',distR='0',simplePos='0',relativeHeight='0',behindDoc='1',locked='0',layoutInCell='0',allowOverlap='1').items():
        anchor.set(key,value)
    origin=OxmlElement('wp:simplePos');origin.set('x','0');origin.set('y','0');anchor.append(origin)
    for dim in ('H','V'):
        position=OxmlElement('wp:position'+dim);position.set('relativeFrom','page')
        offset=OxmlElement('wp:posOffset');offset.text=str(Pt(top if dim=='V' else 0).emu);position.append(offset);anchor.append(position)
    anchor.append(deepcopy(inline.extent));anchor.append(OxmlElement('wp:wrapNone'))
    for child in list(inline)[1:]:anchor.append(deepcopy(child))
    inline.getparent().replace(inline,anchor)


def page_background(section, path):
    # Put the shared pale aviation artwork behind every page in this section.
    from .course_reports import WIDTH, HEIGHT
    p=section.header.paragraphs[0]
    inline=p.add_run().add_picture(str(path),width=Pt(WIDTH),height=Pt(HEIGHT))._inline
    anchor=OxmlElement('wp:anchor')
    for key,value in dict(distT='0',distB='0',distL='0',distR='0',simplePos='0',
                          relativeHeight='0',behindDoc='1',locked='0',layoutInCell='0',
                          allowOverlap='1').items():
        anchor.set(key,value)
    origin=OxmlElement('wp:simplePos');origin.set('x','0');origin.set('y','0');anchor.append(origin)
    for axis in ('H','V'):
        pos=OxmlElement('wp:position'+axis);pos.set('relativeFrom','page')
        offset=OxmlElement('wp:posOffset');offset.text='0';pos.append(offset);anchor.append(pos)
    anchor.append(deepcopy(inline.extent));anchor.append(OxmlElement('wp:wrapNone'))
    for child in list(inline)[1:]:anchor.append(deepcopy(child))
    inline.getparent().replace(inline,anchor)
    anchor.find(qn('wp:docPr')).set('descr','浅蓝航空主题背景')


def folio(p):
    para(p,12);p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    f=xml(p._p,'w:fldSimple',instr=' PAGE ')
    r=run(p,'1',9.5,muted=True);f.append(r._r)


def _figure_png(key):
    from .course_reports import FIGURE_SOURCE, SOURCE, WORK, VECTOR_FIGURES, figure_pdf
    svg=FIGURE_SOURCE/f'{key}.svg'
    vector=figure_pdf(key,print_ready=True)
    suffix='-vector.png' if key in VECTOR_FIGURES else '-source.png'
    out=WORK/'word-figures'/f'{key}{suffix}'
    if not out.exists() or out.stat().st_mtime<max(svg.stat().st_mtime,vector.stat().st_mtime):
        out.parent.mkdir(parents=True,exist_ok=True)
        if key not in VECTOR_FIGURES:
            root=ET.parse(svg).getroot()
            images=[node for node in root.iter() if node.tag.rsplit('}',1)[-1]=='image']
            href=images[0].get('href') or images[0].get('{http://www.w3.org/1999/xlink}href','') if len(images)==1 else ''
            prefix='data:image/png;base64,'
            if not href.startswith(prefix):raise ValueError(f'Missing source PNG in {svg.name}')
            out.write_bytes(base64.b64decode(href[len(prefix):],validate=True))
        else:
            with fitz.open(vector) as pdf:
                scale=1800/pdf[0].rect.width
                pdf[0].get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).save(out)
    return out


def table(doc,b,*,single_column=False,compact=False):
    from .course_reports import COLUMN, FULL, split_caption, table_widths
    cap=b['caption'];match=re.match(r'(表[A-Z\d]+\.\d+)\s*(.*)',cap)
    code,note=(match[1],match[2]) if match else ('',cap)
    title,tail=split_caption(note)
    if b.get('continuation'):title+='（续）';tail=''
    roomy=b.get('wide_readable',False) and compact
    caption=para(doc.add_paragraph(style='Caption'),14,5 if compact else 6,3)
    caption.paragraph_format.keep_with_next=True
    run(caption,' '.join(filter(None,(code,title))),9.8 if roomy else 9.2 if compact else 10,heading=True)
    source_rows=b['rows']
    if b.get('wide') and not b.get('native_grid'):
        headers=source_rows[0]
        rows=[[headers[0],'；'.join(f'{h}：{v}' for h,v in zip(headers[1:],row[1:]))] for row in source_rows[1:]]
        rows=[['记录','指标与数值'],*rows]
        widths=[48,COLUMN-48]
    else:
        rows=source_rows
        widths=table_widths(rows,wide=False,compact=compact,available=FULL if single_column else COLUMN)
    tab=doc.add_table(rows=len(rows),cols=len(rows[0]));tab.autofit=False
    tab.alignment=WD_TABLE_ALIGNMENT.CENTER
    pad=1.3 if roomy else 1.0 if compact else 2.0
    pads=[(0 if i==0 else pad,0 if i==len(widths)-1 else pad) for i in range(len(widths))]
    for col,w,(l,r) in zip(tab.columns,widths,pads): col.width=Pt(w+l+r)
    borders=xml(tab._tbl.tblPr,'w:tblBorders')
    for edge in ('top','bottom','insideH'):
        xml(borders,'w:'+edge,val='single',sz=4 if edge!='insideH' else 2,color='A3BFCD' if edge!='insideH' else 'DDEDF2')
    for ri,row in enumerate(rows):
        trpr=tab.rows[ri]._tr.get_or_add_trPr()
        xml(trpr,'w:cantSplit')
        if ri==0:xml(trpr,'w:tblHeader',val=1)
        for ci,(cell,value,(l,r)) in enumerate(zip(tab.rows[ri].cells,row,pads)):
            cell.width=Pt(widths[ci]+l+r)
            cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p=para(cell.paragraphs[0],10.7 if roomy else 8.7 if compact else 12.2)
            p.alignment=WD_ALIGN_PARAGRAPH.CENTER if compact or single_column or ri==0 else WD_ALIGN_PARAGRAPH.LEFT
            run(p,str(value),8.3 if roomy else 7.3 if compact else 9.5,heading=ri==0)
            margins=xml(cell._tc.get_or_add_tcPr(),'w:tcMar')
            for side,x in (('top',0),('left',l),('bottom',0),('right',r)):
                xml(margins,'w:'+side,w=round(x*20),type='dxa')
            if ri==0 or ri%2==0:xml(cell._tc.get_or_add_tcPr(),'w:shd',fill='DDEDF2' if ri==0 else 'F2F7F9')
    if tail:run(para(doc.add_paragraph(),11.2 if roomy else 10.0 if compact else 13.5,4 if roomy else 3 if compact else 5,6 if roomy else 5 if compact else 8),tail,8.5 if roomy else 8.0 if compact else 9.5,muted=True)
    else:para(doc.add_paragraph(),4 if roomy else 3 if compact else 6)
    return caption


def unit(doc,b,*,report_key=None,single_column=False):
    from .course_reports import COLUMN, FULL, HEADINGS, figure_width, heading_label, split_caption
    kind=b['kind']
    if kind in HEADINGS:
        major=kind=='chapter'
        chapter_size=14 if report_key=='01' and major else 19
        p=para(doc.add_paragraph(style='Heading 1' if major else 'Heading 2'),
               (20 if report_key=='01' else 27) if major else 18,6 if major else 10,
               15 if report_key=='01' and major else (23 if major else 6))
        p.paragraph_format.keep_with_next=True
        if major:rule(p,8)
        if not major:
            p.paragraph_format.tab_stops.add_tab_stop(Pt(38.75))
        label=heading_label(b).replace(' ','　' if major else '\t',1)
        run(p,label,chapter_size if major else 12.5,heading=True)
        mark(p,b['anchor'],int(b['anchor'][1:])+1)
    elif kind=='paragraph':
        p=para(doc.add_paragraph(),17.6,0,5,22,justify=True)
        run(p,b['text'],11)
    elif kind=='reference':
        p=para(doc.add_paragraph(),15.5,0,6,-17)
        p.paragraph_format.left_indent=Pt(17)
        run(p,b['text'],10.5)
    elif kind=='table':p=table(doc,b,single_column=single_column,compact=b.get('compact_table',False))
    elif kind=='figure':
        p=para(doc.add_paragraph(),13,6)
        p.paragraph_format.line_spacing=1.0
        p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.keep_with_next=True
        img=p.add_run().add_picture(str(_figure_png(b['id'])),width=Pt(figure_width(b,available=FULL if single_column else COLUMN,native=True)))
        img._inline.docPr.set('descr',b['id'])
        title,note=split_caption(b['caption'])
        c=para(doc.add_paragraph(style='Caption'),14,3,7 if not note else 0)
        run(c,b['number']+' '+title,10,heading=True)
        if note:
            c.paragraph_format.keep_with_next=True
            run(para(doc.add_paragraph(),13.5,2,8),note,9.5,muted=True)
    else:raise ValueError(kind)
    return p


def word(result, report, pages):
    from .course_reports import FULL, COLUMN, COLUMN_GAP, WIDTH, HEIGHT, HEADINGS, SOURCE, heading_label
    doc=Document();doc.core_properties.title=report['title'];doc.core_properties.author=''
    doc.core_properties.subject='可编辑正文与表格｜图表单独插入'
    doc.styles['Normal'].font.name='Times New Roman';doc.styles['Normal'].font.size=Pt(11)
    normal_fonts=doc.styles['Normal']._element.rPr.rFonts
    normal_fonts.set(qn('w:eastAsia'),'SimSun')
    for name in ('Heading 1','Heading 2','Caption'):
        style=doc.styles[name];style.font.name='Arial'
        style_fonts=style._element.get_or_add_rPr().rFonts
        style_fonts.set(qn('w:eastAsia'),'SimHei')
    xml(doc.settings.element,'w:doNotAutoCompressPictures')
    sect=doc.sections[0];sect.page_width=Pt(WIDTH);sect.page_height=Pt(HEIGHT)
    sect.left_margin=sect.right_margin=Pt(52);sect.top_margin=Pt(63);sect.bottom_margin=Pt(60)
    sect.header_distance=Pt(29);sect.footer_distance=Pt(27)
    sect.different_first_page_header_footer=True
    folio(sect.footer.paragraphs[0])
    from .course_reports import cover_source
    from src.project_paths import ROOT
    page_background(sect,ROOT/'封面封底'/'背景.png')
    cover(doc,cover_source(report['key'],'front',report.get('cover_mode','local')))
    def front(title):
        p=para(doc.add_paragraph(),13,6,8);p.paragraph_format.page_break_before=True
        run(p,report['title'],10,muted=True)
        p=para(doc.add_paragraph(),27,0,22);rule(p,7)
        run(p,title,22,heading=True)
        return p
    mark(front('摘　要'),'abstract',0)
    for text in report['abstract'][:-1]:
        run(para(doc.add_paragraph(),20.5,0,9,23,justify=True),text,11.5)
    highlights=doc.add_table(rows=1,cols=3)
    highlights.autofit=False
    edges=xml(highlights._tbl.tblPr,'w:tblBorders')
    for edge in ('top','bottom'):
        xml(edges,'w:'+edge,val='single',sz=5,color='A3BFCD')
    for i,cell in enumerate(highlights.rows[0].cells):
        value,label=report['highlights'][2*i:2*i+2]
        metric=run(para(cell.paragraphs[0],22,9,2),value,17,heading=True)
        metric.font.color.rgb=RGBColor.from_string('086C73')
        run(para(cell.add_paragraph(),14,0,9),label,9.5,heading=True)
    p=para(doc.add_paragraph(),16,12)
    run(p,'关键词　',10.5,heading=True);run(p,report['abstract'][-1],10.5)
    front('目　录')
    contents(doc.add_paragraph(),'abstract','摘要',2,True)
    for page_no,page in enumerate(pages,4):
        blocks=page.get('wide',[]) if 'wide' in page else [b for column in page.get('columns',[]) for b in column]
        for b in blocks:
            if b['kind'] in HEADINGS:contents(doc.add_paragraph(),b['anchor'],heading_label(b),page_no,b['kind']=='chapter')
    body=doc.add_section(WD_SECTION.NEW_PAGE)
    para(doc.paragraphs[-1],1)
    body.different_first_page_header_footer=False
    body.header.is_linked_to_previous=False
    head=body.header.paragraphs[0];head.style='Normal'
    para(head,11);rule(head,5)
    head.paragraph_format.tab_stops.add_tab_stop(Pt(FULL),WD_TAB_ALIGNMENT.RIGHT)
    run(head,report['title']+'\t商务数据分析与应用',8.5,muted=True)
    page_background(body,ROOT/'封面封底'/'背景.png')
    cols=body._sectPr.find(qn('w:cols'))
    if cols is None:cols=xml(body._sectPr,'w:cols')
    cols.set(qn('w:num'),'2');cols.set(qn('w:space'),str(round(COLUMN_GAP*20)));cols.set(qn('w:equalWidth'),'1')
    active_single=False
    previous_block=previous_para=None
    previous_single=None
    seen_chapter=False
    for page in pages:
        single=page.get('single_column',False)
        changed_section=single!=active_single
        if changed_section:
            section=doc.add_section(WD_SECTION.NEW_PAGE)
            cols=section._sectPr.find(qn('w:cols'))
            if cols is None:cols=xml(section._sectPr,'w:cols')
            cols.set(qn('w:num'),'1' if single else '2')
            cols.set(qn('w:space'),str(round(COLUMN_GAP*20)))
            cols.set(qn('w:equalWidth'),'1')
            active_single=single
        if 'wide' in page:
            groups=[page['wide']]
        elif not single and len(page.get('columns',[]))==2:
            # Preserve the measured left/right column split. Flattening both
            # columns into one stream makes Word fit both into the first column,
            # leaving the opposite side conspicuously empty in shorter pages.
            groups=[page['columns'][0],page['columns'][1]]
        else:
            groups=[b for column in page.get('columns',[]) for b in column]
            groups=[groups]
        for group_index,blocks in enumerate(groups):
            if group_index:
                p=para(doc.add_paragraph(),1)
                p.add_run().add_break(WD_BREAK.COLUMN)
            for b in blocks:
                # Keep the final Chapter 3 explanation with its concluding chart
                # so the next chapter can continue in the adjacent column.
                if (b['kind']=='figure' and b.get('id')=='01-16'
                        and previous_block is not None and previous_block['kind']=='paragraph'
                        and previous_single==single):
                    previous_para.paragraph_format.keep_with_next=True
                p=unit(doc,b,report_key=report.get('key'),single_column=single)
                if b.get('page_start'):
                    p.paragraph_format.page_break_before=True
                if b['kind']=='chapter':
                    # The first chapter follows the body section break. Every later
                    # major chapter begins on a fresh page; a section change already
                    # starts a new page, so do not add a second break in that case.
                    p.paragraph_format.page_break_before=seen_chapter and not changed_section
                    seen_chapter=True
                previous_block,previous_para,previous_single=b,p,single
    back=doc.add_section(WD_SECTION.NEW_PAGE)
    para(doc.paragraphs[-1],1)
    back.header.is_linked_to_previous=False;back.footer.is_linked_to_previous=False
    cover(doc,cover_source(report['key'],'back',report.get('cover_mode','local')))
    result.parent.mkdir(parents=True,exist_ok=True);doc.save(result)
    import win32com.client
    app=win32com.client.DispatchEx('Word.Application');app.DisplayAlerts=0;app.Visible=False
    try:
        opened=app.Documents.Open(str(result),ReadOnly=False,AddToRecentFiles=False,Visible=False)
        try:
            opened.Fields.Update();opened.Save()
        finally:opened.Close(False)
        from src.word_fonts import embed_fonts
        embed_fonts(result, app)
    finally:app.Quit()

