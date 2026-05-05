# TECH-DESIGN - 技术设计文档

> JM-FileMonitor 知识管理面板
> 文档版本：v1.0 · 最后更新：2026-04-26

---

## 1. 整体架构

```
┌──────────────────────────────────────────────────────────────────┐
│                     JM-FileMonitor.exe                            │
│                                                                    │
│   ┌──────────────────────┐         ┌──────────────────────────┐  │
│   │   Python 主进程       │◄────────►│   WebView2 渲染进程       │  │
│   │   (PyInstaller 打包)  │ JS Bridge│   (Microsoft Edge 内核)   │  │
│   │                      │  串行队列 │                          │  │
│   │  ┌────────────────┐  │         │   ┌──────────────────┐    │  │
│   │  │  Api (JS Bridge)│  │         │   │  index.html      │    │  │
│   │  │  - app_info    │  │         │   │  Vue 3 + ElPlus  │    │  │
│   │  │  - scan        │  │         │   │  (本地 vendor/)  │    │  │
│   │  │  - search_fts  │  │         │   └──────────────────┘    │  │
│   │  │  - detect_office│  │         │                          │  │
│   │  └────────────────┘  │         │                          │  │
│   │                      │         │                          │  │
│   │  ┌────────────────┐  │         │                          │  │
│   │  │  Scanner       │  │         │                          │  │
│   │  │  + 4 worker     │  │         │                          │  │
│   │  └────┬───────────┘  │         │                          │  │
│   │       │               │         │                          │  │
│   │  ┌────▼─────────┐    │         │                          │  │
│   │  │  Parsers      │   │         │                          │  │
│   │  │  docx/pptx/   │   │         │                          │  │
│   │  │  pdf/xlsx     │   │         │                          │  │
│   │  └────┬─────────┘    │         │                          │  │
│   │       │               │         │                          │  │
│   │  ┌────▼──────────┐   │         │                          │  │
│   │  │  Summarizer    │  │         │                          │  │
│   │  │  jieba+TextRank│  │         │                          │  │
│   │  └────┬──────────┘   │         │                          │  │
│   │       │               │         │                          │  │
│   │  ┌────▼──────────┐   │         │                          │  │
│   │  │  DB (SQLite +  │  │         │                          │  │
│   │  │       FTS5)    │  │         │                          │  │
│   │  └───────────────┘   │         │                          │  │
│   │                      │         │                          │  │
│   │  ┌────────────────┐  │         │                          │  │
│   │  │  Watcher       │  │         │                          │  │
│   │  │  watchdog 多目录│  │         │                          │  │
│   │  └────────────────┘  │         │                          │  │
│   └──────────────────────┘         └──────────────────────────┘  │
│                                                                    │
└──────────────────────────────────────────────────────────────────┘
                          │
                          │ 读 / 写 / 监听
                          ▼
   ┌─────────────────────────────────────────────────┐
   │  本地文件系统                                     │
   │  - watch_dirs/* (用户的 PPT/DOCX/PDF/XLSX)       │
   │  - %APPDATA%/JM-FileMonitor/                     │
   │      knowledge.db (SQLite + FTS5)               │
   │      logs/app.log, crash.log                    │
   │      config.json                                │
   └─────────────────────────────────────────────────┘
```

---

## 2. 技术栈

| 层 | 选型 | 版本 | 备注 |
|---|---|---|---|
| **桌面壳** | PyWebview | 5.4 | Win 后端用 winforms + WebView2 |
| **WebView** | Windows WebView2 | 系统自带 | Edge Chromium 内核 |
| **后端语言** | Python | 3.12.10 | 全部依赖打包进 exe |
| **前端框架** | Vue 3 + Element Plus | 3.4.38 / 2.7.7 | CDN 版本本地化（vendor/） |
| **数据库** | SQLite + FTS5 | 标准库自带 | 中文分词走 jieba 后切词 |
| **文档解析** | python-docx / python-pptx / openpyxl / pdfplumber | latest | |
| **NLP** | jieba | latest | 含 dict.txt 词典 |
| **文件监控** | watchdog | latest | Windows 用 ReadDirectoryChangesW |
| **图像** | Pillow (PIL) | latest | python-pptx/pdfplumber 间接依赖 |
| **打包** | PyInstaller | 6.11.1 | onedir 模式 + zip 分发 |

