# DEPLOY - 部署运维文档

> 给 IT / 运维 / 信息中心同事
> JM-FileMonitor 知识管理面板的分发、安装、升级与故障处理

---

## 1. 分发清单

### 给最终用户的最小包

只需要一个文件：

```
JM-FileMonitor.zip   ≈ 65 MB
```

位置：`<项目>/dist/JM-FileMonitor.zip`（每次打包后自动生成）

### 用户机器系统要求

| 项 | 要求 | 备注 |
|---|---|---|
| 操作系统 | **Windows 10 (21H1+) 或 Windows 11** 64 位 | 老 Win10 1909/2004 需手动装 WebView2 |
| 内存 | 4 GB+ | 4GB 够用，8GB 流畅 |
| 硬盘 | 500 MB | 程序 165 MB + 知识库存数据空间 |
| 桌面环境 | 已登录用户身份 | 不需要管理员权限 |
| WebView2 Runtime | Win10 21H1+ 自带 / Win11 自带 | 老系统需安装一次 |
| WPS 或 MS Office | 推荐有 | 没有也能跑，只是打开文件走系统默认应用 |

### 网络要求

❌ **运行时不需要任何网络**。所有依赖（Python 运行时 / Vue / Element Plus / jieba 词典）都打包在 exe 内，可在完全离线的内网环境运行。

只有装 WebView2 Runtime 时需要联网（一次性的事）。

---

## 2. 部署步骤（给医院 IT）

### 2.1 单台机器手动部署

```
1. 把 JM-FileMonitor.zip 拷到目标机器（U盘/共享/网盘均可）
2. 右键 → "解压到当前文件夹" 或 7-Zip → 解压到任意位置
   （推荐解压到 C:\Tools\JM-FileMonitor\）
3. 进入 JM-FileMonitor 文件夹
4. 右键 JM-FileMonitor.exe → "发送到" → "桌面快捷方式"
5. 用户双击桌面图标启动
```

### 2.2 批量部署（多台医院机器）

#### 方案 A：网络共享 + 批处理脚本

`deploy.bat`（管理员运行）：
```bat
@echo off
REM 假设服务器共享 \\fileserver\software\JM-FileMonitor.zip
set TARGET=%PROGRAMFILES%\JM-FileMonitor

echo 正在部署 JM-FileMonitor 到 %TARGET%...
xcopy "\\fileserver\software\JM-FileMonitor\*" "%TARGET%\" /E /I /Y

REM 创建桌面快捷方式（所有用户）
powershell -Command "$ws = New-Object -ComObject WScript.Shell; $sc = $ws.CreateShortcut('$env:PUBLIC\Desktop\JM 知识库.lnk'); $sc.TargetPath = '%TARGET%\JM-FileMonitor.exe'; $sc.IconLocation = '%TARGET%\JM-FileMonitor.exe,0'; $sc.Save()"

echo 部署完成
pause
```

#### 方案 B：用 GPO（组策略）下发
适合医院 AD 域环境，把 zip 包推到所有终端 + 自动解压 + 创建快捷方式。

#### 方案 C：未来打 Inno Setup 安装包
计划中，会产出 `JM-FileMonitor-Setup.exe`：
- 双击安装到 `Program Files`
- 自动创建桌面/开始菜单快捷方式
- 控制面板有"卸载"入口
- 解决 SmartScreen 警告（需购买代码签名证书）

---

## 3. WebView2 Runtime 部署

### 检测目标机器是否已装

PowerShell：
```powershell
Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}' -ErrorAction SilentlyContinue | Select-Object pv
```

返回非空 → 已装。

### 离线安装包

