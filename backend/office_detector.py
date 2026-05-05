"""
本地 Office/WPS 检测：只读注册表与常见安装路径，不启动任何进程。
返回结构：
{
  "office": {"installed": bool, "name": str|None, "source": "registry|path"},
  "wps":    {"installed": bool, "name": str|None, "source": "registry|path"},
  "any":    bool,
}
"""
from __future__ import annotations
import os
from pathlib import Path

try:
    import winreg  # type: ignore
except ImportError:  # 非 Windows（兜底）
    winreg = None  # type: ignore

# 模块级日志（懒加载，避免循环导入）
_log = None
def _get_log():
    global _log
    if _log is None:
        try:
            from .logger import get_logger
            _log = get_logger("office")
        except Exception:
            import logging
            _log = logging.getLogger("office")
    return _log


def _try_reg(root, sub) -> str | None:
    if winreg is None:
        return None
    try:
        with winreg.OpenKey(root, sub) as k:
            val, _ = winreg.QueryValueEx(k, "")
            return val or None
    except OSError:
        return None


def _check_path(candidates: list[str]) -> str | None:
    for c in candidates:
        p = Path(os.path.expandvars(c))
        if p.exists():
            return str(p)
    return None


def detect() -> dict:
    log = _get_log()
    log.info("Office 检测开始 winreg=%s", "可用" if winreg else "不可用(非Win或缺失)")
    office_hit = {"installed": False, "name": None, "source": None, "path": None}
    wps_hit = {"installed": False, "name": None, "source": None, "path": None}

    if winreg is not None:
        HKLM = winreg.HKEY_LOCAL_MACHINE
        HKCR = winreg.HKEY_CLASSES_ROOT

        # MS Office: App Paths
        for app, label in [
            (r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\WINWORD.EXE", "Microsoft Word"),
            (r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\EXCEL.EXE", "Microsoft Excel"),
            (r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\POWERPNT.EXE", "Microsoft PowerPoint"),
        ]:
            p = _try_reg(HKLM, app)
            if p and Path(p).exists():
                office_hit.update({"installed": True, "name": label,
                                   "source": "registry", "path": p})
                log.info("Office 注册表命中 app=%s path=%s", label, p)
                break

        # ClassesRoot 也查一下（备选）
        if not office_hit["installed"]:
            if _try_reg(HKCR, r"Word.Application\CurVer") or _try_reg(HKCR, r"Word.Application"):
                office_hit.update({"installed": True, "name": "Microsoft Office",
                                   "source": "registry", "path": None})
                log.info("Office ClassesRoot 命中 Word.Application")

        # WPS: App Paths
        for app, label in [
            (r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\wps.exe", "WPS Office"),
            (r"SOFTWARE\Kingsoft\Office\6.0\Common", "WPS Office"),
        ]:
            p = _try_reg(HKLM, app)
            if p:
                wps_hit.update({"installed": True, "name": label,
                                "source": "registry", "path": p})
                log.info("WPS 注册表命中 path=%s", p)
                break
        if not wps_hit["installed"]:
            # ClassesRoot WPS
            if _try_reg(HKCR, r"KWPS.Application") or _try_reg(HKCR, r"WPS.Application"):
                wps_hit.update({"installed": True, "name": "WPS Office",
                                "source": "registry", "path": None})
                log.info("WPS ClassesRoot 命中")

    # 兜底：常见安装路径
    if not office_hit["installed"]:
        p = _check_path([
            r"%ProgramFiles%\Microsoft Office\root\Office16\WINWORD.EXE",
            r"%ProgramFiles(x86)%\Microsoft Office\root\Office16\WINWORD.EXE",
            r"%ProgramFiles%\Microsoft Office\Office16\WINWORD.EXE",
            r"%ProgramFiles%\Microsoft Office\Office15\WINWORD.EXE",
        ])
        if p:
            office_hit.update({"installed": True, "name": "Microsoft Office",
                               "source": "path", "path": p})
            log.info("Office 路径兜底命中 path=%s", p)

    if not wps_hit["installed"]:
        p = _check_path([
            r"%ProgramFiles%\Kingsoft\WPS Office\ksolaunch.exe",
            r"%ProgramFiles(x86)%\Kingsoft\WPS Office\ksolaunch.exe",
            r"%LOCALAPPDATA%\Kingsoft\WPS Office\ksolaunch.exe",
            r"%ProgramFiles(x86)%\Kingsoft\WPS Office\office6\wps.exe",
        ])
        if p:
            wps_hit.update({"installed": True, "name": "WPS Office",
                            "source": "path", "path": p})
            log.info("WPS 路径兜底命中 path=%s", p)

    result = {
        "office": office_hit,
        "wps": wps_hit,
        "any": office_hit["installed"] or wps_hit["installed"],
    }
    log.info("Office 检测完成 office=%s wps=%s any=%s",
             office_hit["installed"], wps_hit["installed"], result["any"])
    return result
