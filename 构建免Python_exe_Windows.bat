@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"
title 构建小模型 Qt Windows 免 Python 程序

echo ============================================================
echo   仅开发者需要运行本脚本；日常使用请直接双击现成的启动入口。
echo   必须在 Windows 10/11 x64 上构建，不能用本脚本交叉生成
echo   macOS/Linux 程序，也不能在 Linux 上生成已验证的 Windows exe。
echo ============================================================
echo.

set "PY="
where py >nul 2>nul
if not errorlevel 1 (
    py -3.12 -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY=py -3.12"
)
if not defined PY (
    where python >nul 2>nul
    if not errorlevel 1 (
        python -c "import sys;assert sys.version_info[:2] in ((3,12),(3,13))" >nul 2>nul
        if not errorlevel 1 set "PY=python"
    )
)
if not defined PY (
    echo [失败] 需要 64 位 Python 3.12 或 3.13 来执行构建。
    echo 这只是构建环境；生成的 dist 程序不需要用户安装 Python。
    pause
    exit /b 1
)

if not exist ".build-venv\Scripts\python.exe" (
    echo [1/3] 创建独立构建环境 .build-venv ...
    %PY% -m venv .build-venv
    if errorlevel 1 goto :fail
)
set "BPY=%~dp0.build-venv\Scripts\python.exe"

echo [2/3] 安装/核对 Qt WebEngine 与 PyInstaller ...
"%BPY%" -m pip install --upgrade pip
if errorlevel 1 goto :fail
"%BPY%" -m pip install -r requirements-qt.txt "pyinstaller>=6.11,<7"
if errorlevel 1 goto :fail

echo [3/3] 构建目录版 exe ...
"%BPY%" -m PyInstaller --noconfirm --clean --distpath dist --workpath build "小模型Qt前台.spec"
if errorlevel 1 goto :fail
if not exist "dist\小模型Qt前台\小模型Qt前台.exe" (
    echo [失败] PyInstaller 返回成功，但未找到 dist\小模型Qt前台\小模型Qt前台.exe
    pause
    exit /b 1
)

echo.
echo [完成] dist\小模型Qt前台\小模型Qt前台.exe
echo 请把整个“小模型Qt前台”文件夹一起复制，不能只复制 exe。
echo 首次启动会在 exe 旁建立“小模型数据”。请在 Windows 实机验证：
echo 总线、对话、训练落盘、主持人、流式回复、内嵌浏览器和关闭回收。
pause
exit /b 0

:fail
echo.
echo [失败] 构建未完成，请保留本窗口中的错误信息。
pause
exit /b 1
