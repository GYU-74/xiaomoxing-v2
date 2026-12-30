# -*- coding: utf-8 -*-
"""Windows 实机交互验收：侧栏、底部产出、应用终端、标准输入与生成物。

由“验收侧栏与终端.bat”启动。必须在导入 qt_app 前把数据目录隔离到本次报告目录。
不访问真实 AI API，不读取正式群聊配置，不执行用户项目或 AI 生成代码。
"""
from __future__ import annotations

import json
import os
import platform
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
REPORT_ROOT = Path(os.environ.get("XM_WIN_VALIDATE_OUT", str(APP_DIR.parent / "Windows验收报告")))
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_DIR = REPORT_ROOT / RUN_ID
DATA_DIR = RUN_DIR / "隔离数据"
RUN_DIR.mkdir(parents=True, exist_ok=True)

os.environ["XIAOMOXING_DATA"] = str(DATA_DIR)
os.environ["XIAOMOXING_GROUP_CONFIG"] = str(RUN_DIR / "群聊验收配置.json")
os.environ["XIAOMOXING_BROWSER_DIR"] = str(RUN_DIR / "浏览器隔离配置")
os.environ.setdefault("PYTHONIOENCODING", "utf-8:replace")

sys.path.insert(0, str(APP_DIR))

import app_studio  # noqa: E402
if os.environ.get("XM_VALIDATE_DISABLE_WEBENGINE") == "1":
    # 仅用于无显卡 Linux 上检查验收脚本逻辑；Windows 启动器不会设置此项。
    import browser_panel
    browser_panel.WEBENGINE_AVAILABLE = False
    browser_panel.WEBENGINE_ERROR = "测试主动禁用 WebEngine"
import qt_app  # noqa: E402
from PySide6.QtCore import QPoint, Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QInputDialog, QLineEdit, QMessageBox, QPushButton, QToolButton,
)


