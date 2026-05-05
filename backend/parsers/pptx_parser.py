"""PPTX 解析：
- 主路径：python-pptx（快、完整）
- 降级路径：zipfile + XML 直读（遇到坏 CRC / 媒体损坏时）
   很多超大 PPT 的图片/视频块 CRC 损坏，但正文 XML 完好，还是能正常提取文字。
"""
from __future__ import annotations
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from pptx import Presentation


# 命名空间（a: DrawingML 文本，p: Presentation）
_NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
}


def _parse_native(path: Path) -> dict:
    """主路径：python-pptx。"""
    prs = Presentation(str(path))
    outline: list[str] = []
    body_parts: list[str] = []

    title = path.stem
    cp = prs.core_properties
    if cp and cp.title:
        title = cp.title.strip() or title

    for idx, slide in enumerate(prs.slides, 1):
        page_title = None
        page_texts: list[str] = []
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for para in shape.text_frame.paragraphs:
                t = "".join(run.text for run in para.runs).strip()
                if not t:
                    continue
                page_texts.append(t)
                if page_title is None:
                    page_title = t  # 第一段当作页标题
        if page_title:
            outline.append(f"P{idx} {page_title[:40]}")
        body_parts.append(f"[幻灯片 {idx}] " + " ".join(page_texts))

    body = "\n".join(body_parts)
    return {"title": title, "outline": outline[:80], "body": body}


def _slide_num(name: str) -> int:
    """从 'ppt/slides/slide12.xml' 提取页码，用于排序。"""
    m = re.search(r"slide(\d+)\.xml$", name)
    return int(m.group(1)) if m else 10**9


def _parse_xml_fallback(path: Path) -> dict:
    """降级路径：只用 zipfile 读 slides/*.xml，跳过所有坏媒体。
    适用于"媒体损坏但正文完好"的情况——比如大 PPT 里某张图片 CRC 错误。
    """
    outline: list[str] = []
    body_parts: list[str] = []
    title = path.stem

    # allowZip64=True 对大文件必须
    with zipfile.ZipFile(str(path), "r", allowZip64=True) as zf:
        # 1) 尝试读 core.xml 里的标题
        try:
            with zf.open("docProps/core.xml") as fp:
                core = ET.parse(fp).getroot()
                # 命名空间 prefix 可能不同，简单搜 dc:title
                for el in core.iter():
                    if el.tag.endswith("}title") and el.text:
                        t = el.text.strip()
                        if t:
                            title = t
                        break
        except (KeyError, zipfile.BadZipFile, ET.ParseError):
            pass  # 没 core.xml 或损坏都不致命

        # 2) 按页码排序读每一页
        slide_names = sorted(
            [n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")],
            key=_slide_num,
        )
        for idx, name in enumerate(slide_names, 1):
            try:
                with zf.open(name) as fp:
                    root = ET.parse(fp).getroot()
            except (KeyError, zipfile.BadZipFile, ET.ParseError):
                continue  # 这一页的 xml 本身损坏就跳过

            # 所有 <a:t> 都是文本 run
            texts = []
            for t_el in root.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}t"):
                if t_el.text:
                    s = t_el.text.strip()
                    if s:
                        texts.append(s)
            if not texts:
                continue
            outline.append(f"P{idx} {texts[0][:40]}")
            body_parts.append(f"[幻灯片 {idx}] " + " ".join(texts))

    body = "\n".join(body_parts)
    return {"title": title, "outline": outline[:80], "body": body}


def parse(path: Path) -> dict:
    """先尝试 python-pptx；失败时降级 zipfile + XML。"""
    try:
        return _parse_native(path)
    except (zipfile.BadZipFile, Exception) as e:  # noqa: BLE001
        # 只对"zip/CRC/decompress"相关错误降级，其他错误原样抛出
        err_str = f"{type(e).__name__}: {e}"
        is_zip_issue = any(
            k in err_str.lower()
            for k in ("badzipfile", "crc", "decompressing", "bad magic", "not a zip")
        )
        if not is_zip_issue:
            raise
        # 降级解析
        try:
            result = _parse_xml_fallback(path)
            result["_degraded"] = True  # 标记：这是降级解析的结果
            return result
        except Exception as fallback_err:
            # 降级也失败 → 抛带上下文的新异常
            raise RuntimeError(
                f"pptx 解析失败（含损坏媒体，降级解析也失败）: 主={err_str}; 降级={fallback_err}"
            ) from fallback_err
