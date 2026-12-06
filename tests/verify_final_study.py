"""Check the complete-study merge, raster-only Word companion and optional print proof."""
from io import BytesIO
from zipfile import ZipFile
import re

import fitz
from PIL import Image

from src.course_reports import SOURCE
from src.project_paths import REPORTS, FINAL_REPORT_NAME, BUILD
from src.research.final_study import GROUPS, REPLACE, plates
from verify_course_reports import compare, word_pdf


def verify(pdf, docx):
    with fitz.open(pdf) as paper, ZipFile(docx) as word:
        assert 'dvipdfmx' in paper.metadata['producer']
        toc = [row[1] for row in paper.get_toc()]
        assert len([title for title in toc if re.match(r'第[一二三四五六七八]章', title)]) == 8
        assert all(any(name in title for title in toc) for name in ('摘要', 'Abstract', '数据对账与复算表', '固定名额及容量回放', '阶段研究图证'))
        for p, side in [(paper[0], 'front'), (paper[-1], 'back')]:
            images = p.get_images(full=True)
            assert len(images) == 1 and not p.get_text().strip()
            assert paper.extract_image(images[0][0])['image'] == (SOURCE/'covers'/f'05-{side}.jpg').read_bytes()
        annex_index = next(i for level,title,i in paper.get_toc() if level==1 and '阶段研究图证' in title) - 1
        annex = list(paper)[annex_index:-1]
        assert not any(page.get_images() for page in annex)
        text = '\n'.join(page.get_text() for page in annex)
        for heading in GROUPS: assert heading in text
        assert '重绘' not in text
        normalized = re.sub(r'\s+', '', text)
        actual = set(re.findall(r'第(0[1-4])册(图\d+\.\d+)',normalized))
        assert actual == {(f['id'][:2],f['number']) for f in plates() if f['id'] not in REPLACE.values()}
        core = '\n'.join(page.get_text() for page in list(paper)[1:annex_index])
        assert all(re.search(r'图\s*\d+\.\d+\s+'+key+r'\b',core) for key in REPLACE)
        media = [entry for entry in word.namelist() if entry.startswith('word/media/')]
        assert len(media) == len(paper) and all(f.endswith('.png') for f in media)
        for f, page in zip(media,paper):
            image = Image.open(BytesIO(word.read(f)))
            assert max(abs(u-v*2.5) for u,v in zip(image.size,page.rect[2:])) < 2
        log=BUILD/'research/editorial/05.log'
        if log.exists():
            assert not re.search(r'Overfull \\[hv]box|There were undefined references',log.read_text(encoding='utf-8',errors='replace'))
        print(f'{len(paper)} XeLaTeX pages; 8 chapters, 6 appendices; all {len(plates())} supplied plates verified',flush=True)


if __name__ == '__main__':
    import sys
    base = REPORTS / FINAL_REPORT_NAME
    pdf, docx = base.with_suffix('.pdf'), base.with_suffix('.docx')
    verify(pdf, docx)
    if '--word-render' in sys.argv:
        for proof in word_pdf([('05',docx)]):
            print('Word print parity:',compare(pdf,proof),flush=True)
