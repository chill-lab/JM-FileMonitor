"""
watchdog 封装：
- 监控配置的所有监控目录；
- 事件发生时置位 dirty flag + 记录最后事件时间；
- 不直接触发扫描，由前端轮询 check_changes() / scan() 真正消费；
- 支持动态重载监控目录（用户新增监控目录后调用 reload()）。

设计原因：
- 文件拷贝/大文件写入会产生大量中间 modified 事件，如果即时扫描会反复解析到半成品文件；
- 让 watchdog 仅做"脏标记"，真正的 diff 放到前端主动触发或定时轮询，既稳又可控。
"""
from __future__ import annotations
import threading
import time
from pathlib import Path
from typing import Iterable, Optional

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from . import config
from .logger import get_logger

log = get_logger("watcher")


class _Handler(FileSystemEventHandler):
    def __init__(self, allowed_exts: set[str], on_change):
        self._exts = allowed_exts
        self._on = on_change

    def _accept(self, path: str) -> bool:
        p = Path(path)
        if p.is_dir():
            return False
        if p.name.startswith("~$"):
            return False
        return p.suffix.lower() in self._exts

    # watchdog 会触发 created/modified/deleted/moved；我们统一走一个回调
    def on_created(self, event):
        if not event.is_directory and self._accept(event.src_path):
            self._on("created", event.src_path)

    def on_modified(self, event):
        if not event.is_directory and self._accept(event.src_path):
            self._on("modified", event.src_path)

    def on_deleted(self, event):
        if not event.is_directory and self._accept(event.src_path):
            self._on("deleted", event.src_path)

    def on_moved(self, event):
        if not event.is_directory:
            if self._accept(event.src_path):
                self._on("deleted", event.src_path)
            if self._accept(event.dest_path):
                self._on("created", event.dest_path)


class Watcher:
    def __init__(self) -> None:
        self._observer: Optional[Observer] = None
        self._lock = threading.Lock()
        self._dirty_paths: set[str] = set()
        self._last_event_ts: float = 0.0

    def _on_event(self, kind: str, path: str) -> None:
        with self._lock:
            self._dirty_paths.add(path)
            self._last_event_ts = time.time()
        log.debug("fs event %s %s", kind, path)

    def start(self) -> None:
        self.reload()

    def stop(self) -> None:
        with self._lock:
            if self._observer:
                try:
                    self._observer.stop()
                    self._observer.join(timeout=3)
                except Exception:  # noqa: BLE001
                    pass
                self._observer = None

    def reload(self) -> None:
        """根据最新配置重启监控。"""
        cfg = config.load_config()
        dirs: list[str] = cfg.get("watch_dirs", [])
        exts = {e.lower() for e in cfg.get("scan_extensions", [])}

        self.stop()
        obs = Observer()
        handler = _Handler(exts, self._on_event)
        watched = 0
        for d in dirs:
            p = Path(d)
            if not p.exists():
                log.warning("监控目录不存在，跳过 path=%s", d)
                continue
            try:
                obs.schedule(handler, str(p), recursive=True)
                watched += 1
            except Exception as e:  # noqa: BLE001
                log.error("无法监控目录 path=%s err=%s", d, e)
        if watched == 0:
            log.info("没有可监控的目录（请在前端添加）")
            return
        try:
            obs.start()
            self._observer = obs
            log.info("监控启动 dirs=%d", watched)
        except Exception as e:  # noqa: BLE001
            log.exception("监控启动失败 err=%s", e)
            self._observer = None

    def peek_dirty(self, since: float = 0.0) -> dict:
        """
        返回 dirty 状态但不清空（供前端查询使用）。
        since 为上次查询时间戳，可选。
        """
        with self._lock:
            return {
                "dirty": bool(self._dirty_paths),
                "count": len(self._dirty_paths),
                "last_event_ts": self._last_event_ts,
            }

    def drain_dirty(self) -> set[str]:
        """取出并清空 dirty set。"""
        with self._lock:
            out = set(self._dirty_paths)
            self._dirty_paths.clear()
            return out


# 单例
_instance: Optional[Watcher] = None


def get() -> Watcher:
    global _instance
    if _instance is None:
        _instance = Watcher()
    return _instance
