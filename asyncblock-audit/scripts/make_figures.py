"""Generate report figures from the study data (Pillow + Microsoft YaHei)."""

from __future__ import annotations

import csv
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "report" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

PAPER = "#f6f3ea"
CARD = "#fffdf7"
INK = "#14231f"
MUTED = "#5d6e68"
LINE = "#d9d4c4"
TEAL = "#0c6c61"
TEAL_SOFT = "#d8ede7"
AMBER = "#a76506"
AMBER_SOFT = "#f8e6bd"
BLUE = "#315c91"
BLUE_SOFT = "#dbe7f7"

FONT_REGULAR = r"C:\Windows\Fonts\msyh.ttc"
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_MONO = r"C:\Windows\Fonts\consola.ttf"


def font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_MONO if mono else (FONT_BOLD if bold else FONT_REGULAR)
    return ImageFont.truetype(path, size)


def text_wrap(
    draw: ImageDraw.ImageDraw, text: str, used_font: ImageFont.FreeTypeFont, width: int
) -> list[str]:
    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        if not paragraph:
            lines.append("")
            continue
        # Keep Latin identifiers together; CJK characters are individual
        # tokens so Chinese still wraps naturally at any character.
        tokens = re.findall(r"[A-Za-z0-9_./:+@%#–—-]+| +|.", paragraph)
        current = ""
        for token in tokens:
            if token.isspace():
                if current:
                    current += " "
                continue
            candidate = current + token
            if draw.textlength(candidate, font=used_font) <= width:
                current = candidate
            else:
                if current.strip():
                    lines.append(current.rstrip())
                current = ""
                # Extremely long token (e.g. a URL): fall back to character wrap.
                while draw.textlength(token, font=used_font) > width:
                    cut = 1
                    while (
                        cut < len(token)
                        and draw.textlength(token[: cut + 1], font=used_font) <= width
                    ):
                        cut += 1
                    lines.append(token[:cut])
                    token = token[cut:]
                current = token
        if current.strip():
            lines.append(current.rstrip())
    return lines


def draw_paragraph(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    used_font: ImageFont.FreeTypeFont,
    fill: str,
    width: int,
    line_gap: int = 7,
) -> int:
    x, y = xy
    for line in text_wrap(draw, text, used_font, width):
        draw.text((x, y), line, font=used_font, fill=fill)
        y += used_font.size + line_gap
    return y


def arrow(
    draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], color: str = MUTED
) -> None:
    draw.line([start, end], fill=color, width=4)
    x, y = end
    if end[0] >= start[0]:
        draw.polygon([(x, y), (x - 15, y - 9), (x - 15, y + 9)], fill=color)
    else:
        draw.polygon([(x, y), (x + 15, y - 9), (x + 15, y + 9)], fill=color)


