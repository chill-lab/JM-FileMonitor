"""
全局配置：数据目录、监控目录、版本号等。
开发期数据放项目内 data/ 便于排查；正式打包后切到 %APPDATA%\\JM-FileMonitor\\。
"""
from __future__ import annotations
import json
import os
import sys
from pathlib import Path

APP_NAME = "JM-FileMonitor"
APP_VERSION = "0.2.0"
BUILD_DATE = "20260429"


def is_frozen() -> bool:
    """是否处于 PyInstaller 打包后的运行态。"""
    return getattr(sys, "frozen", False)


def project_root() -> Path:
    """开发期：仓库根目录；打包后：exe 所在目录。"""
    if is_frozen():
        return Path(sys.executable).parent
    # backend/config.py -> backend -> 项目根
    return Path(__file__).resolve().parent.parent


def resource_root() -> Path:
    """
    只读资源根（前端、词典等）。
    - 开发期：项目根
    - 打包后：sys._MEIPASS（onefile 解压目录） / 或 exe 同目录（onedir）
    """
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).parent
    return project_root()


def data_dir() -> Path:
    """
    数据存储目录。
    - 开发期：<项目根>/data/
    - 打包后：%APPDATA%/JM-FileMonitor/
    """
    if is_frozen():
        appdata = os.environ.get("APPDATA") or str(Path.home())
        d = Path(appdata) / APP_NAME
    else:
        d = project_root() / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def web_dir() -> Path:
    """前端静态文件目录（开发期项目内 / 打包后 _MEIPASS 解压目录）。"""
    return resource_root() / "frontend"


def db_path() -> Path:
    return data_dir() / "knowledge.db"


def cache_dir() -> Path:
    d = data_dir() / "cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def logs_dir() -> Path:
    d = data_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_file() -> Path:
    return data_dir() / "config.json"


# ---------- 用户配置（监控目录列表等） ----------
DEFAULT_CONFIG = {
    "watch_dirs": [],          # 由前端添加；首次启动会注入示例目录
    "scan_extensions": [
        ".pdf", ".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls"
    ],
    "max_workers": 4,          # 解析并发
    "log_level": "INFO",
}


def load_config() -> dict:
    f = config_file()
    if not f.exists():
        cfg = dict(DEFAULT_CONFIG)
        # 首次启动：尝试注入示例监控目录
        # 优先级：1) exe 同目录的"运营资料"（医院打包部署场景）
        #         2) 项目根/运营资料（开发期）
        for candidate in (project_root() / "运营资料", resource_root() / "运营资料"):
            if candidate.exists() and candidate.is_dir():
                cfg["watch_dirs"] = [str(candidate)]
                break
        save_config(cfg)
        return cfg
    try:
        # utf-8-sig：自动识别并剥离 UTF-8 BOM（Windows 记事本 / PowerShell Out-File 默认会加 BOM）
        # 无 BOM 时等同 utf-8，所以兼容所有情况
        with f.open("r", encoding="utf-8-sig") as fp:
            cfg = json.load(fp)
        # 补齐缺省键，保证向后兼容
        for k, v in DEFAULT_CONFIG.items():
            cfg.setdefault(k, v)
        return cfg
    except Exception as e:
        # 损坏配置，退回默认（不删除原文件，便于排错）
        try:
            from .logger import get_logger
            get_logger("config").error(f"配置文件损坏，使用默认值 err={e} file={f}")
        except Exception:
            pass
        return dict(DEFAULT_CONFIG)


def save_config(cfg: dict) -> None:
    with config_file().open("w", encoding="utf-8") as fp:
        json.dump(cfg, fp, ensure_ascii=False, indent=2)
