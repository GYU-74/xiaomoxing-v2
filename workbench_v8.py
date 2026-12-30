# -*- coding: utf-8 -*-
"""小模型 V8：IDE 主窗口 + 独立 Agent + 后台中心的复合工作台框架。

本模块只组合现有能力：app_studio 负责项目/进程，work_assistant 负责受控构建，
MainWindow 提供经典知识/群聊页面与总线。V8 不另造一套 AI 或进程协议。
"""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QPlainTextEdit, QPushButton, QSplitter, QStackedWidget, QTabWidget, QTableWidget,
    QTableWidgetItem, QTextBrowser, QTextEdit, QToolButton, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

import app_studio
import runtime_paths
import work_assistant
try:
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from browser_panel import WEBENGINE_AVAILABLE, WEBENGINE_ERROR
except ImportError:
    QWebEngineView = None
    WEBENGINE_AVAILABLE = False
    WEBENGINE_ERROR = "当前运行时没有 Qt WebEngine"
from group_chat import CancelToken, GroupStore, normalize_member

INK = "#e6edf3"
MUTED = "#93a4b5"
ACCENT = "#5b9dff"
OK = "#4cc38a"
ERR = "#ff7b72"
WARN = "#e3b341"
TASK_STATES = {
    "running": ("执行中", ACCENT),
    "stopping": ("正在停止", WARN),
    "completed": ("已完成", OK),
    "failed": ("失败", ERR),
    "stopped": ("已停止", WARN),
    "interrupted": ("已中断", ERR),
}


def _label(text, muted=True):
    label = QLabel(text)
    if muted:
        label.setStyleSheet(f"color:{MUTED};")
    label.setWordWrap(True)
    return label


def _button(text, primary=False, ghost=True):
    btn = QPushButton(text)
    if primary:
        btn.setObjectName("Primary")
    elif ghost:
        btn.setObjectName("Ghost")
    return btn


def _settings():
    if getattr(__import__("sys"), "frozen", False) or os.environ.get("XIAOMOXING_DATA", "").strip():
        folder = Path(runtime_paths.data_dir()) / "界面设置"
        folder.mkdir(parents=True, exist_ok=True)
        return QSettings(str(folder / "workbench_v8.ini"), QSettings.IniFormat)
    return QSettings("XiaoMoXing", "WorkbenchV8")


class BuildBridge(QObject):
    changed = Signal(str, object)
    progressed = Signal(str)
    stage = Signal(object)
    tool = Signal(object)
    finished = Signal(object)
    failed = Signal(str)


class AgentWindow(QMainWindow):
    """独立顶层 Agent；构建任务属于 Workbench，而非这个窗口。"""

    def __init__(self, workbench):
        super().__init__()
        self.wb = workbench
        self.setWindowTitle("Agent · 小模型应用工坊")
        self.resize(900, 760)
        self.setMinimumSize(620, 480)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self._build_ui()
        self.timer = QTimer(self)
        self.timer.setInterval(600)
        self.timer.timeout.connect(self.refresh_state)
        self.timer.start()
        self.refresh_members()
        self.refresh_state()

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(9)

        top = QHBoxLayout()
        title = QLabel("Agent")
        title.setStyleSheet("font-size:22px;font-weight:700;")
        top.addWidget(title)
        self.project_label = _label("未选择项目", False)
        top.addWidget(self.project_label, 1)
        self.show_ide_btn = _button("显示 IDE")
        self.show_ide_btn.clicked.connect(self.wb.show_ide)
        top.addWidget(self.show_ide_btn)
        self.process_btn = _button("后台进程")
        self.process_btn.clicked.connect(self.wb.show_process_center)
        top.addWidget(self.process_btn)
        outer.addLayout(top)

        row = QHBoxLayout()
        row.addWidget(_label("模型"))
        self.member_combo = QComboBox()
        self.member_combo.setMinimumWidth(280)
        row.addWidget(self.member_combo, 1)
        self.new_task_btn = _button("新建任务")
        self.new_task_btn.clicked.connect(self.new_task)
        row.addWidget(self.new_task_btn)
        outer.addLayout(row)

        body = QSplitter(Qt.Horizontal)
        body.setChildrenCollapsible(False)
        history_panel = QWidget()
        history_box = QVBoxLayout(history_panel)
        history_box.setContentsMargins(0, 0, 6, 0)
        history_box.addWidget(_label("历史任务 · 按当前项目保存"))
        self.task_history = QListWidget()
        self.task_history.setMinimumWidth(190)
        self.task_history.currentItemChanged.connect(self._history_changed)
        history_box.addWidget(self.task_history, 1)
        body.addWidget(history_panel)

        detail_panel = QWidget()
        detail_box = QVBoxLayout(detail_panel)
        detail_box.setContentsMargins(6, 0, 0, 0)
        self.task_meta = _label("新任务")
        detail_box.addWidget(self.task_meta)
        self.history = QTextBrowser()
        self.history.setOpenExternalLinks(False)
        self.history.setPlaceholderText(
            "告诉 Agent 要创建或修改什么。\n\n"
            "例如：做一个带增删和统计的待办清单，数据保存在当前项目。\n"
            "Agent 可写当前项目、运行 Python/HTML，并把真实错误用于修复。")
        detail_box.addWidget(self.history, 2)
        detail_box.addWidget(_label("事件时间线 · 仅保留阶段与工具摘要"))
        self.task_list = QListWidget()
        self.task_list.setToolTip("所选任务的模型、工具与运行检查事件")
        detail_box.addWidget(self.task_list, 1)
        body.addWidget(detail_panel)
        body.setSizes([230, 650])
        outer.addWidget(body, 1)

        self.progress = QLabel("就绪。仅在点击“构建并运行”后授权当前项目写入/运行。")
        self.progress.setStyleSheet(f"color:{MUTED};")
        self.progress.setWordWrap(True)
        outer.addWidget(self.progress)

        self.input = QTextEdit()
        self.input.setPlaceholderText("描述需求或后续修改；Ctrl+Enter 发送。")
        self.input.setMaximumHeight(120)
        outer.addWidget(self.input)
        actions = QHBoxLayout()
        self.access_label = _label("权限：仅当前项目 · 写文件 / 运行 / 停止")
        actions.addWidget(self.access_label, 1)
        self.stop_btn = _button("停止 AI")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.wb.stop_build)
        actions.addWidget(self.stop_btn)
        self.send_btn = _button("构建并运行", primary=True, ghost=False)
        self.send_btn.clicked.connect(self.send)
        actions.addWidget(self.send_btn)
        outer.addLayout(actions)

        send_action = QAction("发送构建需求", self)
        send_action.setShortcut("Ctrl+Return")
        send_action.triggered.connect(self.send)
        self.addAction(send_action)

    def refresh_members(self):
        current = self.member_combo.currentData()
        self.member_combo.clear()
        try:
            for raw in GroupStore().data.get("members", []):
                if not raw.get("enabled", True) or raw.get("kind") != "external":
                    continue
                member = normalize_member(raw)
                self.member_combo.addItem(f"{member['name']} / {member['model']}", member["id"])
        except Exception:
            pass
        if self.member_combo.count() == 0:
            self.member_combo.addItem("未配置外部 AI 成员 — 请先在经典工作台配置", "")
        index = self.member_combo.findData(current)
        if index >= 0:
            self.member_combo.setCurrentIndex(index)

    def current_member(self):
        member_id = self.member_combo.currentData()
        if not member_id:
            return None
        try:
            raw = next(m for m in GroupStore().data.get("members", [])
                       if m.get("id") == member_id and m.get("enabled", True))
            return normalize_member(raw)
        except Exception:
            return None

    def send(self):
        text = self.input.toPlainText().strip()
        if not text:
            return
        if self.wb.build_running:
            QMessageBox.information(self, "Agent 正在工作", "请等待本轮结束，或先停止 AI。")
            return
        if not self.current_member():
            QMessageBox.warning(
                self, "需要外部 AI 成员",
                "请先在经典工作台的群聊/成员设置中配置 OpenAI 兼容外部成员。\n"
                "本地分子链没有自主写程序和运行工具的能力。")
            return
        self.input.clear()
        self.wb.start_build(text, self.current_member(), source="agent")

    def new_task(self):
        if self.wb.build_running:
            QMessageBox.information(self, "Agent 正在工作", "请先停止当前任务。")
            return
        self.wb.view_task = None
        self.wb.agent_transcript = []
        self.wb.build_events = []
        self.wb.build_progress = ""
        self.wb.last_build_error = ""
        self.wb.build_tool_count = 0
        self.wb.build_started = None
        self.render_task(None)
        self.refresh_task_history()
        self.refresh_state()
        self.input.setFocus()

    def _history_changed(self, item, _previous):
        if item is not None:
            self.wb.view_agent_task(str(item.data(Qt.UserRole) or ""))

    def refresh_task_history(self):
        selected = self.wb.view_task or self.wb.running_task
        selected_id = str((selected or {}).get("id") or "")
        signature = (selected_id, tuple(
            (str(task.get("id") or ""), str(task.get("status") or ""),
             int(task.get("round") or 0), int(task.get("tool_count") or 0))
            for task in self.wb.agent_tasks))
        if getattr(self, "_history_signature", None) == signature:
            return
        self._history_signature = signature
        self.task_history.blockSignals(True)
        self.task_history.clear()
        selected_item = None
        for task in reversed(self.wb.agent_tasks):
            state = TASK_STATES.get(str(task.get("status") or ""), ("未知状态", MUTED))[0]
            created = float(task.get("created_at") or time.time())
            stamp = time.strftime("%m-%d %H:%M", time.localtime(created))
            item = QListWidgetItem(f"{state} · {task.get('title') or 'Agent 任务'}\n{stamp}")
            item.setData(Qt.UserRole, str(task.get("id") or ""))
            item.setToolTip(str(task.get("instruction") or "")[:1000])
            self.task_history.addItem(item)
            if item.data(Qt.UserRole) == selected_id:
                selected_item = item
        self.task_history.setCurrentItem(selected_item)
        self.task_history.blockSignals(False)

    def append_message(self, role, text):
        color = ACCENT if role == "你" else OK if role == "Agent" else WARN
        safe = (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace("\n", "<br>"))
        self.history.append(
            f'<div style="margin:10px 0"><b style="color:{color}">{role}</b>'
            f'<div style="margin-top:4px;line-height:1.45">{safe}</div></div>')

    def render_task(self, task):
        self.history.clear()
        if not task:
            self.task_meta.setText("新任务 · 历史记录仍保留在左侧")
            self._shown_event_lines = []
            self.task_list.clear()
            return
        if task.get("instruction"):
            self.append_message("你", task["instruction"])
        if task.get("response"):
            self.append_message("Agent", task["response"])
        if task.get("error"):
            self.append_message("错误", task["error"])
        elif task.get("status") in ("stopped", "interrupted"):
            self.append_message("状态", task.get("stage") or TASK_STATES[task["status"]][0])
        lines = [self.wb.task_event_text(event) for event in task.get("events", [])]
        self.task_list.clear()
        self.task_list.addItems(lines)
        self._shown_event_lines = lines
        if lines:
            self.task_list.scrollToBottom()

    def refresh_state(self):
        app = self.wb.current_app
        self.project_label.setText((app or {}).get("title", "尚未选择项目"))
        running = self.wb.build_running
        task = self.wb.selected_agent_task()
        self.send_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running and (task or {}).get("status") != "stopping")
        self.new_task_btn.setEnabled(not running)
        self.task_history.setEnabled(not running)
        if task:
            status = str(task.get("status") or "running")
            state, color = TASK_STATES.get(status, ("未知状态", MUTED))
            stage = str(task.get("stage") or "等待任务状态")
            duration = self.wb.task_duration(task)
            self.progress.setText(f"{state} · {stage} · {duration:.1f} 秒")
            self.progress.setStyleSheet(f"color:{color};font-weight:600;")
            created = float(task.get("created_at") or time.time())
            details = [
                str(task.get("title") or "Agent 任务"),
                f"模型：{task.get('member') or '未记录'}",
                f"开始：{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(created))}",
                f"模型轮次：{int(task.get('round') or 0)}",
                f"工具事件：{int(task.get('tool_count') or 0)}",
                f"耗时：{duration:.1f} 秒",
            ]
            if task.get("run_kind") or task.get("run_url"):
                details.append(f"运行：{task.get('run_kind') or '已记录'} {task.get('run_url') or ''}")
            self.task_meta.setText(" · ".join(details))
            lines = [self.wb.task_event_text(event) for event in task.get("events", [])]
            if getattr(self, "_shown_event_lines", None) != lines:
                self.task_list.clear()
                self.task_list.addItems(lines)
                self._shown_event_lines = lines
                if lines:
                    self.task_list.scrollToBottom()
        else:
            self.progress.setText("新任务就绪。后续修改会携带本项目最近构建对话和当前源码。")
            self.progress.setStyleSheet(f"color:{MUTED};")
            self.task_meta.setText("新任务 · 历史记录仍保留在左侧")
        if self.wb.task_persistence_error:
            self.progress.setText(self.progress.text() + " · " + self.wb.task_persistence_error)
            self.progress.setStyleSheet(f"color:{ERR};font-weight:600;")

    def closeEvent(self, event):
        # 关闭 Agent 只隐藏；任务属于 Workbench，不中断，也不导致应用退出。
        event.ignore()
        self.hide()


