@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================
echo   小模型 本地版 v1
echo ========================================
echo.
where python >nul 2>nul
if errorlevel 1 (
  echo [!] 没找到 python。
  echo     请先装 Python 3.6 或更高版本： https://www.python.org/downloads/
  echo     安装时务必勾选 "Add Python to PATH"
  echo.
  pause
  exit /b 1
)
python -V
echo.
echo 开始跑 1200 拍（约 10 秒）...
echo.
python 跑起来.py 1200
echo.
echo ========================================
echo   跑完了。产物在 输出\ 目录里。
echo   里面的 音符.mid 双击就能听。
echo ========================================
pause
