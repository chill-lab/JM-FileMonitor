"""
诊断模块：
- health()：整合运行状态（版本/数据目录/DB 大小/监控目录/Office/解析失败数/近期错误）
- tail_log()：按行读取最近日志
- export_diag_zip()：打包日志 + 配置 + 数据库 schema 信息为 zip，方便发给开发
"""
from __future__ import annotations
import json
import sqlite3
import time
import zipfile
from pathlib import Path
from typing import Iterable

from . import config, db, office_detector
from .logger import get_logger

log = get_logger("diag")


def _dir_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for p in path.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            continue
    return total


def health(office_override: dict | None = None) -> dict:
    """诊断快照。
    office_override: 优先用调用方传进来的 Office 检测结果（一般是 Api._office_cache，
                     避免每次刷新诊断都重新扫一次注册表，也防止两条数据流不一致）。
    """
    cfg = config.load_config()
    data = config.data_dir()
    db_path = config.db_path()
    logs = config.logs_dir()
    cache = config.cache_dir()

    stats = db.stats()
    # 最近解析失败（最多 100 条）
    failed_rows = db.conn().execute(
        "SELECT id, abs_path, file_name, ext, parse_error, updated_at "
        "FROM files WHERE parse_status='failed' ORDER BY updated_at DESC LIMIT 100"
    ).fetchall()
    failed_list = [dict(r) for r in failed_rows]

    # 近期错误日志行（扫 ERROR/WARN，最多 30 条）
    recent_errors = _scan_log_errors(logs / "app.log", limit=30)

    # Office/WPS：优先用传进来的缓存，否则现场检测
    if office_override is not None:
        office = office_override
    else:
        try:
            office = office_detector.detect()
        except Exception:  # noqa: BLE001
            office = {"office": {"installed": False}, "wps": {"installed": False}, "any": False}

    return {
        "ok": True,
        "ts": time.time(),
        "app": {
            "name": config.APP_NAME,
            "version": config.APP_VERSION,
            "build": config.BUILD_DATE,
            "frozen": config.is_frozen(),
        },
        "paths": {
            "data_dir": str(data),
            "db_path": str(db_path),
            "logs_dir": str(logs),
            "cache_dir": str(cache),
            "config_file": str(config.config_file()),
        },
        "sizes": {
            "db_bytes": db_path.stat().st_size if db_path.exists() else 0,
            "cache_bytes": _dir_size(cache),
            "logs_bytes": _dir_size(logs),
        },
        "config": {
            "watch_dirs": cfg.get("watch_dirs", []),
            "scan_extensions": cfg.get("scan_extensions", []),
            "max_workers": cfg.get("max_workers", 4),
            "log_level": cfg.get("log_level", "INFO"),
        },
        "stats": stats,
        "office": office,
        "failed_files": failed_list,
        "recent_errors": recent_errors,
    }


def _scan_log_errors(log_file: Path, limit: int = 30) -> list[dict]:
    """从尾部扫描，返回最近 N 条 WARN/ERROR 日志行。"""
    if not log_file.exists():
        return []
    out: list[dict] = []
    try:
        # 简单粗暴：读最后 N*KB 内容
        size = log_file.stat().st_size
        read_from = max(0, size - 512 * 1024)  # 只看最后 512KB
        with log_file.open("r", encoding="utf-8", errors="replace") as fp:
            fp.seek(read_from)
            lines = fp.read().splitlines()
        for line in reversed(lines):
            if "[ERROR]" in line or "[WARN ]" in line or " [ERROR" in line or " [WARN" in line:
                out.append({"line": line})
                if len(out) >= limit:
                    break
    except Exception as e:  # noqa: BLE001
        log.warning("读取日志失败 err=%s", e)
    return out


