# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller 打包配置 — JM-FileMonitor
打包命令：pyinstaller build.spec --clean --noconfirm
onedir 模式：启动快、分发用 zip 压缩。
"""
import re
from pathlib import Path
from PyInstaller.utils.hooks import collect_all
import jieba

ROOT = Path(SPECPATH).resolve()

# 从 config.py 读版本号（避免 import backend 导致副作用）
_cfg_text = (ROOT / 'backend' / 'config.py').read_text(encoding='utf-8')
APP_VERSION = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', _cfg_text).group(1)
BUILD_DATE = re.search(r'BUILD_DATE\s*=\s*"([^"]+)"', _cfg_text).group(1)
DIST_NAME = f'JM-FileMonitor-v{APP_VERSION}'
print(f'[build.spec] version={APP_VERSION} build={BUILD_DATE} dist_name={DIST_NAME}')

JIEBA_DIR = Path(jieba.__file__).resolve().parent

# --- 静态资源（前端 + jieba 词典） ---
datas = [
    # 前端整目录 -> 解包后 sys._MEIPASS/frontend/
    (str(ROOT / 'frontend'), 'frontend'),
    # jieba 默认词典（不带会启动报 IOError: dict.txt 找不到）
    (str(JIEBA_DIR / 'dict.txt'), 'jieba'),
]
# 兼容：jieba 高版本可能没有 idf.txt 等，存在则一并带
for opt in ('idf.txt', 'finalseg', 'analyse', 'posseg'):
    p = JIEBA_DIR / opt
    if p.exists():
        if p.is_dir():
            datas.append((str(p), f'jieba/{opt}'))
        else:
            datas.append((str(p), 'jieba'))

# --- PIL/Pillow 完整收集（python-pptx/pdfplumber 的间接依赖）---
# 注意：必须用 collect_all 而不是只加 hiddenimports=['PIL']，
# 因为 Pillow 的 _imaging C 扩展和 .dll 文件需要 binaries + datas 一并打进去。
# 触发原因：我们把 numpy excludes 掉了，PIL 的 hook 断链，需要显式补全。
pil_datas, pil_binaries, pil_hiddenimports = collect_all('PIL')
datas += pil_datas
# 过滤：collect_all 可能带回 numpy/scipy 等 PIL 的可选依赖，保持我们的瘦身策略
pil_hiddenimports = [m for m in pil_hiddenimports
                    if not any(m.startswith(bad) for bad in ('numpy', 'scipy', 'matplotlib', 'pandas'))]

# --- 隐藏 import（PyInstaller 静态分析抓不到的） ---
hiddenimports = [
    # PyWebview Windows 后端
    'webview.platforms.winforms',
    'clr_loader',
    # pdfplumber 内部依赖（注意 import 名是 pdfminer，不是 pdfminer.six；后者是 PyPI 发布名）
    'pdfminer',
    'pdfminer.high_level',
    'pdfminer.layout',
    'pdfminer.pdfpage',
    'pdfminer.pdfparser',
    'pdfminer.pdfdocument',
    'pdfminer.converter',
    # watchdog Windows observer
    'watchdog.observers.read_directory_changes',
    'watchdog.observers.winapi',
    # docx / pptx / openpyxl 偶尔漏抓的子模块
    'docx',
    'pptx',
    'openpyxl',
    'lxml._elementpath',
] + pil_hiddenimports

block_cipher = None

a = Analysis(
    [str(ROOT / 'backend' / 'main.py')],
    pathex=[str(ROOT)],
    binaries=pil_binaries,  # PIL 的 _imaging.pyd 等 C 扩展
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # 深度学习框架（来自其他项目）—— 这是膨胀主因
        'torch', 'torchvision', 'torchaudio', 'torchmetrics',
        'pytorch_lightning', 'pytorch_wpe', 'torch_complex',
        'paddle', 'paddlepaddle', 'paddleocr', 'paddlex',
        'tensorflow', 'tensorboard', 'keras',
        'transformers', 'x_transformers', 'sentencepiece', 'tokenizers',
        # 科学计算（jieba 不需要）
        'numpy', 'scipy', 'pandas', 'sklearn', 'scikit-learn',
        'sympy', 'matplotlib', 'seaborn', 'plotly',
        # 图像/视频（应用没用，但 PIL 不能排除：python-pptx/pdfplumber 依赖它）
        'cv2', 'opencv', 'opencv-python', 'opencv-contrib-python',
        'opencv-python-headless',
        'skimage', 'imageio', 'av',
        # GUI 备选框架
        'tkinter', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6',
        'wx', 'kivy',
        # 测试 / 文档 / 开发期
        'pytest', 'playwright', 'selenium', 'unittest',
        'IPython', 'jupyter', 'notebook', 'jupyter_client',
        'jupyter_core', 'ipykernel', 'nbformat', 'nbconvert',
        'pydoc_data', 'sphinx', 'mypy', 'pylint',
        # 网络框架（不打 web 服务）
        'flask', 'django', 'fastapi', 'uvicorn', 'starlette',
        'aiohttp', 'tornado',
        # 数据库驱动（只用 SQLite，sqlite3 是标准库）
        'pymongo', 'redis', 'psycopg2', 'mysql',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# === onedir 模式 ===
# EXE 只含小启动器，所有依赖以单独文件存在 _internal/ 目录里
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,   # ★ onedir 关键开关：binaries 不打进 exe，外置到目录
    name='JM-FileMonitor',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,           # 不弹黑框
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

# 收集所有依赖到 dist/<DIST_NAME>/ 目录（带版本号）
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=DIST_NAME,
)
