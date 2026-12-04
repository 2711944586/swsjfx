"""Shared group roster and cover formatting for the course reports."""

from docx.shared import Cm, Pt, RGBColor


TEAM = (
    ('庄颂', '20241334', '信息 2402 班'),
    ('胡又仁', '20241389', '信息 2401 班'),
    ('范俊凯', '20241338', '信息 2401 班'),
)
TEAM_COLUMNS = ('姓名', '学号', '专业班级')
FINAL_TEAM_COLUMNS = (*TEAM_COLUMNS, '分工占比')
FINAL_TEAM_ROWS = tuple((*member, '待填写') for member in TEAM)


def add_team_table(doc, *, final=False):
    rows = (FINAL_TEAM_COLUMNS, *FINAL_TEAM_ROWS) if final else (TEAM_COLUMNS, *TEAM)
    widths = (2.6, 3.2, 4.3, 3.2) if final else (2.6, 3.2, 4.3)
    table = doc.add_table(rows=0, cols=len(widths))
    table.autofit = False
    for column, width in zip(table.columns, widths):
        column.width = Cm(width)
    for i, row in enumerate(rows):
        for cell, value, width in zip(table.add_row().cells, row, widths):
            cell.width = Cm(width)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(1 if not final else 4)
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.keep_with_next = i < len(rows) - 1
            r = p.add_run(value)
            r.bold = i == 0
            r.font.size = Pt(10 if not final else 11)
            if i == 0:
                r.font.color.rgb = RGBColor.from_string('14645F')
