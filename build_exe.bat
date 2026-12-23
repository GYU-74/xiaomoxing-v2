@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================
echo   小模型客户端 - 打包前环境自检
echo ============================================
echo.

rem ---------- 1/6 查找 Python ----------
set "PY="
where py >nul 2>&1
if %errorlevel%==0 (
    py -3 -c "import sys" >nul 2>&1
    if !errorlevel!==0 set "PY=py -3"
)
if not defined PY (
    where python >nul 2>&1
    if !errorlevel!==0 (
        python -c "import sys" >nul 2>&1
        if !errorlevel!==0 set "PY=python"
    )
)
if not defined PY (
    echo [1/6] [缺失] 没找到 Python 3
    echo        去 https://www.python.org/downloads/ 下载安装，
    echo        安装第一屏务必勾选 "Add Python to PATH"。
    goto :fail
)
for /f "delims=" %%v in ('%PY% -c "import sys;print(sys.version.split()[0])"') do set "PYVER=%%v"
echo [1/6] [通过] Python %PYVER%

rem ---------- 2/6 版本 ----------
%PY% -c "import sys;sys.exit(0 if sys.version_info>=(3,8) else 1)" >nul 2>&1
if not %errorlevel%==0 (
    echo [2/6] [过旧] Python %PYVER% 太老，PyInstaller 需要 3.8 及以上
    echo        请升级 Python 后重试。
    goto :fail
)
echo [2/6] [通过] 版本满足 3.8+

rem ---------- 3/6 tkinter ----------
%PY% -c "import tkinter" >nul 2>&1
if not %errorlevel%==0 (
    echo [3/6] [缺失] 当前 Python 没有 tkinter 图形库
    echo        重装 Python 时，在组件列表勾选 "tcl/tk and IDLE"。
    goto :fail
)
%PY% -c "import tkinter;tkinter.Tcl()" >nul 2>&1
if not %errorlevel%==0 (
    echo [3/6] [缺失] tkinter 存在但 Tcl/Tk 运行时损坏
    echo        同样重装 Python 并勾选 "tcl/tk and IDLE"。
    goto :fail
)
echo [3/6] [通过] tkinter / Tcl 图形库

rem ---------- 4/6 pip ----------
%PY% -m pip --version >nul 2>&1
if not %errorlevel%==0 (
    echo [4/6] [修复] pip 不可用，尝试用 ensurepip 补装…
    %PY% -m ensurepip --upgrade >nul 2>&1
)
%PY% -m pip --version >nul 2>&1
if not %errorlevel%==0 (
    echo [4/6] [失败] pip 仍不可用
    echo        重装 Python 时勾选 "pip"。
    goto :fail
)
for /f "tokens=2 delims= " %%p in ('%PY% -m pip --version') do set "PIPVER=%%p"
echo [4/6] [通过] pip !PIPVER!

rem ---------- 5/6 源式与程序文件 ----------
set "MISSING="
for %%f in ("01_细胞源式主件.txt" "02_环境源式主件.txt" "03_事件泵源式.txt" "04_榜样输入清单.json" "05_宿主解释器.py" "yinfu.py" "接口总线服务.py" "app.py" "bus.py" "分子账.py") do (
    if not exist "%%~f" set "MISSING=!MISSING! %%~f"
)
if not exist "榜样原件" set "MISSING=!MISSING! 榜样原件\"
if defined MISSING (
    echo [5/6] [缺失] 当前目录缺少：!MISSING!
    echo        请确认本脚本放在模型包目录里运行。
    goto :fail
)
echo [5/6] [通过] 源式与程序文件齐全

rem ---------- 6/6 PyInstaller ----------
%PY% -m PyInstaller --version >nul 2>&1
if not %errorlevel%==0 (
    echo [6/6] [安装] 首次使用，正在安装 PyInstaller…
    %PY% -m pip install --upgrade pyinstaller
    if not !errorlevel!==0 (
        echo [6/6] [失败] PyInstaller 安装失败。多半是网络问题，先试国内镜像：
        echo        %PY% -m pip install pyinstaller -i https://pypi.tuna.tsinghua.edu.cn/simple
        goto :fail
    )
)
for /f "delims=" %%v in ('%PY% -m PyInstaller --version') do set "PYIVER=%%v"
echo [6/6] [通过] PyInstaller !PYIVER!
echo.
echo 自检全部通过，开始打包（约需 1-2 分钟）…
echo 详细日志在同目录的 build.log 里。
echo.

rem ============ 真正执行打包：调 Python helper，彻底绕开 bat 续行/引号/CRLF 坑 ============
rem helper 是纯 Python 文件，参数按 list 传，100% 可控。
if not exist "build_exe_helper.py" (
    echo [失败] 缺少 build_exe_helper.py，请确认完整解压了 zip。
    pause
    exit /b 1
)
if exist "build.log" del "build.log"
%PY% build_exe_helper.py
set "PI_RC=!errorlevel!"

echo.
echo -------- PyInstaller 退出码: !PI_RC! --------
if not !PI_RC!==0 (
    echo.
    echo [失败] PyInstaller 返回 !PI_RC!。下面是最后 40 行日志：
    echo.
    powershell -NoProfile -Command "Get-Content -Path '!LOG!' -Tail 40"
    echo.
    echo 完整日志：!LOG!
    pause
    exit /b 1
)

rem ===== 关键校验：PyInstaller 说成功不算数，必须 exe 真实存在 =====
set "EXE=%~dp0dist\小模型客户端.exe"
if not exist "!EXE!" (
    echo.
    echo ============================================================
    echo [严重] PyInstaller 退出码 0，但找不到 exe：
    echo        !EXE!
    echo ============================================================
    echo.
    echo 常见原因（按概率）：
    echo  1. Windows Defender 或其他杀软刚写完就给隔离了。
    echo     打开 Windows 安全中心 - 病毒和威胁防护 - 保护历史记录
    echo     把被隔离的（小模型客户端.exe）还原出来，之后建议把 dist\
    echo     目录加白名单。
    echo  2. exe 生成在别的目录。下面列出本脚本所在文件夹下所有 exe：
    echo.
    dir /s /b "%~dp0*.exe" 2>nul || echo （当前目录下找不到任何 exe）
    echo.
    echo  3. build.log 里最后几行可能有线索：
    echo.
    powershell -NoProfile -Command "Get-Content -Path 'build.log' -Tail 30"
    echo.
    echo 完整日志：%~dp0build.log
    pause
    exit /b 1
)

for %%a in ("!EXE!") do set "EXE_SIZE=%%~za"
echo.
echo ============================================
echo   打包完成
echo ============================================
echo 产物：!EXE!
echo 大小：!EXE_SIZE! 字节
echo 日志：%~dp0build.log
echo.

rem 自动冒烟测试：拉起 exe 跑一遍接口，确认产物真能用
if exist "冒烟测试.bat" (
    echo 自动运行冒烟测试…
    call "冒烟测试.bat" --quiet
    if not !errorlevel!==0 (
        echo.
        echo [注意] 冒烟测试未通过。exe 已生成，但可能在本机环境有问题，
        echo        请把上面的 [失败] 行发我，暂不要拷到别的电脑使用。
        pause
        exit /b 1
    )
)

echo.
echo 这个 exe 自带 Python 与图形库，拷到任何 Windows 机器
echo 双击即可运行，不需要安装任何东西。
pause
exit /b 0

:err
echo.
echo [失败] 打包过程报错，请把上面最后几行错误发我。
pause
exit /b 1

:fail
echo.
echo 自检未通过，已停止。按上面的提示补齐后再运行本脚本。
pause
exit /b 1