def make_architecture() -> None:
    width, height = 1760, 980
    image = Image.new("RGB", (width, height), PAPER)
    draw = ImageDraw.Draw(image)
    # soft decorative circles
    draw.ellipse((1340, -180, 1960, 440), fill="#e3efe9")
    draw.ellipse((-220, 800, 460, 1480), fill="#f2e4c8")
    draw.rectangle((52, 46, 62, 160), fill=TEAL)
    draw.text((92, 42), "AsyncBlock 总体架构", font=font(46, True), fill=INK)
    draw.text(
        (94, 112),
        "从确定性文件发现到可审阅证据链：分析、报告与修复共享同一份带位置的 CST 数据",
        font=font(21),
        fill=MUTED,
    )
    boxes = [
        {
            "x": 55,
            "tag": "01 / DISCOVER",
            "title": "发现与输入",
            "module": "discovery.py · config.py",
            "accent": TEAL,
            "soft": TEAL_SOFT,
            "bullets": [
                "Python 源文件 / 目录 / 单文件",
                "确定性排序与 test 路径启发式",
                "默认排除 .venv、构建产物",
                "pyproject.toml 配置覆盖与 CLI",
            ],
        },
        {
            "x": 283,
            "tag": "02 / PARSE",
            "title": "LibCST 解析与索引",
            "module": "analyzer.py · metadata",
            "accent": BLUE,
            "soft": BLUE_SOFT,
            "bullets": [
                "Module + PositionProvider",
                "导入别名：import / from … as",
                "tokenize 识别真实注释中的 noqa",
                "解析失败入报告，继续其他文件",
            ],
        },
        {
            "x": 511,
            "tag": "03 / SCOPE",
            "title": "作用域感知遍历",
            "module": "_Walker · _Scope",
            "accent": BLUE,
            "soft": BLUE_SOFT,
            "bullets": [
                "async / sync 函数帧切换",
                "lambda 与类体边界处理",
                "默认参数在定义处上下文求值",
                "区分直接 Call 与 to_thread 引用",
            ],
        },
        {
            "x": 739,
            "tag": "04 / RULES",
            "title": "规则与路径分析",
            "module": "rules.py · analyzer.py",
            "accent": AMBER,
            "soft": AMBER_SOFT,
            "bullets": [
                "ASB001–004：四类直接阻塞目标",
                "ASB005：同文件同步辅助链",
                "DFS 环检测，按严重度/跳数选证据",
                "# noqa 抑制与 select / ignore 过滤",
            ],
        },
        {
            "x": 967,
            "tag": "05 / OUTPUT",
            "title": "报告与数据契约",
            "module": "reporters/ · models.py",
            "accent": TEAL,
            "soft": TEAL_SOFT,
            "bullets": [
                "table · JSON 1.0 · SARIF 2.1.0",
                "离线单文件 HTML（筛选/证据链）",
                "稳定指纹与 structured evidence",
                "退出码、--fail-on、CI 集成",
            ],
        },
        {
            "x": 1195,
            "tag": "06 / REPAIR",
            "title": "安全修复器",
            "module": "fixer.py · LibCST Transformer",
            "accent": TEAL,
            "soft": TEAL_SOFT,
            "bullets": [
                "只改写上下文允许的直接/辅助调用",
                "await asyncio.to_thread(callee, …)",
                "注入私有 asyncio 别名导入",
                "--check / diff 预览 / 编译验证",
            ],
        },
    ]
    top, box_h, box_w = 172, 522, 208
    for index, box in enumerate(boxes):
        x = box["x"]
        draw.rounded_rectangle(
            (x, top, x + box_w, top + box_h), radius=18, fill=CARD, outline=LINE, width=2
        )
        draw.rounded_rectangle((x, top, x + box_w, top + 9), radius=4, fill=box["accent"])
        draw.text(
            (x + 16, top + 28), box["tag"], font=font(14, True, mono=True), fill=box["accent"]
        )
        y = top + 60
        y = draw_paragraph(draw, (x + 16, y), box["title"], font(24, True), INK, box_w - 32, 2)
        draw.text((x + 16, y + 5), box["module"], font=font(13, mono=True), fill=MUTED)
        y += 46
        for bullet in box["bullets"]:
            draw.ellipse((x + 16, y + 9, x + 23, y + 16), fill=box["accent"])
            y = draw_paragraph(draw, (x + 32, y), bullet, font(16), MUTED, box_w - 46, 3) + 10
        if index < len(boxes) - 1:
            start_x = x + box_w + 2
            end_x = boxes[index + 1]["x"] - 2
            arrow(
                draw,
                (start_x, top + 170),
                (end_x, top + 170),
                color="#9b8f7b" if index >= 4 else MUTED,
            )

    band_y = 728
    draw.rounded_rectangle(
        (55, band_y, 1378, band_y + 176), radius=18, fill="#e8f0ea", outline="#bad5cb", width=2
    )
    draw.text((82, band_y + 22), "共享数据模型", font=font(23, True), fill=TEAL)
    draw.text(
        (82, band_y + 58),
        "Rule → Finding + Evidence[] → ScanReport；位置来自同一棵 LibCST，扫描与修复不各自重实现语法规则。",
        font=font(19),
        fill=INK,
    )
    y = band_y + 92
    for line in (
        "直接发现只有 sink 证据；辅助链 evidence = helper-call* + sink。指纹 = SHA-256(path, reported rule, root rule, function, target, ordinal)。",
        "ASB004 永不自动修复；await 上下文、类体与 f-string 中的调用只报告不改写。原始可编译时要求修复后也可编译。",
    ):
        y = draw_paragraph(draw, (82, y), line, font(17), MUTED, 1260, 4) + 3
    draw.rounded_rectangle((1398, 728, 1705, 904), radius=18, fill="#17352e", outline="#17352e")
    draw.text((1424, 752), "验证闭环", font=font(23, True), fill="#e7f2ed")
    draw.text((1424, 792), "86 个测试  ·  92.73% 覆盖率", font=font(19), fill="#d8ede7")
    draw.text((1424, 828), "Ruff  ·  build  ·  CI 3.10–3.12", font=font(15), fill="#b9d1ca")
    draw.text((1424, 858), "18 个固定仓库实证", font=font(15), fill="#b9d1ca")
    draw.text(
        (58, 938),
        "设计原则：不执行被扫描代码；不把静态命中当作运行时证明；不自动改写需要语义判断的文件 I/O。",
        font=font(18),
        fill=MUTED,
    )
    image.save(OUT / "fig_architecture.png", optimize=True)


