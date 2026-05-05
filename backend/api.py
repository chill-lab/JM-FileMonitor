"""
PyWebview JS Bridge：window.pywebview.api.<method>(...) 在前端可调用。
所有公共方法返回 JSON 友好结构。
"""
from __future__ import annotations
import base64
import json
import os
import threading
from pathlib import Path

from . import config, db, diagnostics, office_detector, scanner, watcher
from .logger import get_logger
from .summarizer import build_fts_query

log = get_logger("api")

# 文件大小上限（预览用），超过此大小拒绝读取，避免一口气加载超大文件
PREVIEW_MAX_BYTES = 50 * 1024 * 1024  # 50MB


class Api:
    def __init__(self) -> None:
        self._scan_lock = threading.Lock()
        self._scan_progress: dict = {"phase": "idle"}
        self._office_cache: dict | None = None
        # 启动时就在后台线程预热 Office 检测，避免前端首次查询时阻塞/遗漏
        self._warmup_office()

    # ---------------- 性能埋点（前端回传）----------------
    def fe_perf(self, msg: str, t_ms: int) -> None:
        """前端启动阶段各节点耗时回传。"""
        log.info("[FE-PERF T+%dms] %s", t_ms, msg)

    def _warmup_office(self) -> None:
        """后台线程预热 Office 检测：API 对象一创建就开始跑，不阻塞主线程。
        前端首次查询 detect_office 时大概率已命中缓存，无需等待。
        """
        def _run():
            try:
                self._office_cache = office_detector.detect()
                log.info("Office 预热完成 office=%s wps=%s any=%s",
                         self._office_cache.get("office", {}).get("installed"),
                         self._office_cache.get("wps", {}).get("installed"),
                         self._office_cache.get("any"))
            except Exception as e:  # noqa: BLE001
                log.warning("Office 预热异常 err=%s", e)
        t = threading.Thread(target=_run, daemon=True, name="office-warmup")
        t.start()

    # ---------------- 基础信息 ----------------
    def app_info(self) -> dict:
        return {
            "name": config.APP_NAME,
            "version": config.APP_VERSION,
            "build": config.BUILD_DATE,
            "data_dir": str(config.data_dir()),
            "logs_dir": str(config.logs_dir()),
            "frozen": config.is_frozen(),
            # 把 Office 状态一起返回，避免前端漏调 detect_office 时徽章错误
            # 若预热还没完成，返回 None；前端自己兜底调 detect_office
            "office": self._office_cache,
        }

    def get_config(self) -> dict:
        return config.load_config()

    def update_config(self, partial: dict) -> dict:
        cfg = config.load_config()
        cfg.update(partial or {})
        config.save_config(cfg)
        return cfg

    # ---------------- 监控目录管理 ----------------
    def add_watch_dir(self, path: str) -> dict:
        cfg = config.load_config()
        path = str(Path(path).resolve())
        if not Path(path).exists():
            return {"ok": False, "error": "目录不存在"}
        if path in cfg["watch_dirs"]:
            return {"ok": True, "config": cfg, "msg": "已存在，未重复添加"}
        cfg["watch_dirs"].append(path)
        config.save_config(cfg)
        try:
            watcher.get().reload()
        except Exception as e:  # noqa: BLE001
            log.warning("reload watcher 失败 err=%s", e)
        return {"ok": True, "config": cfg}

    def remove_watch_dir(self, path: str) -> dict:
        cfg = config.load_config()
        cfg["watch_dirs"] = [d for d in cfg["watch_dirs"] if d != path]
        config.save_config(cfg)
        try:
            watcher.get().reload()
        except Exception as e:  # noqa: BLE001
            log.warning("reload watcher 失败 err=%s", e)
        return {"ok": True, "config": cfg}

    # ---------------- 扫描 ----------------
    def scan(self, only_pending: bool = True) -> dict:
        if not self._scan_lock.acquire(blocking=False):
            return {"ok": False, "error": "扫描进行中"}
        try:
            self._scan_progress = {"phase": "start", "total": 0}

            def cb(ev: dict) -> None:
                self._scan_progress = ev

            result = scanner.scan_and_parse(progress_cb=cb, only_pending=only_pending)
            return {"ok": True, "result": result}
        except Exception as e:  # noqa: BLE001
            log.exception("扫描异常 err=%s", e)
            self._scan_progress = {"phase": "error", "error": str(e)}
            return {"ok": False, "error": str(e)}
        finally:
            self._scan_lock.release()

    def scan_async(self, only_pending: bool = True) -> dict:
        """非阻塞触发；前端轮询 scan_progress() 取进度。"""
        if not self._scan_lock.acquire(blocking=False):
            return {"ok": False, "error": "扫描进行中"}

        def _run() -> None:
            try:
                self._scan_progress = {"phase": "start", "total": 0}

                def cb(ev: dict) -> None:
                    self._scan_progress = ev

                scanner.scan_and_parse(progress_cb=cb, only_pending=only_pending)
            except Exception as e:  # noqa: BLE001
                log.exception("异步扫描异常 err=%s", e)
                self._scan_progress = {"phase": "error", "error": str(e)}
            finally:
                self._scan_lock.release()

        threading.Thread(target=_run, daemon=True).start()
        return {"ok": True}

    def scan_progress(self) -> dict:
        return self._scan_progress

    # ---------------- 增量变化检查 ----------------
    def check_changes(self) -> dict:
        """
        检查监控目录的磁盘实际文件 vs 库内记录的差异。
        - added：磁盘有、库没有
        - changed：路径相同但指纹变化（size/mtime）
        - removed：库有、磁盘没有
        仅做对比，不修改数据库。给前端弹窗用。

        watchdog 事件仅用作"有变化"的提示触发源，真正的 diff 仍以指纹为准，
        避免事件抖动/漏报导致状态不准。
        """
        if self._scan_lock.locked():
            return {"ok": True, "busy": True, "added": [], "changed": [], "removed": []}
        try:
            cfg = config.load_config()
            allowed = {e.lower() for e in cfg.get("scan_extensions", [])}
            watch_dirs = cfg.get("watch_dirs", [])

            disk_files = scanner.list_target_files(watch_dirs, allowed)
            disk_map: dict[str, tuple[int, float]] = {}
            for p in disk_files:
                try:
                    st = p.stat()
                except OSError:
                    continue
                disk_map[str(p)] = (st.st_size, st.st_mtime)

            # 库内现有
            rows = db.conn().execute(
                "SELECT abs_path, size, mtime FROM files"
            ).fetchall()
            db_map = {r["abs_path"]: (r["size"], r["mtime"]) for r in rows}

            added: list[str] = []
            changed: list[str] = []
            removed: list[str] = []
            for path, (sz, mt) in disk_map.items():
                if path not in db_map:
                    added.append(path)
                else:
                    d_sz, d_mt = db_map[path]
                    # 允许 0.5s 内的 mtime 抖动
                    if d_sz != sz or abs(d_mt - mt) > 0.5:
                        changed.append(path)
            for path in db_map.keys():
                if path not in disk_map:
                    removed.append(path)

            # 清空 watchdog 的 dirty 标记（已转化为 diff 结果）
            try:
                watcher.get().drain_dirty()
            except Exception:  # noqa: BLE001
                pass

            return {
                "ok": True,
                "busy": False,
                "added": added,
                "changed": changed,
                "removed": removed,
            }
        except Exception as e:  # noqa: BLE001
            log.exception("check_changes 异常 err=%s", e)
            return {"ok": False, "error": str(e)}

    def watcher_status(self) -> dict:
        try:
            return {"ok": True, **watcher.get().peek_dirty()}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    # ---------------- 数据查询 ----------------
    def stats(self) -> dict:
        return db.stats()

    def list_files(self, category: str | None = None, ext: str | None = None,
                   keyword: str | None = None, limit: int = 5000,
                   offset: int = 0) -> list[dict]:
        if keyword and keyword.strip():
            fts_q = build_fts_query(keyword.strip())
            if fts_q:
                try:
                    rows = db.search_fts(fts_q, category=category or None,
                                         ext=ext or None, limit=limit)
                except Exception as e:  # noqa: BLE001
                    log.warning("FTS 查询失败，回退 LIKE err=%s query=%s", e, fts_q)
                    rows = db.list_files(category=category or None, ext=ext or None,
                                         keyword=keyword, limit=limit, offset=offset)
            else:
                rows = db.list_files(category=category or None, ext=ext or None,
                                     keyword=keyword, limit=limit, offset=offset)
        else:
            rows = db.list_files(category=category or None, ext=ext or None,
                                 keyword=None, limit=limit, offset=offset)
        # 反序列化 outline / keywords
        for r in rows:
            r["outline"] = _safe_json(r.get("outline")) or []
            r["keywords"] = _safe_json(r.get("keywords")) or []
        return rows

    def get_file(self, file_id: int) -> dict | None:
        rows = db.list_files()
        for r in rows:
            if r["id"] == file_id:
                r["outline"] = _safe_json(r.get("outline")) or []
                r["keywords"] = _safe_json(r.get("keywords")) or []
                return r
        return None

    # ---------------- 系统操作 ----------------
    def open_path(self, path: str) -> dict:
        try:
            os.startfile(path)  # type: ignore[attr-defined]
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def open_data_dir(self) -> dict:
        return self.open_path(str(config.data_dir()))

    # ---------------- Office 检测 ----------------
    def detect_office(self, refresh: bool = False) -> dict:
        if not refresh and self._office_cache is not None:
            log.info("Office 检测 命中缓存 result=%s", self._office_cache)
            return self._office_cache
        try:
            self._office_cache = office_detector.detect()
            log.info("Office 检测 成功 office=%s wps=%s any=%s",
                     self._office_cache.get("office", {}).get("installed"),
                     self._office_cache.get("wps", {}).get("installed"),
                     self._office_cache.get("any"))
        except Exception as e:  # noqa: BLE001
            log.warning("Office 检测异常 err=%s", e)
            self._office_cache = {"office": {"installed": False}, "wps": {"installed": False}, "any": False}
        return self._office_cache

    # ---------------- 文件预览 ----------------
    def read_file_for_preview(self, file_id: int) -> dict:
        """
        PDF：返回 file:// URL 交给前端 iframe 直接加载，避免大数据通过 JS Bridge 传输。
        其他：返回 base64（受 PREVIEW_MAX_BYTES 限制）。
        """
        c = db.conn()
        cur = c.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()
        if cur is None:
            return {"ok": False, "error": "文件不存在"}
        path = Path(cur["abs_path"])
        if not path.exists():
            return {"ok": False, "error": "文件已被移动或删除", "abs_path": str(path)}
        try:
            size = path.stat().st_size
        except OSError as e:
            return {"ok": False, "error": f"无法读取文件：{e}"}

        ext = path.suffix.lower()

        # PDF 走 file:// URL，避免 base64 大数据
        if ext == ".pdf":
            return {
                "ok": True,
                "mode": "file_url",
                "file_name": cur["file_name"],
                "ext": ext,
                "size": size,
                "abs_path": str(path),
                "file_url": path.as_uri(),
            }

        if size > PREVIEW_MAX_BYTES:
            return {"ok": False,
                    "error": f"文件过大（{size // 1024 // 1024}MB），请用本地应用打开",
                    "too_large": True, "size": size}
        try:
            with path.open("rb") as fp:
                raw = fp.read()
        except OSError as e:
            return {"ok": False, "error": f"读取失败：{e}"}
        return {
            "ok": True,
            "mode": "base64",
            "file_name": cur["file_name"],
            "ext": ext,
            "size": size,
            "abs_path": str(path),
            "base64": base64.b64encode(raw).decode("ascii"),
        }

    def read_pptx_preview(self, file_id: int) -> dict:
        """
        PPTX 预览：python-pptx 逐页提取文本与图片（base64），做卡片式展示。
        不追求版式还原。
        """
        c = db.conn()
        cur = c.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()
        if cur is None:
            return {"ok": False, "error": "文件不存在"}
        path = Path(cur["abs_path"])
        if not path.exists():
            return {"ok": False, "error": "文件已被移动或删除"}
        if path.suffix.lower() != ".pptx":
            return {"ok": False, "error": "仅支持 .pptx"}
        try:
            from pptx import Presentation  # noqa
            prs = Presentation(str(path))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"解析失败：{e}"}

        slides: list[dict] = []
        for idx, slide in enumerate(prs.slides, 1):
            title = None
            texts: list[str] = []
            images: list[str] = []  # base64 data-uri
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        t = "".join(run.text for run in para.runs).strip()
                        if not t:
                            continue
                        texts.append(t)
                        if title is None:
                            title = t
                elif getattr(shape, "shape_type", None) == 13:  # picture
                    try:
                        img = shape.image
                        b = base64.b64encode(img.blob).decode("ascii")
                        mime = img.content_type or "image/png"
                        images.append(f"data:{mime};base64,{b}")
                    except Exception:  # noqa: BLE001
                        pass
            slides.append({
                "index": idx,
                "title": title or f"幻灯片 {idx}",
                "texts": texts,
                "images": images[:3],  # 每页最多 3 张图，防止体量爆炸
            })
            if idx >= 200:  # 防御：大 PPT
                break
        return {
            "ok": True,
            "file_name": cur["file_name"],
            "abs_path": str(path),
            "total": len(slides),
            "slides": slides,
        }

    def _path_of_id(self, file_id: int) -> str | None:
        c = db.conn()
        row = c.execute("SELECT abs_path FROM files WHERE id=?", (file_id,)).fetchone()
        return row["abs_path"] if row else None

    # ---------------- 用户偏好（UI 设置） ----------------
    def get_prefs(self) -> dict:
        cfg = config.load_config()
        prefs = cfg.get("prefs", {})
        # 合并默认值，保证旧配置也能得到新字段
        defaults = {
            "default_view": "card",        # card | list
            "card_density": "compact",     # compact | comfortable
            "auto_update": True,           # 检测到变化后是否自动更新
        }
        for k, v in defaults.items():
            prefs.setdefault(k, v)
        return prefs

    def set_prefs(self, prefs: dict) -> dict:
        cfg = config.load_config()
        cur = cfg.get("prefs", {})
        cur.update(prefs or {})
        cfg["prefs"] = cur
        config.save_config(cfg)
        return cur

    # ---------------- 目录选择（原生对话框） ----------------
    def browse_dir(self) -> dict:
        """弹出原生文件夹选择对话框。"""
        try:
            import webview  # 延迟导入，避免非窗口环境出错
            windows = webview.windows or []
            if not windows:
                return {"ok": False, "error": "窗口未初始化"}
            result = windows[0].create_file_dialog(webview.FOLDER_DIALOG)
            if not result:
                return {"ok": False, "cancelled": True}
            picked = result[0] if isinstance(result, (list, tuple)) else result
            return {"ok": True, "path": str(picked)}
        except Exception as e:  # noqa: BLE001
            log.exception("browse_dir 失败 err=%s", e)
            return {"ok": False, "error": str(e)}

    # ---------------- 诊断 ----------------
    def diag_health(self) -> dict:
        try:
            # 把 Api 维护的 Office 缓存传给诊断模块，统一数据源
            r = diagnostics.health(office_override=self._office_cache)
            ofc = r.get("office", {})
            log.info("diag_health 返回: office.installed=%s wps.installed=%s any=%s (cache=%s)",
                     ofc.get("office", {}).get("installed"),
                     ofc.get("wps", {}).get("installed"),
                     ofc.get("any"),
                     self._office_cache is not None)
            return r
        except Exception as e:  # noqa: BLE001
            log.exception("diag_health 异常 err=%s", e)
            return {"ok": False, "error": str(e)}

    def diag_tail_log(self, lines: int = 300, level: str | None = None) -> dict:
        try:
            return diagnostics.tail_log(lines=lines, level=level)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def diag_retry_failed(self, file_ids: list[int] | None = None) -> dict:
        """将失败的文件重置为 pending，之后调用方自行触发扫描。"""
        try:
            r = diagnostics.retry_failed(file_ids)
            return r
        except Exception as e:  # noqa: BLE001
            log.exception("diag_retry_failed 异常 err=%s", e)
            return {"ok": False, "error": str(e)}

    def diag_retry_and_scan(self, file_ids: list[int] | None = None) -> dict:
        """重置失败文件并立即触发异步扫描（常用组合）。"""
        r = self.diag_retry_failed(file_ids)
        if not r.get("ok") or r.get("reset", 0) == 0:
            return r
        self.scan_async(only_pending=True)
        return r

    def diag_export(self) -> dict:
        try:
            r = diagnostics.export_diag_zip()
            return r
        except Exception as e:  # noqa: BLE001
            log.exception("diag_export 异常 err=%s", e)
            return {"ok": False, "error": str(e)}

    def diag_open_log_file(self) -> dict:
        """直接用本地应用打开主日志文件。"""
        log_file = config.logs_dir() / "app.log"
        return self.open_path(str(log_file))


def _safe_json(s):
    if not s:
        return None
    try:
        return json.loads(s)
    except Exception:
        return None

