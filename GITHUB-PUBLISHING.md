# GitHub 发布指南

本文档提供将 JM-FileMonitor 发布到 GitHub 的完整步骤。

## 📋 发布前检查清单

- [ ] 代码已整理到 `githubsource/` 目录
- [ ] 已创建 `.gitignore`
- [ ] 已创建 `README.md`
- [ ] 已创建 `LICENSE`
- [ ] 已创建 `requirements.txt`
- [ ] 敏感信息已清除（密码、API Key 等）
- [ ] 代码可以正常运行
- [ ] 文档完整（PRD、技术设计、用户手册、部署文档）

## 🚀 发布步骤

### 步骤 1：在 GitHub 创建仓库

1. 登录 [GitHub](https://github.com/)
2. 点击右上角 `+` → `New repository`
3. 填写仓库信息：
   - **Repository name**: `JM-FileMonitor`
   - **Description**: `本地知识管理工具 - 专为医院非技术人员设计的文档监控与检索系统`
   - **Public/Private**: 选择公开或私有
   - **Initialize**: 不勾选任何选项（README、.gitignore、license 我们已手动创建）
4. 点击 `Create repository`

### 步骤 2：初始化本地仓库

```bash
# 进入项目目录
cd d:\workbuddy-space\JM-FileMonitor\githubsource

# 初始化 Git 仓库
git init

# 添加所有文件到暂存区
git add .

# 创建首次提交
git commit -m "Initial commit: JM-FileMonitor v0.2.0

- 实现文件监控与解析
- 支持 Word/PPT/Excel/PDF
- 全文检索（FTS5 + jieba）
- Office/WPS 检测
- 诊断中心
- PyInstaller 打包"
```

### 步骤 3：关联远程仓库

```bash
# 替换 YOUR_USERNAME 为你的 GitHub 用户名
git remote add origin https://github.com/YOUR_USERNAME/JM-FileMonitor.git

# 验证远程仓库
git remote -v
```

### 步骤 4：推送到 GitHub

```bash
# 推送主分支
git branch -M main
git push -u origin main
```

### 步骤 5：创建 Release（发布版本）

1. 在 GitHub 仓库页面，点击 `Releases` → `Create a new release`
2. 填写发布信息：
   - **Tag version**: `v0.2.0`
   - **Release title**: `JM-FileMonitor v0.2.0`
   - **Description**: 复制以下内容

```markdown
## 🎉 JM-FileMonitor v0.2.0 正式发布！

### ✨ 核心功能
- 🔍 自动监控指定目录的文档变化
- 📝 智能解析 Word/PPT/Excel/PDF 内容
- 🔎 中文全文检索（SQLite FTS5 + jieba）
- 🖥️ 一键调用本地 WPS/Office 打开
- 📊 诊断中心实时监控解析状态

### 📦 安装方式
1. 下载 `JM-FileMonitor-v0.2.0-20260429.zip`
2. 解压到任意目录
3. 双击 `JM-FileMonitor.exe` 即可运行

### 🖥️ 系统要求
- Windows 10/11
- WebView2 Runtime（Win11 自带）
- 可选：WPS 或 Microsoft Office

### 📝 完整变更日志
查看 [CHANGELOG.md](docs/CHANGELOG.md)

---

**⭐ 如果这个项目对你有帮助，请给个 Star！**
```

3. 附加文件：上传 `JM-FileMonitor-v0.2.0-20260429.zip`
4. 点击 `Publish release`

### 步骤 6：完善仓库设置

1. **添加 Topics**（仓库分类标签）
   - 进入仓库 → `About` → 点击齿轮图标
   - 添加标签：`python`, `vue`, `document-management`, `fulltext-search`, `pywebview`, `hospital`, `offline`, `windows`

2. **启用 Issues**
   - `Settings` → `General` → `Features` → 勾选 `Issues`

3. **启用 Discussions**（可选）
   - `Settings` → `General` → `Features` → 勾选 `Discussions`

## 🔄 后续更新流程

### 提交代码更新

```bash
# 1. 修改代码后，查看变更
git status

# 2. 添加变更文件
git add .

# 3. 提交变更
git commit -m "feat: 新增 XX 功能"

# 4. 推送到 GitHub
git push origin main
```

### 发布新版本

```bash
# 1. 更新版本号（修改 backend/config.py 中的 APP_VERSION）
# 2. 更新 CHANGELOG.md
# 3. 打包新版本
打包.bat

# 4. 提交代码
git add .
git commit -m "chore: release v0.3.0"
git push origin main

# 5. 创建新的 Release（参考步骤 5）
# 6. 上传新的 ZIP 文件
```

## 📸 添加截图（强烈推荐）

在 `docs/screenshots/` 目录添加应用截图：

```bash
# 创建截图目录
mkdir docs\screenshots

# 拍摄以下截图并保存：
# - main.png (主界面)
# - detail.png (文件详情)
# - diagnostics.png (诊断中心)
# - search.png (搜索功能)
```

然后在 README.md 中取消注释截图部分。

## 🎯 提高项目质量的建议

1. **添加更多文档**
   - `CONTRIBUTING.md`（贡献指南）
   - `CODE_OF_CONDUCT.md`（行为准则）
   - `.github/ISSUE_TEMPLATE/`（Issue 模板）
   - `.github/PULL_REQUEST_TEMPLATE/`（PR 模板）

2. **添加 CI/CD**
   - 使用 GitHub Actions 自动打包测试
   - 自动发布 Release

3. **添加 Badges**
   - 在 README.md 顶部添加更多徽章（已部分添加）

4. **编写测试用例**
   - 添加 `tests/` 目录
   - 使用 pytest 编写单元测试

## 🆘 常见问题

### Q1: 推送时出现认证错误
**A**: GitHub 已不支持密码认证，需要使用：
- Personal Access Token (PAT)
- 或 SSH Key

推荐使用 SSH Key：
```bash
# 生成 SSH Key
ssh-keygen -t ed25519 -C "your_email@example.com"

# 添加 SSH Key 到 GitHub
# 复制 ~/.ssh/id_ed25519.pub 内容
# GitHub → Settings → SSH and GPG keys → New SSH key

# 修改远程仓库 URL 为 SSH
git remote set-url origin git@github.com:YOUR_USERNAME/JM-FileMonitor.git
```

### Q2: 如何忽略已提交的文件？
**A**:
```bash
# 从 Git 仓库删除但保留本地文件
git rm --cached filename
git commit -m "Remove filename from repository"

# 确保 .gitignore 中有该文件
echo "filename" >> .gitignore
git add .gitignore
git commit -m "Update .gitignore"
```

### Q3: 如何修改提交信息？
**A**:
```bash
# 修改最后一次提交信息
git commit --amend -m "新的提交信息"

# 强制推送到远程（慎用）
git push --force origin main
```

---

**完成以上步骤后，你的项目就成功发布到 GitHub 了！ 🎉**
