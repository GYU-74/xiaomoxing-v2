@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title 小模型 Windows 实机交互验收
set "PYTHONIOENCODING=utf-8:replace"
set "PYTHONPATH=%~dp0小模型_本地版_v2"
set "XM_WIN_VALIDATE_OUT=%~dp0Windows验收报告"
set "XM_ALLOW_SYSTEM_PYTHON=1"

if exist "%~dp0小模型_本地版_v2\python\python.exe" (
  set "PY=%~dp0小模型_本地版_v2\python\python.exe"
) else if exist "%~dp0python\python.exe" (
  set "PY=%~dp0python\python.exe"
) else (
  where py >nul 2>nul
  if not errorlevel 1 (
    set "PY=py -3"
  ) else (
    set "PY=python"
  )
)

echo 即将验收：侧栏、底部产出、终端、标准输入、生成物和布局记忆。
echo 使用独立隔离数据目录，不读取或修改正式 XiaoMoXingData。
echo 过程中会自动操作窗口，请勿移动鼠标或关闭程序。
echo.
%PY% "%~dp0小模型_本地版_v2\Windows实机验收.py"
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
  echo 验收完成，请把 Windows验收报告 中最新时间目录的报告和截图反馈。
) else (
  echo 验收发现失败项，请把 Windows验收报告 中最新时间目录的报告和截图反馈。
)
echo.
pause
exit /b %RC%