def make_corpus_chart() -> None:
    summary_path = ROOT / "study" / "results" / "summary.csv"
    if not summary_path.exists():
        print("summary.csv not found; skip corpus chart")
        return
    with summary_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    rows.sort(key=lambda row: (-int(row["baseline_direct_calls"]), row["project"]))
    width, row_h = 1720, 48
    height = 238 + len(rows) * row_h + 68
    image = Image.new("RGB", (width, height), PAPER)
    draw = ImageDraw.Draw(image)
    draw.rectangle((52, 42, 62, 142), fill=TEAL)
    draw.text((92, 38), "作用域过滤了哪些候选？", font=font(44, True), fill=INK)
    draw.text(
        (94, 104),
        "浅灰：无作用域基线在全部生产文件中计到的阻塞目标调用；青色：AsyncBlock 的生产发现（直接 + 同文件辅助链）",
        font=font(18),
        fill=MUTED,
    )
    legend_y = 164
    draw.rounded_rectangle((94, legend_y, 120, legend_y + 16), radius=3, fill="#c6c1b3")
    draw.text((130, legend_y - 4), "基线直接目标调用", font=font(17), fill=MUTED)
    draw.rounded_rectangle((340, legend_y, 366, legend_y + 16), radius=3, fill=TEAL)
    draw.text((376, legend_y - 4), "AsyncBlock 生产发现", font=font(17), fill=MUTED)
    max_base = max(int(row["baseline_direct_calls"]) for row in rows)
    max_value = max(max_base, 1)
    left, right = 365, width - 180
    top = 220
    for index, row in enumerate(rows):
        y = top + index * row_h
        if index % 2 == 0:
            draw.rectangle((42, y - 7, width - 56, y + row_h - 9), fill="#f9f6ee")
        repo = row["repo"]
        draw.text((62, y + 1), repo, font=font(18), fill=INK)
        base = int(row["baseline_direct_calls"])
        found = int(row["prod_findings"])
        base_w = round(base / max_value * (right - left))
        if base_w:
            draw.rounded_rectangle((left, y + 7, left + base_w, y + 21), radius=4, fill="#cfc9ba")
        if found:
            found_w = max(round(found / max_value * (right - left)), 10)
            draw.rounded_rectangle((left, y + 25, left + found_w, y + 37), radius=4, fill=TEAL)
            draw.text((left + found_w + 12, y + 21), str(found), font=font(16, True), fill=TEAL)
        draw.text((left + base_w + 12, y + 1), str(base), font=font(18, True), fill=MUTED)
    draw.text(
        (58, height - 40),
        "来源：study/results/summary.csv；基线与工具在同一生产文件集合上计算。基线数不是“误报数”，它只是未做作用域/卸载/抑制过滤的原始候选。",
        font=font(16),
        fill=MUTED,
    )
    image.save(OUT / "fig_corpus_filtering.png", optimize=True)


def main() -> int:
    make_architecture()
    make_corpus_chart()
    print(f"Figures written to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
