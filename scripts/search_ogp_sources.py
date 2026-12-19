#!/usr/bin/env python3
"""Search OCR/text in the bundled OGP-act JSON without contacting the forum.

Example: python scripts/search_ogp_sources.py "истребовании информации" --limit 5
Output is a research aid. Verify every match against the corresponding image and
original post before using it in any formal document.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
JSON_PATH = (
    ROOT
    / "source_data"
    / "unpacked"
    / "Документы"
    / "Нормативно-Правовые акты офиса Генерального прокурора штата Сан-Андреас.json"
)


def clean_snippet(text: str, query: str, width: int = 240) -> str:
    normalized = re.sub(r"\s+", " ", text).strip()
    pos = normalized.casefold().find(query.casefold())
    if pos < 0:
        return normalized[:width] + ("…" if len(normalized) > width else "")
    start = max(0, pos - width // 3)
    end = min(len(normalized), start + width)
    snippet = normalized[start:end]
    if start:
        snippet = "…" + snippet
    if end < len(normalized):
        snippet += "…"
    return snippet


def post_text(post: dict[str, Any]) -> str:
    values = [str(post.get("text") or "")]
    for block in post.get("blocks", []):
        if block.get("type") == "image" and block.get("ocr_text"):
            values.append(str(block["ocr_text"]))
        elif block.get("type") == "paragraph" and block.get("text"):
            values.append(str(block["text"]))
    return "\n".join(values)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="Case-insensitive phrase to search")
    parser.add_argument("--limit", type=int, default=10, help="Maximum results (default: 10)")
    args = parser.parse_args()
    query = args.query.strip()
    if not query:
        parser.error("query cannot be blank")
    if args.limit < 1:
        parser.error("--limit must be at least 1")
    if not JSON_PATH.is_file():
        print(
            "Source JSON not found. Run `python scripts/unpack_sources.py` first.",
            file=sys.stderr,
        )
        return 2

    try:
        data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Could not read source JSON: {exc}", file=sys.stderr)
        return 2

    matches = []
    needle = query.casefold()
    for post in data.get("posts", []):
        text = post_text(post)
        if needle in text.casefold():
            matches.append((post, text))
            if len(matches) >= args.limit:
                break

    print("> Поисковая подсказка по OCR/тексту JSON; каждое совпадение сверить с изображением и исходной публикацией.")
    print(f"> Запрос: `{query}` · найдено показанных результатов: {len(matches)} · источник: `{JSON_PATH.name}`\n")
    if not matches:
        print("Совпадений не найдено в текстовом слое.")
        return 0

    for post, text in matches:
        number = post.get("n", "?")
        date = post.get("date") or "дата не указана"
        author = post.get("author") or "автор не указан"
        url = str(post.get("post_url") or "")
        print(f"### Пост {number} — {date} — {author}")
        if url:
            print(f"[Открыть исходный пост]({url})")
        print()
        print(clean_snippet(text, query))
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
