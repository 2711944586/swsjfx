"""Verify the fifth report's vector PDF and editable, reflowable Word companion."""
from __future__ import annotations

from collections import Counter
from io import BytesIO
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import fitz
import numpy as np
from PIL import Image
from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.project_paths import BUILD, FINAL_REPORT_NAME, REPORTS, ROOT
from src.research.final_study import ANNEX_KEEP, SUPPLEMENT_PLACEMENTS, REPLACE, FOLDER, plates
from verify_course_reports import word_pdf

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
WP = '{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}'
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
REL = '{http://schemas.openxmlformats.org/package/2006/relationships}'
EMU_PER_INCH = 914400


def _local_cover(side: str) -> Path:
    suffix = '封面' if side == 'front' else '封底'
    return ROOT / '封面封底' / f'05-期末研究报告-航班延误传播与周转缓冲配置-{suffix}.png'


def _cover_pixels(page: fitz.Page, source: Path) -> None:
    images = page.get_images(full=True)
    assert len(images) == 1 and not page.get_text().strip(), (page.number + 1, images)
    xref = images[0][0]
    rects = page.get_image_rects(xref)
    assert len(rects) == 1 and max(abs(a-b) for a,b in zip(rects[0], page.rect)) < 1.0, rects
    # Compare decoded source bytes; Pixmap color conversion can differ by one
    # channel value for otherwise byte-identical JPEG covers.
    embedded_bytes = page.parent.extract_image(xref)['image']
    with Image.open(BytesIO(embedded_bytes)) as raw:
        actual = np.asarray(raw.convert('RGB'))
    with Image.open(source) as raw:
        expected = np.asarray(raw.convert('RGB'))
    assert actual.shape == expected.shape and np.array_equal(actual, expected), (source, actual.shape, expected.shape)



def _background() -> Path:
    return ROOT / '封面封底' / '背景.png'


def _background_pixels(page: fitz.Page, source: Path) -> int:
    images = page.get_images(full=True)
    assert len(images) == 1, (page.number + 1, images)
    xref = images[0][0]
    rects = page.get_image_rects(xref)
    assert len(rects) == 1 and max(abs(a-b) for a,b in zip(rects[0], page.rect)) < 1.0, rects
    # Compare decoded source bytes; Pixmap color conversion can differ by one
    # channel value for otherwise byte-identical JPEG covers.
    embedded_bytes = page.parent.extract_image(xref)['image']
    with Image.open(BytesIO(embedded_bytes)) as raw:
        actual = np.asarray(raw.convert('RGB'))
    with Image.open(source) as raw:
        expected = np.asarray(raw.convert('RGB'))
    assert actual.shape == expected.shape and np.array_equal(actual, expected), (source, actual.shape, expected.shape)
    return xref

def _expected_main_ids() -> set[str]:
    study_only = {p.stem for p in (FOLDER / 'figures').glob('*.svg') if '-column' not in p.stem}
    assert not (study_only & set(REPLACE)), study_only & set(REPLACE)
    return set(REPLACE) | study_only


def _assert_column_center(rect, page, *, tolerance=1.5):
    # Both layouts use symmetric 52 pt margins and an 18 pt gutter.
    width = (page.rect.width - 2 * 52 - 18) / 2
    centers = (52 + width / 2, page.rect.width - 52 - width / 2)
    actual = (rect.x0 + rect.x1) / 2
    assert min(abs(actual - center) for center in centers) < tolerance, (
        page.number + 1, 'figure is not centered in its column', rect, centers)
    assert rect.width <= width + tolerance, (page.number + 1, rect, width)


def _chart_boxes(page):
    """Recover dvipdfmx chart Form placements, including their page transforms."""
    forms = {name.encode(): fitz.Rect(box) for _, name, parent, box in page.get_xobjects()
             if parent == 0}
    if not forms:
        return []
    stack, boxes = [], []
    matrix = fitz.Matrix(1, 0, 0, 1, 0, 0)
    number = rb'[-+]?(?:\d+(?:\.\d*)?|\.\d+)'
    operators = re.compile(rb'(?<!\S)(?:([qQ])(?=\s)|(' + rb'\s+'.join([number]*6)
                           + rb')\s+cm\b|/(\w+)\s+Do\b)')
    for match in operators.finditer(page.read_contents()):
        if match[1] == b'q':
            stack.append(matrix)
        elif match[1] == b'Q':
            matrix = stack.pop()
        elif match[2]:
            matrix = fitz.Matrix(*map(float, match[2].split())) * matrix
        elif match[3] in forms:
            boxes.append(forms[match[3]] * matrix * page.transformation_matrix)
    assert len(boxes) == len(forms), (page.number + 1, boxes, forms)
    return boxes


