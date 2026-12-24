@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title 小模型 · 命名命令书
set "PYTHONIOENCODING=utf-8:replace"

set "PY="
if exist "python\python.exe" (
  set "PY=python\python.exe"
  if not defined XIAOMOXING_DATA set "XIAOMOXING_DATA=%~dp0..\XiaoMoXingData"
)
if not defined PY (
  where py >nul 2>nul
  if not errorlevel 1 set "PY=py"
)
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo 未找到 Python。完整便携包应自带 python\python.exe，请完整解压后再运行。
  pause
  exit /b 1
)
if defined XIAOMOXING_DATA if not exist "%XIAOMOXING_DATA%" mkdir "%XIAOMOXING_DATA%"

echo 手填：直接按提示输入；模板：加 --模板；导入：加 --导入 命令书.json。
echo 查看：加 --看；换名换壳：加 --换壳。核只读，旧核留档不删除。
echo.
%PY% 命名.py %*
echo.
pause
