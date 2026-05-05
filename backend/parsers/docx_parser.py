"""DOCX 解析：python-docx；按 Heading 样式抽大纲。"""
from __future__ import annotations
from pathlib import Path

from docx import Document


def parse(path: Path) -> dict:
    doc = Document(str(path))
    outline: list[str] = []
    body_parts: list[str] = []

    title = path.stem
    core = doc.core_properties
    if core and core.title:
        title = core.title.strip() or title

    for p in doc.paragraphs:
        text = (p.text or "").strip()
        if not text:
            continue
        style = (p.style.name or "") if p.style else ""
        if style.startswith("Heading") or style in ("Title", "Subtitle"):
            if text not in outline:
                outline.append(text)
        body_parts.append(text)

    # 表格内容也纳入正文
    for tbl in doc.tables:
        for row in tbl.rows:
            cells = [(c.text or "").strip() for c in row.cells]
            line = " | ".join([c for c in cells if c])
            if line:
                body_parts.append(line)

    body = "\n".join(body_parts)
    return {"title": title, "outline": outline[:50], "body": body}
