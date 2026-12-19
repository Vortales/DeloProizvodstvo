#!/usr/bin/env python3
"""Convert the supplied Majestic RP legal-base DOCX into a searchable Markdown reference.

The conversion preserves the source paragraphs, replaces naked URLs with Markdown
hyperlinks, and deliberately excludes the prompt-like postscript found after the
last source block. It does not verify that the forum pages are current.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from zipfile import BadZipFile, ZipFile
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source_data" / "unpacked" / "Majestic РП Memphis.docx"
OUTPUT = ROOT / "reference" / "Законодательная_база.md"
INDEX = ROOT / "reference" / "Реестр_источников.md"
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
SECTION_HEAD_RE = re.compile(
    r"^(?:Глава\s+[IVXLCDM\d]+\b|Раздел\s+\d+\b|Статья\s+\d+(?:\.\d+)*\b|"
    r"Приложение\s+№?\s*\d+\b)",
    re.IGNORECASE,
)
PROMPT_POSTSCRIPT_RE = re.compile(
    r"^Действую согласно промт[ау].*в конце ответа всегда отвечай", re.IGNORECASE
)


def paragraph_text(paragraph: ET.Element) -> str:
    pieces: list[str] = []
    for node in paragraph.iter():
        if node.tag == f"{{{NS['w']}}}t":
            pieces.append(node.text or "")
        elif node.tag == f"{{{NS['w']}}}tab":
            pieces.append("\t")
        elif node.tag == f"{{{NS['w']}}}br":
            pieces.append("\n")
    return "".join(pieces).strip()


def trim_url(raw: str) -> tuple[str, str]:
    """Keep URL punctuation balanced; return (URL, punctuation to render after it)."""
    url = raw
    trailing = ""
    while url and url[-1] in ".,;:!?":
        trailing = url[-1] + trailing
        url = url[:-1]
    while url.endswith(")") and url.count(")") > url.count("("):
        trailing = ")" + trailing
        url = url[:-1]
    while url.endswith("]") and url.count("]") > url.count("["):
        trailing = "]" + trailing
        url = url[:-1]
    return url, trailing


def linkify(text: str) -> str:
    def replace(match: re.Match[str]) -> str:
        url, trailing = trim_url(match.group(0))
        safe_url = url.replace("(", "%28").replace(")", "%29")
        return f"[ссылка]({safe_url}){trailing}"

    return URL_RE.sub(replace, text)


def classify(title: str) -> str:
    value = title.casefold()
    if any(token in value for token in ("уголовный кодекс", "процессуальный кодекс", "кодекс", "конституци", "закон ", "закон\"", " закон")):
        return "Нормативный акт"
    if any(token in value for token in ("устав", "регламент")):
        return "Устав / регламент"
    if any(token in value for token in ("прецедент", "разъяснен", "толкован")):
        return "Практика / разъяснение"
    if any(token in value for token in ("формы подачи", "шаблон", "правила подачи", "заявление на")):
        return "Форма / вспомогательный материал"
    return "Вспомогательный материал"


def extract_segments() -> tuple[list[str], list[dict[str, object]], list[str]]:
    if not SOURCE.is_file():
        raise FileNotFoundError(
            f"Missing {SOURCE}. Run `python scripts/unpack_sources.py` first."
        )
    try:
        with ZipFile(SOURCE) as docx:
            xml = ET.fromstring(docx.read("word/document.xml"))
    except (BadZipFile, KeyError, ET.ParseError) as exc:
        raise ValueError(f"Cannot read the source DOCX: {exc}") from exc

    body = xml.find("w:body", NS)
    if body is None:
        raise ValueError("DOCX has no main document body")
    lines = [paragraph_text(p) for p in body.findall("w:p", NS)]
    lines = [line for line in lines if line]

    metadata = lines[:3]
    segments: list[dict[str, object]] = []
    i = 0
    while i < len(lines):
        if lines[i] != "{":
            i += 1
            continue
        i += 1
        while i < len(lines) and not lines[i]:
            i += 1
        if i >= len(lines) or lines[i] in ("{", "}"):
            raise ValueError("Unexpected content after a source-block opening brace")
        title = lines[i]
        i += 1
        if i >= len(lines) or not re.match(r"^https?://", lines[i], re.IGNORECASE):
            raise ValueError(f"No source URL following title {title!r}")
        source_url = lines[i]
        i += 1
        paragraphs: list[str] = []
        while i < len(lines) and lines[i] != "}":
            if lines[i] == "{":
                raise ValueError(f"Unexpected nested source block under {title!r}")
            paragraphs.append(lines[i])
            i += 1
        if i >= len(lines):
            raise ValueError(f"Unclosed source block: {title!r}")
        i += 1
        segments.append({"title": title, "url": source_url, "paragraphs": paragraphs})

    tail = lines[i:]
    # The input contains one non-legal, prompt-like line after the last closing brace.
    # Keep it out of the searchable law corpus and report the exclusion in the header.
    filtered_tail = [line for line in tail if not PROMPT_POSTSCRIPT_RE.match(line)]
    return metadata, segments, filtered_tail


def make_body_line(text: str) -> str:
    escaped = linkify(text)
    if SECTION_HEAD_RE.match(text):
        return "### " + escaped
    # Avoid accidentally turning source text that begins with Markdown syntax into
    # formatting; numbered legal clauses remain plain text, as in the source.
    if escaped.startswith("<") and not escaped.startswith("[ссылка]"):
        escaped = "\\<" + escaped[1:]
    return escaped


def main() -> int:
    try:
        metadata, segments, tail = extract_segments()
    except (FileNotFoundError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    if not segments:
        print("No source blocks found in the DOCX", file=sys.stderr)
        return 1

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Законодательная база и вспомогательные материалы — Majestic RP | Memphis",
        "",
        "> Текст перенесён из предоставленного DOCX без проверки действующей редакции на форуме.",
        "> URL показаны только как Markdown-гиперссылки. Для процессуального документа проверяйте",
        "> название нормы, статью, редакцию и применимость; при отсутствии точного основания не подставляйте догадки.",
        f"> Метаданные исходника: {'; '.join(metadata[1:]) if len(metadata) > 1 else 'не указаны'}. Блоков: {len(segments)}.",
        "> Извлечённая после последнего блока строка с инструкцией для агента не включена в корпус норм: это не правовой источник.",
        "",
        "---",
        "",
    ]

    index_lines = [
        "# Реестр источников",
        "",
        f"Сформирован из `Majestic РП Memphis.docx`: **{len(segments)}** исходных блоков.",
        "Содержимое сохранено в [полном текстовом корпусе](Законодательная_база.md).",
        "Категории ориентировочные; наличие ссылки не подтверждает актуальность публикации.",
        "",
        "| № | Материал | Категория | Источник |",
        "|---:|---|---|---|",
    ]

    for number, segment in enumerate(segments, 1):
        title = str(segment["title"])
        url = str(segment["url"])
        body = list(segment["paragraphs"])
        anchor = f"section-{number:02d}"
        safe_title = title.replace("|", "\\|").replace("\n", " ")
        category = classify(title)
        index_lines.append(
            f"| {number:02d} | [{safe_title}](Законодательная_база.md#{anchor}) | "
            f"{category} | [исходная публикация]({url}) |"
        )
        lines.extend([
            f'<a id="{anchor}"></a>',
            f"## {number:02d}. {title}",
            "",
            f"[Исходная публикация]({url})",
            "",
        ])
        for paragraph in body:
            lines.append(make_body_line(paragraph))
            lines.append("")
        lines.extend(["---", ""])

    if tail:
        lines.extend([
            "<!-- Non-empty content after all source blocks was excluded by the exporter. -->",
            "",
        ])

    OUTPUT.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    INDEX.write_text("\n".join(index_lines).rstrip() + "\n", encoding="utf-8")
    print(f"Source blocks exported: {len(segments)}")
    print(f"Full reference: {OUTPUT.relative_to(ROOT)} ({OUTPUT.stat().st_size:,} bytes)")
    print(f"Index: {INDEX.relative_to(ROOT)} ({INDEX.stat().st_size:,} bytes)")
    print("No live legal/currentness verification was performed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
