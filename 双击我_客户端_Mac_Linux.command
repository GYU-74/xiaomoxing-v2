#!/bin/bash
# 双击运行：客户端自带接口总线（同进程内启动），无需另开服务
cd "$(dirname "$0")" || exit 1

# 已打包的 Qt 免安装版优先；旧“小模型客户端”exe 是经典 Tk 版。
if [ -x "dist/小模型Qt客户端" ]; then
    exec "dist/小模型Qt客户端"
fi
if [ -x "./小模型Qt客户端" ]; then
    exec "./小模型Qt客户端"
fi

if command -v python3 >/dev/null 2>&1; then
    PY=python3
elif command -v python >/dev/null 2>&1; then
    PY=python
else
    echo "没找到 Python 3，请先安装。"
    read -r -p "按回车退出…" _
    exit 1
fi

if [ -f qt_app.py ] && "$PY" -c "import PySide6.QtWidgets, PySide6.QtMultimedia" >/dev/null 2>&1; then
    exec "$PY" qt_app.py
fi

echo "Qt 前台依赖未装齐，将使用经典 Tk 界面。"
echo "如需 Qt：$PY -m pip install -r requirements-qt.txt"
exec "$PY" app.py
