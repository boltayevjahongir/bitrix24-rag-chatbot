"""Загрузка базы знаний из каталога и нарезка на чанки.

Источники по ТЗ (Google Docs, med-ob.ru, прайс) выгружаются в текст/markdown
и кладутся в knowledge_base/. Здесь они читаются и режутся на смысловые куски.
"""
from __future__ import annotations

import os

from app.rag.store import Chunk


def _split(text: str, max_chars: int = 700) -> list[str]:
    """Нарезка по абзацам с ограничением длины чанка."""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    buf = ""
    for p in paragraphs:
        if len(buf) + len(p) + 2 <= max_chars:
            buf = f"{buf}\n\n{p}".strip()
        else:
            if buf:
                chunks.append(buf)
            buf = p
    if buf:
        chunks.append(buf)
    return chunks


def load_chunks(kb_dir: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    if not os.path.isdir(kb_dir):
        return chunks
    for fname in sorted(os.listdir(kb_dir)):
        if not fname.lower().endswith((".md", ".txt")):
            continue
        path = os.path.join(kb_dir, fname)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for piece in _split(text):
            chunks.append(Chunk(text=piece, source=fname))
    return chunks