class ProcessCenter(QMainWindow):
    """后台服务与应用进程中心；只读快照，不消费应用日志。"""

    def __init__(self, workbench):
        super().__init__()
        self.wb = workbench
        self.setWindowTitle("后台中心 · 服务与进程")
        self.resize(900, 560)
        self.setMinimumSize(680, 400)
        root = QWidget()
        self.setCentralWidget(root)
        box = QVBoxLayout(root)
        box.setContentsMargins(14, 12, 14, 12)
        top = QHBoxLayout()
        top.addWidget(QLabel("后台中心"))
        top.addStretch(1)
        self.bus_label = _label("总线：未初始化")
        top.addWidget(self.bus_label)
        start_bus = _button("启动 / 连接总线")
        start_bus.clicked.connect(self.wb.start_classic_bus)
        top.addWidget(start_bus)
        bus_log = _button("总线日志")
        bus_log.clicked.connect(self.wb.open_bus_log)
        top.addWidget(bus_log)
        refresh = _button("刷新")
        refresh.clicked.connect(self.refresh)
        top.addWidget(refresh)
        open_log = _button("打开项目日志")
        open_log.clicked.connect(self.open_current_log)
        top.addWidget(open_log)
        stop = _button("停止选中应用")
        stop.clicked.connect(self.stop_selected)
        top.addWidget(stop)
        box.addLayout(top)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["项目", "类型", "状态", "PID", "端口/地址", "运行秒数", "app_id"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setColumnHidden(6, True)
        box.addWidget(self.table, 1)
        self.note = _label(
            "这里显示应用工坊进程和本机总线。插件宿主、扩展市场、远程 SSH、Git 服务尚未接入。"
            "停止应用不会删除项目；AI 构建任务请在 Agent 中停止。")
        box.addWidget(self.note)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def refresh(self):
        try:
            rows = app_studio.process_rows()
        except Exception as exc:
            self.note.setText("读取进程失败：" + str(exc))
            return
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            values = [row["title"], row["kind"], "运行中" if row["running"] else "已退出",
                      str(row.get("pid") or ""), row.get("url") or str(row.get("port") or ""),
                      f"{row.get('elapsed', 0):.0f}", row["app_id"]]
            for c, value in enumerate(values):
                item = QTableWidgetItem(value)
                if c == 2:
                    item.setForeground(Qt.green if row["running"] else Qt.gray)
                self.table.setItem(r, c, item)
        self.table.resizeColumnsToContents()
        classic = self.wb.classic
        bus_running = bool(getattr(classic, "_bus_process", None)
                           and classic._bus_process.poll() is None)
        bus_mode = getattr(classic, "_bus_mode", "")
        if bus_running:
            self.bus_label.setText("总线：内置进程运行中")
        elif bus_mode == "external":
            self.bus_label.setText("总线：已连接外部本机服务")
        elif classic is not None:
            self.bus_label.setText("总线：已初始化，当前未运行")
        else:
            self.bus_label.setText("总线：未初始化")

    def selected_app(self):
        row = self.table.currentRow()
        if row < 0:
            return ""
        item = self.table.item(row, 6)
        return item.text() if item else ""

    def stop_selected(self):
        app_id = self.selected_app()
        if not app_id:
            QMessageBox.information(self, "选择进程", "请先选择一行应用进程。")
            return
        if QMessageBox.question(self, "停止应用", "确定停止选中项目的运行进程？项目文件不会删除。") != QMessageBox.Yes:
            return
        try:
            app_studio.stop(app_id)
        except Exception as exc:
            QMessageBox.warning(self, "停止失败", str(exc))
        self.refresh()
        self.wb.refresh_all()

    def open_current_log(self):
        app = self.wb.current_app
        if not app:
            return
        path = Path(app["dir"]) / "console.log"
        if path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def closeEvent(self, event):
        event.ignore()
        self.hide()


class Workbench(QMainWindow):
    """IDE 主窗口；Agent/后台中心为独立顶层窗口。"""

    def __init__(self, classic=None, auto_start=True):
        super().__init__()
        self.classic = classic
        self.setWindowTitle("小模型 · 复合应用工作台 V8.2")
        self.resize(1480, 940)
        self.setMinimumSize(1040, 680)
        self.settings = _settings()
        self.current_app = None
        self.open_editors = {}
        self.build_running = False
        self.build_cancel = None
        self.build_generation = 0
        self.build_progress = ""
        self.last_build_error = ""
        self.build_events = []
        self.build_started = None
        self.build_tool_count = 0
        self.build_history = {}
        self.agent_tasks = []
        self.running_task = None
        self.view_task = None
        self.task_persistence_error = ""
        self.agent_transcript = []
        self.last_run = None
        self.last_url = ""
        self.loaded_url = ""
        self.last_kind = "none"
        self.stdin_app_id = ""
        self.bridge = BuildBridge()
        self.bridge.changed.connect(self._on_build_tool)
        self.bridge.finished.connect(self._on_build_done)
        self.bridge.failed.connect(self._on_build_failed)
        self.bridge.progressed.connect(self._on_progress)
        self.bridge.stage.connect(self._on_build_stage)
        self.bridge.tool.connect(self._on_tool_event)
        from qt_app import Job
        from PySide6.QtCore import QThreadPool
        self.pool = QThreadPool.globalInstance()
        self._jobs = set()
        self._build_ui()
        self.agent = AgentWindow(self)
        self.process_center = ProcessCenter(self)
        self.timer = QTimer(self)
        self.timer.setInterval(450)
        self.timer.timeout.connect(self.poll)
        self.timer.start()
        self.refresh_projects()
        self.restore_layout()
        if auto_start:
            QTimer.singleShot(250, self.show_agent_if_requested)

    # ---------------- 框架 UI ----------------
    def _build_ui(self):
        self._build_menus()
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.workspace = QSplitter(Qt.Horizontal)
        self.workspace.setChildrenCollapsible(False)
        outer.addWidget(self.workspace, 1)

        self.activity = self._build_activity()
        self.workspace.addWidget(self.activity)
        self.side_panel = self._build_side_panel()
        self.workspace.addWidget(self.side_panel)

        center = QWidget()
        center_box = QVBoxLayout(center)
        center_box.setContentsMargins(0, 0, 0, 0)
        center_box.setSpacing(0)
        center_box.addWidget(self._build_command_bar())
        self.center_splitter = QSplitter(Qt.Vertical)
        self.center_splitter.setChildrenCollapsible(False)
        self.editor_tabs = QTabWidget()
        self.editor_tabs.setTabsClosable(True)
        self.editor_tabs.tabCloseRequested.connect(self.close_editor)
        self.editor_tabs.currentChanged.connect(self.editor_changed)
        self.welcome = self._build_welcome()
        self.preview_stack = QStackedWidget()
        self.preview_stack.addWidget(self.welcome)
        self.editor_host = QWidget()
        editor_layout = QVBoxLayout(self.editor_host)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_layout.addWidget(self.editor_tabs)
        self.preview_stack.addWidget(self.editor_host)
        self.artifact_browser = QTextBrowser()
        self.artifact_browser.setOpenExternalLinks(False)
        self.preview_stack.addWidget(self.artifact_browser)
        self.web_view = (QWebEngineView() if QWebEngineView is not None and
                         os.environ.get("XM_VALIDATE_DISABLE_WEBENGINE") != "1" else None)
        if self.web_view is not None:
            self.preview_stack.addWidget(self.web_view)
        self.center_splitter.addWidget(self.preview_stack)
        self.bottom_panel = self._build_terminal()
        self.center_splitter.addWidget(self.bottom_panel)
        self.center_splitter.setSizes([620, 230])
        center_box.addWidget(self.center_splitter, 1)
        self.workspace.addWidget(center)
        self.workspace.setSizes([54, 250, 1160])
        self._build_statusbar(outer)

    def _build_menus(self):
        menu = self.menuBar()
        file_menu = menu.addMenu("文件(&F)")
        self._action(file_menu, "新建 Python 项目", self.new_python)
        self._action(file_menu, "新建 HTML 项目", self.new_html)
        self._action(file_menu, "新建 Python Web 项目", self.new_python_web)
        self._action(file_menu, "新建桌面程序", self.new_desktop)
        self._action(file_menu, "导入本地文件夹为项目副本…", self.import_folder)
        self.recent_menu = file_menu.addMenu("打开最近项目")
        self.recent_menu.aboutToShow.connect(self.populate_recent_menu)
        file_menu.addSeparator()
        self._action(file_menu, "新建文件", self.new_file)
        self._action(file_menu, "保存当前文件", self.save_current, "Ctrl+S")
        self._action(file_menu, "打开项目目录", self.open_project_dir)
        file_menu.addSeparator()
        self._action(file_menu, "退出工作台", self.close)

        view_menu = menu.addMenu("查看(&V)")
        self._action(view_menu, "命令面板", self.show_command_palette, "Ctrl+Shift+P")
        self._action(view_menu, "项目内搜索", self.show_search, "Ctrl+Shift+F")
        self._action(view_menu, "侧栏开关", self.toggle_sidebar, "Ctrl+B")
        self._action(view_menu, "底部终端开关", self.toggle_bottom, "Ctrl+J")
        self._action(view_menu, "独立 Agent 窗口", self.show_agent, "Ctrl+Alt+A")
        self._action(view_menu, "后台进程中心", self.show_process_center, "Ctrl+Shift+Esc")
        self._action(view_menu, "恢复默认布局", self.reset_layout)

        run_menu = menu.addMenu("运行(&R)")
        self._action(run_menu, "运行项目", self.run_project, "F5")
        self._action(run_menu, "停止应用", self.stop_project, "Shift+F5")
        self._action(run_menu, "刷新预览", self.reload_preview, "Ctrl+R")

        tools_menu = menu.addMenu("工具(&T)")
        self._action(tools_menu, "经典知识 / 群聊工作台", self.show_classic)
        self._action(tools_menu, "Windows 交互验收说明", self.show_validation_help)
        help_menu = menu.addMenu("帮助(&H)")
        self._action(help_menu, "框架范围与安全边界", self.show_about)

    def _action(self, menu, text, slot, shortcut=""):
        action = QAction(text, self)
        if shortcut:
            action.setShortcut(shortcut)
        action.triggered.connect(slot)
        menu.addAction(action)
        self.addAction(action)
        return action

    def _build_activity(self):
        bar = QFrame()
        bar.setFixedWidth(54)
        box = QVBoxLayout(bar)
        box.setContentsMargins(5, 12, 5, 12)
        box.setSpacing(8)
        self.activity_buttons = {}
        for key, text, tip in (
                ("files", "▤", "项目与文件"), ("search", "⌕", "项目内搜索 Ctrl+Shift+F"),
                ("git", "⑂", "Git / 提交图（待接入）"), ("run", "▷", "运行与进程"),
                ("plugins", "▦", "插件（待接入）"), ("agent", "✦", "独立 Agent")):
            btn = QToolButton()
            btn.setText(text)
            btn.setToolTip(tip)
            btn.setCheckable(key in ("files", "git", "plugins"))
            btn.clicked.connect(lambda _=False, k=key: self.activate_activity(k))
            self.activity_buttons[key] = btn
            box.addWidget(btn)
        box.addStretch(1)
        classic = QToolButton()
        classic.setText("M")
        classic.setToolTip("经典知识 / 群聊工作台")
        classic.clicked.connect(self.show_classic)
        box.addWidget(classic)
        return bar

    def _build_side_panel(self):
        self.side_tabs = QTabWidget()
        self.file_tree = QTreeWidget()
        self.file_tree.setHeaderLabels(["项目文件", "大小"])
        self.file_tree.setRootIsDecorated(True)
        self.file_tree.itemDoubleClicked.connect(self.file_double_clicked)
        self.side_tabs.addTab(self.file_tree, "资源管理器")

        self.artifact_list = QListWidget()
        self.artifact_list.itemClicked.connect(self.artifact_clicked)
        self.side_tabs.addTab(self.artifact_list, "生成物")

        self.search_panel = QWidget()
        search_box = QVBoxLayout(self.search_panel)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("在当前项目文本文件中搜索")
        self.search_edit.returnPressed.connect(self.search_project)
        search_box.addWidget(self.search_edit)
        search_btn = _button("搜索")
        search_btn.clicked.connect(self.search_project)
        search_box.addWidget(search_btn)
        self.search_results = QTreeWidget()
        self.search_results.setHeaderLabels(["文件 : 行号", "匹配内容"])
        self.search_results.setRootIsDecorated(False)
        self.search_results.itemActivated.connect(self.open_search_result)
        self.search_results.itemDoubleClicked.connect(self.open_search_result)
        search_box.addWidget(self.search_results, 1)
        self.search_summary = _label("最多显示 200 条结果")
        search_box.addWidget(self.search_summary)
        self.side_tabs.addTab(self.search_panel, "搜索")

        self.git_panel = self._placeholder(
            "Git / 提交图", "当前版本未接入 Git 仓库、提交图、worktree 或并行代理。\n"
            "后续可在不改变主窗口结构的情况下接入仓库服务。")
        self.side_tabs.addTab(self.git_panel, "Git")

        self.plugin_panel = self._placeholder(
            "插件与远程", "插件市场、扩展宿主和远程 SSH 尚未接入。\n"
            "命令面板已可用：Ctrl+Shift+P。当前支持本地项目、受控 Agent、终端和后台进程。")
        self.side_tabs.addTab(self.plugin_panel, "扩展")
        self.side_tabs.setMinimumWidth(210)
        return self.side_tabs

    def _placeholder(self, title, detail):
        widget = QWidget()
        box = QVBoxLayout(widget)
        label = QLabel(title)
        label.setStyleSheet("font-size:18px;font-weight:700;")
        box.addWidget(label)
        box.addWidget(_label(detail))
        box.addStretch(1)
        return widget

    def _build_command_bar(self):
        bar = QFrame()
        bar.setFixedHeight(48)
        row = QHBoxLayout(bar)
        row.setContentsMargins(10, 5, 10, 5)
        self.project_combo = QComboBox()
        self.project_combo.setMinimumWidth(220)
        self.project_combo.currentIndexChanged.connect(self.select_project_index)
        row.addWidget(self.project_combo)
        for text, slot in (("新建 Python", self.new_python), ("新建 HTML", self.new_html),
                           ("导入文件夹", self.import_folder), ("打开目录", self.open_project_dir)):
            btn = _button(text)
            btn.clicked.connect(slot)
            row.addWidget(btn)
        row.addStretch(1)
        self.agent_btn = _button("✦ Agent 窗口")
        self.agent_btn.clicked.connect(self.show_agent)
        row.addWidget(self.agent_btn)
        self.process_btn = _button("后台中心")
        self.process_btn.clicked.connect(self.show_process_center)
        row.addWidget(self.process_btn)
        self.run_btn = _button("▶ 运行", primary=True, ghost=False)
        self.run_btn.clicked.connect(self.run_project)
        row.addWidget(self.run_btn)
        self.stop_btn = _button("■ 停止")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_project)
        row.addWidget(self.stop_btn)
        return bar

    def _build_welcome(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(42, 34, 42, 34)
        title = QLabel("小模型工作台")
        title.setStyleSheet("font-size:30px;font-weight:800;")
        box.addWidget(title)
        box.addWidget(_label("IDE + Agent + 后台服务的复合工作区", False))
        box.addSpacing(18)
        grid = QHBoxLayout()
        for title_text, detail, slot in (
                ("新建 Python", "控制台、input()、异常 traceback、生成物", self.new_python),
                ("新建 HTML", "零 Node 依赖，本地页面在内置/系统浏览器显示", self.new_html),
                ("导入本地文件夹", "复制允许的文本源码为受控项目，不修改原目录", self.import_folder),
                ("打开 Agent", "用自然语言创建、修改、运行和修复项目", self.show_agent)):
            card = QFrame()
            card.setObjectName("Card")
            card.setMinimumHeight(130)
            card_box = QVBoxLayout(card)
            card_box.addWidget(_label(title_text, False))
            card_box.addWidget(_label(detail))
            btn = _button("开始")
            btn.clicked.connect(slot)
            card_box.addWidget(btn)
            grid.addWidget(card)
        box.addLayout(grid)
        box.addSpacing(14)
        box.addWidget(_label("最近项目（双击打开）", False))
        self.recent_list = QListWidget()
        self.recent_list.setMaximumHeight(130)
        self.recent_list.itemActivated.connect(self.open_recent_item)
        self.recent_list.itemDoubleClicked.connect(self.open_recent_item)
        box.addWidget(self.recent_list)
        box.addSpacing(10)
        box.addWidget(_label(
            "框架已包含：项目树、多标签源码编辑、保存、运行/停止、终端标准输入、"
            "项目搜索、命令面板、独立 Agent、后台进程中心和布局记忆。\n"
            "未接入：完整调试器、Git 提交图、插件生态、远程 SSH。"))
        box.addStretch(1)
        return page

    def _build_terminal(self):
        frame = QFrame()
        box = QVBoxLayout(frame)
        box.setContentsMargins(8, 5, 8, 6)
        box.setSpacing(4)
        row = QHBoxLayout()
        row.addWidget(_label("终端 / 执行输出", False))
        self.run_meta = _label("未运行")
        row.addWidget(self.run_meta)
        row.addStretch(1)
        for text, slot in (("清空", self.clear_terminal), ("浏览器打开", self.open_external),
                           ("产物目录", self.open_artifacts_dir)):
            btn = _button(text)
            btn.clicked.connect(slot)
            row.addWidget(btn)
        box.addLayout(row)
        self.terminal = QPlainTextEdit()
        self.terminal.setReadOnly(True)
        self.terminal.setMaximumBlockCount(6000)
        self.terminal.setMinimumHeight(100)
        box.addWidget(self.terminal, 1)
        stdin_row = QHBoxLayout()
        self.stdin_edit = QLineEdit()
        self.stdin_edit.setPlaceholderText("向等待 input() 的控制台 Python 发送一行")
        self.stdin_edit.returnPressed.connect(self.send_stdin)
        stdin_row.addWidget(self.stdin_edit, 1)
        send = _button("发送输入")
        send.clicked.connect(self.send_stdin)
        stdin_row.addWidget(send)
        box.addLayout(stdin_row)
        return frame

    def _build_statusbar(self, outer):
        bar = QFrame()
        bar.setFixedHeight(26)
        row = QHBoxLayout(bar)
        row.setContentsMargins(10, 0, 10, 0)
        self.status_label = _label("就绪")
        row.addWidget(self.status_label)
        row.addStretch(1)
        self.process_status = _label("应用进程：0")
        row.addWidget(self.process_status)
        row.addSpacing(18)
        row.addWidget(_label("本地回环 · 手动授权运行 · 非安全沙箱"))
        outer.addWidget(bar)

    # ---------------- 项目/文件 ----------------
    def refresh_projects(self, select_id=""):
        current = select_id or (self.current_app or {}).get("id", "")
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        apps = app_studio.list_apps()
        for app in apps:
            self.project_combo.addItem(app["title"], app["id"])
        index = self.project_combo.findData(current)
        if index < 0 and apps:
            index = 0
        self.project_combo.setCurrentIndex(index)
        self.project_combo.blockSignals(False)
        if index >= 0:
            self.select_project_index(index)
        else:
            self.current_app = None
            self.file_tree.clear()
            self.artifact_list.clear()
            self.set_status("尚未选择项目；可新建 Python/HTML 或让 Agent 创建。")

    def select_project_index(self, index):
        app_id = self.project_combo.itemData(index) if index >= 0 else ""
        if not app_id:
            return
        if self.build_running and app_id != (self.current_app or {}).get("id"):
            QMessageBox.information(self, "Agent 正在构建", "本轮构建结束前不能切换项目，避免写错目录。")
            self.refresh_projects((self.current_app or {}).get("id"))
            return
        if not self.save_all_before_switch():
            self.refresh_projects((self.current_app or {}).get("id"))
            return
        try:
            self.current_app = app_studio.load_app(app_id)
        except Exception as exc:
            QMessageBox.warning(self, "读取项目失败", str(exc))
            return
        self.last_url = ""
        self.loaded_url = ""
        self.last_kind = "none"
        self.terminal.clear()
        log = Path(self.current_app["dir"]) / "console.log"
        if log.is_file():
            try:
                self.terminal.setPlainText(log.read_text(encoding="utf-8", errors="replace")[-30000:])
            except OSError:
                pass
        self.refresh_files()
        self.load_agent_tasks()
        self.remember_project(self.current_app)
        if hasattr(self, "agent"):
            self.agent.refresh_state()
        self.set_status(f"{self.current_app['title']} · {self.current_app['dir']}")

    def refresh_files(self):
        if not self.current_app:
            return
        selected = self.selected_file()
        self.file_tree.clear()
        root = QTreeWidgetItem(self.file_tree, [self.current_app["title"], ""])
        root.setData(0, Qt.UserRole, "")
        try:
            rows = app_studio.list_files(self.current_app["id"])["files"]
        except Exception as exc:
            self.set_status("文件列表失败：" + str(exc))
            return
        folders = {"": root}
        for row in rows:
            parts = row["path"].split("/")
            parent = root
            prefix = ""
            for part in parts[:-1]:
                prefix = f"{prefix}/{part}" if prefix else part
                if prefix not in folders:
                    folder = QTreeWidgetItem(parent, [part, ""])
                    folder.setData(0, Qt.UserRole, "")
                    folders[prefix] = folder
                parent = folders[prefix]
            item = QTreeWidgetItem(parent, [parts[-1], self.format_size(row["size"])])
            item.setData(0, Qt.UserRole, row["path"])
            item.setToolTip(0, row["path"])
            if row["path"] == selected:
                self.file_tree.setCurrentItem(item)
        root.setExpanded(True)
        for item in folders.values():
            item.setExpanded(True)
        self.refresh_artifacts()

    def refresh_artifacts(self):
        if not self.current_app:
            return
        self.artifact_list.clear()
        root = Path(self.current_app["dir"]) / "产物"
        if root.is_dir():
            for path in sorted(root.rglob("*"), key=lambda p: p.stat().st_mtime if p.is_file() else 0,
                               reverse=True)[:100]:
                if not path.is_file():
                    continue
                rel = path.relative_to(Path(self.current_app["dir"])).as_posix()
                item = QListWidgetItem(path.name)
                item.setData(Qt.UserRole, rel)
                item.setToolTip(rel)
                self.artifact_list.addItem(item)

    @staticmethod
    def format_size(size):
        value = float(size or 0)
        for unit in ("B", "KB", "MB"):
            if value < 1024 or unit == "MB":
                return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
            value /= 1024
        return f"{value:.1f} MB"

    def selected_file(self):
        item = self.file_tree.currentItem()
        return item.data(0, Qt.UserRole) if item else ""

    def file_double_clicked(self, item, _column):
        rel = item.data(0, Qt.UserRole)
        if rel:
            self.open_file(rel)

    def open_file(self, rel):
        if not self.current_app:
            return
        key = self.current_app["id"] + "/" + rel
        if key in self.open_editors:
            editor = self.open_editors[key]
            self.editor_tabs.setCurrentWidget(editor)
            return
        try:
            text = app_studio.read_file(self.current_app["id"], rel)
        except Exception as exc:
            QMessageBox.warning(self, "无法读取文件", str(exc))
            return
        editor = QPlainTextEdit()
        editor.setPlainText(text)
        editor.setStyleSheet("font-family: Consolas, 'Microsoft YaHei UI'; font-size: 13px;")
        editor.document().setModified(False)
        editor.textChanged.connect(lambda: self.editor_changed(self.editor_tabs.currentIndex()))
        editor.setProperty("relative", rel)
        editor.setProperty("app_id", self.current_app["id"])
        index = self.editor_tabs.addTab(editor, Path(rel).name)
        self.open_editors[key] = editor
        self.editor_tabs.setCurrentIndex(index)
        self.preview_stack.setCurrentWidget(self.editor_host)

    def editor_changed(self, _index):
        editor = self.editor_tabs.currentWidget()
        if isinstance(editor, QPlainTextEdit):
            rel = editor.property("relative")
            self.set_status(("● 未保存 · " if editor.document().isModified() else "已打开 · ") + str(rel))

    def close_editor(self, index):
        editor = self.editor_tabs.widget(index)
        if isinstance(editor, QPlainTextEdit) and editor.document().isModified():
            answer = QMessageBox.question(
                self, "保存修改", f"保存 {editor.property('relative')} 后关闭？",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if answer == QMessageBox.Cancel:
                return
            if answer == QMessageBox.Save and not self.save_editor(editor):
                return
        for key, value in list(self.open_editors.items()):
            if value is editor:
                self.open_editors.pop(key, None)
        self.editor_tabs.removeTab(index)
        if not self.editor_tabs.count():
            self.preview_stack.setCurrentWidget(self.welcome)

    def save_editor(self, editor):
        if not self.current_app or not isinstance(editor, QPlainTextEdit):
            return True
        if editor.property("app_id") != self.current_app["id"]:
            QMessageBox.warning(self, "项目已切换", "请切回原项目后保存该文件。")
            return False
        rel = editor.property("relative")
        try:
            app_studio.write_file(self.current_app["id"], rel, editor.toPlainText())
            editor.document().setModified(False)
            self.set_status("已保存 " + rel)
            return True
        except Exception as exc:
            QMessageBox.warning(self, "保存失败", str(exc))
            return False

    def save_current(self):
        editor = self.editor_tabs.currentWidget()
        if isinstance(editor, QPlainTextEdit):
            self.save_editor(editor)

    def save_all_before_switch(self):
        # 切换项目前保留未保存编辑；询问一次，避免静默丢失。
        dirty = [e for e in self.open_editors.values()
                 if isinstance(e, QPlainTextEdit) and e.document().isModified()]
        if not dirty:
            return True
        answer = QMessageBox.question(
            self, "未保存的修改", "当前项目有未保存文件。切换前全部保存？",
            QMessageBox.SaveAll | QMessageBox.Discard | QMessageBox.Cancel)
        if answer == QMessageBox.Cancel:
            return False
        if answer == QMessageBox.Discard:
            for editor in dirty:
                editor.document().setModified(False)
            return True
        return all(self.save_editor(editor) for editor in dirty)

    def new_file(self):
        if not self.current_app:
            self.new_python()
            return
        rel, ok = QInputDialog.getText(self, "新建文件", "项目内相对路径，例如 static/style.css：")
        if not ok or not rel.strip():
            return
        try:
            app_studio.write_file(self.current_app["id"], rel.strip(), "")
            self.refresh_files()
            self.open_file(app_studio.safe_rel(rel.strip()))
        except Exception as exc:
            QMessageBox.warning(self, "无法新建文件", str(exc))

    def create_project(self, template):
        title, ok = QInputDialog.getText(self, "新建项目", "项目名称：", text="我的小工具")
        if not ok or not title.strip():
            return None
        try:
            app = app_studio.create_app(title.strip(), template)
        except Exception as exc:
            QMessageBox.warning(self, "创建失败", str(exc))
            return None
        self.refresh_projects(app["id"])
        entry = app.get("entry")
        if entry and entry != "README.md":
            self.open_file(entry)
        self.set_status("已创建 " + app["title"])
        return app

    def new_python(self):
        self.create_project("python")

    def new_html(self):
        self.create_project("html")

    def new_python_web(self):
        self.create_project("python_web")

    def new_desktop(self):
        self.create_project("desktop")

    def import_folder(self):
        if self.build_running:
            QMessageBox.information(self, "Agent 正在构建", "本轮构建结束后再导入其他项目。")
            return
        source = QFileDialog.getExistingDirectory(self, "选择要导入的本地文件夹")
        if not source:
            return
        answer = QMessageBox.question(
            self, "导入为受控项目副本",
            "只复制允许的文本源码/数据文件，不修改原目录；依赖目录、符号链接、"
            "疑似凭据文件、二进制和超限文件会跳过。\n\n"
            "后续使用 Agent 时，当前项目源码可能发送给所选外部模型。继续导入？")
        if answer != QMessageBox.Yes:
            return
        try:
            result = app_studio.import_folder(source)
        except Exception as exc:
            QMessageBox.warning(self, "导入失败", str(exc))
            return
        app = result["app"]
        self.refresh_projects(app["id"])
        if app.get("entry") and app["entry"] != "README.md":
            self.open_file(app["entry"])
        detail = f"已导入 {result['imported']} 个文件为项目副本；原目录未修改。"
        if result["skipped"]:
            detail += "\n\n部分跳过：\n" + "\n".join(result["skipped"][:8])
        if result["scanned_limit"]:
            detail += "\n\n目录文件较多，仅扫描前 5000 个候选文件。"
        QMessageBox.information(self, "导入完成", detail)
        self.set_status(detail.splitlines()[0])

    def recent_project_rows(self):
        try:
            rows = json.loads(str(self.settings.value("recent_projects", "[]")))
        except (TypeError, ValueError):
            rows = []
        available = {app["id"]: app for app in app_studio.list_apps()}
        result = []
        for row in rows if isinstance(rows, list) else []:
            app_id = str((row or {}).get("id", ""))
            if app_id in available:
                result.append({"id": app_id, "title": available[app_id]["title"]})
        return result[:8]

    def remember_project(self, app):
        rows = [row for row in self.recent_project_rows() if row["id"] != app["id"]]
        rows.insert(0, {"id": app["id"], "title": app["title"]})
        self.settings.setValue("recent_projects", json.dumps(rows[:8], ensure_ascii=False))
        self.settings.sync()
        self.refresh_recent_projects()

    def refresh_recent_projects(self):
        if not hasattr(self, "recent_list"):
            return
        self.recent_list.clear()
        rows = self.recent_project_rows()
        if not rows:
            item = QListWidgetItem("暂无最近项目")
            item.setFlags(Qt.NoItemFlags)
            self.recent_list.addItem(item)
            return
        for row in rows:
            item = QListWidgetItem(row["title"])
            item.setData(Qt.UserRole, row["id"])
            self.recent_list.addItem(item)

    def populate_recent_menu(self):
        self.recent_menu.clear()
        rows = self.recent_project_rows()
        if not rows:
            action = self.recent_menu.addAction("暂无最近项目")
            action.setEnabled(False)
            return
        for row in rows:
            action = self.recent_menu.addAction(row["title"])
            action.triggered.connect(lambda _=False, app_id=row["id"]: self.open_project_by_id(app_id))

    def open_recent_item(self, item):
        app_id = item.data(Qt.UserRole)
        if app_id:
            self.open_project_by_id(app_id)

    def open_project_by_id(self, app_id):
        try:
            app_studio.load_app(app_id)
        except Exception as exc:
            QMessageBox.warning(self, "项目不可用", str(exc))
            self.refresh_recent_projects()
            return
        self.refresh_projects(app_id)
        self.show_ide()

    def open_project_dir(self):
        target = Path(self.current_app["dir"]) if self.current_app else app_studio.apps_root()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def show_search(self):
        self.side_panel.setVisible(True)
        self.side_tabs.setCurrentWidget(self.search_panel)
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    def search_project(self):
        query = self.search_edit.text().strip()
        self.search_results.clear()
        if not query or not self.current_app:
            self.search_summary.setText("请选择项目并输入搜索内容")
            return
        needle = query.casefold()
        count = 0
        skipped = 0
        try:
            rows = app_studio.list_files(self.current_app["id"])["files"]
        except Exception as exc:
            self.search_summary.setText("搜索失败：" + str(exc))
            return
        for row in rows:
            if count >= 200:
                break
            rel = row["path"]
            if Path(rel).suffix.lower() not in app_studio.TEXT_SUFFIXES:
                continue
            try:
                text = app_studio.read_file(self.current_app["id"], rel)
            except Exception:
                skipped += 1
                continue
            for line_number, line in enumerate(text.splitlines(), 1):
                if needle not in line.casefold():
                    continue
                item = QTreeWidgetItem(self.search_results,
                                       [f"{rel} : {line_number}", line.strip()[:260]])
                item.setData(0, Qt.UserRole, rel)
                item.setData(0, Qt.UserRole + 1, line_number)
                item.setToolTip(1, line.strip())
                count += 1
                if count >= 200:
                    break
        self.search_results.resizeColumnToContents(0)
        self.search_summary.setText(f"{count} 条结果" + ("（已达上限）" if count >= 200 else "") +
                                    (f" · 跳过 {skipped} 个不可读文件" if skipped else ""))
        self.set_status(f"项目搜索“{query}”：{count} 条结果")

    def open_search_result(self, item, _column=0):
        rel = item.data(0, Qt.UserRole)
        line_number = int(item.data(0, Qt.UserRole + 1) or 1)
        if not rel:
            return
        self.open_file(rel)
        editor = self.editor_tabs.currentWidget()
        if isinstance(editor, QPlainTextEdit):
            block = editor.document().findBlockByNumber(max(0, line_number - 1))
            if block.isValid():
                editor.setTextCursor(QTextCursor(block))
                editor.centerCursor()
                editor.setFocus()

    # ---------------- 运行/终端 ----------------
    def python_path(self):
        try:
            import dev_code
            return dev_code.portable_python()
        except Exception:
            return ""

    def save_before_run(self):
        editor = self.editor_tabs.currentWidget()
        if isinstance(editor, QPlainTextEdit) and editor.document().isModified():
            return self.save_editor(editor)
        return True

    def run_project(self):
        if not self.current_app or not self.save_before_run():
            return
        app_id = self.current_app["id"]
        try:
            entry = self.current_app.get("entry") or ""
            if entry.lower().endswith((".html", ".htm")):
                result = app_studio.start_static(self.current_app, restart=True)
                self.last_kind = "web"
            else:
                result = app_studio.start(self.current_app, self.python_path(), entry=entry, restart=True)
                self.last_kind = result.get("kind", "console")
            self.last_run = result
            self.last_url = result.get("url", "")
            self.loaded_url = ""
            self.stdin_app_id = app_id if self.last_kind == "console" else ""
            self.bottom_panel.setVisible(True)
            self.stop_btn.setEnabled(True)
            self.run_btn.setEnabled(False)
            self.set_status(f"已启动 {result.get('entry') or entry} · PID {result.get('pid')}")
            self.poll(force=True)
        except Exception as exc:
            self.terminal.appendPlainText("[启动失败] " + str(exc))
            self.set_status("启动失败：" + str(exc), error=True)
            QMessageBox.warning(self, "无法运行", str(exc))

    def stop_project(self):
        if not self.current_app:
            return
        try:
            result = app_studio.stop(self.current_app["id"])
            self.terminal.appendPlainText("[已停止] " + str(result.get("exit_code", "")))
        except Exception as exc:
            self.terminal.appendPlainText("[停止失败] " + str(exc))
        self.poll(force=True)

    def send_stdin(self):
        if not self.current_app:
            return
        text = self.stdin_edit.text()
        if not text.strip():
            return
        try:
            app_studio.send_input(self.current_app["id"], text)
            self.terminal.appendPlainText("> " + text)
            self.stdin_edit.clear()
        except Exception as exc:
            self.terminal.appendPlainText("[输入失败] " + str(exc))

    def clear_terminal(self):
        self.terminal.clear()
        if self.current_app:
            try:
                app_id = self.current_app["id"]
                with app_studio.RUN_LOCK:
                    state = app_studio.RUNS.get(app_id)
                    if state:
                        state["offset"] = len(state["lines"])
            except Exception:
                pass

    def poll(self, force=False):
        if not self.current_app:
            self.process_status.setText("应用进程：0")
            return
        if self.build_running and not force:
            return
        try:
            state = app_studio.poll(self.current_app["id"])
        except Exception:
            return
        for line in state.get("lines") or []:
            self.terminal.appendPlainText(str(line))
        if state.get("kind") != "none":
            self.last_kind = state.get("kind", self.last_kind)
        if state.get("url"):
            self.last_url = state["url"]
        running = bool(state.get("running"))
        self.run_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        if running:
            self.run_meta.setText(f"PID {state.get('pid')} · {self.last_kind}")
            if self.last_kind == "web" and state.get("ready") and self.last_url:
                self.show_web_preview(self.last_url)
            elif self.last_kind == "native":
                self.show_native_notice()
            else:
                self.show_console_notice(running=True)
        elif state.get("exit_code") is not None:
            self.run_meta.setText(f"退出码 {state['exit_code']}")
            self.show_console_notice(running=False, code=state["exit_code"])
            self.refresh_artifacts()
        rows = app_studio.process_rows()
        self.process_status.setText(f"应用进程：{sum(1 for row in rows if row['running'])} 运行 / {len(rows)} 记录")

    def show_console_notice(self, running=False, code=None):
        if self.preview_stack.currentWidget() not in (self.welcome,) and not getattr(self, "showing_notice", False):
            return
        self.showing_notice = True
        self.artifact_browser.setPlainText(
            "Python 正在运行…\n\n真实输出、traceback 和退出码在下方终端。" if running else
            f"Python 已退出，代码 {code}。\n\n输出见下方终端；生成物在左侧“生成物”中。")
        self.preview_stack.setCurrentWidget(self.artifact_browser)

    def show_native_notice(self):
        self.artifact_browser.setPlainText("桌面程序以独立窗口运行。\n若未看到窗口，请检查任务栏和终端输出。")
        self.preview_stack.setCurrentWidget(self.artifact_browser)

    def show_web_preview(self, url):
        if url == self.loaded_url:
            return
        self.loaded_url = url
        if self.web_view is not None:
            self.web_view.setUrl(QUrl(url))
            self.preview_stack.setCurrentWidget(self.web_view)
            self.set_status("Web 应用运行中 · " + url)
            return
        self.artifact_browser.setPlainText(
            "当前运行环境没有 Qt WebEngine，无法内嵌显示。\n" + url +
            "\n\n可点“浏览器打开”使用系统浏览器。\n" + WEBENGINE_ERROR)
        self.preview_stack.setCurrentWidget(self.artifact_browser)

    def open_external(self):
        if self.last_url:
            QDesktopServices.openUrl(QUrl(self.last_url))
        else:
            QMessageBox.information(self, "尚无 Web 地址", "先运行 HTML 或 Python Web 项目。")

    def open_artifacts_dir(self):
        if self.current_app:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.current_app["dir"]) / "产物")))

    def artifact_clicked(self, item):
        if not self.current_app:
            return
        rel = item.data(Qt.UserRole)
        path = Path(self.current_app["dir"]) / rel
        try:
            if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
                return
            text = path.read_text(encoding="utf-8", errors="replace")[:300000]
            if path.suffix.lower() in (".md", ".html", ".htm", ".svg"):
                self.artifact_browser.setHtml(text)
            else:
                self.artifact_browser.setPlainText(text)
            self.preview_stack.setCurrentWidget(self.artifact_browser)
        except Exception as exc:
            QMessageBox.warning(self, "预览失败", str(exc))

    def reload_preview(self):
        if self.last_url:
            self.loaded_url = ""
            self.show_web_preview(self.last_url)

    # ---------------- Agent 构建 ----------------
    @staticmethod
    def task_duration(task):
        if not task:
            return 0.0
        started = float(task.get("started_at") or task.get("created_at") or time.time())
        finished = float(task.get("finished_at") or time.time())
        return max(0.0, finished - started)

    @staticmethod
    def task_event_text(event):
        if isinstance(event, str):
            return event
        stamp = time.strftime("%H:%M:%S", time.localtime(float(event.get("time") or time.time())))
        prefix = "[失败] " if event.get("ok") is False else ""
        elapsed = event.get("elapsed_ms")
        suffix = f" · {float(elapsed):.0f} ms" if elapsed is not None else ""
        return f"{stamp}  {prefix}{event.get('message', '')}{suffix}"

    def load_agent_tasks(self):
        self.agent_tasks = []
        self.running_task = None
        self.view_task = None
        self.task_persistence_error = ""
        if not self.current_app:
            return
        try:
            self.agent_tasks = app_studio.load_agent_tasks(self.current_app["id"])
            changed = False
            for task in self.agent_tasks:
                if task.get("status") in ("running", "stopping", "waiting"):
                    task["status"] = "interrupted"
                    task["stage"] = "上次退出时尚未确认任务完成"
                    task["finished_at"] = time.time()
                    task.setdefault("events", []).append({
                        "time": time.time(), "category": "status",
                        "message": "程序重新打开，任务标记为已中断", "ok": False})
                    changed = True
            if changed:
                app_studio.save_agent_tasks(self.current_app["id"], self.agent_tasks)
        except (OSError, ValueError, TypeError) as exc:
            self.agent_tasks = []
            self.task_persistence_error = "任务记录读取失败：" + str(exc)
        self.view_task = self.agent_tasks[-1] if self.agent_tasks else None
        self.build_events = ([self.task_event_text(event) for event in self.view_task.get("events", [])]
                             if self.view_task else [])
        self.build_progress = str((self.view_task or {}).get("stage") or "")
        self.last_build_error = str((self.view_task or {}).get("error") or "")
        if hasattr(self, "agent"):
            self.agent.refresh_task_history()
            self.agent.render_task(self.view_task)
            self.agent.refresh_state()

    def _save_agent_tasks(self):
        if not self.current_app:
            return
        try:
            app_studio.save_agent_tasks(self.current_app["id"], self.agent_tasks)
            self.task_persistence_error = ""
        except (OSError, ValueError, TypeError) as exc:
            self.task_persistence_error = "任务记录未保存：" + str(exc)

    def selected_agent_task(self):
        return self.running_task or self.view_task

    def view_agent_task(self, task_id):
        if self.build_running:
            return
        task = next((row for row in self.agent_tasks if row.get("id") == task_id), None)
        if task is None:
            return
        self.view_task = task
        self.build_events = [self.task_event_text(event) for event in task.get("events", [])]
        self.build_progress = str(task.get("stage") or "")
        self.last_build_error = str(task.get("error") or "")
        self.agent_transcript = []
        if task.get("instruction"):
            self.agent_transcript.append({"role": "你", "text": task["instruction"]})
        if task.get("response"):
            self.agent_transcript.append({"role": "Agent", "text": task["response"]})
        if task.get("error"):
            self.agent_transcript.append({"role": "错误", "text": task["error"]})
        self.agent.refresh_task_history()
        self.agent.render_task(task)
        self.agent.refresh_state()

    def start_build(self, instruction, member, source="ide"):
        if self.build_running:
            return
        if not self.current_app:
            try:
                app = app_studio.create_app("AI 程序", "blank")
                self.refresh_projects(app["id"])
            except Exception as exc:
                QMessageBox.warning(self, "无法创建项目", str(exc))
                self.build_running = False
                return
        app_id = self.current_app["id"]
        self.build_generation += 1
        now = time.time()
        task = {
            "id": f"task_{int(now * 1000)}_{uuid.uuid4().hex[:6]}",
            "app_id": app_id,
            "title": instruction.strip().splitlines()[0][:60] or "Agent 构建任务",
            "instruction": instruction[:30000],
            "member": str(member.get("name") or member.get("model") or "外部模型")[:100],
            "status": "running",
            "stage": "等待模型首轮回应",
            "created_at": now,
            "started_at": now,
            "finished_at": None,
            "response": "",
            "error": "",
            "events": [],
            "tool_count": 0,
            "round": 0,
            "run_url": "",
            "run_kind": "",
        }
        self.agent_tasks = (self.agent_tasks + [task])[-20:]
        self.running_task = task
        self.view_task = task
        self.build_running = True
        self.build_cancel = CancelToken()
        self.last_build_error = ""
        self.build_events = []
        self.build_tool_count = 0
        self.build_started = now
        self.build_progress = "任务已创建，等待模型回应"
        self.agent_transcript = [{"role": "你", "text": instruction}]
        if hasattr(self, "agent"):
            self.agent.render_task(task)
            self.agent.refresh_task_history()
            self.agent.refresh_state()
        self._build_event("任务已创建，等待模型回应", category="status")
        self.set_status("Agent 正在构建 " + app_id)
        self.bottom_panel.setVisible(True)
        context = {
            "app_id": app_id, "allow_build": True, "python_path": self.python_path(),
            "on_app_changed": lambda kind, result: self.bridge.changed.emit(kind, result),
        }
        history = self.build_history.get(app_id, [])[-4:]

        def work(_progress):
            return work_assistant.run_external(
                member, instruction, history=history, cancel=self.build_cancel,
                context=context, max_rounds=14, allow_build=True,
                on_event=lambda event: self.bridge.tool.emit(event),
                on_stage=lambda event: self.bridge.stage.emit(event))

        from qt_app import Job
        job = Job(work)
        self._jobs.add(job)
        job.signals.result.connect(lambda result: self.bridge.finished.emit(result))
        job.signals.error.connect(lambda message: self.bridge.failed.emit(message))
        job.signals.finished.connect(lambda: self._jobs.discard(job))
        self.pool.start(job)

    def _build_event(self, text, category="stage", ok=None, elapsed_ms=None):
        text = str(text)[:2000]
        self.build_events.append(time.strftime("%H:%M:%S") + "  " + text)
        del self.build_events[:-100]
        task = self.running_task
        if task is not None:
            event = {"time": time.time(), "category": category, "message": text}
            if ok is not None:
                event["ok"] = bool(ok)
            if elapsed_ms is not None:
                event["elapsed_ms"] = float(elapsed_ms)
            task.setdefault("events", []).append(event)
            del task["events"][:-100]
            task["stage"] = text
            task["phase"] = category
            self._save_agent_tasks()

    def stop_build(self):
        if self.build_cancel and self.build_running:
            self.build_cancel.cancel()
            self.build_progress = "正在停止 AI；等待当前请求/工具返回…"
            if self.running_task:
                self.running_task["status"] = "stopping"
            self._build_event("用户请求停止 AI", category="status")
            self.agent.refresh_task_history()
            self.agent.refresh_state()

    def _on_progress(self, text):
        self.build_progress = text
        self.agent.refresh_state()

    def _on_build_stage(self, event):
        if not self.running_task:
            return
        event = event or {}
        message = str(event.get("message") or "任务阶段已更新")
        self.running_task["round"] = int(event.get("round") or 0)
        self.build_progress = message
        self._build_event(message, category=str(event.get("phase") or "stage"))
        self.agent.refresh_state()

    def _on_tool_event(self, event):
        if not self.running_task:
            return
        event = event or {}
        self.build_tool_count += 1
        self.running_task["tool_count"] = self.build_tool_count
        name = str(event.get("name") or "工具")
        summary = str(event.get("summary") or ("完成" if event.get("ok") else "失败"))
        category = "run_check" if name == "app_run" else "tool"
        prefix = "运行检查" if name == "app_run" else name
        self.build_progress = f"{prefix}：{summary}"
        self._build_event(self.build_progress, category=category, ok=event.get("ok"),
                          elapsed_ms=event.get("elapsed_ms"))
        self.agent.refresh_state()

    def _on_build_tool(self, kind, result):
        result = result or {}
        if kind == "write":
            path = result.get("path") or "文件"
            self.build_progress = "已写入 " + str(path) + "；继续运行/检查。"
            self.refresh_files()
        elif kind == "run":
            run = result
            try:
                if self.current_app:
                    self.current_app = app_studio.load_app(self.current_app["id"])
            except (OSError, ValueError):
                pass
            self.last_run = run
            self.last_kind = run.get("kind", self.last_kind)
            if run.get("url"):
                self.last_url = run["url"]
            if self.running_task:
                self.running_task["run_url"] = str(run.get("url") or "")
                self.running_task["run_kind"] = str(run.get("kind") or "")
            for line in run.get("lines") or []:
                self.terminal.appendPlainText(str(line))
            if run.get("success"):
                self.build_progress = "运行成功：" + str(run.get("status_text") or "")
            else:
                self.build_progress = "运行返回错误，Agent 将据此修复：" + str(run.get("error") or "")[:300]
            self.refresh_files()
            self.poll(force=True)
        elif kind == "stop":
            self.build_progress = "已停止应用。"
        else:
            self.build_progress = f"工具 {kind} 已返回。"
        self.agent.refresh_state()

    def _on_build_done(self, result):
        task = self.running_task
        cancel = self.build_cancel
        cancelled = bool((cancel and cancel.event.is_set()) or
                         (task and task.get("status") == "stopping"))
        answer = str((result or {}).get("response") or "")
        app_id = (self.current_app or {}).get("id", "")
        instruction = str((task or {}).get("instruction") or "")
        history = self.build_history.setdefault(app_id, [])
        history.extend([{"role": "user", "content": instruction},
                        {"role": "assistant", "content": answer}])
        del history[:-8]
        if task is not None:
            task["status"] = "stopped" if cancelled else "completed"
            task["response"] = answer
            task["error"] = ""
            task["finished_at"] = time.time()
            self.view_task = task
            message = "任务已停止；模型结果已返回并保存" if cancelled else "任务已完成"
            self.build_progress = message
            self._build_event(message, category="status", ok=None if cancelled else True)
        self.agent_transcript.append({"role": "Agent", "text": answer})
        self.running_task = None
        self.build_cancel = None
        self.build_running = False
        self.last_build_error = ""
        self._save_agent_tasks()
        self.set_status("Agent 任务已停止" if cancelled else "Agent 任务已完成")
        self.refresh_files()
        self.poll(force=True)
        self.agent.refresh_task_history()
        self.agent.render_task(self.view_task)
        self.agent.refresh_state()

    def _on_build_failed(self, message):
        task = self.running_task
        cancel = self.build_cancel
        cancelled = bool((cancel and cancel.event.is_set()) or
                         (task and task.get("status") == "stopping"))
        message = str(message)
        self.last_build_error = "" if cancelled else message
        if task is not None:
            task["status"] = "stopped" if cancelled else "failed"
            task["error"] = self.last_build_error
            task["finished_at"] = time.time()
            self.view_task = task
            stage = "任务已由用户停止" if cancelled else "任务失败：" + message[:500]
            self.build_progress = stage
            self._build_event(stage, category="status", ok=None if cancelled else False)
        role = "状态" if cancelled else "错误"
        text = "任务已由用户停止" if cancelled else message
        self.agent_transcript.append({"role": role, "text": text})
        self.running_task = None
        self.build_cancel = None
        self.build_running = False
        self._save_agent_tasks()
        self.set_status("Agent 任务已停止" if cancelled else "Agent 任务失败：" + message[:200],
                        error=not cancelled)
        self.agent.refresh_task_history()
        self.agent.render_task(self.view_task)
        self.agent.refresh_state()

    # ---------------- 窗口/布局 ----------------
    def show_command_palette(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("命令面板")
        dialog.resize(620, 480)
        box = QVBoxLayout(dialog)
        edit = QLineEdit()
        edit.setPlaceholderText("输入命令名称；回车执行，Esc 关闭")
        box.addWidget(edit)
        listing = QListWidget()
        box.addWidget(listing, 1)
        commands = [
            ("项目：新建 Python", self.new_python),
            ("项目：新建 HTML", self.new_html),
            ("项目：新建 Python Web", self.new_python_web),
            ("项目：新建桌面程序", self.new_desktop),
            ("项目：导入本地文件夹为副本", self.import_folder),
            ("文件：新建文件", self.new_file),
            ("文件：保存当前文件", self.save_current),
            ("文件：打开项目目录", self.open_project_dir),
            ("搜索：在当前项目中查找", self.show_search),
            ("运行：启动当前项目", self.run_project),
            ("运行：停止当前应用", self.stop_project),
            ("运行：刷新 Web 预览", self.reload_preview),
            ("Agent：显示独立窗口", self.show_agent),
            ("后台：显示进程中心", self.show_process_center),
            ("查看：开关项目侧栏", self.toggle_sidebar),
            ("查看：开关底部终端", self.toggle_bottom),
            ("查看：恢复默认布局", self.reset_layout),
            ("工具：打开经典知识 / 群聊工作台", self.show_classic),
            ("帮助：框架范围与安全边界", self.show_about),
        ]

        def populate():
            needle = edit.text().strip().casefold()
            listing.clear()
            for label, slot in commands:
                if needle and needle not in label.casefold():
                    continue
                item = QListWidgetItem(label)
                item.setData(Qt.UserRole, slot)
                listing.addItem(item)
            if listing.count():
                listing.setCurrentRow(0)

        def execute(item):
            if item is None:
                return
            slot = item.data(Qt.UserRole)
            dialog.accept()
            if callable(slot):
                QTimer.singleShot(0, slot)

        edit.textChanged.connect(populate)
        edit.returnPressed.connect(lambda: execute(listing.currentItem()))
        listing.itemActivated.connect(execute)
        listing.itemDoubleClicked.connect(execute)
        populate()
        edit.setFocus()
        dialog.exec()

    def show_ide(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def show_agent(self):
        self.agent.refresh_members()
        self.agent.showNormal()
        self.agent.raise_()
        self.agent.activateWindow()

    def show_agent_if_requested(self):
        if os.environ.get("XIAOMOXING_SHOW_AGENT", "1") != "0":
            self.show_agent()

    def show_process_center(self):
        self.process_center.refresh()
        self.process_center.showNormal()
        self.process_center.raise_()
        self.process_center.activateWindow()

    def start_classic_bus(self):
        try:
            if self.classic is None:
                from qt_app import MainWindow
                self.classic = MainWindow(auto_start=False)
            self.classic.start_bus()
            self.process_center.refresh()
            self.set_status("已请求启动 / 连接本机总线；详细状态见后台中心和经典工作台。")
        except Exception as exc:
            QMessageBox.warning(self, "总线启动失败", str(exc))

    def open_bus_log(self):
        path = Path(runtime_paths.data_dir()) / "总线运行日志.txt"
        if not path.is_file():
            QMessageBox.information(self, "暂无总线日志", "总线尚未启动，或尚未产生日志文件。")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def show_classic(self):
        if self.classic is None:
            try:
                from qt_app import MainWindow
                self.classic = MainWindow(auto_start=False)
            except Exception as exc:
                QMessageBox.warning(self, "无法打开经典工作台", str(exc))
                return
        self.classic.showNormal()
        self.classic.raise_()
        self.classic.activateWindow()

    def activate_activity(self, key):
        if key == "agent":
            self.show_agent()
            return
        if key == "run":
            self.show_process_center()
            return
        if key == "search":
            self.show_search()
            return
        if key == "git":
            self.side_tabs.setCurrentWidget(self.git_panel)
        elif key == "plugins":
            self.side_tabs.setCurrentWidget(self.plugin_panel)
        else:
            self.side_tabs.setCurrentIndex(0)

    def toggle_sidebar(self):
        self.side_panel.setVisible(not self.side_panel.isVisible())

    def toggle_bottom(self):
        self.bottom_panel.setVisible(not self.bottom_panel.isVisible())

    def reset_layout(self):
        self.side_panel.setVisible(True)
        self.bottom_panel.setVisible(True)
        self.workspace.setSizes([54, 250, 1160])
        self.center_splitter.setSizes([620, 230])

    def restore_layout(self):
        try:
            geometry = self.settings.value("geometry")
            if geometry:
                self.restoreGeometry(geometry)
            state = self.settings.value("workspace")
            if state:
                self.workspace.restoreState(state)
            center = self.settings.value("center")
            if center:
                self.center_splitter.restoreState(center)
            self.side_panel.setVisible(self.settings.value("sidebar_visible", True, bool))
            self.bottom_panel.setVisible(self.settings.value("bottom_visible", True, bool))
        except Exception:
            pass

    def save_layout(self):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("workspace", self.workspace.saveState())
        self.settings.setValue("center", self.center_splitter.saveState())
        self.settings.setValue("sidebar_visible", self.side_panel.isVisible())
        self.settings.setValue("bottom_visible", self.bottom_panel.isVisible())
        self.settings.sync()

    def refresh_all(self):
        self.refresh_projects()
        self.process_center.refresh()

    def set_status(self, text, error=False):
        self.status_label.setText(str(text))
        self.status_label.setStyleSheet(f"color:{ERR if error else MUTED};")

    def show_validation_help(self):
        QMessageBox.information(
            self, "Windows 实机验收",
            "完整包根目录提供“验收侧栏与终端.bat”。\n"
            "它使用隔离数据自动检查侧栏、终端、输入、生成物和布局，并保存报告与截图。\n"
            "V8 双窗口的实机验收需在 Windows 上另行确认；Linux 测试不冒称 Windows 结果。")

    def show_about(self):
        QMessageBox.information(
            self, "框架范围与安全边界",
            "V8.2 = IDE 主窗口 + 独立 Agent + 后台中心。\n\n"
            "已接入：项目树、源码编辑/保存、多标签、Python/HTML 运行、终端输入、生成物、"
            "受控 AI 构建、进程状态与布局记忆；本地文件夹导入副本、最近项目、项目内搜索、"
            "命令面板（Ctrl+Shift+P）、Agent 按项目历史任务、真实阶段/耗时/轮次、"
            "工具摘要时间线、停止/失败/中断恢复，以及总线启动/日志入口。\n"
            "待接入：完整调试器、Git 提交图、worktree、插件市场、扩展宿主、远程 SSH。\n\n"
            "项目代码拥有当前用户权限，不是安全沙箱；服务仅绑定 127.0.0.1。"
            "Agent 只有在你主动发起构建后才能写当前项目和运行程序。")

    def closeEvent(self, event):
        if self.build_running:
            answer = QMessageBox.question(
                self, "Agent 正在工作", "关闭 IDE 将请求停止 AI，并关闭本工作台启动的应用。继续？")
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self.stop_build()
        if not self.save_all_before_switch():
            event.ignore()
            return
        self.save_layout()
        # 回收本工作台启动的应用进程与构建线程，避免留下后台子进程。
        try:
            for row in app_studio.process_rows():
                if row.get("running"):
                    app_studio.stop(row["app_id"])
        except Exception:
            pass
        try:
            self.pool.waitForDone(4000)
        except Exception:
            pass
        task = self.running_task
        if task is not None and task.get("status") in ("running", "stopping", "waiting"):
            task["status"] = "interrupted"
            task["stage"] = "程序关闭时任务尚未确认完成"
            task["finished_at"] = time.time()
            self.view_task = task
            self._build_event("程序关闭，任务标记为已中断", category="status", ok=False)
            self.running_task = None
            self.build_cancel = None
            self.build_running = False
            self._save_agent_tasks()
        self.agent.close()
        self.process_center.close()
        if self.classic is not None:
            self.classic.close()
        event.accept()
