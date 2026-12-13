"""Verify vector PDF layout and native/editable Word report structure."""
from base64 import b64decode
from io import BytesIO
import re
import json
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import fitz
import numpy as np
from PIL import Image, ImageFilter
from docx import Document

from src.course_reports import (FIGURE_SOURCE, VECTOR_FIGURES, WORK, SOURCE, cover_source, units)
from src.project_paths import REPORTS, LAB_REPORT_NAMES, ROOT


def _svg_png(key):
    root=ET.parse(FIGURE_SOURCE/f'{key}.svg').getroot()
    images=[node for node in root.iter() if node.tag.rsplit('}',1)[-1]=='image']
    if key in VECTOR_FIGURES:
        assert not images,key
        return None
    assert len(images)==1,key
    href=images[0].get('href') or images[0].get('{http://www.w3.org/1999/xlink}href','')
    prefix='data:image/png;base64,'
    assert href.startswith(prefix),key
    return b64decode(href[len(prefix):],validate=True)


def inspect(key, pdf, docx, *, public=False):
    report=json.loads((SOURCE/f'{key}.json').read_text(encoding='utf-8'))
    expected={f['id'] for f in report['body'] if f['kind']=='figure'}
    wide_figures={b['id']:bool(b.get('wide')) for b in units(report) if b['kind']=='figure'}
    mode='public' if public else 'local'
    with fitz.open(pdf) as paper, ZipFile(docx) as z:
        assert 'dvipdfmx' in paper.metadata['producer'],pdf
        assert '摘要' in ''.join(paper[1].get_text().split())
        assert '目录' in ''.join(paper[2].get_text().split())
        assert len(paper[2].get_links())>=9
        assert '1.1' in paper[2].get_text(), 'numbered second-level headings missing from contents'
        links=set(); extents=[]; texts=[]; chart_pixels={}
        for i,page in enumerate(paper):
            chart_links=[link for link in page.get_links() if 'course-reports.html#' in link.get('uri','')]
            ids=[link['uri'].split('#')[-1] for link in chart_links]
            links.update(ids);extents.extend((i,tuple(link['from'])) for link in chart_links)
            expected_rasters=sum(chart_id not in VECTOR_FIGURES for chart_id in ids)
            images=page.get_images(full=True)
            if i not in (0,len(paper)-1):
                image_info=page.get_image_info(xrefs=True)
                background_info=[info for info in image_info
                                 if info['bbox'][2]-info['bbox'][0]>=page.rect.width*.95
                                 and info['bbox'][3]-info['bbox'][1]>=page.rect.height*.95]
                background_count=1
                assert len(background_info)==background_count,(pdf,i,'page background',background_info)
                chart_info=[info for info in image_info if info not in background_info]
                assert len(images)==expected_rasters+background_count,(pdf,i,ids,images)
                texts.append(page.get_text());assert len(page.get_text().strip())>12
                assert len(chart_info)==expected_rasters,(pdf,i,chart_info)
                for info in chart_info:
                    rect=fitz.Rect(info['bbox'])
                    matched=[chart_id for chart_id,link in zip(ids,chart_links) if rect.intersects(fitz.Rect(link['from']))]
                    assert len(matched)==1,(pdf,i,rect,chart_links)
                    is_wide=wide_figures.get(matched[0],False)
                    assert rect.width < page.rect.width*(.90 if is_wide else .46),(pdf,i,'chart width does not match its column layout',matched,rect)
                    if is_wide:assert rect.width>=page.rect.width*.46,(pdf,i,'full-width chart unexpectedly narrow',matched,rect)
                    assert info['width']>=950,(pdf,i,info)
                    dpi=info['width']/(rect.width/72)
                    assert dpi>=135,(pdf,i,round(dpi,1))
                    chart_pixels.setdefault(ids[0] if len(ids)==1 else f'page-{i}',[]).append(info['width'])
            else:
                assert len(images)==1 and not page.get_text().strip()
                side='front' if i==0 else 'back'
                source=cover_source(key,side,mode)
                xref=images[0][0]
                if source.suffix.lower() in ('.jpg','.jpeg'):
                    # Preserve the sanitized JPEG payload byte-for-byte; two
                    # decoders can round DCT pixels differently after embedding.
                    assert paper.extract_image(xref)['image']==source.read_bytes(),(pdf,side,'cover JPEG changed')
                else:
                    embedded=fitz.Pixmap(paper,xref)
                    with Image.open(source) as raw: art=np.asarray(raw.convert('RGB'))
                    pixels=np.frombuffer(embedded.samples,dtype=np.uint8).reshape(embedded.height,embedded.width,embedded.n)[:,:,:3]
                    assert pixels.shape==art.shape and np.array_equal(pixels,art),(pdf,side,'cover pixels changed')
                rects=page.get_image_rects(xref)
                assert len(rects)==1 and abs(rects[0].width-page.rect.width)<1 and abs(rects[0].height-page.rect.height)<1,(pdf,side,rects)
                assert abs(rects[0].x0)<1 and abs(rects[0].y0)<1,(pdf,side,rects)
        assert expected==links,(pdf,expected-links,links-expected)
        assert '重绘' not in ''.join(texts)
        assert any('SimHei' in f[3] for f in paper[1].get_fonts()) and any('SimSun' in f[3] for f in paper[1].get_fonts())
        toc=paper.get_toc()
        chapter_rows=[row for row in toc if row[0]==1 and row[1].startswith(('第一章','第二章','第三章','第四章','第五章','附录A','参考文献'))]
        assert len(chapter_rows)>=6
        for _,label,page_no in chapter_rows:
            if label=='参考文献':continue
            page_text=''.join(paper[page_no-1].get_text().split())
            assert ''.join(label.split())[:8] in page_text,(pdf,label,page_no)
        chapter_pages=[page_no for _,label,page_no in chapter_rows]
        assert len(chapter_pages)==len(set(chapter_pages)),(pdf,chapter_rows)
        numbered=[p for label,p in ((label,page_no) for _,label,page_no in chapter_rows) if label.startswith(('第一章','第二章','第三章','第四章','第五章'))]
        assert len(numbered)>=4 and all(b>a for a,b in zip(numbered,numbered[1:])),(pdf,numbered)
        for _,label,page_no in chapter_rows:
            page=paper[page_no-1]
            normalized=''.join(label.split())[:8]
            matches=[fitz.Rect(block[:4]) for block in page.get_text('blocks')
                     if normalized in ''.join(str(block[4]).split())]
            assert matches and min(rect.y0 for rect in matches)<220,(pdf,label,page_no,matches)
        hanging='，。；：？！、（）【】《》“”‘’'
        for page in paper[3:-1]:
            for block in page.get_text('rawdict')['blocks']:
                for line in block.get('lines',()):
                    for span in line['spans']:
                        for char in span['chars']:
                            x0,y0,x1,_=char['bbox']
                            if not char['c'].strip() or not 48<y0<page.rect.height-42:continue
                            margin=51-(span['size'] if char['c'] in hanging else 0)
                            assert margin<=x0<=x1<=page.rect.width-margin,(pdf,page.number+1,char)
        media=[n for n in z.namelist() if n.startswith('word/media/')]
        assert len(media)==len(expected)+3
        assert sum(name.endswith('.png') for name in media)==len(expected)+(2 if mode=='local' else 0)+1
        assert sum(name.endswith(('.jpg','.jpeg')) for name in media)==(0 if mode=='local' else 2)
        background=(ROOT/'封面封底'/'背景.png').read_bytes()
        assert any(z.read(name)==background for name in media)
        header_backgrounds=0
        for name in z.namelist():
            if name.startswith('word/header') and name.endswith('.xml'):
                header=ET.fromstring(z.read(name))
                header_backgrounds += sum(node.attrib.get('descr')=='浅蓝航空主题背景'
                                          for node in header.iter('{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}docPr'))
        assert header_backgrounds>=2,header_backgrounds
        d=Document(docx)
        assert len(d.inline_shapes)==len(expected)
        assert {shape._inline.docPr.get('descr') for shape in d.inline_shapes}==expected
        assert len(d.element.xpath('.//wp:anchor'))==2 and d.tables
        assert any(c.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}num')=='2' for c in d.element.xpath('.//w:cols'))
        document_xml=z.read('word/document.xml').decode('utf-8')
        paragraphs={p.text for p in d.paragraphs if p.text}
        assert all(b['text'] in paragraphs for b in report['body'] if b['kind']=='paragraph')
        east='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia'
        faces={r.get(east) for r in [*d.element.xpath('.//w:rFonts'),*d.styles.element.xpath('.//w:rFonts')]}
        assert faces & {'SimHei','黑体'} and faces & {'SimSun','宋体'}
        assert len(d.element.xpath('.//w:hyperlink'))>=9
        assert document_xml.count('PAGEREF')>=sum(b['kind'] in {'chapter','heading','section'} for b in report['body'])
        assert 'PAGE' in z.read('word/footer1.xml').decode('utf-8')
        for side in ('front','back'):
            cover=cover_source(key,side,mode)
            assert any(z.read(name)==cover.read_bytes() for name in media),(docx,side,cover)
        for shape in d.inline_shapes:
            ident=shape._inline.docPr.get('descr')
            if ident in VECTOR_FIGURES:
                assert shape.width>0 and shape.height>0
                continue
            rel=shape._inline.graphic.graphicData.pic.blipFill.blip.embed
            image=d.part.related_parts[rel].blob
            assert image==_svg_png(ident),(docx,ident,'Word must use exact source pixels from its SVG')
        assert len(d.sections)>=3
        return len(paper),len(extents),len(d.inline_shapes)


