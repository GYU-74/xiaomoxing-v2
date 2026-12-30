#!/bin/zsh
# Qt 原生前台（macOS / Linux）。原 Tk 客户端入口保留。
cd "$(dirname "$0")" || exit 1
echo "=== 小模型 · Qt 前台（群聊 / 内嵌浏览器 / 测量）==="
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c "import PySide6.QtWidgets, PySide6.QtMultimedia" >/dev/null 2>&1; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "未找到已安装 PySide6（含多媒体）的 Python 3.10–3.13。"
  echo "请先安装：python3 -m pip install -r requirements-qt.txt"
  echo "Ubuntu/Debian 若缺图形库，还需安装 Qt/EGL/NSS 等运行库；桌面版通常已具备。"
  exit 1
fi
if ! "$PY" -c "import PySide6.QtWebEngineCore, PySide6.QtWebEngineWidgets" >/dev/null 2>&1; then
  echo "提示：当前 $PY 的 PySide6 不含 WebEngine。其他页面可运行，但内嵌浏览器不可用。"
  echo "需要浏览器时，请换用 Python 3.12/3.13，并重新安装："
  echo "  $PY -m pip install --upgrade -r requirements-qt.txt"
fi
if [ "$(id -u 2>/dev/null)" = "0" ] && [ "$(uname -s)" = "Linux" ]; then
  echo "警告：不要用 root 运行日常桌面程序。隔离测试如需关闭 Chromium 沙箱，"
  echo "请自行设置 QTWEBENGINE_DISABLE_SANDBOX=1；正式使用应使用普通用户。"
fi
exec "$PY" qt_app.py
