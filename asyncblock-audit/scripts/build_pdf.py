"""Build the final report PDF from Markdown via Pandoc HTML + ReportLab.

Requirements: pandoc on PATH, ReportLab, Pillow, lxml, Microsoft YaHei/SimHei/
SimSun/Consolas fonts (Windows), or equivalent fonts configured below.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from lxml import etree
from lxml import html as lxml_html
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.fonts import addMapping
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    XPreformatted,
)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = ROOT / "docs" / "report"
REPORT_MD = REPORT_DIR / "AsyncBlock_课程大作业报告.md"
REPORT_PDF = REPORT_DIR / "AsyncBlock_课程大作业报告.pdf"

INK = colors.HexColor("#14231f")
MUTED = colors.HexColor("#5d6e68")
TEAL = colors.HexColor("#0c6c61")
PAPER = colors.HexColor("#f6f3ea")
LINE = colors.HexColor("#cfc9ba")

PAGE_W, PAGE_H = A4
LEFT, RIGHT = 2.6 * cm, 2.4 * cm
TOP, BOTTOM = 2.5 * cm, 2.25 * cm
FRAME_W = PAGE_W - LEFT - RIGHT
FRAME_H = PAGE_H - TOP - BOTTOM


def register_fonts() -> None:
    fonts = Path(r"C:\Windows\Fonts")
    pdfmetrics.registerFont(TTFont("Song", str(fonts / "simsun.ttc"), subfontIndex=0))
    pdfmetrics.registerFont(TTFont("SongBold", str(fonts / "msyhbd.ttc"), subfontIndex=0))
    pdfmetrics.registerFont(TTFont("SongItalic", str(fonts / "simsun.ttc"), subfontIndex=0))
    pdfmetrics.registerFont(TTFont("Hei", str(fonts / "simhei.ttf")))
    pdfmetrics.registerFont(TTFont("Consolas", str(fonts / "consola.ttf")))
    pdfmetrics.registerFont(TTFont("ConsolasBold", str(fonts / "consolab.ttf")))
    pdfmetrics.registerFont(TTFont("HeiBold", str(fonts / "simhei.ttf")))
    pdfmetrics.registerFontFamily(
        "Song", normal="Song", bold="SongBold", italic="SongItalic", boldItalic="SongBold"
    )
    pdfmetrics.registerFontFamily(
        "Hei", normal="Hei", bold="HeiBold", italic="Hei", boldItalic="HeiBold"
    )
    pdfmetrics.registerFontFamily(
        "Consolas",
        normal="Consolas",
        bold="ConsolasBold",
        italic="Consolas",
        boldItalic="ConsolasBold",
    )
    addMapping("Song", 0, 0, "Song")
    addMapping("Song", 1, 0, "SongBold")
    addMapping("Song", 0, 1, "SongItalic")
    addMapping("Song", 1, 1, "SongBold")


def _style(name: str, **kwargs) -> ParagraphStyle:
    return ParagraphStyle(name, **kwargs)


BODY = _style(
    "Body",
    fontName="Song",
    fontSize=10.5,
    leading=18,
    textColor=INK,
    alignment=TA_JUSTIFY,
    firstLineIndent=21,
    spaceAfter=4,
    wordWrap="CJK",
)
COMPACT = _style(
    "Compact",
    parent=BODY,
    firstLineIndent=0,
    alignment=TA_LEFT,
    leftIndent=14,
    bulletIndent=3,
    spaceAfter=2,
    leading=16.5,
)
H1 = _style(
    "H1",
    fontName="Hei",
    fontSize=18,
    leading=25,
    textColor=INK,
    alignment=TA_CENTER,
    spaceBefore=0,
    spaceAfter=16,
    wordWrap="CJK",
)
H2 = _style(
    "H2",
    fontName="Hei",
    fontSize=13.5,
    leading=19,
    textColor=INK,
    spaceBefore=12,
    spaceAfter=6,
    keepWithNext=True,
    wordWrap="CJK",
)
H3 = _style(
    "H3",
    fontName="Hei",
    fontSize=11.5,
    leading=17,
    textColor=INK,
    spaceBefore=9,
    spaceAfter=3,
    keepWithNext=True,
    wordWrap="CJK",
)
CAPTION = _style(
    "Caption",
    fontName="Song",
    fontSize=9,
    leading=13,
    textColor=MUTED,
    alignment=TA_CENTER,
    spaceBefore=3,
    spaceAfter=8,
    wordWrap="CJK",
)
TABLE_CAPTION = _style(
    "TableCaption",
    parent=CAPTION,
    spaceBefore=6,
    spaceAfter=3,
    keepWithNext=True,
)
CODE = _style(
    "Code",
    fontName="Consolas",
    fontSize=8.2,
    leading=11,
    textColor=colors.HexColor("#142a25"),
    backColor=colors.HexColor("#f0f4f1"),
    borderColor=colors.HexColor("#d6e4de"),
    borderWidth=0.4,
    borderPadding=6,
    leftIndent=4,
    rightIndent=4,
    spaceBefore=4,
    spaceAfter=8,
)
NOTE = _style(
    "Note",
    parent=BODY,
    firstLineIndent=0,
    backColor=colors.HexColor("#e8f0ea"),
    borderColor=colors.HexColor("#bad5cb"),
    borderWidth=0.4,
    borderPadding=6,
    leftIndent=6,
    rightIndent=6,
    spaceBefore=4,
    spaceAfter=8,
)
TOC_TITLE = _style(
    "TOCTitle",
    fontName="Hei",
    fontSize=18,
    leading=24,
    alignment=TA_CENTER,
    textColor=INK,
    spaceAfter=16,
)
TOC1 = _style("TOC1", fontName="Song", fontSize=10.5, leading=17, leftIndent=0, firstLineIndent=0)
TOC2 = _style("TOC2", fontName="Song", fontSize=10, leading=15, leftIndent=16, firstLineIndent=0)
TOC3 = _style("TOC3", fontName="Song", fontSize=9.5, leading=14, leftIndent=32, firstLineIndent=0)


def inline_html(element) -> str:
    tag = etree.QName(element).localname if isinstance(element.tag, str) else ""
    inner = xml_escape(element.text or "")
    for child in element:
        inner += inline_html(child)
        inner += xml_escape(child.tail or "")
    if tag in {"strong", "b"}:
        return f"<b>{inner}</b>"
    if tag in {"em", "i"}:
        return f"<i>{inner}</i>"
    if tag == "code":
        return f'<font name="Consolas" size="8.9" color="#0c6c61">{inner}</font>'
    if tag == "a":
        href = element.get("href", "")
        if href.startswith("#"):
            return inner
        return f'<link href="{xml_escape(href)}" color="#0c6c61">{inner}</link>'
    if tag == "br":
        return "<br/>"
    if tag == "sup":
        return f"<super>{inner}</super>"
    if tag == "sub":
        return f"<sub>{inner}</sub>"
    # spans/links/marks from syntax-highlighted code are flattened for prose
    return inner


def _element_text(element) -> str:
    return "".join(element.itertext())


def paragraph_from(element, style: ParagraphStyle) -> Paragraph:
    return Paragraph(inline_html(element).strip(), style)


def _image_flowable(element) -> Image:
    src = element.get("src", "")
    path = (REPORT_DIR / src).resolve()
    if not path.exists():
        raise FileNotFoundError(path)
    width_spec = element.get("style", "")
    match = re.search(r"width:\s*([\d.]+)cm", width_spec)
    width = float(match.group(1)) * cm if match else FRAME_W
    width = min(width, FRAME_W)
    with PILImage.open(path) as image:
        aspect = image.height / image.width
    return Image(str(path), width=width, height=width * aspect)


def _table_cell_html(cell) -> str:
    return inline_html(cell).strip()


def table_flowables(element) -> list:
    caption = element.find("caption")
    rows_elements = element.xpath(".//thead/tr | .//tbody/tr | ./tr")
    if not rows_elements:
        return []
    cells: list[list] = []
    texts: list[list[str]] = []
    for row in rows_elements:
        current = []
        current_text = []
        for cell in row.xpath("./th | ./td"):
            html = _table_cell_html(cell)
            plain = " ".join(_element_text(cell).split())
            current_text.append(plain)
            current.append(
                Paragraph(
                    html,
                    _style(
                        "Cell",
                        parent=BODY,
                        fontSize=8.2,
                        leading=11.5,
                        firstLineIndent=0,
                        alignment=TA_LEFT,
                    ),
                )
            )
        cells.append(current)
        texts.append(current_text)
    if not cells:
        return []
    columns = max(len(row) for row in cells)
    for row in cells:
        row.extend([""] * (columns - len(row)))
    for row in texts:
        row.extend([""] * (columns - len(row)))
    # Approximate natural widths from the longest text in each column and then
    # scale to the available frame. This keeps project names/paths from being
    # broken every few characters while still allowing wrapping for long cells.
    natural_widths: list[float] = []
    for column in range(columns):
        longest = max(
            (stringWidth(row[column], "Song", 8.2) for row in texts),
            default=0,
        )
        natural_widths.append(max(26.0, longest + 11.0))
    total_natural = sum(natural_widths) or 1.0
    widths = [FRAME_W * width / total_natural for width in natural_widths]
    # Do not shrink short header columns (for example "编号") below a legible
    # minimum; redistribute the deficit from columns that still have slack.
    minimum_widths = [
        max(34.0, min(62.0, stringWidth(texts[0][column], "Song", 8.2) + 14.0))
        for column in range(columns)
    ]
    for _ in range(4):
        deficit = sum(
            max(0.0, minimum_widths[column] - widths[column]) for column in range(columns)
        )
        slack = [max(0.0, widths[column] - minimum_widths[column]) for column in range(columns)]
        total_slack = sum(slack)
        if deficit <= 0 or total_slack <= 0:
            break
        for column in range(columns):
            if slack[column] > 0:
                widths[column] -= deficit * slack[column] / total_slack
        for column in range(columns):
            widths[column] = max(widths[column], minimum_widths[column])
    # The findings table has one column of long dotted identifiers plus a
    # compound "function -> target" column; explicit widths keep file paths
    # readable instead of breaking short words every few characters.
    if columns == 5 and texts[0][0] == "编号" and texts[0][3].startswith("async 函数"):
        widths = [35.0, 55.0, 143.0, 150.0, 70.0]
    elif columns == 3 and texts[0][0] == "测试模块":
        widths = [105.0, 43.0, FRAME_W - 148.0]
    elif columns == 3 and texts[0][0] == "编号" and texts[0][1] == "功能需求":
        widths = [34.0, 92.0, FRAME_W - 126.0]
    elif columns == 5 and texts[0][0] == "编号" and texts[0][1].startswith("名称/类别"):
        widths = [38.0, 100.0, 50.0, 35.0, FRAME_W - 223.0]
    table = Table(cells, colWidths=widths, repeatRows=1, hAlign="CENTER")
    commands = [
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ddede7")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for row_index in range(1, len(cells)):
        if row_index % 2 == 0:
            commands.append(
                ("BACKGROUND", (0, row_index), (-1, row_index), colors.HexColor("#faf8f1"))
            )
    table.setStyle(TableStyle(commands))
    flowables: list = []
    if caption is not None:
        flowables.append(Paragraph(inline_html(caption).strip(), TABLE_CAPTION))
    flowables.append(table)
    flowables.append(Spacer(1, 7))
    return flowables


def make_document(output: Path) -> BaseDocTemplate:
    doc = BaseDocTemplate(
        str(output),
        pagesize=A4,
        leftMargin=LEFT,
        rightMargin=RIGHT,
        topMargin=TOP,
        bottomMargin=BOTTOM,
        title="面向 Python 异步代码的阻塞调用静态审计工具 AsyncBlock 的设计、实现与实证评估",
        author="AsyncBlock Course Project（组员信息待填写）",
        subject="2026 开源软件基础课程大作业",
        creator="AsyncBlock post-processing pipeline (Pandoc + ReportLab)",
    )

    def on_cover(canvas, doc_) -> None:
        canvas.saveState()
        canvas.setFillColor(PAPER)
        canvas.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
        canvas.setFillColor(colors.HexColor("#e3efe9"))
        canvas.circle(PAGE_W + 20, PAGE_H - 40, 155, stroke=0, fill=1)
        canvas.setFillColor(colors.HexColor("#f2e4c8"))
        canvas.circle(-70, 40, 180, stroke=0, fill=1)
        canvas.setFillColor(TEAL)
        canvas.rect(62, PAGE_H - 188, 8, 62, stroke=0, fill=1)
        canvas.setFillColor(TEAL)
        canvas.setFont("Hei", 13)
        canvas.drawString(84, PAGE_H - 166, "2026 年开源软件基础课程大作业")
        canvas.setFillColor(INK)
        canvas.setFont("Hei", 29)
        canvas.drawCentredString(PAGE_W / 2, PAGE_H - 308, "面向 Python 异步代码的")
        canvas.drawCentredString(PAGE_W / 2, PAGE_H - 357, "阻塞调用静态审计工具")
        canvas.setStrokeColor(TEAL)
        canvas.setLineWidth(2.2)
        canvas.line(200, PAGE_H - 392, PAGE_W - 200, PAGE_H - 392)
        canvas.setFont("Song", 16)
        canvas.drawCentredString(PAGE_W / 2, PAGE_H - 438, "AsyncBlock 的设计、实现与实证评估")
        canvas.setFillColor(MUTED)
        canvas.setFont("Song", 11)
        canvas.drawCentredString(
            PAGE_W / 2,
            PAGE_H - 470,
            "Design, Implementation and Empirical Evaluation of AsyncBlock",
        )
        canvas.setFillColor(INK)
        canvas.setFont("Song", 12)
        info = [
            "课程名称：开源软件基础",
            "组员：待填写（请同步填写报告中的组员信息表）",
            "指导教师：待填写",
            "提交日期：2026 年 12 月 30 日",
        ]
        y = PAGE_H - 605
        for line in info:
            canvas.drawCentredString(PAGE_W / 2, y, line)
            y -= 26
        canvas.setFillColor(MUTED)
        canvas.setFont("Consolas", 9)
        canvas.drawCentredString(
            PAGE_W / 2, PAGE_H - 735, "https://github.com/<leader>/asyncblock-audit"
        )
        canvas.restoreState()

    def on_main(canvas, doc_) -> None:
        canvas.saveState()
        canvas.setFont("Song", 8)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(
            PAGE_W - RIGHT, PAGE_H - 32, "2026 开源软件基础课程大作业  ·  AsyncBlock"
        )
        canvas.setStrokeColor(colors.HexColor("#d9d4c4"))
        canvas.setLineWidth(0.4)
        canvas.line(LEFT, PAGE_H - 40, PAGE_W - RIGHT, PAGE_H - 40)
        page_number = doc_.page - 1
        canvas.setFont("Song", 8.5)
        canvas.drawCentredString(PAGE_W / 2, 30, f"—  {page_number}  —")
        canvas.restoreState()

    frame_cover = Frame(
        LEFT,
        BOTTOM,
        FRAME_W,
        FRAME_H,
        id="cover_frame",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    frame_main = Frame(
        LEFT,
        BOTTOM,
        FRAME_W,
        FRAME_H,
        id="main_frame",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    doc.addPageTemplates(
        [
            PageTemplate(id="cover", frames=[frame_cover], onPage=on_cover, pagesize=A4),
            PageTemplate(id="main", frames=[frame_main], onPage=on_main, pagesize=A4),
        ]
    )
    return doc


def after_flowable(doc, flowable) -> None:
    level = getattr(flowable, "_toc_level", None)
    if not level:
        return
    text = getattr(flowable, "_toc_text", "")
    if not text or text in {"摘 要", "Abstract"}:
        return
    key = flowable._toc_key
    doc.canv.bookmarkPage(key)
    doc.canv.addOutlineEntry(text, key, level=level - 1, closed=False)
    doc.notify("TOCEntry", (level, text, doc.page - 1, key))


def _heading(element, level: int) -> Paragraph:
    style = {1: H1, 2: H2, 3: H3}[level]
    paragraph = Paragraph(inline_html(element).strip(), style)
    paragraph._toc_level = level
    paragraph._toc_text = " ".join(_element_text(element).split())
    return paragraph


def _list_flowables(element) -> list:
    flowables: list = []
    ordered = etree.QName(element).localname == "ol"
    items = element.xpath("./li")
    for index, item in enumerate(items, 1):
        # Lists in this report are deliberately flat. Text and inline markup
        # are preserved; nested blocks are flattened.
        html = inline_html(item).strip()
        bullet = f"{index}." if ordered else "•"
        flowables.append(Paragraph(html, COMPACT, bulletText=bullet))
    return flowables


def build_story(html_fragment: str) -> tuple[list, TableOfContents]:
    root = lxml_html.fragment_fromstring(html_fragment, create_parent="div")
    toc = TableOfContents()
    toc.levelStyles = [TOC1, TOC2, TOC3]
    toc.dotsMinLevel = 0
    story: list = [NextPageTemplate("main"), PageBreak()]
    seen_heading = False
    suppress_next_break = False

    def add_heading(element, level: int) -> None:
        nonlocal seen_heading, suppress_next_break
        if level == 1:
            if seen_heading and not suppress_next_break:
                story.append(PageBreak())
            suppress_next_break = False
        story.append(_heading(element, level))
        if level == 1:
            seen_heading = True

    for element in root:
        tag = etree.QName(element).localname if isinstance(element.tag, str) else ""
        if tag in {"h1", "h2", "h3"}:
            add_heading(element, int(tag[1]))
        elif tag == "p":
            text = " ".join(_element_text(element).split())
            if text == "[[TOC]]":
                story.extend([PageBreak(), Paragraph("目  录", TOC_TITLE), toc, PageBreak()])
                suppress_next_break = True
            elif element.xpath(".//img") and not element.xpath(".//figure"):
                for image in element.xpath(".//img"):
                    story.append(_image_flowable(image))
            elif text:
                story.append(Paragraph(inline_html(element).strip(), BODY))
        elif tag == "figure":
            image = element.find(".//img")
            if image is not None:
                flowables = []
                flowables.append(Spacer(1, 5))
                flowables.append(_image_flowable(image))
                caption = element.find("figcaption")
                if caption is not None:
                    flowables.append(Paragraph(inline_html(caption).strip(), CAPTION))
                story.append(KeepTogether(flowables))
        elif tag == "div":
            cls = element.get("class", "")
            if "sourceCode" in cls:
                pre = element.find(".//pre")
                if pre is not None:
                    code_text = _element_text(pre).rstrip("\n").expandtabs(4)
                    # XPreformatted has no CJK glyph in Consolas; this report's
                    # code excerpts are ASCII (comments included).
                    story.append(XPreformatted(code_text, CODE))
            else:
                story.extend(build_story_from_element(element, add_heading))
        elif tag == "pre":
            code_text = _element_text(element).rstrip("\n").expandtabs(4)
            story.append(XPreformatted(code_text, CODE))
        elif tag in {"ul", "ol"}:
            story.extend(_list_flowables(element))
        elif tag == "table":
            story.extend(table_flowables(element))
        elif tag == "blockquote":
            for child in element:
                child_tag = etree.QName(child).localname if isinstance(child.tag, str) else ""
                if child_tag == "p":
                    story.append(Paragraph(inline_html(child).strip(), NOTE))
                elif child_tag in {"ul", "ol"}:
                    story.extend(_list_flowables(child))
        elif tag == "hr":
            story.append(Spacer(1, 10))
        elif tag not in {"script", "style"}:
            # Unknown wrapper: flatten child blocks.
            story.extend(build_story_from_element(element, add_heading))
    return story, toc


def build_story_from_element(element, add_heading=None) -> list:
    """Convert a nested wrapper's child blocks while keeping the main state.

    This helper is used for plain div wrappers only. It returns a flat list of
    flowables for paragraphs, headings (via a local fallback), lists and tables.
    """

    result: list = []
    for child in element:
        tag = etree.QName(child).localname if isinstance(child.tag, str) else ""
        if tag in {"h1", "h2", "h3"}:
            result.append(_heading(child, int(tag[1])))
        elif tag == "p":
            result.append(Paragraph(inline_html(child).strip(), BODY))
        elif tag in {"ul", "ol"}:
            result.extend(_list_flowables(child))
        elif tag == "table":
            result.extend(table_flowables(child))
        elif tag == "pre":
            result.append(XPreformatted(_element_text(child).rstrip("\n").expandtabs(4), CODE))
        elif tag == "figure":
            image = child.find(".//img")
            if image is not None:
                caption = child.find("figcaption")
                result.append(_image_flowable(image))
                if caption is not None:
                    result.append(Paragraph(inline_html(caption).strip(), CAPTION))
        elif tag == "div" and "sourceCode" in child.get("class", ""):
            pre = child.find(".//pre")
            if pre is not None:
                result.append(XPreformatted(_element_text(pre).rstrip("\n").expandtabs(4), CODE))
    return result


def main() -> int:
    register_fonts()
    source = Path(sys.argv[2]) if len(sys.argv) > 2 else REPORT_MD
    process = subprocess.run(
        [
            "pandoc",
            str(source),
            "-t",
            "html5",
            "--resource-path",
            str(REPORT_DIR),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    html_fragment = process.stdout
    (REPORT_DIR / "_report_pandoc.html").write_text(html_fragment, encoding="utf-8")
    story, _toc = build_story(html_fragment)
    heading_index = 0
    for flowable in story:
        if isinstance(flowable, Paragraph) and getattr(flowable, "_toc_level", None):
            flowable._toc_key = f"h-{heading_index}"
            heading_index += 1
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else REPORT_PDF
    doc = make_document(output)
    original_after = doc.afterFlowable

    def _after(flowable) -> None:
        original_after(flowable)
        after_flowable(doc, flowable)

    doc.afterFlowable = _after  # type: ignore[method-assign]
    doc.multiBuild(story)
    print(f"Wrote {output} ({doc.page} pages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
