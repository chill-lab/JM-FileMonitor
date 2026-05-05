@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [JM-FileMonitor] 调试模式启动（保留控制台输出）...
echo 数据目录：%~dp0data
echo 日志：%~dp0data\logs\app.log
echo.
python -m backend.main
echo.
echo [程序已退出] 按任意键关闭窗口...
pause >nul
