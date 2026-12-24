#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 CO8 验收：输入框 Ctrl+V 图片 → 落临时 PNG → 同一附件链。

需要 PySide6；离屏运行：QT_QPA_PLATFORM=offscreen python3 _验收_场域附件剪贴板.py
"""
import importlib.util
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TD = tempfile.mkdtemp(prefix="co8_")
os.environ["XIAOMOXING_DATA"] = TD
通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def _载(名, 路径):
    spec = importlib.util.spec_from_file_location(名, 路径)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    try:
        from PySide6.QtCore import QMimeData, Qt
        from PySide6.QtGui import QImage
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:
        # 无 Qt 的解释器（如 3.14 全量回归环境）不算失败：CO8 需在有 PySide6 的环境单独跑。
        print("[跳过] CO8 需要 PySide6：%s" % exc)
        return 0

    app = QApplication.instance() or QApplication([])
    qt = _载("qt_app_co8", os.path.join(BASE, "qt_app.py"))
    ca = _载("chat_attachments_co8", os.path.join(BASE, "chat_attachments.py"))

    edit = qt.GroupInputEdit()
    got = []
    edit.imagePasted.connect(lambda img: got.append(img))

    img = QImage(40, 30, QImage.Format_RGB32)
    img.fill(Qt.red)
    mime = QMimeData()
    mime.setImageData(img)

    判(edit.canInsertFromMimeData(mime) is True, "CO8a 剪贴板图片可插入判定为真")

    before = edit.toPlainText()
    edit.insertFromMimeData(mime)
    判(len(got) == 1 and edit.toPlainText() == before,
       "CO8b 图片粘贴只发信号、不插入字符", {"信号": len(got), "正文": edit.toPlainText()[:20]})

    # 信号里的图能落 PNG，并沿附件链读出五维
    raw_mime = QMimeData()
    raw_mime.setText("普通文字粘贴")
    edit.insertFromMimeData(raw_mime)
    判("普通文字粘贴" in edit.toPlainText(), "CO8c 普通文字粘贴不受影响", edit.toPlainText()[-8:])

    path = os.path.join(TD, "粘贴图.png")
    判(bool(got) and got[0].save(path, "PNG"), "CO8d 信号里的图可存为 PNG")
    r = ca.load_attachments([path])
    材 = r["materials"]
    判(len(材) == 1 and 材[0].get("模态") == "图" and isinstance(材[0].get("维"), dict),
       "CO8e 粘贴图走同一附件链并出五维", 材[0].get("维") if 材 else None)

    edit.deleteLater()
    app.processEvents()
    print("\n通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
