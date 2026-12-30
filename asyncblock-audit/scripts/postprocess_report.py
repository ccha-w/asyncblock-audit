"""Post-process the Pandoc-generated report DOCX into a thesis-style document.

Requires python-docx (the DSH bundled Python has it). The script inserts a cover,
page setup, header/footer page numbers, a Word TOC field and styled tables.
"""

from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DOCX = ROOT / "docs" / "report" / "_report_raw.docx"

INK = RGBColor(0x14, 0x23, 0x1F)
MUTED = RGBColor(0x5D, 0x6E, 0x68)
TEAL = RGBColor(0x0C, 0x6C, 0x61)


def set_run_font(
    run,
    size: float,
    *,
    east: str = "宋体",
    ascii_font: str = "Times New Roman",
    bold: bool | None = None,
    color: RGBColor | None = None,
) -> None:
    run.font.name = ascii_font
    run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), east)


def set_style_font(
    style,
    size: float,
    *,
    east: str = "宋体",
    ascii_font: str = "Times New Roman",
    bold: bool | None = None,
    color: RGBColor | None = None,
) -> None:
    style.font.name = ascii_font
    style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    if color is not None:
        style.font.color.rgb = color
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)
    rfonts.set(qn("w:eastAsia"), east)
    rfonts.set(qn("w:cs"), ascii_font)


def add_field(paragraph, instruction: str, placeholder: str = "1") -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    begin.set(qn("w:dirty"), "true")
    run._r.append(begin)
    run = paragraph.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction} "
    run._r.append(instr)
    run = paragraph.add_run()
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    run._r.append(separate)
    paragraph.add_run(placeholder)
    run = paragraph.add_run()
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(end)


def shade_cell(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def shade_paragraph(paragraph, fill: str) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    p_pr.append(shd)


def add_paragraph_border(paragraph, color: str = "0C6C61", size: int = 10) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), color)
    borders.append(bottom)
    p_pr.append(borders)


def configure_styles(doc: Document) -> None:
    styles = doc.styles
    names = {style.name for style in styles}
    normal = styles["Normal"]
    set_style_font(normal, 10.5, color=INK)
    normal.paragraph_format.line_spacing = 1.3
    normal.paragraph_format.space_after = Pt(4)

    for name in ("Body Text", "First Paragraph"):
        if name in names:
            style = styles[name]
            set_style_font(style, 10.5, color=INK)
            pf = style.paragraph_format
            pf.line_spacing = 1.3
            pf.space_before = Pt(0)
            pf.space_after = Pt(4)
            pf.first_line_indent = Cm(0.74)
            pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    if "Compact" in names:
        style = styles["Compact"]
        set_style_font(style, 10.5, color=INK)
        style.paragraph_format.space_after = Pt(2)
        style.paragraph_format.line_spacing = 1.25

    for name, size in (("Heading 1", 18), ("Heading 2", 14), ("Heading 3", 12)):
        if name in names:
            style = styles[name]
            set_style_font(style, size, east="黑体", bold=False, color=INK)
            pf = style.paragraph_format
            pf.keep_with_next = True
            pf.space_before = Pt(16 if name == "Heading 1" else 12)
            pf.space_after = Pt(12 if name == "Heading 1" else 6)
            pf.line_spacing = 1.2
            if name == "Heading 1":
                pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
            else:
                pf.alignment = WD_ALIGN_PARAGRAPH.LEFT

    for name in ("Source Code",):
        if name in names:
            style = styles[name]
            set_style_font(
                style, 8.5, east="等线", ascii_font="Consolas", color=RGBColor(0x14, 0x2A, 0x25)
            )
            pf = style.paragraph_format
            pf.line_spacing = 1.0
            pf.space_before = Pt(3)
            pf.space_after = Pt(3)
            pf.left_indent = Cm(0.25)
            pf.keep_together = True

    if "Verbatim Char" in names:
        style = styles["Verbatim Char"]
        set_style_font(style, 9, east="等线", ascii_font="Consolas")

    for name in ("Image Caption", "Table Caption"):
        if name in names:
            style = styles[name]
            set_style_font(style, 9, east="宋体", bold=False, color=MUTED)
            style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            style.paragraph_format.first_line_indent = Cm(0)
            style.paragraph_format.space_before = Pt(3)
            style.paragraph_format.space_after = Pt(8)

    for name in ("TOC 1", "TOC 2", "TOC 3"):
        if name in names:
            style = styles[name]
            set_style_font(style, 10.5, east="宋体", color=INK)
            style.paragraph_format.line_spacing = 1.15


