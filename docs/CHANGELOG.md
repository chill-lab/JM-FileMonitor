# CHANGELOG - 变更记录

> JM-FileMonitor 知识管理面板
> 遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/) 规范

---

## [v0.2.0] - 2026-04-29

### 改进
- **分类 pill 多行展示**：toolbar-2 的分类标签从"单行横滚（溢出看不到）"改为"多行 flex-wrap 全部展示"。分类多时自动换行，所有分类一眼可见。
- **版本化打包**：打包产物带版本后缀（`JM-FileMonitor-v0.2.0-20260429.zip`），旧版本保留在 dist/ 不被覆盖。build.spec 自动从 config.py 读版本号。

### 修复
- toolbar-2 去掉 `overflow: hidden` + 固定高度，改为 `min-height` + `flex-wrap`，分类标签不再被裁切。

---

## [v0.1.0] - 2026-04-26

**首个 MVP 版本，给医院内测用**

### 🎯 阶段里程碑（P1-P7）

#### P1 骨架
- ✅ PyWebview 窗口跑起来
- ✅ 项目结构搭好

#### P2 核心
- ✅ 多目录扫描（递归遍历）
- ✅ 4 类文档解析（python-docx / python-pptx / openpyxl / pdfplumber）
- ✅ 文件指纹去重（path+size+mtime → MD5）
- ✅ 4 worker 并发解析
- ✅ jieba + TextRank 摘要
- ✅ 关键词规则分类（制度/培训/运营/财务/医疗/其他）
- ✅ SQLite 入库
- ✅ Vue3 + Element Plus 最小面板（CDN）

#### P3 检索体验
- ✅ SQLite FTS5 中文全文检索（含 jieba 切词）
- ✅ 关键词高亮（黄底橙字）
- ✅ 分类 / 类型 / 关键词三维筛选
- ✅ Ctrl+K 全局搜索快捷键

#### P4 本地预览
- ✅ Office / WPS 自动检测（注册表 + 安装路径）
- ✅ 一键调本地应用打开
- 🚫 撤销应用内预览（mammoth/SheetJS/iframe）—— 决策：医院 100% 装了 WPS/Office，原生应用保真度 100% 且开发量为零

#### P5 增量监控
- ✅ watchdog 多目录实时监控
- ✅ check_changes diff（added/changed/removed）
- ✅ 自动更新 vs 弹窗询问 两种模式
- ✅ 右下角 notification 三态反馈

#### P6 诊断
- ✅ 诊断抽屉：总览 / 监控目录 / 解析失败 / 日志 四 Tab
- ✅ 一键重试失败文件
- ✅ 导出诊断包（zip，不含原文件正文，符合医院隐私）
- ✅ 原生目录选择对话框

#### UI v3 大改造
- ✅ macOS Tahoe Liquid Glass 风
- ✅ 上下双行工具栏 + 半透明 + 大圆角 18px
- ✅ 极淡多色渐变背景
- ✅ SF Pro / 苹方 / 微软雅黑 字体栈
- ✅ Apple HIG 风分类侧边栏 + Raycast 风搜索 + Linear 风卡片

#### 自动化测试
- ✅ pytest + Playwright 28 项 / 100% 通过
- ✅ 性能基准（500 / 2000 / 5000 条数据下 6 个接口的 avg/min/max）
- ✅ UI 截图 27 张 + 滚动录屏 + DOM 数验证

#### P7 打包
- ✅ PyInstaller onedir 模式（启动器 10MB + _internal/ 目录）
- ✅ 体积从 813MB（首次）瘦到 62MB（excludes 排除 ~40 个大包）
- ✅ 分发 zip 65MB
- ✅ 双击即用，启动 ~4 秒到主界面

### 📦 关键依赖打包修复

- ✅ PIL 用 `collect_all('PIL')` 显式收集（python-pptx/pdfplumber 间接依赖）
- ✅ pdfminer hidden import 名修正（`pdfminer` 而非 `pdfminer.six`）
- ✅ logger 在 `--noconsole` 下 stderr=None 容错
- ✅ frozen 下 jieba 字典路径显式指定
- ✅ main.py 外层 crash.log 兜底
- ✅ Element Plus / Vue 三件套从 CDN 本地化到 `vendor/`（医院内网必备）

### 🐛 Bug 修复

- ✅ config.json 读用 `utf-8-sig` 解决 Windows 记事本/PowerShell 加 BOM 问题
- ✅ Office 检测改用后端预热 + `app_info()` 附带，绕过 onMounted 偶发跳过 detect_office 问题
- ✅ office.value 初始为 null = "检测中"，避免显示"未检测到"误导
- ✅ PPTX 损坏媒体降级解析路径（zipfile + XML 直读，跳过 ppt/media）
- ✅ JS Bridge 暴露的方法不能 `_` 开头（PyWebview 视为私有）
- ✅ VirtualGrid 自适应列数 + ResizeObserver 重算
- ✅ 卡片去 backdrop-filter 提升大数据量下 GPU 合成性能
- ✅ Vue mount syntax error 由 Playwright 测试发现并修复