def word_pdf(doc_paths):
    import win32com.client
    dest=WORK/'word-proof';dest.mkdir(parents=True,exist_ok=True)
    app=win32com.client.DispatchEx('Word.Application');app.DisplayAlerts=0
    try:
        for key,path in doc_paths:
            d=app.Documents.Open(str(path),ReadOnly=True,AddToRecentFiles=False,Visible=False)
            try:
                target=dest/f'{key}.pdf'
                if target.exists():target.unlink()
                d.ExportAsFixedFormat(str(target),17)
                yield target
            finally:d.Close(False)
    finally:app.Quit()


def compare_native(pdf, proof):
    """Verify flowing native Word output without imposing PDF page parity."""
    with fitz.open(pdf) as paper, fitz.open(proof) as word:
        report_key=next(key for key in ('01','02','03','04') if key in pdf.name[:2])
        report=json.loads((SOURCE/f'{report_key}.json').read_text(encoding='utf-8'))
        expected={b['id'] for b in report['body'] if b['kind']=='figure'}
        assert len(word)>=4+sum(b['kind']=='chapter' for b in report['body']),(pdf,len(word))
        assert len(word.get_page_images(0))==1 and len(word.get_page_images(len(word)-1))==1
        assert all(not page.get_text().strip() for page in (word[0],word[-1]))
        for page in list(word)[1:-1]:
            infos=page.get_image_info(xrefs=True)
            backgrounds=[info for info in infos
                         if info['bbox'][2]-info['bbox'][0]>=page.rect.width*.95
                         and info['bbox'][3]-info['bbox'][1]>=page.rect.height*.95]
            assert len(backgrounds)==1,(pdf,page.number+1,backgrounds)
        body=[page for page in list(word)[3:-1]]
        images=[]
        for page in body:
            infos=page.get_image_info(xrefs=True)
            backgrounds=[info for info in infos
                         if info['bbox'][2]-info['bbox'][0]>=page.rect.width*.95
                         and info['bbox'][3]-info['bbox'][1]>=page.rect.height*.95]
            images.extend((page,info) for info in infos if info not in backgrounds)
        figure_order=[b['id'] for b in units(report) if b['kind']=='figure']
        wide_figures={b['id']:bool(b.get('wide')) for b in units(report) if b['kind']=='figure'}
        assert len(images)==len(expected),(pdf,len(images),len(expected))
        for ident,(page,info) in zip(figure_order,images):
            ratio=(info['bbox'][2]-info['bbox'][0])/page.rect.width
            assert info['width']>=500 and ratio<(.90 if wide_figures.get(ident) else .46),(pdf,ident,round(ratio,3))
            if wide_figures.get(ident):assert ratio>=.46,(pdf,ident,round(ratio,3))
        text=''.join(''.join(page.get_text().split()) for page in body)
        for block in report['body']:
            if block['kind']=='chapter':
                label=''.join((block.get('number','')+' '+block.get('title','')).split())
                assert label[:8] in text,(pdf,label)
        # The native Word file may reflow, but every major chapter heading
        # must occupy its own later page rather than continuing in the next column.
        chapter_blocks=[b for b in units(report) if b['kind']=='chapter']
        normalized_pages=[''.join(page.get_text().split()) for page in body]
        chapter_pages=[]
        for block in chapter_blocks:
            label=''.join((block.get('number','')+' '+block.get('title','')).split())[:8]
            matches=[i+1 for i,text in enumerate(normalized_pages) if label in text]
            assert len(matches)==1,(pdf,label,matches)
            chapter_pages.append(matches[0])
        assert all(b>a for a,b in zip(chapter_pages,chapter_pages[1:])),(pdf,chapter_pages)
        return len(paper),len(word),len(images)