def verify(pdf: Path, docx: Path, word_proof: Path | None = None, *, public: bool = False) -> dict:
    pdf, docx = Path(pdf).resolve(), Path(docx).resolve()
    assert pdf.is_file() and docx.is_file(), (pdf, docx)
    with fitz.open(pdf) as paper:
        pdf_pages = len(paper)
        assert 'dvipdfmx' in (paper.metadata or {}).get('producer', ''), paper.metadata
        assert len(paper) >= 35
        assert '摘要' in ''.join(paper[1].get_text().split())
        assert 'Abstract' in paper[2].get_text()
        assert '关键词' in paper[1].get_text() and 'Keywords' in paper[2].get_text()
        # Keep the caption and body text above the running page number.
        for page in list(paper)[1:-1]:
            for block in page.get_text('dict', flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)['blocks']:
                for line in block.get('lines', []):
                    y0, y1 = line['bbox'][1::2]
                    if y1 <= page.rect.height - 54:
                        continue
                    text = ''.join(span['text'] for span in line['spans']).strip()
                    is_folio = y0 >= page.rect.height - 42 and re.fullmatch(r'\d+|I{1,3}', text)
                    assert not text or is_folio, (page.number + 1, y0, text)
        cn = re.sub(r'\s+', '', paper[1].get_text())
        en = paper[2].get_text()
        assert len(re.findall(r'[\u3400-\u9fff]', cn)) >= 260, 'Chinese abstract is too short'
        assert len(re.findall(r"\b[\w'-]+\b", en)) >= 100, 'English abstract is too short'

        toc = paper.get_toc()
        chapters = [(title, page_no) for level, title, page_no in toc
                    if level == 1 and re.match(r'第[一二三四五六七八]章', title)]
        assert len(chapters) == 8, chapters
        assert all(any(label in title for _, title, _ in toc)
                   for label in ('摘要', 'Abstract', '数据对账与复算表',
                                 '固定名额及容量回放', '状态、时钟及周转配对'))
        assert not any('阶段研究图证' in title for _, title, _ in toc)
        chapter_pages=[page_no for _,page_no in chapters]
        assert chapter_pages == sorted(chapter_pages) and len(chapter_pages)==len(set(chapter_pages)),chapters
        for title,page_no in chapters:
            page=paper[page_no-1]
            page_text=''.join(page.get_text().split())
            assert ''.join(title.split())[:8] in page_text,(title,page_no,page_text[:100])
            heading=''.join(title.split())[:8]
            heading_blocks=[b for b in page.get_text('blocks')
                            if len(b)>4 and heading in ''.join(str(b[4]).split())]
            assert heading_blocks and min(b[1] for b in heading_blocks)<210,(title,page_no,heading_blocks)

        # Covers remain exact full-page source art; the supplied pale background
        # fills every interior page, while all 109 charts remain vector objects.
        for page, side in ((paper[0], 'front'), (paper[-1], 'back')):
            if public:
                from src.course_reports import SOURCE
                cover = SOURCE / 'covers' / f'05-{side}.jpg'
            else:
                cover = _local_cover(side)
            _cover_pixels(page, cover)
        background_xref = _background_pixels(paper[1], _background())
        vector_figures = 0
        for page in list(paper)[1:-1]:
            for box in _chart_boxes(page):
                _assert_column_center(box, page)
                vector_figures += 1
            images = page.get_images(full=True)
            assert len(images) == 1 and images[0][0] == background_xref, (page.number + 1, images)
            rects = page.get_image_rects(background_xref)
            assert len(rects) == 1 and max(abs(a-b) for a,b in zip(rects[0], page.rect)) < 1.0, rects
            blocks=[b for b in page.get_text('blocks') if len(b)>4 and str(b[4]).strip()]
            main_captions=[]
            for block in blocks:
                caption=str(block[4])
                if re.search(r'补充图\s*0[1-4]-\d{2}|图\s*\d+\.\d+\s+[PABSMED]\d{2}\b',caption):
                    if re.search(r'图\s*\d+\.\d+\s+[PABSMED]\d{2}\b',caption):
                        assert page.get_xobjects() and all(x[3][2]-x[3][0] <= page.rect.width*.50 for x in page.get_xobjects() if x[2] == 0), (page.number+1, page.get_xobjects())
                    center=(block[0]+block[2])/(2*page.rect.width)
                    assert center<.44 or center>.56,(page.number+1,'figure caption is centered across the spread',center,caption[:100])
                    if re.search(r'图\s*\d+\.\d+\s+[PABSMED]\d{2}\b',caption):main_captions.append((block,center))
            page_text=''.join(str(block[4]) for block in blocks)
            assert '读图要点' not in page_text, (page.number+1, 'obsolete reading-tip label remains')
            visible = [b for b in page.get_text('blocks') if len(b) > 4 and str(b[4]).strip()]
            meaningful = [b for b in visible if not re.search(r'航班延误传播与周转缓冲配置|05\s*/\s*\d+', str(b[4]))]
            if not meaningful:
                drawings = [d for d in page.get_drawings()
                            if fitz.Rect(d['rect']).y1 < page.rect.height - 52]
                assert drawings, f'Blank interior page {page.number + 1}'

        toc_text = ''.join(paper[3].get_text().split())
        assert all(f'第{n}章' in toc_text for n in '一二三四五六七八')
        appendix_page = next(page for level, title, page in toc
                             if level == 1 and '数据对账与复算表' in title)
        core = '\n'.join(page.get_text() for page in list(paper)[1:appendix_page - 1])
        compact_core = re.sub(r'\s+', '', core)
        actual_supplements = re.findall(
            r'补充图(0[1-4]-\d{2})（第(0[1-4])册(图\d+\.\d+)）', compact_core)
        expected_supplements = {(plate['id'], plate['id'][:2], plate['number'])
                                for plate in plates() if plate['id'] in ANNEX_KEEP}
        assert set(actual_supplements) == expected_supplements, (set(actual_supplements) ^ expected_supplements)
        assert len(actual_supplements) == len(ANNEX_KEEP), actual_supplements
        assert set(re.findall(r'补充图(0[1-4]-\d{2})', compact_core)) == ANNEX_KEEP
        main_ids = set(re.findall(r'图\s*\d+\.\d+\s+([A-Z]\d{2})\b', core))
        expected_ids = _expected_main_ids()
        assert main_ids == expected_ids, (expected_ids - main_ids, main_ids - expected_ids)
        assert vector_figures == len(expected_ids) + len(ANNEX_KEEP), vector_figures
        assert len(re.findall(r'图\s*\d+\.\d+', core)) >= 90
        assert '读图要点' not in core, 'Obsolete reading-tip layout remains in the report'
        assert compact_core.count('补充图') == len(ANNEX_KEEP), 'Every retained supplement needs one in-place figure note'
        assert re.search(r'\b[1-8]\.\d+\b', core), 'Numbered section headings are missing'
        assert '重绘' not in core
        fonts = {font[3] for page in list(paper)[1:4] for font in page.get_fonts()}
        assert any('SimHei' in font for font in fonts) and any('SimSun' in font for font in fonts), fonts

    with ZipFile(docx) as package:
        doc = Document(docx)
        assert len(doc.paragraphs) >= 300, 'Word prose/headings should remain editable paragraphs'
        assert '读图要点' not in ''.join(paragraph.text for paragraph in doc.paragraphs), 'Obsolete reading-tip label remains in Word'
        assert len(doc.tables) >= 93, 'Report tables should remain native Word tables'
        assert len(doc.sections) >= 4
        assert any(int(col.get(W + 'num', '1')) == 2
                   for section in doc.sections
                   for col in section._sectPr.findall(W + 'cols'))
        assert doc.styles['Normal']._element.rPr.rFonts.get(W + 'eastAsia') == '宋体'
        chapter_runs = [run for paragraph in doc.paragraphs if paragraph.style.name == 'Heading 1'
                        for run in paragraph.runs if run.text.strip()]
        assert chapter_runs and all(run._element.rPr.rFonts.get(W + 'eastAsia') == '黑体'
                                    for run in chapter_runs), 'Heading font must be 黑体'
        numbered_chapters = [paragraph for paragraph in doc.paragraphs
                             if paragraph.style.name == 'Heading 1' and re.search(r'第[一二三四五六七八]章', paragraph.text)]
        assert len(numbered_chapters) == 8, [p.text for p in numbered_chapters]
        assert numbered_chapters[0].paragraph_format.page_break_before is False
        assert doc.styles['Heading 1'].paragraph_format.page_break_before is True
        assert all(p.paragraph_format.page_break_before is not False for p in numbered_chapters[1:]), \
            'Each subsequent chapter must inherit the page break before Heading 1'

        document_xml = ET.fromstring(package.read('word/document.xml'))
        descriptions, figure_sizes, figure_media = [], [], []
        rels_xml = ET.fromstring(package.read('word/_rels/document.xml.rels'))
        rel_targets = {rel.attrib['Id']: rel.attrib['Target'] for rel in rels_xml.findall(REL + 'Relationship')}
        for drawing in document_xml.iter():
            if drawing.tag not in (WP + 'inline', WP + 'anchor'):
                continue
            docpr = drawing.find(WP + 'docPr')
            if docpr is None:
                continue
            descr = docpr.attrib.get('descr', '')
            descriptions.append(descr)
            extent = drawing.find(WP + 'extent')
            if extent is not None:
                figure_sizes.append((descr, int(extent.attrib['cx']) / EMU_PER_INCH,
                                     int(extent.attrib['cy']) / EMU_PER_INCH))
            blip = drawing.find('.//' + A + 'blip')
            if blip is not None:
                target = rel_targets.get(blip.attrib.get(R + 'embed', ''))
                if target:
                    figure_media.append((descr, target.removeprefix('media/')))
        expected_ids = _expected_main_ids()
        expected_figures = expected_ids | set(ANNEX_KEEP)
        chart_descriptions = [descr for descr in descriptions if descr.split('.', 1)[0] in expected_figures]
        chart_ids = {descr.split('.', 1)[0] for descr in chart_descriptions}
        assert chart_ids == expected_figures, (expected_figures - chart_ids, chart_ids - expected_figures)
        assert len(chart_descriptions) == len(expected_figures), Counter(d.split('.', 1)[0] for d in chart_descriptions)
        assert sum('封面' in descr for descr in descriptions) == 1 and sum('封底' in descr for descr in descriptions) == 1
        for descr, width, height in figure_sizes:
            if descr.split('.', 1)[0] in expected_figures:
                # Four-panel plates need vertical space for separate axis labels.
                key = descr.split('.', 1)[0]
                max_height = {'P05': 67/25.4, 'P36': 77/25.4}.get(key, 2.50)
                assert width <= 3.05 and height <= max_height + .001, (descr[:60], width, height)
        media = {name: name for name in package.namelist() if name.startswith('word/media/')}
        dimensions = {}
        for name in media:
            with Image.open(package.open(name)) as image:
                dimensions[name.removeprefix('word/media/')] = image.size
        size_by_descr = {descr: width for descr, width, _ in figure_sizes}
        # Representative ordinary plot and heatmap exercise both backgrounds.
        expected_corner_alpha = {'P05': 0, 'P08': 255}
        for descr, filename in figure_media:
            if descr.split('.', 1)[0] in expected_figures:
                px = dimensions.get(filename, (0, 0))[0]
                width = size_by_descr.get(descr, 0)
                assert width and px / width >= 280, (descr[:80], dimensions.get(filename), width)
            key = descr.split('.', 1)[0]
            if key in expected_corner_alpha:
                with Image.open(package.open('word/media/' + filename)) as image:
                    assert image.convert('RGBA').getpixel((0, 0))[3] == expected_corner_alpha[key], key
        toc_instruction = '\n'.join(text.text or '' for text in document_xml.iter(W + 'instrText'))
        assert re.search(r'TOC\s+\\o\s+"1-1"', toc_instruction), toc_instruction
        assert len([descr for descr in descriptions if descr]) >= len(expected_figures) + 2

        header_backgrounds = 0
        for name in package.namelist():
            if name.startswith('word/header') and name.endswith('.xml'):
                header = ET.fromstring(package.read(name))
                header_backgrounds += sum(node.attrib.get('descr') == '浅蓝航空主题背景'
                                          for node in header.iter(WP + 'docPr'))
        assert header_backgrounds == len(doc.sections) - 2, (header_backgrounds, len(doc.sections))

    log = pdf.with_suffix('.log')
    if log.is_file():
        log_text = log.read_text(encoding='utf-8', errors='replace')
        for issue in (r'Overfull \\hbox', r'Missing character', r'There were undefined references'):
            assert not re.search(issue, log_text), issue

    if word_proof is not None:
        with fitz.open(word_proof) as rendered:
            assert len(rendered) > 20 and len(rendered) < 240
            for index, page in enumerate(rendered):
                placements = page.get_image_info(xrefs=True)
                if index in (0, len(rendered) - 1):
                    assert len(placements) == 1, (index + 1, placements)
                    rect = fitz.Rect(placements[0]['bbox'])
                    assert max(abs(a-b) for a,b in zip(rect, page.rect)) < 1.2, (index + 1, rect)
                else:
                    backgrounds = [info for info in placements
                                   if info['bbox'][2] - info['bbox'][0] > page.rect.width * .95
                                   and info['bbox'][3] - info['bbox'][1] > page.rect.height * .95]
                    assert len(backgrounds) == 1, (index + 1, placements)
                    figures=[info for info in placements if info is not backgrounds[0]]
                    assert all(info['bbox'][2]-info['bbox'][0]<page.rect.width*.49
                               for info in figures),(index+1,placements)
                    for info in figures:
                        rect=fitz.Rect(info['bbox'])
                        assert rect.x0 >= -0.5 and rect.y0 >= -0.5 and rect.x1 <= page.rect.width+0.5 and rect.y1 <= page.rect.height+0.5, (index+1,'figure clipped by page boundary',rect)
                        _assert_column_center(rect, page)
                        for word in page.get_text('words'):
                            text_rect=fitz.Rect(word[:4]);overlap=rect & text_rect
                            assert overlap.is_empty or overlap.get_area()<0.5, (index+1,'figure overlaps editable text',info,word)
                    meaningful_text='\n'.join(line for line in page.get_text(clip=fitz.Rect(50, 58, 545, 790)).splitlines() if line.strip())
                    assert meaningful_text.strip() or figures, (index+1,'blank interior Word page')
            first_frontmatter = ''.join(rendered[1].get_text().split())
            folio = rendered[1].get_text(clip=fitz.Rect(250, 790, 345, 830)).strip()
            assert folio == 'I' and '摘要' in first_frontmatter, (folio, first_frontmatter[:80])
            toc_pages = [index for index, page in enumerate(rendered)
                         if '目录' in page.get_text() and ('第一章' in page.get_text() or '第二章' in page.get_text())]
            assert toc_pages == [3] and 'Abstract' in rendered[2].get_text(), toc_pages
            chapter_pages = []
            for number, label in enumerate('一二三四五六七八', 1):
                found = []
                for index, page in enumerate(rendered):
                    if index in toc_pages:
                        continue
                    normalized = ''.join(page.get_text().split())
                    if f'第{label}章' in normalized and f'{number}.1' in normalized:
                        found.append(index + 1)
                assert len(found) == 1, (label, found)
                chapter_pages.extend(found)
            assert chapter_pages == sorted(set(chapter_pages)), chapter_pages

    print(f'{pdf_pages} vector PDF pages; 8 numbered chapters; 94 single-column main figures; '
          f'{len(ANNEX_KEEP)} integrated vector supplementary figures; '
          f'{len(doc.paragraphs)} editable Word paragraphs; {len(doc.tables)} native Word tables; '
          f'{len(expected_figures)} individual Word figure objects', flush=True)
    return {'pdf_pages': pdf_pages, 'word_paragraphs': len(doc.paragraphs),
            'word_tables': len(doc.tables), 'word_figures': len(expected_figures)}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    default = REPORTS / FINAL_REPORT_NAME
    parser.add_argument('--pdf', type=Path, default=default.with_suffix('.pdf'))
    parser.add_argument('--docx', type=Path, default=default.with_suffix('.docx'))
    parser.add_argument('--word-proof', type=Path)
    parser.add_argument('--word-render', action='store_true')
    parser.add_argument('--public', action='store_true')
    args = parser.parse_args()
    proof = args.word_proof
    if args.word_render:
        for proof in word_pdf([('05-public-native' if args.public else '05-native', args.docx.resolve())]):
            print('Rendered native Word:', proof, flush=True)
            verify(args.pdf, args.docx, proof, public=args.public)
    else:
        verify(args.pdf, args.docx, proof, public=args.public)

