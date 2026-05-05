"""
JM-FileMonitor 程序入口。
开发期 & 打包期通用入口；双击启动后弹出窗口。
"""
from __future__ import annotations
import os
import sys
import threading
import time
import traceback
from pathlib import Path

# 启动时刻（用于各阶段耗时统计）
_T0 = time.perf_counter()

# 允许以 `python backend/main.py` 直接运行（修正 sys.path）
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _ms() -> int:
    """自进程起算到现在的毫秒数。"""
    return int((time.perf_counter() - _T0) * 1000)


def _crash_log_path() -> Path:
    """打包后窗口崩溃没法看 console，必须把 traceback 写到文件兜底排错。"""
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("APPDATA", str(Path.home()))) / "JM-FileMonitor" / "logs"
    else:
        base = Path(__file__).resolve().parent.parent / "data" / "logs"
    base.mkdir(parents=True, exist_ok=True)
    return base / "crash.log"


def _bootstrap() -> None:
    import webview
    from backend import config, watcher
    from backend.api import Api
    from backend.logger import get_logger

    # 打包后显式指定 jieba 词典路径，避免 IOError
    if config.is_frozen():
        try:
            import jieba
            dict_path = config.resource_root() / "jieba" / "dict.txt"
            if dict_path.exists():
                jieba.set_dictionary(str(dict_path))
        except Exception:
            pass

    log = get_logger("main")
    log.info("====== %s v%s 启动 ====== [T+%dms]", config.APP_NAME, config.APP_VERSION, _ms())
    log.info("数据目录 dir=%s", config.data_dir())
    log.info("资源目录 dir=%s", config.resource_root())
    log.info("frozen=%s", config.is_frozen())
    log.info("[PERF] imports+logger 完成 [T+%dms]", _ms())

    api = Api()
    log.info("[PERF] Api() 实例化完成 [T+%dms]", _ms())

    # 启动 watchdog（失败不阻塞主窗口）
    try:
        watcher.get().start()
    except Exception as e:  # noqa: BLE001
        log.exception("watchdog 启动失败 err=%s", e)
    log.info("[PERF] watcher 启动完成 [T+%dms]", _ms())

    index_path = config.web_dir() / "index.html"
    if not index_path.exists():
        log.error("前端文件缺失 path=%s", index_path)
        raise FileNotFoundError(f"前端文件缺失：{index_path}")

    window = webview.create_window(
        title=f"{config.APP_NAME}  v{config.APP_VERSION}",
        url=str(index_path),
        js_api=api,
        width=1280,
        height=820,
        min_size=(1024, 680),
    )
    log.info("[PERF] webview.create_window 完成 [T+%dms]", _ms())

    # 启动时后台跑一次轻量增量扫描（不阻塞 UI）
    def _initial_scan() -> None:
        try:
            log.info("启动后初始扫描…")
            api.scan(only_pending=True)
        except Exception as e:  # noqa: BLE001
            log.exception("初始扫描失败 err=%s", e)

    threading.Timer(1.5, _initial_scan).start()

    log.info("[PERF] 进入 webview.start() [T+%dms] - 接下来是 WebView2 初始化和前端加载", _ms())
    try:
        webview.start(debug=False)
    finally:
        # 窗口关闭时收尾
        try:
            watcher.get().stop()
        except Exception:  # noqa: BLE001
            pass


def main() -> None:
    try:
        _bootstrap()
    except Exception:  # noqa: BLE001
        # 打包后无 console，traceback 必须落盘
        try:
            crash = _crash_log_path()
            with crash.open("a", encoding="utf-8") as fp:
                import datetime as _dt
                fp.write(f"\n===== CRASH @ {_dt.datetime.now().isoformat()} =====\n")
                fp.write(traceback.format_exc())
                fp.write("\n")
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