### 🎨 体验优化

- ✅ 启动 splash screen（spinner + 实时状态文字）
- ✅ 卡片增高 + 展开按钮 + 详情弹窗（完整摘要/全量章节/关键词）
- ✅ 关键词缓存 regex 优化高亮性能
- ✅ 状态栏每 30s 自动刷新"X 分钟前"

### 📊 性能基线

| 指标 | 值 |
|---|---|
| 启动到 UI 可用 | ~4 秒 |
| stats() | < 1ms |
| list_files(2006 条) | 53ms |
| search_fts 精确查询 | < 1ms |
| 卡片视图 DOM 数 | 恒定 32（任意数据规模） |
| 单文档解析 | 1-3 秒 |

### 📁 真实场景验证

- ✅ 49 份产品参考资料（PPT/DOCX/PDF，最大 287MB）100% 解析成功
- ✅ 包括 3 份大 PPTX 损坏文件走降级路径救出 5657-18468 字正文

### 📚 文档

- ✅ 重写 README.md 为简洁导览
- ✅ 新增 docs/PRD.md - 产品需求
- ✅ 新增 docs/TECH-DESIGN.md - 技术设计
- ✅ 新增 docs/USER-MANUAL.md - 用户手册
- ✅ 新增 docs/DEPLOY.md - 部署运维
- ✅ 新增 docs/CHANGELOG.md - 本文档

---

## [Unreleased] - 计划中

### 优先级 P0（发版前）
- [ ] 应用图标设计（.ico）
- [ ] 1-2 台医院真机内测
- [ ] 用户手册 A4 单面打印版

### 优先级 P1（试点期间）
- [ ] Inno Setup 一键安装包（带卸载入口、桌面快捷方式）
- [ ] 代码签名证书（消除 SmartScreen 警告）
- [ ] 自动升级检测机制

### 优先级 P2（用户反馈驱动）
- [ ] 个人备注 / 标签 / 收藏
- [ ] 增加 markdown / txt / rtf 等格式支持
- [ ] 解析超时设置（避免卡死整个扫描）
- [ ] 摘要质量改进（句子级摘要而非短语级）

### 长期可能（待评估）
- [ ] PPT/PDF 应用内快速预览（需 LibreOffice 转 PDF 评估）
- [ ] 多设备协同（与"单机离线"原则冲突，慎重）
- [ ] 可选大模型摘要增强（默认关闭，作为高级选项）
- [ ] 跨平台（macOS / Linux 版本）

---

## 历史决策记录

### 决策 1：撤销应用内预览（P4 中期）
**日期**：2026-04-26 凌晨
**背景**：原计划做应用内预览（mammoth.js / SheetJS / pdf iframe / pptx 卡片）
**决策**：撤销，统一调本地 WPS/Office
**理由**：医院电脑基本都装 WPS/Office，原生应用保真度 100%，开发量为零；保留代码作为后备

### 决策 2：撤销侧边栏布局，回归上下布局
**日期**：2026-04-26
**背景**：UI v2 用了 240px 侧边栏 + 主内容
**决策**：UI v3 改回上下布局，参考 macOS Tahoe Liquid Glass
**理由**：用户反馈"上下布局更像现代桌面 app"

### 决策 3：onefile → onedir 打包
**日期**：2026-04-26 晚
**背景**：onefile 模式每次启动解压 5-8s 白屏
**决策**：改用 onedir + zip 分发
**理由**：启动从 6-8s 降到 4s；exe 启动器只 10MB；用户解压一次后秒开

### 决策 4：保留当前 PyWebview 架构，不切 Electron/Tauri
**日期**：2026-04-26
**背景**：用户问"是否切到 Electron 提升体验"
**决策**：保留 PyWebview
**理由**：
- python-pptx/pdfplumber/jieba 三件套换 Node.js/Rust 重写工作量按周计
- 启动速度提升只有 1-2s
- 体积反而可能更大
- 当前痛点已经通过 onedir + splash 全部解决

### 决策 5：不做"纯 HTTP 服务 + 浏览器"模式
**日期**：2026-04-26 深夜
**背景**：用户问能否改纯网页方案
**决策**：不做（保留可能性供未来开发期调试用）
**理由**：
- 浏览器禁止 `file://` 调系统应用 → 核心功能"点击打开"无法实现
- 医院用户搞不定"双击 bat → 看黑框 → 打开浏览器 → 输 localhost"
- PyWebview 本质就是"内嵌浏览器加载本地内容"，已经是行业 SOTA 模式