def compare(pdf,proof):
    """Pixel parity for fixed-layout companions (the 05 report)."""
    def raster(p):
        pm=p.get_pixmap(matrix=fitz.Matrix(1,1),alpha=False)
        return np.frombuffer(pm.samples,dtype=np.uint8).reshape(pm.height,pm.width,3)
    def blur(v):
        return np.asarray(Image.fromarray(v).filter(ImageFilter.GaussianBlur(.7))).astype(np.int16)
    with fitz.open(pdf) as expected, fitz.open(proof) as actual:
        assert len(actual)==len(expected), (pdf,len(actual),len(expected))
        means=[]; bad=[]
        for i,(p,q) in enumerate(zip(expected,actual),1):
            a,b=raster(p),raster(q);assert a.shape==b.shape
            delta=np.abs(blur(a)-blur(b)).mean(axis=2);means.append(float(delta.mean()));bad.append(float((delta>44).mean()))
            r=q.get_image_info()[0]['bbox'];assert max(abs(u-v) for u,v in zip(r,q.rect))<.2
            assert means[-1]<6 and bad[-1]<.028,(i,means[-1],bad[-1])
    return round(max(means),3),round(max(bad),4)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--word-render',action='store_true');p.add_argument('--public',action='store_true');p.add_argument('--reports',nargs='+',default=['01','02','03','04']);a=p.parse_args()
    jobs=[(key,WORK/'public'/key if a.public else REPORTS/LAB_REPORT_NAMES[int(key)-1]) for key in a.reports]
    for key,base in jobs: print(key,inspect(key,base.with_suffix('.pdf'),base.with_suffix('.docx'),public=a.public),flush=True)
    if a.word_render:
        for (key,base),proof in zip(jobs,word_pdf([(key+'-native',base.with_suffix('.docx')) for key,base in jobs])):
            print(key,'Word reflow and figure check (PDF pages, Word pages, charts)',compare_native(base.with_suffix('.pdf'),proof),flush=True)