---

## 3. 架构选型

### 3.1 为什么选 PyWebview 而不是 Electron / Tauri / WPF？

| 方案 | 体积 | 启动 | 前端开发 | 后端开发 | 是否选 |
|---|---|---|---|---|---|
| **PyWebview + WebView2** | 62MB | 4s | Vue CDN，无 build | Python（rich 生态） | ✅ |
| Electron | 100+MB | 1-2s | Vue + Webpack | Node.js（无等价 jieba/python-docx） | ❌ |
| Tauri | 10-20MB | 0.5-1s | Vue + Webpack | Rust（团队需重学） | ❌ |
| WPF / WinForms | 30MB | 1s | XAML | C#（全栈重写） | ❌ |
| Streamlit / Gradio | 200MB+ | 5s+ | Python（受限） | Python | ❌ 太重不像 app |

**关键决策**：保留 Python 后端是硬约束（python-docx / pdfplumber / jieba 三件套在其他语言生态里没有等价物，重写工作量按周计）。所以"语言已定 Python"，剩下选项是 PyWebview / Tkinter / Streamlit。PyWebview 在视觉效果和开发效率上完胜。

### 3.2 为什么不做"纯网页 + HTTP server"方案？

详细分析见 PRD §6"决策记录"。简短结论：
- 浏览器禁止 `file://` 直连调系统应用 → "点击卡片用 WPS 打开"无法实现
- 医院用户搞不定"双击 bat → 看黑框 → 打开浏览器 → 输 localhost"
- PyWebview 本质就是"内嵌 WebView 加载本地内容"，是行业 SOTA（VS Code/Cursor/微信开发者工具同款）

### 3.3 为什么不用大模型做摘要？

| 维度 | jieba + TextRank | LLM API |
|---|---|---|
| 隐私 | ✅ 本地 | ❌ 文件正文出网 |
| 网络 | ✅ 离线 | ❌ 必须联网 |
| 成本 | ✅ 0 | 💰 按 token 计 |
| 中文质量 | ✅ TF-IDF 关键词够用 | ✅ 更好 |
| 部署 | ✅ 词典 5MB 内置 | ❌ API key 管理 |

医院场景 → 隐私第一 → 不犹豫选本地。

---

## 4. 数据流

### 4.1 启动流程

```
T+0     双击 exe
T+1.2s  Python 解释器加载完毕，imports 完成
T+1.2s  Api() 实例化 → 启动后台线程预热 office 检测（~50ms）
T+1.3s  watcher 启动监听 watch_dirs
T+1.3s  webview.create_window 调用
T+1.3s  webview.start() → WebView2 开始加载
T+~3s   WebView2 ready → index.html 加载 → splash 显示
T+~3.3s app.js 执行 → Vue mount → onMounted 触发
T+~3.4s waitForApi() 拿到 pywebview.api
T+~3.4s app_info() 返回（含预热好的 office 状态）
T+~3.6s refreshAll() 完成
T+~3.6s splash 隐藏，UI 完全可用
T+~3.6s 后台线程启动初始扫描（only_pending=True）
```

### 4.2 扫描流程

```
scan() 入口
  ↓
list_target_files(watch_dirs, allowed_exts)   # 遍历目录列出候选
  ↓
diff_pending(disk_files)                     # ★ 必须先拿 pending 列表
  ↓                                            否则永远 diff 不到新文件
upsert_file(path, size, mtime, fingerprint)   # 写指纹（会重置 parse_status=pending）
  ↓
restore_unchanged_status(...)                 # 恢复未变化文件的旧状态
  ↓
ThreadPoolExecutor(4 workers).submit(parse_one) for each pending
  ↓
Parser.parse() 提取 title/outline/body/keywords
  ↓
Summarizer 走 jieba TextRank
  ↓
Classifier 按文件名优先 → 正文兜底
  ↓
DB.insert summary + outline + keywords + category
  ↓
update_fts_index(jieba 切词后空格连接)        # ★ 必须切词，FTS5 默认 tokenizer 不识别中文
  ↓
SQL commit
```

