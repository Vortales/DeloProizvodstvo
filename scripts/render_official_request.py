#!/usr/bin/env python3
"""Render the canonical IB-MC-0001-01 Markdown request to one restrained A4 PNG/PDF.

Requires Pillow. The signatory area is intentionally left blank. This renderer never
draws a signature or adds a stamp, registration mark, approval mark, or dispatch mark.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DOC_PATH = ROOT / "cases/IB-MC-0001/03_Процессуальные_документы/IB-MC-0001-01_Запрос_видеозаписи.md"
PNG_PATH = DOC_PATH.with_suffix(".png")
PDF_PATH = DOC_PATH.with_suffix(".pdf")
LOGO_PATH = ROOT / "assets/branding/gerb_ib.png"

PAGE_W, PAGE_H = 1654, 2339  # A4 at 200 dpi
DPI = 200
MARGIN_X = 142
CONTENT_W = PAGE_W - 2 * MARGIN_X
PAPER = (255, 255, 255)
INK = (25, 25, 25)
SECONDARY = (65, 65, 65)
RULE = (125, 125, 125)
FONT_ROOT = Path("/usr/share/fonts/truetype/dejavu")
FONT_FILES = {
    "serif": FONT_ROOT / "DejaVuSerif.ttf",
    "serif_bold": FONT_ROOT / "DejaVuSerif-Bold.ttf",
    "sans": FONT_ROOT / "DejaVuSans.ttf",
    "sans_bold": FONT_ROOT / "DejaVuSans-Bold.ttf",
}
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
FIELD_RE = re.compile(r"^\*\*(.+?):\*\*\s*(.*)$")
ITEM_RE = re.compile(r"^(\d+)\.\s+(.*)$")


@dataclass
class Block:
    kind: str
    text: str
    number: str | None = None


@dataclass
class Request:
    title: str = ""
    subtitle: str = ""
    fields: dict[str, str] = field(default_factory=dict)
    blocks: list[Block] = field(default_factory=list)
    closing: list[str] = field(default_factory=list)


def parse_markdown(path: Path) -> Request:
    request = Request()
    paragraph: list[str] = []
    in_closing = False
    saw_title = False

    def flush_paragraph() -> None:
        if paragraph:
            text = " ".join(part.strip() for part in paragraph if part.strip())
            if text:
                request.blocks.append(Block("paragraph", text))
            paragraph.clear()

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            flush_paragraph()
            continue
        if line.startswith("<img "):
            continue
        if line.startswith("# "):
            flush_paragraph()
            request.title = line[2:].strip()
            saw_title = True
            continue
        if line.startswith("## "):
            flush_paragraph()
            heading = line[3:].strip()
            if saw_title and not request.subtitle and not request.fields and not request.blocks:
                request.subtitle = heading
            else:
                request.blocks.append(Block("heading", heading))
            continue
        if line == "---":
            flush_paragraph()
            continue
        if line == "С уважением,":
            flush_paragraph()
            in_closing = True
            request.closing.append(line)
            continue
        if in_closing:
            closing_line = re.sub(r"<br\s*/?>\s*$", "", line, flags=re.IGNORECASE).strip()
            if closing_line.startswith("**") and closing_line.endswith("**"):
                request.closing.append(closing_line[2:-2].strip())
            else:
                request.closing.append(closing_line.replace("  ", " ").strip())
            continue
        match = FIELD_RE.match(line)
        if match and not request.blocks:
            flush_paragraph()
            value = re.sub(r"<br\s*/?>\s*$", "", match.group(2).strip(), flags=re.IGNORECASE)
            request.fields[match.group(1).strip()] = value.replace("  ", " ")
            continue
        item = ITEM_RE.match(line)
        if item:
            flush_paragraph()
            request.blocks.append(Block("item", item.group(2).strip(), item.group(1)))
            continue
        paragraph.append(line)
    flush_paragraph()

    required = ("Орган", "Материал", "Документ", "Дата", "Кому", "От")
    missing = [key for key in required if key not in request.fields]
    if not request.title or not request.subtitle or missing or not request.blocks:
        raise ValueError(f"Request Markdown is incomplete. Missing fields: {', '.join(missing)}")
    if len(request.closing) < 3:
        raise ValueError("Request Markdown has no complete signatory block.")
    return request


def load_fonts(sizes: set[int]) -> dict[tuple[str, int], ImageFont.FreeTypeFont]:
    fonts: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
    for size in sizes:
        for role, path in FONT_FILES.items():
            if not path.is_file():
                raise FileNotFoundError(f"Required font is unavailable: {path}")
            fonts[(role, size)] = ImageFont.truetype(str(path), size)
    return fonts


def inline_tokens(text: str) -> list[tuple[str, bool]]:
    tokens: list[tuple[str, bool]] = []
    cursor = 0
    for match in BOLD_RE.finditer(text):
        tokens.extend((word, False) for word in text[cursor:match.start()].split())
        tokens.extend((word, True) for word in match.group(1).split())
        cursor = match.end()
    tokens.extend((word, False) for word in text[cursor:].split())
    merged: list[tuple[str, bool]] = []
    for word, bold in tokens:
        if re.fullmatch(r"[.,;:!?…]+", word) and merged:
            previous, previous_bold = merged[-1]
            merged[-1] = (previous + word, previous_bold)
        else:
            merged.append((word, bold))
    return merged


def word_width(draw: ImageDraw.ImageDraw, word: str, bold: bool, fonts: dict, size: int) -> float:
    font = fonts[("serif_bold" if bold else "serif", size)]
    return draw.textlength(word, font=font)


def token_width(draw: ImageDraw.ImageDraw, tokens: list[tuple[str, bool]], fonts: dict, size: int) -> float:
    if not tokens:
        return 0.0
    space = draw.textlength(" ", font=fonts[("serif", size)])
    return sum(word_width(draw, word, bold, fonts, size) for word, bold in tokens) + space * (len(tokens) - 1)


def wrap_tokens(draw: ImageDraw.ImageDraw, text: str, max_width: int, fonts: dict, size: int) -> list[list[tuple[str, bool]]]:
    tokens = inline_tokens(text)
    lines: list[list[tuple[str, bool]]] = []
    current: list[tuple[str, bool]] = []
    for token in tokens:
        candidate = current + [token]
        if current and token_width(draw, candidate, fonts, size) > max_width:
            lines.append(current)
            current = [token]
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines or [[]]


def draw_tokens(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    tokens: list[tuple[str, bool]],
    fonts: dict,
    size: int,
    max_width: int | None = None,
    justify: bool = False,
) -> None:
    if not tokens:
        return
    base_space = draw.textlength(" ", font=fonts[("serif", size)])
    natural_width = token_width(draw, tokens, fonts, size)
    extra_space = 0.0
    if justify and max_width and len(tokens) > 1:
        extra_space = max(0.0, (max_width - natural_width) / (len(tokens) - 1))
    for index, (word, bold) in enumerate(tokens):
        font = fonts[("serif_bold" if bold else "serif", size)]
        draw.text((round(x), y), word, font=font, fill=INK, anchor="lt")
        x += round(draw.textlength(word, font=font))
        if index < len(tokens) - 1:
            x += round(base_space + extra_space)


def draw_paragraph(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    width: int,
    text: str,
    fonts: dict,
    size: int,
    line_height: int,
    justify: bool = False,
) -> int:
    lines = wrap_tokens(draw, text, width, fonts, size)
    for index, line in enumerate(lines):
        is_last = index == len(lines) - 1
        draw_tokens(draw, x, y, line, fonts, size, width, justify and not is_last)
        y += line_height
    return y


def draw_metadata_line(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    width: int,
    label: str,
    value: str,
    fonts: dict,
    size: int,
    line_height: int,
) -> int:
    label_font = fonts[("serif_bold", size)]
    label_width = draw.textlength(label, font=label_font)
    draw.text((x, y), label, font=label_font, fill=INK, anchor="lt")
    value_x = x + round(label_width) + 10
    value_width = max(100, width - round(label_width) - 10)
    lines = wrap_tokens(draw, value, value_width, fonts, size)
    for index, line in enumerate(lines):
        draw_tokens(draw, value_x if index == 0 else x + round(label_width) + 10, y + index * line_height, line, fonts, size)
    return y + len(lines) * line_height


def draw_header(canvas: Image.Image, request: Request, fonts: dict) -> int:
    draw = ImageDraw.Draw(canvas)
    org_first, separator, org_second = request.fields["Орган"].partition(", ")
    logo = Image.open(LOGO_PATH).convert("RGBA")
    logo.thumbnail((108, 108), Image.Resampling.LANCZOS)
    canvas.alpha_composite(logo, (MARGIN_X, 76))

    org_x = MARGIN_X + 130
    org_font = fonts[("sans_bold", 28)]
    branch_font = fonts[("sans", 24)]
    draw.text((org_x, 91), org_first, font=org_font, fill=INK, anchor="lt")
    if separator and org_second:
        draw.text((org_x, 133), org_second, font=branch_font, fill=SECONDARY, anchor="lt")

    draw.line((MARGIN_X, 214, PAGE_W - MARGIN_X, 214), fill=RULE, width=2)

    title_font = fonts[("serif_bold", 50)]
    title_width = draw.textlength(request.title, font=title_font)
    draw.text(((PAGE_W - title_width) / 2, 240), request.title, font=title_font, fill=INK, anchor="lt")

    subtitle_font = fonts[("serif", 27)]
    subtitle_draw = ImageDraw.Draw(canvas)
    subtitle_width = subtitle_draw.textlength(request.subtitle, font=subtitle_font)
    subtitle_y = 304
    if subtitle_width <= CONTENT_W:
        subtitle_draw.text(((PAGE_W - subtitle_width) / 2, subtitle_y), request.subtitle, font=subtitle_font, fill=INK, anchor="lt")
        y = subtitle_y + 45
    else:
        lines = wrap_tokens(subtitle_draw, request.subtitle, CONTENT_W, fonts, 27)
        for line in lines:
            line_width = token_width(subtitle_draw, line, fonts, 27)
            draw_tokens(subtitle_draw, round((PAGE_W - line_width) / 2), subtitle_y, line, fonts, 27)
            subtitle_y += 38
        y = subtitle_y + 8

    meta_size = 23
    label_font = fonts[("serif_bold", meta_size)]
    normal_font = fonts[("serif", meta_size)]
    triplet = (("Материал", MARGIN_X), ("Документ", MARGIN_X + 470), ("Дата", MARGIN_X + 990))
    for key, x in triplet:
        value = request.fields[key]
        label = f"{key}:"
        draw.text((x, y), label, font=label_font, fill=INK, anchor="lt")
        value_x = x + round(draw.textlength(label, font=label_font)) + 8
        draw.text((value_x, y), value, font=normal_font, fill=INK, anchor="lt")
    y += 39

    for key in ("Кому", "От"):
        y = draw_metadata_line(draw, MARGIN_X, y, CONTENT_W, f"{key}:", request.fields[key], fonts, 23, 31)
    y += 10
    draw.line((MARGIN_X, y, PAGE_W - MARGIN_X, y), fill=(175, 175, 175), width=1)
    return y + 27


def draw_body(canvas: Image.Image, request: Request, fonts: dict, size: int) -> int:
    draw = ImageDraw.Draw(canvas)
    line_height = round(size * 1.43)
    y = draw_header(canvas, request, fonts)
    for block in request.blocks:
        if block.kind == "heading":
            y += 9
            draw.text((MARGIN_X, y), block.text, font=fonts[("serif_bold", size + 1)], fill=INK, anchor="lt")
            y += round(size * 1.72)
        elif block.kind == "item":
            number = f"{block.number}."
            number_font = fonts[("serif_bold", size)]
            draw.text((MARGIN_X, y), number, font=number_font, fill=INK, anchor="lt")
            y = draw_paragraph(draw, MARGIN_X + 44, y, CONTENT_W - 44, block.text, fonts, size, line_height)
            y += 9
        else:
            y = draw_paragraph(draw, MARGIN_X, y, CONTENT_W, block.text, fonts, size, line_height)
            y += 11
    return y


def render() -> tuple[Path, Path]:
    if not DOC_PATH.is_file() or not LOGO_PATH.is_file():
        raise FileNotFoundError("The canonical request Markdown or IB emblem is missing.")
    request = parse_markdown(DOC_PATH)
    if "ID 78056" not in request.fields["Кому"] or "ID 85028" not in request.fields["От"]:
        raise ValueError("The recipient and signatory IDs must remain once in the request requisites.")

    for size in (27, 26, 25, 24, 23):
        font_sizes = {size, size + 1, 20, 22, 23, 24, 27, 28, 50}
        fonts = load_fonts(font_sizes)
        canvas = Image.new("RGBA", (PAGE_W, PAGE_H), PAPER + (255,))
        body_end = draw_body(canvas, request, fonts, size)
        closing_top = body_end + 12
        closing_end = closing_top + 31 + 105 + 33 + 31
        if closing_end <= PAGE_H - 150:
            break
    else:
        raise ValueError("The request body does not fit on one A4 page at a readable size.")

    draw = ImageDraw.Draw(canvas)
    close_font = fonts[("serif", 24)]
    name_font = fonts[("serif_bold", 24)]
    role_font = fonts[("serif", 22)]
    draw.text((MARGIN_X, closing_top), request.closing[0], font=close_font, fill=INK, anchor="lt")
    name_y = closing_top + 138  # unfilled physical-signature area; no simulated signature
    draw.text((MARGIN_X, name_y), request.closing[1], font=name_font, fill=INK, anchor="lt")
    draw.text((MARGIN_X, name_y + 36), request.closing[2], font=role_font, fill=INK, anchor="lt")

    footer_line_y = PAGE_H - 111
    draw.line((MARGIN_X, footer_line_y, PAGE_W - MARGIN_X, footer_line_y), fill=(175, 175, 175), width=1)
    footer_font = fonts[("serif_bold", 20)]
    page_font = fonts[("serif", 20)]
    draw.text((MARGIN_X, PAGE_H - 83), request.fields["Документ"], font=footer_font, fill=SECONDARY, anchor="lt")
    draw.text((PAGE_W - MARGIN_X, PAGE_H - 83), "1", font=page_font, fill=SECONDARY, anchor="rt")

    rgb = canvas.convert("RGB")
    PNG_PATH.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(PNG_PATH, format="PNG", optimize=True, dpi=(DPI, DPI))
    rgb.save(PDF_PATH, format="PDF", resolution=float(DPI), quality=100)
    return PNG_PATH, PDF_PATH


if __name__ == "__main__":
    png, pdf = render()
    print(f"PNG: {png.relative_to(ROOT)}")
    print(f"PDF: {pdf.relative_to(ROOT)}")
    print("Signature: intentionally blank; no signature or stamp was fabricated.")
