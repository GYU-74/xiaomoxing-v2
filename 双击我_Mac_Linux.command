#!/bin/bash
cd "$(dirname "$0")"
echo "========================================"
echo "  小模型 本地版 v1"
echo "========================================"
if ! command -v python3 >/dev/null 2>&1; then
  echo "[!] 没找到 python3，请先安装 Python 3。"
  read -p "按回车退出..."
  exit 1
fi
python3 -V
echo
echo "开始跑 1200 拍（约 10 秒）..."
echo
python3 跑起来.py 1200
echo
echo "========================================"
echo "  跑完了。产物在 输出/ 目录里。"
echo "  音符.mid 双击就能听。"
echo "========================================"
read -p "按回车退出..."