### 4.3 增量监控

```
watchdog 事件 → handler.on_created/modified/deleted
  ↓
更新 watcher.last_event_ts
  ↓
前端每 2s 轮询 watcher_status() → 检测 last_event_ts 变化
  ↓
800ms 防抖 → 触发 check_changes()
  ↓
对比 disk_files vs db_files：added / changed / removed
  ↓
auto_update == true：直接 scan()
auto_update == false：弹增量对话框让用户确认
  ↓
扫描完成 → 右下角通知
```

---

## 5. 关键技术决策与踩坑

### 5.1 打包形态

#### 之前的 onefile 模式（已废弃）
- 单 exe 62MB
- 每次启动把自己解压到 `%TEMP%\_MEIxxxxx`，**5-8 秒纯白屏**
- 用户体验差

#### 当前的 onedir 模式
- `dist/JM-FileMonitor/` 目录（165MB）
- `JM-FileMonitor.exe` 仅 10MB 启动器，依赖外置在 `_internal/`
- 启动时间 **1.2s 后端就绪 + 2-3s WebView2 + 0.5s 前端 ≈ 4s**
- 分发用 zip 压缩为 65MB 单文件，用户解压一次后多次双击秒开

build.spec 关键差异：
```python
# onefile（旧）：所有依赖打进 exe
exe = EXE(pyz, a.scripts, a.binaries, a.zipfiles, a.datas, ...)

# onedir（新）：依赖外置，COLLECT 集中
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, ...)
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, ...)
```

### 5.2 PyInstaller 瘦身（813MB → 62MB）

机器上装过 torch/paddle/tensorflow 时，PyInstaller 默认会递归抓依赖膨胀到 813MB。通过 `excludes` 手动排除 ~40 个大包：

```python
excludes=[
    'torch', 'torchvision', 'paddle', 'paddleocr', 'tensorflow',
    'transformers', 'numpy', 'scipy', 'pandas', 'sklearn',
    'matplotlib', 'cv2', 'PyQt5', 'PyQt6', 'tkinter',
    'pytest', 'playwright', 'IPython', 'jupyter',
    'flask', 'fastapi', 'aiohttp',
    # ... 详见 build.spec
]
```

### 5.3 PIL 必须 `collect_all` 显式收集

只把 PIL 从 excludes 移除还不够 —— 因为 numpy 被排除，PIL 的官方 hook 会断链：

```python
from PyInstaller.utils.hooks import collect_all
pil_datas, pil_binaries, pil_hiddenimports = collect_all('PIL')
# 过滤掉带回的 numpy/scipy/matplotlib/pandas
pil_hiddenimports = [m for m in pil_hiddenimports
    if not any(m.startswith(b) for b in ('numpy','scipy','matplotlib','pandas'))]

datas += pil_datas
# Analysis 的 binaries=pil_binaries
# hiddenimports += pil_hiddenimports
```

### 5.4 前端 CDN 资源必须本地化

医院内网不能直连外网，CDN 拉不下来 = 白屏。把三件套下载到 `frontend/vendor/`：

| 资源 | 大小 |
|---|---|
| vue.global.prod.js | 143 KB |
| element-plus.full.min.js | 938 KB |
| element-plus.css | 319 KB |

注意：Element Plus CSS 里的图标全是 `data:image/svg+xml` 内联，不依赖远程资源。验证方法：扫 frontend 目录应 0 个 `https://` 匹配。

### 5.5 Office 检测必须后端预热 + app_info 带出

不能只靠 `onMounted` 里调 `detect_office()`：

**问题**：Vue 的 onMounted 在 PyWebview 上**偶发跳过 detect_office 调用**（WebView2 缓存/API 就绪时序/异步 await 链路抖动），有概率完全跳过。日志显示同一 exe 连开三次，第 1/3 次有 detect_office 调用，第 2 次没有。

**解法**（多重保障）：
1. `Api.__init__()` 起后台线程预热，~50ms 完成
2. `app_info()` 把 `_office_cache` 一并返回
3. 前端 `office.value` 初始为 null = "检测中"，避免显示"未检测到"误导
4. 兜底：仅当 `appInfo.office == null` 时才主动调 `detect_office()`