def tail_log(lines: int = 300, level: str | None = None) -> dict:
    """读取最近 N 行日志。level 可选 INFO/WARN/ERROR 过滤。"""
    log_file = config.logs_dir() / "app.log"
    if not log_file.exists():
        return {"ok": True, "lines": [], "path": str(log_file)}

    try:
        size = log_file.stat().st_size
        read_from = max(0, size - 2 * 1024 * 1024)  # 最多 2MB
        with log_file.open("r", encoding="utf-8", errors="replace") as fp:
            fp.seek(read_from)
            raw = fp.read().splitlines()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}

    # 截取最后 lines 行
    tail = raw[-lines:] if len(raw) > lines else raw
    if level:
        lvl = level.upper()
        tail = [l for l in tail if f"[{lvl:5}]" in l or f"[{lvl}]" in l]
    return {"ok": True, "lines": tail, "path": str(log_file), "total": len(tail)}


def export_diag_zip(target_dir: Path | None = None) -> dict:
    """打包诊断信息到 data_dir/exports/jm-diag-YYYYmmdd-HHMMSS.zip。"""
    exports = (target_dir or config.data_dir() / "exports")
    exports.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    zip_path = exports / f"jm-diag-{ts}.zip"

    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            # 1. health 快照
            h = health()
            zf.writestr("health.json", json.dumps(h, ensure_ascii=False, indent=2))
            # 2. config
            if config.config_file().exists():
                zf.write(config.config_file(), arcname="config.json")
            # 3. 最近 7 天日志
            log_dir = config.logs_dir()
            for f in log_dir.glob("app.log*"):
                try:
                    # 只要近 30 天
                    if time.time() - f.stat().st_mtime < 30 * 86400:
                        zf.write(f, arcname=f"logs/{f.name}")
                except OSError:
                    continue
            # 4. DB schema（不包含数据，避免敏感内容泄漏）
            if config.db_path().exists():
                try:
                    conn = sqlite3.connect(str(config.db_path()))
                    schema_lines: list[str] = []
                    for row in conn.execute(
                        "SELECT type, name, sql FROM sqlite_master "
                        "WHERE sql IS NOT NULL ORDER BY type, name"
                    ):
                        schema_lines.append(f"-- {row[0]}: {row[1]}\n{row[2]};\n")
                    # 再附上统计与少量元信息（不含用户文件内容）
                    meta = {
                        "total": db.stats(),
                        "failed_files_count": conn.execute(
                            "SELECT COUNT(*) FROM files WHERE parse_status='failed'"
                        ).fetchone()[0],
                    }
                    conn.close()
                    zf.writestr("db_schema.sql", "\n".join(schema_lines))
                    zf.writestr("db_meta.json", json.dumps(meta, ensure_ascii=False, indent=2))
                except Exception as e:  # noqa: BLE001
                    zf.writestr("db_schema.err.txt", f"dump schema failed: {e}")
    except Exception as e:  # noqa: BLE001
        log.exception("导出诊断包失败 err=%s", e)
        return {"ok": False, "error": str(e)}

    return {"ok": True, "path": str(zip_path), "size": zip_path.stat().st_size}


def retry_failed(file_ids: list[int] | None = None) -> dict:
    """
    把解析失败的文件重置为 pending，同时清掉指纹（这样 diff_pending 会重新识别需要解析）。
    真正的解析走普通 scan 流程。
    """
    conn = db.conn()
    if file_ids:
        placeholders = ",".join("?" * len(file_ids))
        where = f"id IN ({placeholders})"
        params: tuple = tuple(file_ids)
    else:
        where = "parse_status='failed'"
        params = ()

    with db.transaction() as c:
        rows = c.execute(f"SELECT id, abs_path FROM files WHERE {where}", params).fetchall()
        ids = [r["id"] for r in rows]
        if not ids:
            return {"ok": True, "reset": 0}
        ph = ",".join("?" * len(ids))
        # 清摘要与指纹，强制重解析
        c.execute(f"DELETE FROM summaries WHERE file_id IN ({ph})", ids)
        c.execute(
            f"UPDATE files SET parse_status='pending', parse_error=NULL, "
            f"fingerprint='__reset__' WHERE id IN ({ph})",
            ids,
        )
    return {"ok": True, "reset": len(ids), "ids": ids}