class Validation:
    def __init__(self):
        self.checks = []
        self.screenshots = []
        self.message_boxes = []
        self.window = None
        self.app = None
        self.current_app_id = ""
        self.failed = False

    def check(self, name, condition, detail="", required=True):
        row = {"name": name, "ok": bool(condition), "detail": str(detail)[:2000],
               "required": bool(required)}
        self.checks.append(row)
        print(("[通过] " if row["ok"] else "[失败] ") + name +
              ((" · " + row["detail"]) if detail else ""), flush=True)
        if not row["ok"]:
            raise AssertionError(name + (("：" + row["detail"]) if detail else ""))

    def wait(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.015)

    def wait_until(self, predicate, timeout=12, interval=0.04):
        end = time.monotonic() + timeout
        last = None
        while time.monotonic() < end:
            self.app.processEvents()
            try:
                last = predicate()
            except Exception as exc:
                last = exc
            if last:
                return True
            time.sleep(interval)
        return False

    def shot(self, name):
        if self.window is None:
            return
        self.app.processEvents()
        path = RUN_DIR / f"{len(self.screenshots) + 1:02d}_{name}.png"
        ok = self.window.grab().save(str(path))
        if ok:
            self.screenshots.append(path.name)
            print("[截图] " + path.name, flush=True)

    def button(self, root, text):
        for btn in root.findChildren(QPushButton):
            if btn.text().replace(" ", "") == text.replace(" ", "") and btn.isVisible():
                return btn
        raise AssertionError("找不到可见按钮：" + text)

    def tool_button(self, text):
        for btn in self.window.findChildren(QToolButton):
            if text in btn.text() and btn.isVisible():
                return btn
        raise AssertionError("找不到工具栏按钮：" + text)

    def create_project(self, template, title):
        accepted = {"value": False}

        def accept_dialog():
            modal = QApplication.activeModalWidget()
            if isinstance(modal, QInputDialog) and not accepted["value"]:
                edit = modal.findChild(QLineEdit)
                if edit is not None:
                    edit.setText(title)
                accepted["value"] = True
                modal.accept()

        timer = QTimer()
        timer.timeout.connect(accept_dialog)
        timer.start(40)
        try:
            self.button(self.window, {
                "python": "Python", "html": "HTML",
            }[template]).click()
        finally:
            timer.stop()
        self.wait(0.5)
        self.check("新建项目对话框与项目创建", accepted["value"] and self.window.studio_current,
                   title)
        self.current_app_id = self.window.studio_current["id"]

    def install_message_watchdog(self):
        timer = QTimer()

        def watch():
            modal = QApplication.activeModalWidget()
            if isinstance(modal, QMessageBox):
                text = modal.text() + "\n" + modal.informativeText()
                self.message_boxes.append(text[:2000])
                print("[模态提示] " + text[:500], flush=True)
                modal.reject()

        timer.timeout.connect(watch)
        timer.start(250)
        return timer

    def run(self):
        self.app = QApplication.instance() or QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)
        watchdog = self.install_message_watchdog()
        try:
            print("隔离报告目录：" + str(RUN_DIR), flush=True)
            print("Python：" + sys.version, flush=True)
            print("平台：" + platform.platform(), flush=True)
            from browser_panel import WEBENGINE_AVAILABLE
            self.check("Windows 实机平台", os.name == "nt" or os.environ.get("XM_ALLOW_NON_WINDOWS") == "1",
                       platform.platform())
            self.check("便携 Python 随包运行", bool(getattr(sys, "frozen", False)) or
                       (APP_DIR / "python" / "python.exe").is_file() or
                       os.environ.get("XM_ALLOW_SYSTEM_PYTHON") == "1",
                       sys.executable)
            if qt_app.WEBENGINE_AVAILABLE:
                self.check("Qt WebEngine 组件可导入", True, "完整网页交互仍需人工查看截图")
            else:
                self.checks.append({"name": "Qt WebEngine 组件可导入", "ok": False,
                                     "required": False,
                                     "detail": str(getattr(qt_app, "WEBENGINE_ERROR", ""))[:2000]})
                print("[警告] WebEngine 不可用；继续验收侧栏与终端。", flush=True)

            self.window = qt_app.MainWindow(auto_start=False)
            screen = self.app.primaryScreen()
            if screen is not None:
                available = screen.availableGeometry()
                self.window.resize(max(1080, min(1520, available.width() - 60)),
                                   max(720, min(960, available.height() - 100)))
            self.window.show()
            self.wait(1.4)
            self.check("主窗口与开发者页初始化", self.window.stack.count() >= 15 and
                       self.window.dev_tabs.count() >= 3,
                       f"pages={self.window.stack.count()} tabs={self.window.dev_tabs.count()}")
            self.window.switch_page(14)
            self.window.dev_tabs.setCurrentIndex(2)
            self.wait(0.5)
            self.shot("01_应用工坊初始界面")

            # 侧栏：真实点击 « / »，并验证宽度和导航可见性。
            if not self.window._sidebar_collapsed:
                self.window.sidebar_collapse_btn.click()
                self.wait(0.55)
            self.check("侧栏收起为图标栏", self.window._sidebar_collapsed and
                       self.window.sidebar_panel.width() <= 60 and
                       not self.window.sidebar_nav.isVisible() and
                       self.window.sidebar_expand_btn.isVisible(),
                       f"width={self.window.sidebar_panel.width()}")
            self.shot("02_侧栏收起")
            self.window.sidebar_expand_btn.click()
            self.wait(0.55)
            self.check("侧栏展开并恢复导航", not self.window._sidebar_collapsed and
                       self.window.sidebar_nav.isVisible() and
                       self.window.sidebar_panel.width() >= 220,
                       f"width={self.window.sidebar_panel.width()}")
            self.shot("03_侧栏展开")

            # Ctrl+J 隐藏/显示底部产出。
            if self.window.output_panel.isVisible():
                QTest.keyClick(self.window, Qt.Key_J, Qt.ControlModifier)
                self.wait(0.35)
            if self.window.output_panel.isVisible():
                self.button(self.window.output_panel, "隐藏").click()
                self.wait(0.35)
            self.check("Ctrl+J/隐藏按钮可隐藏底部产出", not self.window.output_panel.isVisible())
            QTest.keyClick(self.window, Qt.Key_J, Qt.ControlModifier)
            self.wait(0.45)
            self.check("Ctrl+J 可重新显示底部产出", self.window.output_panel.isVisible())

            # 拖动真实 QSplitter handle 向上，验证可拖高。
            self.window._restore_output_size()
            self.wait(0.35)
            handle = self.window.workspace_splitter.handle(1)
            before = self.window.output_panel.height()
            center = handle.rect().center()
            QTest.mousePress(handle, Qt.LeftButton, Qt.NoModifier, center)
            for offset in (-30, -60, -90, -120):
                QTest.mouseMove(handle, center + QPoint(0, offset))
                self.wait(0.08)
            QTest.mouseRelease(handle, Qt.LeftButton, Qt.NoModifier,
                               center + QPoint(0, -120))
            self.wait(0.5)
            after = self.window.output_panel.height()
            self.check("底部分隔条可向上拖高", after >= before + 35,
                       f"before={before} after={after}")
            self.shot("04_终端拖高")

            self.window.output_expand_btn.click()
            self.wait(0.55)
            self.check("底部产出扩张", self.window._output_expanded and
                       not self.window.center_splitter.isVisible() and
                       self.window.output_expand_btn.text() == "复原")
            self.shot("05_产出扩张")
            self.window.output_expand_btn.click()
            self.wait(0.55)
            self.check("底部产出复原", not self.window._output_expanded and
                       self.window.center_splitter.isVisible() and
                       self.window.output_expand_btn.text() == "扩张")

            # 新建并运行只用于验收的 input() 程序。
            self.create_project("python", "Windows交互验收_可删除")
            app_dir = app_studio.app_dir(self.current_app_id)
            (app_dir / "app.py").write_text(
                "from pathlib import Path\n"
                "print('READY_FOR_INPUT', flush=True)\n"
                "name = input('请输入验收姓名：')\n"
                "print('WINDOWS_STDIN_OK:' + name, flush=True)\n"
                "Path('产物/Windows验收结果.txt').write_text(\n"
                "    '侧栏与终端验收产物：' + name, encoding='utf-8')\n",
                encoding="utf-8")
            self.window._studio_refresh_files()
            self.window.studio_run_btn.click()
            self.check("运行后终端与底部产出自动展开",
                       self.wait_until(lambda: self.window.output_panel.isVisible() and
                                       self.window.studio_stop_btn.isEnabled(), 8))
            self.check("Python 等待标准输入",
                       self.wait_until(lambda: "READY_FOR_INPUT" in
                                       self.window.studio_terminal.toPlainText(), 8))
            self.shot("06_Python等待输入")
            self.window.studio_stdin_edit.setText("Windows用户")
            self.window.studio_stdin_btn.click()
            self.check("标准输入发送并被程序读取",
                       self.wait_until(lambda: "WINDOWS_STDIN_OK:Windows用户" in
                                       self.window.studio_terminal.toPlainText(), 10))
            self.check("Python 正常退出码为 0",
                       self.wait_until(lambda: "退出码 0" in
                                       self.window.studio_terminal_meta.text(), 10),
                       self.window.studio_terminal_meta.text())
            self.check("终端显示成功状态", "Python 执行成功" in self.window.studio_status.text(),
                       self.window.studio_status.text())
            self.shot("07_标准输入与运行成功")

            self.window._studio_refresh_artifacts()
            items = self.window.studio_artifact_list.findItems(
                "Windows验收结果.txt", Qt.MatchContains)
            self.check("生成物列表出现验收文件", bool(items))
            item = items[0]
            artifact_list = self.window.studio_artifact_list
            self.window.studio_left_tabs.setCurrentWidget(artifact_list)
            artifact_list.setCurrentItem(item)
            artifact_list.setFocus()
            artifact_list.scrollToItem(item)
            self.wait(0.35)
            rect = artifact_list.visualItemRect(item)
            if rect.isValid() and artifact_list.viewport().rect().intersects(rect):
                QTest.mouseClick(artifact_list.viewport(), Qt.LeftButton,
                                 Qt.NoModifier, rect.center())
            else:
                # offscreen/高 DPI 下视觉矩形可能尚未生成；仍触发同一个真实
                # itemClicked 信号，不直接调用业务预览槽。
                artifact_list.itemClicked.emit(item)
            self.wait(0.55)
            preview = self.window.studio_preview_stack.currentWidget()
            preview_text = self.window.studio_artifact_text.toPlainText()
            self.check("生成物在中央区域直接预览",
                       preview is self.window.studio_artifact_page and
                       "侧栏与终端验收产物：Windows用户" in preview_text,
                       f"page={type(preview).__name__} text={preview_text[:500]!r}")
            self.shot("08_生成物预览")
            self.button(self.window.studio_artifact_page, "← 返回应用").click()
            self.wait(0.3)
            self.check("从生成物返回运行页",
                       self.window.studio_preview_stack.currentWidget() is
                       self.window.studio_preview_placeholder)

            self.button(self.window, "清空显示").click()
            self.wait(0.25)
            self.check("终端清空按钮", not self.window.studio_terminal.toPlainText().strip())

            # 失败 traceback 也必须可见；使用独立测试文件，不触碰用户项目。
            (app_dir / "app.py").write_text(
                "print('WINDOWS_BEFORE_FAILURE')\n"
                "raise RuntimeError('WINDOWS_TRACEBACK_VISIBLE')\n", encoding="utf-8")
            self.window.studio_run_btn.click()
            self.check("失败 Python 的 traceback 完整显示",
                       self.wait_until(lambda: "WINDOWS_TRACEBACK_VISIBLE" in
                                       self.window.studio_terminal.toPlainText() and
                                       "执行失败" in self.window.studio_status.text(), 12),
                       self.window.studio_status.text())
            self.shot("09_异常与traceback")

            # 布局记忆：关闭后重开，侧栏收起状态和产出可见性应恢复。
            self.window._collapse_sidebar()
            self.window._set_panel_visible("output", True)
            self.wait(0.4)
            self.window.close()
            self.wait(0.7)
            first = self.window
            self.window = qt_app.MainWindow(auto_start=False)
            self.window.show()
            self.wait(1.0)
            self.check("重开后恢复侧栏收起状态", self.window._sidebar_collapsed)
            self.check("重开后恢复底部产出可见性", self.window.output_panel.isVisible())
            self.window.switch_page(14)
            self.window.dev_tabs.setCurrentIndex(2)
            self.wait(0.4)
            self.shot("10_重开后的布局记忆")
            first.deleteLater()

            self.check("没有未处理的模态错误框", not self.message_boxes,
                       json.dumps(self.message_boxes, ensure_ascii=False))
        except Exception as exc:
            self.failed = True
            self.checks.append({"name": "验收中断", "ok": False,
                                "detail": traceback.format_exc()[-6000:]})
            print(traceback.format_exc(), flush=True)
            try:
                self.shot("99_验收失败")
            except Exception:
                pass
        finally:
            watchdog.stop()
            try:
                if self.window is not None:
                    self.window.close()
            except Exception:
                pass
            try:
                for app in app_studio.list_apps():
                    app_studio.stop(app["id"])
            except Exception:
                pass

    def write_report(self):
        passed = sum(1 for row in self.checks if row["ok"])
        required_rows = [row for row in self.checks if row.get("required", True)]
        warnings = [row for row in self.checks if not row["ok"] and not row.get("required", True)]
        result = {
            "时间": datetime.now().isoformat(timespec="seconds"),
            "平台": platform.platform(),
            "Python": sys.version,
            "解释器": sys.executable,
            "Qt": getattr(qt_app, "QT_VERSION", ""),
            "WebEngine可用": bool(qt_app.WEBENGINE_AVAILABLE),
            "通过": passed,
            "总数": len(self.checks),
            "警告数": len(warnings),
            "全部通过": not self.failed and bool(required_rows) and all(x["ok"] for x in required_rows),
            "检查项": self.checks,
            "截图": self.screenshots,
            "模态框": self.message_boxes,
            "说明": "仅覆盖侧栏、底部布局、内置 Python 终端、标准输入、产物和布局记忆；"
                    "不覆盖真实 AI API、用户项目、真实第三方模型或未列出的 Windows 功能。",
        }
        (RUN_DIR / "验收报告.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = [
            "小模型 Windows 实机交互验收",
            "时间：" + result["时间"],
            "平台：" + result["平台"],
            f"结果：{passed}/{len(self.checks)}；核心全部通过={result['全部通过']}；警告={len(warnings)}",
            "WebEngine 可用：" + str(result["WebEngine可用"]),
            "",
        ]
        for row in self.checks:
            lines.append(("[通过] " if row["ok"] else "[失败] ") + row["name"])
            if row["detail"] and not row["ok"]:
                lines.append(row["detail"])
        if self.screenshots:
            lines.extend(["", "截图："] + self.screenshots)
        lines.extend(["", "请把本目录的 验收报告.txt、验收报告.json 和截图一起反馈。",
                      "报告和隔离数据可能含本机路径，公开反馈前请先检查。"])
        (RUN_DIR / "验收报告.txt").write_text("\n".join(lines), encoding="utf-8")
        print("\n报告目录：" + str(RUN_DIR), flush=True)
        print("验收结果：" + str(result["全部通过"]) + f"（{passed}/{len(self.checks)}）", flush=True)
        return 0 if result["全部通过"] else 1


def main():
    validation = Validation()
    validation.run()
    return validation.write_report()


if __name__ == "__main__":
    raise SystemExit(main())
