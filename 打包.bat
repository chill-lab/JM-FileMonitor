@echo off
chcp 65001 >nul
cd /d "%~dp0"

REM === 从 config.py 读版本号 ===
for /f "tokens=2 delims==" %%A in ('findstr /R "APP_VERSION" backend\config.py') do set RAW_VER=%%A
set APP_VER=%RAW_VER: =%
set APP_VER=%APP_VER:"=%
for /f "tokens=2 delims==" %%A in ('findstr /R "BUILD_DATE" backend\config.py') do set RAW_DATE=%%A
set BUILD_DATE=%RAW_DATE: =%
set BUILD_DATE=%BUILD_DATE:"=%

set DIST_NAME=JM-FileMonitor-v%APP_VER%
set ZIP_NAME=%DIST_NAME%-%BUILD_DATE%.zip

echo ================================
echo  JM-FileMonitor 打包 v%APP_VER%
echo  构建日期：%BUILD_DATE%
echo  产物目录：dist\%DIST_NAME%\
echo  分发包：  dist\%ZIP_NAME%
echo ================================
echo.

REM 1. 确保 PyInstaller 已装
python -c "import PyInstaller" 2>nul
if errorlevel 1 (
  echo [!] 未检测到 PyInstaller，正在安装...
  python -m pip install pyinstaller==6.11.1
)

REM 2. 只清理 build（保留 dist 里的旧版本）
if exist build rd /s /q build
REM 如果本版本目录已存在则清掉重建（同版本重打）
if exist "dist\%DIST_NAME%" rd /s /q "dist\%DIST_NAME%"
if exist "dist\%ZIP_NAME%" del /q "dist\%ZIP_NAME%"

REM 3. 执行打包
echo [打包中] 大约 1-2 分钟...
python -m PyInstaller build.spec --clean --noconfirm

REM 4. 检查产物
if not exist "dist\%DIST_NAME%\JM-FileMonitor.exe" (
  echo.
  echo [X] 打包失败，请查看上面的错误信息
  exit /b 1
)

REM 5. 压缩为带版本号的 zip
echo.
echo [压缩中] 生成 %ZIP_NAME% ...
powershell -NoProfile -Command "Compress-Archive -Path 'dist\%DIST_NAME%\*' -DestinationPath 'dist\%ZIP_NAME%' -Force"

REM 6. 报告结果
echo.
echo ========================================
echo  打包成功！v%APP_VER% (%BUILD_DATE%)
echo ========================================
for %%I in ("dist\%DIST_NAME%\JM-FileMonitor.exe") do echo  exe 启动器: %%~zI 字节
for %%I in ("dist\%ZIP_NAME%") do (
  set /a SIZE_MB=%%~zI / 1048576
  call echo  分发 zip:   %%SIZE_MB%% MB  dist\%ZIP_NAME%
)
echo.
echo  dist/ 目录下的所有版本：
dir /b /ad dist 2>nul
echo.
echo  使用方式：
echo    1. 把 dist\%ZIP_NAME% 给用户
echo    2. 用户解压到任意目录，双击 JM-FileMonitor.exe
echo ========================================
explorer dist
exit /b 0
