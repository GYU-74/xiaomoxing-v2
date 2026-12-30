@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 小模型客户端

echo 正在启动小模型客户端…
echo.

if exist "dist\小模型Qt客户端.exe" goto run_qt_dist
if exist "小模型Qt客户端.exe" goto run_qt_exe

rem 优先用随包自带的 Python（零安装包里有 python\ 目录）；家机的系统 Python 不理会的
if exist "python\python.exe" goto use_bundled

where py >nul 2>&1
if errorlevel 1 goto use_python
py -3 -c "import sys" >nul 2>&1
if errorlevel 1 goto use_python
set "PY=py -3"
goto check_tk

:use_python
where python >nul 2>&1
if errorlevel 1 goto no_python
python -c "import sys" >nul 2>&1
if errorlevel 1 goto no_python
set "PY=python"

:use_bundled
set "PY=python\python.exe"
rem 清掉可能污染包内解释器的全局变量
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
goto check_tk

:check_tk
if not exist "qt_app.py" goto classic_tk
%PY% -c "import PySide6.QtWidgets, PySide6.QtMultimedia" >nul 2>&1
if not errorlevel 1 (
  %PY% qt_app.py
  if errorlevel 1 pause
  exit /b 0
)
echo Qt 前台依赖未装齐，将使用经典 Tk 界面。
echo 如需 Qt：%PY% -m pip install -r requirements-qt.txt

:classic_tk
%PY% -c "import tkinter" >nul 2>&1
if errorlevel 1 goto no_tk
if not exist "app.py" goto no_app
%PY% app.py
if errorlevel 1 pause
exit /b 0

:run_qt_dist
"dist\小模型Qt客户端.exe"
if errorlevel 1 pause
exit /b 0

:run_qt_exe
"小模型Qt客户端.exe"
if errorlevel 1 pause
exit /b 0

:no_python
echo [提示] 没找到 Python，也没有打包好的 exe。二选一：
echo        1）双击 build_exe.bat 生成免安装 exe（需联网装 PyInstaller）
echo        2）安装 Python 3：https://www.python.org/downloads/
echo           安装第一屏务必勾选 "Add Python to PATH"
echo.
pause
exit /b 1

:no_tk
echo [提示] 这个 Python 没有 tkinter 图形库，界面起不来。
echo        重装 Python 时，勾选 "tcl/tk and IDLE"。
echo.
pause
exit /b 1

:no_app
echo [提示] 当前目录没有 app.py。
echo        请把本脚本放在「小模型_本地版_v2」文件夹里运行。
echo.
pause
exit /b 1