def configure_tables(doc: Document) -> None:
    for table in doc.tables:
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        # Allocate more horizontal room to content-heavy columns (paths,
        # project names, change descriptions) instead of equal-width columns.
        column_count = len(table.columns)
        if column_count >= 2:
            weights: list[float] = []
            for column_index in range(column_count):
                longest = max(
                    (
                        max(
                            (len(line) for line in row.cells[column_index].text.splitlines()),
                            default=0,
                        )
                        for row in table.rows
                    ),
                    default=0,
                )
                weights.append(max(4.0, min(float(longest), 36.0)))
            total_weight = sum(weights) or 1.0
            usable_width = Cm(15.7)
            for column_index, weight in enumerate(weights):
                width = int(usable_width * weight / total_weight)
                table.columns[column_index].width = width
                for row in table.rows:
                    row.cells[column_index].width = width
        table.autofit = False
        tbl_pr = table._tbl.tblPr
        # borders
        borders = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            element = OxmlElement(f"w:{edge}")
            element.set(qn("w:val"), "single")
            element.set(qn("w:sz"), "4")
            element.set(qn("w:space"), "0")
            element.set(qn("w:color"), "CFC9BA")
            borders.append(element)
        existing_borders = tbl_pr.find(qn("w:tblBorders"))
        if existing_borders is not None:
            tbl_pr.remove(existing_borders)
        tbl_pr.append(borders)
        width = OxmlElement("w:tblW")
        width.set(qn("w:w"), "5000")
        width.set(qn("w:type"), "pct")
        existing_width = tbl_pr.find(qn("w:tblW"))
        if existing_width is not None:
            tbl_pr.remove(existing_width)
        tbl_pr.append(width)
        for row_index, row in enumerate(table.rows):
            # repeat header row across pages
            tr_pr = row._tr.get_or_add_trPr()
            if row_index == 0:
                header_flag = OxmlElement("w:tblHeader")
                tr_pr.append(header_flag)
            for cell in row.cells:
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                if row_index == 0:
                    shade_cell(cell, "DDEDE7")
                elif row_index % 2 == 0:
                    shade_cell(cell, "FAF8F1")
                for paragraph in cell.paragraphs:
                    pf = paragraph.paragraph_format
                    pf.space_before = Pt(1)
                    pf.space_after = Pt(1)
                    pf.line_spacing = 1.0
                    pf.first_line_indent = Cm(0)
                    for run in paragraph.runs:
                        set_run_font(run, 8.5, bold=(row_index == 0), color=INK)


def configure_paragraphs(doc: Document) -> None:
    for paragraph in doc.paragraphs:
        if paragraph.style.name == "Source Code":
            shade_paragraph(paragraph, "F0F4F1")
            for run in paragraph.runs:
                set_run_font(run, 8.5, east="等线", ascii_font="Consolas")
        if paragraph.style.name in ("Image Caption", "Table Caption"):
            paragraph.paragraph_format.first_line_indent = Cm(0)


def clear_paragraph(paragraph) -> None:
    for child in list(paragraph._p):
        if child.tag != qn("w:pPr"):
            paragraph._p.remove(child)


def prepare_toc(doc: Document) -> None:
    marker = next(
        (p for p in doc.paragraphs if p.text.strip() == "[[TOC]]"),
        None,
    )
    if marker is None:
        raise SystemExit("TOC marker [[TOC]] not found")
    clear_paragraph(marker)
    marker.style = doc.styles["Normal"]
    marker.paragraph_format.space_before = Pt(4)
    marker.paragraph_format.space_after = Pt(4)
    add_field(marker, 'TOC \\o "1-3" \\h \\z \\u', "打开文档时更新目录。")
    # Place the non-heading "目 录" title immediately before the field.
    title = OxmlElement("w:p")
    marker._p.addprevious(title)
    # Build it with python-docx so its formatting is simple and stable.
    from docx.text.paragraph import Paragraph

    title_paragraph = Paragraph(title, marker._parent)
    title_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_paragraph.paragraph_format.page_break_before = True
    title_paragraph.paragraph_format.space_before = Pt(0)
    title_paragraph.paragraph_format.space_after = Pt(18)
    run = title_paragraph.add_run("目  录")
    set_run_font(run, 18, east="黑体", bold=False, color=INK)


def add_page_break(doc: Document, first_body_element) -> None:
    paragraph = doc.add_paragraph()
    paragraph.add_run().add_break(WD_BREAK.PAGE)
    first_body_element.addprevious(paragraph._p)