下载 [Microsoft Edge WebView2 Evergreen Standalone Installer x64](https://developer.microsoft.com/en-us/microsoft-edge/webview2/)，约 100 MB。

放到内网共享 + 部署脚本里检测后静默安装：
```bat
MicrosoftEdgeWebView2RuntimeInstallerX64.exe /silent /install
```

---

## 4. 数据存储

### 4.1 用户数据位置

```
C:\Users\<用户名>\AppData\Roaming\JM-FileMonitor\
├── config.json              监控目录、扫描扩展名、并发数
├── knowledge.db             SQLite 主库（含 FTS5 索引）
├── knowledge.db-wal         WAL 日志（事务）
├── knowledge.db-shm         共享内存
├── logs/
│   ├── app.log              主日志
│   └── crash.log            崩溃 traceback（正常运行不会有）
├── cache/                   解析缓存（极小）
└── data/exports/            诊断包导出位置
```

### 4.2 备份建议

要备份的关键文件：
- `config.json`：用户配置
- `knowledge.db*`：知识库（含索引）

简单备份脚本：
```bat
xcopy "%APPDATA%\JM-FileMonitor\*.json" "D:\Backup\JM\" /Y
xcopy "%APPDATA%\JM-FileMonitor\knowledge.db*" "D:\Backup\JM\" /Y
```

### 4.3 重置 / 清理

| 操作 | 命令 |
|---|---|
| 重建索引（保留配置）| `del "%APPDATA%\JM-FileMonitor\knowledge.db*"` 然后重启程序，会重新扫描 |
| 完全重置 | `rd /s /q "%APPDATA%\JM-FileMonitor\"` 然后重启程序 |
| 卸载程序 | 删除 `JM-FileMonitor` 文件夹 + 删除上述 AppData 目录 |

---

## 5. 升级流程

JM-FileMonitor 是绿色软件，**升级不破坏数据**。

### 标准升级步骤
```
1. 让用户关闭程序（任务栏右键关闭，或关进程管理器里的 JM-FileMonitor.exe）
2. 用新版 JM-FileMonitor.zip 解压覆盖旧目录
   （或先备份旧目录，新版解压到新位置）
3. 用户重新双击 exe，数据完整保留
```

### 数据迁移（程序换位置）
如果换了安装位置（比如从 D 盘移到 C 盘），**用户数据完全不动**，因为它们在 `%APPDATA%`，与程序位置无关。

### 跨大版本升级
如果未来 schema 有变化，会在程序启动时自动迁移（计划中的 SCHEMA_VERSION 机制）。

---

## 6. 故障处理 SOP

### 故障 1：用户反馈"双击没反应"

诊断步骤：
1. 让用户检查 `%APPDATA%\JM-FileMonitor\logs\crash.log` 是否存在 → 有则发回
2. 检查 Win 版本：`winver`，如果 < Win10 21H1，装 WebView2
3. 检查文件是否被杀毒软件隔离
4. 用调试模式启动（让用户解压并双击 `启动(调试).bat`）看控制台输出

### 故障 2：用户反馈"扫描不到文件"

诊断步骤：
1. 让用户点 **🩺 诊断** → **导出诊断包** 发回
2. 在诊断包的 `health.json` 看 `watch_dirs` 是否正确
3. 看 `app.log` 里 `扫描开始 dirs=[...] total=N` 行
4. 如果 `total=0` 但目录确实有文件 → 可能扩展名不在白名单
5. 检查是否权限问题（用户对该目录无读权限）

### 故障 3：用户反馈"解析失败 N 份"

诊断步骤：
1. 进诊断面板 → "解析失败" Tab 看错误
2. 常见原因：
   - **PDF 是扫描件**：用户须用 OCR 工具转文字版后重扫
   - **PPTX 损坏**：已经有降级解析路径，能救多少救多少
   - **文件太大解析超时**：升级配置或忽略

### 故障 4：用户反馈"程序卡死"

诊断步骤：
1. 检查内存占用，WebView2 + 主进程 ~450MB 是正常的
2. 切到列表视图（比卡片视图轻量）
3. 看是不是 watch_dirs 配了 `C:\` 这种巨大目录
4. 看是不是同时打开了多个实例

### 故障 5：用户反馈"Office 检测不到"

诊断步骤：
1. 看日志里 `Office 检测开始 winreg=可用 / 不可用`
2. 看是否注册表命中行
3. 用户是否安装了 WPS 或 MS Office？检查 `%ProgramFiles%\Microsoft Office\` 或 `%ProgramFiles%\Kingsoft\WPS Office\`
4. 重启程序：office 检测会在启动时跑一次

### 故障 6：用户反馈"中文搜不到"

诊断步骤：
1. 看 jieba 词典是否完整：`dist/JM-FileMonitor/_internal/jieba/dict.txt` 应 ~5MB
2. 检查搜索关键词是否包含特殊字符（避免）
3. 看 SQL：`SELECT * FROM files_fts WHERE files_fts MATCH '<jieba 切词后>';` 在 db 工具里直接试

---

## 7. 诊断包说明

用户在程序里"🩺 诊断 → 导出诊断包"会生成：

```
data/exports/jm-diag-YYYYmmdd-HHMMSS.zip
├── health.json           应用信息 + 路径 + 数据统计 + Office 状态 + 失败列表
├── config.json           用户配置
├── logs/
│   ├── app.log           完整日志（最近 30 天）
│   └── crash.log         如果有
├── db_schema.sql         数据库表结构（不含数据）
└── db_meta.json          每个表的行数（不含内容）
```

**重要**：诊断包**不含**任何用户文件原始内容（PPT/Word 正文 / 摘要 / 关键词都不在里面），符合医院隐私要求。

---

## 8. 性能调优

### 修改并发数
编辑 `%APPDATA%\JM-FileMonitor\config.json`：
```json
{
  "max_workers": 4    // 默认 4，CPU 核多可改 8
}
```
重启程序生效。

### 修改日志级别
```json
{
  "log_level": "DEBUG"   // INFO/WARN/ERROR
}
```
DEBUG 模式日志非常详细，排障用，平时用 INFO。

### 缩减扫描扩展名
如果只想扫 PDF：
```json
{
  "scan_extensions": [".pdf"]
}
```

---

## 9. 安全审计要点

| 审计项 | 状态 |
|---|---|
| 程序是否联网 | ❌ 完全离线，无任何 socket 出栈 |
| 是否要管理员权限 | ❌ 普通用户即可 |
| 是否动用户文件 | ❌ 只读不写 |
| 是否有自启动 | ❌ 不会自添加开机启动项 |
| 是否写注册表 | ❌ 完全不写 |
| 是否能被远程攻击 | ❌ 无监听端口 |
| 数据存储位置 | ✅ %APPDATA% 用户私有目录 |
| 诊断包是否泄密 | ❌ 不含文件正文 |
| 第三方依赖审计 | 见 `backend/requirements.txt` |

---

## 10. 未来运维改进项

- [ ] Inno Setup 一键安装包（含卸载）
- [ ] 代码签名证书（消除 SmartScreen 警告）
- [ ] 应用图标 .ico
- [ ] 自动升级机制（检测新版本 + 静默更新）
- [ ] 集中化日志收集（医院域内 Syslog 服务器）
