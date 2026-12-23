@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "QUIET="
if /i "%~1"=="--quiet" set "QUIET=1"

where py >nul 2>&1
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")

%PY% -c "import sys" >nul 2>&1
if not %errorlevel%==0 (
    echo [缺失] 没找到 Python 3，冒烟测试需要 Python 才能跑。
    echo        exe 本身不需要 Python，只有这个测试脚本需要。
    if not defined QUIET pause
    exit /b 1
)

%PY% "冒烟测试.py" %2
set "RC=%errorlevel%"
if not defined QUIET pause
exit /b %RC%