def add_cover(doc: Document) -> None:
    first_body = doc.paragraphs[0]._p
    blocks = []

    def new_p(
        text: str = "",
        *,
        size: float = 10.5,
        bold: bool = False,
        east: str = "宋体",
        ascii_font: str = "Times New Roman",
        color: RGBColor = INK,
        align=WD_ALIGN_PARAGRAPH.LEFT,
        before: float = 0,
        after: float = 0,
    ) -> None:
        paragraph = doc.add_paragraph()
        paragraph.alignment = align
        pf = paragraph.paragraph_format
        pf.space_before = Pt(before)
        pf.space_after = Pt(after)
        pf.line_spacing = 1.15
        if text:
            run = paragraph.add_run(text)
            set_run_font(run, size, east=east, ascii_font=ascii_font, bold=bold, color=color)
        blocks.append(paragraph._p)

    new_p(
        "2026 年开源软件基础课程大作业",
        size=14,
        bold=True,
        east="黑体",
        color=TEAL,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        before=42,
        after=74,
    )
    new_p(
        "面向 Python 异步代码的",
        size=28,
        bold=True,
        east="黑体",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        after=2,
    )
    new_p(
        "阻塞调用静态审计工具",
        size=28,
        bold=True,
        east="黑体",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        after=30,
    )
    rule = doc.add_paragraph()
    add_paragraph_border(rule, color="0C6C61", size=14)
    blocks.append(rule._p)
    new_p(
        "AsyncBlock 的设计、实现与实证评估",
        size=16,
        east="宋体",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        before=26,
        after=22,
    )
    new_p(
        "Design, Implementation and Empirical Evaluation of AsyncBlock",
        size=11,
        color=MUTED,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        after=62,
    )
    new_p("课程名称：开源软件基础", size=12, align=WD_ALIGN_PARAGRAPH.CENTER, after=5)
    new_p(
        "组员：待填写（请同步填写报告中的组员信息表）",
        size=12,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        after=5,
    )
    new_p("指导教师：待填写", size=12, align=WD_ALIGN_PARAGRAPH.CENTER, after=5)
    new_p("提交日期：2026 年 12 月 30 日", size=12, align=WD_ALIGN_PARAGRAPH.CENTER, after=0)
    new_p(
        "https://github.com/<leader>/asyncblock-audit",
        size=9.5,
        color=MUTED,
        ascii_font="Consolas",
        east="等线",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        before=66,
        after=0,
    )

    for block in blocks:
        first_body.addprevious(block)
    add_page_break(doc, first_body)


def configure_section(doc: Document) -> None:
    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2.3)
        section.left_margin = Cm(2.6)
        section.right_margin = Cm(2.4)
        section.header_distance = Cm(1.1)
        section.footer_distance = Cm(1.0)
        section.different_first_page_header_footer = True
        header = section.header
        header.is_linked_to_previous = False
        p = header.paragraphs[0]
        p.text = ""
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        run = p.add_run("2026 开源软件基础课程大作业  ·  AsyncBlock")
        set_run_font(run, 8.5, color=MUTED)
        add_paragraph_border(p, color="D9D4C4", size=4)
        footer = section.footer
        footer.is_linked_to_previous = False
        p = footer.paragraphs[0]
        p.text = ""
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run("—  ")
        set_run_font(run, 8.5, color=MUTED)
        add_field(p, "PAGE", "1")
        run = p.add_run("  —")
        set_run_font(run, 8.5, color=MUTED)


def enable_field_updates(doc: Document) -> None:
    settings = doc.settings.element
    if settings.find(qn("w:updateFields")) is None:
        update = OxmlElement("w:updateFields")
        update.set(qn("w:val"), "true")
        settings.append(update)


def main() -> int:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DOCX
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else source
    doc = Document(source)
    configure_section(doc)
    configure_styles(doc)
    configure_tables(doc)
    configure_paragraphs(doc)
    # Page breaks: keep first abstract on page 2, then each following H1 fresh.
    headings = [p for p in doc.paragraphs if p.style.name == "Heading 1"]
    for paragraph in headings[1:]:
        paragraph.paragraph_format.page_break_before = True
    prepare_toc(doc)
    add_cover(doc)
    configure_tables(doc)
    enable_field_updates(doc)
    prop = doc.core_properties
    prop.title = "面向 Python 异步代码的阻塞调用静态审计工具 AsyncBlock 的设计、实现与实证评估"
    prop.subject = "2026 开源软件基础课程大作业"
    prop.author = "AsyncBlock Course Project（组员信息待填写）"
    prop.keywords = "Python; asyncio; 静态分析; LibCST; 阻塞调用"
    prop.comments = "组员姓名、学号与分工需由提交小组按实际贡献填写。"
    doc.save(target)
    print(f"Saved post-processed report: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
