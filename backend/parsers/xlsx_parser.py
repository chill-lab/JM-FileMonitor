"""XLSX 解析：openpyxl；sheet 名作为大纲。"""
from __future__ import annotations
from pathlib import Path

from openpyxl import load_workbook

MAX_ROWS_PER_SHEET = 200
MAX_SHEETS = 50


def parse(path: Path) -> dict:
    wb = load_workbook(str(path), read_only=True, data_only=True)
    outline: list[str] = []
    body_parts: list[str] = []

    title = path.stem
    if wb.properties and wb.properties.title:
        title = wb.properties.title.strip() or title

    for s_idx, sheet in enumerate(wb.worksheets):
        if s_idx >= MAX_SHEETS:
            break
        outline.append(f"工作表：{sheet.title}")
        body_parts.append(f"[工作表 {sheet.title}]")
        for r_idx, row in enumerate(sheet.iter_rows(values_only=True)):
            if r_idx >= MAX_ROWS_PER_SHEET:
                body_parts.append(f"...（仅采样前 {MAX_ROWS_PER_SHEET} 行）")
                break
            cells = [str(v) for v in row if v is not None]
            if cells:
                body_parts.append(" | ".join(cells))

    body = "\n".join(body_parts)
    return {"title": title, "outline": outline, "body": body}
