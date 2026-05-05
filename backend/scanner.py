"""
扫描器：
- 遍历多个监控目录，按扩展名过滤；
- 计算文件指纹（path+size+mtime），与库内对比，只解析新增/变化的；
- 用线程池并发解析；
- 解析结果写入 files / summaries / fts；
- 失败的不中断，写 parse_status=failed + parse_error。
"""
from __future__ import annotations
import hashlib
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, Iterable, Optional

from . import config, db, parsers
from .classifier import classify
from .logger import get_logger
from .summarizer import fts_tokenize, summarize

log = get_logger("scanner")


def _fingerprint(p: Path, st: os.stat_result) -> str:
    h = hashlib.md5()
    h.update(str(p).encode("utf-8", errors="ignore"))
    h.update(str(st.st_size).encode())
    h.update(f"{st.st_mtime:.3f}".encode())
    return h.hexdigest()


def list_target_files(watch_dirs: Iterable[str], allowed_exts: set[str]) -> list[Path]:
    out: list[Path] = []
    for d in watch_dirs:
        root = Path(d)
        if not root.exists():
            log.warning("监控目录不存在 path=%s", d)
            continue
        for p in root.rglob("*"):
            if not p.is_file():
                continue
            if p.suffix.lower() in allowed_exts:
                # 过滤临时文件 ~$xxx.docx
                if p.name.startswith("~$"):
                    continue
                out.append(p)
    return out


def diff_pending(files: list[Path]) -> list[Path]:
    """返回需要新解析或重新解析的文件（指纹不同）。"""
    pending: list[Path] = []
    for p in files:
        try:
            st = p.stat()
        except OSError:
            continue
        fp = _fingerprint(p, st)
        row = db.get_file_by_path(str(p))
        if row is None or row["fingerprint"] != fp:
            pending.append(p)
    return pending


def _parse_one(path: Path) -> tuple[Path, dict | Exception, float]:
    t0 = time.time()
    try:
        result = parsers.parse(path)
        return path, result, time.time() - t0
    except Exception as e:  # noqa: BLE001
        return path, e, time.time() - t0


