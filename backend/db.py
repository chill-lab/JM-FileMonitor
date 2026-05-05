"""
SQLite 数据层：files 主表 + summaries 摘要表 + fts 全文索引。
- 文件唯一键：abs_path（绝对路径）；同时存 fingerprint 用于变更检测。
- FTS5 内置 unicode61 分词，对中文已可工作；中文检索效果由上层 jieba 切词后写入。
"""
from __future__ import annotations
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Optional

from . import config
from .logger import get_logger

log = get_logger("db")

SCHEMA_VERSION = 1

_lock = threading.Lock()
_conn: Optional[sqlite3.Connection] = None


def _connect() -> sqlite3.Connection:
    db = sqlite3.connect(config.db_path(), check_same_thread=False, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL;")
    db.execute("PRAGMA synchronous=NORMAL;")
    db.execute("PRAGMA foreign_keys=ON;")
    return db


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        with _lock:
            if _conn is None:
                _conn = _connect()
                _init_schema(_conn)
    return _conn


@contextmanager
def transaction():
    c = conn()
    with _lock:
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise


def _init_schema(c: sqlite3.Connection) -> None:
    c.executescript(
        """
        CREATE TABLE IF NOT EXISTS meta (
            key   TEXT PRIMARY KEY,
            value TEXT
        );

        CREATE TABLE IF NOT EXISTS files (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            abs_path      TEXT NOT NULL UNIQUE,
            file_name     TEXT NOT NULL,
            ext           TEXT NOT NULL,
            size          INTEGER NOT NULL,
            mtime         REAL NOT NULL,
            fingerprint   TEXT NOT NULL,
            category      TEXT,
            parse_status  TEXT NOT NULL DEFAULT 'pending', -- pending/ok/failed
            parse_error   TEXT,
            created_at    REAL NOT NULL,
            updated_at    REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_files_category ON files(category);
        CREATE INDEX IF NOT EXISTS idx_files_ext      ON files(ext);
        CREATE INDEX IF NOT EXISTS idx_files_status   ON files(parse_status);

        CREATE TABLE IF NOT EXISTS summaries (
            file_id     INTEGER PRIMARY KEY,
            summary     TEXT,         -- 核心内容摘要
            outline     TEXT,         -- 主要章节（JSON 字符串数组）
            keywords    TEXT,         -- 关键词（JSON 字符串数组）
            char_count  INTEGER DEFAULT 0,
            FOREIGN KEY(file_id) REFERENCES files(id) ON DELETE CASCADE
        );

        -- FTS5 全文索引：包含标题/摘要/章节/关键词/正文片段
        -- 注意：不用 contentless（content=''），否则不支持 DELETE/bm25 等常用操作
        CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(
            file_name, summary, outline, keywords, body
        );
        """
    )
    # 写入 schema 版本
    c.execute(
        "INSERT OR REPLACE INTO meta(key,value) VALUES('schema_version', ?)",
        (str(SCHEMA_VERSION),),
    )
    c.commit()


# ---------- CRUD ----------

def get_file_by_path(path: str) -> Optional[sqlite3.Row]:
    return conn().execute(
        "SELECT * FROM files WHERE abs_path=?", (path,)
    ).fetchone()


def upsert_file(record: dict) -> int:
    """
    写入或更新一条文件记录。返回 file id。
    record: abs_path, file_name, ext, size, mtime, fingerprint, category(optional)
    """
    import time
    now = time.time()
    with transaction() as c:
        cur = c.execute(
            """INSERT INTO files
               (abs_path,file_name,ext,size,mtime,fingerprint,category,parse_status,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(abs_path) DO UPDATE SET
                 size=excluded.size,
                 mtime=excluded.mtime,
                 fingerprint=excluded.fingerprint,
                 category=COALESCE(excluded.category, files.category),
                 updated_at=excluded.updated_at
            """,
            (
                record["abs_path"], record["file_name"], record["ext"],
                record["size"], record["mtime"], record["fingerprint"],
                record.get("category"), "pending", now, now,
            ),
        )
        if cur.lastrowid:
            return cur.lastrowid
        row = c.execute("SELECT id FROM files WHERE abs_path=?", (record["abs_path"],)).fetchone()
        return int(row["id"])


def mark_parse_result(file_id: int, status: str, error: str | None = None) -> None:
    import time
    with transaction() as c:
        c.execute(
            "UPDATE files SET parse_status=?, parse_error=?, updated_at=? WHERE id=?",
            (status, error, time.time(), file_id),
        )


def upsert_summary(file_id: int, summary: str, outline: list[str],
                   keywords: list[str], char_count: int) -> None:
    import json
    with transaction() as c:
        c.execute(
            """INSERT INTO summaries(file_id,summary,outline,keywords,char_count)
               VALUES (?,?,?,?,?)
               ON CONFLICT(file_id) DO UPDATE SET
                 summary=excluded.summary,
                 outline=excluded.outline,
                 keywords=excluded.keywords,
                 char_count=excluded.char_count
            """,
            (file_id, summary, json.dumps(outline, ensure_ascii=False),
             json.dumps(keywords, ensure_ascii=False), char_count),
        )


def update_fts(file_id: int, file_name: str, summary: str,
               outline: list[str], keywords: list[str], body: str) -> None:
    """重建该文件的 FTS 行（先删后插，简单稳定）。"""
    with transaction() as c:
        c.execute("DELETE FROM fts WHERE rowid=?", (file_id,))
        c.execute(
            "INSERT INTO fts(rowid,file_name,summary,outline,keywords,body) VALUES (?,?,?,?,?,?)",
            (file_id, file_name, summary, " ".join(outline),
             " ".join(keywords), body),
        )


def update_category(file_id: int, category: str) -> None:
    import time
    with transaction() as c:
        c.execute(
            "UPDATE files SET category=?, updated_at=? WHERE id=?",
            (category, time.time(), file_id),
        )


def list_files(
    category: str | None = None,
    ext: str | None = None,
    keyword: str | None = None,
    limit: int = 500,
    offset: int = 0,
) -> list[dict]:
    sql = (
        "SELECT f.*, s.summary, s.outline, s.keywords, s.char_count "
        "FROM files f LEFT JOIN summaries s ON s.file_id=f.id "
    )
    where = []
    args: list[Any] = []
    if category:
        where.append("f.category=?")
        args.append(category)
    if ext:
        where.append("f.ext=?")
        args.append(ext.lower())
    if keyword:
        # 简单关键字：先用 LIKE 兜底（FTS 匹配上层做）
        where.append("(f.file_name LIKE ? OR s.summary LIKE ? OR s.keywords LIKE ?)")
        like = f"%{keyword}%"
        args += [like, like, like]
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY f.updated_at DESC LIMIT ? OFFSET ?"
    args += [limit, offset]
    rows = conn().execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def search_fts(query: str, category: str | None = None,
               ext: str | None = None, limit: int = 500) -> list[dict]:
    """
    FTS5 检索；query 是已分词后空格分隔的字符串（上层已用 jieba 切好）。
    支持叠加 category / ext 过滤。
    """
    sql = (
        "SELECT f.*, s.summary, s.outline, s.keywords, s.char_count, "
        "       bm25(fts) AS score "
        "FROM fts JOIN files f ON f.id=fts.rowid "
        "         LEFT JOIN summaries s ON s.file_id=f.id "
        "WHERE fts MATCH ?"
    )
    args: list[Any] = [query]
    if category:
        sql += " AND f.category=?"
        args.append(category)
    if ext:
        sql += " AND f.ext=?"
        args.append(ext.lower())
    sql += " ORDER BY score LIMIT ?"
    args.append(limit)
    rows = conn().execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def stats() -> dict:
    c = conn()
    total = c.execute("SELECT COUNT(*) AS n FROM files").fetchone()["n"]
    by_cat = {
        r["category"] or "未分类": r["n"]
        for r in c.execute(
            "SELECT category, COUNT(*) AS n FROM files GROUP BY category"
        ).fetchall()
    }
    by_ext = {
        r["ext"]: r["n"]
        for r in c.execute(
            "SELECT ext, COUNT(*) AS n FROM files GROUP BY ext"
        ).fetchall()
    }
    failed = c.execute(
        "SELECT COUNT(*) AS n FROM files WHERE parse_status='failed'"
    ).fetchone()["n"]
    return {"total": total, "by_category": by_cat, "by_ext": by_ext, "failed": failed}


def delete_missing(existing_paths: Iterable[str]) -> int:
    """删除已不存在的文件记录。返回删除条数。"""
    existing = set(existing_paths)
    rows = conn().execute("SELECT id, abs_path FROM files").fetchall()
    to_del = [r["id"] for r in rows if r["abs_path"] not in existing]
    if not to_del:
        return 0
    placeholders = ",".join("?" * len(to_del))
    with transaction() as c:
        c.execute(f"DELETE FROM fts WHERE rowid IN ({placeholders})", to_del)
        c.execute(f"DELETE FROM files WHERE id IN ({placeholders})", to_del)
    return len(to_del)
