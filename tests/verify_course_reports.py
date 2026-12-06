"""Verify report structure, exact graphic transforms and optional Word print parity."""
from io import BytesIO
from pathlib import Path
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
        expected_sizes={}
        links=set(); extents=[]; texts=[]
        for i,p in enumerate(paper):
            images=p.get_images(full=True)
            if i not in (0,len(paper)-1):
                assert not images, (pdf,i,images)
                texts.append(p.get_text()); assert len(p.get_text().strip())>12
            else:
                assert len(images)==1 and not p.get_text().strip()
            for link in p.get_links():
                if 'course-reports.html#' in link.get('uri',''):
                    links.add(link['uri'].split('#')[-1]);extents.append((i,tuple(link['from'])))
            expected_sizes[i+1]=(round(p.rect.width*3),round(p.rect.height*3))
        assert expected==links, (pdf,expected-links,links-expected)
        assert '重绘' not in ''.join(texts)
        assert any('SimHei' in f[3] for f in paper[1].get_fonts()) and any('SimSun' in f[3] for f in paper[1].get_fonts())
        media=[n for n in z.namelist() if n.startswith('word/media/')]
        assert len(media)==len(paper) and all(fn.endswith('.png') for fn in media)
        d=Document(docx);assert len(d.paragraphs)==len(paper)
        for i,p in enumerate(d.paragraphs,1):
            assert bool(p.paragraph_format.page_break_before)==(i>1)
            assert len(p._p.xpath('.//wp:anchor'))==1
        for i,fn in enumerate(media,1):
            assert max(abs(a-b) for a,b in zip(Image.open(BytesIO(z.read(fn))).size,expected_sizes[i]))<=1
    return len(media),len(extents)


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


def compare(pdf,proof):
    def raster(p):
        pm=p.get_pixmap(matrix=fitz.Matrix(1,1),alpha=False)
        return np.frombuffer(pm.samples,dtype=np.uint8).reshape(pm.height,pm.width,3).astype(np.int16)
    with fitz.open(pdf) as expected, fitz.open(proof) as actual:
        assert len(actual)==len(expected), (pdf,len(actual),len(expected))
        means=[]; bad=[]
        for i,(p,q) in enumerate(zip(expected,actual),1):
            a,b=raster(p),raster(q);assert a.shape==b.shape
            # Suppress the small antialiasing difference from Word’s raster printer.
            blur=lambda v: np.asarray(Image.fromarray(v.astype('uint8')).filter(ImageFilter.GaussianBlur(.7))).astype(np.int16)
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
        for (key,base),proof in zip(jobs,word_pdf([(key,base.with_suffix('.docx')) for key,base in jobs])):
            print(key,'Word print parity',compare(base.with_suffix('.pdf'),proof),flush=True)
