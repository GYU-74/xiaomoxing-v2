#!/bin/bash
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then
  PY=python3
else
  PY=python
fi
"$PY" "点我_图形界面.py"
rc=$?
if [ $rc -ne 0 ]; then
  echo
  echo "启动失败（退出码 $rc）。"
  echo "Debian/Ubuntu 缺 tkinter 时装一次： sudo apt install python3-tk"
  echo "macOS 用 python.org 官方安装包，自带 tkinter。"
  echo
  read -n 1 -s -r -p "按任意键关闭…"
fi