def scan_and_parse(
    progress_cb: Optional[Callable[[dict], None]] = None,
    only_pending: bool = True,
) -> dict:
    """
    全量扫描入口。
    progress_cb 每完成一个文件回调一次：
      {"phase":"parse","done":i,"total":N,"current":path,"status":"ok|failed|skip"}
    返回汇总。
    """
    cfg = config.load_config()
    watch_dirs = cfg.get("watch_dirs", [])
    allowed = {e.lower() for e in cfg.get("scan_extensions", [])}
    max_workers = int(cfg.get("max_workers", 4))

    log.info("扫描开始 dirs=%s exts=%s", watch_dirs, sorted(allowed))
    all_files = list_target_files(watch_dirs, allowed)
    log.info("目标文件总数 total=%d", len(all_files))

    # 清理已不存在的记录
    removed = db.delete_missing(str(p) for p in all_files)
    if removed:
        log.info("清理失效记录 count=%d", removed)

    # 先 diff 出待解析列表（要在 upsert 之前，否则指纹会被刷成最新导致漏解析）
    targets = diff_pending(all_files) if only_pending else all_files

    # 再把所有文件元信息写入（统计基础数据）。
    # 注意 parse_status 默认 'pending'，由解析阶段更新为 ok/failed；
    # 即使非 targets，旧记录的 parse_status 不变（upsert 不覆盖该字段时，需保持）。
    # 这里 upsert_file 会把 parse_status 重置为 'pending'，因此需要在 upsert 前
    # 记录已成功的旧记录以便恢复。
    prev_status: dict[str, tuple[str, str | None]] = {}
    for p in all_files:
        row = db.get_file_by_path(str(p))
        if row is not None:
            prev_status[str(p)] = (row["parse_status"], row["parse_error"])

    for p in all_files:
        try:
            st = p.stat()
        except OSError:
            continue
        db.upsert_file({
            "abs_path": str(p),
            "file_name": p.name,
            "ext": p.suffix.lower(),
            "size": st.st_size,
            "mtime": st.st_mtime,
            "fingerprint": _fingerprint(p, st),
        })

    # 恢复未变化文件的解析状态（targets 之外的文件不应被打回 pending）
    target_paths = {str(p) for p in targets}
    for path_str, (status, err) in prev_status.items():
        if path_str in target_paths:
            continue
        if status and status != "pending":
            row = db.get_file_by_path(path_str)
            if row is not None:
                db.mark_parse_result(int(row["id"]), status, err)

    total = len(targets)
    if progress_cb:
        progress_cb({"phase": "start", "total": total})

    ok = 0
    failed = 0
    skipped = 0

    if total == 0:
        log.info("无新增/变化文件")
        if progress_cb:
            progress_cb({"phase": "done", "ok": 0, "failed": 0, "skipped": 0, "total": 0})
        return {"total": 0, "ok": 0, "failed": 0, "skipped": 0, "removed": removed}

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = {ex.submit(_parse_one, p): p for p in targets}
        done = 0
        for fut in as_completed(futures):
            done += 1
            path, result, cost = fut.result()
            file_row = db.get_file_by_path(str(path))
            if file_row is None:
                log.warning("文件记录丢失，跳过 path=%s", path)
                skipped += 1
                continue
            file_id = int(file_row["id"])
            if isinstance(result, Exception):
                failed += 1
                err_msg = f"{type(result).__name__}: {result}"
                log.error("解析失败 file=%s err=%s cost=%.2fs", path.name, err_msg, cost)
                db.mark_parse_result(file_id, "failed", err_msg)
                if progress_cb:
                    progress_cb({"phase": "parse", "done": done, "total": total,
                                 "current": str(path), "status": "failed", "error": err_msg})
                continue

            data = result
            title = data.get("title") or path.stem
            outline = data.get("outline") or []
            body = data.get("body") or ""

            summary, kws = summarize(body) if body else ("", [])
            if not summary and data.get("note"):
                summary = data["note"]

            # 若正文为空且没有 note（极可能是扫描件 PDF / 加密文件 / 空 Office）
            if not body.strip() and not summary:
                if path.suffix.lower() == ".pdf":
                    summary = "⚠ 此 PDF 可能为扫描件或图片型，无法提取文字。请用本地应用打开查看。"
                else:
                    summary = "⚠ 此文件没有可提取的文字内容。请用本地应用打开查看。"

            category = classify(path.name, [title, " ".join(outline), body[:1000]])

            db.update_category(file_id, category)
            db.upsert_summary(file_id, summary, outline, kws, len(body))
            # FTS 写入：中文切词
            db.update_fts(
                file_id,
                file_name=fts_tokenize(path.name),
                summary=fts_tokenize(summary),
                outline=fts_tokenize(" ".join(outline)),
                keywords=" ".join(kws),
                body=fts_tokenize(body[:20000]),  # 控制 FTS 体量
            )
            db.mark_parse_result(file_id, "ok", None)
            ok += 1
            log.info("解析成功 file=%s cat=%s cost=%.2fs", path.name, category, cost)
            if progress_cb:
                progress_cb({"phase": "parse", "done": done, "total": total,
                             "current": str(path), "status": "ok"})

    # 强制确认所有事务已落盘（兜底，避免跨连接/线程可见性问题）
    try:
        db.conn().commit()
    except Exception:  # noqa: BLE001
        pass

    if progress_cb:
        progress_cb({"phase": "done", "ok": ok, "failed": failed,
                     "skipped": skipped, "total": total})
    log.info("扫描完成 ok=%d failed=%d skipped=%d", ok, failed, skipped)
    return {"total": total, "ok": ok, "failed": failed, "skipped": skipped, "removed": removed}
