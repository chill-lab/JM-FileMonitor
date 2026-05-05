@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM 用 pythonw.exe 无控制台窗口启动；如果系统没有 pythonw，则回退 python
where pythonw >nul 2>&1
if %errorlevel%==0 (
  start "" pythonw -m backend.main
) else (
  start "" python -m backend.main
)
exit /b 0