### 5.6 PPTX 必须有降级解析路径

大 PPT (>100MB) 和从互联网下载的 PPT 里很可能有 `ppt/media/*` 的 CRC 损坏（`BadZipFile` 或 `Error -3 decompressing`），但**正文 XML 完好**。

python-pptx 的 `Presentation()` 遇到任何坏块就拒绝打开整个包 → 整个文件白丢。

**降级路径**（`backend/parsers/pptx_parser.py::_parse_xml_fallback`）：
- `zipfile.ZipFile` + `xml.etree` 直读 `ppt/slides/slide*.xml`
- 提取 `<a:t>` 文本 run，**完全跳过 media/**
- 实测 281MB / 287MB / 11MB 三个坏 pptx 全部能救出 20 / 77 / 1 页正文

### 5.7 PyWebview 串行 JS Bridge

PyWebview 的 winforms 后端是**单队列串行**的：前端并发的 API 调用会被排队执行。

教训：onMounted 里**关键路径的轻量 API 必须 await 在前面**。比如 detect_office 是 <50ms 的注册表查询，但如果排在 `await refreshAll()`（可能 25 秒）后面，UI 上就会延迟 25 秒才显示 Office 徽章。

### 5.8 logger 在 `--noconsole` 下要容错

PyInstaller `--noconsole` 模式（无控制台窗口）下 `sys.stderr = None`。logger 的 StreamHandler 初始化必须 try/except 包裹，否则启动即崩溃。

### 5.9 frozen 下 jieba 字典路径

```python
if sys.frozen:
    jieba.set_dictionary(str(resource_root() / 'jieba' / 'dict.txt'))
```

### 5.10 config.json 用 utf-8-sig 读

Windows 记事本 / PowerShell `Out-File -Encoding UTF8` 默认加 UTF-8 BOM (EF BB BF)。Python `open(p, encoding='utf-8')` 不剥 BOM → `json.loads` 抛异常 → config 退回默认值 → watch_dirs 神秘清空。

修复：`open(p, encoding='utf-8-sig')`（无 BOM 时等同 utf-8）。

### 5.11 必须有启动 splash

PyWebview 启动 4-5 秒白屏期（Python 1.2s + WebView2 2-3s + Vue 0.5s）。`index.html` 顶部内联 CSS 一个全屏 splash（spinner + 状态文字），由 onMounted 完成核心初始化后通过 `window._splashHide()` 移除。状态文字按阶段更新（"正在连接后端…" / "正在检测办公软件…" / "正在加载知识库…"）。

7 秒兜底强制隐藏，防止任何 await 卡死。

### 5.12 PyInstaller + PyWebview 的方法暴露规则

PyWebview 默认把以 `_` 开头的方法当私有方法**不暴露给前端 `window.pywebview.api`**。如果想从前端调用，方法名必须以非下划线开头（如 `fe_perf` 而非 `_fe_perf`）。

---

## 6. 数据库设计

```sql
CREATE TABLE files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    abs_path TEXT UNIQUE NOT NULL,
    file_name TEXT NOT NULL,
    ext TEXT NOT NULL,
    size INTEGER,
    mtime REAL,
    fingerprint TEXT,                   -- MD5(path+size+mtime)
    category TEXT,                      -- 制度规范/培训资料/...
    parse_status TEXT,                  -- pending/ok/failed
    parse_error TEXT,
    created_at TEXT,
    updated_at TEXT
);

CREATE TABLE summaries (
    file_id INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
    title TEXT,
    summary TEXT,
    outline TEXT,                       -- JSON list
    keywords TEXT                       -- JSON list
);

-- FTS5 全文索引（注意：不要用 contentless 模式）
CREATE VIRTUAL TABLE files_fts USING fts5(
    file_name, summary, outline, keywords
);
```

**FTS5 注意事项**：
- 不要用 `content=''`：虽然省空间但不支持 DELETE by rowid 和 bm25
- 写入前必须 jieba 切词后空格连接，否则中文不可检索
- 多词查询用 AND 精准召回；停用词表手动维护（"的了和是在"）避免 OR 召回全表

---

## 7. 性能基线

### 实测数据（onedir + 2006 条假数据）

| 接口 | 平均耗时 |
|---|---|
| `stats()` | < 1ms |
| `list_files(limit=5000)` 返回 2006 条 | 53ms |
| `list_files(category=运营管理)` | 5ms |
| `search_fts(精确查询)` | < 1ms |
| `search_fts(模糊召回 500 条)` | 624ms（极端场景） |

### 启动耗时（onedir）

| T+ms | 阶段 |
|---|---|
| 0 | exe 双击 |
| 1224 | Python imports + logger 完成 |
| 1226 | Api() 实例化（含 office 后台预热） |
| 1230 | watcher 启动 + create_window |
| 1230 | 进入 webview.start() |
| ~3500 | onMounted 触发 + pywebview.api 就绪 |
| ~3786 | Office 状态从 app_info 拿到 |
| ~3975 | refreshAll 完成，splash 隐藏 |

### 前端虚拟滚动

| 数据规模 | DOM 数 |
|---|---|
| 50 条 | 32 |
| 200 条 | 32 |
| 500 条 | 32 |
| 1000 条 | 32 |

VirtualGrid 永远只渲染可见区 + buffer，性能与数据量无关。

---

## 8. 安全 & 隐私

- ✅ **零网络**：完整离线运行，不调用任何外部 API
- ✅ **只读**：解析过程只读用户文件，不修改/不移动/不删除
- ✅ **诊断包脱敏**：导出的诊断 zip 包含日志/配置/db schema，**不含文件正文**
- ✅ **数据物理隔离**：所有数据在 `%APPDATA%\JM-FileMonitor\` 用户私有目录
- ✅ **不需要管理员权限**：以普通用户身份运行

---

## 9. 已知限制

| 限制 | 影响 | 缓解 |
|---|---|---|
| 单机模式 | 不支持多人协作 | MVP 阶段不做 |
| WebView2 启动慢 2-3s | 启动总耗时 4 秒 | splash 缓解，无法绕过 |
| WebView2 双进程内存共 ~450MB | 内存占用看起来高 | 与 Electron / Chrome 同级，是 chromium 架构特性 |
| 老 .doc/.ppt/.xls 不深度解析 | 这些文件只有元信息 | 提示用户用 WPS 打开 |
| 扫描件 PDF 无文字 | 摘要为空 | 提示用户"可能是扫描件" |
| 无代码签名 | Win Defender 首次警告"未知发布者" | 后续可购买代码签名证书消除 |

---

## 10. 项目结构

```
JM-FileMonitor/
├─ docs/                  本目录的文档
├─ backend/               17 个 Python 模块
│   ├─ main.py            PyWebview 入口（含 _bootstrap + crash.log 兜底）
│   ├─ api.py             JS Bridge（前端所有 pywebview.api.xxx）
│   ├─ scanner.py         扫描 + 并发解析编排
│   ├─ watcher.py         watchdog 多目录监控
│   ├─ diagnostics.py     诊断 + 导出包 + 失败重试
│   ├─ office_detector.py Win 注册表扫 WPS/Office
│   ├─ summarizer.py      jieba TextRank 摘要
│   ├─ classifier.py      关键词规则分类
│   ├─ db.py              SQLite + FTS5 (非 contentless 模式)
│   ├─ logger.py          日志（noconsole 下 stderr=None 容错）
│   ├─ config.py          配置（含 resource_root() 兼容 _MEIPASS）
│   └─ parsers/           docx/pptx/pdf/xlsx 解析（pptx 含降级路径）
├─ frontend/              3 文件 + vendor/
│   ├─ index.html         含内联 splash CSS
│   ├─ app.js             Vue3 单文件应用
│   ├─ styles.css         macOS Tahoe Liquid Glass tokens
│   └─ vendor/            Vue 3.4.38 / Element Plus 2.7.7 本地化
├─ tests/                 pytest + Playwright
├─ scripts/               开发/调试/打包验证脚本
├─ data/                  开发期数据（打包后切到 %APPDATA%）
├─ build.spec             PyInstaller 配置（onedir 模式）
├─ 打包.bat               一键打包到 dist/
├─ 启动.bat / 启动(调试).bat
└─ README.md
```
