# JM-FileMonitor
[![Release](https://img.shields.io/github/release/chill-lab/JM-FileMonitor.svg)](https://github.com/chill-lab/JM-FileMonitor/releases)
[![Downloads](https://img.shields.io/github/downloads/chill-lab/JM-FileMonitor/total)](https://github.com/chill-lab/JM-FileMonitor/releases)
[![Last Commit](https://img.shields.io/github/last-commit/chill-lab/JM-FileMonitor.svg)](https://github.com/chill-lab/JM-FileMonitor/commits/main)

> **本地知识管理工具** - 专为医院非技术人员设计的文档监控与检索系统

[![Python](https://img.shields.io/badge/Python-3.12+-blue.svg)](https://www.python.org/)
[![Vue](https://img.shields.io/badge/Vue-3.4+-green.svg)](https://vuejs.org/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

## 📖 项目简介

JM-FileMonitor 是一款**纯本地运行**的知识管理工具，专为医院等非技术环境设计。它能够：

- 🔍 **自动监控**指定目录的 Word/PPT/Excel/PDF 文件变化
- 📝 **智能解析**文档内容，自动提取摘要、大纲和关键词
- 🔎 **全文检索**支持中文分词，快速定位目标文档
- 🖥️ **一键打开**调用本地 WPS/Office 预览编辑
- 📊 **诊断中心**实时监控文件解析状态，导出诊断报告

**核心特点**：
- ✅ 完全离线运行（医院内网环境）
- ✅ 双击 EXE 即用（无需安装 Python/Node.js）
- ✅ 无需管理员权限
- ✅ 60MB 单文件分发

## ✨ 功能特性

### 1. 智能文件监控
- 支持多目录同时监控
- 自动检测文件新增、修改、删除
- 实时解析并更新索引

### 2. 全文检索
- SQLite FTS5 全文搜索引擎
- 中文分词（jieba）+ BM25 排序
- 关键词高亮显示

### 3. 文档解析
- **Word** (.docx): 提取正文、表格、摘要
- **PowerPoint** (.pptx): 提取所有幻灯片文本，支持损坏文件降级解析
- **Excel** (.xlsx): 提取单元格内容和公式
- **PDF**: 提取文本内容和基本信息

### 4. 分类管理
- 基于文件名的智能分类
- 支持多分类标签
- 可自定义分类规则

### 5. 诊断中心
- 实时监控解析状态
- 失败文件一键重试
- 导出完整诊断报告

## 🛠️ 技术栈

### 后端
- **Python 3.12+**
  - PyWebView 5.4 (Windows WebView2 外壳)
  - SQLite + FTS5 (全文搜索)
  - python-docx / python-pptx / openpyxl / pdfplumber (文档解析)
  - jieba (中文分词 + TextRank 摘要)
  - watchdog (文件监控)

### 前端
- **Vue 3** (CDN 本地化，无需 Node 构建)
- **Element Plus** (UI 组件库)
- 纯静态 HTML/CSS/JS，修改即生效

### 打包
- **PyInstaller** onedir 模式
- 最终分发: 62MB ZIP 压缩包
- 启动速度: < 1 秒

## 📦 安装使用

### 方式一：下载发布版（推荐）

1. 前往 [Releases](https://github.com/chill-lab/JM-FileMonitor/releases) 页面
2. 下载最新版的 `JM-FileMonitor-vX.X.X-YYYYMMDD.zip`
3. 解压到任意目录（无需安装）
4. 双击 `JM-FileMonitor.exe` 即可运行

**系统要求**：
- Windows 10/11
- 已安装 WebView2 Runtime（Win11 自带，Win10 需安装）
- 可选：WPS 或 Microsoft Office（用于打开文档）

### 方式二：从源码运行

#### 环境准备
```bash
# 克隆项目
git clone https://github.com/chill-lab/JM-FileMonitor.git
cd JM-FileMonitor

# 安装 Python 依赖
pip install -r requirements.txt

# 下载前端依赖（首次运行）
cd frontend
# Vue 3 和 Element Plus 已本地化到 vendor/ 目录
cd ..
```

#### 启动开发版
```bash
# 双击运行（无黑框）
启动.bat

# 或调试模式（有控制台输出）
启动(调试).bat
```

#### 打包 EXE
```bash
# 运行打包脚本
打包.bat

# 打包完成后在 dist/ 目录生成
# JM-FileMonitor-vX.X.X-YYYYMMDD.zip
```

## 📸 截图

<details>
<summary>点击查看截图</summary>

### 主界面
![主界面](docs/screenshots/总页面.jpg)

### 测试案例
![测试案例](docs/screenshots/测试案例.png)

### 测试过程
![测试过程](docs/screenshots/测试过程.png)

</details>

## 📁 项目结构

```
JM-FileMonitor/
├── backend/                 # Python 后端
│   ├── api.py             # PyWebView API 接口
│   ├── main.py            # 应用入口
│   ├── config.py          # 配置文件
│   ├── db.py              # 数据库操作
│   ├── monitor.py         # 文件监控
│   ├── office_detector.py # Office/WPS 检测
│   ├── parsers/           # 文档解析器
│   │   ├── docx_parser.py
│   │   ├── pptx_parser.py
│   │   ├── xlsx_parser.py
│   │   └── pdf_parser.py
│   └── logger.py          # 日志系统
├── frontend/              # 前端界面
│   ├── index.html         # 主页面
│   ├── app.js             # Vue 应用
│   ├── styles.css         # 样式
│   └── vendor/            # 本地化依赖
│       ├── vue.global.prod.js
│       ├── element-plus.full.min.js
│       └── element-plus.css
├── docs/                  # 文档
│   ├── PRD.md            # 产品需求文档
│   ├── TECH-DESIGN.md    # 技术设计文档
│   ├── USER-MANUAL.md     # 用户手册
│   ├── DEPLOY.md          # 部署文档
│   └── CHANGELOG.md      # 变更日志
├── build.spec             # PyInstaller 配置
├── 打包.bat              # 打包脚本
├── 启动.bat              # 启动脚本（无黑框）
└── 启动(调试).bat        # 调试启动脚本

```

## 🔧 配置说明

配置文件位置：`%APPDATA%\JM-FileMonitor\config.json`

```json
{
  "watch_dirs": ["D:\\文档", "E:\\资料"],
  "max_file_size_mb": 100,
  "auto_update": true,
  "office_preference": "wps",
  "theme": "auto"
}
```

## 📝 开发文档

- [产品需求文档](docs/PRD.md) - 功能需求、用户场景、业务流程
- [技术设计文档](docs/TECH-DESIGN.md) - 架构设计、技术选型、性能优化
- [用户手册](docs/USER-MANUAL.md) - 安装指南、操作说明、常见问题
- [部署文档](docs/DEPLOY.md) - 打包发布、版本管理、分发流程
- [变更日志](docs/CHANGELOG.md) - 版本历史、功能变更

## 🐛 常见问题

### 1. 启动后显示"未检测到 Office/WPS"
**原因**：程序启动时需要检测注册表，首次检测可能需要几秒钟。

**解决**：
- 等待 5 秒后点击"重新检测"
- 确保已安装 WPS 或 Microsoft Office
- 查看诊断中心的 Office 检测结果

### 2. 某些 PDF 解析失败
**原因**：扫描版 PDF（图片格式）无法提取文本。

**解决**：
- 使用 OCR 工具将扫描版转换为可搜索 PDF
- 或手动添加文件摘要

### 3. 打包后的 EXE 无法运行
**原因**：可能缺少 WebView2 Runtime。

**解决**：
- Windows 11 自带 WebView2
- Windows 10 需安装：[下载 WebView2](https://developer.microsoft.com/en-us/microsoft-edge/webview2/)

### 4. 中文搜索无结果
**原因**：FTS5 索引需要在 `config.py` 中正确配置 jieba 词典路径。

**解决**：
- 确保 `backend/jieba/` 目录存在
- 或重新打包 EXE

## 🤝 贡献指南

欢迎提交 Issue 和 Pull Request！

### 开发流程

1. Fork 本项目
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 打开 Pull Request

### 代码规范

- Python: 遵循 PEP 8
- JavaScript: 使用 ESLint 检查
- 提交信息: 使用约定式提交（Conventional Commits）

## 📄 开源协议

本项目采用 MIT 协议开源 - 查看 [LICENSE](LICENSE) 文件了解详情。

## 🙏 致谢

- [PyWebView](https://pywebview.flowrl.com/) - Python + WebView2 桌面应用框架
- [jieba](https://github.com/fxsjy/jieba) - 中文分词库
- [Vue 3](https://vuejs.org/) - 渐进式 JavaScript 框架
- [Element Plus](https://element-plus.org/) - Vue 3 UI 组件库

## 📮 联系方式

- 作者：Jacob Wang
- Email：wk_61sky@163.com
- Issue Tracker：[GitHub Issues](https://github.com/chill-lab/JM-FileMonitor/issues)

---

**⭐ 如果这个项目对你有帮助，请给个 Star！**
