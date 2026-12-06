"""Verify vector PDF layout and native/editable Word report structure."""
from collections import Counter
import re
import json
from zipfile import ZipFile

import fitz
import numpy as np
from PIL import Image, ImageFilter
from docx import Document

from src.course_reports import WORK, SOURCE
from src.project_paths import REPORTS, LAB_REPORT_NAMES


def inspect(key, pdf, docx):
    report=json.loads((SOURCE/f'{key}.json').read_text(encoding='utf-8'))
    expected={f['id'] for f in report['body'] if f['kind']=='figure'}
    with fitz.open(pdf) as paper, ZipFile(docx) as z:
        assert 'dvipdfmx' in paper.metadata['producer'],pdf
        assert '摘要' in ''.join(paper[1].get_text().split())
        assert '目录' in ''.join(paper[2].get_text().split())
        assert len(paper[2].get_links())>=9
        assert '1.1' in paper[2].get_text(), 'numbered second-level headings missing from contents'
        links=set(); extents=[]; texts=[]
        for i,p in enumerate(paper):
            images=p.get_images(full=True)
            if i not in (0,len(paper)-1):
                assert not images, (pdf,i,images)
                texts.append(p.get_text()); assert len(p.get_text().strip())>12
            else:
                assert len(images)==1 and not p.get_text().strip()
                side = 'front' if i == 0 else 'back'
                assert paper.extract_image(images[0][0])['image'] == (SOURCE/'covers'/f'{key}-{side}.jpg').read_bytes()
            for link in p.get_links():
                if 'course-reports.html#' in link.get('uri',''):
                    links.add(link['uri'].split('#')[-1]);extents.append((i,tuple(link['from'])))
        assert expected==links, (pdf,expected-links,links-expected)
        assert '重绘' not in ''.join(texts)
        assert any('SimHei' in f[3] for f in paper[1].get_fonts()) and any('SimSun' in f[3] for f in paper[1].get_fonts())
        toc = paper.get_toc()
        chapter_rows = [row for row in toc if row[0] == 1 and row[1].startswith(('第一章','第二章','第三章','第四章','第五章','附录A','参考文献'))]
        assert len(chapter_rows) >= 6
        chapter_pages = []
        for _, label, page_no in chapter_rows:
            if label == '参考文献':
                continue
            page_text = ''.join(paper[page_no-1].get_text().split())
            assert ''.join(label.split())[:8] in page_text, (pdf, label, page_no)
            chapter_pages.append(page_no)
        # Each numbered major chapter begins on a new page; TOC destinations are one-based.
        numbered = [p for label, p in ((label, page_no) for _, label, page_no in chapter_rows) if label.startswith(('第一章','第二章','第三章','第四章','第五章'))]
        assert len(numbered) >= 4 and all(b > a for a, b in zip(numbered, numbered[1:])), (pdf, numbered)
        # XeCJK hangs punctuation at the edges; the extracted box includes the
        # whole character cell, not just its ink. Do not allow text to follow it
        # into the margins. Check both edges against the 52 bp layout margins.
        hanging = '，。；：？！、（）【】《》“”‘’'
        for page in paper[3:-1]:
            for block in page.get_text('rawdict')['blocks']:
                for line in block.get('lines', ()):
                    for span in line['spans']:
                        for char in span['chars']:
                            x0,y0,x1,_ = char['bbox']
                            if not char['c'].strip() or not 48 < y0 < page.rect.height-42:
                                continue
                            margin = 51 - (span['size'] if char['c'] in hanging else 0)
                            assert margin <= x0 <= x1 <= page.rect.width-margin, (pdf, page.number+1, char)
        media=[n for n in z.namelist() if n.startswith('word/media/')]
        assert len(media)==len(expected)+2
        assert sum(name.endswith('.png') for name in media)==len(expected)
        assert sum(name.endswith(('.jpg','.jpeg')) for name in media)==2
        d=Document(docx)
        assert len(d.inline_shapes)==len(expected)
        assert {shape._inline.docPr.get('descr') for shape in d.inline_shapes}==expected
        assert len(d.element.xpath('.//wp:anchor'))==2 and d.tables
        document_xml=z.read('word/document.xml').decode('utf-8')
        paragraphs={p.text for p in d.paragraphs if p.text}
        assert all(p['text'] in paragraphs for p in report['body'] if p['kind']=='paragraph')
        faces={r.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia')
               for r in d.element.xpath('.//w:rFonts')}
        assert faces & {'SimHei','黑体'} and faces & {'SimSun','宋体'}
        assert len(d.element.xpath('.//w:hyperlink'))>=9
        assert document_xml.count('PAGEREF')>=sum(b['kind'] in {'chapter','heading','section'} for b in report['body'])
        assert 'PAGE' in z.read('word/footer1.xml').decode('utf-8')
        return len(paper),len(extents)


def word_pdf(doc_paths):
    import win32com.client
    dest=WORK/'word-proof';dest.mkdir(parents=True,exist_ok=True)
    app=win32com.client.DispatchEx('Word.Application');app.DisplayAlerts=0
    try:
        for key,path in doc_paths:
            d=app.Documents.Open(str(path),ReadOnly=True,AddToRecentFiles=False,Visible=False)
            try:
                target=dest/f'{key}.pdf';d.ExportAsFixedFormat(str(target),17)
                yield target
            finally:d.Close(False)
    finally:app.Quit()


def compare_native(pdf, proof):
    """Verify native Word has the same page content and chart placement as TeX."""
    def body(page, charts):
        # True SVG text is searchable in TeX but lives in the PNG in Word.
        region=fitz.Rect(0,51,page.rect.width,784)
        chars=(c for b in page.get_text('rawdict',clip=region)['blocks']
               for line in b.get('lines', ()) for span in line['spans'] for c in span['chars'])
        result=Counter()
        for c in chars:
            x0,y0,x1,y1=c['bbox']
            at=fitz.Point((x0+x1)/2,(y0+y1)/2)
            if not any(at in chart for chart in charts) and c['c'].isalnum():
                result[c['c']]+=1
        return result
    with fitz.open(pdf) as paper, fitz.open(proof) as word:
        assert len(paper)==len(word),(pdf,len(paper),len(word))
        max_top_delta=0.0
        for i,(p,q) in enumerate(zip(paper,word),1):
            images=q.get_image_info()
            if i in (1,len(paper)):
                assert len(images)==1 and not q.get_text().strip()
                assert max(abs(u-v) for u,v in zip(images[0]['bbox'],q.rect))<0.2
                continue
            reference=[link['from'] for link in p.get_links() if 'course-reports.html#' in link.get('uri','')]
            source_text,word_text=body(p,reference),body(q,())
            assert source_text==word_text,(pdf,i,source_text-word_text,word_text-source_text)
            assert len(reference)==len(images),(pdf,i)
            for a,img in zip(reference,images):
                b=fitz.Rect(img['bbox'])
                assert abs(a.width-b.width)<0.2 and abs(a.x0-b.x0)<0.2,(pdf,i,a,b)
                max_top_delta=max(max_top_delta,abs(a.y0-b.y0))
        assert max_top_delta<36,(pdf,max_top_delta)
        return len(paper),round(max_top_delta,2)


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
    for key,base in jobs: print(key,inspect(key,base.with_suffix('.pdf'),base.with_suffix('.docx')),flush=True)
    if a.word_render:
        for (key,base),proof in zip(jobs,word_pdf([(key+'-native',base.with_suffix('.docx')) for key,base in jobs])):
            print(key,'Word print parity (pages, maximum figure top difference in pt)',compare_native(base.with_suffix('.pdf'),proof),flush=True)
