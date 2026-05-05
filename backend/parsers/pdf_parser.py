"""PDF 解析：pdfplumber 提取文本，按字号/加粗启发式抽大纲。"""
from __future__ import annotations
from pathlib import Path

import pdfplumber

MAX_PAGES = 200  # 防止超大 PDF 拖死


def parse(path: Path) -> dict:
    body_parts: list[str] = []
    outline: list[str] = []
    title = path.stem

    with pdfplumber.open(str(path)) as pdf:
        # 标题：尝试取元数据
        meta_title = (pdf.metadata or {}).get("Title")
        if meta_title and isinstance(meta_title, str) and meta_title.strip():
            title = meta_title.strip()

        for idx, page in enumerate(pdf.pages):
            if idx >= MAX_PAGES:
                break
            try:
                text = page.extract_text() or ""
            except Exception:
                text = ""
            if text:
                body_parts.append(text)

            # 启发式大纲：抽取 chars 中字号最大的若干行
            try:
                chars = page.chars or []
            except Exception:
                chars = []
            if chars:
                # 计算每行的最大字号
                lines: dict[int, list] = {}
                for c in chars:
                    y = round(c.get("top", 0))
                    lines.setdefault(y, []).append(c)
                # 整页平均字号
                sizes = [c.get("size", 0) for c in chars if c.get("size")]
                if sizes:
                    avg = sum(sizes) / len(sizes)
                    threshold = avg * 1.25
                    for y in sorted(lines.keys()):
                        line_chars = lines[y]
                        max_size = max((c.get("size", 0) for c in line_chars), default=0)
                        if max_size >= threshold:
                            line_text = "".join(c.get("text", "") for c in line_chars).strip()
                            if 2 <= len(line_text) <= 60 and line_text not in outline:
                                outline.append(line_text)
                            if len(outline) >= 30:
                                break

    body = "\n".join(body_parts)
    return {"title": title, "outline": outline[:30], "body": body}
