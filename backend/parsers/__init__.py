"""
按扩展名分发到对应解析器。
返回结构统一为：
{
  "title":   str,           # 标题（首选文档标题，退回文件名）
  "outline": list[str],     # 章节大纲
  "body":    str,           # 主要正文文本（用于摘要/FTS）
}
解析失败抛出异常，由调用方捕获后写入失败状态。
"""
from __future__ import annotations
from pathlib import Path
from typing import Callable

from .pdf_parser import parse as parse_pdf
from .docx_parser import parse as parse_docx
from .pptx_parser import parse as parse_pptx
from .xlsx_parser import parse as parse_xlsx

_DISPATCH: dict[str, Callable[[Path], dict]] = {
    ".pdf": parse_pdf,
    ".docx": parse_docx,
    ".pptx": parse_pptx,
    ".xlsx": parse_xlsx,
}

OLD_OFFICE_EXTS = {".doc", ".ppt", ".xls"}


def parse(path: Path) -> dict:
    ext = path.suffix.lower()
    if ext in OLD_OFFICE_EXTS:
        # 老格式不强制解析，仅入库元信息，正文留空
        return {
            "title": path.stem,
            "outline": [],
            "body": "",
            "note": "老版 Office 格式（.doc/.ppt/.xls），暂不支持应用内解析，请使用本地 Office 打开",
        }
    fn = _DISPATCH.get(ext)
    if not fn:
        raise ValueError(f"不支持的文件类型：{ext}")
    return fn(path)
