"""Shared Word layout helpers for the course reports."""

from copy import deepcopy

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from docx.table import Table
from docx.text.paragraph import Paragraph


PAGE_TEXT_WIDTH = Inches(6.35)


def _set_columns(section_properties, count):
    columns = section_properties.find(qn('w:cols'))
    if columns is None:
        columns = OxmlElement('w:cols')
        section_properties.append(columns)
    columns.set(qn('w:num'), str(count))
    columns.set(qn('w:space'), '397')


def _section_break(doc, columns):
    paragraph = OxmlElement('w:p')
    props = OxmlElement('w:pPr')
    section = deepcopy(doc.sections[-1]._sectPr)
    break_type = section.find(qn('w:type'))
    if break_type is None:
        break_type = OxmlElement('w:type')
        section.insert(0, break_type)
    break_type.set(qn('w:val'), 'continuous')
    _set_columns(section, columns)
    props.append(section)
    paragraph.append(props)
    return paragraph


def _is_figure(paragraph):
    return bool(paragraph._p.xpath('.//w:drawing | .//w:pict'))


def _wide_table(table):
    try:
        return len(table.columns) >= 3
    except (ValueError, IndexError):
        return False


def _format_table(table):
    count = len(table.columns)
    if count < 3:
        return
    weights = {
        3: (.22, .38, .40),
        4: (.15, .27, .27, .31),
        5: (.15, .19, .19, .21, .26),
        6: (.10, .10, .18, .19, .19, .24),
    }.get(count, tuple(1 / count for _ in range(count)))
    table.autofit = False
    for row_index, row in enumerate(table.rows):
        for col_index, cell in enumerate(row.cells):
            cell.width = PAGE_TEXT_WIDTH * weights[col_index]
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_after = Pt(2)
                for run in paragraph.runs:
                    run.font.size = Pt(8.5)
                    if row_index == 0:
                        run.font.bold = True
                        run.font.color.rgb = RGBColor(23, 50, 70)
            if row_index == 0:
                shading = OxmlElement('w:shd')
                shading.set(qn('w:fill'), 'E8F0EE')
                cell._tc.get_or_add_tcPr().append(shading)


def add_report_cover(doc, title, subtitle, snapshot):
    removable = []
    for paragraph in doc.paragraphs:
        if paragraph.style.name in {'Title', 'Subtitle', 'Date'} or '组员姓名、学号、专业班级及分工' in paragraph.text:
            removable.append(paragraph)
    for paragraph in removable:
        paragraph._element.getparent().remove(paragraph._element)

    anchor = next((p for p in doc.paragraphs if p.text.strip() == '摘要'), None)
    if anchor is None:
        raise ValueError('The report DOCX has no abstract heading for its cover break')

    lines = [
        ('商务数据分析与应用  /  课程期末研究报告', 10, True, (20, 100, 95)),
        (title, 25, True, (23, 50, 70)),
        (subtitle, 11, False, (75, 94, 101)),
        (f'证据快照  {snapshot}', 10, False, (89, 108, 115)),
    ]
    for text, size, bold, color in reversed(lines):
        paragraph = anchor.insert_paragraph_before()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_before = Pt(30 if size == 25 else 8)
        paragraph.paragraph_format.space_after = Pt(8)
        run = paragraph.add_run(text)
        run.font.name = 'Arial'
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = RGBColor(*color)
        run._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), '黑体' if bold else '宋体')

    table = doc.add_table(rows=4, cols=2)
    table.autofit = False
    labels = ('组员姓名', '学号', '专业班级', '工作占比')
    for row, label in zip(table.rows, labels):
        row.cells[0].text = label
        row.cells[1].text = '________________________________'
        row.cells[0].width = Inches(1.15)
        row.cells[1].width = Inches(4.85)
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_after = Pt(8)
    anchor._p.addprevious(table._tbl)
    spacer = anchor.insert_paragraph_before()
    spacer.paragraph_format.space_after = Pt(16)
    anchor.paragraph_format.page_break_before = True


def format_two_column_document(doc, start_heading):
    final_section = doc.sections[-1]._sectPr
    _set_columns(final_section, 2)

    start = next((p for p in doc.paragraphs if p.text.strip().startswith(start_heading)), None)
    if start is None:
        raise ValueError(f'Cannot locate the two-column body heading: {start_heading}')
    start._p.addprevious(_section_break(doc, 1))

    body = doc._element.body
    children = list(body)
    start_index = children.index(start._p)
    wide_blocks = []
    index = start_index + 1
    while index < len(children):
        child = children[index]
        if child.tag == qn('w:p'):
            paragraph = Paragraph(child, doc._body)
            if _is_figure(paragraph):
                last = child
                if index + 1 < len(children) and children[index + 1].tag == qn('w:p'):
                    caption = Paragraph(children[index + 1], doc._body)
                    if caption.text.strip() and ('Caption' in caption.style.name or 'Figure' in caption.style.name):
                        last = children[index + 1]
                        index += 1
                wide_blocks.append((child, last, None))
        elif child.tag == qn('w:tbl'):
            table = Table(child, doc._body)
            if _wide_table(table):
                _format_table(table)
                wide_blocks.append((child, child, table))
        index += 1

    for first, last, _table in reversed(wide_blocks):
        first.addprevious(_section_break(doc, 2))
        last.addnext(_section_break(doc, 1))

    for shape in doc.inline_shapes:
        if shape.width > PAGE_TEXT_WIDTH:
            ratio = PAGE_TEXT_WIDTH / shape.width
            shape.width = PAGE_TEXT_WIDTH
            shape.height = int(shape.height * ratio)

