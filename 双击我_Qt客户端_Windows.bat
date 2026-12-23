@echo off
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8:replace"
cd /d "%~dp0"
title 小模型 · Qt 前台
echo === 小模型 · Qt 前台（群聊 / 主持人 / 流式 / 浏览器 / 测量）===
if exist "python\pythonw.exe" (
  if not defined XIAOMOXING_DATA set "XIAOMOXING_DATA=%~dp0..\XiaoMoXingData"
  if not defined XIAOMOXING_GROUP_CONFIG set "XIAOMOXING_GROUP_CONFIG=%XIAOMOXING_DATA%\group_chat.json"
  if not defined XIAOMOXING_BROWSER_DIR set "XIAOMOXING_BROWSER_DIR=%XIAOMOXING_DATA%\browser_profile"
  if not exist "%XIAOMOXING_DATA%" mkdir "%XIAOMOXING_DATA%"
  start "" "python\pythonw.exe" "qt_app.py"
  exit /b 0
)
set "PY="
for %%P in (py python) do (
  if not defined PY (
    %%P -c "import PySide6.QtWidgets, PySide6.QtMultimedia" >nul 2>nul
    if not errorlevel 1 set "PY=%%P"
  )
)
if not defined PY (
  echo 未找到已安装 PySide6（含多媒体）的 Python。
  echo 推荐 Python 3.12 或 3.13，然后运行：
  echo   py -m pip install -r requirements-qt.txt
  pause
  exit /b 1
)
%PY% -c "import PySide6.QtWebEngineCore, PySide6.QtWebEngineWidgets" >nul 2>nul
if errorlevel 1 (
  echo 提示：当前 Python/PySide6 不含 WebEngine。其他页面可运行，但内嵌浏览器不可用。
  echo 请使用 Python 3.12/3.13 并重新安装：
  echo   %PY% -m pip install --upgrade -r requirements-qt.txt
)
%PY% qt_app.py
if errorlevel 1 pause
