#!/usr/bin/env python3
"""Render ten restrained A4 PNG design options from the canonical Markdown request.

Requires Pillow. The script never adds a signature, stamp, registration number,
or dispatch status; it renders only the blank signature line present in the source.
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError as exc:  # pragma: no cover - environment-specific guidance
    raise SystemExit("Pillow is required. Install it with: python -m pip install Pillow") from exc

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "cases" / "IB-MC-0001" / "03_Процессуальные_документы" / "IB-MC-0001-01_Запрос_видеозаписи.md"
OUTPUT = SOURCE.parent / "Варианты_оформления_запроса"
LOGO = ROOT / "assets" / "branding" / "gerb_ib.png"
PAGE_W, PAGE_H = 1654, 2339  # A4 at approximately 200 dpi

FONT_DIR_CANDIDATES = (
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/local/share/fonts"),
)


def font_path(family: str, bold: bool = False) -> Path:
    names = {
        ("sans", False): "DejaVuSans.ttf",
        ("sans", True): "DejaVuSans-Bold.ttf",
        ("serif", False): "DejaVuSerif.ttf",
        ("serif", True): "DejaVuSerif-Bold.ttf",
    }
    name = names[(family, bold)]
    for base in FONT_DIR_CANDIDATES:
        candidate = base / name
        if candidate.is_file():
            return candidate
    # Portable fallback for other common Linux layouts.
    for base in (Path("/usr/share/fonts/truetype/liberation"), Path("/usr/share/fonts")):
        candidate = base / name
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"Could not find {name}; install DejaVu Sans/Serif fonts.")


@dataclass
class Document:
    title: str
    subtitle: str
    metadata: list[tuple[str, str]]
    blocks: list[tuple[str, str, str | None]]


def parse_markdown(path: Path) -> Document:
    """Read the small, deliberate Markdown subset used by the request."""
    title = ""
    subtitle = ""
    metadata: list[tuple[str, str]] = []
    blocks: list[tuple[str, str, str | None]] = []
    paragraph: list[str] = []
    saw_main_title = False

    def flush_paragraph() -> None:
        if paragraph:
            text = " ".join(part.strip() for part in paragraph if part.strip())
            if text:
                blocks.append(("paragraph", text, None))
            paragraph.clear()

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line == "---":
            flush_paragraph()
            continue
        if line.startswith("<img "):
            continue
        if line.startswith("# "):
            flush_paragraph()
            title = line[2:].strip()
            saw_main_title = True
            continue
        if line.startswith("## ") and saw_main_title and not metadata and not blocks:
            flush_paragraph()
            subtitle = line[3:].strip()
            continue
        match = re.match(r"^\*\*(.+?):\*\*\s*(.*)$", line)
        if match and not blocks:
            flush_paragraph()
            metadata.append((match.group(1).strip(), match.group(2).strip()))
            continue
        if line.startswith("## "):
            flush_paragraph()
            blocks.append(("heading", line[3:].strip(), None))
            continue
        match = re.match(r"^(\d+)\.\s+(.*)$", line)
        if match:
            flush_paragraph()
            blocks.append(("list", match.group(2).strip(), match.group(1)))
            continue
        paragraph.append(line)
    flush_paragraph()

    if not title or not subtitle or not metadata or not blocks:
        raise ValueError("The Markdown request is missing its title, metadata, or body.")
    return Document(title, subtitle, metadata, blocks)


# All directions use white/light paper, black text, and one restrained dark accent.
# Difference comes from typography, header, metadata, separators, and spacing.
STYLES = [
    {"n": "01", "slug": "Классический_делопроизводственный", "label": "Классический делопроизводственный", "family": "serif", "accent": "#202020", "wash": "#F1F1EF", "header": "classic", "meta": "ledger", "sections": "rule", "frame": "none"},
    {"n": "02", "slug": "Центрированная_шапка", "label": "Центрированная шапка", "family": "serif", "accent": "#2C3E50", "wash": "#EFF2F4", "header": "center", "meta": "centered", "sections": "center_rule", "frame": "none"},
    {"n": "03", "slug": "Современный_служебный", "label": "Современный служебный", "family": "sans", "accent": "#24364B", "wash": "#EEF1F4", "header": "modern", "meta": "panel", "sections": "left_bar", "frame": "none"},
    {"n": "04", "slug": "Двухколоночный_бланк", "label": "Двухколоночный бланк", "family": "sans", "accent": "#30363B", "wash": "#F1F2F2", "header": "split", "meta": "split", "sections": "underline", "frame": "none"},
    {"n": "05", "slug": "Реестровая_таблица", "label": "Реестровая таблица", "family": "serif", "accent": "#253746", "wash": "#EDF0F2", "header": "registry", "meta": "table", "sections": "boxed", "frame": "none"},
    {"n": "06", "slug": "Минималистичный_монохром", "label": "Минималистичный монохром", "family": "sans", "accent": "#353535", "wash": "#F3F3F1", "header": "minimal", "meta": "inline", "sections": "simple", "frame": "none"},
    {"n": "07", "slug": "Архивный_книжный", "label": "Архивный книжный", "family": "serif", "accent": "#343434", "wash": "#F4F2ED", "header": "archive", "meta": "boxed", "sections": "boxed", "frame": "thin"},
    {"n": "08", "slug": "Юридическая_записка", "label": "Юридическая записка", "family": "serif", "accent": "#263746", "wash": "#EEF1F3", "header": "memo", "meta": "boxed", "sections": "left_bar", "frame": "none"},
    {"n": "09", "slug": "Ведомственная_полоса", "label": "Ведомственная полоса", "family": "sans", "accent": "#344C56", "wash": "#EDF1F1", "header": "rail", "meta": "panel", "sections": "left_bar", "frame": "rail"},
    {"n": "10", "slug": "Строгая_двойная_линия", "label": "Строгая двойная линия", "family": "serif", "accent": "#202A33", "wash": "#F0F1F2", "header": "double", "meta": "table", "sections": "double_rule", "frame": "double"},
]

INK = "#181A1C"
MUTED = "#555B60"
PAPER = "#FFFFFF"


def load_fonts(family: str, sizes: Iterable[int]) -> dict[tuple[str, int], ImageFont.FreeTypeFont]:
    result: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
    for size in set(sizes):
        result[("regular", size)] = ImageFont.truetype(str(font_path(family, False)), size=size)
        result[("bold", size)] = ImageFont.truetype(str(font_path(family, True)), size=size)
    return result


def inline_words(text: str) -> list[tuple[str, bool]]:
    """Strip lightweight Markdown emphasis/links, preserving visible wording."""
    segments: list[tuple[str, bool]] = []
    cursor = 0
    pattern = re.compile(r"\*\*(.+?)\*\*|\[([^\]]+)\]\([^)]+\)")
    for match in pattern.finditer(text):
        if match.start() > cursor:
            segments.append((text[cursor:match.start()], False))
        if match.group(1) is not None:
            segments.append((match.group(1), True))
        else:
            segments.append((match.group(2), False))
        cursor = match.end()
    if cursor < len(text):
        segments.append((text[cursor:], False))
    words: list[tuple[str, bool]] = []
    for segment, bold in segments:
        words.extend((word, bold) for word in re.findall(r"\S+", segment))
    return words


def measure_words(draw: ImageDraw.ImageDraw, words: list[tuple[str, bool]], fonts: dict, size: int) -> float:
    width = 0.0
    space = draw.textlength(" ", font=fonts[("regular", size)])
    for index, (word, bold) in enumerate(words):
        if index:
            width += space
        width += draw.textlength(word, font=fonts[("bold" if bold else "regular", size)])
    return width


def wrap_words(draw: ImageDraw.ImageDraw, words: list[tuple[str, bool]], max_width: int, fonts: dict, size: int) -> list[list[tuple[str, bool]]]:
    lines: list[list[tuple[str, bool]]] = []
    current: list[tuple[str, bool]] = []
    for word, bold in words:
        candidate = current + [(word, bold)]
        if current and measure_words(draw, candidate, fonts, size) > max_width:
            lines.append(current)
            current = [(word, bold)]
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines or [[]]


def draw_rich_line(draw: ImageDraw.ImageDraw, x: int, y: int, words: list[tuple[str, bool]], fonts: dict, size: int, color: str) -> None:
    space = draw.textlength(" ", font=fonts[("regular", size)])
    for index, (word, bold) in enumerate(words):
        if index:
            x += int(space)
        font = fonts[("bold" if bold else "regular", size)]
        draw.text((x, y), word, font=font, fill=color, anchor="lt")
        x += int(draw.textlength(word, font=font))


def text_block(draw: ImageDraw.ImageDraw, x: int, y: int, width: int, text: str, fonts: dict, size: int, color: str, line_gap: int, indent: int = 0) -> int:
    lines = wrap_words(draw, inline_words(text), width, fonts, size)
    for line in lines:
        draw_rich_line(draw, x + indent, y, line, fonts, size, color)
        y += line_gap
    return y


def draw_logo(canvas: Image.Image, x: int, y: int, size: int) -> None:
    logo = Image.open(LOGO).convert("RGB")
    logo.thumbnail((size, size), Image.Resampling.LANCZOS)
    canvas.paste(logo, (x + (size - logo.width) // 2, y + (size - logo.height) // 2))


def label_value(draw: ImageDraw.ImageDraw, x: int, y: int, label: str, value: str, width: int, fonts: dict, size: int, accent: str, value_size: int | None = None) -> int:
    value_size = value_size or size
    label_words = inline_words(label + ":")
    label_width = int(draw.textlength(label + ":", font=fonts[("bold", size)]))
    gap = 14
    value_x = x + label_width + gap
    value_width = max(100, width - (value_x - x))
    lines = wrap_words(draw, inline_words(value), value_width, fonts, value_size)
    draw.text((x, y), label + ":", font=fonts[("bold", size)], fill=accent, anchor="lt")
    line_gap = int(value_size * 1.35)
    for i, line in enumerate(lines):
        draw_rich_line(draw, value_x, y + i * line_gap, line, fonts, value_size, INK)
    return y + len(lines) * line_gap


def field_value(metadata: list[tuple[str, str]], key: str) -> tuple[str, str]:
    for label, value in metadata:
        if label.startswith(key):
            return label, value
    return key, ""


def draw_metadata(draw: ImageDraw.ImageDraw, canvas: Image.Image, style: dict, metadata: list[tuple[str, str]], y: int, margin: int, width: int, fonts: dict, small: int, accent: str) -> int:
    layout = style["meta"]
    wash = style["wash"]
    regular = fonts[("regular", small)]
    strong = fonts[("bold", small)]
    index = {label.split(" (")[0]: (label, value) for label, value in metadata}
    # The agency is already rendered in the letterhead; the remaining five fields stay visible.
    keys = ["Материал", "Документ", "Дата", "Кому", "От"]
    if layout in {"ledger", "inline"}:
        row_y = y
        row_bottom = y
        for col, key in enumerate(keys[:3]):
            label, value = index.get(key, (key, ""))
            label_x = margin + col * (width // 3)
            col_w = width // 3 - 24
            end_y = label_value(draw, label_x, row_y, label, value, col_w, fonts, small - 2, accent, small - 1)
            row_bottom = max(row_bottom, end_y)
        y = row_bottom + 12
        if layout == "ledger":
            draw.line((margin, y, margin + width, y), fill=wash, width=2)
            y += 18
        for key in ("Кому", "От"):
            label, value = index.get(key, (key, ""))
            end_y = label_value(draw, margin, y, label, value, width, fonts, small - 2, accent, small - 1)
            y = end_y + 8
        return y + 10

    if layout == "centered":
        # Identifier fields share a row; long address fields each receive a full-width row.
        cell_w = width // 3
        row_y = y
        row_bottom = y
        for col, key in enumerate(("Материал", "Документ", "Дата")):
            label, value = index.get(key, (key, ""))
            x = margin + col * cell_w
            draw.text((x + cell_w // 2, row_y), label + ":", font=strong, fill=accent, anchor="mt")
            val_lines = wrap_words(draw, inline_words(value), cell_w - 30, fonts, small - 2)
            for line_no, line in enumerate(val_lines):
                line_width = measure_words(draw, line, fonts, small - 2)
                draw_rich_line(draw, int(x + (cell_w - line_width) / 2), row_y + small + 7 + line_no * int(small * 1.2), line, fonts, small - 2, INK)
            row_bottom = max(row_bottom, row_y + small + 7 + len(val_lines) * int(small * 1.2))
        y = row_bottom + 18
        for key in ("Кому", "От"):
            label, value = index.get(key, (key, ""))
            draw.text((margin + width // 2, y), label + ":", font=strong, fill=accent, anchor="mt")
            y += small + 8
            lines = wrap_words(draw, inline_words(value), width - 60, fonts, small - 2)
            for line in lines:
                line_width = measure_words(draw, line, fonts, small - 2)
                draw_rich_line(draw, int(margin + (width - line_width) / 2), y, line, fonts, small - 2, INK)
                y += int(small * 1.2)
            y += 10
        return y + 8

    if layout in {"panel", "boxed", "table", "split"}:
        if layout == "panel":
            pad = 22
            # Draw the fill after sizing a conservative panel height; the border is subtle.
            panel_h = int(small * 8.6)
            draw.rounded_rectangle((margin, y, margin + width, y + panel_h), radius=8, fill=wash, outline=accent if style["frame"] == "rail" else wash, width=2)
            x = margin + pad
            inner_w = width - 2 * pad
            top = y + 16
            col_gap = 18
            col_w = (inner_w - 2 * col_gap) // 3
            for col, key in enumerate(("Материал", "Документ", "Дата")):
                label, value = index.get(key, (key, ""))
                xx = x + col * (col_w + col_gap)
                draw.text((xx, top), label.upper(), font=fonts[("bold", small - 4)], fill=accent, anchor="lt")
                draw.text((xx, top + small + 3), value, font=fonts[("bold", small - 1)], fill=INK, anchor="lt")
            yy = top + int(small * 2.5)
            for key in ("Кому", "От"):
                label, value = index.get(key, (key, ""))
                label_x = x
                label_w = int(draw.textlength(label + ":", font=fonts[("bold", small - 2)])) + 12
                draw.text((label_x, yy), label + ":", font=fonts[("bold", small - 2)], fill=accent, anchor="lt")
                content_lines = wrap_words(draw, inline_words(value), inner_w - label_w, fonts, small - 2)
                for li, words in enumerate(content_lines[:2]):
                    draw_rich_line(draw, label_x + label_w, yy + li * int(small * 1.2), words, fonts, small - 2, INK)
                yy += int(small * 1.38) * max(1, len(content_lines))
            return y + panel_h + 18

        if layout == "boxed":
            pad = 22
            row_h = int(small * 2.2)
            cell_w = width // 3
            y0 = y
            for col, key in enumerate(("Материал", "Документ", "Дата")):
                x = margin + col * cell_w
                label, value = index.get(key, (key, ""))
                draw.rectangle((x, y, x + cell_w, y + row_h), fill=wash, outline=accent, width=2)
                draw.text((x + 12, y + 8), label + ":", font=fonts[("bold", small - 4)], fill=accent, anchor="lt")
                draw.text((x + 12, y + small + 4), value, font=fonts[("regular", small - 3)], fill=INK, anchor="lt")
            y += row_h + 12
            for key in ("Кому", "От"):
                label, value = index.get(key, (key, ""))
                lines = wrap_words(draw, inline_words(value), width - 2 * pad - 24, fonts, small - 4)
                box_h = small + 12 + len(lines) * int(small * 1.2) + 12
                draw.rectangle((margin, y, margin + width, y + box_h), outline=accent, width=2)
                draw.text((margin + pad, y + 8), label + ":", font=fonts[("bold", small - 4)], fill=accent, anchor="lt")
                for i, line in enumerate(lines):
                    draw_rich_line(draw, margin + pad, y + small + 13 + i * int(small * 1.2), line, fonts, small - 4, INK)
                y += box_h + 7
            return y + 10

        if layout == "table":
            # Three compact cells, followed by full-width address rows with stacked labels.
            row_h = int(small * 2.2)
            cell_w = width // 3
            for col, key in enumerate(("Материал", "Документ", "Дата")):
                x = margin + col * cell_w
                draw.rectangle((x, y, x + cell_w, y + row_h), fill=wash, outline=accent, width=2)
                label, value = index.get(key, (key, ""))
                draw.text((x + 14, y + 9), label + ":", font=fonts[("bold", small - 3)], fill=accent, anchor="lt")
                draw.text((x + 14, y + small + 6), value, font=fonts[("regular", small - 2)], fill=INK, anchor="lt")
            y += row_h + 12
            for key in ("Кому", "От"):
                label, value = index.get(key, (key, ""))
                value_lines = wrap_words(draw, inline_words(value), width - 32, fonts, small - 3)
                row_h2 = small + 14 + len(value_lines) * int(small * 1.18) + 12
                draw.rectangle((margin, y, margin + width, y + row_h2), outline=wash, width=2)
                draw.text((margin + 14, y + 8), label + ":", font=fonts[("bold", small - 3)], fill=accent, anchor="lt")
                for i, line in enumerate(value_lines):
                    draw_rich_line(draw, margin + 14, y + small + 12 + i * int(small * 1.18), line, fonts, small - 3, INK)
                y += row_h2 + 5
            return y + 12

        if layout == "split":
            col_gap = 34
            col_w = (width - 2 * col_gap) // 3
            row_y = y
            for col, key in enumerate(("Материал", "Документ", "Дата")):
                label, value = index.get(key, (key, ""))
                x = margin + col * (col_w + col_gap)
                end = label_value(draw, x, row_y, label, value, col_w, fonts, small - 3, accent, small - 4)
                y = max(y, end)
            y += 12
            for key in ("Кому", "От"):
                label, value = index.get(key, (key, ""))
                lines = wrap_words(draw, inline_words(value), width, fonts, small - 3)
                draw.text((margin, y), label + ":", font=fonts[("bold", small - 3)], fill=accent, anchor="lt")
                y += small + 5
                for line in lines:
                    draw_rich_line(draw, margin, y, line, fonts, small - 3, INK)
                    y += int(small * 1.18)
                y += 7
            return y + 10

    return y


def draw_header(canvas: Image.Image, draw: ImageDraw.ImageDraw, style: dict, doc: Document, fonts: dict, margin: int, width: int, title_size: int, subtitle_size: int, meta_size: int) -> int:
    family = style["family"]
    accent = style["accent"]
    wash = style["wash"]
    regular = fonts[("regular", meta_size)]
    bold = fonts[("bold", meta_size)]
    variant = style["header"]
    _, organization_value = field_value(doc.metadata, "Орган")
    agency, separator, branch = organization_value.partition(", ")
    if not separator:
        branch = ""
    top = 92
    logo_size = 112
    right = margin + width

    # Optional page frame is drawn before the content.
    if style["frame"] == "thin":
        draw.rectangle((margin - 28, 68, right + 28, PAGE_H - 64), outline="#777777", width=2)
    elif style["frame"] == "double":
        draw.rectangle((margin - 30, 66, right + 30, PAGE_H - 62), outline=accent, width=2)
        draw.rectangle((margin - 22, 74, right + 22, PAGE_H - 70), outline=wash, width=2)
    elif style["frame"] == "rail":
        draw.rectangle((40, 0, 65, PAGE_H), fill=accent)

    if variant == "center":
        draw_logo(canvas, (PAGE_W - logo_size) // 2, top, logo_size)
        org_y = top + logo_size + 12
        org = agency
        org_w = draw.textlength(org, font=fonts[("bold", meta_size + 1)])
        draw.text(((PAGE_W - org_w) // 2, org_y), org, font=fonts[("bold", meta_size + 1)], fill=accent, anchor="lt")
        branch_w = draw.textlength(branch, font=fonts[("regular", meta_size - 1)])
        draw.text(((PAGE_W - branch_w) // 2, org_y + meta_size + 14), branch, font=fonts[("regular", meta_size - 1)], fill=MUTED, anchor="lt")
        rule_y = org_y + meta_size * 2 + 38
        draw.line((margin, rule_y, right, rule_y), fill=accent, width=2)
        title_y = rule_y + 30
        title_font = fonts[("bold", title_size)]
        title_w = draw.textlength(doc.title, font=title_font)
        draw.text(((PAGE_W - title_w) // 2, title_y), doc.title, font=title_font, fill=INK, anchor="lt")
        subtitle_y = title_y + title_size + 4
        subtitle_lines = wrap_words(draw, inline_words(doc.subtitle), width - 40, fonts, subtitle_size)
        for i, line in enumerate(subtitle_lines):
            line_width = measure_words(draw, line, fonts, subtitle_size)
            draw_rich_line(draw, int((PAGE_W - line_width) / 2), subtitle_y + i * int(subtitle_size * 1.24), line, fonts, subtitle_size, MUTED)
        y = subtitle_y + len(subtitle_lines) * int(subtitle_size * 1.3) + 20

    elif variant == "minimal":
        draw_logo(canvas, margin, top + 6, logo_size - 14)
        org_x = margin + logo_size + 20
        draw.text((org_x, top + 8), agency, font=fonts[("bold", meta_size - 1)], fill=accent, anchor="lt")
        draw.text((org_x, top + 46), branch, font=regular, fill=MUTED, anchor="lt")
        title_y = top + 142
        draw.text((margin, title_y), doc.title, font=fonts[("bold", title_size)], fill=INK, anchor="lt")
        subtitle_y = title_y + title_size + 12
        for i, line in enumerate(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)):
            draw_rich_line(draw, margin, subtitle_y + i * int(subtitle_size * 1.28), line, fonts, subtitle_size, MUTED)
        y = subtitle_y + int(subtitle_size * 1.35) * len(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)) + 24
        draw.line((margin, y, right, y), fill=wash, width=3)
        y += 20

    elif variant == "split":
        draw_logo(canvas, margin, top + 4, logo_size)
        org_x = margin + logo_size + 18
        draw.text((org_x, top + 16), agency, font=fonts[("bold", meta_size - 1)], fill=accent, anchor="lt")
        draw.text((org_x, top + 55), branch, font=regular, fill=MUTED, anchor="lt")
        rule_y = top + logo_size + 26
        draw.line((margin, rule_y, right, rule_y), fill=accent, width=3)
        title_y = rule_y + 24
        draw.text((margin, title_y), doc.title, font=fonts[("bold", title_size)], fill=INK, anchor="lt")
        subtitle_y = title_y + title_size + 8
        for i, line in enumerate(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)):
            draw_rich_line(draw, margin, subtitle_y + i * int(subtitle_size * 1.2), line, fonts, subtitle_size, MUTED)
        y = subtitle_y + int(subtitle_size * 1.3) * len(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)) + 18

    elif variant == "registry":
        draw_logo(canvas, margin, top + 8, 94)
        org_x = margin + 112
        draw.text((org_x, top + 15), agency, font=fonts[("bold", meta_size - 1)], fill=accent, anchor="lt")
        draw.text((org_x, top + 52), branch, font=regular, fill=MUTED, anchor="lt")
        title_y = top + 138
        draw.line((margin, title_y - 14, right, title_y - 14), fill=accent, width=2)
        draw.text((margin, title_y), doc.title, font=fonts[("bold", title_size)], fill=INK, anchor="lt")
        subtitle_y = title_y + title_size + 8
        for i, line in enumerate(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)):
            draw_rich_line(draw, margin, subtitle_y + i * int(subtitle_size * 1.22), line, fonts, subtitle_size, MUTED)
        y = subtitle_y + int(subtitle_size * 1.33) * len(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)) + 18

    elif variant == "archive":
        draw_logo(canvas, margin, top + 4, 100)
        draw.text((margin + 120, top + 14), agency, font=fonts[("bold", meta_size)], fill=accent, anchor="lt")
        draw.text((margin + 120, top + 49), branch, font=fonts[("regular", meta_size - 1)], fill=MUTED, anchor="lt")
        y = top + 132
        draw.line((margin, y, right, y), fill=accent, width=3)
        draw.line((margin, y + 8, right, y + 8), fill=wash, width=2)
        title_y = y + 28
        draw.text((margin, title_y), doc.title, font=fonts[("bold", title_size)], fill=INK, anchor="lt")
        subtitle_y = title_y + title_size + 6
        for i, line in enumerate(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)):
            draw_rich_line(draw, margin, subtitle_y + i * int(subtitle_size * 1.23), line, fonts, subtitle_size, MUTED)
        y = subtitle_y + int(subtitle_size * 1.3) * len(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)) + 18

    elif variant == "memo":
        draw_logo(canvas, margin, top + 2, 100)
        org_x = margin + 120
        draw.text((org_x, top + 10), agency, font=fonts[("bold", meta_size - 1)], fill=accent, anchor="lt")
        draw.text((org_x, top + 47), branch, font=regular, fill=MUTED, anchor="lt")
        right_label = "Материал IB-MC-0001"
        label_w = draw.textlength(right_label, font=fonts[("regular", meta_size - 2)])
        draw.text((right - label_w, top + 92), right_label, font=fonts[("regular", meta_size - 2)], fill=MUTED, anchor="lt")
        title_y = top + 137
        draw.line((margin, title_y - 12, right, title_y - 12), fill=wash, width=3)
        draw.text((margin, title_y), doc.title, font=fonts[("bold", title_size)], fill=INK, anchor="lt")
        subtitle_y = title_y + title_size + 6
        for i, line in enumerate(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)):
            draw_rich_line(draw, margin, subtitle_y + i * int(subtitle_size * 1.2), line, fonts, subtitle_size, MUTED)
        y = subtitle_y + int(subtitle_size * 1.3) * len(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)) + 18

    elif variant == "rail":
        draw_logo(canvas, margin, top + 4, 100)
        org_x = margin + 118
        draw.text((org_x, top + 8), agency, font=fonts[("bold", meta_size - 1)], fill=accent, anchor="lt")
        draw.text((org_x, top + 43), branch, font=regular, fill=MUTED, anchor="lt")
        title_y = top + 134
        draw.text((margin, title_y), doc.title, font=fonts[("bold", title_size)], fill=INK, anchor="lt")
        subtitle_y = title_y + title_size + 8
        for i, line in enumerate(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)):
            draw_rich_line(draw, margin, subtitle_y + i * int(subtitle_size * 1.2), line, fonts, subtitle_size, MUTED)
        y = subtitle_y + int(subtitle_size * 1.28) * len(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)) + 22

    elif variant == "double":
        draw_logo(canvas, margin, top + 3, 102)
        org_x = margin + 122
        draw.text((org_x, top + 11), agency, font=fonts[("bold", meta_size - 2)], fill=accent, anchor="lt")
        draw.text((org_x, top + 48), branch, font=regular, fill=MUTED, anchor="lt")
        y = top + 133
        draw.line((margin, y, right, y), fill=accent, width=3)
        draw.line((margin, y + 9, right, y + 9), fill=wash, width=2)
        title_y = y + 26
        title_w = draw.textlength(doc.title, font=fonts[("bold", title_size)])
        draw.text(((PAGE_W - title_w) // 2, title_y), doc.title, font=fonts[("bold", title_size)], fill=INK, anchor="lt")
        subtitle_y = title_y + title_size + 6
        subtitle_lines = wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)
        for i, line in enumerate(subtitle_lines):
            line_w = measure_words(draw, line, fonts, subtitle_size)
            draw_rich_line(draw, int((PAGE_W - line_w) / 2), subtitle_y + i * int(subtitle_size * 1.2), line, fonts, subtitle_size, MUTED)
        y = subtitle_y + int(subtitle_size * 1.3) * len(subtitle_lines) + 18

    elif variant == "modern":
        draw_logo(canvas, margin, top + 1, 96)
        org_x = margin + 115
        draw.text((org_x, top + 7), agency, font=fonts[("bold", meta_size - 2)], fill=accent, anchor="lt")
        draw.text((org_x, top + 43), branch, font=fonts[("regular", meta_size - 1)], fill=MUTED, anchor="lt")
        title_y = top + 137
        draw.text((margin, title_y), doc.title, font=fonts[("bold", title_size)], fill=INK, anchor="lt")
        subtitle_y = title_y + title_size + 5
        for i, line in enumerate(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)):
            draw_rich_line(draw, margin, subtitle_y + i * int(subtitle_size * 1.2), line, fonts, subtitle_size, MUTED)
        y = subtitle_y + int(subtitle_size * 1.3) * len(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)) + 18

    else:  # classic horizontal letterhead
        draw_logo(canvas, margin, top + 4, logo_size)
        org_x = margin + logo_size + 20
        draw.text((org_x, top + 8), agency, font=fonts[("bold", meta_size - 2)], fill=accent, anchor="lt")
        draw.text((org_x, top + 45), branch, font=fonts[("regular", meta_size)], fill=accent, anchor="lt")
        rule_y = top + logo_size + 24
        draw.line((margin, rule_y, right, rule_y), fill=accent, width=2)
        title_y = rule_y + 25
        draw.text((margin, title_y), doc.title, font=fonts[("bold", title_size)], fill=INK, anchor="lt")
        subtitle_y = title_y + title_size + 6
        for i, line in enumerate(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)):
            draw_rich_line(draw, margin, subtitle_y + i * int(subtitle_size * 1.2), line, fonts, subtitle_size, MUTED)
        y = subtitle_y + int(subtitle_size * 1.3) * len(wrap_words(draw, inline_words(doc.subtitle), width, fonts, subtitle_size)) + 18

    y = draw_metadata(draw, canvas, style, doc.metadata, y, margin, width, fonts, meta_size, accent)
    if variant in {"classic", "registry", "memo", "double"}:
        draw.line((margin, y, right, y), fill=wash if variant != "registry" else accent, width=2)
        y += 24
    return y


def render_body(canvas: Image.Image, draw: ImageDraw.ImageDraw, style: dict, blocks: list[tuple[str, str, str | None]], fonts: dict, start_y: int, margin: int, width: int, body_size: int, variant_index: int) -> tuple[int, int]:
    accent = style["accent"]
    family = style["family"]
    line_gap = int(body_size * (1.42 if family == "serif" else 1.38))
    y = start_y
    signature_y: int | None = None
    list_indent = int(body_size * 2.1)
    section_no = 0

    for kind, text, marker in blocks:
        if kind == "heading":
            section_no += 1
            y += int(body_size * 0.72)
            heading_font = fonts[("bold", body_size + 1)]
            mode = style["sections"]
            if mode == "left_bar":
                draw.rounded_rectangle((margin, y + 2, margin + 8, y + body_size + 13), radius=3, fill=accent)
                draw.text((margin + 24, y), text, font=heading_font, fill=accent, anchor="lt")
            elif mode == "center_rule":
                w = draw.textlength(text, font=heading_font)
                draw.text(((PAGE_W - w) // 2, y), text, font=heading_font, fill=accent, anchor="lt")
                y += body_size + 18
                draw.line((margin, y, margin + width, y), fill=style["wash"], width=2)
                y += 7
            elif mode == "boxed":
                h = body_size + 22
                draw.rectangle((margin, y - 4, margin + width, y + h), fill=style["wash"])
                draw.text((margin + 14, y + 1), text, font=heading_font, fill=accent, anchor="lt")
            elif mode == "numbered_bar":
                draw.text((margin, y), f"0{section_no}", font=fonts[("bold", body_size - 2)], fill=accent, anchor="lt")
                draw.text((margin + 64, y), text, font=heading_font, fill=accent, anchor="lt")
                draw.line((margin + 64, y + body_size + 11, margin + width, y + body_size + 11), fill=style["wash"], width=2)
            elif mode == "double_rule":
                draw.text((margin, y), text, font=heading_font, fill=accent, anchor="lt")
                draw.line((margin, y + body_size + 12, margin + width, y + body_size + 12), fill=accent, width=2)
                draw.line((margin, y + body_size + 18, margin + width, y + body_size + 18), fill=style["wash"], width=1)
            elif mode == "underline":
                draw.text((margin, y), text, font=heading_font, fill=accent, anchor="lt")
                text_w = min(width, int(draw.textlength(text, font=heading_font)))
                draw.line((margin, y + body_size + 12, margin + text_w, y + body_size + 12), fill=accent, width=2)
            elif mode == "simple":
                draw.text((margin, y), text, font=heading_font, fill=INK, anchor="lt")
            else:
                draw.text((margin, y), text, font=heading_font, fill=accent, anchor="lt")
                draw.line((margin, y + body_size + 11, margin + width, y + body_size + 11), fill=style["wash"], width=2)
            y += body_size + 30
            continue

        if kind == "list":
            number = (marker or "") + "."
            number_font = fonts[("bold", body_size)]
            draw.text((margin, y), number, font=number_font, fill=accent, anchor="lt")
            y = text_block(draw, margin + list_indent, y, width - list_indent, text, fonts, body_size, INK, line_gap)
            y += int(body_size * 0.42)
            continue

        if text.strip() == "С уважением,":
            y += int(body_size * 0.6)
            y = text_block(draw, margin, y, width, text, fonts, body_size, INK, line_gap)
            y += int(body_size * 0.35)
            signature_y = y
        else:
            y = text_block(draw, margin, y, width, text, fonts, body_size, INK, line_gap)
            if text.startswith("Подпись:"):
                signature_y = y
            y += int(body_size * 0.58)

    return y, signature_y or y


def render_one(doc: Document, style: dict, out_path: Path) -> tuple[int, int]:
    canvas = Image.new("RGB", (PAGE_W, PAGE_H), PAPER)
    draw = ImageDraw.Draw(canvas)
    margin = 142
    if style["frame"] in {"thin", "double"}:
        margin += 10
    if style["frame"] == "rail":
        margin += 20
    width = PAGE_W - margin * 2

    title_size = 66 if style["family"] == "serif" else 62
    subtitle_size = 30
    meta_size = 28
    # The body is shrunk only when the complete page would otherwise overflow.
    for body_size in range(30, 23, -1):
        fonts = load_fonts(style["family"], (title_size, subtitle_size, meta_size + 2, meta_size + 1, meta_size, meta_size - 1, meta_size - 2, meta_size - 3, meta_size - 4, body_size + 1, body_size, body_size - 2, 22))
        candidate = Image.new("RGB", (PAGE_W, PAGE_H), PAPER)
        cdraw = ImageDraw.Draw(candidate)
        body_start = draw_header(candidate, cdraw, style, doc, fonts, margin, width, title_size, subtitle_size, meta_size)
        end_y, _ = render_body(candidate, cdraw, style, doc.blocks, fonts, body_start, margin, width, body_size, int(style["n"]))
        bottom_limit = PAGE_H - 167
        if end_y <= bottom_limit:
            canvas = candidate
            draw = ImageDraw.Draw(canvas)
            break
    else:
        raise ValueError(f"Content will not fit on one page for variant {style['n']}")

    # The footer carries only a user-assigned document ID and a page number.
    footer_y = PAGE_H - 116
    draw.line((margin, footer_y - 24, PAGE_W - margin, footer_y - 24), fill=style["wash"], width=2)
    draw.text((margin, footer_y), "IB-MC-0001-01", font=fonts[("bold", 22)], fill=style["accent"], anchor="lt")
    draw.text((PAGE_W - margin, footer_y), "1", font=fonts[("regular", 22)], fill=MUTED, anchor="rt")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG", optimize=True, dpi=(200, 200))
    return canvas.width, canvas.height


def write_index(doc: Document, output: Path) -> None:
    descriptions = [
        "Контрастная классическая шапка, засечковая гарнитура, спокойные линейки.",
        "Центрированная эмблема и заголовок, симметричная адресная зона.",
        "Современная ведомственная компоновка с компактной реквизитной панелью.",
        "Раздельные блоки адресата и отправителя, строгая двухколоночная структура.",
        "Реестровая таблица реквизитов и архивные прямоугольные разделители.",
        "Минималистичная типографика и широкие белые поля без рамки.",
        "Книжный архивный лист с тонкой рамкой и нейтральными подложками заголовков.",
        "Классическая юридическая записка с адресной карточкой и лаконичной шапкой.",
        "Узкая ведомственная боковая полоса, компактная шапка, нейтральная палитра.",
        "Строгая монохромная композиция с двойными тонкими разделителями.",
    ]
    lines = [
        "# Десять вариантов оформления запроса IB-MC-0001-01",
        "",
        "Все изображения построены из одного текста Markdown-запроса и содержат одинаковые реквизиты и формулировки. Размер каждой страницы — A4, 200 dpi. Различается только типографика и композиция.",
        "",
        "**Для выбора:** напишите номер варианта (01–10) или название стиля. После выбора выбранное оформление можно применить к основному PNG/PDF и затем к другим документам.",
        "",
        "Подпись в каждом изображении оставлена пустой. Графическая печать и изображение подписи не добавлялись; номер документа — присвоенный пользователем ID, не отметка о регистрации. Факт подписания, регистрации, издания или отправки не подтверждён.",
        "",
        "В текст вариантов не включена ссылка на полномочие требовать запись: статус/объём полномочий подписанта и применимость конкретной нормы к этому запросу отдельно не подтверждены.",
        "",
    ]
    for style, description in zip(STYLES, descriptions):
        filename = f"{style['n']}_{style['slug']}.png"
        lines.extend((f"## {style['n']} · {style['label']}", "", description, "", f"[Открыть PNG](./{filename})", "", f'<img src="{filename}" alt="Вариант {style["n"]}: {style["label"]}" width="420">', ""))
    (output / "README.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    if not SOURCE.is_file():
        print(f"Canonical Markdown not found: {SOURCE}", file=sys.stderr)
        return 2
    if not LOGO.is_file():
        print(f"Brand emblem not found: {LOGO}", file=sys.stderr)
        return 2
    doc = parse_markdown(SOURCE)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for style in STYLES:
        target = OUTPUT / f"{style['n']}_{style['slug']}.png"
        width, height = render_one(doc, style, target)
        print(f"{target.relative_to(ROOT)} — {width}×{height}")
    write_index(doc, OUTPUT)
    print(f"Index: {(OUTPUT / 'README.md').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
