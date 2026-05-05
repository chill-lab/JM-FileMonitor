"""
结构化日志：按天滚动文件 + 控制台。
所有模块统一通过 get_logger(name) 获取。
"""
from __future__ import annotations
import logging
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

from . import config

_FORMAT = "%(asctime)s [%(levelname)-5s] [%(name)-10s] %(message)s"
_DATEFMT = "%Y-%m-%d %H:%M:%S"

_initialized = False


def _init_root() -> None:
    global _initialized
    if _initialized:
        return
    cfg = config.load_config()
    level = getattr(logging, cfg.get("log_level", "INFO").upper(), logging.INFO)

    root = logging.getLogger()
    root.setLevel(level)

    # 控制台 handler：仅当存在可写的 stderr 时才挂
    # PyInstaller --noconsole 模式 sys.stderr 可能为 None，会让 StreamHandler 抛
    import sys as _sys
    if getattr(_sys, "stderr", None) is not None:
        try:
            ch = logging.StreamHandler()
            ch.setFormatter(logging.Formatter(_FORMAT, _DATEFMT))
            root.addHandler(ch)
        except Exception:
            pass  # 忽略：打包后无控制台是正常情况

    # 文件（按天滚动，保留 30 天） —— 真正的"日志真相"
    try:
        log_file: Path = config.logs_dir() / "app.log"
        fh = TimedRotatingFileHandler(
            log_file, when="midnight", backupCount=30, encoding="utf-8"
        )
        fh.setFormatter(logging.Formatter(_FORMAT, _DATEFMT))
        root.addHandler(fh)
    except Exception as e:  # noqa: BLE001
        # 兜底：连文件日志都失败时退回到 print（再不行就静默）
        try:
            print(f"[logger] file handler init failed: {e}")
        except Exception:
            pass

    _initialized = True


def get_logger(name: str) -> logging.Logger:
    _init_root()
    return logging.getLogger(name)
