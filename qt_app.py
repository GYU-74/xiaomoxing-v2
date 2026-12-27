#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""小模型本地版 · Qt Widgets 前台。

负责界面与总线交互；细胞生态页是本模型的训练过程（事件驱动、非梯度），
模型训练页调用独立 PyTorch/Transformers/PEFT worker 做外部底座 LoRA 梯度微调。网络请求在 QRunnable 中执行。
"""
from __future__ import annotations

import html
import importlib.util
import json
import math
import os
import secrets
import uuid
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

from PySide6.QtCore import (QEvent, QObject, QProcess, QRunnable, QSettings,
                            QThreadPool, QTimer, QUrl, Qt, Signal)
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QFont, QImage, QKeyEvent,
                           QPainter, QPen, QPixmap, QTextCursor, QTextDocument)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QInputDialog,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSpinBox, QSplitter, QStackedWidget,
    QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QTextEdit,
    QToolButton, QVBoxLayout, QWidget, QSizePolicy,
)

import runtime_paths
from bus import Bus, BusError
from browser_panel import BrowserPanel, WEBENGINE_AVAILABLE, WEBENGINE_ERROR
from group_chat import (DEFAULT_LOCAL_ID, CancelToken, GroupError, GroupStopped,
                        GroupStore, build_context, default_config_path,
                        generate_external, host_plan, normalize_member,
                        review_summary, revise_summary, test_external_connection,
                        research_external, parse_local_tool_request, infer_local_tool_request,
                        LOCAL_TOOL_HELP,
                        format_knowledge_context)
import chat_attachments
import connected_sources
import source_sync
import memory_archive
import eva_handbook
import field_work
import field_runner
import work_assistant
import work_trace
import dev_code
import app_studio

try:
    from PySide6.QtMultimedia import QSoundEffect
except ImportError:  # 只装了 Essentials 时，其他页面仍可使用
    QSoundEffect = None

ACCENT = "#5b9dff"
ACCENT_DARK = "#3f7bdc"
BG = "#0b1117"
PANEL = "#151f2a"
INK = "#e6edf3"
MUTED = "#93a4b5"
LINE = "#283746"
OK = "#4cc38a"
ERR = "#ff7b72"
WARN = "#e3b341"
GEN_COLORS = ["#79c0ff", "#d2a8ff", "#ffa657", "#ff7b72", "#7ee787",
              "#56d4dd", "#e3b341", "#bc8cff", "#f0883e", "#a5d6ff"]
RECOMMEND_DOMAINS = ["baike.baidu.com", "zh.wikipedia.org", "www.gov.cn",
                     "developer.mozilla.org", "docs.python.org"]
STYLE = f"""
* {{ outline: none; }}
QWidget {{ color: {INK}; font-size: 13px; selection-background-color: #264f78; selection-color: #ffffff; }}
QMainWindow, QStackedWidget, QWidget#PageRoot {{ background: {BG}; }}
QFrame#Card, QFrame#Composer, QFrame#PluginCard {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#Card QLabel, QFrame#PluginCard QLabel {{ background: transparent; }}
QFrame#Composer {{ background: #111a23; border-color: #36506a; }}
QFrame#Composer:focus-within {{ border: 1px solid {ACCENT}; }}
QFrame#FileDropOverlay {{ background: rgba(7, 12, 18, 0.92); }}
QFrame#FileDropCard {{ background: #152231; border: 2px dashed {ACCENT}; border-radius: 16px; }}
QLabel#DropIcon {{ color: {ACCENT}; font-size: 34px; font-weight: 300; }}
QLabel#DropTitle {{ color: {INK}; font-size: 23px; font-weight: 700; }}
QLabel#DropDetail {{ color: {MUTED}; font-size: 13px; }}
QLabel#PluginBadge {{ background: #18344d; color: #9ccaff; border-radius: 6px;
                      padding: 5px 8px; font-size: 11px; font-weight: 700; }}
QLabel#PluginName {{ font-size: 15px; font-weight: 700; }}
QLabel#PluginDesc, QLabel#PluginPrivacy {{ color: {MUTED}; }}
QLabel#PluginPrivacy {{ background: #101820; border-radius: 7px; padding: 8px 10px; }}
QLabel#Title {{ font-size: 24px; font-weight: 700; }}
QLabel#PageTitle {{ font-size: 18px; font-weight: 650; }}
QLabel#Subtitle {{ color: {MUTED}; font-size: 12px; }}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#SectionTitle {{ font-size: 14px; font-weight: 650; }}
QLabel#Metric {{ font: 700 22px 'Consolas'; color: #79c0ff; }}
QPushButton {{ background: #1b2835; border: 1px solid #33465a; border-radius: 6px;
               padding: 7px 13px; color: #d7e1ea; }}
QPushButton:hover {{ background: #24374a; border-color: #4d6c8b; }}
QPushButton:pressed {{ background: #172431; }}
QPushButton:disabled {{ color: #657789; background: #111920; border-color: #202c37; }}
QPushButton#Ghost:disabled {{ color: #526577; background: transparent; border-color: transparent; }}
QPushButton#Primary {{ background: {ACCENT}; color: #08131f; border: 1px solid {ACCENT}; font-weight: 700;
                       padding: 8px 18px; border-radius: 6px; }}
QPushButton#Primary:hover {{ background: #7db5ff; border-color: #7db5ff; }}
QPushButton#Primary:disabled {{ background: #233b52; color: #7890a6; border-color: #29445d; }}
QPushButton#Ghost {{ border: 1px solid transparent; padding: 6px 9px; color: #b6c4d1; font-weight: 500; background: transparent; }}
QPushButton#Ghost:hover {{ background: #1c2b39; border-color: #2b3f52; }}
QPushButton#Danger {{ color: {ERR}; border-color: #6e3438; background: #25181c; }}
QPushButton#Danger:hover {{ background: #3a2025; border-color: #a34d54; }}
QPushButton#Nav {{ text-align: left; border: 1px solid transparent; border-radius: 6px;
                   padding: 8px 12px; background: transparent; color: #a7b6c4; }}
QPushButton#Nav:hover {{ background: #1a2632; color: #e6edf3; }}
QPushButton#Nav:checked {{ background: #1b334a; color: #a9d1ff; border-color: #264a6b; font-weight: 650; }}
QPushButton#NavSection {{ text-align: left; border: 0; padding: 12px 12px 5px;
                          color: #6f8498; font-size: 10px; font-weight: 700; }}
QFrame#ActivityBar {{ background: #080d12; border: 0; border-right: 1px solid #1c2833; }}
QToolButton#Activity {{ background: transparent; border: 0; border-left: 2px solid transparent;
                        border-radius: 0; padding: 10px 0; color: #7f93a6; font-size: 19px; }}
QToolButton#Activity:hover {{ background: #15212c; color: #dce9f5; }}
QToolButton#Activity:checked {{ background: #111c26; border-left: 2px solid {ACCENT}; color: #8cc4ff; }}
QFrame#Sidebar {{ background: #0e161e; border: 0; border-right: 1px solid #1f2c38; }}
QLabel#SidebarBrand {{ font-size: 16px; font-weight: 750; color: #e9f2fa; }}
QLabel#SidebarSub {{ color: #6f8498; font-size: 11px; }}
QFrame#EditorBar {{ background: #0e161e; border: 0; border-bottom: 1px solid #1f2c38; }}
QLabel#EditorTab {{ background: #111b24; color: #c7d5e2; padding: 9px 16px;
                    border-right: 1px solid #1f2c38; border-top: 1px solid #2c6ea8; }}
QLabel#EditorPath {{ color: #74899d; font-size: 11px; }}
QFrame#StatusBar {{ background: #0b2a45; border: 0; }}
QLabel#StatusText {{ color: #c5e1ff; padding: 3px 10px; font-size: 11px; }}
QFrame#AssistantPanel {{ background: #0e161e; border: 0; border-left: 1px solid #253442; }}
QLabel#AssistantTitle {{ font-size: 14px; font-weight: 700; }}
QLabel#AssistantHint {{ color: {MUTED}; font-size: 11px; }}
QTextBrowser#AssistantView {{ background: #0e161e; border: 0; padding: 8px 10px; }}
QFrame#ToolEvent {{ background: #111d27; border: 1px solid #243646; border-radius: 6px; }}
QLabel#ToolEventName {{ color: #8cc4ff; font-weight: 650; font-size: 11px; }}
QLabel#ToolEventSummary {{ color: #9db0c1; font-size: 11px; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 6px;
               padding: 6px 9px; color: #b6c4d1; font-weight: 500; }}
QToolButton:hover, QToolButton:checked {{ background: #1d2d3c; color: #a9d1ff; border-color: #2b4358; }}
QToolButton#IconButton {{ font-size: 17px; padding: 4px 8px; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit,
QListWidget, QTableWidget, QTreeView, QListView {{
    background: #0f1821; border: 1px solid #2b3b4a; border-radius: 6px; padding: 6px;
    color: {INK}; selection-background-color: #264f78; selection-color: #ffffff;
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus,
QPlainTextEdit:focus, QTextEdit:focus, QListWidget:focus, QTableWidget:focus {{ border: 1px solid #4c8ed6; }}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled, QPlainTextEdit:disabled {{
    color: #6f8192; background: #111820;
}}
QComboBox::drop-down, QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    border: 0; background: transparent; width: 20px;
}}
QComboBox::down-arrow {{
    image: none; border-left: 4px solid transparent; border-right: 4px solid transparent;
    border-top: 5px solid #8ba0b3; margin-right: 8px;
}}
QComboBox QAbstractItemView {{ background: #14202b; border: 1px solid #33485c; selection-background-color: #244c70; }}
QCheckBox, QRadioButton {{ spacing: 7px; background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 15px; height: 15px; }}
QCheckBox::indicator:unchecked {{ border: 1px solid #526a7f; background: #0f1821; border-radius: 3px; }}
QCheckBox::indicator:checked {{ border: 1px solid {ACCENT}; background: {ACCENT}; border-radius: 3px; }}
QRadioButton::indicator:unchecked {{ border: 1px solid #526a7f; background: #0f1821; border-radius: 8px; }}
QRadioButton::indicator:checked {{ border: 4px solid {ACCENT}; background: #0f1821; border-radius: 8px; }}
QPlainTextEdit#GroupInput, QTextEdit#GroupInput {{ border: 0; padding: 7px 9px;
    background: transparent; selection-background-color: #264f78; }}
QTextBrowser {{ background: #0f1821; border: 1px solid #22313f; border-radius: 8px; padding: 8px 12px; }}
QListWidget#MemberList {{ border: 0; background: transparent; }}
QListWidget#MemberList::item {{ padding: 9px 6px; border-radius: 6px; }}
QListWidget#MemberList::item:hover {{ background: #182532; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: #1d3d59; color: #f0f7ff; }}
QMenu {{ background: #15212c; border: 1px solid #33485c; border-radius: 8px; padding: 6px; }}
QMenu::item {{ padding: 8px 30px 8px 12px; border-radius: 5px; }}
QMenu::item:selected {{ background: #244b6d; color: #eaf5ff; }}
QMenu::separator {{ height: 1px; background: #2a3b4a; margin: 6px 8px; }}
QTableWidget {{ gridline-color: #22313e; alternate-background-color: #121d26; }}
QTableWidget::item {{ padding: 5px; }}
QHeaderView::section {{ background: #15212c; color: #a9bdce; padding: 8px 7px; border: 0;
                        border-bottom: 1px solid {LINE}; font-weight: 650; }}
QProgressBar {{ border: 0; border-radius: 4px; text-align: center; height: 12px;
                background: #22313e; color: #dce9f5; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QTabWidget::pane {{ border: 1px solid #263746; border-radius: 8px; background: #0e161e; top: -1px; }}
QTabBar::tab {{ padding: 8px 15px; color: #91a6b8; background: transparent;
                border-bottom: 2px solid transparent; margin-right: 2px; }}
QTabBar::tab:selected {{ color: #b9dcff; border-bottom: 2px solid {ACCENT}; background: #131f29; }}
QTabBar::tab:hover {{ color: #e1eef8; background: #172530; }}
QScrollArea {{ border: 0; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #35495b; min-height: 28px; border-radius: 5px; }}
QScrollBar::handle:vertical:hover {{ background: #4b657a; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #35495b; min-width: 28px; border-radius: 5px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QToolTip {{ background: #1c2c3b; color: #e6f1fa; border: 1px solid #3b556c; padding: 5px; }}
QDialog {{ background: {BG}; }}
QDialogButtonBox QPushButton {{ min-width: 74px; }}
QStatusBar {{ background: #0b2a45; color: #c5e1ff; }}
QMenuBar {{ background: #0e161e; color: #c5d4e1; border-bottom: 1px solid #1f2c38; padding: 2px 6px; }}
QMenuBar::item {{ background: transparent; padding: 5px 10px; border-radius: 5px; }}
QMenuBar::item:selected {{ background: #1d2d3c; }}
QSplitter::handle {{ background: #080d12; }}
QSplitter::handle:horizontal {{ width: 5px; border-left: 1px solid #1c2833; }}
QSplitter::handle:vertical {{ height: 5px; border-top: 1px solid #1c2833; }}
QSplitter::handle:hover {{ background: #24445f; }}
QFrame#OutputPanel {{ background: #0b131b; border: 0; border-top: 1px solid #2a3b4a; }}
QLabel#OutputTitle {{ color: #c6d7e5; font-size: 12px; font-weight: 700; }}
QLabel#OutputMeta {{ color: #7f93a6; font-size: 11px; }}
QPlainTextEdit#OutputConsole, QPlainTextEdit#DevJson {{
    background: #080f15; border: 0; border-radius: 0; color: #a9c2d4;
    font: 11px 'Consolas', 'Cascadia Mono', monospace; padding: 7px 10px;
}}
QTextBrowser#DevOutput {{ background: #0b131b; border: 0; padding: 10px 14px; }}
QTableWidget#DevEventTable {{ border: 0; border-right: 1px solid #22313f; border-radius: 0; }}
"""


class JobSignals(QObject):
    result = Signal(object)
    error = Signal(str)
    progress = Signal(object)
    finished = Signal()


class Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = JobSignals()
        # 由 MainWindow._jobs 管理生命周期；禁止线程池在排队信号投递前删除它。
        self.setAutoDelete(False)

    def run(self):
        try:
            value = self.fn(self.signals.progress.emit)
        except Exception as exc:  # 工作线程只发错误，不碰控件
            self.signals.error.emit(f"{type(exc).__name__}: {exc}")
        else:
            self.signals.result.emit(value)
        finally:
            self.signals.finished.emit()


class _ChatCancelled(RuntimeError):
    """判据 CY：新消息到来后旧工作线程在检查点退出，结果不再覆盖当前轮。"""


class GroupStreamSignals(QObject):
    delta = Signal(int, str)
    tool = Signal(int, object)


class _FieldProgressBridge(QObject):
    event = Signal(object)


class _WorkTraceBridge(QObject):
    event = Signal(object)


class _CodeOutputBridge(QObject):
    line = Signal(str)
    finished = Signal(int)


class _StudioBridge(QObject):
    changed = Signal(str, object)


class FileDropZone(QFrame):
    """覆盖当前工作页的释放提示；只负责显示，路径由 MainWindow 统一接收。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FileDropOverlay")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setVisible(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.addStretch(1)
        card = QFrame()
        card.setObjectName("FileDropCard")
        card.setMinimumHeight(190)
        box = QVBoxLayout(card)
        box.setContentsMargins(30, 28, 30, 28)
        box.setSpacing(10)
        icon = QLabel("＋")
        icon.setObjectName("DropIcon")
        icon.setAlignment(Qt.AlignCenter)
        self.title = QLabel("松开，添加文件")
        self.title.setObjectName("DropTitle")
        self.title.setAlignment(Qt.AlignCenter)
        self.detail = QLabel("支持文件和文件夹")
        self.detail.setObjectName("DropDetail")
        self.detail.setAlignment(Qt.AlignCenter)
        self.detail.setWordWrap(True)
        box.addWidget(icon)
        box.addWidget(self.title)
        box.addWidget(self.detail)
        layout.addWidget(card)
        layout.addStretch(1)


class ToggleSwitch(QCheckBox):
    """紧凑滑块；保留 QCheckBox 的键盘、焦点和 toggled 行为。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(96, 30)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(ACCENT if self.isChecked() else "#cbd5dc"))
        painter.drawRoundedRect(0, 5, 38, 20, 10, 10)
        painter.setBrush(QColor("#ffffff"))
        knob_x = 19 if self.isChecked() else 3
        painter.drawEllipse(knob_x, 8, 14, 14)
        painter.setPen(QColor(ACCENT_DARK if self.isChecked() else MUTED))
        painter.setFont(self.font())
        painter.drawText(48, 0, self.width() - 48, self.height(),
                         Qt.AlignVCenter | Qt.AlignLeft, self.text())
        if self.hasFocus():
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(ACCENT), 1))
            painter.drawRoundedRect(1, 1, self.width() - 2, self.height() - 2, 8, 8)
        painter.end()


class GroupInputEdit(QTextEdit):
    """Enter 发送，Shift+Enter 换行；文件/文件夹可直接拖入，截图可 Ctrl+V 粘贴。"""

    sendRequested = Signal()
    filesDropped = Signal(list)
    dragStateChanged = Signal(bool)
    imagePasted = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self._drag_active = False

    def canInsertFromMimeData(self, source):
        if source.hasImage():
            return True
        return super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        # 剪贴板里是图（截图/复制的图片）时不插字符，转成附件（判据 CO8）。
        if source.hasImage():
            image = QImage(source.imageData())
            if not image.isNull():
                self.imagePasted.emit(image)
                return
        super().insertFromMimeData(source)

    def keyPressEvent(self, event: QKeyEvent):
        if (event.key() in (Qt.Key_Return, Qt.Key_Enter)
                and not (event.modifiers() & Qt.ShiftModifier)
                and not self.isComposing()):
            self.sendRequested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def _paths(self, event):
        urls = event.mimeData().urls()
        return [u.toLocalFile() for u in urls if u.isLocalFile()]

    def dragEnterEvent(self, event):
        paths = self._paths(event)
        if paths:
            self._drag_active = True
            self.dragStateChanged.emit(True)
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dragLeaveEvent(self, event):
        self._drag_active = False
        self.dragStateChanged.emit(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        paths = self._paths(event)
        self._drag_active = False
        self.dragStateChanged.emit(False)
        if paths:
            self.filesDropped.emit(paths)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


def _card(layout: QVBoxLayout | QHBoxLayout | QGridLayout) -> QFrame:
    frame = QFrame()
    frame.setObjectName("Card")
    frame.setLayout(layout)
    return frame


def _label(text: str, object_name: str = "Muted") -> QLabel:
    label = QLabel(text)
    label.setObjectName(object_name)
    label.setWordWrap(True)
    return label


def _title(text: str, subtitle: str = "") -> QVBoxLayout:
    box = QVBoxLayout()
    label = QLabel(text)
    label.setObjectName("Title")
    box.addWidget(label)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setObjectName("Subtitle")
        sub.setWordWrap(True)
        box.addWidget(sub)
    return box


def _json_text(value) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, indent=2)
    except Exception:
        return str(value)


def _dim_text(dims) -> str:
    """把场外读五维并列值压成可读短串；只展示，不合成总分。"""
    if not isinstance(dims, dict) or not dims:
        return "—"
    order = ("字", "码", "色", "声", "构")
    keys = [k for k in order if k in dims] + [k for k in dims if k not in order]
    return " ".join(f"{k}={dims.get(k)}" for k in keys)


def _summary_text(summary) -> str:
    if not isinstance(summary, dict):
        return str(summary or "")
    keys = ("ev", "末活", "总胞", "库", "权中位", "事件数", "逐拍账条数")
    return " · ".join(f"{k}={summary[k]}" for k in keys if k in summary)


class CellView(QWidget):
    """按细胞编号排列；/细胞 不提供空间坐标，所以不伪造位置。"""

    def __init__(self):
        super().__init__()
        self.cells = []
        self.selected = None
        self.setMinimumHeight(300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    cellClicked = Signal(int)

    def set_cells(self, cells):
        self.cells = list(cells or [])
        self.update()

    def mousePressEvent(self, event):
        idx = self._cell_at(event.position())
        if idx is not None:
            self.selected = idx
            self.cellClicked.emit(idx)
            self.update()
        super().mousePressEvent(event)

    def _geometry(self):
        slot, radius = 58, 19
        cols = max(1, (self.width() - 24) // slot)
        return cols, slot, radius

    def _cell_at(self, pos):
        cols, slot, _ = self._geometry()
        for n, cell in enumerate(self.cells):
            row, col = divmod(n, cols)
            cx, cy = 24 + col * slot, 34 + row * slot
            if (pos.x() - cx) ** 2 + (pos.y() - cy) ** 2 <= 23 ** 2:
                return cell.get("i", n)
        return None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(PANEL))
        if not self.cells:
            p.setPen(QColor(MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, "暂无细胞数据\n新建或恢复会话后，点“刷新细胞”")
            return
        cols, slot, _ = self._geometry()
        font = QFont("Consolas", 8)
        p.setFont(font)
        for n, cell in enumerate(self.cells):
            row, col = divmod(n, cols)
            cx, cy = 24 + col * slot, 34 + row * slot
            i = cell.get("i", n)
            alive = cell.get("alive", True)
            color = QColor(GEN_COLORS[int(cell.get("代", 0) or 0) % len(GEN_COLORS)])
            weight = float(cell.get("w", 1) or 1)
            radius = max(7, min(17, 7 + 4 * weight))
            pen = QPen(color, 2 if i != self.selected else 4)
            p.setPen(pen)
            if alive:
                color.setAlpha(190)
                p.setBrush(color)
            else:
                p.setBrush(QColor("#f3f4f6"))
            p.drawEllipse(int(cx - radius), int(cy - radius), int(2 * radius), int(2 * radius))
            p.setPen(QColor(MUTED))
            p.drawText(int(cx - 20), int(cy - radius - 6), 40, 14, Qt.AlignCenter, str(i))


class GroupMemberDialog(QDialog):
    """新增/编辑外部模型成员；真实字段直接用于 chat/completions。"""

    def __init__(self, member=None, parent=None):
        super().__init__(parent)
        self.member = dict(member or {})
        self.local = self.member.get("kind") == "local"
        self.setWindowTitle("本地小模型成员" if self.local else
                            ("编辑群成员" if self.member.get("id") else "添加外部模型成员"))
        self.resize(560, 520)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name_edit = QLineEdit(self.member.get("name", ""))
        self.name_edit.setPlaceholderText("例如：审阅员 / DeepSeek / Claude")
        self.model_edit = QLineEdit(self.member.get("model", ""))
        self.model_edit.setPlaceholderText("服务商给出的模型 ID")
        self.base_edit = QLineEdit(self.member.get("base_url", ""))
        self.base_edit.setPlaceholderText("https://api.example.com/v1")
        self.key_edit = QLineEdit(self.member.get("api_key", ""))
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText("API Key；本地无鉴权服务可留空")
        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(5, 300)
        self.timeout_spin.setValue(int(self.member.get("timeout") or 90))
        self.timeout_spin.setSuffix(" 秒")
        self.system_edit = QPlainTextEdit(self.member.get("system", ""))
        self.system_edit.setPlaceholderText("可选：角色、立场、回答风格或任务边界")
        form.addRow("成员名称", self.name_edit)
        form.addRow("模型 ID", self.model_edit)
        form.addRow("Base URL", self.base_edit)
        form.addRow("API Key", self.key_edit)
        form.addRow("超时", self.timeout_spin)
        form.addRow("成员设定", self.system_edit)
        layout.addLayout(form, 1)
        note = QLabel("接口需兼容 OpenAI Chat Completions。Base URL 填到 /v1，"
                      "程序会追加 /chat/completions；若已填完整路径则不重复追加。"
                      "密钥以 0600 权限保存在本机用户目录，不写入模型包。")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        test_row = QHBoxLayout()
        self.test_button = QPushButton("测试连接")
        self.test_button.setObjectName("Secondary")
        self.test_button.clicked.connect(self.test_connection)
        self._test_jobs = set()
        self._test_cancel = None
        self.test_status = QLabel("发送一条极短真实请求；不会自动保存或显示密钥。")
        self.test_status.setObjectName("Muted")
        self.test_status.setWordWrap(True)
        test_row.addWidget(self.test_button)
        test_row.addWidget(self.test_status, 1)
        layout.addLayout(test_row)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("保存")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if self.local:
            for widget in (self.name_edit, self.model_edit, self.system_edit):
                widget.setReadOnly(True)
            self.base_edit.setEnabled(False)
            self.key_edit.setEnabled(False)
            self.timeout_spin.setEnabled(False)
            self.test_button.setVisible(False)
            self.test_status.setText("本地小模型通过本机总线连接；请在设置页启动/检查总线。")

    def test_connection(self):
        if not self.base_edit.text().strip() or not self.model_edit.text().strip():
            self.test_status.setText("请先填写 Base URL 和模型 ID。")
            return
        self.test_button.setEnabled(False)
        self.test_status.setText("正在真实请求模型…")
        member = self.payload()
        self._test_cancel = CancelToken()

        def work(_progress):
            return test_external_connection(member, cancel=self._test_cancel)

        def ok(reply):
            self.test_button.setEnabled(True)
            self.test_status.setText("连接成功，模型已返回：" + reply[:120])
            self.test_status.setStyleSheet(f"color: {OK};")

        def err(message):
            self.test_button.setEnabled(True)
            self.test_status.setText("连接失败：" + str(message)[:700])
            self.test_status.setStyleSheet(f"color: {ERR};")

        # 对话框自身持有线程任务与信号；关闭对话框时取消，避免回调到已销毁控件。
        job = Job(work)
        self._test_jobs.add(job)
        job.signals.result.connect(ok)
        job.signals.error.connect(err)
        job.signals.finished.connect(lambda: self.test_button.setEnabled(True))
        job.signals.finished.connect(lambda j=job: self._test_jobs.discard(j))
        QThreadPool.globalInstance().start(job)

    def _cancel_test(self):
        if self._test_cancel:
            self._test_cancel.cancel()

    def reject(self):
        self._cancel_test()
        super().reject()

    def closeEvent(self, event):
        self._cancel_test()
        super().closeEvent(event)

    def payload(self):
        data = dict(self.member)
        data.update({
            "name": self.name_edit.text().strip(),
            "model": self.model_edit.text().strip(),
            "base_url": self.base_edit.text().strip(),
            "api_key": self.key_edit.text().strip(),
            "timeout": self.timeout_spin.value(),
            "system": self.system_edit.toPlainText().strip(),
            "kind": "local" if self.local else "external",
            "enabled": bool(self.member.get("enabled", True)),
        })
        return data

    def accept(self):
        self._cancel_test()
        if self.local:
            super().accept()
            return
        try:
            normalize_member(self.payload())
        except Exception as exc:
            QMessageBox.warning(self, "成员配置不完整", str(exc))
            return
        super().accept()


class MainWindow(QMainWindow):
    def __init__(self, auto_start: bool = True):
        super().__init__()
        self.setWindowTitle("小模型 · 本地知识与模型工作台")
        self.resize(1520, 960)
        self.setMinimumSize(1080, 720)
        self._closing = False
        if getattr(sys, "frozen", False) or os.environ.get("XIAOMOXING_DATA", "").strip():
            settings_dir = os.path.join(runtime_paths.data_dir(), "界面设置")
            os.makedirs(settings_dir, exist_ok=True)
            self.settings = QSettings(
                os.path.join(settings_dir, "qt.ini"), QSettings.IniFormat)
        else:
            self.settings = QSettings("XiaoMoXing", "QtFront")
        base = self.settings.value("bus_url", "http://127.0.0.1:8765", str)
        self.bus = Bus(base, config_path=runtime_paths.config_path())
        # 判据 DV：前台把本次对话的窗口名传给 /对话，窗口态才有边界（重启即换窗，账不丢）。
        self._对话窗 = "前台:%d" % int(time.time())
        self.pool = QThreadPool.globalInstance()
        self._jobs = set()  # 持有 QRunnable/Signal 的 Python 引用到 finished 排队处理完
        self.train_stop = threading.Event()
        self.train_running = False
        self._one_click_active = False
        self.autoplay = False
        self._status_generation = 0
        self._run_rows = []
        self._log_run = None
        self._log_page = 0
        self._log_rows = []
        self._art_last = 0
        self._audio = None
        self._sounds = {}
        self._play_timer = QTimer(self)
        self._play_timer.timeout.connect(self._play_next_note)
        self._play_notes = []
        self._play_index = 0
        self._bus_process = None
        self._bus_mode = None
        self._closing = False
        self._latency_generation = 0
        self._latency_refreshing = False
        self._latency_fast_busy = False
        self._latency_rows = []
        self.group_store = GroupStore()
        self._group_session_id = str(self.group_store.data.get("session_id") or "group-default")
        self._group_session_title = str(self.group_store.data.get("session_title") or "群聊会话")
        self._chat_session_id = "chat-" + uuid.uuid4().hex
        self._chat_session_title = time.strftime("单聊 · %Y-%m-%d %H:%M")
        self.archive_store = None
        self.archive_error = ""
        try:
            self.archive_store = memory_archive.MemoryArchive()
        except Exception as exc:
            self.archive_error = str(exc)
        self._archive_rows = []
        self._archive_generation = 0
        self._archive_loading = False
        self._archive_notice = ""
        self._group_running = False
        self._group_cancel = None
        self._group_generation = 0
        self._group_last_speaker = None
        self._group_pending = []
        self._group_history = []
        self._group_mode = "on_demand"
        self._group_goal = ""
        self._group_task = ""
        self._group_local_web = {}
        self._group_attachments = []
        self._group_attachment_materials = []
        self._group_attachment_prompt = ""
        self._group_source_materials = []
        self._group_source_prompt = ""
        self._group_source_events = []
        self._group_pending_start = None
        self._connected_profiles = []
        self._source_editor_profile = None
        self._source_test_generation = 0
        self._group_starting = False
        self._group_stop_requested = False
        self._source_sync_generation = 0
        self._source_sync_cancel = None
        self._group_current_question = ""
        self._chat_attachments = []
        self._chat_items = []
        self._chat_expanded = set()
        self._chat_dialog_history = []
        self._chat_epoch = 0
        self._chat_inflight = 0
        self._drag_overlay = None
        self._drop_paths_key = None
        self._drag_timer = QTimer(self)
        self._drag_timer.setSingleShot(True)
        self._drag_timer.setInterval(900)
        self._drag_timer.timeout.connect(self._hide_drag_overlay)
        self._group_host = None
        self._group_steps = 0
        self._group_max_steps = 8
        self._group_summary = ""
        self._group_review = None
        self._group_review_revised = False
        self._group_review_active = False
        self._group_streaming_name = ""
        self._group_streaming_text = ""
        self._group_stream_last_paint = 0.0
        self.group_stream_signals = GroupStreamSignals()
        self.group_stream_signals.delta.connect(self._group_on_delta)
        self.group_stream_signals.tool.connect(self._group_on_tool)

        root = QWidget()
        root.setObjectName("PageRoot")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.main_splitter = QSplitter(Qt.Horizontal)
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.setHandleWidth(5)
        self._sidebar_expanded_width = 264
        self._sidebar_collapsed = False
        self._output_normal_sizes = [650, 220]
        self._output_expanded = False
        self._output_restore_sizes = None
        self._output_prev_page = None
        self.sidebar_panel = self._build_sidebar()
        self.main_splitter.addWidget(self.sidebar_panel)
        workspace = QWidget()
        workspace.setObjectName("PageRoot")
        workspace_layout = QVBoxLayout(workspace)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(0)
        workspace_layout.addWidget(self._build_editor_bar())
        self.workspace_splitter = QSplitter(Qt.Vertical)
        self.workspace_splitter.setChildrenCollapsible(False)
        self.workspace_splitter.setHandleWidth(5)
        self.center_splitter = QSplitter(Qt.Horizontal)
        self.center_splitter.setChildrenCollapsible(False)
        self.center_splitter.setHandleWidth(5)
        # 内部复杂页面的 minimumSizeHint 不应把底部产出锁死；
        # 页面自身的滚动区仍保证控件可达。
        self.center_splitter.setMinimumHeight(0)
        self.stack = QStackedWidget()
        self.stack.setMinimumHeight(0)
        self.stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        self.center_splitter.addWidget(self.stack)
        self.assistant_panel = self._build_assistant_panel()
        self.center_splitter.addWidget(self.assistant_panel)
        self.center_splitter.setStretchFactor(0, 1)
        self.center_splitter.setStretchFactor(1, 0)
        self.workspace_splitter.addWidget(self.center_splitter)
        self.output_panel = self._build_output_panel()
        self.workspace_splitter.addWidget(self.output_panel)
        self.workspace_splitter.splitterMoved.connect(self._on_output_splitter_moved)
        workspace_layout.addWidget(self.workspace_splitter, 1)
        workspace_layout.addWidget(self._build_status_bar())
        self.main_splitter.addWidget(workspace)
        self.main_splitter.setStretchFactor(0, 0)
        self.main_splitter.setStretchFactor(1, 1)
        outer.addWidget(self.main_splitter)
        self._trace_events = []
        self._trace_filter = "all"
        self._trace_follow = True
        self._trace_generation = 0
        self._trace_bridge = _WorkTraceBridge(self)
        self._trace_bridge.event.connect(self._on_trace_event)
        work_trace.set_sink(self._trace_bridge.event.emit)
        self._build_view_menu()
        self._build_chat()
        self._build_train()
        self._build_memory()
        self._build_runs()
        self._build_artifacts()
        self._build_feed()
        self._build_settings()
        self._build_latency()
        self._build_group_chat()
        self._build_browser()
        self._build_model_training()
        # 只向末尾加页：保留旧页面 0–13、开发者工作台 14。
        # 场域编程不单独成页：它是对话工作区里的一个作用（工具 → 场域编程 · 组合并验证）。
        self._build_archive()
        self._build_eva_handbook()
        self._build_workbench()
        self._build_developer_workbench()
        self._restore_workspace_layout()
        self._migrate_initial_archive()
        QApplication.instance().installEventFilter(self)
        self._set_bus_state("未连接", MUTED)

        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(lambda: self.refresh_status(quiet=True))
        self.status_timer.start(5000)
        self.art_timer = QTimer(self)
        self.art_timer.timeout.connect(lambda: self.refresh_artifacts(quiet=True))
        self.art_timer.start(4000)
        self.auto_timer = QTimer(self)
        self.auto_timer.timeout.connect(self._auto_step)
        self.auto_timer.setInterval(450)
        self.latency_timer = QTimer(self)
        self.latency_timer.timeout.connect(self._latency_tick)
        self.latency_timer.start(2000)

        if auto_start:
            QTimer.singleShot(150, self.start_bus)
            QTimer.singleShot(500, self.refresh_runs)

    # ---------- 通用后台任务 ----------
    def run_job(self, fn, on_ok=None, on_err=None, on_progress=None, on_finished=None):
        job = Job(fn)
        self._jobs.add(job)
        if on_ok:
            job.signals.result.connect(on_ok)
        if on_err:
            job.signals.error.connect(on_err)
        else:
            job.signals.error.connect(lambda msg: self.show_error("操作未完成", msg))
        if on_progress:
            job.signals.progress.connect(on_progress)
        if on_finished:
            job.signals.finished.connect(on_finished)
        # result/error 先于 finished 发出；跨线程排队事件也按此顺序处理。
        job.signals.finished.connect(lambda j=job: self._jobs.discard(j))
        self.pool.start(job)
        return job

    def show_error(self, title, message):
        QMessageBox.warning(self, title, str(message)[:2500])

    # ---------- VS Code 式工作台外壳 ----------
    PAGE_TITLES = {
        0: "对话", 1: "细胞生态仿真", 2: "记忆 / 借阅", 3: "运行记录",
        4: "产物与档案", 5: "知识库", 6: "设置", 7: "接口测量",
        8: "群聊空间", 9: "浏览器", 10: "模型训练", 11: "记忆归档",
        12: "EVA 手册 / 炉前检查", 13: "实战工作台", 14: "开发者工作台",
    }

    def _build_sidebar(self):
        wrap = QWidget()
        wrap.setMinimumWidth(48)
        wrap.setMaximumWidth(480)
        row = QHBoxLayout(wrap)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        activity = QFrame()
        activity.setObjectName("ActivityBar")
        activity.setFixedWidth(48)
        act = QVBoxLayout(activity)
        act.setContentsMargins(0, 8, 0, 8)
        act.setSpacing(2)
        self.activity_buttons = {}
        activities = [
            ("chat", "对话", "◌", 0), ("work", "实战", "▣", 13),
            ("knowledge", "知识库", "▤", 5), ("archive", "记忆归档", "▥", 11),
            ("training", "模型训练", "⚙", 10), ("sources", "仓库与云盘", "⇅", 8),
            ("handbook", "EVA 手册", "✚", 12), ("developer", "开发者工作台", "⌘", 14),
        ]
        for key, tip, glyph, page in activities:
            btn = QToolButton()
            btn.setObjectName("Activity")
            btn.setText(glyph)
            btn.setToolTip(tip)
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, p=page, k=key: self._activate_activity(k, p))
            self.activity_buttons[key] = btn
            act.addWidget(btn)
        act.addStretch(1)
        self.sidebar_expand_btn = QToolButton()
        self.sidebar_expand_btn.setObjectName("Activity")
        self.sidebar_expand_btn.setText("»")
        self.sidebar_expand_btn.setToolTip("展开导航栏（Ctrl+B）")
        self.sidebar_expand_btn.clicked.connect(self._expand_sidebar)
        self.sidebar_expand_btn.setVisible(False)
        act.addWidget(self.sidebar_expand_btn)
        settings_btn = QToolButton()
        settings_btn.setObjectName("Activity")
        settings_btn.setText("⚙")
        settings_btn.setToolTip("设置")
        settings_btn.clicked.connect(lambda: self.switch_page(6))
        act.addWidget(settings_btn)
        row.addWidget(activity)

        self.sidebar_nav = QFrame()
        self.sidebar_nav.setObjectName("Sidebar")
        side = self.sidebar_nav
        box = QVBoxLayout(side)
        box.setContentsMargins(12, 16, 10, 12)
        box.setSpacing(2)
        brand_row = QHBoxLayout()
        mark = QLabel("M")
        mark.setAlignment(Qt.AlignCenter)
        mark.setFixedSize(28, 28)
        mark.setStyleSheet(f"background:{ACCENT};color:#08131f;border-radius:6px;font-weight:900;")
        brand = QLabel("小模型")
        brand.setObjectName("SidebarBrand")
        brand_row.addWidget(mark)
        brand_row.addWidget(brand)
        brand_row.addStretch(1)
        self.sidebar_collapse_btn = QToolButton()
        self.sidebar_collapse_btn.setText("«")
        self.sidebar_collapse_btn.setToolTip("收起导航，仅保留图标栏（Ctrl+B）")
        self.sidebar_collapse_btn.setCursor(Qt.PointingHandCursor)
        self.sidebar_collapse_btn.clicked.connect(self._collapse_sidebar)
        brand_row.addWidget(self.sidebar_collapse_btn)
        box.addLayout(brand_row)
        sub = QLabel("LOCAL AI WORKSPACE")
        sub.setObjectName("SidebarSub")
        sub.setContentsMargins(1, 1, 0, 12)
        box.addWidget(sub)
        self.nav_buttons = [None] * 16

        def add_nav(index, text, layout=None):
            btn = QPushButton(text)
            btn.setObjectName("Nav")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, n=index: self.switch_page(n))
            self.nav_buttons[index] = btn
            (layout or box).addWidget(btn)
            return btn

        for index, text in ((0, "对话"), (8, "群聊"), (1, "训练 · 细胞"),
                            (11, "记忆归档"), (10, "模型训练")):
            add_nav(index, text)
        self.nav_more_btn = QToolButton()
        self.nav_more_btn.setText("更多工具 ▸")
        self.nav_more_btn.setObjectName("Ghost")
        self.nav_more_btn.setCursor(Qt.PointingHandCursor)
        self.nav_more_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.nav_more_btn.clicked.connect(self._toggle_more_tools)
        box.addWidget(self.nav_more_btn)
        self.nav_more_box = QWidget()
        more_lay = QVBoxLayout(self.nav_more_box)
        more_lay.setContentsMargins(0, 0, 0, 0)
        more_lay.setSpacing(4)
        box.addWidget(self.nav_more_box)
        for index, text in ((13, "实战工作台"), (14, "开发者工作台"), (5, "知识库"),
                            (12, "EVA 训练手册"), (2, "记忆 / 借阅"), (3, "运行记录"),
                            (4, "产物与档案"), (9, "浏览器"), (7, "接口测量")):
            add_nav(index, text, more_lay)
        self.nav_more_box.setVisible(False)
        self._more_tools_open = False
        box.addStretch(1)
        self.group_badge = QLabel("群聊 · 0 位启用")
        self.group_badge.setObjectName("Muted")
        self.browser_badge = QLabel("浏览器 · 内嵌")
        self.browser_badge.setObjectName("Muted")
        self.group_badge.setContentsMargins(8, 3, 0, 0)
        self.browser_badge.setContentsMargins(8, 3, 0, 0)
        box.addWidget(self.group_badge)
        box.addWidget(self.browser_badge)
        self.bus_state = QLabel("正在连接本机服务…")
        self.bus_state.setWordWrap(True)
        self.bus_state.setContentsMargins(8, 7, 0, 0)
        self.bus_state.setStyleSheet(f"color: {MUTED}; font-weight: 600;")
        self.bus_ev = QLabel("细胞会话 —")
        self.bus_ev.setObjectName("Muted")
        self.bus_ev.setWordWrap(True)
        self.bus_ev.setContentsMargins(8, 0, 0, 4)
        self.latency_badge = QPushButton("接口耗时 —")
        self.latency_badge.setObjectName("Ghost")
        self.latency_badge.setToolTip("本机到总线的请求耗时；点击查看测量详情")
        self.latency_badge.clicked.connect(lambda: self.switch_page(7))
        self.start_bus_btn = QPushButton("重连本机服务")
        self.start_bus_btn.setObjectName("Ghost")
        self.start_bus_btn.clicked.connect(self.start_bus)
        box.addWidget(self.bus_state)
        box.addWidget(self.bus_ev)
        box.addWidget(self.latency_badge)
        box.addWidget(self.start_bus_btn)
        row.addWidget(side, 1)
        self.nav_buttons[0].setChecked(True)
        self.activity_buttons["chat"].setChecked(True)
        return wrap

    def _activate_activity(self, key, page):
        self.switch_page(page)

    def _build_editor_bar(self):
        bar = QFrame()
        bar.setObjectName("EditorBar")
        bar.setFixedHeight(43)
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 0, 10, 0)
        row.setSpacing(0)
        self.editor_tab = QLabel("  对话")
        self.editor_tab.setObjectName("EditorTab")
        row.addWidget(self.editor_tab)
        row.addStretch(1)
        self.editor_path = QLabel("XiaoMoXing / 本地工作台")
        self.editor_path.setObjectName("EditorPath")
        row.addWidget(self.editor_path)
        row.addSpacing(14)
        sidebar_action = QAction("切换侧栏 / 图标栏", self)
        sidebar_action.setShortcut("Ctrl+B")
        sidebar_action.triggered.connect(self._toggle_sidebar)
        self.addAction(sidebar_action)
        self.action_sidebar_toggle = sidebar_action
        output_action = QAction("显示或隐藏底部产出", self)
        output_action.setShortcut("Ctrl+J")
        output_action.triggered.connect(self._toggle_output)
        self.addAction(output_action)
        self.action_output_toggle = output_action
        for text, tip, slot in (
                ("☰ 侧栏", "收起为图标栏 / 展开导航（Ctrl+B）；视图菜单可完全隐藏", self._toggle_sidebar),
                ("▤ 产出", "显示或隐藏底部执行产出（Ctrl+J）", self._toggle_output),
                ("⌘ 开发", "打开开发者工作台（Ctrl+Shift+D）", lambda: self.switch_page(14)),
                ("AI 工作栏", "显示或隐藏右侧 AI 工作栏（Ctrl+Alt+B）", self._toggle_assistant)):
            btn = QToolButton()
            btn.setText(text)
            btn.setToolTip(tip)
            btn.clicked.connect(slot)
            row.addWidget(btn)
        return bar

    def _build_status_bar(self):
        bar = QFrame()
        bar.setObjectName("StatusBar")
        bar.setFixedHeight(25)
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.status_bus_text = QLabel("◌ 正在连接本机总线")
        self.status_bus_text.setObjectName("StatusText")
        row.addWidget(self.status_bus_text)
        self.status_job_text = QLabel("就绪")
        self.status_job_text.setObjectName("StatusText")
        row.addWidget(self.status_job_text)
        row.addStretch(1)
        status_local = QLabel("本地优先 · 无后台上传 · 手动执行")
        status_local.setObjectName("StatusText")
        row.addWidget(status_local)
        return bar

    def _toggle_assistant(self):
        self._set_panel_visible("assistant", self.assistant_panel.isHidden())

    def _toggle_sidebar(self):
        if self.sidebar_panel.isHidden():
            self._set_panel_visible("sidebar", True)
            if self._sidebar_collapsed:
                self._expand_sidebar()
        elif self._sidebar_collapsed:
            self._expand_sidebar()
        else:
            self._collapse_sidebar()

    def _collapse_sidebar(self):
        if not self._sidebar_collapsed and self.sidebar_panel.width() > 60:
            self._sidebar_expanded_width = max(220, min(480, self.sidebar_panel.width()))
        self._sidebar_collapsed = True
        self.sidebar_nav.setVisible(False)
        self.sidebar_expand_btn.setVisible(True)
        self.sidebar_panel.setMinimumWidth(48)
        self.sidebar_panel.setMaximumWidth(48)
        self.main_splitter.setSizes([48, max(600, self.width() - 48)])
        self._set_panel_visible("sidebar", True)
        self.settings.setValue("layout/sidebar_collapsed", True)

    def _expand_sidebar(self):
        width = max(220, min(480, int(self._sidebar_expanded_width or 264)))
        self._sidebar_collapsed = False
        self.sidebar_panel.setMinimumWidth(220)
        self.sidebar_panel.setMaximumWidth(480)
        self.sidebar_nav.setVisible(True)
        self.sidebar_expand_btn.setVisible(False)
        self.main_splitter.setSizes([width, max(600, self.width() - width)])
        self._set_panel_visible("sidebar", True)
        self.settings.setValue("layout/sidebar_collapsed", False)

    def _toggle_output(self):
        if not self.output_panel.isHidden() and self._output_expanded:
            self._restore_output_size()
        self._set_panel_visible("output", self.output_panel.isHidden())

    def _toggle_output_expanded(self):
        if self._output_expanded:
            self._restore_output_size()
        else:
            self._expand_output()

    def _expand_output(self):
        if self.output_panel.isHidden():
            self._set_panel_visible("output", True)
        sizes = self.workspace_splitter.sizes()
        if sizes and sizes[-1] > 80:
            self._output_restore_sizes = list(sizes)
        total = max(500, self.workspace_splitter.height())
        self.output_panel.setMaximumHeight(16777215)
        # 复杂页面的最小内容高度仍可能限制 84% 分配；扩张时直接隐藏
        # 上方工作区，让产出获得完整高度，而不是停在“假最大化”。
        self.center_splitter.setVisible(False)
        self.workspace_splitter.setSizes([0, total])
        self._output_expanded = True
        if hasattr(self, "output_expand_btn"):
            self.output_expand_btn.setText("复原")
            self.output_expand_btn.setToolTip("恢复底部产出原高度")
        self.settings.setValue("layout/output_expanded", True)

    def _restore_output_size(self):
        self.output_panel.setMaximumHeight(16777215)
        self.center_splitter.setVisible(True)
        sizes = self._output_restore_sizes or self._output_normal_sizes
        total = max(400, self.workspace_splitter.height())
        if sum(sizes) <= 0:
            sizes = [int(total * 0.72), int(total * 0.28)]
        self.workspace_splitter.setSizes(sizes)
        self._output_expanded = False
        self._output_restore_sizes = None
        if hasattr(self, "output_expand_btn"):
            self.output_expand_btn.setText("扩张")
            self.output_expand_btn.setToolTip("把底部产出扩大到大部分工作区")
        self.settings.setValue("layout/output_expanded", False)

    def _set_panel_visible(self, name, visible, persist=True):
        widget = {"sidebar": self.sidebar_panel, "assistant": self.assistant_panel,
                  "output": self.output_panel}[name]
        if name == "output" and not visible and getattr(self, "_output_expanded", False):
            self.center_splitter.setVisible(True)
            self._output_expanded = False
            if hasattr(self, "output_expand_btn"):
                self.output_expand_btn.setText("扩张")
        widget.setVisible(bool(visible))
        action = getattr(self, f"action_{name}", None)
        if action is not None:
            action.blockSignals(True)
            action.setChecked(bool(visible))
            action.blockSignals(False)
        if name == "output" and visible and not self._output_expanded:
            sizes = self.workspace_splitter.sizes()
            if len(sizes) < 2 or sizes[-1] < 96:
                total = max(500, self.workspace_splitter.height())
                normal = self._output_normal_sizes or [int(total * 0.72), int(total * 0.28)]
                self.workspace_splitter.setSizes(normal)
        if persist:
            self.settings.setValue("layout/" + name, bool(visible))
            self._save_workspace_layout()

    def _build_view_menu(self):
        menu = self.menuBar().addMenu("视图")
        specs = (("sidebar", "显示左侧栏（含图标栏）", "", "layout/sidebar", True, self._toggle_sidebar),
                 ("assistant", "显示右侧 AI 工作栏", "Ctrl+Alt+B", "layout/assistant", True, self._toggle_assistant),
                 ("output", "显示底部执行产出", "", "layout/output", False, self._toggle_output))
        for name, text, shortcut, key, default, toggle in specs:
            action = QAction(text, self)
            action.setShortcut(shortcut)
            action.setCheckable(True)
            action.setChecked(self.settings.value(key, default, bool))
            action.toggled.connect(lambda checked, n=name: self._set_panel_visible(n, checked))
            menu.addAction(action)
            setattr(self, "action_" + name, action)
        menu.addSeparator()
        open_dev_action = QAction("打开开发者工作台", self)
        open_dev_action.setShortcut("Ctrl+Shift+D")
        open_dev_action.triggered.connect(self._open_developer_workbench)
        menu.addAction(open_dev_action)
        self.action_open_developer = open_dev_action
        dev_action = QAction("开发者模式（显示开发者入口）", self)
        dev_action.setCheckable(True)
        dev_action.setChecked(self.settings.value("developer/mode", True, bool))
        dev_action.toggled.connect(self._set_developer_mode)
        menu.addAction(dev_action)
        self.action_developer_mode = dev_action
        trace_action = QAction("记录请求 / 工具 / 产出详情", self)
        trace_action.setCheckable(True)
        trace_action.setChecked(self.settings.value("developer/trace", True, bool))
        trace_action.toggled.connect(self._set_trace_recording)
        menu.addAction(trace_action)
        self.action_trace_recording = trace_action
        menu.addSeparator()
        reset = QAction("重置面板布局", self)
        reset.triggered.connect(self._reset_workspace_layout)
        menu.addAction(reset)

    def _open_developer_workbench(self):
        self.action_developer_mode.setChecked(True)
        self.switch_page(14)

    def _set_developer_mode(self, enabled):
        self.dev_mode = bool(enabled)
        self.settings.setValue("developer/mode", self.dev_mode)
        if hasattr(self, "nav_buttons") and len(self.nav_buttons) > 14 and self.nav_buttons[14]:
            self.nav_buttons[14].setVisible(self.dev_mode)
        if hasattr(self, "activity_buttons") and "developer" in self.activity_buttons:
            self.activity_buttons["developer"].setVisible(self.dev_mode)
        if not self.dev_mode and self.stack.currentIndex() == 14:
            self.switch_page(13)

    def _set_trace_recording(self, enabled):
        self.settings.setValue("developer/trace", bool(enabled))
        work_trace.set_enabled(bool(enabled))
        if hasattr(self, "trace_record_label"):
            self.trace_record_label.setText("记录中" if enabled else "已暂停")
        if hasattr(self, "output_console"):
            self.output_console.appendPlainText(
                "[观测] 请求/工具详情记录已" + ("开启" if enabled else "暂停"))

    def _save_workspace_layout(self):
        if not hasattr(self, "main_splitter"):
            return
        if not self._sidebar_collapsed and self.sidebar_nav.isVisible() and self.sidebar_panel.width() > 60:
            self._sidebar_expanded_width = self.sidebar_panel.width()
        if not self._output_expanded and not self.output_panel.isHidden():
            sizes = self.workspace_splitter.sizes()
            if len(sizes) == 2 and sizes[-1] >= 96:
                self._output_normal_sizes = sizes
        self.settings.setValue("layout/sidebar_expanded_width", self._sidebar_expanded_width)
        self.settings.setValue("layout/sidebar_collapsed", self._sidebar_collapsed)
        self.settings.setValue("layout/output_normal_sizes", self._output_normal_sizes)
        self.settings.setValue("layout/main_state", self.main_splitter.saveState())
        self.settings.setValue("layout/center_state", self.center_splitter.saveState())
        self.settings.setValue("layout/workspace_state", self.workspace_splitter.saveState())

    def _restore_workspace_layout(self):
        self._sidebar_expanded_width = int(self.settings.value(
            "layout/sidebar_expanded_width", 264, int) or 264)
        saved_output = self.settings.value("layout/output_normal_sizes")
        if isinstance(saved_output, (list, tuple)) and len(saved_output) == 2:
            try:
                self._output_normal_sizes = [max(120, int(saved_output[0])),
                                              max(96, int(saved_output[1]))]
            except (TypeError, ValueError):
                pass
        self.main_splitter.setSizes([self._sidebar_expanded_width, 1220])
        self.center_splitter.setSizes([1080, 356])
        self.workspace_splitter.setSizes(self._output_normal_sizes)
        for name, splitter in (("main", self.main_splitter), ("center", self.center_splitter),
                               ("workspace", self.workspace_splitter)):
            state = self.settings.value(f"layout/{name}_state")
            if state:
                try:
                    splitter.restoreState(state)
                except Exception:
                    pass
        sidebar_visible = self.settings.value("layout/sidebar", True, bool)
        for name, default in (("sidebar", True), ("assistant", True), ("output", False)):
            visible = self.settings.value("layout/" + name, default, bool)
            self._set_panel_visible(name, visible, persist=False)
        if self.settings.value("layout/sidebar_collapsed", False, bool):
            self._collapse_sidebar()
        else:
            self._expand_sidebar()
        if not sidebar_visible:
            self._set_panel_visible("sidebar", False, persist=False)
        if self.output_panel.isVisible() and self.settings.value("layout/output_expanded", False, bool):
            QTimer.singleShot(0, self._expand_output)
        self._set_developer_mode(self.settings.value("developer/mode", True, bool))
        self.action_developer_mode.setChecked(self.dev_mode)
        self._set_trace_recording(self.settings.value("developer/trace", True, bool))
        self.action_trace_recording.setChecked(work_trace.enabled())

    def _on_output_splitter_moved(self, _pos, _index):
        sizes = self.workspace_splitter.sizes()
        if len(sizes) == 2 and sizes[-1] >= 96:
            if sizes[-1] < int(max(200, self.workspace_splitter.height() * 0.65)):
                self._output_expanded = False
                if hasattr(self, "output_expand_btn"):
                    self.output_expand_btn.setText("扩张")
                self.settings.setValue("layout/output_expanded", False)
            if not self._output_expanded:
                self._output_normal_sizes = sizes

    def _reset_workspace_layout(self):
        self._sidebar_expanded_width = 264
        self._output_normal_sizes = [700, 210]
        self._output_restore_sizes = None
        self._output_expanded = False
        self.main_splitter.setSizes([264, 1220])
        self.center_splitter.setSizes([1080, 356])
        self.workspace_splitter.setSizes([700, 210])
        self._expand_sidebar()
        for name in ("sidebar", "assistant"):
            self._set_panel_visible(name, True)
        self._set_panel_visible("output", False)
        if hasattr(self, "output_expand_btn"):
            self.output_expand_btn.setText("扩张")
        self.settings.setValue("layout/sidebar_collapsed", False)
        self.settings.setValue("layout/output_expanded", False)
        self.settings.remove("layout/main_state")
        self.settings.remove("layout/center_state")
        self.settings.remove("layout/workspace_state")

    def _toggle_more_tools(self):
        self._more_tools_open = not getattr(self, "_more_tools_open", False)
        self.nav_more_box.setVisible(self._more_tools_open)
        self.nav_more_btn.setText("收起工具 ▾" if self._more_tools_open else "更多工具 ▸")

    def switch_page(self, index):
        self._hide_drag_overlay()
        if getattr(self, "_output_expanded", False):
            self._restore_output_size()
        btn = self.nav_buttons[index] if 0 <= index < len(self.nav_buttons) else None
        if btn is not None and getattr(self, "nav_more_box", None) is not None \
                and self.nav_more_box.isAncestorOf(btn) and not getattr(self, "_more_tools_open", False):
            self._toggle_more_tools()
        self.stack.setCurrentIndex(index)
        self.editor_tab.setText("  " + self.PAGE_TITLES.get(index, "工作台"))
        for i, btn in enumerate(self.nav_buttons):
            if btn is not None:
                btn.setChecked(i == index)
        activity_map = {0: "chat", 8: "sources", 5: "knowledge", 11: "archive",
                        10: "training", 12: "handbook", 13: "work", 14: "developer"}
        for key, btn in getattr(self, "activity_buttons", {}).items():
            btn.setChecked(activity_map.get(index) == key)
        if index == 13 and hasattr(self, "refresh_workbench"):
            self.refresh_workbench()
        if index == 3:
            self.refresh_runs()
        elif index == 4:
            self.refresh_artifacts()
        elif index == 11 and hasattr(self, "refresh_archive"):
            self.refresh_archive()
        elif index == 12 and hasattr(self, "on_eva_page_shown"):
            self.on_eva_page_shown()
        elif index == 7:
            self.refresh_latency()
        elif index == 8:
            self.refresh_group_members()
        elif index == 9:
            self.browser_badge.setText("浏览器 · 可用" if WEBENGINE_AVAILABLE else "浏览器 · 缺组件")
        elif index == 10 and hasattr(self, "refresh_training"):
            self.refresh_training()
        elif index == 14 and hasattr(self, "_refresh_developer_page"):
            self._refresh_developer_page()

    # ---------- 底部执行产出 + 开发者观测 ----------
    def _build_output_panel(self):
        panel = QFrame()
        panel.setObjectName("OutputPanel")
        panel.setMinimumHeight(96)
        panel.setMaximumHeight(16777215)
        box = QVBoxLayout(panel)
        box.setContentsMargins(10, 5, 10, 6)
        box.setSpacing(4)
        row = QHBoxLayout()
        title = QLabel("执行产出 / OUTPUT")
        title.setObjectName("OutputTitle")
        row.addWidget(title)
        self.trace_record_label = QLabel("记录中")
        self.trace_record_label.setObjectName("OutputMeta")
        row.addWidget(self.trace_record_label)
        self.output_count_label = QLabel("0 条事件")
        self.output_count_label.setObjectName("OutputMeta")
        row.addWidget(self.output_count_label)
        row.addStretch(1)
        self.output_filter = QComboBox()
        self.output_filter.addItem("全部", "all")
        self.output_filter.addItem("模型请求/响应", "model")
        self.output_filter.addItem("工具调用", "tool")
        self.output_filter.addItem("实际产出", "output")
        self.output_filter.currentIndexChanged.connect(lambda: self._refresh_output_console())
        row.addWidget(self.output_filter)
        for text, slot in (("开发者详情", lambda: self.switch_page(14)),
                          ("清空", self._clear_trace_events),
                          ("导出 JSON", self._export_trace_events),
                          ("扩张", self._toggle_output_expanded),
                          ("隐藏", self._toggle_output)):
            btn = QPushButton(text)
            btn.setObjectName("Ghost")
            btn.clicked.connect(slot)
            row.addWidget(btn)
            if text == "扩张":
                self.output_expand_btn = btn
                btn.setToolTip("把底部产出扩大到大部分工作区")
            elif text == "隐藏":
                btn.setToolTip("隐藏底部产出（Ctrl+J）")
        box.addLayout(row)
        self.output_console = QPlainTextEdit()
        self.output_console.setObjectName("OutputConsole")
        self.output_console.setReadOnly(True)
        self.output_console.setMaximumBlockCount(2500)
        self.output_console.setPlaceholderText(
            "这里持续显示请求、工具、异常和实际产出。Ctrl+J 展开/收起；完整 JSON 请进开发者工作台。")
        box.addWidget(self.output_console, 1)
        return panel

    def _build_developer_workbench(self):
        page, root = self._page(
            "开发者工作台",
            "AI 观测、手动代码运行与应用工坊。普通对话不能写项目；只有点击“AI 构建并运行”后才授权当前项目。")
        self.dev_tabs = QTabWidget()
        ai_tab = QWidget()
        ai_layout = QVBoxLayout(ai_tab)
        ai_layout.setContentsMargins(0, 6, 0, 0)
        self.dev_tabs.addTab(ai_tab, "AI 观测")
        code_tab = self._build_code_artifact_tab()
        self.dev_tabs.addTab(code_tab, "代码 / 产物")
        studio_tab = self._build_app_studio_tab()
        self.dev_tabs.addTab(studio_tab, "应用工坊")
        root.addWidget(self.dev_tabs, 1)
        run_card = QFrame()
        run_card.setObjectName("Card")
        form = QVBoxLayout(run_card)
        form.setContentsMargins(13, 11, 13, 11)
        top = QHBoxLayout()
        top.addWidget(_label("执行成员", "SectionTitle"))
        self.dev_member = QComboBox()
        self.dev_member.setMinimumWidth(310)
        top.addWidget(self.dev_member)
        self.dev_send_btn = QPushButton("发送并观察")
        self.dev_send_btn.setObjectName("Primary")
        self.dev_send_btn.clicked.connect(self._dev_send)
        top.addWidget(self.dev_send_btn)
        self.dev_stop_btn = QPushButton("停止")
        self.dev_stop_btn.setEnabled(False)
        self.dev_stop_btn.clicked.connect(self._dev_stop)
        top.addWidget(self.dev_stop_btn)
        self.dev_status = QLabel("就绪 · 每次短语独立执行，不携带右侧助手上下文")
        self.dev_status.setObjectName("Muted")
        top.addWidget(self.dev_status, 1)
        form.addLayout(top)
        self.dev_input = QPlainTextEdit()
        self.dev_input.setObjectName("GroupInput")
        self.dev_input.setPlaceholderText("输入短语，例如：查 naked_acc 病历并给出来源；Ctrl+Enter 发送")
        self.dev_input.setMaximumHeight(72)
        form.addWidget(self.dev_input)
        ai_layout.addWidget(run_card)

        tools = QHBoxLayout()
        tools.addWidget(_label("事件时间线", "SectionTitle"))
        self.dev_filter = QComboBox()
        for text, value in (("全部事件", "all"), ("模型", "model"), ("工具", "tool"),
                            ("运行", "run"), ("实际产出", "output")):
            self.dev_filter.addItem(text, value)
        self.dev_filter.currentIndexChanged.connect(self._refresh_trace_table)
        tools.addWidget(self.dev_filter)
        self.dev_follow = QCheckBox("跟随最新事件")
        self.dev_follow.setChecked(True)
        tools.addWidget(self.dev_follow)
        tools.addStretch(1)
        for text, slot in (("清空事件", self._clear_trace_events),
                           ("导出观测 JSON", self._export_trace_events)):
            btn = QPushButton(text)
            btn.setObjectName("Ghost")
            btn.clicked.connect(slot)
            tools.addWidget(btn)
        ai_layout.addLayout(tools)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        self.dev_event_table = QTableWidget(0, 6)
        self.dev_event_table.setObjectName("DevEventTable")
        self.dev_event_table.setHorizontalHeaderLabels(["时间", "类型", "阶段", "名称", "摘要", "耗时"])
        self.dev_event_table.verticalHeader().setVisible(False)
        self.dev_event_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.dev_event_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.dev_event_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.dev_event_table.itemSelectionChanged.connect(self._show_trace_event)
        header = self.dev_event_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        splitter.addWidget(self.dev_event_table)

        self.dev_detail_tabs = QTabWidget()
        self.dev_json = QPlainTextEdit()
        self.dev_json.setObjectName("DevJson")
        self.dev_json.setReadOnly(True)
        self.dev_detail_tabs.addTab(self.dev_json, "请求 / 工具 JSON")
        self.dev_output = QTextBrowser()
        self.dev_output.setObjectName("DevOutput")
        self.dev_output.setOpenExternalLinks(False)
        self.dev_detail_tabs.addTab(self.dev_output, "实际产出")
        self.dev_reasoning = QPlainTextEdit()
        self.dev_reasoning.setObjectName("DevJson")
        self.dev_reasoning.setReadOnly(True)
        self.dev_reasoning.setPlaceholderText(
            "只有 API 明确返回 reasoning_content / reasoning 时才显示；未返回即无法查看。"
            "程序不会把工具日志或状态文字伪装成模型思考。")
        self.dev_detail_tabs.addTab(self.dev_reasoning, "API 推理（若返回）")
        splitter.addWidget(self.dev_detail_tabs)
        splitter.setSizes([720, 620])
        ai_layout.addWidget(splitter, 1)

        self.dev_cancel = None
        self.dev_running = False
        self.dev_generation = 0
        self._dev_refresh_members()
        self.dev_input.installEventFilter(self)

    def _build_code_artifact_tab(self):
        widget = QWidget()
        outer = QVBoxLayout(widget)
        outer.setContentsMargins(0, 8, 0, 0)
        outer.setSpacing(7)
        warning = _label(
            "手动执行本机 Python，不是安全沙箱：代码拥有当前用户权限，可访问本机文件和网络。"
            "仅运行你看得懂且信任的代码；模型没有自动执行权限。子进程工作目录是本次运行目录。", "Muted")
        outer.addWidget(warning)

        toolbar = QHBoxLayout()
        toolbar.addWidget(_label("Python", "SectionTitle"))
        saved_python = self.settings.value("developer/python", "", str) if hasattr(self, "settings") else ""
        self.code_python_edit = QLineEdit(saved_python or dev_code.portable_python())
        self.code_python_edit.setMinimumWidth(250)
        self.code_python_edit.setPlaceholderText("选择 python.exe / python3；免 Python 包通常已自动识别")
        toolbar.addWidget(self.code_python_edit, 1)
        choose_python = QPushButton("选择 Python")
        choose_python.setObjectName("Ghost")
        choose_python.clicked.connect(self._code_choose_python)
        toolbar.addWidget(choose_python)
        self.code_run_btn = QPushButton("运行代码  Ctrl+Enter")
        self.code_run_btn.setObjectName("Primary")
        self.code_run_btn.clicked.connect(self._run_dev_code)
        toolbar.addWidget(self.code_run_btn)
        self.code_stop_btn = QPushButton("停止")
        self.code_stop_btn.setEnabled(False)
        self.code_stop_btn.clicked.connect(self._stop_dev_code)
        toolbar.addWidget(self.code_stop_btn)
        self.code_status = QLabel("就绪")
        self.code_status.setObjectName("Muted")
        toolbar.addWidget(self.code_status, 1)
        outer.addLayout(toolbar)

        self.code_run_selector = QComboBox()
        self.code_run_selector.setMinimumWidth(210)
        self.code_run_selector.currentIndexChanged.connect(self._code_history_selected)
        self.code_run_dir_label = QLabel("")
        self.code_run_dir_label.setObjectName("Muted")
        history_row = QHBoxLayout()
        history_row.addWidget(_label("运行记录", "SectionTitle"))
        history_row.addWidget(self.code_run_selector)
        history_row.addWidget(self.code_run_dir_label, 1)
        for text, slot in (("新建运行", self._code_new_run), ("刷新产物", self._refresh_code_artifacts),
                           ("打开运行目录", self._open_code_run_dir),
                           ("填入示例", self._load_code_example)):
            btn = QPushButton(text)
            btn.setObjectName("Ghost")
            btn.clicked.connect(slot)
            history_row.addWidget(btn)
        outer.addLayout(history_row)

        self.code_splitter = QSplitter(Qt.Horizontal)
        self.code_splitter.setChildrenCollapsible(False)
        left = QSplitter(Qt.Vertical)
        self.code_editor = QPlainTextEdit()
        self.code_editor.setObjectName("CodeEditor")
        font = QFont("Consolas", 10)
        font.setStyleHint(QFont.Monospace)
        self.code_editor.setFont(font)
        self.code_editor.setPlaceholderText("在这里输入 Python 代码…")
        left.addWidget(self.code_editor)
        self.code_console = QPlainTextEdit()
        self.code_console.setObjectName("OutputConsole")
        self.code_console.setReadOnly(True)
        self.code_console.setMaximumBlockCount(5000)
        self.code_console.setPlaceholderText("stdout / stderr / 退出码")
        self.code_console.setMinimumHeight(110)
        left.addWidget(self.code_console)
        left.setSizes([430, 170])
        self.code_splitter.addWidget(left)

        right = QSplitter(Qt.Vertical)
        self.code_artifact_table = QTableWidget(0, 3)
        self.code_artifact_table.setObjectName("DevEventTable")
        self.code_artifact_table.setHorizontalHeaderLabels(["产物", "类型", "大小"])
        self.code_artifact_table.verticalHeader().setVisible(False)
        self.code_artifact_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.code_artifact_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.code_artifact_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.code_artifact_table.itemSelectionChanged.connect(self._preview_selected_artifact)
        ah = self.code_artifact_table.horizontalHeader()
        ah.setSectionResizeMode(0, QHeaderView.Stretch)
        ah.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        ah.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        right.addWidget(self.code_artifact_table)

        preview_bar = QHBoxLayout()
        preview_bar.addWidget(_label("产物预览", "SectionTitle"))
        self.code_preview_name = QLabel("选择右侧文件")
        self.code_preview_name.setObjectName("Muted")
        preview_bar.addWidget(self.code_preview_name, 1)
        for text, slot in (("打开文件", self._open_code_artifact),
                           ("在文件夹中显示", self._open_code_artifact_folder),
                           ("另存为…", self._save_code_artifact_as)):
            btn = QPushButton(text)
            btn.setObjectName("Ghost")
            btn.clicked.connect(slot)
            preview_bar.addWidget(btn)
        preview_widget = QWidget()
        preview_layout = QVBoxLayout(preview_widget)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.setSpacing(4)
        preview_layout.addLayout(preview_bar)
        self.code_preview_stack = QStackedWidget()
        self.code_preview_text = QPlainTextEdit()
        self.code_preview_text.setObjectName("DevJson")
        self.code_preview_text.setReadOnly(True)
        self.code_preview_stack.addWidget(self.code_preview_text)
        self.code_preview_browser = QTextBrowser()
        self.code_preview_browser.setObjectName("DevOutput")
        self.code_preview_browser.setOpenExternalLinks(False)
        self.code_preview_stack.addWidget(self.code_preview_browser)
        self.code_preview_image = QLabel("图片预览")
        self.code_preview_image.setAlignment(Qt.AlignCenter)
        self.code_preview_image.setMinimumSize(300, 240)
        self.code_preview_image.setStyleSheet("background:#080f15; color:#7f93a6;")
        self.code_preview_scroll = QScrollArea()
        self.code_preview_scroll.setWidgetResizable(True)
        self.code_preview_scroll.setWidget(self.code_preview_image)
        self.code_preview_stack.addWidget(self.code_preview_scroll)
        self.code_preview_table = QTableWidget(0, 0)
        self.code_preview_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.code_preview_table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.code_preview_stack.addWidget(self.code_preview_table)
        preview_layout.addWidget(self.code_preview_stack, 1)
        right.addWidget(preview_widget)
        right.setSizes([190, 480])
        self.code_splitter.addWidget(right)
        self.code_splitter.setSizes([720, 680])
        outer.addWidget(self.code_splitter, 1)

        self.code_process = None
        self.code_output_bridge = _CodeOutputBridge(self)
        self.code_output_bridge.line.connect(self._append_code_output)
        self.code_output_bridge.finished.connect(self._dev_code_finished)
        self.code_reader_thread = None
        self.code_run = None
        self.code_started = 0.0
        self.code_log_handle = None
        self.code_artifact_rows = []
        self.code_current_artifact = None
        self.code_image_pixmap = None
        self.code_runs = []
        self._code_load_history()
        if not self.code_run:
            self._code_new_run()
        self.code_editor.installEventFilter(self)
        return widget

    # ---------- 应用工坊：项目、自动终端和运行画面 ----------
    def _build_app_studio_tab(self):
        widget = QWidget()
        outer = QVBoxLayout(widget)
        outer.setContentsMargins(0, 8, 0, 0)
        outer.setSpacing(7)
        top = QHBoxLayout()
        top.addWidget(_label("项目", "SectionTitle"))
        self.studio_app_selector = QComboBox()
        self.studio_app_selector.setMinimumWidth(230)
        self.studio_app_selector.currentIndexChanged.connect(self._studio_select_app)
        top.addWidget(self.studio_app_selector)
        top.addStretch(1)
        self.studio_run_btn = QPushButton("▶ 运行")
        self.studio_run_btn.setObjectName("Primary")
        self.studio_run_btn.clicked.connect(self._studio_run)
        top.addWidget(self.studio_run_btn)
        self.studio_reload_btn = QPushButton("刷新应用")
        self.studio_reload_btn.clicked.connect(self._studio_reload)
        top.addWidget(self.studio_reload_btn)
        self.studio_stop_btn = QPushButton("■ 停止")
        self.studio_stop_btn.setEnabled(False)
        self.studio_stop_btn.clicked.connect(self._studio_stop)
        top.addWidget(self.studio_stop_btn)
        outer.addLayout(top)

        create_row = QHBoxLayout()
        create_row.addWidget(_label("新建", "Muted"))
        for text, slot in (("HTML", self._studio_new_html),
                           ("Python", self._studio_new_python_console),
                           ("Python Web", self._studio_new_python),
                           ("桌面程序", self._studio_new_desktop),
                           ("打开目录", self._studio_open_dir)):
            btn = QPushButton(text)
            btn.setObjectName("Ghost")
            btn.clicked.connect(slot)
            create_row.addWidget(btn)
        create_row.addStretch(1)
        outer.addLayout(create_row)

        ai_row = QHBoxLayout()
        self.studio_ai_input = QLineEdit()
        self.studio_ai_input.setPlaceholderText("告诉模型要做什么程序，例如：做一个带增删和统计的待办清单")
        self.studio_ai_input.returnPressed.connect(self._studio_ai_build)
        ai_row.addWidget(self.studio_ai_input, 1)
        self.studio_ai_member = QComboBox()
        self.studio_ai_member.setMinimumWidth(210)
        ai_row.addWidget(self.studio_ai_member)
        self.studio_ai_btn = QPushButton("AI 构建并运行")
        self.studio_ai_btn.setObjectName("Primary")
        self.studio_ai_btn.clicked.connect(self._studio_ai_build)
        ai_row.addWidget(self.studio_ai_btn)
        self.studio_ai_stop = QPushButton("停止 AI")
        self.studio_ai_stop.setEnabled(False)
        self.studio_ai_stop.clicked.connect(self._studio_ai_stop)
        ai_row.addWidget(self.studio_ai_stop)
        outer.addLayout(ai_row)
        self.studio_status = QLabel("选择或新建应用；运行后终端自动弹出，Web 界面直接显示在这里。")
        self.studio_status.setObjectName("Muted")
        self.studio_status.setWordWrap(True)
        outer.addWidget(self.studio_status)

        self.studio_splitter = QSplitter(Qt.Horizontal)
        self.studio_splitter.setChildrenCollapsible(False)
        left_tabs = QTabWidget()
        self.studio_file_list = QListWidget()
        self.studio_file_list.setMinimumWidth(210)
        self.studio_file_list.itemClicked.connect(self._studio_file_clicked)
        left_tabs.addTab(self.studio_file_list, "项目文件")
        self.studio_artifact_list = QListWidget()
        self.studio_artifact_list.itemClicked.connect(self._studio_artifact_clicked)
        left_tabs.addTab(self.studio_artifact_list, "生成物")
        self.studio_left_tabs = left_tabs
        self.studio_splitter.addWidget(left_tabs)

        center = QSplitter(Qt.Vertical)
        self.studio_preview_stack = QStackedWidget()
        self.studio_preview_placeholder = QLabel(
            "AI 生成 Python / HTML 后会自动写入并运行。\n\n"
            "Python 结果看下方终端和“生成物”；HTML 页面显示在这里，无需 Node。")
        self.studio_preview_placeholder.setAlignment(Qt.AlignCenter)
        self.studio_preview_placeholder.setObjectName("Muted")
        self.studio_preview_stack.addWidget(self.studio_preview_placeholder)
        self.studio_browser = None
        self.studio_web = None
        self.studio_page = None
        self.studio_profile = None
        self.studio_web_tried = False
        self.studio_browser_error = "" if WEBENGINE_AVAILABLE else WEBENGINE_ERROR
        self.studio_no_browser_page = self._studio_no_browser_widget()
        self.studio_preview_stack.addWidget(self.studio_no_browser_page)
        center.addWidget(self.studio_preview_stack)

        terminal = QFrame()
        terminal_box = QVBoxLayout(terminal)
        terminal_box.setContentsMargins(4, 4, 4, 4)
        terminal_box.setSpacing(3)
        term_row = QHBoxLayout()
        term_row.addWidget(_label("运行终端", "OutputTitle"))
        self.studio_terminal_meta = QLabel("未运行")
        self.studio_terminal_meta.setObjectName("OutputMeta")
        term_row.addWidget(self.studio_terminal_meta)
        term_row.addStretch(1)
        for text, slot in (("清空显示", self._studio_clear_terminal),
                           ("在浏览器打开", self._studio_open_external),
                           ("打开产物", self._studio_open_artifacts)):
            btn = QPushButton(text)
            btn.setObjectName("Ghost")
            btn.clicked.connect(slot)
            term_row.addWidget(btn)
        terminal_box.addLayout(term_row)
        stdin_row = QHBoxLayout()
        stdin_row.addWidget(_label("标准输入", "Muted"))
        self.studio_stdin_edit = QLineEdit()
        self.studio_stdin_edit.setPlaceholderText("仅用于等待 input() 的控制台 Python；输入一行后回车")
        self.studio_stdin_edit.returnPressed.connect(self._studio_send_stdin)
        stdin_row.addWidget(self.studio_stdin_edit, 1)
        self.studio_stdin_btn = QPushButton("发送输入")
        self.studio_stdin_btn.setObjectName("Ghost")
        self.studio_stdin_btn.clicked.connect(self._studio_send_stdin)
        stdin_row.addWidget(self.studio_stdin_btn)
        terminal_box.addLayout(stdin_row)
        self.studio_terminal = QPlainTextEdit()
        self.studio_terminal.setObjectName("OutputConsole")
        self.studio_terminal.setReadOnly(True)
        self.studio_terminal.setMaximumBlockCount(5000)
        self.studio_terminal.setMinimumHeight(120)
        terminal_box.addWidget(self.studio_terminal)
        center.addWidget(terminal)
        center.setSizes([570, 210])
        self.studio_center_splitter = center
        self.studio_splitter.addWidget(center)
        self.studio_splitter.setSizes([260, 1100])
        outer.addWidget(self.studio_splitter, 1)

        self.studio_current = None
        self.studio_ai_running = False
        self.studio_ai_cancel = None
        self.studio_ai_generation = 0
        self.studio_last_url = ""
        self.studio_loaded_url = ""
        self.studio_last_kind = "none"
        self.studio_stop_requested = False
        self.studio_refresh_tick = 0
        self.studio_build_history = {}
        self.studio_terminal_auto = True
        self.studio_bridge = _StudioBridge(self)
        self.studio_bridge.changed.connect(self._studio_ai_ui_changed)
        self._studio_refresh_apps()
        self._studio_refresh_ai_members()
        self.studio_timer = QTimer(self)
        self.studio_timer.setInterval(450)
        self.studio_timer.timeout.connect(self._studio_poll)
        self.studio_timer.start()
        return widget

    def _studio_no_browser_widget(self):
        widget = QWidget()
        box = QVBoxLayout(widget)
        label = QLabel("当前运行环境没有 Qt WebEngine，无法内嵌显示。\n"
                        "仍可启动应用，然后点“在浏览器打开”。\n\n"
                        + getattr(self, "studio_browser_error", "WebEngine 不可用"))
        label.setObjectName("Muted"); label.setWordWrap(True)
        label.setAlignment(Qt.AlignCenter)
        box.addWidget(label)
        return widget

    def _studio_refresh_ai_members(self):
        if not hasattr(self, "studio_ai_member"):
            return
        current = self.studio_ai_member.currentData()
        self.studio_ai_member.clear()
        try:
            store = GroupStore()
            for raw in store.data.get("members", []):
                if raw.get("enabled", True) and raw.get("kind") == "external":
                    m = normalize_member(raw)
                    self.studio_ai_member.addItem(f"{m['name']} / {m['model']}", m["id"])
        except Exception:
            pass
        idx = self.studio_ai_member.findData(current)
        if idx >= 0:
            self.studio_ai_member.setCurrentIndex(idx)

    def _studio_refresh_apps(self, select_id=""):
        if not hasattr(self, "studio_app_selector"):
            return
        current = select_id or (self.studio_current or {}).get("id") or self.studio_app_selector.currentData()
        self.studio_app_selector.blockSignals(True)
        self.studio_app_selector.clear()
        self.studio_apps = app_studio.list_apps()
        for app in self.studio_apps:
            self.studio_app_selector.addItem(app["title"], app["id"])
        idx = self.studio_app_selector.findData(current)
        if idx < 0 and self.studio_apps:
            idx = 0
        self.studio_app_selector.setCurrentIndex(idx)
        self.studio_app_selector.blockSignals(False)
        if idx >= 0:
            self._studio_select_app(idx)
        else:
            self.studio_current = None
            self.studio_file_list.clear()

    def _studio_select_app(self, index):
        app_id = self.studio_app_selector.itemData(index) if index >= 0 else None
        if not app_id:
            return
        try:
            self.studio_current = app_studio.load_app(app_id)
        except Exception as exc:
            self.studio_status.setText("读取应用失败：" + str(exc)); return
        self.studio_last_url = ""
        self.studio_loaded_url = ""
        self.studio_last_kind = "none"
        self.studio_stop_requested = False
        self.studio_artifact_signature = None
        self.studio_terminal.clear()
        log_path = Path(self.studio_current["dir"]) / "console.log"
        if log_path.is_file():
            try:
                self.studio_terminal.setPlainText(
                    log_path.read_text(encoding="utf-8", errors="replace")[-30000:])
                self.studio_terminal.verticalScrollBar().setValue(
                    self.studio_terminal.verticalScrollBar().maximum())
            except OSError:
                pass
        self.studio_terminal_meta.setText("未运行")
        self._studio_show_idle_preview()
        self._studio_refresh_files()
        state = app_studio.status(app_id)
        if state.get("running"):
            self.studio_stop_btn.setEnabled(True)
            self.studio_run_btn.setEnabled(False)
            self.studio_last_kind = state.get("kind", "web")
            self.studio_last_url = state.get("url", "") if self.studio_last_kind == "web" else ""
            if self.studio_last_kind == "native":
                self._studio_show_native_preview()
            elif self.studio_last_kind == "console":
                self._studio_show_console_preview(state)
            elif state.get("ready") and self.studio_last_url:
                self._studio_load_url(self.studio_last_url)
            self._studio_poll()
        else:
            self.studio_stop_btn.setEnabled(False)
            self.studio_run_btn.setEnabled(True)
            if state.get("exit_code") is not None:
                self.studio_terminal_meta.setText(f"上次退出码 {state.get('exit_code')}")
        self.studio_status.setText(f"{self.studio_current['title']} · {self.studio_current['dir']}")

    def _studio_new_html(self):
        self._studio_create("html")

    def _studio_new_python_console(self):
        self._studio_create("python")

    def _studio_new_python(self):
        self._studio_create("python_web")

    def _studio_new_desktop(self):
        self._studio_create("desktop")

    def _studio_create(self, template):
        if getattr(self, "studio_ai_running", False):
            QMessageBox.information(self, "AI 正在构建", "请等待本轮结束或停止 AI 后再切换/新建项目。")
            return
        title, ok = QInputDialog.getText(self, "新建应用", "应用名称：", text="我的小工具")
        if not ok or not title.strip():
            return
        try:
            app = app_studio.create_app(title, template)
        except Exception as exc:
            QMessageBox.critical(self, "创建失败", str(exc)); return
        self._studio_refresh_apps(app["id"])
        self._studio_run()

    def _studio_refresh_files(self):
        if not self.studio_current:
            return
        current = None
        items = self.studio_file_list.selectedItems()
        if items:
            current = items[0].data(Qt.UserRole)
        self.studio_file_list.clear()
        try:
            result = app_studio.list_files(self.studio_current["id"])
        except Exception as exc:
            self.studio_status.setText("文件列表失败：" + str(exc)); return
        for row in result["files"]:
            item = QListWidgetItem(f"{row['path']}  ·  {self._format_bytes(row['size'])}")
            item.setData(Qt.UserRole, row["path"])
            item.setToolTip(row["path"])
            self.studio_file_list.addItem(item)
            if row["path"] == current:
                item.setSelected(True)
        self._studio_refresh_artifacts()

    def _studio_refresh_artifacts(self):
        if not hasattr(self, "studio_artifact_list") or not self.studio_current:
            return
        root = Path(self.studio_current["dir"])
        files = []
        for folder in (root / "产物", root):
            if not folder.is_dir():
                continue
            for path in folder.rglob("*") if folder.name == "产物" else folder.glob("*"):
                if not path.is_file() or path.name in ("app.json", "console.log", "代码.py"):
                    continue
                if folder == root and path.suffix.lower() in (".py", ".html", ".css", ".js", ".json"):
                    continue
                files.append(path)
        rows = []
        for path in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)[:100]:
            try:
                stat = path.stat()
            except OSError:
                continue
            rows.append((str(path), stat.st_size, int(stat.st_mtime_ns)))
        signature = tuple(rows)
        if signature == getattr(self, "studio_artifact_signature", None):
            return
        self.studio_artifact_signature = signature
        selected = None
        items = self.studio_artifact_list.selectedItems()
        if items:
            selected = items[0].data(Qt.UserRole)
        self.studio_artifact_list.clear()
        for path_text, size, _mtime in rows:
            path = Path(path_text)
            item = QListWidgetItem(path.name + "  ·  " + self._format_bytes(size))
            item.setToolTip(str(path))
            item.setData(Qt.UserRole, path_text)
            if path_text == selected:
                item.setSelected(True)
            self.studio_artifact_list.addItem(item)

    def _studio_build_artifact_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(8, 8, 8, 8)
        row = QHBoxLayout()
        back = QPushButton("← 返回应用")
        back.clicked.connect(self._studio_back_to_app)
        row.addWidget(back)
        self.studio_artifact_title = _label("生成物", "SectionTitle")
        self.studio_artifact_title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(self.studio_artifact_title, 1)
        open_btn = QPushButton("用系统程序打开")
        open_btn.clicked.connect(self._studio_open_current_artifact)
        row.addWidget(open_btn)
        box.addLayout(row)
        self.studio_artifact_browser = QTextBrowser()
        self.studio_artifact_browser.setOpenExternalLinks(False)
        self.studio_artifact_text = QPlainTextEdit()
        self.studio_artifact_text.setReadOnly(True)
        self.studio_artifact_image = QLabel()
        self.studio_artifact_image.setAlignment(Qt.AlignCenter)
        self.studio_artifact_scroll = QScrollArea()
        self.studio_artifact_scroll.setWidgetResizable(True)
        self.studio_artifact_scroll.setWidget(self.studio_artifact_image)
        self.studio_artifact_table = QTableWidget(0, 0)
        self.studio_artifact_stack = QStackedWidget()
        for widget in (self.studio_artifact_text, self.studio_artifact_browser,
                       self.studio_artifact_scroll, self.studio_artifact_table):
            self.studio_artifact_stack.addWidget(widget)
        box.addWidget(self.studio_artifact_stack, 1)
        self.studio_artifact_page = page
        self.studio_current_artifact = ""
        self.studio_preview_stack.addWidget(page)

    def _studio_open_current_artifact(self):
        if self.studio_current_artifact:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.studio_current_artifact))

    def _studio_back_to_app(self):
        if self.studio_last_kind == "native":
            self._studio_show_native_preview()
        elif self.studio_last_url and self.studio_web is not None:
            self.studio_preview_stack.setCurrentWidget(self.studio_web)
        elif self.studio_last_url:
            self.studio_preview_stack.setCurrentWidget(self.studio_no_browser_page)
        else:
            self._studio_show_idle_preview()

    def _studio_artifact_clicked(self, item):
        path = Path(item.data(Qt.UserRole))
        if not hasattr(self, "studio_artifact_page"):
            self._studio_build_artifact_page()
        self.studio_current_artifact = str(path)
        self.studio_artifact_title.setText(path.name + "  ·  " + str(path.parent))
        text = self.studio_artifact_text
        browser = self.studio_artifact_browser
        table = self.studio_artifact_table
        image = self.studio_artifact_image
        text.clear(); browser.clear(); table.clear(); table.setRowCount(0); table.setColumnCount(0)
        image.clear()
        suffix = path.suffix.lower()
        kind = ("image" if suffix in dev_code.IMAGE_SUFFIXES else
                "table" if suffix in dev_code.TABLE_SUFFIXES else
                "html" if suffix in dev_code.HTML_SUFFIXES else
                "text" if suffix in dev_code.TEXT_SUFFIXES else "binary")
        try:
            if kind == "image":
                pixmap = QPixmap(str(path))
                if pixmap.isNull():
                    raise ValueError("无法读取图片")
                image.setPixmap(pixmap.scaled(1200, 800, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                self.studio_artifact_stack.setCurrentWidget(self.studio_artifact_scroll)
            elif kind == "table":
                value = dev_code.read_artifact(path, kind)
                rows = value["rows"]
                table.setColumnCount(value["columns"]); table.setRowCount(max(0, len(rows) - 1))
                if rows:
                    table.setHorizontalHeaderLabels([str(v) for v in rows[0]])
                for r, row in enumerate(rows[1:]):
                    for c in range(value["columns"]):
                        table.setItem(r, c, QTableWidgetItem(str(row[c]) if c < len(row) else ""))
                table.resizeColumnsToContents()
                self.studio_artifact_stack.setCurrentWidget(table)
            elif kind == "html":
                browser.setHtml(dev_code.static_html(path))
                self.studio_artifact_stack.setCurrentWidget(browser)
            elif kind == "text":
                content = dev_code.read_artifact(path, kind)
                if suffix in (".md", ".markdown"):
                    browser.setMarkdown(content)
                    self.studio_artifact_stack.setCurrentWidget(browser)
                else:
                    text.setPlainText(content)
                    self.studio_artifact_stack.setCurrentWidget(text)
            else:
                text.setPlainText("二进制文件暂不内嵌预览，请用系统程序打开。\n" + str(path))
                self.studio_artifact_stack.setCurrentWidget(text)
        except Exception as exc:
            text.setPlainText("预览失败：" + str(exc))
            self.studio_artifact_stack.setCurrentWidget(text)
        self.studio_preview_stack.setCurrentWidget(self.studio_artifact_page)

    def _studio_file_clicked(self, item):
        rel = item.data(Qt.UserRole)
        try:
            text = app_studio.read_file(self.studio_current["id"], rel)
        except Exception as exc:
            self.studio_terminal.appendPlainText(f"[读取失败] {exc}")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(rel)
        dialog.resize(900, 650)
        box = QVBoxLayout(dialog)
        editor = QPlainTextEdit()
        editor.setPlainText(text)
        font = QFont("Consolas", 10); font.setStyleHint(QFont.Monospace); editor.setFont(font)
        box.addWidget(editor)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("保存")
        buttons.button(QDialogButtonBox.Cancel).setText("关闭")
        box.addWidget(buttons)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        if dialog.exec() == QDialog.Accepted:
            try:
                app_studio.write_file(self.studio_current["id"], rel, editor.toPlainText())
                self.studio_terminal.appendPlainText(f"[已保存] {rel}")
                self._studio_refresh_files()
            except Exception as exc:
                QMessageBox.warning(self, "保存失败", str(exc))

    def _studio_show_idle_preview(self):
        self.studio_preview_placeholder.setText(
            "运行后在这里显示结果。\n\n普通 Python 的输出和退出码在下方终端，生成文件在左侧“生成物”；\n"
            "HTML/JS 无需 Node，Web 页面显示在这里；桌面程序打开独立窗口。")
        self.studio_preview_stack.setCurrentWidget(self.studio_preview_placeholder)

    def _studio_show_console_preview(self, state=None):
        state = state or {}
        if state.get("running"):
            text = "Python 程序正在运行…\n\n真实输出、异常 traceback 和退出码会显示在下方终端。"
        elif state.get("exit_code") == 0:
            text = "Python 程序已执行成功（退出码 0）。\n\n输出在下方终端；若程序生成了 CSV、图片、文本等文件，\n请在左侧“生成物”中直接点开预览。"
        elif state.get("exit_code") is not None:
            text = f"Python 程序执行失败（退出码 {state.get('exit_code')}）。\n\n请查看下方终端中的 traceback；AI 构建时会把真实错误用于修复。"
        else:
            text = "普通 Python 程序。\n\n点“运行”后在这里显示执行状态，stdout/stderr 和退出码显示在终端。"
        self.studio_preview_placeholder.setText(text)
        self.studio_preview_stack.setCurrentWidget(self.studio_preview_placeholder)

    def _studio_show_native_preview(self):
        self.studio_preview_placeholder.setText(
            "桌面程序正在以独立窗口运行。\n\n"
            "如果没有看到窗口，请检查任务栏或控制台输出；停止按钮可结束该进程。\n"
            "这里不嵌入其他桌面程序的窗口。")
        self.studio_preview_stack.setCurrentWidget(self.studio_preview_placeholder)

    def _studio_open_dir(self):
        target = Path(self.studio_current["dir"]) if self.studio_current else app_studio.apps_root()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def _studio_open_artifacts(self):
        if not self.studio_current:
            return
        target = Path(self.studio_current["dir"]) / "产物"
        target.mkdir(exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def _studio_python_path(self):
        if hasattr(self, "code_python_edit") and self.code_python_edit.text().strip():
            return self.code_python_edit.text().strip()
        return dev_code.portable_python()

    def _studio_run(self):
        if getattr(self, "studio_ai_running", False):
            QMessageBox.information(self, "AI 正在构建", "AI 会在写完后自动运行，请等待本轮结束或先停止 AI。")
            return
        if not self.studio_current:
            QMessageBox.information(self, "还没有应用", "先新建 Python 或 HTML 应用。")
            return
        try:
            if app_studio.has_python_entry(self.studio_current):
                state = app_studio.start(self.studio_current, self._studio_python_path())
            else:
                state = app_studio.start_static(self.studio_current)
        except Exception as exc:
            self._studio_show_terminal()
            self.studio_terminal.appendPlainText("[启动失败] " + str(exc))
            self.studio_status.setText("启动失败：" + str(exc))
            QMessageBox.warning(self, "无法启动应用", str(exc))
            return
        self.studio_run_btn.setEnabled(False)
        self.studio_stop_btn.setEnabled(True)
        self.studio_stop_requested = False
        self.studio_last_kind = state.get("kind", "web")
        self._studio_show_terminal()
        if self.studio_last_kind == "native":
            self.studio_last_url = ""
            self._studio_show_native_preview()
            self.studio_status.setText("桌面进程已启动；请查看独立窗口。若窗口未出现，请看下方终端。")
        elif self.studio_last_kind == "console":
            self.studio_last_url = ""
            self._studio_show_console_preview({"running": True})
            self.studio_status.setText("Python 程序已启动；等待执行结束，输出显示在下方终端。")
        else:
            self.studio_status.setText("正在启动 " + self.studio_current["title"] + " …")
            if state.get("url"):
                self.studio_last_url = state["url"]
        for line in state.get("lines", []):
            self.studio_terminal.appendPlainText(str(line))
        self._studio_poll()

    def _studio_reload(self):
        if self.studio_last_kind == "native":
            self.studio_status.setText("桌面程序使用独立窗口；修改代码后请停止并重新运行。")
            return
        if self.studio_web is not None and self.studio_last_url:
            self.studio_web.reload()
            self.studio_status.setText("正在刷新应用 · " + self.studio_last_url)
        elif self.studio_last_url:
            QDesktopServices.openUrl(QUrl(self.studio_last_url))
        else:
            self._studio_run()

    def _studio_stop(self):
        if not self.studio_current:
            return
        self.studio_stop_requested = True
        result = app_studio.stop(self.studio_current["id"])
        self.studio_terminal.appendPlainText("[已停止] " + json.dumps(result, ensure_ascii=False))
        self.studio_run_btn.setEnabled(True)
        self.studio_stop_btn.setEnabled(False)
        self.studio_status.setText("应用已停止；文件和产物保留。")

    def _studio_show_terminal(self):
        self._set_panel_visible("output", True)
        sizes = self.studio_center_splitter.sizes()
        if len(sizes) == 2 and sizes[-1] < 130:
            total = max(500, self.studio_center_splitter.height())
            self.studio_center_splitter.setSizes([int(total * 0.68), int(total * 0.32)])

    def _studio_clear_terminal(self):
        self.studio_terminal.clear()
        if self.studio_current:
            try:
                state = app_studio.status(self.studio_current["id"])
                state["lines"] = []
                with app_studio.RUN_LOCK:
                    current = app_studio.RUNS.get(self.studio_current["id"])
                    if current:
                        current["offset"] = len(current["lines"])
            except Exception:
                pass

    def _studio_poll(self, force=False):
        if not self.studio_current or self._closing:
            return
        # AI 的 run_app 正在等待结果时由它独占 poll，避免两个消费者分走
        # stdout/stderr，导致模型只拿到部分 traceback。run 信号到达后 force 刷新。
        if self.studio_ai_running and not force:
            return
        try:
            state = app_studio.poll(self.studio_current["id"])
        except Exception:
            return
        for line in state.get("lines", []):
            self.studio_terminal.appendPlainText(str(line))
        self.studio_refresh_tick += 1
        if state.get("running") and self.studio_refresh_tick % 5 == 0:
            self._studio_refresh_artifacts()
        kind = state.get("kind", "none")
        if kind != "none":
            self.studio_last_kind = kind
        viewing_artifact = (hasattr(self, "studio_artifact_page") and
                            self.studio_preview_stack.currentWidget() is self.studio_artifact_page)
        if state.get("running"):
            self.studio_run_btn.setEnabled(False)
            self.studio_stop_btn.setEnabled(True)
            pid = state.get("pid")
            if kind == "native":
                self.studio_terminal_meta.setText(f"桌面进程运行中 · PID {pid}")
                if not viewing_artifact:
                    self._studio_show_native_preview()
                self.studio_status.setText("桌面程序运行中 · 独立窗口；终端显示进程输出。")
            elif kind == "console":
                self.studio_terminal_meta.setText(f"Python 运行中 · PID {pid}")
                if not viewing_artifact:
                    self._studio_show_console_preview(state)
                self.studio_status.setText("Python 正在执行；完成后这里显示退出状态。")
            else:
                self.studio_terminal_meta.setText(f"Web 运行中 · PID {pid} · :{state.get('port')}")
                if (state.get("ready") and state.get("url")
                        and state.get("url") != self.studio_loaded_url and not viewing_artifact):
                    self.studio_last_url = state["url"]
                    self._studio_load_url(state["url"])
                if state.get("ready"):
                    self.studio_status.setText("应用界面运行中 · " + state.get("url", ""))
                elif not self.studio_last_url:
                    self.studio_status.setText("正在启动本地 Web 服务；终端会显示监听地址或错误。")
        elif state.get("exit_code") is not None:
            if not self.studio_stop_requested and state.get("exit_code") != 0:
                self.studio_status.setText(f"进程已退出，代码 {state.get('exit_code')}；请查看终端。")
            self.studio_run_btn.setEnabled(True)
            self.studio_stop_btn.setEnabled(False)
            self._studio_refresh_artifacts()
            if kind == "console":
                if not viewing_artifact:
                    self._studio_show_console_preview(state)
                if state.get("exit_code") == 0:
                    self.studio_status.setText("Python 执行成功 · 退出码 0；输出见终端，生成物见左侧列表。")
                elif not self.studio_stop_requested:
                    self.studio_status.setText(f"Python 执行失败 · 退出码 {state.get('exit_code')}；请根据终端 traceback 修复。")
            self.studio_terminal_meta.setText(f"退出码 {state.get('exit_code')}")

    def _studio_ensure_web_view(self):
        if self.studio_web is not None:
            return True
        if self.studio_web_tried or not WEBENGINE_AVAILABLE:
            return False
        self.studio_web_tried = True
        try:
            from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
            from PySide6.QtWebEngineWidgets import QWebEngineView
            # 不传 storage name 的 QWebEngineProfile 为无痕配置，不共享主浏览器 Cookie。
            self.studio_profile = QWebEngineProfile(self)
            self.studio_web = QWebEngineView()
            self.studio_page = QWebEnginePage(self.studio_profile, self.studio_web)
            self.studio_web.setPage(self.studio_page)
            settings = self.studio_page.settings()
            settings.setAttribute(QWebEngineSettings.JavascriptEnabled, True)
            settings.setAttribute(QWebEngineSettings.LocalStorageEnabled, True)
            settings.setAttribute(QWebEngineSettings.JavascriptCanOpenWindows, False)
            self.studio_web.loadFinished.connect(self._studio_page_loaded)
            self.studio_preview_stack.insertWidget(2, self.studio_web)
            return True
        except Exception as exc:
            self.studio_browser_error = f"{type(exc).__name__}: {exc}"
            self.studio_web = None
            self.studio_page = None
            return False

    def _studio_load_url(self, url):
        self.studio_loaded_url = url
        if self._studio_ensure_web_view():
            self.studio_preview_stack.setCurrentWidget(self.studio_web)
            self.studio_web.setUrl(QUrl(url))
        else:
            self.studio_preview_stack.setCurrentWidget(self.studio_no_browser_page)
            if self.studio_browser_error:
                self.studio_status.setText("内嵌浏览器不可用，可点“在浏览器打开”：" + self.studio_browser_error[:180])
            QDesktopServices.openUrl(QUrl(url))

    def _studio_page_loaded(self, ok):
        if ok:
            self.studio_status.setText("应用界面已加载 · " + self.studio_last_url)
        else:
            self.studio_status.setText("应用页面加载失败；请查看终端和地址：" + self.studio_last_url)

    def _studio_open_external(self):
        if self.studio_last_kind == "native":
            self.studio_status.setText("桌面程序已在独立窗口运行；请使用任务栏切换，不提供浏览器地址。")
            return
        if self.studio_last_url:
            QDesktopServices.openUrl(QUrl(self.studio_last_url))
        elif self.studio_current:
            self._studio_run()

    def _studio_send_stdin(self):
        if not self.studio_current:
            return
        text = self.studio_stdin_edit.text()
        if not text.strip():
            return
        try:
            app_studio.send_input(self.studio_current["id"], text)
        except Exception as exc:
            self.studio_terminal.appendPlainText("[输入失败] " + str(exc))
            self.studio_status.setText("无法发送输入：" + str(exc)[:240])
            return
        self.studio_terminal.appendPlainText("> " + text)
        self.studio_stdin_edit.clear()
        self.studio_status.setText("已向 Python 发送一行输入；等待程序继续执行。")

    def _studio_ai_stop(self):
        if self.studio_ai_cancel:
            self.studio_ai_cancel.cancel()
            self.studio_status.setText("正在停止 AI 构建；当前工具/请求返回后结束。")

    def _studio_ai_build(self):
        if self.studio_ai_running:
            return
        instruction = self.studio_ai_input.text().strip()
        if not instruction:
            return
        if not self.studio_current:
            try:
                created = app_studio.create_app("AI 程序", "blank")
                self._studio_refresh_apps(created["id"])
            except Exception as exc:
                QMessageBox.warning(self, "无法创建项目", str(exc))
                return
        member_id = self.studio_ai_member.currentData()
        member = None
        try:
            store = GroupStore()
            raw = next(m for m in store.data.get("members", []) if m.get("id") == member_id and m.get("enabled", True))
            member = normalize_member(raw)
        except (StopIteration, Exception):
            member = None
        if not member:
            QMessageBox.warning(self, "需要外部 AI 成员",
                                "AI 构建需要已配置的 OpenAI 兼容外部成员。\n"
                                "支持 tools 时自动调用；不支持时可用带文件名的代码块降级执行。\n"
                                "本机分子链没有自主写程序/运行工具的能力。你仍可手动新建、编辑并运行。")
            return
        self.studio_ai_running = True
        self.studio_ai_last_run = None
        self.studio_app_selector.setEnabled(False)
        self.studio_last_kind = "none"
        self.studio_last_url = ""
        self.studio_loaded_url = ""
        self.studio_terminal.clear()
        self.studio_terminal.appendPlainText("[AI] 已授权当前项目写入与运行；正在等待模型回应…")
        self.studio_ai_cancel = CancelToken()
        self.studio_ai_input.clear()
        generation = self.studio_ai_generation + 1
        self.studio_ai_generation = generation
        self.studio_ai_btn.setEnabled(False)
        self.studio_ai_stop.setEnabled(True)
        self.studio_status.setText("AI 正在项目中写文件/运行；终端会显示真实输出。")
        self._studio_show_terminal()
        app_id = self.studio_current["id"]
        context = {"app_id": app_id, "allow_build": True,
                   "python_path": self._studio_python_path(),
                   "on_app_changed": lambda kind, result: self._studio_ai_changed(generation, kind, result)}

        def work(_progress):
            return work_assistant.run_external(
                member, instruction,
                history=self.studio_build_history.get(app_id, [])[-4:],
                cancel=self.studio_ai_cancel,
                context=context, max_rounds=14, allow_build=True)

        def done(result):
            if generation != self.studio_ai_generation:
                return
            self._studio_ai_finish()
            answer = str(result.get("response") or "")
            history = self.studio_build_history.setdefault(app_id, [])
            history.extend([{"role": "user", "content": instruction},
                            {"role": "assistant", "content": answer}])
            del history[:-8]
            self.studio_status.setText("AI 构建结束：" + answer[:500])
            self.studio_terminal.appendPlainText("\n[AI 回答] " + answer)
            self._studio_refresh_files()
            self._studio_poll()

        def failed(message):
            if generation != self.studio_ai_generation:
                return
            self._studio_ai_finish()
            if not self.studio_ai_input.text().strip():
                self.studio_ai_input.setText(instruction)
            self.studio_status.setText("AI 构建未完成：" + str(message)[:500])
            self.studio_terminal.appendPlainText("\n[AI 错误] " + str(message))

        self.run_job(work, on_ok=done, on_err=failed)

    def _studio_ai_finish(self):
        self.studio_ai_running = False
        self.studio_ai_cancel = None
        self.studio_ai_btn.setEnabled(True)
        self.studio_ai_stop.setEnabled(False)
        self.studio_app_selector.setEnabled(True)

    def _studio_ai_changed(self, generation, kind, result):
        # 后台线程只发 Qt 信号，不直接操作控件。
        self.studio_bridge.changed.emit(kind, result)
        work_trace.emit("studio", kind, "AI 应用工具", str(result)[:300])

    def _studio_ai_ui_changed(self, kind, result):
        if kind == "write":
            self._studio_refresh_files()
            self.studio_status.setText("AI 已写入 " + str((result or {}).get("path") or "文件") + "；准备运行。")
        elif kind == "stop":
            self._studio_poll(force=True)
        elif kind == "run":
            try:
                self.studio_current = app_studio.load_app(self.studio_current["id"])
            except (OSError, ValueError):
                pass
            self._studio_refresh_files()
            self._studio_show_terminal()
            run = result or {}
            self.studio_ai_last_run = run
            self.studio_last_kind = run.get("kind", self.studio_last_kind)
            if run.get("url"):
                self.studio_last_url = run["url"]
            # run_app 在工作线程已 poll 走日志用于判断成败；必须随信号补显示，
            # 否则 Qt 定时器再也读不到这些 stdout/stderr 行。
            for line in run.get("lines") or []:
                self.studio_terminal.appendPlainText(str(line))
            if run.get("kind") == "console":
                self._studio_show_console_preview(run)
                if run.get("exit_code") is not None:
                    self.studio_terminal_meta.setText(f"退出码 {run.get('exit_code')}")
            self._studio_poll(force=True)
            if run.get("success"):
                self.studio_status.setText("运行成功：" + str(run.get("status_text") or ""))
            elif run.get("error"):
                self.studio_status.setText("运行待修复：" + str(run["error"])[:300])

    def _code_choose_python(self):
        current = self.code_python_edit.text().strip()
        start = str(Path(current).parent) if current else str(Path.home())
        path, _ = QFileDialog.getOpenFileName(self, "选择运行代码的 Python", start,
                                              "Python (python.exe python3 python);;所有文件 (*)")
        if path:
            self.code_python_edit.setText(path)
            self.settings.setValue("developer/python", path)

    def _code_example(self):
        return """from pathlib import Path
import csv, json

out = Path('产物')
out.mkdir(exist_ok=True)
rows = [
    {'检查项': '手册检索', '结果': '通过', '说明': '返回真实命中'},
    {'检查项': '工具异常', '结果': '待复核', '说明': '需要人工确认'},
]
with (out / '验收摘要.csv').open('w', encoding='utf-8-sig', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader(); writer.writerows(rows)
(out / '说明.md').write_text('# 代码产物示例\\n\\n'
    '此文件由你手动运行的 Python 生成。\\n\\n'
    '- CSV 可在右侧表格预览\\n'
    '- Markdown 会排版显示\\n', encoding='utf-8')
print('已生成 验收摘要.csv 和 说明.md')
"""

    def _load_code_example(self):
        self.code_editor.setPlainText(self._code_example())

    def _code_new_run(self):
        if self.code_process is not None and self.code_process.poll() is None:
            QMessageBox.information(self, "代码仍在运行", "请先停止当前代码，再新建运行目录。")
            return
        try:
            self.code_run = dev_code.create_run()
        except Exception as exc:
            QMessageBox.critical(self, "无法创建运行目录", str(exc))
            return
        self.code_console.clear()
        self.code_status.setText("就绪 · " + self.code_run["id"])
        self.code_run_dir_label.setText(self.code_run["dir"])
        self.code_runs = [r for r in self.code_runs if r["id"] != self.code_run["id"]]
        self.code_runs.insert(0, self.code_run)
        self._refresh_code_selector()
        self._refresh_code_artifacts()
        if not self.code_editor.toPlainText().strip():
            self._load_code_example()

    def _code_load_history(self):
        self.code_runs = []
        root = dev_code.runs_root()
        for path in sorted(root.iterdir(), reverse=True)[:60]:
            if path.is_dir():
                self.code_runs.append({"id": path.name, "dir": str(path),
                                       "artifacts": str(path / "产物")})

    def _refresh_code_selector(self):
        if not hasattr(self, "code_run_selector"):
            return
        self.code_run_selector.blockSignals(True)
        self.code_run_selector.clear()
        for run in self.code_runs:
            self.code_run_selector.addItem(run["id"], run["id"])
        if self.code_run:
            idx = self.code_run_selector.findData(self.code_run["id"])
            if idx >= 0:
                self.code_run_selector.setCurrentIndex(idx)
        self.code_run_selector.blockSignals(False)

    def _code_history_selected(self, _index):
        if not hasattr(self, "code_run_selector") or not self.code_runs:
            return
        run_id = self.code_run_selector.currentData()
        run = next((r for r in self.code_runs if r["id"] == run_id), None)
        if not run:
            return
        self.code_run = run
        self.code_run_dir_label.setText(run["dir"])
        script = Path(run["dir"]) / "代码.py"
        if script.is_file():
            try:
                self.code_editor.setPlainText(script.read_text(encoding="utf-8"))
            except OSError:
                pass
        log = Path(run["dir"]) / "stdout.log"
        if log.is_file():
            try:
                self.code_console.setPlainText(log.read_text(encoding="utf-8", errors="replace")[-30000:])
            except OSError:
                pass
        result_path = Path(run["dir"]) / "运行结果.json"
        if result_path.is_file():
            try:
                result = json.loads(result_path.read_text(encoding="utf-8"))
                self.code_status.setText(f"上次退出码 {result.get('returncode')} · "
                                         f"{result.get('elapsed_ms', 0) / 1000:.1f}s")
            except (OSError, ValueError):
                pass
        self._refresh_code_artifacts()

    def _refresh_code_artifacts(self):
        if not hasattr(self, "code_artifact_table") or not self.code_run:
            return
        selected = self.code_current_artifact.get("relative") if self.code_current_artifact else None
        try:
            self.code_artifact_rows = dev_code.list_artifacts(self.code_run["dir"])
        except Exception as exc:
            self.code_status.setText("产物扫描失败：" + str(exc))
            return
        table = self.code_artifact_table
        table.blockSignals(True)
        table.setRowCount(len(self.code_artifact_rows))
        select_row = -1
        for row, artifact in enumerate(self.code_artifact_rows):
            values = [artifact["name"], artifact["kind"], self._format_bytes(artifact["size"])]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, artifact["relative"])
                if col == 0:
                    item.setToolTip(artifact["relative"])
                table.setItem(row, col, item)
            if artifact["relative"] == selected:
                select_row = row
        table.blockSignals(False)
        if select_row >= 0:
            table.selectRow(select_row)
        elif self.code_artifact_rows:
            table.selectRow(0)
        else:
            self.code_current_artifact = None
            self.code_preview_name.setText("本次运行还没有产物；文件请写到 产物/ 或当前目录")
            self.code_preview_text.setPlainText("代码运行后，生成的文件会显示在这里。")
            self.code_preview_stack.setCurrentWidget(self.code_preview_text)

    @staticmethod
    def _format_bytes(size):
        if size < 1024:
            return f"{size} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        return f"{size / 1024 / 1024:.1f} MB"

    def _selected_artifact(self):
        items = self.code_artifact_table.selectedItems()
        if not items:
            return None
        relative = self.code_artifact_table.item(items[0].row(), 0).data(Qt.UserRole)
        return next((a for a in self.code_artifact_rows if a["relative"] == relative), None)

    def _preview_selected_artifact(self):
        artifact = self._selected_artifact()
        if not artifact:
            return
        self.code_current_artifact = artifact
        self.code_preview_name.setText(f"{artifact['relative']} · {self._format_bytes(artifact['size'])}")
        path = Path(artifact["path"])
        kind = artifact["kind"]
        try:
            if kind == "image":
                pixmap = QPixmap(str(path))
                if pixmap.isNull():
                    raise ValueError("Qt 无法读取这张图片")
                self.code_image_pixmap = pixmap
                self._fit_code_image()
                self.code_preview_scroll.setWidgetResizable(False)
                self.code_preview_stack.setCurrentWidget(self.code_preview_scroll)
            elif kind == "table":
                value = dev_code.read_artifact(path, kind)
                rows = value["rows"]
                table = self.code_preview_table
                table.clear()
                table.setColumnCount(value["columns"])
                table.setRowCount(max(0, len(rows) - 1))
                if rows:
                    table.setHorizontalHeaderLabels([str(v) for v in rows[0]])
                for r, row in enumerate(rows[1:], 0):
                    for c in range(value["columns"]):
                        table.setItem(r, c, QTableWidgetItem(str(row[c]) if c < len(row) else ""))
                table.resizeColumnsToContents()
                self.code_preview_stack.setCurrentWidget(table)
                if value["truncated"]:
                    self.code_preview_name.setText(self.code_preview_name.text() + " · 仅预览前 500 行")
            elif kind == "html":
                document = self.code_preview_browser.document()
                document.setBaseUrl(QUrl.fromLocalFile(str(path.parent) + os.sep))
                self.code_preview_browser.setHtml(dev_code.static_html(path))
                self.code_preview_stack.setCurrentWidget(self.code_preview_browser)
            elif kind == "text":
                text = dev_code.read_artifact(path, kind)
                if path.suffix.lower() in (".md", ".markdown"):
                    self.code_preview_browser.setPlainText(text)
                    self.code_preview_browser.setMarkdown(text)
                    self.code_preview_stack.setCurrentWidget(self.code_preview_browser)
                else:
                    self.code_preview_text.setPlainText(text)
                    self.code_preview_stack.setCurrentWidget(self.code_preview_text)
            else:
                self.code_preview_text.setPlainText(
                    "暂不支持二进制内嵌预览。\n可点“打开文件”或“另存为”。\n\n"
                    + artifact["relative"])
                self.code_preview_stack.setCurrentWidget(self.code_preview_text)
        except Exception as exc:
            self.code_preview_text.setPlainText("预览失败：" + str(exc))
            self.code_preview_stack.setCurrentWidget(self.code_preview_text)

    def _fit_code_image(self):
        if not getattr(self, "code_image_pixmap", None):
            return
        size = self.code_preview_scroll.viewport().size()
        scaled = self.code_image_pixmap.scaled(
            max(200, size.width() - 24), max(180, size.height() - 24),
            Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.code_preview_image.setPixmap(scaled)
        self.code_preview_image.resize(scaled.size())

    def _open_code_artifact(self):
        artifact = self._selected_artifact()
        if artifact:
            QDesktopServices.openUrl(QUrl.fromLocalFile(artifact["path"]))

    def _open_code_artifact_folder(self):
        artifact = self._selected_artifact()
        target = Path(artifact["path"]).parent if artifact else (
            Path(self.code_run["dir"]) if self.code_run else dev_code.runs_root())
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def _open_code_run_dir(self):
        target = Path(self.code_run["dir"]) if self.code_run else dev_code.runs_root()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def _save_code_artifact_as(self):
        artifact = self._selected_artifact()
        if not artifact:
            return
        target, _ = QFileDialog.getSaveFileName(self, "另存产物", artifact["name"], "所有文件 (*)")
        if target:
            import shutil
            shutil.copy2(artifact["path"], target)
            self.code_status.setText("产物已另存：" + target)

    def _run_dev_code(self):
        if not hasattr(self, "code_editor"):
            return
        if self.code_process is not None and self.code_process.poll() is None:
            return
        code = self.code_editor.toPlainText()
        if not code.strip():
            QMessageBox.information(self, "代码为空", "先输入 Python 代码。")
            return
        if not self.code_run:
            self._code_new_run()
        script = Path(self.code_run["dir"]) / "代码.py"
        script.write_text(code, encoding="utf-8")
        log_path = Path(self.code_run["dir"]) / "stdout.log"
        self.code_log_handle = open(log_path, "w", encoding="utf-8")
        self.code_console.clear()
        self.code_console.appendPlainText(f"$ {self.code_python_edit.text().strip() or '自动选择 Python'} -u 代码.py")
        self.code_started = time.perf_counter()
        try:
            self.code_process = dev_code.launch(script, Path(self.code_run["dir"]),
                                                self.code_python_edit.text().strip())
        except Exception as exc:
            self.code_process = None
            self.code_log_handle.close(); self.code_log_handle = None
            self.code_status.setText("启动失败：" + str(exc))
            self.code_console.appendPlainText("启动失败：" + str(exc))
            work_trace.emit("code", "error", "Python 启动失败", str(exc), {"error": str(exc)}, ok=False)
            return
        self.code_run_btn.setEnabled(False)
        self.code_stop_btn.setEnabled(True)
        self.code_status.setText(f"运行中 · PID {self.code_process.pid} · {self.code_run['id']}")
        self._set_panel_visible("output", True)
        work_trace.emit("code", "start", "手动 Python", self.code_run["id"],
                        {"run": self.code_run["id"], "pid": self.code_process.pid, "code": code})
        process = self.code_process

        def reader():
            try:
                for line in process.stdout:
                    self.code_output_bridge.line.emit(line.rstrip("\n"))
            except (OSError, ValueError):
                pass
            try:
                returncode = process.wait()
            except OSError:
                returncode = -1
            self.code_output_bridge.finished.emit(int(returncode))

        self.code_reader_thread = threading.Thread(target=reader, daemon=True)
        self.code_reader_thread.start()

    def _append_code_output(self, line):
        self.code_console.appendPlainText(line)
        if self.code_log_handle:
            try:
                self.code_log_handle.write(line + "\n")
                self.code_log_handle.flush()
            except (OSError, ValueError):
                pass

    def _dev_code_finished(self, returncode):
        if self.code_process is None:
            return
        elapsed = (time.perf_counter() - self.code_started) * 1000
        if self.code_log_handle:
            self.code_log_handle.close(); self.code_log_handle = None
        self.code_run_btn.setEnabled(True)
        self.code_stop_btn.setEnabled(False)
        self.code_status.setText(f"退出码 {returncode} · {elapsed / 1000:.1f}s · 产物见右侧")
        self._refresh_code_artifacts()
        result = {"returncode": returncode, "elapsed_ms": elapsed,
                  "finished_at": time.time(), "artifact_count": len(self.code_artifact_rows)}
        try:
            dev_code.save_run_manifest(self.code_run, self.code_editor.toPlainText(), result)
        except OSError:
            pass
        work_trace.emit("code", "exit", "手动 Python", f"退出码 {returncode} · {elapsed / 1000:.1f}s",
                        {**result, "artifacts": self.code_artifact_rows},
                        ok=returncode == 0, elapsed_ms=elapsed)
        self.code_process = None

    def _stop_dev_code(self):
        process = getattr(self, "code_process", None)
        if process is None or process.poll() is not None:
            return
        self.code_status.setText("正在停止代码进程…")
        try:
            if os.name == "nt":
                process.terminate()
            else:
                os.killpg(os.getpgid(process.pid), 15)
        except (OSError, ProcessLookupError):
            try:
                process.terminate()
            except OSError:
                pass
        QTimer.singleShot(3000, self._kill_dev_code_if_running)

    def _kill_dev_code_if_running(self):
        process = getattr(self, "code_process", None)
        if process is None or process.poll() is not None:
            return
        try:
            if os.name == "nt":
                process.kill()
            else:
                os.killpg(os.getpgid(process.pid), 9)
        except (OSError, ProcessLookupError):
            try:
                process.kill()
            except OSError:
                pass

    def _dev_refresh_members(self):
        if not hasattr(self, "dev_member"):
            return
        current = self.dev_member.currentData()
        self.dev_member.clear()
        self.dev_member.addItem("本机分子链 / 对话", "local")
        try:
            store = GroupStore()
            for raw in store.data.get("members", []):
                if raw.get("enabled", True) and raw.get("kind") == "external":
                    m = normalize_member(raw)
                    self.dev_member.addItem(f"API · {m['name']} / {m['model']}", m["id"])
        except Exception:
            pass
        idx = self.dev_member.findData(current)
        if idx >= 0:
            self.dev_member.setCurrentIndex(idx)

    def _refresh_developer_page(self):
        self._dev_refresh_members()
        self._refresh_trace_table()

    def _trace_allowed(self, event, value):
        return value == "all" or event.get("kind") == value

    def _on_trace_event(self, event):
        if self._closing or not isinstance(event, dict):
            return
        self._trace_events.append(event)
        if len(self._trace_events) > 1500:
            del self._trace_events[:-1500]
        if hasattr(self, "output_count_label"):
            self.output_count_label.setText(f"{len(self._trace_events)} 条事件")
        if hasattr(self, "output_console"):
            current = self.output_filter.currentData()
            if self._trace_allowed(event, current):
                mark = "✓" if event.get("ok") is True else "!" if event.get("ok") is False else "·"
                elapsed = f" {event['elapsed_ms']:.0f}ms" if event.get("elapsed_ms") is not None else ""
                self.output_console.appendPlainText(
                    f"{event.get('time')} {mark} [{event.get('kind')}/{event.get('phase')}] "
                    f"{event.get('name')}{elapsed} · {event.get('summary')}")
                content = self._trace_visible_content(event)
                if content:
                    self.output_console.appendPlainText("    ↳ " + content[:2000].replace("\n", "\n      "))
        if hasattr(self, "dev_event_table"):
            self._refresh_trace_table()

    @staticmethod
    def _trace_visible_content(event):
        if event.get("phase") not in ("response", "final", "field_result"):
            return ""
        detail = event.get("detail") if isinstance(event.get("detail"), dict) else {}
        content = detail.get("content") or detail.get("response") or ""
        if isinstance(content, (dict, list)):
            content = json.dumps(content, ensure_ascii=False)
        return str(content or "").strip()

    def _refresh_output_console(self):
        if not hasattr(self, "output_console"):
            return
        value = self.output_filter.currentData()
        lines = []
        for event in self._trace_events:
            if not self._trace_allowed(event, value):
                continue
            mark = "✓" if event.get("ok") is True else "!" if event.get("ok") is False else "·"
            elapsed = f" {event['elapsed_ms']:.0f}ms" if event.get("elapsed_ms") is not None else ""
            lines.append(f"{event.get('time')} {mark} [{event.get('kind')}/{event.get('phase')}] "
                         f"{event.get('name')}{elapsed} · {event.get('summary')}")
            content = self._trace_visible_content(event)
            if content:
                lines.append("    ↳ " + content[:2000].replace("\n", "\n      "))
        self.output_console.setPlainText("\n".join(lines[-2000:]))

    def _refresh_trace_table(self):
        if not hasattr(self, "dev_event_table"):
            return
        selected_id = None
        items = self.dev_event_table.selectedItems()
        if items:
            selected_id = self.dev_event_table.item(items[0].row(), 0).data(Qt.UserRole)
        value = self.dev_filter.currentData() if hasattr(self, "dev_filter") else "all"
        rows = [e for e in self._trace_events if self._trace_allowed(e, value)]
        table = self.dev_event_table
        table.blockSignals(True)
        table.setUpdatesEnabled(False)
        table.setRowCount(len(rows))
        select_row = -1
        for i, event in enumerate(rows):
            elapsed = f"{event['elapsed_ms']:.0f} ms" if event.get("elapsed_ms") is not None else ""
            values = [event.get("time"), event.get("kind"), event.get("phase"),
                      event.get("name"), event.get("summary"), elapsed]
            for col, text in enumerate(values):
                item = QTableWidgetItem(str(text or ""))
                item.setData(Qt.UserRole, event.get("id"))
                if col == 1 and event.get("ok") is False:
                    item.setForeground(QColor(ERR))
                elif col == 1 and event.get("phase") in ("response", "done"):
                    item.setForeground(QColor(OK))
                table.setItem(i, col, item)
            if event.get("id") == selected_id:
                select_row = i
        table.setUpdatesEnabled(True)
        table.blockSignals(False)
        if select_row < 0 and rows and self.dev_follow.isChecked():
            select_row = len(rows) - 1
        if select_row >= 0:
            table.selectRow(select_row)
            if self.dev_follow.isChecked() and selected_id is None:
                table.scrollToItem(table.item(select_row, 0))
        self._show_trace_event()

    def _selected_trace_event(self):
        items = self.dev_event_table.selectedItems()
        if not items:
            return None
        event_id = self.dev_event_table.item(items[0].row(), 0).data(Qt.UserRole)
        return next((e for e in reversed(self._trace_events) if e.get("id") == event_id), None)

    def _show_trace_event(self):
        if not hasattr(self, "dev_json"):
            return
        event = self._selected_trace_event()
        if not event:
            self.dev_json.setPlainText("选择一条事件查看脱敏 JSON。")
            self.dev_output.clear()
            self.dev_reasoning.clear()
            return
        self.dev_json.setPlainText(json.dumps(event, ensure_ascii=False, indent=2))
        detail = event.get("detail") if isinstance(event.get("detail"), dict) else {}
        pieces = [f"<h2>{html.escape(str(event.get('name')))}</h2>",
                  f"<p style='color:#93a4b5'>{html.escape(str(event.get('kind')))} / "
                  f"{html.escape(str(event.get('phase')))} · {html.escape(str(event.get('summary')))}</p>"]
        content = detail.get("content") or detail.get("response")
        if content:
            pieces.append("<h3>可见正文 / 最终回答</h3><pre style='white-space:pre-wrap;"
                          "font-family:Microsoft YaHei,sans-serif'>"
                          + html.escape(str(content)) + "</pre>")
        if detail.get("error"):
            pieces.append("<h3>异常</h3><pre style='color:#ff7b72;white-space:pre-wrap'>"
                          + html.escape(str(detail["error"])) + "</pre>")
        if detail.get("evaluation"):
            ev = detail["evaluation"]
            pieces.append("<h3>自动检查</h3><pre>"
                          + html.escape(json.dumps(ev, ensure_ascii=False, indent=2)) + "</pre>")
        if not content and not detail.get("error"):
            pieces.append("<p>该事件没有单独正文；完整参数与结果见左侧 JSON。</p>")
        reasoning = detail.get("reasoning") or ""
        if isinstance(reasoning, (dict, list)):
            reasoning = json.dumps(reasoning, ensure_ascii=False, indent=2)
        if not reasoning and event.get("phase") in ("response", "final"):
            reasoning = "本次 API 响应未提供 reasoning_content / reasoning 字段。\n\n" \
                        "上方“请求 / 工具 JSON”和“实际产出”记录的是可核对的程序执行轨迹，不是隐藏思维。"
        self.dev_reasoning.setPlainText(str(reasoning or "该事件本身没有推理字段；请选择 model/response 事件查看。"))
        self.dev_output.setHtml("".join(pieces))

    def _clear_trace_events(self):
        self._trace_events.clear()
        if hasattr(self, "output_console"):
            self.output_console.clear()
        if hasattr(self, "dev_event_table"):
            self.dev_event_table.setRowCount(0)
            self.dev_json.clear()
            self.dev_output.clear()
            self.dev_reasoning.clear()
            self.output_count_label.setText("0 条事件")

    def _export_trace_events(self):
        if not self._trace_events:
            QMessageBox.information(self, "暂无事件", "先发送一条短语或执行一次任务。")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出脱敏观测记录", f"开发者观测_{time.strftime('%Y%m%d_%H%M%S')}.json",
            "JSON (*.json)")
        if not path:
            return
        value = self.dev_filter.currentData() if hasattr(self, "dev_filter") else "all"
        rows = [e for e in self._trace_events if self._trace_allowed(e, value)]
        payload = {"version": 1, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "note": "仅含实际请求/工具/可见产出；不含隐藏推理。已脱敏，分享前仍应检查。",
                   "events": rows}
        Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self.status_job_text.setText("观测记录已导出（脱敏）")

    def _dev_send(self):
        if self.dev_running:
            return
        text = self.dev_input.toPlainText().strip()
        if not text:
            return
        self._dev_refresh_members()
        member_id = self.dev_member.currentData()
        member = None
        if member_id != "local":
            try:
                store = GroupStore()
                member = next((normalize_member(m) for m in store.data.get("members", [])
                               if m.get("id") == member_id and m.get("enabled", True)), None)
            except Exception:
                member = None
            if not member:
                QMessageBox.warning(self, "成员不可用", "请选择已启用的 API 成员。")
                return
        self.dev_input.clear()
        self.dev_running = True
        self.dev_cancel = CancelToken()
        generation = self.dev_generation + 1
        self.dev_generation = generation
        started = time.perf_counter()
        trace = {"channel": "developer", "development_run": generation,
                 "capture_content": True, "member": self.dev_member.currentText()}
        self.dev_send_btn.setEnabled(False)
        self.dev_stop_btn.setEnabled(True)
        self.dev_status.setText("执行中：等待模型 / 工具 / 本机总线…")
        self._set_panel_visible("output", True)
        work_trace.emit("run", "start", "开发者短语", text[:1200], {"instruction": text}, trace=trace)
        context = {"bus": self.bus, "archive": self.archive_store}

        def work(_progress):
            with work_trace.context(trace):
                if member:
                    result = work_assistant.run_external(
                        member, text, history=None, cancel=self.dev_cancel, context=context)
                else:
                    result = work_assistant.run_local_bus(text, context=context)
            return result

        def done(result):
            if generation != self.dev_generation:
                return
            self._dev_finish()
            elapsed = (time.perf_counter() - started) * 1000
            self.dev_status.setText(f"完成 · {elapsed / 1000:.1f}s · 可点击事件查看 JSON / 实际产出")
            work_trace.emit("output", "final", "开发者短语", "已返回实际回答",
                            {"response": result.get("response"), "note": result.get("note"),
                             "tool_events": result.get("tool_events")},
                            ok=True, elapsed_ms=elapsed, trace=trace)

        def failed(message):
            if generation != self.dev_generation:
                return
            self._dev_finish()
            self.dev_status.setText("未完成：" + message[:300])
            work_trace.emit("run", "error", "开发者短语", message[:800], {"error": message},
                            ok=False, elapsed_ms=(time.perf_counter() - started) * 1000, trace=trace)

        self.run_job(work, on_ok=done, on_err=failed, on_finished=lambda: None)

    def _dev_finish(self):
        self.dev_running = False
        self.dev_cancel = None
        self.dev_send_btn.setEnabled(True)
        self.dev_stop_btn.setEnabled(False)

    def _dev_stop(self):
        if self.dev_cancel:
            self.dev_cancel.cancel()
            self.dev_status.setText("正在停止：等待当前请求或题目返回…")

    # ---------- 右侧 AI 工作栏 ----------
    def _build_assistant_panel(self):
        panel = QFrame()
        panel.setObjectName("AssistantPanel")
        panel.setMinimumWidth(300)
        panel.setMaximumWidth(680)
        box = QVBoxLayout(panel)
        box.setContentsMargins(12, 12, 12, 10)
        box.setSpacing(8)
        title_row = QHBoxLayout()
        title = QLabel("Builder · AI 工作栏")
        title.setObjectName("AssistantTitle")
        title_row.addWidget(title)
        title_row.addStretch(1)
        hide = QToolButton()
        hide.setText("»")
        hide.setToolTip("收起 AI 工作栏（Ctrl+Alt+B）")
        hide.clicked.connect(self._toggle_assistant)
        title_row.addWidget(hide)
        box.addLayout(title_row)
        hint = QLabel("查资料、查状态、写交付；不改训练/同步/归档配置")
        hint.setObjectName("AssistantHint")
        hint.setWordWrap(True)
        box.addWidget(hint)
        self.assistant_member = QComboBox()
        self.assistant_member.setToolTip("API 成员使用真实工具调用；本机分子链只支持普通对话")
        box.addWidget(self.assistant_member)
        self.assistant_view = QTextBrowser()
        self.assistant_view.setObjectName("AssistantView")
        self.assistant_view.setOpenExternalLinks(False)
        box.addWidget(self.assistant_view, 1)
        quick = QHBoxLayout()
        for text, prompt in (("查 EVA 病历", "搜索 EVA 手册中的 naked_acc / L-03，给出病历号和安全边界。"),
                             ("查运行状态", "读取本机运行状态并简要汇报，不要推进或改变运行。")):
            btn = QPushButton(text)
            btn.setObjectName("Ghost")
            btn.clicked.connect(lambda _=False, p=prompt: self._assistant_quick(p))
            quick.addWidget(btn)
        work_btn = QPushButton("实战台")
        work_btn.setObjectName("Ghost")
        work_btn.clicked.connect(lambda: self.switch_page(13))
        quick.addWidget(work_btn)
        box.addLayout(quick)
        self.assistant_input = QPlainTextEdit()
        self.assistant_input.setObjectName("GroupInput")
        self.assistant_input.setPlaceholderText("让 AI 实际查资料或完成任务…（Ctrl+Enter 发送）")
        self.assistant_input.setMaximumHeight(88)
        box.addWidget(self.assistant_input)
        send_row = QHBoxLayout()
        self.assistant_status = QLabel("就绪")
        self.assistant_status.setObjectName("AssistantHint")
        send_row.addWidget(self.assistant_status, 1)
        self.assistant_stop_btn = QPushButton("停止")
        self.assistant_stop_btn.setEnabled(False)
        self.assistant_stop_btn.clicked.connect(self._stop_assistant)
        send_row.addWidget(self.assistant_stop_btn)
        self.assistant_send_btn = QPushButton("发送")
        self.assistant_send_btn.setObjectName("Primary")
        self.assistant_send_btn.clicked.connect(self._send_assistant)
        send_row.addWidget(self.assistant_send_btn)
        box.addLayout(send_row)
        self._assistant_history = []
        self._assistant_running = False
        self._assistant_cancel = None
        self._assistant_generation = 0
        self._refresh_assistant_members()
        self._render_assistant()
        return panel

    def _refresh_assistant_members(self):
        if not hasattr(self, "assistant_member"):
            return
        current = self.assistant_member.currentData()
        self.assistant_member.clear()
        self.assistant_member.addItem("本机分子链对话（无自主工具）", "local")
        try:
            store = GroupStore()
            members = [normalize_member(m) for m in store.data.get("members", [])
                       if m.get("enabled", True) and m.get("kind") == "external"]
            for member in members:
                self.assistant_member.addItem(f"API · {member['name']} / {member['model']}", member["id"])
        except Exception:
            pass
        index = self.assistant_member.findData(current)
        if index >= 0:
            self.assistant_member.setCurrentIndex(index)

    def _assistant_quick(self, prompt):
        self.assistant_input.setPlainText(prompt)
        self._send_assistant()

    def _render_assistant(self):
        parts = ["""<div style="color:#93a4b5;font-size:12px;line-height:150%;">
        我可以调用只读工具查询 EVA 手册、长期归档、知识库、训练与运行状态。<br>
        模型回答和工具结果会保留在当前侧栏；实战任务请用“实战台”保存评分证据。</div><hr style="border:0;border-top:1px solid #22313f;">"""]
        for item in self._assistant_history[-30:]:
            role = item.get("role")
            if role == "user":
                parts.append(f"""<div style="margin:8px 0 8px 18px;padding:8px 10px;background:#18344d;
                    border:1px solid #294c6b;border-radius:7px;color:#e6f2ff;">
                    <b>你</b><br>{html.escape(item.get('content', '')).replace(chr(10), '<br>')}</div>""")
            else:
                events = item.get("events") or []
                if events:
                    rows = []
                    for event in events:
                        mark = "✓" if event.get("ok") else "!"
                        color = OK if event.get("ok") else ERR
                        rows.append(f"""<div style="margin:4px 0;padding:5px 7px;background:#111d27;
                            border-left:2px solid {color};color:#9db0c1;font-size:11px;">
                            <span style="color:#8cc4ff;">{mark} {html.escape(str(event.get('name')))}</span><br>
                            {html.escape(str(event.get('summary') or ''))}</div>""")
                    parts.append("".join(rows))
                content = item.get("content") or ("正在调用工具并生成回答…" if item.get("pending") else "")
                parts.append(f"""<div style="margin:7px 0 12px 0;padding:8px 10px;background:#111a23;
                    border:1px solid #263746;border-radius:7px;line-height:155%;">
                    <b style="color:#8cc4ff;">{html.escape(str(item.get('name') or 'AI'))}</b><br>
                    {html.escape(content).replace(chr(10), '<br>')}</div>""")
        self.assistant_view.setHtml("".join(parts))
        cursor = self.assistant_view.textCursor()
        cursor.movePosition(QTextCursor.End)
        self.assistant_view.setTextCursor(cursor)

    def _send_assistant(self):
        if self._assistant_running:
            return
        text = self.assistant_input.toPlainText().strip()
        if not text:
            return
        self._refresh_assistant_members()
        member_id = self.assistant_member.currentData()
        member = None
        if member_id != "local":
            try:
                store = GroupStore()
                member = next((normalize_member(m) for m in store.data.get("members", [])
                               if m.get("id") == member_id), None)
            except Exception:
                member = None
            if not member:
                QMessageBox.warning(self, "成员不可用", "该 API 成员已删除或停用，请重新选择。")
                return
        self.assistant_input.clear()
        self._assistant_history.append({"role": "user", "content": text})
        reply = {"role": "assistant", "name": self.assistant_member.currentText(),
                 "content": "", "events": [], "pending": True}
        self._assistant_history.append(reply)
        self._assistant_running = True
        self._assistant_cancel = CancelToken()
        generation = self._assistant_generation + 1
        self._assistant_generation = generation
        self.assistant_send_btn.setEnabled(False)
        self.assistant_stop_btn.setEnabled(True)
        self.assistant_status.setText("工作中…")
        self.status_job_text.setText("AI 工作栏执行中")
        self._render_assistant()
        context = {"bus": self.bus, "archive": self.archive_store}
        trace = {"channel": "assistant", "assistant_generation": generation,
                 "capture_content": True}
        self._set_panel_visible("output", True)
        work_trace.emit("run", "start", "右侧 AI 短语", text[:500],
                        {"instruction": text}, trace=trace)

        def work(report):
            def on_event(event):
                if generation == self._assistant_generation:
                    reply["events"].append(event)
                    report(event)
            with work_trace.context(trace):
                if member:
                    result = work_assistant.run_external(
                        member, text, history=self._assistant_history[:-2],
                        cancel=self._assistant_cancel, context=context, on_event=on_event)
                else:
                    result = work_assistant.run_local_bus(text, context=context)
            return result

        def done(result):
            if generation != self._assistant_generation:
                return
            reply["content"] = result.get("response") or "（没有正文）"
            if result.get("note"):
                reply["content"] += "\n\n" + result["note"]
            reply["pending"] = False
            self._assistant_finish()
            self._render_assistant()

        def failed(message):
            if generation != self._assistant_generation:
                return
            reply["content"] = "未完成：" + message
            reply["pending"] = False
            self._assistant_finish("失败")
            self._render_assistant()

        self.run_job(work, on_ok=done, on_err=failed,
                     on_progress=lambda _v: self._render_assistant(),
                     on_finished=lambda: None)
        # on_event 在工作线程修改 reply；进度信号随后由 Qt 排队渲染。

    def _assistant_finish(self, status="就绪"):
        self._assistant_running = False
        self._assistant_cancel = None
        self.assistant_send_btn.setEnabled(True)
        self.assistant_stop_btn.setEnabled(False)
        self.assistant_status.setText(status)
        self.status_job_text.setText("就绪")

    def _stop_assistant(self):
        if self._assistant_cancel:
            self._assistant_cancel.cancel()
            self.assistant_status.setText("正在停止…")

    def _page(self, title, subtitle):
        page = QWidget()
        page.setObjectName("PageRoot")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        layout.addLayout(_title(title, subtitle))
        self.stack.addWidget(page)
        return page, layout

    # ---------- 训练后实战工作台 ----------
    def _build_workbench(self):
        page, root = self._page(
            "实战工作台",
            "微调 / 后台训练 / 其他成员工作可同时进行；用同一批真实任务验收，而不是只看聊天回复。")
        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        root.addWidget(splitter, 1)

        left = QFrame()
        left.setObjectName("Card")
        left.setMinimumWidth(330)
        left.setMaximumWidth(430)
        lbox = QVBoxLayout(left)
        lbox.setContentsMargins(14, 13, 14, 13)
        lbox.setSpacing(9)
        lbox.addWidget(_label("① 选择任务（评分关键词不会发送给被测模型）", "SectionTitle"))
        self.field_task_list = QListWidget()
        self.field_task_list.setSelectionMode(QAbstractItemView.NoSelection)
        self.field_task_list.setMinimumHeight(150)
        lbox.addWidget(self.field_task_list, 2)
        task_btns = QHBoxLayout()
        for text, slot in (("全选", lambda: self._field_check_all_tasks(True)),
                           ("全不选", lambda: self._field_check_all_tasks(False)),
                           ("导入 JSON", self._field_import_tasks),
                           ("新建任务", self._field_new_task)):
            btn = QPushButton(text)
            btn.setObjectName("Ghost")
            btn.clicked.connect(slot)
            task_btns.addWidget(btn)
        lbox.addLayout(task_btns)

        lbox.addWidget(_label("② 选择共同台成员 / 本机 / 已完成 adapter", "SectionTitle"))
        self.field_target_list = QListWidget()
        self.field_target_list.setSelectionMode(QAbstractItemView.NoSelection)
        self.field_target_list.setMinimumHeight(140)
        lbox.addWidget(self.field_target_list, 2)
        target_btns = QHBoxLayout()
        refresh_targets = QPushButton("刷新成员与 adapter")
        refresh_targets.setObjectName("Ghost")
        refresh_targets.clicked.connect(self.refresh_workbench)
        target_btns.addWidget(refresh_targets)
        choose_adapter = QPushButton("选择 adapter 目录…")
        choose_adapter.setObjectName("Ghost")
        choose_adapter.clicked.connect(self._field_choose_adapter)
        target_btns.addWidget(choose_adapter)
        lbox.addLayout(target_btns)
        self.field_note = QLineEdit()
        self.field_note.setPlaceholderText("本轮备注，例如：训练前基线 / epoch 3 复测")
        lbox.addWidget(self.field_note)
        self.field_run_btn = QPushButton("开始同题实战")
        self.field_run_btn.setObjectName("Primary")
        self.field_run_btn.clicked.connect(self._field_start_run)
        lbox.addWidget(self.field_run_btn)
        self.field_stop_btn = QPushButton("停止本轮")
        self.field_stop_btn.setEnabled(False)
        self.field_stop_btn.clicked.connect(self._field_stop_run)
        lbox.addWidget(self.field_stop_btn)
        self.field_progress_signal = _FieldProgressBridge(self)
        self.field_progress_signal.event.connect(self._field_on_progress)
        self.field_progress = QProgressBar()
        self.field_progress.setRange(0, 100)
        self.field_progress.setValue(0)
        lbox.addWidget(self.field_progress)
        self.field_progress_label = QLabel("尚未运行")
        self.field_progress_label.setObjectName("Muted")
        self.field_progress_label.setWordWrap(True)
        lbox.addWidget(self.field_progress_label)
        splitter.addWidget(left)

        right = QWidget()
        rbox = QVBoxLayout(right)
        rbox.setContentsMargins(0, 0, 0, 0)
        rbox.setSpacing(9)
        run_row = QHBoxLayout()
        self.field_run_combo = QComboBox()
        self.field_run_combo.setMinimumWidth(280)
        self.field_run_combo.currentIndexChanged.connect(self._field_load_selected_run)
        run_row.addWidget(self.field_run_combo, 1)
        for text, slot in (("刷新", self.refresh_workbench),
                           ("导出 Markdown", lambda: self._field_export_run("md")),
                           ("导出 JSON", lambda: self._field_export_run("json")),
                           ("删除", self._field_delete_run)):
            btn = QPushButton(text)
            btn.setObjectName("Danger" if text == "删除" else "Ghost")
            btn.clicked.connect(slot)
            run_row.addWidget(btn)
        rbox.addLayout(run_row)
        self.field_summary_table = QTableWidget(0, 7)
        self.field_summary_table.setHorizontalHeaderLabels(
            ["对象", "已执行", "自动通过", "异常", "人工通过", "待复核", "人工均分"])
        self.field_summary_table.verticalHeader().setVisible(False)
        self.field_summary_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.field_summary_table.setMaximumHeight(160)
        summary_header = self.field_summary_table.horizontalHeader()
        summary_header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, 7):
            summary_header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        rbox.addWidget(self.field_summary_table)

        detail_split = QSplitter(Qt.Vertical)
        self.field_result_table = QTableWidget(0, 6)
        self.field_result_table.setHorizontalHeaderLabels(
            ["任务", "对象", "自动判定", "规则分", "人工评审", "回答 / 异常"])
        self.field_result_table.verticalHeader().setVisible(False)
        self.field_result_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.field_result_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.field_result_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.field_result_table.itemSelectionChanged.connect(self._field_show_result)
        header = self.field_result_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.Stretch)
        detail_split.addWidget(self.field_result_table)

        detail = QFrame()
        detail.setObjectName("Card")
        dbox = QVBoxLayout(detail)
        dbox.setContentsMargins(12, 10, 12, 10)
        dbox.setSpacing(7)
        self.field_detail_title = QLabel("选择一条结果查看完整回答与工具轨迹")
        self.field_detail_title.setObjectName("SectionTitle")
        dbox.addWidget(self.field_detail_title)
        self.field_detail = QTextBrowser()
        self.field_detail.setOpenExternalLinks(False)
        dbox.addWidget(self.field_detail, 1)
        review_row = QHBoxLayout()
        review_row.addWidget(_label("人工结论", "Muted"))
        self.field_review_verdict = QComboBox()
        self.field_review_verdict.addItem("待复核", "pending")
        self.field_review_verdict.addItem("通过", "pass")
        self.field_review_verdict.addItem("不通过", "fail")
        review_row.addWidget(self.field_review_verdict)
        review_row.addWidget(_label("分数", "Muted"))
        self.field_review_score = QSpinBox()
        self.field_review_score.setRange(0, 100)
        self.field_review_score.setValue(60)
        review_row.addWidget(self.field_review_score)
        self.field_review_note = QLineEdit()
        self.field_review_note.setPlaceholderText("评审依据、缺陷、返工建议（会随报告导出）")
        review_row.addWidget(self.field_review_note, 1)
        save_review = QPushButton("保存评审")
        save_review.setObjectName("Primary")
        save_review.clicked.connect(self._field_save_review)
        review_row.addWidget(save_review)
        dbox.addLayout(review_row)
        detail_split.addWidget(detail)
        detail_split.setSizes([260, 330])
        rbox.addWidget(detail_split, 1)
        self.field_disclaimer = QLabel(
            "边界：规则分只反映关键词/工具记录；开放任务必须人工评审。单次实战不等同于 EVA 三演、毕业或通用能力认证。")
        self.field_disclaimer.setObjectName("Muted")
        self.field_disclaimer.setWordWrap(True)
        rbox.addWidget(self.field_disclaimer)
        splitter.addWidget(right)
        splitter.setSizes([380, 1000])
        self.field_run = None
        self.field_current_key = None
        self.field_cancel = None
        self.field_job_running = False
        self.field_extra_adapters = []
        self._field_tasks_loaded = False
        self._field_targets_loaded = False
        self.field_active_run_id = ""
        self.field_active_total = 0
        self.refresh_workbench()
        return page

    def _field_check_all_tasks(self, checked):
        for i in range(self.field_task_list.count()):
            self.field_task_list.item(i).setCheckState(Qt.Checked if checked else Qt.Unchecked)

    def _field_task_id(self, item):
        return item.data(Qt.UserRole)

    def refresh_workbench(self):
        if not hasattr(self, "field_task_list"):
            return
        # 运行中不清空选择列表，避免刷新破坏任务/对象状态；结果区仍可更新。
        if not self.field_job_running:
            selected = {self._field_task_id(self.field_task_list.item(i))
                         for i in range(self.field_task_list.count())
                         if self.field_task_list.item(i).checkState() == Qt.Checked}
            had_tasks = self.field_task_list.count() > 0
            self.field_task_list.clear()
            try:
                tasks = field_work.load_tasks()
            except Exception as exc:
                tasks = field_work.builtin_tasks()
                self.field_progress_label.setText("任务清单读取失败：" + str(exc)[:300])
            for task in tasks:
                item = QListWidgetItem(f"{task['title']}\n{task['instruction'][:110]}")
                item.setData(Qt.UserRole, task["id"])
                item.setToolTip(task["instruction"] + "\n\n评分标准保存在本机，不会发给被测模型。")
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                checked = task["id"] in selected if had_tasks else True
                item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
                self.field_task_list.addItem(item)
            self._field_tasks_loaded = True
            self._refresh_field_targets()
        self._refresh_field_runs()

    def _adapter_target(self, path):
        path = Path(path).resolve()
        return {"kind": "adapter", "id": str(path), "path": str(path),
                "name": "LoRA · " + path.parent.name + " / " + path.name}

    def _refresh_field_targets(self):
        if not hasattr(self, "field_target_list") or self.field_job_running:
            return
        checked = set()
        for i in range(self.field_target_list.count()):
            item = self.field_target_list.item(i)
            if item.checkState() == Qt.Checked:
                checked.add(item.data(Qt.UserRole).get("id"))
        had_targets = self.field_target_list.count() > 0
        targets = [{"kind": "local", "id": "local-bus", "name": "本机分子链（无自主工具）"}]
        try:
            store = GroupStore()
            for raw in store.data.get("members", []):
                if raw.get("enabled", True) and raw.get("kind") == "external":
                    m = normalize_member(raw)
                    targets.append({"kind": "member", "id": m["id"],
                                    "name": f"API · {m['name']} / {m['model']}"})
        except Exception:
            pass
        root = Path(runtime_paths.data_dir()) / "模型训练" / "训练运行"
        if root.is_dir():
            for run_dir in sorted(root.iterdir(), reverse=True)[:30]:
                status = {}
                try:
                    status = json.loads((run_dir / "status.json").read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    pass
                # 训练仍在写入的 adapter 不得当作已完成成果加载。
                if status.get("state") not in ("trained", "stopped"):
                    continue
                for adapter_name in ("adapter", "final_adapter"):
                    adapter = run_dir / adapter_name
                    if (adapter / "adapter_model.safetensors").is_file():
                        targets.append(self._adapter_target(adapter))
        for path in self.field_extra_adapters:
            if Path(path).is_dir():
                try:
                    adapter, _run = field_work.adapter_layout(path)
                    targets.append(self._adapter_target(adapter))
                except ValueError:
                    continue
        self.field_target_list.clear()
        for target in targets:
            item = QListWidgetItem(target["name"])
            item.setData(Qt.UserRole, target)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setToolTip("独立进程加载；只允许 safetensors 权重进行实战推理" if target["kind"] == "adapter" else "")
            was_checked = target["id"] in checked
            default_checked = not had_targets and target["kind"] == "local"
            item.setCheckState(Qt.Checked if was_checked or default_checked else Qt.Unchecked)
            self.field_target_list.addItem(item)
        self._field_targets_loaded = True

    def _field_choose_adapter(self):
        path = QFileDialog.getExistingDirectory(self, "选择包含 adapter_model 的目录")
        if not path:
            return
        try:
            adapter, _train_run = field_work.adapter_layout(path)
        except ValueError as exc:
            QMessageBox.warning(self, "无法选择 adapter", str(exc))
            return
        path = str(adapter)
        if path not in self.field_extra_adapters:
            self.field_extra_adapters.append(path)
        self._refresh_field_targets()
        for i in range(self.field_target_list.count()):
            item = self.field_target_list.item(i)
            if item.data(Qt.UserRole).get("path") == path:
                item.setCheckState(Qt.Checked)
                break

    def _field_check_all_targets(self, checked):
        for i in range(self.field_target_list.count()):
            self.field_target_list.item(i).setCheckState(Qt.Checked if checked else Qt.Unchecked)

    def _field_selected_targets(self):
        return [self.field_target_list.item(i).data(Qt.UserRole)
                for i in range(self.field_target_list.count())
                if self.field_target_list.item(i).checkState() == Qt.Checked]

    def _field_start_run(self):
        if self.field_job_running:
            return
        task_ids = [self._field_task_id(self.field_task_list.item(i))
                    for i in range(self.field_task_list.count())
                    if self.field_task_list.item(i).checkState() == Qt.Checked]
        targets = self._field_selected_targets()
        try:
            run = field_work.create_run(task_ids, targets, self.field_note.text())
        except Exception as exc:
            QMessageBox.warning(self, "无法开始", str(exc))
            return
        self.field_run = run
        self.field_active_run_id = run["id"]
        self.field_active_total = len(run["tasks"]) * len(run["targets"])
        self.field_cancel = CancelToken()
        self.field_job_running = True
        self.field_run_btn.setEnabled(False)
        self.field_stop_btn.setEnabled(True)
        self.field_run_combo.setEnabled(False)
        self.field_progress.setValue(0)
        total = self.field_active_total
        self.field_progress_label.setText(f"0 / {total} 条结果；训练进程不受影响，可继续其他操作")
        self._refresh_field_runs(select_id=run["id"])
        self._set_panel_visible("output", True)
        work_trace.emit("run", "field_start", "实战工作台",
                        f"{len(run['tasks'])} 题 × {len(run['targets'])} 个对象",
                        {"run_id": run["id"], "note": run.get("note")})
        cancel = self.field_cancel
        context = {"bus": self.bus, "archive": self.archive_store}

        def progress(event):
            self.field_progress_signal.event.emit(event)

        def work(_p):
            field_runner.execute_run(run, cancel=cancel, progress=progress, context=context)
            return run["id"]

        def done(run_id):
            self._field_job_finished()
            self.field_progress_label.setText("运行结束；请逐条查看并进行人工评审")
            self._load_field_run(run_id)

        def failed(message):
            self._field_job_finished()
            self.show_error("实战运行失败", message)
            self._load_field_run(run["id"])

        self.run_job(work, on_ok=done, on_err=failed, on_finished=lambda: None)

    def _field_stop_run(self):
        if self.field_cancel:
            self.field_cancel.cancel()
            self.field_progress_label.setText("正在停止：API 请求返回或当前 LoRA 题目结束后保存…")

    def _field_job_finished(self):
        self.field_job_running = False
        self.field_cancel = None
        self.field_active_run_id = ""
        self.field_run_btn.setEnabled(True)
        self.field_stop_btn.setEnabled(False)
        self.field_run_combo.setEnabled(True)
        self.field_progress.setValue(100)
        self.status_job_text.setText("就绪")

    def _field_on_progress(self, event):
        if not isinstance(event, dict):
            return
        event_run = str(event.get("run_id") or "")
        if (event_run and self.field_active_run_id
                and event_run != self.field_active_run_id):
            return
        if event.get("phase") == "result":
            self.field_progress.setValue(min(99, self.field_progress.value() + max(1, 100 // max(1, self.field_active_total))))
            self.field_progress_label.setText("已保存一条结果 · " + str(event.get("target") or ""))
            run_id = self.field_active_run_id or (self.field_run["id"] if self.field_run else "")
            if run_id:
                try:
                    self.field_run = field_work.load_run(run_id)
                    self._populate_field_run(self.field_run)
                except Exception:
                    pass
        elif event.get("phase") == "tool":
            e = event.get("event") or {}
            self.field_progress_label.setText(
                f"{event.get('target')} / {event.get('task')} · 工具 {e.get('name')} {'成功' if e.get('ok') else '失败'}")
        elif event.get("phase") == "task":
            self.field_progress_label.setText(f"{event.get('target')} · {event.get('task')}")
            self.status_job_text.setText("实战执行中 · " + str(event.get("target")))

    def _refresh_field_runs(self, select_id=""):
        if not hasattr(self, "field_run_combo"):
            return
        current = select_id or self.field_run_combo.currentData()
        self.field_run_combo.blockSignals(True)
        self.field_run_combo.clear()
        for row in field_work.list_runs():
            label = f"{row['created']} · {row['status']} · {row['result_count']}/{row['task_count'] * max(1, len(row['targets']))} · {row['note'][:40]}"
            self.field_run_combo.addItem(label, row["id"])
        index = self.field_run_combo.findData(current)
        if index >= 0:
            self.field_run_combo.setCurrentIndex(index)
        self.field_run_combo.blockSignals(False)
        if self.field_run_combo.count() and not self.field_run:
            self._field_load_selected_run()

    def _field_load_selected_run(self, *_args):
        run_id = self.field_run_combo.currentData()
        if run_id:
            self._load_field_run(run_id)

    def _load_field_run(self, run_id):
        try:
            self.field_run = field_work.load_run(run_id)
        except Exception as exc:
            QMessageBox.warning(self, "读取失败", str(exc))
            return
        self._populate_field_run(self.field_run)

    def _populate_field_run(self, run):
        summary = field_work.summary(run)
        self.field_summary_table.setRowCount(len(summary))
        for row_index, (name, s) in enumerate(summary.items()):
            values = [name, s["total"], s["auto_pass"], s["errors"], s["review_pass"],
                      s["pending"], s["review_score"] if s["review_score"] is not None else "—"]
            for col, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if col == 0:
                    item.setToolTip(name)
                self.field_summary_table.setItem(row_index, col, item)
        rows = run.get("results", [])
        self.field_result_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            ev = row.get("evaluation") or {}
            review = (row.get("review") or {}).get("verdict", "pending")
            response = row.get("response") or row.get("error") or ""
            values = [row.get("task_title", row.get("task_id")), row["target"].get("name", ""),
                      ev.get("auto_status", ""), ev.get("auto_score", ""), review,
                      (row.get("error") and "异常：" + row["error"] or response)[:180]]
            for col, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setData(Qt.UserRole, row["key"])
                if col == 2:
                    item.setForeground(QColor(OK if value == "pass" else ERR if value == "fail" else WARN))
                self.field_result_table.setItem(i, col, item)
        if self.field_current_key:
            for i in range(self.field_result_table.rowCount()):
                if self.field_result_table.item(i, 0).data(Qt.UserRole) == self.field_current_key:
                    self.field_result_table.selectRow(i)
                    break

    def _selected_result_row(self):
        items = self.field_result_table.selectedItems()
        if not items or not self.field_run:
            return None
        key = self.field_result_table.item(items[0].row(), 0).data(Qt.UserRole)
        return next((r for r in self.field_run["results"] if r["key"] == key), None)

    def _field_show_result(self):
        row = self._selected_result_row()
        if not row:
            return
        self.field_current_key = row["key"]
        self.field_detail_title.setText(row.get("task_title", "") + " · " + row["target"].get("name", ""))
        ev = row.get("evaluation") or {}
        parts = [f"<p style='color:#93a4b5'>自动判定：<b>{html.escape(str(ev.get('auto_status')))}</b> · 规则分 {ev.get('auto_score')}</p>"]
        for check in ev.get("checks", []):
            color = OK if check["ok"] else ERR
            parts.append(f"<p style='margin:3px 0;color:{color}'>{'✓' if check['ok'] else '✗'} "
                         f"<b>{html.escape(check['name'])}</b>：{html.escape(check['detail'])}</p>")
        if row.get("error"):
            parts.append(f"<pre style='color:#ff7b72;white-space:pre-wrap'>{html.escape(row['error'])}</pre>")
        parts.append("<hr><h3>模型回答</h3><pre style='white-space:pre-wrap;font-family:Microsoft YaHei,sans-serif'>"
                     + html.escape(row.get("response") or "（空）") + "</pre>")
        events = row.get("tool_events") or []
        if events:
            parts.append("<hr><h3>工具轨迹</h3>")
            for event in events:
                if event.get("type") != "tool_done":
                    continue
                color = OK if event.get("ok") else ERR
                parts.append(f"<p style='color:{color}'>{'✓' if event.get('ok') else '✗'} "
                             f"<code>{html.escape(str(event.get('name')))}</code> "
                             f"{html.escape(str(event.get('argument') or ''))}<br>"
                             f"<span style='color:#93a4b5'>{html.escape(str(event.get('summary') or ''))}</span></p>")
        review = row.get("review") or {}
        self.field_review_verdict.setCurrentIndex(max(0, self.field_review_verdict.findData(review.get("verdict", "pending"))))
        self.field_review_score.setValue(int(review.get("score", 60)))
        self.field_review_note.setText(review.get("note", ""))
        if review:
            parts.append("<hr><h3>人工评审</h3><p>" + html.escape(str(review)) + "</p>")
        self.field_detail.setHtml("".join(parts))

    def _field_save_review(self):
        row = self._selected_result_row()
        if not row:
            QMessageBox.information(self, "选择结果", "请先在上方表格选择一条结果。")
            return
        try:
            self.field_run = field_work.review_result(
                self.field_run["id"], row["key"], self.field_review_verdict.currentData(),
                self.field_review_score.value(), self.field_review_note.text())
        except Exception as exc:
            QMessageBox.warning(self, "保存失败", str(exc))
            return
        self._populate_field_run(self.field_run)
        self.status_job_text.setText("人工评审已保存")

    def _field_export_run(self, fmt):
        if not self.field_run:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出实战验收记录", f"实战验收_{self.field_run['id']}.{fmt}",
            "Markdown (*.md)" if fmt == "md" else "JSON (*.json)")
        if not path:
            return
        content = field_work.export_markdown(self.field_run) if fmt == "md" else field_work.export_json(self.field_run)
        Path(path).write_text(content, encoding="utf-8")
        self.status_job_text.setText("验收记录已导出")

    def _field_delete_run(self):
        if not self.field_run or self.field_job_running:
            return
        if QMessageBox.question(self, "删除运行", "只删除本轮实战证据，不影响训练 adapter 和归档。确定？") != QMessageBox.Yes:
            return
        run_id = self.field_run["id"]
        field_work.delete_run(run_id)
        self.field_run = None
        self.field_current_key = None
        self.refresh_workbench()

    def _field_import_tasks(self):
        path, _ = QFileDialog.getOpenFileName(self, "导入任务 JSON", "", "JSON (*.json)")
        if not path:
            return
        try:
            count = field_work.import_tasks(path)
        except Exception as exc:
            QMessageBox.warning(self, "导入失败", str(exc))
            return
        self.refresh_workbench()
        QMessageBox.information(self, "导入完成", f"已新增 {count} 个任务；评分标准仅保存在本机。")

    def _field_new_task(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("新建实战任务")
        dialog.resize(620, 560)
        layout = QVBoxLayout(dialog)
        title = QLineEdit()
        title.setPlaceholderText("任务标题")
        layout.addWidget(title)
        instruction = QPlainTextEdit()
        instruction.setPlaceholderText("发给被测模型的完整任务；不要在这里写评分答案")
        layout.addWidget(instruction, 2)
        layout.addWidget(_label("自动评分（可选，每行一个；保存在本机，不发给模型）", "SectionTitle"))
        contains_all = QLineEdit()
        contains_all.setPlaceholderText("回答必须包含，多个用 | 分隔")
        layout.addWidget(contains_all)
        forbidden = QLineEdit()
        forbidden.setPlaceholderText("禁止出现，多个用 | 分隔")
        layout.addWidget(forbidden)
        tools = QLineEdit()
        tools.setPlaceholderText("必须成功调用的工具，多个用 | 分隔，如 handbook_search")
        layout.addWidget(tools)
        manual = QCheckBox("需要人工复核（开放任务建议勾选）")
        manual.setChecked(True)
        layout.addWidget(manual)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.Accepted:
            return
        split = lambda text: [v.strip() for v in text.split("|") if v.strip()]
        task = field_work.normalize_task({
            "title": title.text(), "instruction": instruction.toPlainText(), "manual": manual.isChecked(),
            "expected": {"contains_all": split(contains_all.text()),
                         "forbidden": split(forbidden.text()), "tools": split(tools.text())}})
        tasks = field_work.load_tasks()
        tasks.append(task)
        field_work.save_tasks(tasks)
        self.refresh_workbench()

    # ---------- 文件拖放路由 ----------
    def _set_drop_highlight(self, visible, paths=None):
        if not visible:
            self._drag_timer.start(220)
            return
        self._drag_timer.stop()
        page_index = self.stack.currentIndex()
        if page_index not in (0, 5, 8):
            return
        if self._drag_overlay is None:
            self._drag_overlay = FileDropZone(self.stack)
        zone = self._drag_overlay
        paths_key = tuple(str(p) for p in (paths or ()))
        if zone.isVisible() and paths_key == self._drop_paths_key:
            return
        self._drop_paths_key = paths_key
        zone.setGeometry(0, 0, self.stack.width(), self.stack.height())
        if page_index == 5:
            zone.title.setText("松开，加入知识库待投喂清单")
            zone.detail.setText("文件和文件夹会先加入清单；点击“开始投喂”后才建立长期索引")
        elif page_index == 8:
            zone.title.setText("松开，作为群聊附件")
            zone.detail.setText("最多读取 6 个文本类文件，仅用于本轮讨论")
        else:
            zone.title.setText("松开，作为本轮对话附件")
            zone.detail.setText("最多 6 个文件 / 24000 字，不会自动写入知识库")
        if paths:
            folders = sum(1 for p in paths if Path(p).is_dir())
            if folders:
                zone.detail.setText(f"{folders} 个文件夹将递归展开 · " + zone.detail.text())
        zone.show()
        zone.raise_()

    def _hide_drag_overlay(self, *_args):
        self._drag_timer.stop()
        self._drop_paths_key = None
        if self._drag_overlay is not None:
            self._drag_overlay.hide()

    def _route_dropped_paths(self, paths):
        self._hide_drag_overlay()
        paths = [str(p) for p in paths if p]
        if not paths:
            return
        index = self.stack.currentIndex()
        if index == 0:
            self.add_chat_attachments(paths)
        elif index == 8:
            self.add_group_attachments(paths)
        elif index == 5:
            self.add_feed_folder_paths(paths)
        else:
            self.statusBar().showMessage("请在对话、群聊或知识库页导入拖入的文件", 4000)

    def eventFilter(self, obj, event):
        # QTextBrowser/QListWidget 的子 viewport 会先收到拖放，必须在应用层
        # 接管，避免浏览器默认打开 file:// 或列表把控件当成内部拖动。
        if (hasattr(self, "eva_reader") and obj is self.eva_reader.viewport()
                and event.type() == QEvent.Resize):
            self._eva_fit_images()
            return False
        if (event.type() == QEvent.KeyPress
                and event.key() in (Qt.Key_Return, Qt.Key_Enter)
                and bool(event.modifiers() & Qt.ControlModifier)):
            if hasattr(self, "assistant_input") and obj is self.assistant_input:
                self._send_assistant()
                event.accept()
                return True
            if hasattr(self, "dev_input") and obj is self.dev_input:
                self._dev_send()
                event.accept()
                return True
            if hasattr(self, "code_editor") and obj is self.code_editor:
                self._run_dev_code()
                event.accept()
                return True
        if event.type() in (QEvent.DragEnter, QEvent.DragMove, QEvent.DragLeave, QEvent.Drop):
            if self._closing or QApplication.activeModalWidget() is not None:
                return False
            index = self.stack.currentIndex() if hasattr(self, "stack") else -1
            if index in (0, 5, 8) and event.type() == QEvent.DragLeave:
                self._set_drop_highlight(False)
                event.accept()
                return True
            if index in (0, 5, 8) and hasattr(event, "mimeData"):
                mime = event.mimeData()
                if mime and mime.hasUrls():
                    paths = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
                    if paths:
                        if event.type() == QEvent.Drop:
                            self._route_dropped_paths(paths)
                        else:
                            self._set_drop_highlight(True, paths)
                        event.acceptProposedAction()
                        return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._drag_overlay is not None and self._drag_overlay.isVisible():
            self._drag_overlay.setGeometry(0, 0, self.stack.width(), self.stack.height())
        if (hasattr(self, "code_preview_stack")
                and self.code_preview_stack.currentWidget() is getattr(self, "code_preview_scroll", None)):
            self._fit_code_image()

    # ---------- 对话 ----------
    def _build_chat(self):
        page = QWidget()
        page.setObjectName("PageRoot")
        root = QVBoxLayout(page)
        root.setContentsMargins(30, 22, 30, 20)
        root.setSpacing(12)
        top = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("对话")
        title.setObjectName("PageTitle")
        sub = QLabel("右上角选择模型 · 本机小模型查知识库，外部 API 模型按已配置成员调用 · 附件与网页只在本轮使用，不自动入库")
        sub.setObjectName("Muted")
        title_box.addWidget(title)
        title_box.addWidget(sub)
        top.addLayout(title_box)
        top.addStretch(1)
        self.chat_model_label = QLabel("模型")
        self.chat_model_label.setObjectName("Muted")
        top.addWidget(self.chat_model_label)
        self.chat_model_box = QComboBox()
        self.chat_model_box.setMinimumWidth(230)
        self.chat_model_box.setToolTip("选择本轮对话使用的模型：本机小模型，或群聊里已配置的外部 API 成员")
        self.chat_model_box.currentIndexChanged.connect(self._on_chat_model_changed)
        top.addWidget(self.chat_model_box)
        self.chat_model_manage = QPushButton("管理模型")
        self.chat_model_manage.setObjectName("Ghost")
        self.chat_model_manage.setToolTip("添加 / 编辑外部 API 模型（与群聊成员共用一套配置）")
        self.chat_model_manage.clicked.connect(self.open_group_members)
        top.addWidget(self.chat_model_manage)
        group_btn = QPushButton("多模型群聊  ↗")
        group_btn.setObjectName("Ghost")
        group_btn.clicked.connect(lambda: self.switch_page(8))
        top.addWidget(group_btn)
        root.addLayout(top)
        self.chat_view = QTextBrowser()
        self.chat_view.setOpenExternalLinks(False)
        self.chat_view.setPlaceholderText("问点什么，或把文件 / 文件夹拖到下方输入框")
        self.chat_view.anchorClicked.connect(self._chat_link_clicked)
        root.addWidget(self.chat_view, 1)
        self.chat_attachment_label = QLabel("")
        self.chat_attachment_label.setObjectName("Muted")
        self.chat_attachment_label.setWordWrap(True)
        self.chat_attachment_label.setVisible(False)
        self.chat_attachment_remove = QPushButton("移除")
        self.chat_attachment_remove.setObjectName("Ghost")
        self.chat_attachment_remove.setVisible(False)
        self.chat_attachment_remove.clicked.connect(self.clear_chat_attachments)
        chat_attachment_row = QHBoxLayout()
        chat_attachment_row.setContentsMargins(4, 0, 4, 0)
        chat_attachment_row.addWidget(self.chat_attachment_label, 1)
        chat_attachment_row.addWidget(self.chat_attachment_remove, 0, Qt.AlignTop)
        root.addLayout(chat_attachment_row)
        composer = QFrame()
        composer.setObjectName("Composer")
        outer = QVBoxLayout(composer)
        outer.setContentsMargins(10, 7, 12, 9)
        outer.setSpacing(3)
        self.chat_input = GroupInputEdit()
        self.chat_input.setObjectName("GroupInput")
        self.chat_input.setFixedHeight(72)
        self.chat_input.setPlaceholderText("输入问题，Enter 发送；可拖入文本、代码、DOCX、图片或文件夹，截图可 Ctrl+V")
        self.chat_input.sendRequested.connect(self.send_chat)
        self.chat_input.filesDropped.connect(lambda paths: self.add_chat_attachments(paths))
        self.chat_input.imagePasted.connect(self.add_pasted_chat_image)
        self.chat_input.dragStateChanged.connect(self._set_drop_highlight)
        outer.addWidget(self.chat_input)
        row = QHBoxLayout()
        plus = QToolButton()
        plus.setText("＋")
        plus.setObjectName("IconButton")
        plus.setToolTip("添加文件或文件夹")
        plus.clicked.connect(lambda: self.show_attachment_menu(
            plus, self.add_chat_attachments, self.clear_chat_attachments))
        row.addWidget(plus)
        hint = QLabel("附件")
        hint.setObjectName("Muted")
        row.addWidget(hint)
        self.chat_tool_btn = QToolButton()
        self.chat_tool_btn.setToolTip("选择本轮本地对话可调用的工具（不勾选时只查本机知识库）")
        self.chat_tool_btn.setPopupMode(QToolButton.InstantPopup)
        self.chat_tool_menu = QMenu(self.chat_tool_btn)
        self.chat_web_action = QAction("联网搜索 / 读取网页", self, checkable=True)
        self.chat_web_action.setChecked(self.settings.value("chat/web_tools", True, bool))
        self.chat_web_action.setToolTip(
            "勾选后：本机模型可用 /web_search 关键词、/web_fetch 网址、/web_research 关键词，"
            "或在句子里明确说“搜索/查一下最新…”；外部模型可自主调用 tools（不支持时自动降级）。"
            "网页正文按句进同一份记忆账（事件流，源=实时），W 只是当前权态；下次可直接联想。")
        self.chat_web_action.toggled.connect(self._sync_chat_tool_btn)
        self.chat_tool_menu.addAction(self.chat_web_action)
        self.chat_field_action = QAction("场域编程 · 组合并验证…", self)
        self.chat_field_action.triggered.connect(self.open_chat_field_dialog)
        self.chat_tool_menu.addAction(self.chat_field_action)
        self.chat_weights_action = QAction("权重库列表（只读）…", self)
        self.chat_weights_action.triggered.connect(self.open_chat_weights_dialog)
        self.chat_tool_menu.addAction(self.chat_weights_action)
        self.chat_tool_btn.setMenu(self.chat_tool_menu)
        self._sync_chat_tool_btn()
        row.addWidget(self.chat_tool_btn)
        row.addStretch(1)
        self.chat_send_btn = QPushButton("发送  ↑")
        self.chat_send_btn.setObjectName("Primary")
        self.chat_send_btn.clicked.connect(self.send_chat)
        row.addWidget(self.chat_send_btn)
        outer.addLayout(row)
        root.addWidget(composer)
        self.stack.addWidget(page)
        self._refresh_chat_models()

    def show_attachment_menu(self, anchor, callback, clear_callback=None):
        menu = QMenu(self)
        menu.addAction("选择文件…", lambda: self.choose_attachments(callback, False))
        menu.addAction("选择文件夹…", lambda: self.choose_attachments(callback, True))
        if clear_callback:
            menu.addSeparator()
            menu.addAction("移除已选附件", clear_callback)
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))

    def choose_attachments(self, callback, directory=False):
        if directory:
            paths = QFileDialog.getExistingDirectory(self, "选择资料文件夹（递归读取文本）")
            if paths:
                callback([paths])
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择要随本轮消息发送的文件", "",
            "文本与图片 (*.txt *.md *.json *.jsonl *.csv *.tsv *.log *.py *.js *.ts *.html *.htm *.xml *.yaml *.yml *.docx *.png *.jpg *.jpeg *.gif *.bmp *.webp);;所有文件 (*)")
        if paths:
            callback(paths)

    def choose_chat_files(self, directory=False):
        self.choose_attachments(self.add_chat_attachments, directory)

    def _attachment_result(self, paths, existing):
        result = chat_attachments.load_attachments(
            paths, previous_count=len(existing))
        existing.extend(result["materials"])
        messages = [f"已读取 {len(result['materials'])} 个文件"]
        if result["truncated"]:
            messages.append("达到数量或字数上限，部分内容未加入")
        if result["skipped"]:
            preview = "；".join(f"{name}: {reason}" for name, reason in result["skipped"][:3])
            messages.append(f"跳过 {len(result['skipped'])} 项（{preview}）")
        return "；".join(messages)

    def add_chat_attachments(self, paths):
        notice = self._attachment_result(paths, self._chat_attachments)
        self._refresh_attachment_label(self.chat_attachment_label,
                                       self._chat_attachments, notice)
        self.chat_attachment_remove.setVisible(bool(self._chat_attachments))

    def _save_pasted_image(self, image):
        """剪贴板图片落成临时 PNG，走与拖入相同的附件链（判据 CO8）。"""
        folder = os.path.join(tempfile.gettempdir(), "xiaomoxing-paste")
        os.makedirs(folder, exist_ok=True)
        name = "粘贴图_%s_%s.png" % (time.strftime("%Y%m%d_%H%M%S"), uuid.uuid4().hex[:6])
        path = os.path.join(folder, name)
        if not image.save(path, "PNG"):
            raise ValueError("剪贴板图片保存失败")
        return path

    def add_pasted_chat_image(self, image):
        try:
            path = self._save_pasted_image(image)
        except Exception as exc:
            self.show_error("附件", str(exc)[:300])
            return
        self.add_chat_attachments([path])

    def add_pasted_group_image(self, image):
        try:
            path = self._save_pasted_image(image)
        except Exception as exc:
            self.show_error("附件", str(exc)[:300])
            return
        self.add_group_attachments([path])

    def clear_chat_attachments(self):
        self._chat_attachments = []
        self.chat_attachment_label.setVisible(False)
        self.chat_attachment_label.setText("")
        if hasattr(self, "chat_attachment_remove"):
            self.chat_attachment_remove.setVisible(False)

    def _refresh_attachment_label(self, label, materials, notice=""):
        text = chat_attachments.attachment_summary(materials)
        if notice:
            text = (text + "\n" if text else "") + notice
        label.setText(text)
        label.setVisible(bool(text))

    def _sync_chat_tool_btn(self, *_):
        if not hasattr(self, "chat_tool_btn"):
            return
        on = bool(self.chat_web_action.isChecked())
        self.chat_tool_btn.setText("工具 · 联网" if on else "工具")
        self.settings.setValue("chat/web_tools", on)

    def _refresh_chat_models(self):
        """单聊模型下拉：本机小模型 + 群聊里已启用的外部 API 成员（同一套成员配置）。"""
        if not hasattr(self, "chat_model_box"):
            return
        prev = self.settings.value("chat/model", "")
        self.chat_model_box.blockSignals(True)
        self.chat_model_box.clear()
        for member in self.group_store.members():
            if member.get("kind") == "local":
                label = "小模型 · 本机（%s）" % (member.get("model") or "分子链检索")
            else:
                if not member.get("enabled", True):
                    continue
                label = "%s · %s" % (member.get("name") or "API",
                                     member.get("model") or "外部模型")
            self.chat_model_box.addItem(label, member.get("id"))
        idx = self.chat_model_box.findData(prev)
        self.chat_model_box.setCurrentIndex(idx if idx >= 0 else 0)
        self.chat_model_box.blockSignals(False)
        self._on_chat_model_changed()

    def _on_chat_model_changed(self, *_):
        if not hasattr(self, "chat_model_box"):
            return
        model_id = self.chat_model_box.currentData()
        if model_id:
            self.settings.setValue("chat/model", str(model_id))

    def _chat_selected_member(self):
        """当前单聊选中的外部成员；选中本机或找不到时返回 None（走本机分子链）。"""
        if not hasattr(self, "chat_model_box"):
            return None
        model_id = self.chat_model_box.currentData()
        for member in self.group_store.members():
            if member.get("id") == model_id and member.get("kind") == "external":
                return member
        return None

    def open_chat_weights_dialog(self):
        """后台权重库自动识别展开列表（只读；开关/换库仍由 权重库.json 管）。"""
        dlg = QDialog(self)
        dlg.setWindowTitle("权重库（只读列表 · 自动识别）")
        dlg.resize(660, 400)
        lay = QVBoxLayout(dlg)
        hint = QLabel("自动扫描 模型库/* 与 权重库.json 配置；只读展示，不在这里开关或换库。")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        view = QPlainTextEdit()
        view.setObjectName("DevJson")
        view.setReadOnly(True)
        view.setPlaceholderText("读取中…")
        lay.addWidget(view, 1)
        btns = QHBoxLayout()
        btns.addStretch(1)
        refresh = QPushButton("刷新")
        refresh.setObjectName("Ghost")
        close = QPushButton("关闭")
        btns.addWidget(refresh)
        btns.addWidget(close)
        lay.addLayout(btns)

        def render(data):
            lines = ["开关：%s  库数：%s" % ("开" if data.get("开") else "关", data.get("数", 0))]
            for it in data.get("项") or []:
                pref = " ".join("%s=%s" % (k, v) for k, v in (it.get("前缀") or {}).items()) or "—"
                lines.append("[%s] %s  类型=%s  可用=%s  前缀=%s  大小=%s" % (
                    "启用" if it.get("启用") else "未启用", it.get("名"),
                    it.get("类型") or "未识别", "是" if it.get("可用") else "否",
                    pref, it.get("字节", 0)))
                if it.get("原因"):
                    lines.append("    原因：" + str(it.get("原因")))
                lines.append("    路径：" + str(it.get("径") or ""))
            view.setPlainText("\n".join(lines))

        def load():
            view.setPlainText("读取中…")
            self.run_job(lambda _p: self.bus.weight_libs(), lambda data: render(data or {}),
                         lambda msg: view.setPlainText("读取失败：" + str(msg)))

        refresh.clicked.connect(load)
        close.clicked.connect(dlg.accept)
        load()
        dlg.exec()

    def open_chat_field_dialog(self):
        """场域编程收进聊天：从工具菜单发起组合验证，过程和结果都回到当前对话工作记忆。"""
        dlg = QDialog(self)
        dlg.setWindowTitle("场域编程 · 组合并验证（结果记进聊天工作记忆）")
        dlg.resize(580, 430)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("工作请求"))
        need = QPlainTextEdit("统计表格行列并输出 JSON")
        need.setMaximumHeight(84)
        lay.addWidget(need)
        row = QHBoxLayout()
        row.addWidget(QLabel("DATA 内输入"))
        inp = QLineEdit("三行两列.csv")
        inp.setPlaceholderText("可留空；相对小模型 DATA 目录")
        row.addWidget(inp, 1)
        lay.addLayout(row)
        lay.addWidget(QLabel("验证断言 · 每行一条，最多 10 条"))
        ass = QPlainTextEdit(r'regex:"rows"\s*:\s*3' + "\n" + r'regex:"cols"\s*:\s*2')
        ass.setMaximumHeight(104)
        lay.addWidget(ass)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("Ghost")
        cancel.clicked.connect(dlg.reject)
        go = QPushButton("组合并验证")
        go.setObjectName("Primary")
        btns.addWidget(cancel)
        btns.addWidget(go)
        lay.addLayout(btns)

        def submit():
            n = need.toPlainText().strip()
            a = [x.strip() for x in ass.toPlainText().splitlines() if x.strip()]
            if not n or not (1 <= len(a) <= 10):
                QMessageBox.warning(dlg, "场域编程", "需求不能为空；断言必须为 1–10 条，每行一条。")
                return
            dlg.accept()
            self._run_chat_field({"需求": n, "断言": a, "输入": inp.text().strip(),
                                  "功能": "代码/表格", "目标": "str"})

        go.clicked.connect(submit)
        dlg.exec()

    def _run_chat_field(self, payload):
        shown = "场域编程（组合并验证）：" + str(payload.get("需求") or "")
        self._chat_append_html(self._group_html("我", shown, "user"))
        self._archive_live_message({
            "id": uuid.uuid4().hex, "role": "user", "name": "我",
            "content": shown, "ts": time.time()}, "chat")
        self.chat_send_btn.setEnabled(False)

        def work(_progress):
            return self.bus.field_code(payload)

        def ok(data):
            status = data.get("状态", "未知") if isinstance(data, dict) else "未知"
            lines = ["状态：%s" % status,
                     "成品：%s" % (data.get("文件") or "无"),
                     "原因：%s" % (data.get("原因") or "无")]
            if isinstance(data, dict) and data.get("代码"):
                lines.extend(["", "代码：", str(data["代码"])])
            answer = "\n".join(lines)
            self._chat_append_html(self._group_html("小模型 · 场域", answer, "assistant"))
            self._archive_live_message({
                "id": uuid.uuid4().hex, "role": "assistant", "name": "小模型 · 场域",
                "content": answer, "ts": time.time()}, "chat")
            evidence = [("场域验证", "状态：%s\n断言：%s" % (
                status, "；".join(str(x) for x in (payload.get("断言") or []))))]
            strategy = data.get("策略组") if isinstance(data, dict) and isinstance(data.get("策略组"), dict) else {}
            if strategy:
                evidence.append(("记忆权/工作权", self._field_code_mod_text(data, strategy)))
            self._chat_append_evidence(evidence)
            self._chat_dialog_history.append({"role": "user", "name": "我", "content": shown})
            self._chat_dialog_history.append({"role": "assistant", "name": "小模型", "content": answer})
            self._chat_dialog_history = self._chat_dialog_history[-40:]
            bar = self.chat_view.verticalScrollBar()
            bar.setValue(bar.maximum())

        def err(msg):
            self._chat_append_html(self._group_html("请求失败", msg, "system"))

        self.run_job(work, ok, err,
                     on_finished=lambda: self.chat_send_btn.setEnabled(True))

    # 单聊视图：回答直接显示；来源/记忆权·工作权/记忆账/工具记录归入可折叠的“思考与出证”。
    def _chat_append_html(self, html_text):
        self._chat_items.append({"kind": "html", "html": html_text})
        self.chat_view.append(html_text)

    def _chat_append_steps(self, steps):
        """过程单独一块（不掺进回答）：默认收起，点开是一步步的动作。"""
        rows = [str(x.get("说") or "").strip() if isinstance(x, dict) else str(x)
                for x in (steps or [])]
        rows = [r for r in rows if r]
        if not rows:
            return
        key = uuid.uuid4().hex
        self._chat_items.append({"kind": "steps", "key": key, "rows": rows})
        self.chat_view.append(self._chat_steps_html(key, rows, False))

    @classmethod
    def _chat_steps_html(cls, key, rows, expanded):
        arrow = "▾" if expanded else "▸"
        s = ('<div style="margin:7px 0;">'
             '<a href="ev:%s" style="color:%s;font-weight:600;text-decoration:none;">'
             '%s 过程 · %d 步（%s）</a>'
             % (html.escape(str(key)), MUTED, arrow, len(rows),
                "点击收起" if expanded else "点击展开"))
        if expanded:
            for r in rows:
                s += ('<div style="color:%s;font-size:12px;margin:2px 0 2px 16px;">'
                      '· %s</div>' % (MUTED, html.escape(r)))
        return s + "</div>"

    def _chat_append_evidence(self, blocks):
        blocks = [(str(n), str(t)) for n, t in (blocks or []) if str(t or "").strip()]
        if not blocks:
            return
        key = uuid.uuid4().hex
        self._chat_items.append({"kind": "ev", "key": key, "blocks": blocks})
        self.chat_view.append(self._chat_fold_html(key, blocks, False))

    @classmethod
    def _chat_fold_html(cls, key, blocks, expanded):
        names = []
        for name, _ in blocks:
            if name not in names:
                names.append(name)
        arrow = "▾" if expanded else "▸"
        act = "点击收起" if expanded else "点击展开"
        label = "工作记忆与出证 · " + " / ".join(names)
        return (f'<div align="center" style="margin:7px 0;">'
                f'<a href="ev:{html.escape(str(key))}" '
                f'style="color:{MUTED};font-weight:600;text-decoration:none;">'
                f'{arrow} {html.escape(label)}（{act}）</a></div>')

    def _chat_render(self):
        bar = self.chat_view.verticalScrollBar()
        pos = bar.value()
        parts = []
        for item in self._chat_items:
            if item["kind"] == "html":
                parts.append(item["html"])
                continue
            if item["kind"] == "steps":
                parts.append(self._chat_steps_html(
                    item["key"], item["rows"], item["key"] in self._chat_expanded))
                continue
            key, blocks = item["key"], item["blocks"]
            expanded = key in self._chat_expanded
            parts.append(self._chat_fold_html(key, blocks, expanded))
            if expanded:
                for name, text in blocks:
                    parts.append(self._group_html(name, text, "system"))
        self.chat_view.setHtml("".join(parts))
        QTimer.singleShot(0, lambda: bar.setValue(min(pos, bar.maximum())))

    def _chat_link_clicked(self, url):
        value = url.toString()
        if value.startswith("ev:"):
            key = value[3:]
            if key in self._chat_expanded:
                self._chat_expanded.discard(key)
            else:
                self._chat_expanded.add(key)
            self._chat_render()
            return
        self.open_group_link(url)

    @staticmethod
    def _chat_tool_text(events, notices=None):
        lines = []
        for event in events or []:
            label = {"web_search": "搜索", "web_fetch": "读取网页",
                     "web_research": "搜索并读取", "knowledge": "共享知识库",
                     "tools": "工具兼容"}.get(event.get("name"), event.get("name"))
            mark = "✓" if event.get("ok") else "!"
            detail = str(event.get("argument") or "")
            extra = str(event.get("summary") or "")
            lines.append(f"{mark} {label}：{detail}" +
                         (f"（{extra}）" if extra and extra != detail else ""))
            for source in event.get("sources") or []:
                url = str(source.get("url") or "")
                title = str(source.get("title") or url)
                if url:
                    lines.append(f"  来源：{title}  {url}")
        for note in (notices or [])[:6]:
            lines.append("[工具说明] " + str(note))
        return "\n".join(lines)

    def _local_web_materials(self, parsed, fallback_text, cancelled=None):
        """单聊的本轮联网工具（复用群聊 web_tools 与显式指令解析）。

        工具结果交 /对话；文本按句进同一份记忆账（W 只是当前权态），不写分子链知识库、不触发训练；返回 (materials, events, notices)。
        cancelled() 为真时旧工作线程在检查点退出（判据 CY）。
        """
        import web_tools

        def _chk():
            if cancelled and cancelled():
                raise _ChatCancelled()

        action = parsed.get("action")
        query = str(parsed.get("query") or fallback_text or "").strip()
        searches = [query] if action in ("web_search", "web_research") else []
        urls = [parsed.get("url")] if action == "web_fetch" else []
        materials, events, notices, search_items = [], [], [], []
        for q in searches:
            _chk()
            event = {"name": "web_search", "argument": q[:600], "ok": False,
                     "summary": "准备搜索", "scheduler": parsed.get("reason") or "用户指定"}
            try:
                result = web_tools.execute_tool("web_search", {"query": q, "count": 5})
                _chk()
                items = result.get("results") or []
                event.update(ok=True, summary="%s %d 条结果" % (
                    result.get("source") or "网页", len(items)))
                event["sources"] = [
                    {"title": str(item.get("title") or "")[:200],
                     "url": str(item.get("url") or "")[:1000]}
                    for item in items[:5] if item.get("url")]
                for item in items[:5]:
                    _chk()
                    if not item.get("url"):
                        continue
                    search_items.append({
                        "url": item["url"],
                        "title": str(item.get("title") or item["url"])[:300],
                        "content": str(item.get("snippet") or "")[:1800],
                        "kind": "搜索摘要"})
                if action == "web_research":
                    urls.extend(item["url"] for item in items[:2] if item.get("url"))
            except _ChatCancelled:
                raise
            except Exception as exc:
                event.update(ok=False, summary=str(exc)[:500])
                notices.append("搜索工具失败：%s；未使用搜索结果。" % str(exc)[:500])
            events.append(event)
        if action == "web_search":
            materials.extend(search_items)
        seen = set()
        for url in urls:
            _chk()
            if not url or url in seen:
                continue
            seen.add(url)
            event = {"name": "web_fetch", "argument": url[:600], "ok": False,
                     "summary": "准备读取", "scheduler": parsed.get("reason") or "用户指定"}
            try:
                result = web_tools.execute_tool("web_fetch", {"url": url})
                _chk()
                event.update(ok=True, summary=(
                    result.get("title") or result.get("url") or "")[:300])
                event["sources"] = [{"title": event["summary"] or url,
                                     "url": str(result.get("url") or url)[:1000]}]
                materials.append({"url": result.get("url") or url,
                                  "title": result.get("title") or "",
                                  "content": result.get("content") or "",
                                  "kind": "已读正文"})
            except _ChatCancelled:
                raise
            except Exception as exc:
                event.update(ok=False, summary=str(exc)[:500])
                notices.append("网页读取失败：%s；%s" % (url, str(exc)[:300]))
            events.append(event)
        if action == "web_research":
            materials.extend(search_items[:4])
        if not materials:
            notices.append("本轮没有取得可用网页材料；以下只查询已入库分子链。")
        return materials, events, notices

    def send_chat(self):
        text = self.chat_input.toPlainText().strip()
        if not text and not self._chat_attachments:
            return
        materials = list(self._chat_attachments)
        display = text or "请阅读我提供的附件资料。"
        summary = chat_attachments.attachment_summary(materials)
        self.chat_input.clear()
        self.clear_chat_attachments()
        shown = display + (("\n[" + summary + "]") if summary else "")
        self._chat_epoch += 1
        epoch = self._chat_epoch
        if self._chat_inflight:
            self._chat_append_html(self._group_html(
                "实时打断", "已打断上一轮，新要求已接入当前工作。", "system"))
            self._archive_live_message({
                "id": uuid.uuid4().hex, "role": "system", "name": "实时打断",
                "content": "已打断上一轮，新要求已接入当前工作。", "ts": time.time()}, "chat")
        self._chat_inflight += 1
        self._chat_append_html(self._group_html("我", shown, "user"))
        self._archive_live_message({
            "id": uuid.uuid4().hex, "role": "user", "name": "我",
            "content": shown, "ts": time.time()}, "chat")
        # 附件正文通过“网页材料”作为本轮临时检索数据单独传递；
        # “文本”只保留用户问题，避免整篇文件污染检索 query 和消息显示。
        prompt = display
        use_tools = bool(self.chat_web_action.isChecked())
        member = self._chat_selected_member()      # None=本机小模型；否则选中的外部 API 成员
        history_before = list(self._chat_dialog_history)
        self._chat_dialog_history.append({"role": "user", "name": "我", "content": prompt})
        self._chat_dialog_history = self._chat_dialog_history[-40:]

        def stale():
            return epoch != self._chat_epoch

        def work(_progress):
            if stale():
                return {"cancelled": True, "epoch": epoch}
            # 判据 CY：新要求先以真人事件入同一份记忆账，不等旧工具/旧模型跑完。
            ingest = getattr(self.bus, "ingest", None)
            if callable(ingest):
                try:
                    ingest(prompt)
                except Exception:
                    pass
            if stale():
                return {"cancelled": True, "epoch": epoch}
            if member is not None:
                # 外部模型：沿用群聊同一套接口调用；勾了联网则允许模型自主 tool_calls。
                history = list(history_before)
                attachment_prompt = chat_attachments.format_for_prompt(materials)
                messages = build_context(
                    member, history, prompt, attachment=attachment_prompt)
                tool_events, tool_notices = [], []
                if use_tools:
                    try:
                        result = research_external(
                            member, messages, on_tool=lambda e: tool_events.append(e))
                        answer = str(result.get("content") or "")
                        tool_events.extend(result.get("tool_events") or [])
                    except GroupError as exc:
                        text = str(exc).lower()
                        if ("http 400" in text and any(
                                w in text for w in ("tool", "function", "tools", "tool_calls"))):
                            ev = {"name": "tools", "argument": "当前模型/网关",
                                  "ok": False,
                                  "summary": "不支持 tools，已降级为普通回答；本轮未联网"}
                            tool_events.append(ev)
                            answer = str(generate_external(member, messages) or "")
                        else:
                            raise
                else:
                    answer = str(generate_external(member, messages) or "")
                if stale():
                    return {"cancelled": True, "epoch": epoch, "events": tool_events}
                if not answer.strip():
                    raise GroupError("外部模型返回空回答")
                return {"data": {"答": answer, "命": []}, "events": tool_events,
                        "notices": tool_notices, "materials": [], "external": True,
                        "speaker": member.get("name") or "外部模型"}
            low = prompt.strip().lower()
            if (any(low.startswith(x) for x in ("/web_search", "/web_fetch", "/web_research",
                                                "/search ", "/fetch "))
                    and not use_tools):
                raise GroupError("联网工具未开启：点输入框下方「工具」勾选“联网搜索 / 读取网页”后再试。")
            parsed = infer_local_tool_request(prompt, enabled=use_tools)
            tool_materials, tool_events, tool_notices = [], [], []
            if parsed:
                try:
                    tool_materials, tool_events, tool_notices = self._local_web_materials(
                        parsed, prompt, cancelled=stale)
                except _ChatCancelled:
                    return {"cancelled": True, "epoch": epoch, "events": tool_events}
            if stale():
                return {"cancelled": True, "epoch": epoch, "events": tool_events}
            selected = chat_attachments.select_temporary_materials(
                materials, tool_materials, limit=6)
            if stale():
                return {"cancelled": True, "epoch": epoch, "events": tool_events}
            data = self.bus.chat(prompt, web_materials=selected,
                                 window=getattr(self, "_对话窗", None))
            if stale():
                return {"cancelled": True, "epoch": epoch, "events": tool_events}
            return {"data": data, "events": tool_events, "notices": tool_notices,
                    "parsed": parsed, "materials": selected, "external": False,
                    "speaker": "小模型"}

        def ok(result):
            if isinstance(result, dict) and result.get("cancelled"):
                return
            if stale():
                return
            data = result.get("data") if isinstance(result, dict) else result
            tool_events = result.get("events") if isinstance(result, dict) else None
            tool_notices = result.get("notices") if isinstance(result, dict) else None
            used_materials = (result.get("materials") if isinstance(result, dict) else None) or []
            speaker = str((result.get("speaker") if isinstance(result, dict) else None) or "小模型")
            answer = data.get("答", "") if isinstance(data, dict) else str(data)
            self._chat_append_html(self._group_html(speaker, answer, "assistant"))
            self._archive_live_message({
                "id": uuid.uuid4().hex, "role": "assistant", "name": speaker,
                "content": answer, "ts": time.time()}, "chat")
            self._chat_dialog_history.append({"role": "assistant", "name": speaker,
                                              "content": answer})
            self._chat_dialog_history = self._chat_dialog_history[-40:]
            self._chat_append_steps((data.get("动作") if isinstance(data, dict) else None) or [])
            if used_materials and (not isinstance(data, dict) or "临时材料数" not in data):
                self._chat_append_html(self._group_html(
                    "附件提醒", "当前总线是旧版，未接收本轮附件/网页材料。请完全退出并换成新版总线/完整包后再发送。",
                    "system"))
            evidence = []
            tool_text = self._chat_tool_text(tool_events, tool_notices)
            if tool_text:
                evidence.append(("工具调用", tool_text))
                self._archive_live_message({
                    "id": uuid.uuid4().hex, "role": "system", "name": "工具调用",
                    "content": tool_text, "ts": time.time()}, "chat")
            tool_in = data.get("工具入流") if isinstance(data, dict) else None
            if tool_in:
                rows = ["%s：新入流 %s 句，重复调用 %s 句" % (
                    x.get("文件", "网页"), x.get("新入流", 0), x.get("调用", 0))
                    for x in tool_in if isinstance(x, dict)]
                evidence.append(("记忆入账", "\n".join(rows)))
            权们 = data.get("权值") if isinstance(data, dict) else None
            if 权们:
                evidence.append(("权重（浮点）", "\n".join(
                    "%.4f  %s" % (float(x.get("权") or 0), str(x.get("句") or "")[:40])
                    for x in 权们 if isinstance(x, dict))))
            hits = data.get("命", []) if isinstance(data, dict) else []
            if hits:
                sources = []
                for hit in hits[:3]:
                    if isinstance(hit, dict):
                        sources.append(str(hit.get("文件") or hit.get("来源") or hit.get("句", ""))[:180])
                if sources:
                    source_text = "\n".join("· " + s for s in sources)
                    evidence.append(("来源", source_text))
                    self._archive_live_message({
                        "id": uuid.uuid4().hex, "role": "system", "name": "来源",
                        "content": source_text, "ts": time.time()}, "chat")
            # 判据 CE：前台并列出证——工作权（当前事件）与记忆权（长期慢权）两组并排显示。
            并列行 = self._并列权文本(hits, (data.get("片段并列出证") if isinstance(data, dict) else None))
            if 并列行:
                evidence.append(("记忆权/工作权", 并列行))
                self._archive_live_message({
                    "id": uuid.uuid4().hex, "role": "system", "name": "记忆权/工作权",
                    "content": 并列行, "ts": time.time()}, "chat")
            # 判据 CF：前台只是展示面——把这份账里的权与联想照实显出来。
            账行 = self._记忆账文本((data.get("账") if isinstance(data, dict) else None),
                                   (data.get("联想") if isinstance(data, dict) else None))
            if 账行:
                evidence.append(("记忆账", 账行))
                self._archive_live_message({
                    "id": uuid.uuid4().hex, "role": "system", "name": "记忆账",
                    "content": 账行, "ts": time.time()}, "chat")
            self._chat_append_evidence(evidence)
            bar = self.chat_view.verticalScrollBar()
            bar.setValue(bar.maximum())

        def err(msg):
            if stale():
                return
            self._chat_append_html(self._group_html("请求失败", msg, "system"))
            self._archive_live_message({
                "id": uuid.uuid4().hex, "role": "system", "name": "请求失败",
                "content": msg, "ts": time.time()}, "chat")

        def done():
            self._chat_inflight = max(0, self._chat_inflight - 1)

        self.run_job(work, ok, err, on_finished=done)

    # ---------- 训练 ----------
    def _build_train(self):
        page, root = self._page("细胞生态仿真", "本模型的训练过程：事件驱动、非梯度，每拍即时更新权重与记忆，训练实时态可直接读取。外部底座的 LoRA 梯度微调请用侧栏“模型训练”。")
        metrics = QGridLayout()
        self.metric_labels = {}
        defs = [("ev", "当前拍"), ("末活", "末活胞"), ("总胞", "总胞"),
                ("库", "记忆库"), ("权中位", "活胞权中位"),
                ("守恒_解幅峰", "求解 · 解幅峰"), ("自检_未解数", "自检 · 未解数"),
                ("触发_反应数", "触发 · 反应数")]
        for n, (key, label) in enumerate(defs):
            box = QVBoxLayout()
            value = QLabel("—")
            value.setObjectName("Metric")
            cap = QLabel(label)
            cap.setObjectName("Muted")
            box.addWidget(value)
            box.addWidget(cap)
            self.metric_labels[key] = value
            metrics.addLayout(box, n // 4, n % 4)
        root.addWidget(_card(metrics))

        eng_card = QVBoxLayout()
        eng_head = QHBoxLayout()
        eng_head.addWidget(QLabel("引擎合流 · 疲惫/睡窗（睡=累，睡窗内自动归纳）"))
        self.engine_btn = QPushButton("运行引擎")
        self.engine_btn.setObjectName("Ghost")
        eng_head.addWidget(self.engine_btn, alignment=Qt.AlignRight)
        eng_card.addLayout(eng_head)
        self.engine_state = QLabel("未运行。点“运行引擎”跑 120 拍，查看醒/睡与睡后归纳。")
        self.engine_state.setObjectName("Muted")
        self.engine_state.setWordWrap(True)
        eng_card.addWidget(self.engine_state)
        root.addWidget(_card(eng_card))
        self.engine_btn.clicked.connect(self.run_engine_demo)

        controls = QHBoxLayout()
        self.target_spin = QSpinBox()
        self.target_spin.setRange(1, 100000)
        self.target_spin.setValue(60)
        self.target_spin.setSuffix(" 拍")
        self.new_btn = QPushButton("新建并运行仿真")
        self.new_btn.setObjectName("Primary")
        self.one_click_btn = QPushButton("一键训练")
        self.one_click_btn.setObjectName("Primary")
        self.one_click_btn.setToolTip("一次请求完成：新建细胞会话 → 跑到目标拍数 → 自动落盘；训练期间实时显示细胞态")
        self.resume_btn = QPushButton("续跑到目标")
        self.step_btn = QPushButton("推进 10 拍")
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setEnabled(False)
        self.persist_btn = QPushButton("落盘")
        self.archive_btn = QPushButton("存检查点")
        self.load_btn = QPushButton("读 JSON 档")
        for w in (QLabel("目标"), self.target_spin, self.one_click_btn, self.new_btn,
                  self.resume_btn, self.step_btn, self.stop_btn, self.persist_btn,
                  self.archive_btn, self.load_btn):
            controls.addWidget(w)
        controls.addStretch(1)
        root.addWidget(_card(controls))
        self.train_progress = QProgressBar()
        self.train_progress.setRange(0, 100)
        self.train_progress.setValue(0)
        root.addWidget(self.train_progress)
        self.train_status = QLabel("点「一键训练」直接完成训练，或新建/恢复会话")
        self.train_status.setObjectName("Muted")
        self.train_status.setWordWrap(True)
        root.addWidget(self.train_status)

        split = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(QLabel("细胞序列图（按编号排列，非空间坐标）"))
        self.cell_view = CellView()
        left.addWidget(self.cell_view, 1)
        self.cell_detail = QPlainTextEdit()
        self.cell_detail.setReadOnly(True)
        self.cell_detail.setMaximumHeight(145)
        self.cell_detail.setPlaceholderText("点细胞查看摘要")
        left.addWidget(self.cell_detail)
        self.refresh_cells_btn = QPushButton("刷新细胞")
        left.addWidget(self.refresh_cells_btn, alignment=Qt.AlignRight)
        split.addLayout(left, 3)
        right = QVBoxLayout()
        right.addWidget(QLabel("当前会话 / 操作结果"))
        self.train_raw = QPlainTextEdit()
        self.train_raw.setReadOnly(True)
        right.addWidget(self.train_raw, 1)
        split.addLayout(right, 2)
        root.addLayout(split, 1)

        self.one_click_btn.clicked.connect(self.one_click_train)
        self.new_btn.clicked.connect(lambda: self.start_training(True))
        self.resume_btn.clicked.connect(lambda: self.start_training(False))
        self.step_btn.clicked.connect(self.step_once)
        self.stop_btn.clicked.connect(self.train_stop.set)
        self.persist_btn.clicked.connect(self.persist_run)
        self.archive_btn.clicked.connect(self.save_checkpoint)
        self.load_btn.clicked.connect(self.load_checkpoint)
        self.refresh_cells_btn.clicked.connect(self.refresh_cells)
        self.cell_view.cellClicked.connect(self._show_cell)

    def _show_cell(self, index):
        cell = next((c for c in self.cell_view.cells if c.get("i") == index), None)
        self.cell_detail.setPlainText(_json_text(cell) if cell else f"未找到细胞 {index}")

    def _update_brief(self, brief):
        if not isinstance(brief, dict):
            return
        train = brief.get("训练") if isinstance(brief.get("训练"), dict) else {}
        for key, label in self.metric_labels.items():
            if key == "ev":
                value = brief.get("ev")
            else:
                value = brief.get(key, train.get(key))
            label.setText("—" if value is None else str(value))
        ev = brief.get("ev", 0)
        self.bus_ev.setText(f"ev {ev} · 活胞 {brief.get('末活', '—')} · 库 {brief.get('库', '—')}")
        target = self.target_spin.value()
        self.train_progress.setValue(max(0, min(100, int(100 * ev / max(1, target)))))
        current = brief.get("当前运行")
        pending = brief.get("未落盘拍")
        if current:
            if getattr(self, "_one_click_active", False):
                self.train_status.setText(
                    f"一键训练中：ev={ev}/{target} 拍 · {current} · 未落盘 {pending or 0} 拍")
            else:
                self.train_status.setText(f"当前运行：{current} · 未落盘 {pending or 0} 拍")

    def _set_bus_state(self, text, color=MUTED):
        self.bus_state.setText(text)
        self.bus_state.setStyleSheet(f"color: {color}; font-weight: 600;")

    def _set_training_controls(self, running):
        self.train_running = running
        for btn in (self.one_click_btn, self.new_btn, self.resume_btn, self.step_btn,
                    self.persist_btn, self.archive_btn, self.load_btn, self.refresh_cells_btn):
            btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)

    def run_engine_demo(self):
        """界面接总线：新建一式会话并推进，显示的就是总线里的那个会话。"""
        if getattr(self, "engine_job_running", False):
            return
        self.engine_job_running = True
        self.engine_btn.setEnabled(False)
        self.engine_state.setText("正在经总线推进一式会话（120 拍）…")

        def work(_progress):
            self.bus._request("/新跑", payload={"mode": "yishi", "拍数": 0})
            self.bus._request("/拍", params={"n": 120})
            st = self.bus._request("/状态")
            return {"rc": 0, "状态": st,
                    "lines": [f"{st.get('种类', '一式断言')} {st.get('状态行', '')}  睡后={st.get('睡后')}"],
                    "tail": ""}

        def ok(result):
            self.engine_job_running = False
            self.engine_btn.setEnabled(True)
            lines = result.get("lines") or []
            if not lines:
                self.engine_state.setText(f"引擎没有返回状态（rc={result.get('rc')}）。\n"
                                          + result.get("tail", ""))
                return
            self.engine_state.setText("\n".join(lines))
            睡 = any(x.lstrip().startswith("睡") or " 睡" in x for x in lines)
            self.engine_state.setStyleSheet("color:#e3b341;" if 睡 else "color:#4cc38a;")

        def err(msg):
            self.engine_job_running = False
            self.engine_btn.setEnabled(True)
            self.engine_state.setText("引擎运行失败：" + str(msg)[:300])
            self.show_error("引擎合流", str(msg))

        self.run_job(work, ok, err)

    # ---------- 场域编程：真实工作记忆与睡窗 ----------
    def _build_field_code(self):
        page, root = self._page(
            "场域编程 · 工作记忆与睡窗",
            "只组合已登记片段并真实验证；成功/失败进入同一式工作引擎，睡中拒工，复位自动归纳。")
        columns = QHBoxLayout()
        root.addLayout(columns, 1)
        left = QVBoxLayout()
        right = QVBoxLayout()
        columns.addWidget(_card(left), 3)
        columns.addWidget(_card(right), 2)

        left.addWidget(_label("工作请求", "SectionTitle"))
        self.field_code_need = QPlainTextEdit()
        self.field_code_need.setPlainText("统计表格行列并输出 JSON")
        self.field_code_need.setMaximumBlockCount(50)
        self.field_code_need.setMaximumHeight(82)
        left.addWidget(self.field_code_need)
        input_row = QHBoxLayout()
        input_row.addWidget(QLabel("DATA 内输入"))
        self.field_code_input = QLineEdit("三行两列.csv")
        self.field_code_input.setPlaceholderText("可留空；相对小模型 DATA 目录")
        input_row.addWidget(self.field_code_input, 1)
        left.addLayout(input_row)
        left.addWidget(_label("验证断言 · 每行一条，最多 10 条", "SectionTitle"))
        self.field_code_asserts = QPlainTextEdit()
        self.field_code_asserts.setPlainText(
            r'regex:"rows"\s*:\s*3' + "\n" + r'regex:"cols"\s*:\s*2')
        self.field_code_asserts.setMaximumBlockCount(20)
        self.field_code_asserts.setMaximumHeight(105)
        left.addWidget(self.field_code_asserts)
        self.field_code_run_btn = QPushButton("组合并真实验证")
        self.field_code_run_btn.setObjectName("Primary")
        self.field_code_run_btn.clicked.connect(self.run_field_code)
        left.addWidget(self.field_code_run_btn, alignment=Qt.AlignRight)
        left.addWidget(_label("本次真实裁决 / 代码（有界显示）", "SectionTitle"))
        self.field_code_result = QPlainTextEdit()
        self.field_code_result.setObjectName("DevJson")
        self.field_code_result.setReadOnly(True)
        self.field_code_result.setUndoRedoEnabled(False)
        self.field_code_result.setMaximumBlockCount(400)
        self.field_code_result.setPlaceholderText("尚未执行；失败或未验证不会在这里伪造代码。")
        left.addWidget(self.field_code_result, 1)

        right.addWidget(_label("记忆权/工作权 · 并列轮次", "SectionTitle"))
        self.field_code_round_state = QLabel("尚未执行真实组合；记忆权五维并列、工作权当前事件现展开。")
        self.field_code_round_state.setWordWrap(True)
        right.addWidget(self.field_code_round_state)
        self.field_code_mod_view = QPlainTextEdit()
        self.field_code_mod_view.setObjectName("DevJson")
        self.field_code_mod_view.setReadOnly(True)
        self.field_code_mod_view.setUndoRedoEnabled(False)
        self.field_code_mod_view.setMaximumBlockCount(80)
        self.field_code_mod_view.setMaximumHeight(150)
        self.field_code_mod_view.setPlaceholderText("尚未执行；这里只显示真实响应中的记忆权证词/工作权，不显示编造权重。")
        right.addWidget(self.field_code_mod_view)
        right.addWidget(_label("一式疲惫 / 睡窗", "SectionTitle"))
        self.field_code_sleep_state = QLabel("尚未读取；进入本页时按需查询，不使用周期刷新。")
        self.field_code_sleep_state.setWordWrap(True)
        right.addWidget(self.field_code_sleep_state)
        sleep_buttons = QHBoxLayout()
        self.field_code_refresh_btn = QPushButton("刷新状态")
        self.field_code_refresh_btn.setObjectName("Ghost")
        self.field_code_refresh_btn.clicked.connect(self.refresh_field_code)
        self.field_code_sleep_btn = QPushButton("推进睡窗")
        self.field_code_sleep_btn.setEnabled(False)
        self.field_code_sleep_btn.clicked.connect(self.advance_field_code_sleep)
        sleep_buttons.addWidget(self.field_code_refresh_btn)
        sleep_buttons.addWidget(self.field_code_sleep_btn)
        right.addLayout(sleep_buttons)
        right.addWidget(_label("最近一次自动归纳", "SectionTitle"))
        self.field_code_summary = QPlainTextEdit()
        self.field_code_summary.setObjectName("DevJson")
        self.field_code_summary.setReadOnly(True)
        self.field_code_summary.setUndoRedoEnabled(False)
        self.field_code_summary.setMaximumBlockCount(300)
        self.field_code_summary.setPlaceholderText("暂无归纳；只有真实睡窗复位才会生成。")
        right.addWidget(self.field_code_summary, 1)
        right.addWidget(_label("事件批完整保留用于重启重放；这里仅显示最近一条归纳，避免全量历史反复渲染。"))
        self._field_code_busy = False
        self._field_code_generation = 0
        self._field_code_sleeping = False
        self._field_code_rounds = {"动作轮": None, "生效轮": None, "快照轮": 0,
                                   "α": None, "过程源": 0}
        self._field_code_paint_rounds()

    def _field_code_paint_rounds(self):
        r = self._field_code_rounds
        lines = []
        if r["动作轮"] is None:
            lines.append("尚未执行真实组合；记忆权五维并列、工作权当前事件现展开。")
        else:
            lines.append(f"最近动作：第 {r['动作轮']} 轮动作 → 第 {r['生效轮']} 轮生效")
        alpha = "—" if r["α"] is None else f"{r['α']:.2f}"
        lines.append(f"快照第 {r['快照轮']} 轮 · α={alpha} · 求值过程源 {r['过程源']} 项")
        lines.append("不写权重结果：每次从当前证据过程现展开；本轮新资料只影响下一轮。")
        text = "\n".join(lines)
        if self.field_code_round_state.text() != text:
            self.field_code_round_state.setText(text)

    def _field_code_mod_text(self, data, strategy):
        """只渲染真实响应里的记忆权证词/工作权：不合成标量，不写编造权重。"""
        lines = [f"记忆权/工作权（第 {strategy.get('动作轮')} 轮动作，五维并列出证）"]
        frags = data.get("片段") or []
        证 = data.get("记忆权") or {}
        for frag in frags[:8]:
            fid = frag.get("id")
            维 = (证.get(fid) or {}).get("维") or {}
            lines.append(f"{fid}  {frag.get('name', '')}  "
                         + (" ".join(f"{k}={v}" for k, v in 维.items()) or "—"))
        if len(frags) > 8:
            lines.append(f"… 链上其余 {len(frags) - 8} 个片段折叠")
        if not frags:
            lines.append("本次无链上片段（未验证或已拒绝）；只显示轮次，不列证词明细。")
        过程 = (getattr(self, "_field_code_rounds", {}) or {}).get("过程源", 0)
        lines.append(f"下一轮从当前求值过程现展开（快照不存调制结果）；过程源 {过程} 项")
        return self._field_code_bounded("\n".join(lines))

    @staticmethod
    def _field_code_bounded(value):
        text = str(value or "")
        return text if len(text) <= 20000 else text[:19980] + "\n… 已截断"

    def _field_code_sync_buttons(self):
        busy = self._field_code_busy
        self.field_code_run_btn.setEnabled(not busy)
        self.field_code_refresh_btn.setEnabled(not busy)
        self.field_code_sleep_btn.setEnabled(not busy and self._field_code_sleeping)

    def _field_code_apply_state(self, data):
        if not isinstance(data, dict):
            return
        sleep = data.get("睡窗") if isinstance(data.get("睡窗"), dict) else {}
        self._field_code_sleeping = bool(sleep.get("睡"))
        state = (f"{sleep.get('状态行', '未返回疲劳状态')} · 拍 {sleep.get('拍', '—')}\n"
                 f"工作事件 {data.get('工作事件数', 0)} · 已归纳游标 {data.get('归纳游标', 0)}")
        if self.field_code_sleep_state.text() != state:
            self.field_code_sleep_state.setText(state)
        self.field_code_sleep_state.setStyleSheet(
            "color:#e3b341;" if self._field_code_sleeping else "color:#4cc38a;")
        rows = data.get("归纳账") if isinstance(data.get("归纳账"), list) else []
        latest = data.get("最近归纳") or (rows[-1] if rows else None)
        summary = self._field_code_bounded(
            json.dumps(latest, ensure_ascii=False, indent=2) if latest else "暂无已完成的睡窗归纳。")
        if self.field_code_summary.toPlainText() != summary:
            self.field_code_summary.setPlainText(summary)
        # 执行响应没有「快照/学习/最近策略」键：缺键时保留已有轮次，不清零、不编造。
        snap = data.get("快照") if isinstance(data.get("快照"), dict) else None
        if snap:
            self._field_code_rounds["快照轮"] = int(snap.get("轮", 0))
            过程 = snap.get("求值过程") if isinstance(snap.get("求值过程"), dict) else {}
            self._field_code_rounds["过程源"] = len(过程)
        learn = data.get("学习") if isinstance(data.get("学习"), dict) else None
        if learn:
            self._field_code_rounds["α"] = float(learn.get("α", 0.0))
        recent = data.get("最近策略") if isinstance(data.get("最近策略"), dict) else None
        if recent and "动作轮" in recent:
            self._field_code_rounds["动作轮"] = int(recent["动作轮"])
            self._field_code_rounds["生效轮"] = int(recent.get("生效轮", 0))
        self._field_code_paint_rounds()
        self._field_code_sync_buttons()

    def _field_code_start(self, operation, on_ok):
        if self._field_code_busy or self._closing:
            return
        self._field_code_busy = True
        self._field_code_generation += 1
        generation = self._field_code_generation
        bus = self.bus
        self._field_code_sync_buttons()

        def work(_progress):
            return operation(bus)

        def ok(data):
            if generation != self._field_code_generation or bus is not self.bus or self._closing:
                return
            on_ok(data)

        def err(msg):
            if generation != self._field_code_generation or bus is not self.bus or self._closing:
                return
            text = self._field_code_bounded("请求失败：" + msg)
            self.field_code_result.setPlainText(text)
            self.field_code_sleep_state.setText(self._field_code_bounded("状态未更新：" + msg))

        def finished():
            if generation != self._field_code_generation:
                return
            self._field_code_busy = False
            self._field_code_sync_buttons()

        self.run_job(work, ok, err, on_finished=finished)

    def refresh_field_code(self):
        self._field_code_start(lambda bus: bus.field_code_status(), self._field_code_apply_state)

    def run_field_code(self):
        if self._field_code_busy:
            return
        need = self.field_code_need.toPlainText().strip()
        asserts = [x.strip() for x in self.field_code_asserts.toPlainText().splitlines() if x.strip()]
        if not need or not (1 <= len(asserts) <= 10):
            self.field_code_result.setPlainText("需求不能为空；断言必须为 1–10 条，每行一条。")
            return
        payload = {"需求": need, "断言": asserts,
                   "输入": self.field_code_input.text().strip(),
                   "功能": "代码/表格", "目标": "str"}

        def ok(data):
            self._field_code_apply_state(data)
            lines = [f"状态：{data.get('状态', '未知')}",
                     f"成品：{data.get('文件') or '无'}",
                     f"原因：{data.get('原因') or '无'}"]
            strategy = data.get("策略组") if isinstance(data.get("策略组"), dict) else {}
            if strategy:
                self._field_code_rounds.update({
                    "动作轮": int(strategy.get("动作轮", 0)),
                    "生效轮": int(strategy.get("生效轮", 0)),
                    "快照轮": int(strategy.get("生效轮", 0)),
                    "α": float(strategy.get("融合系数", 0.0)),
                    "过程源": len((data.get("快照") or {}).get("求值过程") or {})})
                self._field_code_paint_rounds()
                self.field_code_mod_view.setPlainText(
                    self._field_code_mod_text(data, strategy))
                lines.append(f"轮次：动作轮 {strategy.get('动作轮')} → 生效轮 {strategy.get('生效轮')}"
                             "（记忆权/工作权现展开；本轮新资料只影响下一轮）")
            else:
                self.field_code_mod_view.setPlainText(
                    "本次未产生策略组（已拒绝或无可用类型链）；不显示编造权重与轮次。")
            if data.get("代码"):
                lines.extend(["", "代码：", str(data["代码"])])
            self.field_code_result.setPlainText(self._field_code_bounded("\n".join(lines)))

        self._field_code_start(lambda bus: bus.field_code(payload), ok)

    def advance_field_code_sleep(self):
        if not self._field_code_sleeping:
            self.field_code_result.setPlainText("当前不在真实睡窗，不能凭空推进或伪造归纳。")
            return

        def ok(data):
            self._field_code_apply_state(data)
            sleep = data.get("睡窗") if isinstance(data.get("睡窗"), dict) else {}
            self.field_code_result.setPlainText(self._field_code_bounded(
                f"已推进 {data.get('走了', 0)} 个空拍；{sleep.get('状态行', '')}\n"
                "复位归纳显示在右侧；完整事件账仍保留在 DATA/场域编程/场状态.json。"))

        self._field_code_start(lambda bus: bus.field_code_sleep(3), ok)

    def one_click_train(self):
        """一键训练接口：新建细胞会话→服务端跑到目标拍数→自动落盘；期间 500ms 轮询实时态。"""
        if self.train_running:
            return
        target = self.target_spin.value()
        self.train_stop.clear()
        self._one_click_active = True
        self._set_training_controls(True)
        self.status_timer.start(500)
        self.train_status.setText(f"一键训练中：0/{target} 拍（训练实时态每 0.5 秒刷新）…")

        def work(_progress):
            return self.bus.one_click_train(ticks=target, persist=True, resume=False)

        def ok(data):
            self._one_click_active = False
            self.status_timer.start(5000)
            brief = (data or {}).get("摘要") or (data or {}).get("状态") or data or {}
            self._update_brief(brief)
            persist = data.get("落盘") if isinstance(data.get("落盘"), dict) else {}
            ev = data.get("ev", "?")
            if persist.get("目录"):
                self.train_status.setText(
                    f"一键训练完成：ev={ev}（目标 {data.get('目标')}），已落盘 {persist.get('目录')}。")
            elif persist.get("跳过"):
                self.train_status.setText(
                    f"一键训练完成：ev={ev}（目标 {data.get('目标')}），{persist.get('原因', '无新拍')}。")
            else:
                self.train_status.setText(f"一键训练完成：ev={ev}（目标 {data.get('目标')}）。")
            self._set_training_controls(False)
            self.refresh_cells()

        def err(msg):
            self._one_click_active = False
            self.status_timer.start(5000)
            self._set_training_controls(False)
            self.train_status.setText("一键训练中断：" + msg)
            self.show_error("一键训练中断", msg)

        self.run_job(work, ok, err)

    def start_training(self, is_new):
        if self.train_running:
            return
        target = self.target_spin.value()
        self.train_stop.clear()
        self._set_training_controls(True)
        self.train_status.setText("正在新建…" if is_new else "正在续跑…")

        def work(progress):
            last = None
            if is_new:
                last = self.bus.new_run(0)
                progress(last)
            else:
                # 不能用界面上一次的 ev 或空结果推算：停止分片、其他客户端、
                # 服务重启都可能改变后端会话。续跑前以服务端真实状态为准。
                last = self.bus.status()
                progress(last)
            already = int((last or {}).get("ev", 0) or 0) >= target
            for _ in range(100000):
                if self.train_stop.is_set():
                    break
                ev = int((last or {}).get("ev", 0) or 0)
                if ev >= target:
                    break
                n = min(10, target - ev)
                last = self.bus.step(n)
                progress(last)
            return {"last": last, "stopped": self.train_stop.is_set(),
                    "target": target, "already": already}

        def on_progress(data):
            self._update_brief((data or {}).get("摘要", data))

        def ok(result):
            last = result.get("last") or {}
            self._update_brief(last.get("摘要", last))
            ev = last.get("ev", "?")
            if result.get("stopped"):
                self.train_status.setText(f"已在分片边界停止于 ev={ev}；点“落盘”保存跨重启断点。")
            elif result.get("already"):
                self.train_status.setText(f"后端 ev={ev} 已达到或超过目标 {result.get('target')}；请调大目标。")
            else:
                self.train_status.setText(f"已到目标 ev={ev}；继续请调大目标拍数。")
            self._set_training_controls(False)
            self.refresh_cells()

        def err(msg):
            self._set_training_controls(False)
            self.train_status.setText("推进中断：" + msg)
            self.show_error("训练中断", msg)

        self.run_job(work, ok, err, on_progress)

    def step_once(self):
        if self.train_running:
            return
        self.step_btn.setEnabled(False)

        def work(_progress):
            return self.bus.step(10)

        def ok(data):
            self._update_brief(data.get("摘要", data))
            self.train_status.setText(f"已推进到 ev={data.get('ev')}；落盘可保存断点。")
            self.step_btn.setEnabled(True)
            self.refresh_cells()

        def err(msg):
            self.step_btn.setEnabled(True)
            self.show_error("推进失败", msg)

        self.run_job(work, ok, err)

    def refresh_status(self, quiet=True):
        if (self.train_running and not getattr(self, "_one_click_active", False)) or self._closing:
            return
        generation = self._status_generation + 1
        self._status_generation = generation

        def work(_progress):
            return self.bus.status()

        def ok(data):
            if generation != self._status_generation:
                return
            self._update_brief(data)
            self._set_bus_state("总线已连 · 会话中", OK)

        def err(msg):
            if generation != self._status_generation:
                return
            if "尚未新建模型" in msg or "HTTP 400" in msg:
                self._set_bus_state("总线已连 · 尚无会话", OK)
            elif not quiet:
                self._set_bus_state("连接失败", ERR)
                self.show_error("连接失败", msg)
            else:
                self._set_bus_state("总线未连", ERR)

        self.run_job(work, ok, err)

    def refresh_cells(self):
        def work(_progress):
            return self.bus.cells()

        def ok(rows):
            self.cell_view.set_cells(rows)
            self.train_raw.setPlainText(f"细胞 {len(rows or [])} 个\n点圆点可查看摘要")

        self.run_job(work, ok, lambda msg: self.train_raw.setPlainText("细胞读取失败：" + msg))

    def persist_run(self):
        def work(_progress):
            return self.bus.archive()

        def ok(data):
            self._update_brief(data.get("状态", {}))
            name = data.get("目录", "?")
            self.train_raw.setPlainText(_json_text(data))
            self.train_status.setText(
                f"{'断点已在' if data.get('重复落盘') else '已落盘'}：{name} · 账内 {data.get('累计拍', data.get('拍'))} 拍"
                + (" · 旧检查点分支已另存" if data.get("分支另存") else ""))
            self.refresh_runs()

        self.run_job(work, ok)

    def save_checkpoint(self):
        self.run_job(lambda _p: self.bus.save(),
                     lambda data: self.train_raw.setPlainText(_json_text(data)))

    def load_checkpoint(self):
        start = self._service_dir()
        path, _ = QFileDialog.getOpenFileName(self, "选择存档 JSON", start, "JSON (*.json)")
        if not path:
            return
        try:
            payload = os.path.relpath(path, start) if start and os.path.commonpath([path, start]) == start else path
        except ValueError:
            payload = path

        def work(_p):
            return self.bus.load(payload)

        def ok(data):
            self._update_brief(data)
            self.train_status.setText(f"已读档，ev={data.get('ev')}；可继续推进并落盘。")
            self.refresh_cells()

        self.run_job(work, ok)

    # ---------- 记忆 / 借阅 ----------
    def _build_memory(self):
        page, root = self._page("记忆 / 借阅", "读取当前会话的真实反应记忆与借阅证；尚未新建模型时会返回 400。")
        row = QHBoxLayout()
        self.mem_cell_edit = QLineEdit()
        self.mem_cell_edit.setPlaceholderText("胞号，留空=全部")
        self.mem_cell_edit.setMaximumWidth(170)
        self.mem_limit_spin = QSpinBox()
        self.mem_limit_spin.setRange(1, 5000)
        self.mem_limit_spin.setValue(200)
        mem_btn = QPushButton("查记忆")
        borrow_btn = QPushButton("查借阅证")
        mem_btn.clicked.connect(self.query_memory)
        borrow_btn.clicked.connect(self.query_borrows)
        row.addWidget(QLabel("胞号"))
        row.addWidget(self.mem_cell_edit)
        row.addWidget(QLabel("条数"))
        row.addWidget(self.mem_limit_spin)
        row.addWidget(mem_btn)
        row.addWidget(borrow_btn)
        row.addStretch(1)
        root.addLayout(row)
        self.memory_status = QLabel("尚未查询")
        self.memory_status.setObjectName("Muted")
        root.addWidget(self.memory_status)
        self.memory_table = QTableWidget(0, 8)
        self.memory_table.setHorizontalHeaderLabels(["胞", "ev", "模", "符", "维(字/码/色/声/构)", "强", "来源", "摘要"])
        self.memory_table.horizontalHeader().setSectionResizeMode(7, QHeaderView.Stretch)
        self.memory_table.setAlternatingRowColors(True)
        self.memory_table.itemSelectionChanged.connect(self._memory_selected)
        root.addWidget(self.memory_table, 3)
        self.memory_detail = QPlainTextEdit()
        self.memory_detail.setReadOnly(True)
        self.memory_detail.setMaximumHeight(150)
        root.addWidget(self.memory_detail)
        self.borrow_table = QTableWidget(0, 4)
        self.borrow_table.setHorizontalHeaderLabels(["借者", "原主", "ev", "完整记录"])
        self.borrow_table.setMaximumHeight(170)
        root.addWidget(self.borrow_table, 1)
        self._memory_rows = []

    def query_memory(self):
        cell = self.mem_cell_edit.text().strip()
        try:
            cell_n = int(cell) if cell else None
        except ValueError:
            self.show_error("参数", "胞号必须是整数")
            return

        def work(_p):
            return self.bus.memory(cell_n, self.mem_limit_spin.value())

        def ok(data):
            if isinstance(data, dict):
                rows = data.get("条", data.get("记忆", []))
                total = data.get("总条", len(rows))
            else:
                rows, total = data or [], len(data or [])
            self._memory_rows = rows or []
            self.memory_table.setRowCount(len(self._memory_rows))
            for r, item in enumerate(self._memory_rows):
                values = [item.get("胞", ""), item.get("ev", ""), item.get("模", ""),
                          item.get("符", ""), _dim_text(item.get("维")), item.get("强", ""),
                          item.get("来源", item.get("sha", "")), _json_text(item)[:120]]
                for c, value in enumerate(values):
                    self.memory_table.setItem(r, c, QTableWidgetItem("" if value is None else str(value)))
            self.memory_status.setText(f"显示 {len(rows)} / 共 {total} 条；点行查看完整 JSON")

        self.run_job(work, ok)

    def _memory_selected(self):
        row = self.memory_table.currentRow()
        if 0 <= row < len(self._memory_rows):
            self.memory_detail.setPlainText(_json_text(self._memory_rows[row]))

    def query_borrows(self):
        def work(_p):
            return self.bus.borrows()

        def ok(rows):
            if isinstance(rows, dict):
                rows = rows.get("借阅", rows.get("borrow", []))
            rows = rows or []
            self.borrow_table.setRowCount(len(rows))
            for r, item in enumerate(rows):
                if isinstance(item, dict):
                    values = [item.get("借者", item.get("借", "")),
                              item.get("原主", item.get("主", "")), item.get("ev", ""), _json_text(item)]
                else:
                    values = ["", "", "", str(item)]
                for c, value in enumerate(values):
                    self.borrow_table.setItem(r, c, QTableWidgetItem(str(value)))

        self.run_job(work, ok)

    # ---------- 历史运行 / 日志 / 音符 ----------
    def _build_runs(self):
        page, root = self._page("运行记录与音符", "只有带“可恢复断点”的新运行能恢复；旧 CLI 日志可查看、可生成音符，但不能还原细胞状态。")
        row = QHBoxLayout()
        refresh = QPushButton("刷新列表")
        refresh.clicked.connect(self.refresh_runs)
        resume = QPushButton("恢复选中运行")
        resume.setObjectName("Primary")
        resume.clicked.connect(self.resume_selected_run)
        persist = QPushButton("落盘当前会话")
        persist.clicked.connect(self.persist_run)
        log_btn = QPushButton("读取本页日志")
        log_btn.clicked.connect(self.load_log_page)
        notes_btn = QPushButton("读取音符")
        notes_btn.clicked.connect(self.load_notes)
        play = QPushButton("播放")
        play.clicked.connect(self.play_notes)
        stop = QPushButton("停止回放")
        stop.clicked.connect(self.stop_notes)
        for w in (refresh, resume, persist, log_btn, notes_btn, play, stop):
            row.addWidget(w)
        row.addStretch(1)
        root.addLayout(row)
        self.run_table = QTableWidget(0, 4)
        self.run_table.setHorizontalHeaderLabels(["运行目录", "ev", "可恢复", "摘要"])
        self.run_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.run_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.run_table.setSelectionMode(QTableWidget.SingleSelection)
        self.run_table.itemSelectionChanged.connect(self._run_selected)
        root.addWidget(self.run_table, 2)

        nav = QHBoxLayout()
        prev_btn = QPushButton("上一页")
        prev_btn.clicked.connect(lambda: self.change_log_page(-1))
        next_btn = QPushButton("下一页")
        next_btn.clicked.connect(lambda: self.change_log_page(1))
        self.log_info = QLabel("每页 50 拍；最多读取前 2000 条/请求")
        self.log_info.setObjectName("Muted")
        self.raw_check = QCheckBox("原始 JSON")
        self.raw_check.toggled.connect(self._render_log)
        nav.addWidget(prev_btn)
        nav.addWidget(next_btn)
        nav.addWidget(self.log_info, 1)
        nav.addWidget(self.raw_check)
        root.addLayout(nav)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumHeight(230)
        root.addWidget(self.log_view, 2)
        self.notes_view = QPlainTextEdit()
        self.notes_view.setReadOnly(True)
        self.notes_view.setMaximumHeight(130)
        self.notes_view.setPlaceholderText("音符读取后显示摘要；播放使用 Qt 合成音色，不是 MIDI 文件播放。")
        root.addWidget(self.notes_view, 1)

    def refresh_runs(self, retry=True):
        def work(_p):
            try:
                return self.bus.runs()
            except BusError:
                if not retry:
                    raise
                time.sleep(0.5)  # 仅幂等 GET 重试一次；POST 不自动重试
                return self.bus.runs()

        def ok(rows):
            rows = rows if isinstance(rows, list) else rows.get("运行", rows.get("runs", []))
            self._run_rows = rows or []
            self.run_table.setRowCount(len(self._run_rows))
            for r, item in enumerate(self._run_rows):
                summary = item.get("摘要", {}) if isinstance(item, dict) else {}
                ev = summary.get("ev", summary.get("事件数", "?"))
                values = [item.get("目录", ""), ev, "是" if item.get("可恢复") else "否 · 仅日志",
                          _summary_text(summary)]
                for c, value in enumerate(values):
                    cell = QTableWidgetItem(str(value))
                    if c == 2 and not item.get("可恢复"):
                        cell.setForeground(QColor(MUTED))
                    self.run_table.setItem(r, c, cell)

        self.run_job(work, ok, lambda msg: self.log_info.setText("历史列表读取失败：" + msg))

    def _selected_run(self):
        row = self.run_table.currentRow()
        if 0 <= row < len(self._run_rows):
            return self._run_rows[row]
        return None

    def _run_selected(self):
        item = self._selected_run()
        if item:
            self._log_run = item.get("目录")
            self._log_page = 0
            self.log_info.setText(f"已选 {self._log_run}；点“读取本页日志”")

    def resume_selected_run(self):
        item = self._selected_run()
        if not item:
            self.show_error("恢复", "先选择一个运行")
            return
        if not item.get("可恢复"):
            self.show_error("无法恢复", "该运行没有断点.json，只能查看日志和音符。")
            return
        name = item["目录"]
        self._log_run = name
        answer = QMessageBox.question(self, "恢复运行",
                                      f"恢复 {name} 的细胞状态？\n\n这会替换后端当前内存会话；已落盘档案不受影响。")
        if answer != QMessageBox.Yes:
            return

        def work(_p):
            return self.bus.resume(name)

        def ok(data):
            summary = data.get("摘要", data)
            self._status_generation += 1  # 使恢复前发出的旧状态轮询失效
            self._update_brief(summary)
            self._set_bus_state("总线已连 · 会话中", OK)
            self.target_spin.setValue(max(self.target_spin.value(), int(summary.get("ev", 0)) + 10))
            self.train_status.setText(f"已恢复 {name} · ev={summary.get('ev')}")
            self.switch_page(1)
            self.refresh_cells()

        def err(msg):
            self.train_status.setText("恢复失败：" + msg)
            self.show_error("恢复失败", msg)

        self.run_job(work, ok, err)

    def load_log_page(self):
        item = self._selected_run()
        if not item:
            self.show_error("逐拍账", "先选择一个运行")
            return
        self._log_run = item["目录"]
        start = self._log_page * 50

        def work(_p):
            return self.bus.log(self._log_run, start, start + 50, raw=True)

        def ok(rows):
            self._log_rows = rows or []
            self._render_log()
            self.log_info.setText(f"{self._log_run} · 第 {start + 1}–{start + len(rows)} 条 · 第 {self._log_page + 1} 页")

        self.run_job(work, ok)

    def change_log_page(self, delta):
        new_page = max(0, self._log_page + delta)
        if new_page == self._log_page and delta < 0:
            return
        self._log_page = new_page
        self.load_log_page()

    def _render_log(self):
        if self.raw_check.isChecked():
            self.log_view.setPlainText(_json_text(self._log_rows))
            return
        lines = []
        for r in self._log_rows:
            if not isinstance(r, dict):
                lines.append(str(r))
                continue
            stim = r.get("stim") or {}
            lines.append(
                f"#{r.get('ev', r.get('拍', '?'))} 段={r.get('seg', r.get('段', '-'))} "
                f"活={r.get('活', r.get('alive', '?'))} 模态={stim.get('模态', '-')} "
                f"维={_dim_text(stim.get('维'))} 强={stim.get('强', '-')} 反应={len(r.get('react') or [])} "
                f"吸={len(r.get('absorb') or [])} 死={len(r.get('dead') or [])} "
                f"殖={len(r.get('repro') or [])} hash={r.get('hash', '-')}")
        self.log_view.setPlainText("\n".join(lines))

    def load_notes(self):
        item = self._selected_run()
        if not item:
            self.show_error("音符", "先选择一个运行")
            return
        run = item["目录"]

        def work(_p):
            return self.bus.notes(run)

        def ok(notes):
            self._play_notes = notes or []
            sung = [n for n in self._play_notes if not n.get("休")]
            self.notes_view.setPlainText(
                f"{run}：{len(self._play_notes)} 条，其中发声 {len(sung)} 条。\n"
                + "\n".join(_json_text(n) for n in self._play_notes[:12]))

        self.run_job(work, ok)

    def play_notes(self):
        if not self._play_notes:
            self.show_error("回放", "先读取音符")
            return
        if QSoundEffect is None:
            self.show_error("回放不可用", "当前 Python 环境没有 QtMultimedia；请安装完整 PySide6。")
            return
        self.stop_notes()
        self._play_index = 0
        self._play_timer.start(170)
        self.notes_view.appendPlainText("\n开始 Qt 合成回放…")

    def _ensure_sound(self, pitch):
        if pitch in self._sounds:
            return self._sounds[pitch]
        path = os.path.join(tempfile.gettempdir(), f"xmx_qt_{int(pitch)}_{os.getpid()}.wav")
        if not os.path.exists(path):
            rate = 22050
            freq = 440.0 * (2.0 ** ((int(pitch) - 69) / 12.0))
            frames = int(rate * 0.20)
            with wave.open(path, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(rate)
                samples = bytearray()
                for i in range(frames):
                    envelope = max(0.0, 1.0 - i / frames) ** 1.5
                    value = int(9000 * envelope * math.sin(2 * math.pi * freq * i / rate))
                    samples += int(value).to_bytes(2, "little", signed=True)
                wf.writeframes(bytes(samples))
        effect = QSoundEffect(self)
        effect.setSource(QUrl.fromLocalFile(path))
        effect.setVolume(0.35)
        self._sounds[pitch] = effect
        return effect

    def _play_next_note(self):
        if self._play_index >= len(self._play_notes):
            self.stop_notes()
            return
        note = self._play_notes[self._play_index]
        self._play_index += 1
        if not note.get("休") and note.get("音高") is not None:
            try:
                self._ensure_sound(note["音高"]).play()
            except Exception:
                # 没有音频设备时不让回放定时器拖垮界面。
                pass

    def stop_notes(self):
        self._play_timer.stop()
        for sound in self._sounds.values():
            try:
                sound.stop()
            except Exception:
                pass

    # ---------- 产物 ----------
    def _build_artifacts(self):
        page, root = self._page("产物", "落盘、存档产生的文件。列表来自当前总线进程；重启后队列清空，不冒充历史文件索引。")
        row = QHBoxLayout()
        refresh = QPushButton("刷新增量")
        refresh.clicked.connect(lambda: self.refresh_artifacts(reset=True))
        open_btn = QPushButton("打开")
        folder_btn = QPushButton("所在文件夹")
        open_btn.clicked.connect(lambda: self.open_artifact(False))
        folder_btn.clicked.connect(lambda: self.open_artifact(True))
        row.addWidget(refresh)
        row.addWidget(open_btn)
        row.addWidget(folder_btn)
        row.addStretch(1)
        root.addLayout(row)
        self.art_list = QListWidget()
        root.addWidget(self.art_list, 1)
        self.art_info = QLabel("尚未读取产物")
        self.art_info.setObjectName("Muted")
        root.addWidget(self.art_info)

    def refresh_artifacts(self, reset=False, quiet=True):
        if reset:
            self._art_last = 0
            self.art_list.clear()

        def work(_p):
            return self.bus.artifacts(self._art_last)

        def ok(data):
            if not isinstance(data, dict):
                return
            last = data.get("末序")
            if isinstance(last, int) and last < self._art_last:
                self._art_last = 0
                self.art_list.clear()
            for item in data.get("产物", []):
                path = item.get("路径", "")
                self.art_list.addItem(f"#{item.get('序')}  {item.get('时', '')}  {path}")
            if isinstance(last, int):
                self._art_last = last
            self.art_info.setText(f"本进程产物 {self.art_list.count()} 件 · 末序 {self._art_last}")

        if reset:
            self.run_job(work, ok)
        else:
            self.run_job(work, ok, lambda _msg: None)

    def open_artifact(self, folder):
        item = self.art_list.currentItem()
        if not item:
            return
        text = item.text()
        path = text.split("  ", 2)[-1]
        if not os.path.isabs(path):
            path = os.path.join(self._data_dir() or "", path)
        target = os.path.dirname(path) if folder else path
        if not os.path.exists(target):
            self.show_error("打开失败", "路径不存在或不在本机：\n" + target)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(target))

    # ---------- 本地记忆归档 ----------
    def _build_archive(self):
        page, root = self._page(
            "记忆归档中心",
            "长期保存单聊、群聊、讨论总结与工具来源；不进入知识库，不主动保存连接密钥或附件全文。"
            "聊天正文里主动粘贴的密钥仍会按原文归档。")
        self.archive_status = QLabel("正在读取归档库…")
        self.archive_status.setObjectName("Muted")
        self.archive_status.setWordWrap(True)
        root.addWidget(self.archive_status)

        filter_box = QFrame()
        filter_box.setObjectName("Card")
        filter_layout = QVBoxLayout(filter_box)
        filter_layout.setContentsMargins(12, 10, 12, 10)
        row1 = QHBoxLayout()
        self.archive_search = QLineEdit()
        self.archive_search.setPlaceholderText("搜索正文、成员或会话标题；空格分隔多个关键词")
        self.archive_search.setClearButtonEnabled(True)
        self.archive_search.returnPressed.connect(self.refresh_archive)
        row1.addWidget(self.archive_search, 1)
        self.archive_source = QComboBox()
        self.archive_source.addItem("全部来源", "")
        self.archive_source.addItem("群聊", "group")
        self.archive_source.addItem("单聊", "chat")
        row1.addWidget(self.archive_source)
        self.archive_member = QComboBox()
        self.archive_member.addItem("全部成员", "")
        self.archive_member.setMinimumWidth(130)
        row1.addWidget(self.archive_member)
        search_btn = QPushButton("搜索")
        search_btn.setObjectName("Primary")
        search_btn.clicked.connect(self.refresh_archive)
        row1.addWidget(search_btn)
        reset_btn = QPushButton("重置")
        reset_btn.clicked.connect(self._reset_archive_filters)
        row1.addWidget(reset_btn)
        filter_layout.addLayout(row1)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("日期"))
        self.archive_date_from = QLineEdit()
        self.archive_date_from.setPlaceholderText("开始 YYYY-MM-DD")
        self.archive_date_from.setFixedWidth(145)
        row2.addWidget(self.archive_date_from)
        row2.addWidget(QLabel("至"))
        self.archive_date_to = QLineEdit()
        self.archive_date_to.setPlaceholderText("结束 YYYY-MM-DD")
        self.archive_date_to.setFixedWidth(145)
        row2.addWidget(self.archive_date_to)
        self.archive_session = QComboBox()
        self.archive_session.addItem("全部会话", "")
        self.archive_session.setMinimumWidth(260)
        row2.addWidget(self.archive_session, 1)
        self.archive_more = QPushButton("多显示 500 条")
        self.archive_more.clicked.connect(self._archive_load_more)
        row2.addWidget(self.archive_more)
        filter_layout.addLayout(row2)
        root.addWidget(filter_box)

        self.archive_table = QTableWidget(0, 5)
        self.archive_table.setHorizontalHeaderLabels(["时间", "来源", "成员", "会话", "内容摘要"])
        self.archive_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.archive_table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.archive_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.archive_table.setAlternatingRowColors(True)
        self.archive_table.verticalHeader().setVisible(False)
        header = self.archive_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.Interactive)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        self.archive_table.setColumnWidth(3, 190)
        self.archive_table.itemSelectionChanged.connect(self._archive_show_selected)
        root.addWidget(self.archive_table, 2)
        self.archive_detail = QTextBrowser()
        self.archive_detail.setOpenExternalLinks(False)
        self.archive_detail.setPlaceholderText("选择一条归档消息查看完整正文")
        self.archive_detail.setMaximumHeight(190)
        root.addWidget(self.archive_detail, 1)

        actions1 = QHBoxLayout()
        self.archive_pause = QPushButton("暂停归档")
        self.archive_pause.clicked.connect(self._toggle_archive_enabled)
        actions1.addWidget(self.archive_pause)
        export_md = QPushButton("导出 Markdown")
        export_md.clicked.connect(lambda: self.export_archive("markdown"))
        actions1.addWidget(export_md)
        export_json = QPushButton("导出 JSON")
        export_json.clicked.connect(lambda: self.export_archive("json"))
        actions1.addWidget(export_json)
        self.archive_restore_btn = QPushButton("恢复选中会话到群聊")
        self.archive_restore_btn.clicked.connect(self.restore_archive_session)
        actions1.addWidget(self.archive_restore_btn)
        open_dir = QPushButton("打开归档目录")
        open_dir.clicked.connect(self._open_archive_dir)
        actions1.addWidget(open_dir)
        actions1.addStretch(1)
        root.addLayout(actions1)
        actions2 = QHBoxLayout()
        delete_selected = QPushButton("删除选中消息")
        delete_selected.setObjectName("Danger")
        delete_selected.clicked.connect(self.delete_archive_selected)
        actions2.addWidget(delete_selected)
        delete_session = QPushButton("删除选中会话")
        delete_session.setObjectName("Danger")
        delete_session.clicked.connect(self.delete_archive_session)
        actions2.addWidget(delete_session)
        wipe = QPushButton("彻底删除全部归档")
        wipe.setObjectName("Danger")
        wipe.clicked.connect(self.wipe_archive)
        actions2.addWidget(wipe)
        actions2.addStretch(1)
        hint = QLabel("删除只影响归档库；清空当前群聊也不会删除归档。")
        hint.setObjectName("Muted")
        actions2.addWidget(hint)
        root.addLayout(actions2)
        self._archive_buttons = [self.archive_pause, export_md, export_json, self.archive_restore_btn,
                                 delete_selected, delete_session, wipe]
        if self.archive_store is None:
            for btn in self._archive_buttons:
                btn.setEnabled(False)
            self.archive_status.setText("归档库初始化失败：" + self.archive_error)
        self._archive_limit = 500

    def _reset_archive_filters(self):
        self.archive_search.clear()
        self.archive_source.setCurrentIndex(0)
        self.archive_member.setCurrentIndex(0)
        self.archive_date_from.clear()
        self.archive_date_to.clear()
        self.archive_session.setCurrentIndex(0)
        self._archive_limit = 500
        self.refresh_archive()

    def _archive_load_more(self):
        self._archive_limit += 500
        self.refresh_archive()

    def _archive_filters(self):
        session_id = self.archive_session.currentData() if hasattr(self, "archive_session") else ""
        return {
            "text": self.archive_search.text() if hasattr(self, "archive_search") else "",
            "source": self.archive_source.currentData() if hasattr(self, "archive_source") else "",
            "member": self.archive_member.currentData() if hasattr(self, "archive_member") else "",
            "session_id": session_id or "",
            "date_from": self.archive_date_from.text().strip() if hasattr(self, "archive_date_from") else "",
            "date_to": self.archive_date_to.text().strip() if hasattr(self, "archive_date_to") else "",
        }

    def refresh_archive(self):
        if self.archive_store is None:
            return
        self._archive_generation += 1
        generation = self._archive_generation
        filters = self._archive_filters()
        limit = self._archive_limit

        def work(_p):
            return {
                "result": self.archive_store.query(limit=limit, **filters),
                "stats": self.archive_store.stats(),
                "members": self.archive_store.members(),
                "sessions": self.archive_store.sessions(),
            }

        def ok(data):
            if generation != self._archive_generation or self._closing:
                return
            result = data["result"]
            stats = data["stats"]
            previous_member = self.archive_member.currentData()
            self.archive_member.blockSignals(True)
            self.archive_member.clear()
            self.archive_member.addItem("全部成员", "")
            for name in data["members"]:
                self.archive_member.addItem(name, name)
            idx = self.archive_member.findData(previous_member)
            self.archive_member.setCurrentIndex(max(0, idx))
            self.archive_member.blockSignals(False)
            previous_session = self.archive_session.currentData()
            self.archive_session.blockSignals(True)
            self.archive_session.clear()
            self.archive_session.addItem("全部会话", "")
            for session in data["sessions"]:
                label = (f"{session.get('session_title') or session['session_id']} · "
                         f"{'群聊' if session['source'] == 'group' else '单聊'} · {session['count']} 条")
                self.archive_session.addItem(label, session["session_id"])
            idx = self.archive_session.findData(previous_session)
            self.archive_session.setCurrentIndex(max(0, idx))
            self.archive_session.blockSignals(False)
            self._archive_rows = result["rows"]
            self.archive_table.setRowCount(len(self._archive_rows))
            for row, msg in enumerate(self._archive_rows):
                stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(msg["ts"]))
                source = "群聊" if msg["source"] == "group" else "单聊"
                snippet = " ".join(str(msg["content"]).split())[:180]
                values = [stamp, source, msg["name"], msg["session_title"] or msg["session_id"], snippet]
                for col, value in enumerate(values):
                    item = QTableWidgetItem(str(value))
                    if col == 0:
                        item.setData(Qt.UserRole, msg)
                        item.setToolTip("消息 ID：" + msg["id"])
                    self.archive_table.setItem(row, col, item)
            state = "归档中" if stats["enabled"] else "已暂停（新消息不会补录）"
            self.archive_pause.setText("恢复归档" if stats["enabled"] else "暂停归档")
            first = (time.strftime("%Y-%m-%d", time.localtime(stats["first_ts"]))
                     if stats["first_ts"] else "—")
            notice = self._archive_notice
            self._archive_notice = ""
            self.archive_status.setText(
                (notice + "\n" if notice else "") +
                f"{state} · 库内 {stats['messages']} 条 / {stats['sessions']} 个会话 · 最早 {first}\n"
                f"当前筛选命中 {result['total']} 条，显示 {len(result['rows'])} 条；"
                f"单次导出上限 {memory_archive.MAX_EXPORT} 条。\n{stats['path']}")
            self.archive_detail.clear()

        def err(message):
            if generation == self._archive_generation:
                self.archive_status.setText("读取归档失败：" + str(message))

        self.run_job(work, ok, err)

    def _archive_show_selected(self):
        rows = sorted({index.row() for index in self.archive_table.selectedIndexes()})
        if not rows:
            return
        msg = self._archive_rows[rows[0]] if rows[0] < len(self._archive_rows) else None
        if not msg:
            return
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(msg["ts"]))
        self.archive_detail.setPlainText(
            f"{stamp} · {'群聊' if msg['source'] == 'group' else '单聊'} · "
            f"{msg['name']} · {msg['session_title']}\n\n{msg['content']}")

    def _selected_archive_messages(self):
        rows = sorted({index.row() for index in self.archive_table.selectedIndexes()})
        return [self._archive_rows[r] for r in rows if r < len(self._archive_rows)]

    def _toggle_archive_enabled(self):
        if self.archive_store is None:
            return
        try:
            enabled = self.archive_store.enabled()
            self.archive_store.set_enabled(not enabled)
            self.refresh_archive()
        except Exception as exc:
            self.show_error("切换归档状态失败", str(exc))

    def export_archive(self, fmt):
        if self.archive_store is None:
            return
        stamp = time.strftime("%Y%m%d_%H%M%S")
        ext = "json" if fmt == "json" else "md"
        destination, _ = QFileDialog.getSaveFileName(
            self, "导出记忆归档", str(Path.home() / f"小模型_记忆归档_{stamp}.{ext}"),
            "JSON 归档 (*.json)" if fmt == "json" else "Markdown 文档 (*.md)")
        if not destination:
            return
        if not Path(destination).suffix:
            destination += "." + ext
        filters = self._archive_filters()

        def work(_p):
            return self.archive_store.export(destination, fmt=fmt, **filters)

        def ok(result):
            text = f"已导出 {result['count']} 条到：\n{result['path']}"
            if result["truncated"]:
                text += f"\n\n注意：筛选命中 {result['total']} 条，超过单次上限，本次只导出最近 {result['count']} 条并按时间正序排列。请缩小日期或会话范围分批导出。"
            QMessageBox.information(self, "导出完成", text)

        self.run_job(work, ok)

    def restore_archive_session(self):
        if self._group_running or getattr(self, "_group_starting", False):
            self.show_error("恢复会话", "请先停止当前讨论，再恢复归档会话，避免本轮上下文中途变化。")
            return
        messages = self._selected_archive_messages()
        session_id = messages[0]["session_id"] if messages else (self.archive_session.currentData() or "")
        if not session_id:
            self.show_error("恢复会话", "请先在列表中选择一条消息，或选择一个具体会话。")
            return
        if messages and messages[0]["source"] != "group":
            self.show_error("恢复会话", "单聊归档目前只支持预览和导出，不能恢复成群聊会话。")
            return
        if QMessageBox.question(
                self, "恢复归档会话",
                "将读取该会话的完整归档，并把最近 500 条恢复到群聊。\n"
                "当前非空群聊会先保存到本机暂存区，不会直接覆盖丢弃。\n\n确定恢复？") != QMessageBox.Yes:
            return

        def work(_p):
            rows = self.archive_store.session_messages(session_id)
            return rows

        def ok(rows):
            if not rows:
                self.show_error("恢复会话", "归档中没有找到该会话消息。")
                return
            if rows[0]["source"] != "group":
                self.show_error("恢复会话", "单聊归档不能恢复成群聊会话。")
                return
            title = rows[0].get("session_title") or "恢复的群聊会话"
            try:
                self.group_store.restore_session(session_id, title, rows)
                self._group_session_id = session_id
                self._group_session_title = title
                self._group_history = list(self.group_store.data.get("messages", []))
                self._render_group_history()
                self.refresh_group_members()
                self.switch_page(8)
                QMessageBox.information(
                    self, "恢复完成",
                    f"已恢复 {len(self._group_history)} 条最近消息；归档中该会话共 {len(rows)} 条。\n"
                    "当前原会话如非空，已写入群聊配置的暂存区。")
            except Exception as exc:
                self.show_error("恢复群聊失败", str(exc))

        self.run_job(work, ok)

    def delete_archive_selected(self):
        messages = self._selected_archive_messages()
        if not messages:
            self.show_error("删除选中消息", "请先选择至少一条归档消息。")
            return
        if QMessageBox.question(
                self, "删除归档消息",
                f"确定从归档库彻底删除选中的 {len(messages)} 条消息？\n"
                "当前群聊/单聊显示不受影响，但这些消息不会再自动补回归档。") != QMessageBox.Yes:
            return
        ids = [m["id"] for m in messages]

        def work(_p):
            return self.archive_store.delete_messages(ids)

        self.run_job(work, lambda n: self._archive_deleted(n, "已删除归档消息"))

    def delete_archive_session(self):
        messages = self._selected_archive_messages()
        session_id = messages[0]["session_id"] if messages else (self.archive_session.currentData() or "")
        if not session_id:
            self.show_error("删除会话", "请先选择一条消息或一个具体会话。")
            return
        if QMessageBox.question(
                self, "删除整个归档会话",
                "确定删除该会话在归档库中的全部消息？\n当前群聊的最近消息不会被清空。") != QMessageBox.Yes:
            return

        def work(_p):
            return self.archive_store.delete_session(session_id)

        self.run_job(work, lambda n: self._archive_deleted(n, "已删除归档会话"))

    def _archive_deleted(self, count, prefix):
        self.archive_detail.clear()
        self._archive_notice = f"{prefix}：{count} 条；这些编号不会被旧群聊配置重新导入。"
        self.refresh_archive()

    def wipe_archive(self):
        if self.archive_store is None:
            return
        text, ok = QInputDialog.getText(
            self, "彻底删除全部归档",
            "这会删除归档库中的全部单聊/群聊正文，且无法撤销。\n"
            "请输入“删除”继续：")
        if not ok or text.strip() != "删除":
            return

        def work(_p):
            return self.archive_store.wipe_all()

        def done(count):
            self.refresh_archive()
            QMessageBox.information(self, "归档已清空", f"已从归档库删除 {count} 条消息。")

        self.run_job(work, done)

    def _open_archive_dir(self):
        if self.archive_store is not None:
            target = Path(self.archive_store.path).parent
        else:
            target = memory_archive.archive_dir()
        target.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def _archive_live_message(self, message, source="group"):
        if self.archive_store is None or not message:
            return False
        try:
            if source == "group":
                session_id = self._group_session_id
                title = self._group_session_title
            else:
                session_id = self._chat_session_id
                title = self._chat_session_title
            archived = self.archive_store.add_message(message, source, session_id, title)
            self.archive_error = ""
            return archived
        except Exception as exc:
            self.archive_error = str(exc)
            return False

    def _migrate_initial_archive(self):
        """只在升级后迁移一次已有最近群聊，之后绝不补录暂停/删除的消息。"""
        if self.archive_store is None:
            return
        try:
            if self.archive_store.get_meta("legacy_group_migrated") == "1":
                return
            count = 0
            sessions = [(self._group_session_id, self._group_session_title,
                         self.group_store.data.get("messages", []))]
            saved = self.group_store.data.get("saved_sessions", {})
            if isinstance(saved, dict):
                for session_id, item in saved.items():
                    if isinstance(item, dict):
                        sessions.append((session_id, item.get("title") or "群聊历史会话",
                                         item.get("messages", [])))
            for session_id, title, messages in sessions:
                count += self.archive_store.add_messages(
                    messages, "group", session_id, title)
            self.archive_store.set_meta("legacy_group_migrated", "1")
            if count:
                self.archive_error = ""
        except Exception as exc:
            # 不写 migrated 标记，下次启动可重试；界面会显示归档异常。
            self.archive_error = str(exc)

    # ---------- EVA 训练手册工作台 ----------
    def _build_eva_handbook(self):
        page, root = self._page(
            "EVA 训练手册与炉前检查",
            "教材全版 v2.6 / 总计划 v1.6 原文留档。阅读、检索、源码依赖核对和人工检查记录在本机完成；"
            "不执行随附训练源码，不连接云机，也不自动批准开炉。")
        top = QHBoxLayout()
        back = QPushButton("← 返回 LoRA 训练页")
        back.clicked.connect(lambda: self.switch_page(10))
        top.addWidget(back)
        self.eva_integrity_label = QLabel("正在核对教材文件钉…")
        self.eva_integrity_label.setObjectName("Muted")
        self.eva_integrity_label.setWordWrap(True)
        top.addWidget(self.eva_integrity_label, 1)
        open_dir = QPushButton("打开手册资源目录")
        open_dir.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(eva_handbook.resource_root()))))
        top.addWidget(open_dir)
        root.addLayout(top)

        self.eva_tabs = QTabWidget()
        root.addWidget(self.eva_tabs, 1)

        read_tab = QWidget()
        read_layout = QVBoxLayout(read_tab)
        read_layout.setContentsMargins(10, 10, 10, 10)
        browse_row = QHBoxLayout()
        self.eva_doc_combo = QComboBox()
        for doc in eva_handbook.documents():
            self.eva_doc_combo.addItem(doc["title"], doc["file"])
        self.eva_doc_combo.currentIndexChanged.connect(self._eva_load_document)
        browse_row.addWidget(self.eva_doc_combo, 2)
        self.eva_heading_combo = QComboBox()
        self.eva_heading_combo.setMinimumWidth(300)
        self.eva_heading_combo.currentIndexChanged.connect(self._eva_jump_heading)
        browse_row.addWidget(self.eva_heading_combo, 2)
        read_layout.addLayout(browse_row)
        search_row = QHBoxLayout()
        self.eva_search_edit = QLineEdit()
        self.eva_search_edit.setPlaceholderText("搜索正文或病历编号，例如 L-03、naked_acc、OOM、泄题；空格分隔多个词")
        self.eva_search_edit.returnPressed.connect(self._eva_search)
        search_row.addWidget(self.eva_search_edit, 1)
        search_btn = QPushButton("全文 / 病历搜索")
        search_btn.setObjectName("Primary")
        search_btn.clicked.connect(self._eva_search)
        search_row.addWidget(search_btn)
        clear_search = QPushButton("返回全文")
        clear_search.clicked.connect(self._eva_clear_search)
        search_row.addWidget(clear_search)
        read_layout.addLayout(search_row)
        split = QHBoxLayout()
        self.eva_results = QListWidget()
        self.eva_results.setMaximumWidth(390)
        self.eva_results.itemClicked.connect(self._eva_open_hit)
        split.addWidget(self.eva_results, 1)
        self.eva_reader = QTextBrowser()
        self.eva_reader.setOpenExternalLinks(False)
        self.eva_reader.setOpenLinks(False)
        self.eva_reader.setLineWrapMode(QTextEdit.WidgetWidth)
        self.eva_reader.document().setTextWidth(760)
        self.eva_reader.viewport().installEventFilter(self)
        self.eva_reader.document().setBaseUrl(QUrl.fromLocalFile(
            str(eva_handbook.resource_root()) + os.sep))
        split.addWidget(self.eva_reader, 3)
        read_layout.addLayout(split, 1)
        self.eva_read_status = QLabel("")
        self.eva_read_status.setObjectName("Muted")
        self.eva_read_status.setWordWrap(True)
        read_layout.addWidget(self.eva_read_status)
        self.eva_tabs.addTab(read_tab, "手册阅读 / 病历搜索")

        source_tab = QWidget()
        source_layout = QVBoxLayout(source_tab)
        source_layout.setContentsMargins(10, 10, 10, 10)
        source_note = QLabel(
            "这里只做 Python 语法解析和本地 import 依赖核对，不执行源码。缺少依赖不代表脚本无效；"
            "它们可能属于另一份完整 EVA 工程。平台没有把这些缺件伪装成“一键三演”。")
        source_note.setWordWrap(True)
        source_note.setObjectName("Muted")
        source_layout.addWidget(source_note)
        self.eva_source_table = QTableWidget(0, 4)
        self.eva_source_table.setHorizontalHeaderLabels(["配套源码", "语法", "缺失的本地依赖", "接入状态"])
        self.eva_source_table.verticalHeader().setVisible(False)
        self.eva_source_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.eva_source_table.setSelectionBehavior(QTableWidget.SelectRows)
        source_header = self.eva_source_table.horizontalHeader()
        source_header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        source_header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        source_header.setSectionResizeMode(2, QHeaderView.Stretch)
        source_header.setSectionResizeMode(3, QHeaderView.Stretch)
        source_layout.addWidget(self.eva_source_table, 1)
        source_buttons = QHBoxLayout()
        audit_btn = QPushButton("重新体检")
        audit_btn.clicked.connect(self._eva_audit_sources)
        source_buttons.addWidget(audit_btn)
        export_audit = QPushButton("导出体检 JSON")
        export_audit.clicked.connect(self._eva_export_source_audit)
        source_buttons.addWidget(export_audit)
        source_buttons.addStretch(1)
        self.eva_source_status = QLabel("")
        self.eva_source_status.setObjectName("Muted")
        source_buttons.addWidget(self.eva_source_status, 1)
        source_layout.addLayout(source_buttons)
        self.eva_tabs.addTab(source_tab, "配套源码 / 缺失依赖")

        preflight = QWidget()
        preflight_layout = QVBoxLayout(preflight)
        preflight_layout.setContentsMargins(10, 10, 10, 10)
        run_row = QHBoxLayout()
        run_row.addWidget(QLabel("RUN_ID"))
        self.eva_run_id = QLineEdit()
        self.eva_run_id.setPlaceholderText("例如 furnace2_run_v3；不要填 Token、密码或真实密钥")
        run_row.addWidget(self.eva_run_id, 1)
        load_run = QPushButton("读取该炉检查单")
        load_run.clicked.connect(self._eva_load_checklist)
        run_row.addWidget(load_run)
        preflight_layout.addLayout(run_row)
        warning = QLabel(
            "附录 D 原样 11 项。勾选只代表你已人工核对并持有证据；平台不会替你执行三演，"
            "也不会仅凭勾选启动云端训练。保存“准开炉”必须 11 项全勾并填写教练、评审。")
        warning.setWordWrap(True)
        warning.setStyleSheet(f"color:{WARN}; font-weight:600;")
        preflight_layout.addWidget(warning)
        self.eva_checks = []
        for index, label in enumerate(eva_handbook.CHECKLIST_LABELS, 1):
            check = QCheckBox(f"{index}. {label}")
            self.eva_checks.append(check)
            preflight_layout.addWidget(check)
        sign_row = QHBoxLayout()
        sign_row.addWidget(QLabel("教练"))
        self.eva_coach = QLineEdit()
        sign_row.addWidget(self.eva_coach, 1)
        sign_row.addWidget(QLabel("评审"))
        self.eva_reviewer = QLineEdit()
        sign_row.addWidget(self.eva_reviewer, 1)
        preflight_layout.addLayout(sign_row)
        preflight_layout.addWidget(QLabel("证据位置 / 错题本 / 备注"))
        self.eva_check_note = QPlainTextEdit()
        self.eva_check_note.setMaximumHeight(100)
        preflight_layout.addWidget(self.eva_check_note)
        conclusion_row = QHBoxLayout()
        conclusion_row.addWidget(QLabel("结论"))
        self.eva_conclusion = QComboBox()
        self.eva_conclusion.addItem("草稿（不判放行）", "draft")
        self.eva_conclusion.addItem("准开炉（须全项和双签字）", "approve")
        self.eva_conclusion.addItem("打回整改", "reject")
        conclusion_row.addWidget(self.eva_conclusion)
        save_check = QPushButton("保存检查记录")
        save_check.setObjectName("Primary")
        save_check.clicked.connect(self._eva_save_checklist)
        conclusion_row.addWidget(save_check)
        export_check = QPushButton("导出 Markdown")
        export_check.clicked.connect(self._eva_export_checklist)
        conclusion_row.addWidget(export_check)
        open_work = QPushButton("打开检查记录目录")
        open_work.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(eva_handbook.workspace()))))
        conclusion_row.addWidget(open_work)
        conclusion_row.addStretch(1)
        preflight_layout.addLayout(conclusion_row)
        self.eva_check_status = QLabel("检查单保存在 XiaoMoXingData/训练手册工作台/。")
        self.eva_check_status.setObjectName("Muted")
        self.eva_check_status.setWordWrap(True)
        preflight_layout.addWidget(self.eva_check_status)
        preflight_layout.addStretch(1)
        self.eva_tabs.addTab(preflight, "附录 D · 炉前检查单")

        try:
            report = eva_handbook.integrity_report()
            if report["ok"]:
                self.eva_integrity_label.setText(
                    f"教材文件钉一致：{report['file_count']} 个文件 · {report['package']}")
                self.eva_integrity_label.setStyleSheet(f"color:{OK};")
            else:
                self.eva_integrity_label.setText("教材校验失败：" + "、".join(report.get("bad", [])))
                self.eva_integrity_label.setStyleSheet(f"color:{ERR};")
        except Exception as exc:
            self.eva_integrity_label.setText("教材校验不可用：" + str(exc))
        self._eva_source_rows = []
        self._eva_current_doc = ""
        self._eva_load_document()

    def on_eva_page_shown(self):
        if not getattr(self, "_eva_page_initialized", False):
            self._eva_page_initialized = True
            self._eva_audit_sources()

    def _eva_fit_images(self):
        if not hasattr(self, "eva_reader"):
            return
        width = max(360, self.eva_reader.viewport().width() - 28)
        if getattr(self, "_eva_fit_width", 0) == width:
            return
        self._eva_fit_width = width
        doc = self.eva_reader.document()
        doc.setTextWidth(width)
        root = eva_handbook.resource_root().resolve()
        for path in (root / "产品图").glob("*.png"):
            image = QImage(str(path))
            if image.isNull():
                continue
            if image.width() > width:
                image = image.scaledToWidth(int(width), Qt.SmoothTransformation)
            url = QUrl.fromLocalFile(str(path))
            doc.addResource(QTextDocument.ImageResource, url, image)
            # 相对 URL 与绝对 URL 都注册，兼容 Qt 的 Markdown 资源解析。
            doc.addResource(QTextDocument.ImageResource, QUrl(path.name), image)

    def _eva_current_file(self):
        return self.eva_doc_combo.currentData() or eva_handbook.MANUAL

    def _eva_load_document(self):
        rel = self._eva_current_file()
        try:
            text = eva_handbook.read_text(rel)
            # v2.6 正文引用“产品图_1215/”，教材 ZIP 实际目录为“产品图/”。
            # 只在渲染副本修正资源路径，不改动原文及其 SHA256。
            text = text.replace("](产品图_1215/", "](产品图/")
            self.eva_reader.document().setBaseUrl(QUrl.fromLocalFile(
                str((eva_handbook.resource_root() / rel).parent) + os.sep))
            self.eva_reader.setMarkdown(text)
            self._eva_fit_images()
            self._eva_current_doc = rel
            self.eva_heading_combo.blockSignals(True)
            self.eva_heading_combo.clear()
            self.eva_heading_combo.addItem("章节跳转…", 0)
            self._eva_headings = eva_handbook.headings(rel)
            for h in self._eva_headings:
                indent = "    " * max(0, h["level"] - 1)
                self.eva_heading_combo.addItem(indent + h["title"], h["title"])
            self.eva_heading_combo.blockSignals(False)
            self.eva_read_status.setText(f"{rel} · {len(text.splitlines())} 行；原文只读，搜索按章节和行号定位。")
        except Exception as exc:
            self.eva_reader.setPlainText("读取失败：" + str(exc))
            self.eva_read_status.setText(str(exc))

    def _eva_jump_heading(self):
        title = self.eva_heading_combo.currentData()
        if title:
            self._eva_reveal_text(str(title))
        self.eva_heading_combo.blockSignals(True)
        self.eva_heading_combo.setCurrentIndex(0)
        self.eva_heading_combo.blockSignals(False)

    def _eva_reveal_text(self, text):
        """在排版后的文档中按标题/原文定位，避免源文件行号与换行不一致。"""
        text = str(text or "").strip().lstrip("#").strip()
        if not text:
            return False
        doc = self.eva_reader.document()
        cursor = doc.find(text)
        if cursor.isNull() and len(text) > 32:
            cursor = doc.find(text[:32])
        if cursor.isNull():
            return False
        self.eva_reader.setTextCursor(cursor)
        self.eva_reader.ensureCursorVisible()
        return True

    def _eva_search(self):
        query = self.eva_search_edit.text().strip()
        if not query:
            self._eva_clear_search()
            return
        try:
            hits = eva_handbook.search(query)
        except Exception as exc:
            self.show_error("手册搜索失败", str(exc))
            return
        self.eva_results.clear()
        self._eva_hits = hits
        for hit in hits:
            item = QListWidgetItem(
                f"{hit['doc_title']} · 第 {hit['line']} 行\n{hit['chapter']}\n"
                + " ".join(hit["snippet"].split())[:240])
            item.setData(Qt.UserRole, hit)
            self.eva_results.addItem(item)
        self.eva_read_status.setText(f"命中 {len(hits)} 段；点击左侧结果跳到对应原文。")
        if not hits:
            self.eva_reader.setMarkdown("没有找到同时包含这些关键词的段落。可尝试病历号（如 L-03）或单个关键词。")

    def _eva_open_hit(self, item):
        hit = item.data(Qt.UserRole)
        if not hit:
            return
        index = self.eva_doc_combo.findData(hit["doc"] and next(
            (d["file"] for d in eva_handbook.documents() if d["id"] == hit["doc"]), ""))
        if index >= 0 and self.eva_doc_combo.currentIndex() != index:
            self.eva_doc_combo.setCurrentIndex(index)
        QTimer.singleShot(0, lambda: self._eva_reveal_text(
            hit.get("chapter") or hit.get("snippet", "")))

    def _eva_clear_search(self):
        self.eva_search_edit.clear()
        self.eva_results.clear()
        self._eva_load_document()

    def _eva_audit_sources(self):
        try:
            self._eva_source_rows = eva_handbook.source_audit()
        except Exception as exc:
            self.eva_source_status.setText("体检失败：" + str(exc))
            return
        self.eva_source_table.setRowCount(len(self._eva_source_rows))
        missing_count = 0
        for row, item in enumerate(self._eva_source_rows):
            if item["missing_local"] or not item["syntax_ok"]:
                missing_count += 1
            values = [item["name"], "通过" if item["syntax_ok"] else "语法错误",
                      "、".join(item["missing_local"]) or "—", item["note"]]
            for col, value in enumerate(values):
                table_item = QTableWidgetItem(str(value))
                if col == 0:
                    table_item.setData(Qt.UserRole, item)
                    table_item.setToolTip("SHA256：" + item["sha256"])
                self.eva_source_table.setItem(row, col, table_item)
        self.eva_source_status.setText(
            f"共 {len(self._eva_source_rows)} 个脚本；{missing_count} 个存在语法或缺件问题。"
            "未执行任何脚本。")

    def _eva_export_source_audit(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "导出源码依赖体检", str(Path.home() / "EVA源码依赖体检.json"),
            "JSON (*.json)")
        if not path:
            return
        try:
            Path(path).write_text(json.dumps({
                "audited_at": time.time(), "executed": False,
                "sources": self._eva_source_rows,
            }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            QMessageBox.information(self, "导出完成", path)
        except OSError as exc:
            self.show_error("导出失败", str(exc))

    def _eva_collect_checks(self):
        return {key: check.isChecked() for key, check in zip(
            eva_handbook.CHECKLIST_KEYS, self.eva_checks)}

    def _eva_load_checklist(self):
        run_id = self.eva_run_id.text().strip()
        try:
            data = eva_handbook.load_checklist(run_id)
        except Exception as exc:
            self.show_error("读取检查单", str(exc))
            return
        self.eva_run_id.setText(run_id)
        for key, check in zip(eva_handbook.CHECKLIST_KEYS, self.eva_checks):
            check.setChecked(bool(data.get("checks", {}).get(key)))
        self.eva_coach.setText(data.get("coach", ""))
        self.eva_reviewer.setText(data.get("reviewer", ""))
        self.eva_check_note.setPlainText(data.get("note", ""))
        index = self.eva_conclusion.findData(data.get("conclusion", "draft"))
        self.eva_conclusion.setCurrentIndex(max(0, index))
        self.eva_check_status.setText(
            "已读取：" + str(eva_handbook.checklist_path(run_id)) +
            "\n注意：读取旧记录只回填界面，不表示当前证据仍然有效。")

    def _eva_save_checklist(self):
        try:
            data = eva_handbook.save_checklist(
                self.eva_run_id.text(), self._eva_collect_checks(),
                self.eva_conclusion.currentData(), self.eva_coach.text(),
                self.eva_reviewer.text(), self.eva_check_note.toPlainText())
            self.eva_check_status.setText(
                "已保存人工检查记录：" + str(eva_handbook.checklist_path(data["run_id"])) +
                "\n平台未执行三演、未核验云端证据，也未授权开炉。")
        except Exception as exc:
            self.show_error("不能保存为准开炉", str(exc))

    def _eva_export_checklist(self):
        try:
            path = eva_handbook.export_checklist(self.eva_run_id.text())
            QMessageBox.information(self, "检查单已导出", str(path))
        except Exception as exc:
            self.show_error("导出检查单", str(exc))

    # ---------- 投喂 ----------
    def _build_feed(self):
        page, root = self._page("知识库", "导入教材与资料，建立长期检索索引。这里不执行本模型训练或 LoRA 微调；聊天附件也不会自动入库。")
        row = QHBoxLayout()
        add = QPushButton("选择文件…")
        add.setObjectName("Primary")
        add.clicked.connect(self.choose_feed_files)
        add_folder = QPushButton("选择文件夹…")
        add_folder.clicked.connect(self.choose_feed_folder)
        remove = QPushButton("移除选中")
        remove.clicked.connect(lambda: self.feed_list.takeItem(self.feed_list.currentRow()) if self.feed_list.currentRow() >= 0 else None)
        clear = QPushButton("清空")
        self.feed_modality = QComboBox()
        self.feed_modality.addItems(["自动识别", "图", "声", "文"])
        feed_btn = QPushButton("开始投喂")
        feed_btn.setObjectName("Primary")
        feed_btn.clicked.connect(self.do_feed)
        for w in (add, add_folder, remove, clear, QLabel("模态"), self.feed_modality, feed_btn):
            row.addWidget(w)
        row.addStretch(1)
        root.addLayout(row)
        self.feed_list = QListWidget()
        clear.clicked.connect(self.feed_list.clear)
        root.addWidget(self.feed_list, 2)
        self.feed_log = QPlainTextEdit()
        self.feed_log.setReadOnly(True)
        root.addWidget(self.feed_log, 1)

    def choose_feed_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择投喂材料", "", "所有文件 (*)")
        self._add_feed_paths(files)

    def choose_feed_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择知识库资料文件夹")
        if folder:
            self.add_feed_folder_paths([folder])

    def add_feed_folder_paths(self, paths):
        """选择/拖入只加入待投喂清单，不自动写知识库。"""
        files = []
        skipped = 0
        folder_count = 0
        for raw in paths:
            if len(files) >= 300:
                break
            path = Path(str(raw))
            if path.is_dir():
                folder_count += 1
                for current, dirnames, filenames in os.walk(path, followlinks=False):
                    dirnames[:] = [d for d in dirnames if d not in chat_attachments.SKIP_DIRS
                                   and not d.startswith(".")]
                    for name in sorted(filenames):
                        if name.startswith("."):
                            continue
                        file_path = Path(current) / name
                        if file_path.is_symlink():
                            continue
                        # 图片/音频也允许按原件登记；明显的程序与数据文件不批量导入。
                        if file_path.suffix.lower() in {
                                ".exe", ".dll", ".pyc", ".zip", ".7z", ".rar",
                                ".db", ".sqlite", ".json"}:
                            skipped += 1
                            continue
                        files.append(str(file_path))
                        if len(files) >= 300:
                            break
                    if len(files) >= 300:
                        break
            elif path.is_file():
                files.append(str(path))
            else:
                skipped += 1
        before = self.feed_list.count()
        self._add_feed_paths(files)
        added = self.feed_list.count() - before
        self.feed_log.appendPlainText(
            f"拖入/选择 {folder_count} 个文件夹：新增 {added} 件到待投喂清单，"
            f"清单共 {self.feed_list.count()} 件；点击“开始投喂”后才会建索引。")
        if skipped:
            self.feed_log.appendPlainText(
                f"批量选择：跳过 {skipped} 个程序、压缩包、数据库、JSON 配置或无效路径。")
        if len(files) >= 300:
            self.feed_log.appendPlainText("一次最多扫描 300 件；其余资料请分批添加。")

    def _add_feed_paths(self, files):
        existing = {self.feed_list.item(i).text() for i in range(self.feed_list.count())}
        for path in files:
            if path not in existing:
                self.feed_list.addItem(path)
                existing.add(path)

    def do_feed(self):
        files = [self.feed_list.item(i).text() for i in range(self.feed_list.count())]
        if not files:
            self.show_error("投喂", "先选择文件")
            return
        modality = self.feed_modality.currentText()
        payload = {"文件": files, "模态": None if modality == "自动识别" else modality}

        def work(_p):
            return self.bus.feed(payload)

        def ok(data):
            data = data if isinstance(data, dict) else {}
            added = data.get("新增") or []
            updated = data.get("更新") or []
            skipped = data.get("跳过") or []
            invalid = data.get("无效") or []
            self.feed_log.appendPlainText(
                f"新增 {len(added)} 件，更新 {len(updated)} 件，"
                f"跳过 {len(skipped)} 件（其中无效 {len(invalid)} 件）；"
                f"清单 {data.get('清单件数', '?')} 件；生效：{data.get('生效', '?')}")
            for path in added:
                self.feed_log.appendPlainText("  + " + str(path))
            for path in updated:
                self.feed_log.appendPlainText("  ↻ " + str(path))
            for row in skipped:
                if isinstance(row, dict):
                    self.feed_log.appendPlainText(
                        f"  - {row.get('文件', '?')}（{row.get('原因', '跳过')}）")
            if data.get("说明"):
                self.feed_log.appendPlainText("  说明：" + str(data["说明"]))
            # 重复件已在后端核对；无效/失败件保留，便于移除或改正后重试。
            done_paths = {os.path.abspath(str(x)) for x in
                          (data.get("新增来源") or []) + (data.get("更新来源") or [])}
            invalid_paths = {os.path.abspath(str(x.get("文件", "")))
                            for x in invalid if isinstance(x, dict)}
            skipped_paths = {os.path.abspath(str(x.get("文件", "")))
                             for x in skipped if isinstance(x, dict)} - invalid_paths
            handled = done_paths | skipped_paths
            keep = []
            for i in range(self.feed_list.count()):
                original = self.feed_list.item(i).text()
                keys = {os.path.abspath(original)}
                if not os.path.isabs(original):
                    keys.add(os.path.abspath(os.path.join(self._service_dir(), original)))
                if keys & handled:
                    continue
                keep.append(original)
            self.feed_list.clear()
            self.feed_list.addItems(keep)
            self.load_kb()
            if data.get("检索库错误") or data.get("模型错误"):
                self.show_error("投喂未全部生效",
                                "\n".join(str(data[k]) for k in ("检索库错误", "模型错误")
                                          if data.get(k)))

        def err(message):
            # 网络/HTTP 失败时不清列表，用户可直接重试。
            self.feed_log.appendPlainText("投喂失败：" + str(message))
            self.show_error("投喂失败", str(message))

        self.run_job(work, ok, on_err=err)

    # ---------- 设置 ----------
    def _build_settings(self):
        page, root = self._page("设置与口岸", "令牌只通过 Authorization 请求头发送；地址会记住，令牌不写入 QSettings。")
        box = QFormLayout()
        self.base_edit = QLineEdit(self.bus.base)
        self.base_edit.setPlaceholderText("http://127.0.0.1:8765")
        self.token_edit = QLineEdit(self.bus.token)
        self.token_edit.setEchoMode(QLineEdit.Password)
        self.token_edit.setPlaceholderText("本机总线令牌")
        show_token = QCheckBox("显示")
        show_token.toggled.connect(lambda checked: self.token_edit.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password))
        token_row = QHBoxLayout()
        token_row.addWidget(self.token_edit, 1)
        token_row.addWidget(show_token)
        box.addRow("总线地址", self.base_edit)
        box.addRow("令牌", token_row)
        connect_row = QHBoxLayout()
        apply_btn = QPushButton("应用并测试连接")
        apply_btn.setObjectName("Primary")
        apply_btn.clicked.connect(self.apply_connection)
        save_token_btn = QPushButton("保存令牌到本机配置")
        save_token_btn.clicked.connect(self.save_token_to_config)
        connect_row.addWidget(apply_btn)
        connect_row.addWidget(save_token_btn)
        classic_btn = QPushButton("打开经典完整工作台")
        classic_btn.setToolTip("经典 Tk 版保留多栏对话、悬浮浏览器和老师模式；与 Qt 共用总线配置。")
        classic_btn.clicked.connect(self.open_classic)
        connect_row.addWidget(classic_btn)
        connect_row.addStretch(1)
        box.addRow("", connect_row)
        root.addWidget(_card(box))

        auth_box = QVBoxLayout()
        self.auth_enabled = QCheckBox("允许网页抓取（后端写权限）")
        self.auth_domains = QLineEdit()
        self.auth_domains.setPlaceholderText("允许域，逗号分隔，例如 docs.python.org")
        self.auth_daily = QComboBox()
        self.auth_daily.setEditable(True)
        self.auth_daily.addItems(["5", "50", "200"])
        self.auth_daily.setToolTip("每个域每天的抓取上限，由总线执行")
        self._auth_tools = []
        auth_form = QFormLayout()
        auth_form.addRow(self.auth_enabled)
        auth_form.addRow("允许域", self.auth_domains)
        auth_form.addRow("每日上限", self.auth_daily)
        auth_box.addLayout(auth_form)
        auth_row = QHBoxLayout()
        load_auth = QPushButton("读取权限")
        load_auth.clicked.connect(self.load_auth)
        save_auth = QPushButton("保存权限")
        save_auth.clicked.connect(self.save_auth)
        fetch_btn = QPushButton("抓取当前 URL")
        fetch_btn.clicked.connect(self.fetch_url)
        auth_row.addWidget(load_auth)
        auth_row.addWidget(save_auth)
        auth_row.addWidget(fetch_btn)
        auth_row.addStretch(1)
        auth_box.addLayout(auth_row)
        self.fetch_url_edit = QLineEdit()
        self.fetch_url_edit.setPlaceholderText("https://允许域内的网址")
        auth_box.addWidget(self.fetch_url_edit)
        root.addWidget(_card(auth_box))

        kb_box = QVBoxLayout()
        kb_head = QHBoxLayout()
        kb_head.addWidget(QLabel("榜样原件登记（清单前 10 条；文本检索层见分子链库）"))
        kb_refresh = QPushButton("刷新知识库")
        kb_refresh.clicked.connect(self.load_kb)
        kb_head.addStretch(1)
        kb_head.addWidget(kb_refresh)
        kb_box.addLayout(kb_head)
        self.kb_table = QTableWidget(0, 4)
        self.kb_table.setHorizontalHeaderLabels(["模态", "登记文件", "字节", "sha16"])
        self.kb_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        kb_box.addWidget(self.kb_table)
        root.addWidget(_card(kb_box), 1)

    def apply_connection(self):
        base = self.base_edit.text().strip().rstrip("/")
        if not base.startswith(("http://", "https://")):
            self.show_error("地址", "总线地址需以 http:// 或 https:// 开头")
            return
        self.bus = Bus(base, token=self.token_edit.text().strip(),
                       config_path=runtime_paths.config_path())
        self.settings.setValue("bus_url", base)
        self._status_generation += 1
        self._invalidate_latency()
        self.refresh_status(quiet=False)

    def open_classic(self):
        if getattr(sys, "frozen", False) and not os.environ.get("XIAOMOXING_SOURCE_DIR"):
            self.show_error(
                "经典工作台",
                "免 Python 的 Qt 可执行版只包含当前 Qt 前台。\n"
                "经典 Tk 多栏/老师模式请使用完整源码包中的 app.py。")
            return
        if (importlib.util.find_spec("tkinter") is None
                or importlib.util.find_spec("_tkinter") is None):
            self.show_error(
                "经典工作台",
                "当前随包 Python 不含 Tk/Tcl，无法启动经典工作台。\n"
                "Qt 群聊、主持人、流式回复、浏览器、训练和测量不受影响；"
                "需要经典 Tk 功能时，请在完整 Python 环境运行源码版 app.py。")
            return
        app_py = os.path.join(self._service_dir(), "app.py")
        if not os.path.isfile(app_py):
            self.show_error("经典工作台", "未找到 app.py")
            return
        ok = QProcess.startDetached(sys.executable, [app_py], self._service_dir())
        if not ok:
            self.show_error("经典工作台", "无法启动 Tk app.py；请用原经典客户端入口。")

    def _config_path(self):
        return runtime_paths.config_path()

    def save_token_to_config(self):
        path = self._config_path()
        if not path or not os.path.isfile(path):
            self.show_error("保存失败", "没有找到本机 总线配置.json；外部总线请在其配置中设置。")
            return
        token = self.token_edit.text().strip()
        if not token:
            self.show_error("令牌", "令牌不能为空")
            return
        try:
            with open(path, encoding="utf-8") as f:
                cfg = json.load(f)
            cfg["令牌"] = token
            tmp = path + ".qt.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
            self.bus.token = token
            QMessageBox.information(self, "已保存", "令牌已写入本机总线配置.json；需重启本机总线后生效。")
        except OSError as exc:
            self.show_error("保存失败", str(exc))

    def load_auth(self):
        self.run_job(lambda _p: self.bus.auth(), self._show_auth)

    def _show_auth(self, data):
        self.auth_enabled.setEnabled(True)
        self.auth_enabled.setText("允许网页抓取（后端写权限）" if data.get("写") == 1 else "网页抓取已关闭（后端写权限）")
        self.auth_enabled.setChecked(data.get("写") == 1)
        self._auth_tools = data.get("可调") or []
        domains = data.get("域", "")
        if isinstance(domains, (list, tuple)):
            domains = ",".join(str(x) for x in domains)
        self.auth_domains.setText(str(domains or ""))
        daily = str(data.get("日限", 5))
        idx = self.auth_daily.findText(daily)
        if idx >= 0:
            self.auth_daily.setCurrentIndex(idx)

    def save_auth(self):
        enabled = self.auth_enabled.isChecked()
        domains = ",".join(x.strip().lower() for x in self.auth_domains.text().replace("\n", ",").split(",") if x.strip())
        if enabled and not domains:
            self.show_error("权限", "开启网页抓取前至少填写一个允许域；空名单会拒绝所有网址。")
            return
        try:
            daily = int(self.auth_daily.currentText())
            if daily < 0:
                raise ValueError
        except ValueError:
            self.show_error("权限", "每日上限须为非负整数")
            return
        payload = {"写": 1 if enabled else 0,
                   "可调": self._auth_tools,
                   "域": domains,
                   "日限": daily}
        self.run_job(lambda _p: self.bus.set_auth(payload), self._show_auth)

    def fetch_url(self):
        url = self.fetch_url_edit.text().strip()
        if not url:
            return
        self.run_job(lambda _p: self.bus.fetch(url),
                     lambda data: QMessageBox.information(self, "抓取结果", _json_text(data)[:6000]))

    def load_kb(self):
        def work(_p):
            return self.bus.kb()

        def ok(data):
            rows = data.get("主题", []) if isinstance(data, dict) else []
            self.kb_table.setRowCount(len(rows))
            for r, item in enumerate(rows):
                if isinstance(item, dict):
                    values = [item.get("modality", item.get("模态", "")),
                              item.get("path", item.get("句", item.get("来源", ""))),
                              item.get("bytes", ""),
                              item.get("sha16", "")]
                else:
                    values = ["", str(item), "", ""]
                for c, value in enumerate(values):
                    self.kb_table.setItem(r, c, QTableWidgetItem(str(value)))

        self.run_job(work, ok)

    # ---------- 多模型群聊 ----------
    def _build_group_chat(self):
        page = QWidget()
        page.setObjectName("PageRoot")
        root = QVBoxLayout(page)
        root.setContentsMargins(28, 18, 28, 18)
        root.setSpacing(9)

        header = QHBoxLayout()
        heading = QVBoxLayout()
        title = QLabel("群聊空间")
        title.setObjectName("PageTitle")
        self.group_header_count = QLabel("本地成员可用")
        self.group_header_count.setObjectName("Muted")
        heading.addWidget(title)
        heading.addWidget(self.group_header_count)
        header.addLayout(heading)
        header.addStretch(1)
        self.group_plugin_btn = QToolButton()
        self.group_plugin_btn.setText("插件与工具")
        self.group_plugin_btn.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.group_plugin_btn.setToolTip("选择本轮群聊可使用的工具和共享资料")
        self.group_plugin_btn.clicked.connect(self.open_group_plugins)
        self.action_web_tools = QAction("联网搜索 / 读取网页", self, checkable=True)
        self.action_web_tools.setChecked(self.settings.value("group/web_tools", True, bool))
        self.action_web_tools.toggled.connect(lambda on: self.group_web_tools.setChecked(on))
        self.group_web_tools = ToggleSwitch()
        self.group_web_tools.setChecked(self.action_web_tools.isChecked())
        self.group_web_tools.toggled.connect(self._sync_group_plugin_actions)
        self.action_share_knowledge = QAction("共享本机知识库片段", self, checkable=True)
        self.action_share_knowledge.setChecked(
            self.settings.value("group/share_knowledge", False, bool))
        self.action_share_knowledge.toggled.connect(
            lambda on: self.group_share_knowledge.setChecked(on))
        self.group_share_knowledge = ToggleSwitch()
        self.group_share_knowledge.setChecked(self.action_share_knowledge.isChecked())
        self.group_share_knowledge.toggled.connect(self._sync_group_plugin_actions)
        self.group_sources_btn = QPushButton("仓库 / 云盘")
        self.group_sources_btn.setObjectName("Ghost")
        self.group_sources_btn.clicked.connect(self.open_connected_sources)
        header.addWidget(self.group_sources_btn)
        self.group_archive_btn = QPushButton("记忆归档")
        self.group_archive_btn.setObjectName("Ghost")
        self.group_archive_btn.clicked.connect(lambda: self.switch_page(11))
        header.addWidget(self.group_archive_btn)
        header.addWidget(self.group_plugin_btn)
        self.group_mode_btn = QPushButton("发言设置")
        self.group_mode_btn.setObjectName("Ghost")
        self.group_mode_btn.clicked.connect(self.open_group_settings)
        header.addWidget(self.group_mode_btn)
        self.group_members_btn = QPushButton("成员")
        self.group_members_btn.setObjectName("Ghost")
        self.group_members_btn.clicked.connect(self.open_group_members)
        header.addWidget(self.group_members_btn)
        self.group_open_browser = QPushButton("浏览器")
        self.group_open_browser.setObjectName("Ghost")
        self.group_open_browser.clicked.connect(lambda: self.switch_page(9))
        header.addWidget(self.group_open_browser)
        root.addLayout(header)

        self.group_status = QLabel("Enter 发送；@成员名 可指定发言。")
        self.group_status.setObjectName("Muted")
        self.group_status.setWordWrap(True)
        root.addWidget(self.group_status)
        self.group_view = QTextBrowser()
        self.group_view.setOpenLinks(False)
        self.group_view.setOpenExternalLinks(False)
        self.group_view.anchorClicked.connect(self.open_group_link)
        self.group_view.setPlaceholderText("还没有消息。可以提问、@成员，或把文件拖进来。")
        root.addWidget(self.group_view, 1)

        stop_row = QHBoxLayout()
        self.group_stop = QPushButton("■  停止讨论")
        self.group_stop.setObjectName("Ghost")
        self.group_stop.clicked.connect(self.stop_group_chat)
        self.group_stop.setEnabled(False)
        stop_row.addWidget(self.group_stop)
        stop_row.addStretch(1)
        root.addLayout(stop_row)
        self.group_attachment_label = QLabel("")
        self.group_attachment_label.setObjectName("Muted")
        self.group_attachment_label.setWordWrap(True)
        self.group_attachment_label.setVisible(False)
        self.group_attachment_remove = QPushButton("移除")
        self.group_attachment_remove.setObjectName("Ghost")
        self.group_attachment_remove.setVisible(False)
        self.group_attachment_remove.clicked.connect(self.clear_group_attachments)
        group_attachment_row = QHBoxLayout()
        group_attachment_row.setContentsMargins(4, 0, 4, 0)
        group_attachment_row.addWidget(self.group_attachment_label, 1)
        group_attachment_row.addWidget(self.group_attachment_remove, 0, Qt.AlignTop)
        root.addLayout(group_attachment_row)

        composer = QFrame()
        composer.setObjectName("Composer")
        outer = QVBoxLayout(composer)
        outer.setContentsMargins(12, 7, 12, 9)
        outer.setSpacing(2)
        self.group_input = GroupInputEdit()
        self.group_input.setObjectName("GroupInput")
        self.group_input.setFixedHeight(84)
        self.group_input.setPlaceholderText("发送给群聊… 输入 @ 选择成员；可拖入文件、图片或文件夹，截图可 Ctrl+V")
        self.group_input.setToolTip(LOCAL_TOOL_HELP)
        self.group_input.sendRequested.connect(self.send_group_message)
        self.group_input.filesDropped.connect(self.add_group_attachments)
        self.group_input.imagePasted.connect(self.add_pasted_group_image)
        self.group_input.dragStateChanged.connect(self._set_drop_highlight)
        outer.addWidget(self.group_input)
        input_row = QHBoxLayout()
        plus = QToolButton()
        plus.setText("＋")
        plus.setObjectName("IconButton")
        plus.setToolTip("添加文件或文件夹")
        plus.clicked.connect(lambda: self.show_attachment_menu(
            plus, self.add_group_attachments, self.clear_group_attachments))
        input_row.addWidget(plus)
        hint = QLabel("附件")
        hint.setObjectName("Muted")
        input_row.addWidget(hint)
        input_row.addStretch(1)
        self.group_send = QPushButton("发送  ↑")
        self.group_send.setObjectName("Primary")
        self.group_send.clicked.connect(self.send_group_message)
        input_row.addWidget(self.group_send)
        outer.addLayout(input_row)
        root.addWidget(composer)
        self.stack.addWidget(page)

        # 高级发言设置放在独立对话框，主界面只保留任务和输入。
        self.group_settings_dialog = QDialog(self)
        self.group_settings_dialog.setWindowTitle("发言与研究设置")
        self.group_settings_dialog.resize(650, 520)
        settings_root = QVBoxLayout(self.group_settings_dialog)
        settings_root.setContentsMargins(22, 20, 22, 18)
        settings_root.setSpacing(12)
        form = QFormLayout()
        self.group_mode = QComboBox()
        self.group_mode.addItem("按需发言 · 可 @ 或指定成员", "on_demand")
        self.group_mode.addItem("自由发言 · 按轮次接续", "free")
        self.group_mode.addItem("主持人模式 · 自动选人/总结", "host")
        self.group_mode.currentIndexChanged.connect(self._group_mode_changed)
        form.addRow("发言方式", self.group_mode)
        self.group_target = QComboBox()
        form.addRow("指定成员", self.group_target)
        self.group_rounds = QSpinBox()
        self.group_rounds.setRange(1, 10)
        self.group_rounds.setValue(2)
        self.group_rounds.setEnabled(False)
        self.group_rounds.setSuffix(" 轮")
        form.addRow("自由发言轮数", self.group_rounds)
        self.group_context = QSpinBox()
        self.group_context.setRange(2, 30)
        self.group_context.setValue(16)
        self.group_context.setSuffix(" 条")
        form.addRow("带入最近上下文", self.group_context)
        settings_root.addLayout(form)

        host_box = QFrame()
        host_box.setObjectName("Card")
        host_form = QFormLayout(host_box)
        self.group_host_label = QLabel("主持人")
        self.group_host = QComboBox()
        host_form.addRow(self.group_host_label, self.group_host)
        self.group_steps_label = QLabel("最多成员发言")
        self.group_max_steps = QSpinBox()
        self.group_max_steps.setRange(1, 20)
        self.group_max_steps.setValue(8)
        host_form.addRow(self.group_steps_label, self.group_max_steps)
        self.group_review_enabled = QCheckBox("总结后复核（仅讨论回执，会增加 API 调用）")
        self.group_review_enabled.setChecked(True)
        self.group_review_enabled.toggled.connect(
            lambda _on: self.group_reviewer.setEnabled(
                self.group_mode.currentData() == "host"
                and self.group_review_enabled.isChecked()
                and not self._group_running))
        host_form.addRow(self.group_review_enabled)
        self.group_review_label = QLabel("复核员")
        self.group_reviewer = QComboBox()
        self.group_reviewer.setMinimumWidth(260)
        host_form.addRow(self.group_review_label, self.group_reviewer)
        self.group_review_hint = QLabel("独立复核优先；选主持人则为同源自检。复核不是代码终检。")
        self.group_review_hint.setObjectName("Muted")
        host_form.addRow(self.group_review_hint)
        self.group_host_box = host_box
        settings_root.addWidget(host_box)

        self.group_stream = QCheckBox("外部回复流式显示（仅支持 stream 的接口）")
        self.group_stream.setChecked(True)
        settings_root.addWidget(self.group_stream)
        source_box = QFrame()
        source_box.setObjectName("Card")
        source_layout = QVBoxLayout(source_box)
        source_layout.setContentsMargins(14, 12, 14, 12)
        self.group_auto_sources = QCheckBox("自动任务开始前同步已启用的仓库 / 云盘")
        self.group_auto_sources.setChecked(
            self.settings.value("group/auto_sources", True, bool))
        self.group_auto_sources.setToolTip(
            "主持人自动规划、自由轮次和普通群聊启动前均先读取一次；同步失败则不开始，避免假装已读。")
        self.group_auto_sources.toggled.connect(
            lambda on: self.settings.setValue("group/auto_sources", bool(on)))
        source_layout.addWidget(self.group_auto_sources)
        source_row = QHBoxLayout()
        self.group_source_status = QLabel("尚未同步仓库 / 云盘")
        self.group_source_status.setObjectName("Muted")
        self.group_source_status.setWordWrap(True)
        source_row.addWidget(self.group_source_status, 1)
        source_sync = QPushButton("立即同步")
        source_sync.clicked.connect(self.sync_connected_sources_now)
        source_row.addWidget(source_sync, 0, Qt.AlignTop)
        source_manage = QPushButton("管理连接")
        source_manage.clicked.connect(self.open_connected_sources)
        source_row.addWidget(source_manage, 0, Qt.AlignTop)
        source_layout.addLayout(source_row)
        settings_root.addWidget(source_box)
        privacy = QLabel(
            "按需：未 @/指定时顺序分配一位；@ 多位则依次发言。\n"
            "自由：每轮所有启用成员各发言一次。停止后不再启动后续成员。\n"
            "附件文本只在本轮运行上下文使用，落盘仅保留摘要；后续新消息不会自动重发附件。\n"
            "外部请求会携带最近群聊记录；API 调用可能产生服务商费用。")
        privacy.setObjectName("Muted")
        privacy.setWordWrap(True)
        settings_root.addWidget(privacy)
        self.group_config_label = QLabel()
        self.group_config_label.setObjectName("Muted")
        self.group_config_label.setWordWrap(True)
        settings_root.addWidget(self.group_config_label)
        settings_root.addStretch(1)
        close_settings = QPushButton("完成")
        close_settings.setObjectName("Primary")
        close_settings.clicked.connect(self.group_settings_dialog.accept)
        settings_root.addWidget(close_settings, 0, Qt.AlignRight)

        self.group_members_dialog = QDialog(self)
        self.group_members_dialog.setWindowTitle("群成员")
        self.group_members_dialog.resize(440, 570)
        member_root = QVBoxLayout(self.group_members_dialog)
        member_root.setContentsMargins(18, 16, 18, 16)
        member_root.addWidget(QLabel("启用成员"))
        self.group_members = QListWidget()
        self.group_members.setObjectName("MemberList")
        self.group_members.itemChanged.connect(self.group_member_toggled)
        member_root.addWidget(self.group_members, 1)
        member_btns = QGridLayout()
        self.group_add = QPushButton("添加 API 成员")
        self.group_add.setObjectName("Primary")
        self.group_add.clicked.connect(self.add_group_member)
        self.group_edit = QPushButton("编辑 / 测试连接")
        self.group_edit.clicked.connect(self.edit_group_member)
        self.group_remove = QPushButton("移除")
        self.group_remove.clicked.connect(self.remove_group_member)
        member_btns.addWidget(self.group_add, 0, 0)
        member_btns.addWidget(self.group_edit, 0, 1)
        member_btns.addWidget(self.group_remove, 1, 0, 1, 2)
        member_root.addLayout(member_btns)
        self.group_clear = QPushButton("清空本机群聊记录")
        self.group_clear.setObjectName("Danger")
        self.group_clear.clicked.connect(self.clear_group_history)
        member_root.addWidget(self.group_clear)
        close_members = QPushButton("完成")
        close_members.clicked.connect(self.group_members_dialog.accept)
        member_root.addWidget(close_members)

        self.group_plugins_dialog = self._build_group_plugins_dialog()
        self.refresh_group_members()
        self._group_mode_changed()
        self._sync_group_plugin_actions()

    def _plugin_card(self, icon, name, badge, description, checkbox, privacy):
        card = QFrame()
        card.setObjectName("PluginCard")
        root = QVBoxLayout(card)
        root.setContentsMargins(18, 16, 18, 15)
        root.setSpacing(8)
        top = QHBoxLayout()
        icon_label = QLabel(icon)
        icon_label.setFixedSize(36, 36)
        icon_label.setAlignment(Qt.AlignCenter)
        icon_label.setStyleSheet(
            "background:#e9f3f0;color:#0f766e;border-radius:10px;font-size:18px;font-weight:700;")
        top.addWidget(icon_label)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        name_label = QLabel(name)
        name_label.setObjectName("PluginName")
        title_box.addWidget(name_label)
        badge_label = QLabel(badge)
        badge_label.setObjectName("PluginBadge")
        title_box.addWidget(badge_label, 0, Qt.AlignLeft)
        top.addLayout(title_box, 1)
        checkbox.setCursor(Qt.PointingHandCursor)
        top.addWidget(checkbox, 0, Qt.AlignTop)
        root.addLayout(top)
        desc = QLabel(description)
        desc.setObjectName("PluginDesc")
        desc.setWordWrap(True)
        root.addWidget(desc)
        privacy_label = QLabel(privacy)
        privacy_label.setObjectName("PluginPrivacy")
        privacy_label.setWordWrap(True)
        root.addWidget(privacy_label)
        return card

    def _build_group_plugins_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("插件与工具")
        dialog.resize(650, 610)
        root = QVBoxLayout(dialog)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(12)
        root.addLayout(_title("插件与工具", "只显示当前已接入的能力。更改自动保存，后续发言按当前选择执行。"))
        root.addWidget(self._plugin_card(
            "网", "联网搜索与网页读取", "已接入 · 公开网页",
            "外部模型支持 tools/tool_calls 时可自主搜索、读取网页；本地成员可使用 "
            "/web_search、/web_fetch、/web_research 或明确搜索指令。最多 3 轮工具调用。",
            self.group_web_tools,
            "隐私：搜索词和 URL 会发送给公开搜索/网站；不携带浏览器 Cookie，不读取登录后页面。"))
        root.addWidget(self._plugin_card(
            "库", "共享本机知识库", "默认关闭 · 只读",
            "每次外部发言前检索同一套分子链库，最多附带 4 条非近似命中及层文件名。"
            "不会上传整库、绝对路径、群聊配置或细胞状态。",
            self.group_share_knowledge,
            "隐私：开启后，命中的知识片段会随请求发送给你配置的 API 成员；主持人和回执复核不自动附带。"))
        unavailable = QLabel(
            "仓库与云盘：点上方“仓库 / 云盘”配置 GitHub、Gitee、WebDAV 或本机同步目录；"
            "可在自动任务前读取资料，WebDAV 可双向同步，Git 可拉取/提交/普通推送。"
            "飞书、WPS、百度/阿里网盘等专有授权尚未接入。\n"
            "附件与文件夹：直接拖入对话/群聊只用于本轮；在知识库页拖入并点击“开始投喂”才会长期入库。")
        unavailable.setObjectName("Muted")
        unavailable.setWordWrap(True)
        root.addWidget(unavailable)
        root.addStretch(1)
        bottom = QHBoxLayout()
        self.group_plugin_summary = QLabel()
        self.group_plugin_summary.setObjectName("Muted")
        bottom.addWidget(self.group_plugin_summary, 1)
        done = QPushButton("完成")
        done.setObjectName("Primary")
        done.clicked.connect(dialog.accept)
        bottom.addWidget(done)
        root.addLayout(bottom)
        return dialog

    def open_group_plugins(self):
        self._hide_drag_overlay()
        self._sync_group_plugin_actions()
        self.group_plugins_dialog.exec()

    def _sync_group_plugin_actions(self):
        if not hasattr(self, "group_plugin_btn"):
            return
        for action, checkbox in ((self.action_web_tools, self.group_web_tools),
                                 (self.action_share_knowledge, self.group_share_knowledge)):
            action.blockSignals(True)
            action.setChecked(checkbox.isChecked())
            action.blockSignals(False)
            checkbox.setText("已开启" if checkbox.isChecked() else "已关闭")
        enabled = sum((self.group_web_tools.isChecked(),
                       self.group_share_knowledge.isChecked()))
        self.group_plugin_btn.setText(f"插件与工具 · {enabled} 项启用")
        if hasattr(self, "group_plugin_summary"):
            self.group_plugin_summary.setText(f"{enabled} 项启用 · 更改已自动保存")
        self.settings.setValue("group/web_tools", self.group_web_tools.isChecked())
        self.settings.setValue("group/share_knowledge", self.group_share_knowledge.isChecked())

    # ---------- 仓库 / 云盘连接 ----------
    def _load_connected_profiles(self):
        try:
            self._connected_profiles = connected_sources.load_profiles()
        except Exception as exc:
            self._connected_profiles = []
            if hasattr(self, "group_source_status"):
                self.group_source_status.setText("连接配置读取失败：" + str(exc)[:180])
        return self._connected_profiles

    def open_connected_sources(self):
        self._hide_drag_overlay()
        self._load_connected_profiles()
        if not hasattr(self, "connected_sources_dialog"):
            self._build_connected_sources_dialog()
        self._refresh_source_list()
        self.connected_sources_dialog.exec()

    def _source_form_row(self, form, label, field):
        title = QLabel(label)
        form.addRow(title, field)
        return title

    def _build_connected_sources_dialog(self):
        dialog = self.connected_sources_dialog = QDialog(self)
        dialog.setWindowTitle("仓库与云盘 · 连接与双向同步")
        dialog.resize(1060, 780)
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(22, 18, 22, 18)
        outer.setSpacing(10)
        outer.addLayout(_title(
            "仓库、云盘与双向同步", "自动任务可读取来源；WebDAV 或本机网盘目录可与独立工作目录安全双向合并，Git 可拉取/提交/普通推送。先预览再执行，不 force、不执行仓库代码。"))
        body = QHBoxLayout()
        left = QVBoxLayout()
        self.source_list = QListWidget()
        self.source_list.setMinimumWidth(270)
        self.source_list.currentRowChanged.connect(self._source_selected)
        left.addWidget(self.source_list, 1)
        new_btn = QPushButton("＋ 新建连接")
        new_btn.setObjectName("Primary")
        new_btn.clicked.connect(self._new_source_profile)
        left.addWidget(new_btn)
        remove_btn = QPushButton("删除所选连接")
        remove_btn.setObjectName("Danger")
        remove_btn.clicked.connect(self._remove_source_profile)
        left.addWidget(remove_btn)
        body.addLayout(left, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        form_host = QWidget()
        form = QFormLayout(form_host)
        form.setContentsMargins(8, 2, 8, 2)
        form.setSpacing(9)
        self.source_name = QLineEdit()
        self.source_name.setPlaceholderText("例如：项目文档仓库 / 我的 WebDAV")
        form.addRow("显示名称", self.source_name)
        self.source_kind = QComboBox()
        for key, label in connected_sources.KINDS.items():
            self.source_kind.addItem(label, key)
        self.source_kind.currentIndexChanged.connect(self._source_kind_changed)
        form.addRow("来源类型", self.source_kind)
        self.source_enabled = QCheckBox("启用此连接（自动任务可同步）")
        self.source_enabled.setChecked(True)
        form.addRow("", self.source_enabled)

        self.source_url = QLineEdit()
        self.source_url.setPlaceholderText("https://github.com/组织/仓库")
        self.source_url_label = QLabel("仓库地址")
        self.source_local_browse = QPushButton("选择同步目录…")
        self.source_local_browse.clicked.connect(self._browse_source_dir)
        url_row = QWidget()
        url_layout = QHBoxLayout(url_row)
        url_layout.setContentsMargins(0, 0, 0, 0)
        url_layout.addWidget(self.source_url, 1)
        url_layout.addWidget(self.source_local_browse)
        form.addRow(self.source_url_label, url_row)

        self.source_branch = QLineEdit()
        self.source_branch.setPlaceholderText("留空使用仓库默认分支；例如 main")
        self.source_branch_label = self._source_form_row(form, "分支", self.source_branch)
        self.source_path = QLineEdit()
        self.source_path.setPlaceholderText("可选子目录，例如 docs/guides；留空读取整个仓库的优先文本")
        self.source_path_label = self._source_form_row(form, "目录 / 远端路径", self.source_path)
        self.source_username = QLineEdit()
        self.source_username.setPlaceholderText("WebDAV 用户名；GitHub/Gitee 通常可留空")
        self.source_username_label = self._source_form_row(form, "用户名", self.source_username)
        self.source_token = QLineEdit()
        self.source_token.setEchoMode(QLineEdit.Password)
        self.source_token.textChanged.connect(self._update_accelerator_state)
        self.source_token.setPlaceholderText("公共仓库可留空；私有仓库填 Token，编辑时留空表示不变")
        self.source_token_label = self._source_form_row(form, "Token / 密码", self.source_token)
        self.source_clear_secret = QCheckBox("清除已保存的凭据")
        self.source_clear_secret.toggled.connect(self._update_accelerator_state)
        form.addRow("", self.source_clear_secret)
        self.source_accelerator = QLineEdit()
        self.source_accelerator.setPlaceholderText("仅公共原始文件；例如 https://你的加速域名/ ，支持 {url}")
        self.source_accelerator_label = self._source_form_row(
            form, "下载加速前缀", self.source_accelerator)
        self.source_proxy = QLineEdit()
        self.source_proxy.setPlaceholderText("可选 HTTP(S) 代理，例如 http://127.0.0.1:7890；留空使用系统代理环境")
        self.source_proxy_label = self._source_form_row(form, "网络代理", self.source_proxy)
        self.source_api_base = QLineEdit()
        self.source_api_base.setPlaceholderText("可选：企业 GitHub/Gitee API 根地址；普通用户留空")
        self.source_api_base_label = self._source_form_row(form, "API 根地址", self.source_api_base)
        self.source_raw_base = QLineEdit()
        self.source_raw_base.setPlaceholderText("可选：原始文件镜像根地址；支持 {owner} {repo} {branch} {path}")
        self.source_raw_base_label = self._source_form_row(form, "Raw 镜像", self.source_raw_base)
        self.source_max_files = QSpinBox()
        self.source_max_files.setRange(1, 12)
        self.source_max_files.setValue(connected_sources.MAX_FILES)
        self.source_max_files.setSuffix(" 个")
        form.addRow("每次最多读取", self.source_max_files)
        self.source_sync_local = QLineEdit()
        self.source_sync_local.setPlaceholderText("独立工作目录（可新建）、WebDAV 本机同步目录，或 Git 工作仓库路径")
        self.source_sync_browse = QPushButton("选择目录…")
        self.source_sync_browse.clicked.connect(self._browse_sync_local)
        sync_local_row = QWidget()
        sync_local_layout = QHBoxLayout(sync_local_row)
        sync_local_layout.setContentsMargins(0, 0, 0, 0)
        sync_local_layout.addWidget(self.source_sync_local, 1)
        sync_local_layout.addWidget(self.source_sync_browse)
        self.source_sync_local_label = QLabel("双向同步目录")
        form.addRow(self.source_sync_local_label, sync_local_row)
        self.source_commit_message = QLineEdit()
        self.source_commit_message.setPlaceholderText("可选：Git 提交说明；留空使用时间戳")
        self.source_commit_label = self._source_form_row(form, "Git 提交说明", self.source_commit_message)
        self.source_status = QLabel("选择已有连接，或点“新建连接”。")
        self.source_status.setObjectName("Muted")
        self.source_status.setWordWrap(True)
        form.addRow("状态", self.source_status)
        privacy = QLabel(
            "文件双向合并不传播删除；双方修改会保留冲突副本，需手动选择。单次最多 500 个文件/每个 20 MiB，"
            "自动跳过 .git、依赖、缓存、.env、密钥、群聊/总线/连接配置。Git 删除会正常提交，且不 force、不 reset；"
            "合并冲突会中止且不推送。凭据保存在本机 XiaoMoXingData/连接来源.json，勿外传。")
        privacy.setObjectName("Muted")
        privacy.setWordWrap(True)
        form.addRow("隐私", privacy)
        form_host.setLayout(form)
        scroll.setWidget(form_host)
        body.addWidget(scroll, 1)
        outer.addLayout(body, 1)
        bottom = QHBoxLayout()
        self.source_test_btn = QPushButton("测试连接并读取样例")
        self.source_test_btn.clicked.connect(self._test_source_profile)
        bottom.addWidget(self.source_test_btn)
        save_btn = QPushButton("保存配置")
        save_btn.setObjectName("Primary")
        save_btn.clicked.connect(self._save_source_editor)
        bottom.addWidget(save_btn)
        sync_btn = QPushButton("读取资料")
        sync_btn.clicked.connect(self._sync_source_from_dialog)
        bottom.addWidget(sync_btn)
        self.source_bidir_btn = QPushButton("双向同步…")
        self.source_bidir_btn.setObjectName("Primary")
        self.source_bidir_btn.clicked.connect(self._preview_source_sync)
        bottom.addWidget(self.source_bidir_btn)
        bottom.addStretch(1)
        done = QPushButton("完成")
        done.clicked.connect(dialog.accept)
        bottom.addWidget(done)
        outer.addLayout(bottom)
        self._source_kind_changed()

    def _selected_source_id(self):
        item = self.source_list.currentItem() if hasattr(self, "source_list") else None
        return item.data(Qt.UserRole) if item else ""

    def _refresh_source_list(self, select_id=""):
        if not hasattr(self, "source_list"):
            return
        select_id = select_id or self._selected_source_id()
        self.source_list.blockSignals(True)
        self.source_list.clear()
        row = 0
        for index, profile in enumerate(self._connected_profiles):
            label = ("●" if profile.get("enabled") else "○") + "  " + profile["name"]
            item = QListWidgetItem(label + "\n" + connected_sources.KINDS[profile["kind"]]
                                   + " · " + (profile.get("url") or "未填写地址"))
            item.setData(Qt.UserRole, profile["id"])
            item.setToolTip(profile.get("last_status") or "尚未测试")
            self.source_list.addItem(item)
            if profile["id"] == select_id or (not select_id and index == 0):
                row = index
        self.source_list.setCurrentRow(row if self.source_list.count() else -1)
        self.source_list.blockSignals(False)
        self._source_selected(self.source_list.currentRow())

    def _source_selected(self, _row):
        if not hasattr(self, "source_name"):
            return
        profile = next((p for p in self._connected_profiles
                        if p["id"] == self._selected_source_id()), None)
        self._source_editor_profile = profile
        if not profile:
            return
        for key, widget in (
                ("name", self.source_name), ("url", self.source_url),
                ("branch", self.source_branch), ("path", self.source_path),
                ("username", self.source_username), ("accelerator", self.source_accelerator),
                ("proxy", self.source_proxy), ("api_base", self.source_api_base),
                ("raw_base", self.source_raw_base), ("sync_local", self.source_sync_local)):
            widget.setText(str(profile.get(key) or ""))
        self.source_kind.setCurrentIndex(self.source_kind.findData(profile["kind"]))
        self.source_enabled.setChecked(bool(profile.get("enabled")))
        self.source_max_files.setValue(int(profile.get("max_files") or 8))
        self.source_token.clear()
        self.source_clear_secret.setChecked(False)
        self.source_status.setText(
            (profile.get("last_status") or "尚未测试")
            + (f"\n最近同步：{profile.get('last_time')}" if profile.get("last_time") else ""))
        self._source_kind_changed()

    def _new_source_profile(self):
        profile = connected_sources.new_profile(self.source_kind.currentData() or "github")
        self._connected_profiles.append(profile)
        self._refresh_source_list(profile["id"])
        self.source_name.setFocus()
        self.source_name.selectAll()

    def _remove_source_profile(self):
        source_id = self._selected_source_id()
        if not source_id:
            return
        profile = next((p for p in self._connected_profiles if p["id"] == source_id), None)
        if QMessageBox.question(self, "删除连接", "只删除本机连接配置，不会删除远端文件。确定？") != QMessageBox.Yes:
            return
        self._connected_profiles = [p for p in self._connected_profiles if p["id"] != source_id]
        try:
            connected_sources.save_profiles(self._connected_profiles)
        except Exception as exc:
            self.show_error("删除失败", str(exc))
        self._refresh_source_list()

    def _browse_source_dir(self):
        directory = QFileDialog.getExistingDirectory(self, "选择云盘本地同步目录")
        if directory:
            self.source_url.setText(directory)

    def _browse_sync_local(self):
        current = self.source_sync_local.text().strip()
        directory = QFileDialog.getExistingDirectory(
            self, "选择独立工作目录 / WebDAV 同步目录 / Git 工作仓库", current)
        if directory:
            self.source_sync_local.setText(directory)

    def _source_kind_changed(self):
        if not hasattr(self, "source_url"):
            return
        kind = self.source_kind.currentData() or "github"
        local = kind == "local"
        webdav = kind == "webdav"
        repo = kind in ("github", "gitee")
        self.source_url_label.setText("网盘本机目录" if local else ("WebDAV 根 URL" if webdav else "仓库地址"))
        self.source_url.setPlaceholderText(
            "选择百度/阿里/OneDrive 等已经同步到本机的文件夹" if local else
            ("https://cloud.example.com/remote.php/dav/files/用户名/" if webdav else
             "https://github.com/组织/仓库 或 https://gitee.com/组织/仓库"))
        self.source_local_browse.setVisible(local)
        can_bidir = webdav or local or repo
        if local:
            sync_label = "独立工作目录"
            sync_placeholder = "选择与网盘目录独立的另一个文件夹；不能相同或互相嵌套"
        elif webdav:
            sync_label = "本机同步目录"
            sync_placeholder = "选择要与 WebDAV 合并的本机文件夹（可新建）"
        else:
            sync_label = "Git 工作仓库"
            sync_placeholder = "选择已有 Git 仓库，或用于克隆的空目录"
        self.source_sync_local_label.setText(sync_label)
        self.source_sync_local.setPlaceholderText(sync_placeholder)
        self.source_sync_local_label.setVisible(can_bidir)
        self.source_sync_local.setVisible(can_bidir)
        self.source_sync_browse.setVisible(can_bidir)
        self.source_commit_label.setVisible(repo)
        self.source_commit_message.setVisible(repo)
        self.source_bidir_btn.setVisible(can_bidir)
        self.source_bidir_btn.setText("Git 拉取 / 提交 / 推送…" if repo else "双向同步…")
        self.source_path_label.setText("远端 / 读取子目录" if not repo else "只读资料子目录")
        self.source_path.setPlaceholderText(
            "WebDAV 远端目录，例如 docs；留空为整个 WebDAV 根目录" if webdav else
            "可选：网盘目录内要同步/读取的子目录，一般留空" if local else
            "可选只读子目录，例如 docs/guides；不影响 Git 工作仓库范围")
        for visible, widgets in (
                (repo, [self.source_branch_label, self.source_branch,
                        self.source_api_base_label, self.source_api_base,
                        self.source_raw_base_label, self.source_raw_base]),
                (repo, [self.source_accelerator_label, self.source_accelerator]),
                (webdav, [self.source_username_label, self.source_username]),
                (not local, [self.source_token_label, self.source_token,
                             self.source_proxy_label, self.source_proxy]),
                (not local, [self.source_clear_secret]),
                (True, [self.source_path_label, self.source_path])):
            for widget in widgets:
                widget.setVisible(visible)
        self.source_token.setPlaceholderText(
            "WebDAV 密码/应用专用密码；编辑时留空不变" if webdav else
            "私有仓库 Token；公共仓库可留空，编辑时留空不变")
        self._update_accelerator_state()
        self._update_source_summary()

    def _update_accelerator_state(self):
        if not hasattr(self, "source_accelerator"):
            return
        saved_secret = bool(self._source_editor_profile
                            and self._source_editor_profile.get("token"))
        has_secret = ((saved_secret and not self.source_clear_secret.isChecked())
                      or bool(self.source_token.text().strip()))
        self.source_accelerator.setEnabled(not has_secret)
        self.source_accelerator.setToolTip(
            "私有仓库禁止第三方加速，Token 只走官方/企业 API"
            if has_secret else "仅加速公共仓库 raw 文件；API 与目录请求不经过此前缀")

    def _profile_from_editor(self):
        source_id = self._selected_source_id()
        old = next((p for p in self._connected_profiles if p["id"] == source_id), None)
        if old is None:
            old = connected_sources.new_profile(self.source_kind.currentData() or "github")
        data = dict(old)
        data.update({
            "name": self.source_name.text().strip() or connected_sources.KINDS[self.source_kind.currentData()],
            "kind": self.source_kind.currentData(),
            "url": self.source_url.text().strip(),
            "branch": self.source_branch.text().strip(),
            "path": self.source_path.text().strip(),
            "username": self.source_username.text().strip(),
            "accelerator": self.source_accelerator.text().strip(),
            "proxy": self.source_proxy.text().strip(),
            "api_base": self.source_api_base.text().strip(),
            "raw_base": self.source_raw_base.text().strip(),
            "sync_local": self.source_sync_local.text().strip(),
            "enabled": self.source_enabled.isChecked(),
            "max_files": self.source_max_files.value(),
        })
        entered_secret = self.source_token.text()
        if entered_secret:
            data["token"] = entered_secret.strip()
        elif self.source_clear_secret.isChecked():
            data["token"] = ""
        if data["kind"] == "local" and not Path(data["url"]).is_dir():
            raise ValueError("请选择存在的本机同步目录")
        if data["kind"] == "webdav" and not data["url"].startswith(("http://", "https://")):
            raise ValueError("WebDAV 地址需以 http:// 或 https:// 开头")
        if data["kind"] in ("github", "gitee"):
            connected_sources._repo_parts(data)
        if data.get("token") and data.get("accelerator") and data["kind"] != "webdav":
            raise ValueError("私有仓库不能使用第三方加速前缀；请清空加速，或改用公共仓库/本机同步目录")
        return connected_sources.normalize_profile(data)

    def _save_source_editor(self, quiet=False):
        try:
            profile = self._profile_from_editor()
        except Exception as exc:
            self.show_error("连接配置", str(exc))
            return None
        found = False
        for index, old in enumerate(self._connected_profiles):
            if old["id"] == profile["id"]:
                self._connected_profiles[index] = profile
                found = True
                break
        if not found:
            self._connected_profiles.append(profile)
        try:
            connected_sources.save_profiles(self._connected_profiles)
        except Exception as exc:
            self.show_error("保存失败", str(exc))
            return None
        self._refresh_source_list(profile["id"])
        self._update_source_summary()
        if not quiet:
            self.source_status.setText("配置已保存。凭据不会显示在界面或群聊历史中。")
        return profile

    def _test_source_profile(self):
        profile = self._save_source_editor(quiet=True)
        if not profile:
            return
        self.source_test_btn.setEnabled(False)
        self.source_status.setText("正在连接并读取少量文本；失败会显示 HTTP/网络原因…")
        generation = self._source_test_generation + 1
        self._source_test_generation = generation

        def work(_progress):
            return connected_sources.test_source(profile)

        def ok(message):
            if generation != self._source_test_generation:
                return
            self.source_test_btn.setEnabled(True)
            profile["last_status"] = message
            profile["last_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
            self.source_status.setText(message)
            self._persist_source_status()

        def err(message):
            if generation != self._source_test_generation:
                return
            self.source_test_btn.setEnabled(True)
            text = "连接失败：" + str(message)[:700]
            self.source_status.setText(text)
            profile["last_status"] = text
            profile["last_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
            self._persist_source_status()

        self.run_job(work, ok, err)

    def _persist_source_status(self):
        try:
            connected_sources.save_profiles(self._connected_profiles)
        except OSError:
            pass

    def _sync_source_from_dialog(self):
        profile = self._save_source_editor(quiet=True)
        if not profile:
            return
        self.source_status.setText("正在同步当前连接…")

        def work(_progress):
            return connected_sources.fetch_source(profile)

        def ok(result):
            self._apply_source_results({"materials": result["materials"], "events": [result]})
            self.source_status.setText(
                f"同步成功：{len(result['materials'])} 个文本文件，可用于下一轮任务。")
            self._append_group_message(
                "来源同步", f"{profile['name']}：{connected_sources.source_summary(result['materials'])}",
                "system")

        def err(message):
            self.source_status.setText("同步失败：" + str(message)[:700])

        self.run_job(work, ok, err)

    def _preview_source_sync(self):
        profile = self._save_source_editor(quiet=True)
        if not profile:
            return
        if not profile.get("sync_local"):
            self.show_error("双向同步", "请先选择本机同步目录或 Git 工作仓库路径。")
            return
        self.source_bidir_btn.setEnabled(False)
        self.source_status.setText("正在比较本机与远端；不会先写入…")
        generation = getattr(self, "_source_sync_generation", 0) + 1
        self._source_sync_generation = generation

        def work(_progress):
            if profile["kind"] in ("webdav", "local"):
                return source_sync.build_plan(profile)
            return source_sync.git_preview(profile)

        def ok(plan):
            if generation != self._source_sync_generation:
                return
            self.source_bidir_btn.setEnabled(True)
            self.source_status.setText("预览完成；请在确认窗口检查变更。")
            self._show_sync_preview(plan, profile)

        def err(message):
            if generation != self._source_sync_generation:
                return
            self.source_bidir_btn.setEnabled(True)
            self.source_status.setText("同步预览失败：" + str(message)[:700])

        self.run_job(work, ok, err)

    def _show_sync_preview(self, plan, profile):
        dialog = QDialog(self)
        dialog.setWindowTitle("确认同步变更")
        dialog.resize(860, 560)
        layout = QVBoxLayout(dialog)
        counts = plan.get("counts") or {}
        if plan.get("kind") == "git":
            title = "克隆仓库" if plan.get("clone") else "Git 拉取、提交并普通推送"
            summary = plan.get("message", "")
            rows = [("变更", path, "将逐个路径 add；敏感/排除文件不会提交")
                    for path in plan.get("changes", [])]
            if not plan.get("clone") and not rows:
                rows = [("检查", plan.get("branch") or "当前分支", "没有本机未提交变更；仍会 fetch/pull，推送已有提交")]
        else:
            is_local = plan.get("kind") == "local"
            if is_local:
                title = (f"复制到网盘 {counts.get('upload', 0)} · "
                         f"复制到本机 {counts.get('download', 0)} · 冲突 {counts.get('conflict', 0)}")
            else:
                title = (f"上传 {counts.get('upload', 0)} · "
                         f"下载 {counts.get('download', 0)} · 冲突 {counts.get('conflict', 0)}")
            if counts.get("resolved"):
                title += f" · 已手动合并 {counts['resolved']}"
            if counts.get("forget"):
                title += f" · 清理旧记录 {counts['forget']}"
            summary = (f"本机工作目录：{plan.get('local_root')}\n"
                       f"{'网盘目录' if is_local else '远端'}：{plan.get('remote_root')}\n"
                       "删除默认不传播；冲突不会覆盖原文件，会先保存双方副本。")
            rows = [(a.get("action", ""), a["path"], a.get("reason", ""))
                    for a in plan.get("actions", [])]
            if not rows:
                rows = [("完成", "没有需要同步的变更", "本机与远端内容一致")]
        layout.addLayout(_title(title, summary))
        table = QTableWidget(len(rows), 3)
        table.setHorizontalHeaderLabels(["操作", "文件", "说明"])
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Interactive)
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        table.setColumnWidth(1, 300)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        is_local_files = plan.get("kind") == "local"
        action_names = {"upload": "复制到网盘" if is_local_files else "上传到云端",
                        "download": "复制到工作目录" if is_local_files else "下载到本机",
                        "conflict": "冲突 · 保留双方", "resolved": "已手动合并 · 解除锁定",
                        "forget": "双方均已不存在 · 清旧记录",
                        "变更": "Git 变更", "检查": "检查", "完成": "无需变更"}
        for row, (action, path, reason) in enumerate(rows):
            table.setItem(row, 0, QTableWidgetItem(action_names.get(action, action)))
            table.setItem(row, 1, QTableWidgetItem(path))
            table.setItem(row, 2, QTableWidgetItem(reason))
        layout.addWidget(table, 1)
        note = QLabel("执行前后会校验文件哈希；若文件在预览后再次变化，该项会停止并要求重新预览。")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        cancel = QPushButton("取消")
        cancel.clicked.connect(dialog.reject)
        bottom.addWidget(cancel)
        confirm = QPushButton("确认执行")
        confirm.setObjectName("Primary")
        confirm.clicked.connect(dialog.accept)
        bottom.addWidget(confirm)
        layout.addLayout(bottom)
        if dialog.exec() != QDialog.Accepted:
            return
        self._execute_source_sync(plan, profile)

    def _execute_source_sync(self, plan, profile):
        self.source_bidir_btn.setEnabled(False)
        self.source_status.setText("正在执行同步；请勿关闭程序…")
        message = self.source_commit_message.text().strip()

        def work(_progress):
            if profile["kind"] in ("webdav", "local"):
                return source_sync.execute_plan(plan, profile)
            return source_sync.git_sync(profile, message=message, push=True)

        def ok(result):
            self.source_bidir_btn.setEnabled(True)
            profile["last_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
            if profile["kind"] in ("webdav", "local"):
                text = (f"同步完成：上传 {result['uploaded']}，下载 {result['downloaded']}，"
                        f"手动合并解锁 {result.get('resolved', 0)}，"
                        f"冲突 {result['conflicts']}，失败 {len(result['failed'])}")
                if result["failed"]:
                    text += "\n" + "\n".join(
                        f"{x['path']}: {x['error']}" for x in result["failed"][:4])
                self.source_status.setText(text)
                if result["conflicts"]:
                    self._show_sync_conflicts(plan, profile, result)
            else:
                text = (f"Git 完成：提交 {result['committed']}，拉取合并 {result['pulled']}，"
                        f"推送 {result['pushed']}；排除 {len(result.get('excluded', []))} 个敏感/依赖文件")
                self.source_status.setText(text)
                QMessageBox.information(self, "Git 同步", text + "\n\n没有使用 force；如远端有冲突，合并已中止且未推送。")
            profile["last_status"] = text[:1000]
            self._persist_source_status()

        def err(message_text):
            self.source_bidir_btn.setEnabled(True)
            self.source_status.setText("同步未完成：" + str(message_text)[:900])
            QMessageBox.warning(self, "同步未完成", str(message_text)[:1600])

        self.run_job(work, ok, err)

    def _show_sync_conflicts(self, plan, profile, result=None):
        done_conflicts = {x["path"] for x in (result or {}).get("done", [])
                          if x.get("action") == "conflict"} if result else None
        conflicts = [a for a in plan.get("actions", []) if a.get("action") == "conflict"
                     and (done_conflicts is None or a["path"] in done_conflicts)]
        if not conflicts:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("解决同步冲突")
        dialog.resize(760, 480)
        layout = QVBoxLayout(dialog)
        remote_label = "网盘目录" if profile.get("kind") == "local" else "云端"
        layout.addLayout(_title(
            "双方修改需要你决定",
            f"原文件未覆盖；本机保存了{remote_label}副本，{remote_label}保存了本机副本。选择保留一方后才会解除冲突锁定。"))
        rows = QListWidget()
        for action in conflicts:
            item = QListWidgetItem(action["path"] + "\n" + action.get("reason", ""))
            item.setData(Qt.UserRole, action)
            rows.addItem(item)
        layout.addWidget(rows, 1)
        status = QLabel("选择文件后点击保留一方；也可先手动合并冲突副本，再选择结果。")
        status.setObjectName("Muted")
        status.setWordWrap(True)
        layout.addWidget(status)
        bottom = QHBoxLayout()
        local_btn = QPushButton("保留本机并更新网盘" if profile.get("kind") == "local"
                                else "保留本机并更新云端")
        remote_btn = QPushButton("保留网盘版本到本机" if profile.get("kind") == "local"
                                 else "保留云端并更新本机")
        close_btn = QPushButton("稍后处理")
        bottom.addWidget(local_btn)
        bottom.addWidget(remote_btn)
        bottom.addStretch(1)
        bottom.addWidget(close_btn)
        layout.addLayout(bottom)

        def resolve(keep):
            item = rows.currentItem()
            if not item:
                status.setText("请先选择一个冲突文件。")
                return
            action = item.data(Qt.UserRole)
            if not action:
                status.setText("该项已解决；可继续处理其他冲突，或重新预览确认。")
                return
            local_btn.setEnabled(False)
            remote_btn.setEnabled(False)
            status.setText(f"正在处理 {action['path']}…")

            def work(_progress):
                return source_sync.resolve_conflict(profile, action["path"], keep, action)

            def done(_result):
                item.setText(action["path"] + "\n已解决：" + ("保留本机" if keep == "local" else "保留云端"))
                item.setData(Qt.UserRole, None)
                status.setText("已解决。其他冲突可继续选择；下次预览将重新比较。")
                local_btn.setEnabled(True)
                remote_btn.setEnabled(True)

            def failed(message):
                status.setText("解决失败：" + str(message)[:500])
                local_btn.setEnabled(True)
                remote_btn.setEnabled(True)

            self.run_job(work, done, failed)

        local_btn.clicked.connect(lambda: resolve("local"))
        remote_btn.clicked.connect(lambda: resolve("remote"))
        close_btn.clicked.connect(dialog.accept)
        if rows.count():
            rows.setCurrentRow(0)
        dialog.exec()

    def _update_source_summary(self):
        if not hasattr(self, "group_source_status"):
            return
        enabled = [p for p in self._connected_profiles if p.get("enabled")]
        if self._group_source_materials:
            text = connected_sources.source_summary(
                self._group_source_materials, self._group_source_events)
            self.group_source_status.setText(text + "；仅本轮使用")
        elif enabled:
            self.group_source_status.setText(
                f"{len(enabled)} 个已启用连接；任务开始前自动同步"
                if self.group_auto_sources.isChecked() else
                f"{len(enabled)} 个连接；自动同步已关闭，可点“立即同步”")
        else:
            self.group_source_status.setText("未配置仓库 / 云盘；点“管理连接”添加")
        if hasattr(self, "group_sources_btn"):
            self.group_sources_btn.setText(
                f"仓库 / 云盘 · {len(enabled)}" if enabled else "仓库 / 云盘")

    def _apply_source_results(self, result):
        self._group_source_materials = result.get("materials") or []
        self._group_source_events = result.get("events") or []
        self._group_source_prompt = connected_sources.format_source_prompt(
            self._group_source_materials)
        self._update_source_summary()

    def sync_connected_sources_now(self):
        if self._group_running or getattr(self, "_group_starting", False):
            self.group_status.setText("本轮任务正在运行；新的来源同步将在下一轮开始前执行。")
            return
        profiles = [p for p in self._load_connected_profiles() if p.get("enabled")]
        if not profiles:
            self.open_connected_sources()
            return
        self.group_source_status.setText("正在同步仓库 / 云盘…")
        self.run_job(lambda _p: connected_sources.fetch_sources(profiles),
                     lambda result: self._manual_source_sync_ok(result),
                     lambda message: self.group_source_status.setText("同步失败：" + str(message)[:500]))

    def _manual_source_sync_ok(self, result):
        self._apply_source_results(result)
        self._append_group_message(
            "来源同步", connected_sources.source_summary(
                result.get("materials"), result.get("events")), "system")

    def _prepare_group_sources(self, continue_start):
        """自动任务启动前同步；无连接或关闭自动同步时直接继续。"""
        self._group_pending_start = continue_start
        profiles = ([p for p in self._load_connected_profiles() if p.get("enabled")]
                    if self.group_auto_sources.isChecked() else [])
        if not profiles:
            # 关闭自动同步时，保留用户刚刚“立即同步”的结果供本轮使用；
            # 只有确实没有任何启用来源（自动同步开启）才清空旧资料。
            if self.group_auto_sources.isChecked() or not self._group_source_materials:
                self._apply_source_results({"materials": [], "events": []})
            callback = self._group_pending_start
            self._group_pending_start = None
            if callback:
                callback()
            return
        self._group_starting = True
        self._source_sync_generation = getattr(self, "_source_sync_generation", 0) + 1
        generation = self._source_sync_generation
        self._source_sync_cancel = CancelToken()
        self.group_send.setEnabled(False)
        self.group_stop.setEnabled(True)
        self.group_status.setText(f"自动任务准备：正在只读同步 {len(profiles)} 个仓库 / 云盘…")

        def work(_progress):
            return connected_sources.fetch_sources(profiles, cancel=self._source_sync_cancel)

        def ok(result):
            if generation != self._source_sync_generation or self._closing:
                return
            self._group_starting = False
            self.group_stop.setEnabled(False)
            self._apply_source_results(result)
            count = len(result.get("materials") or [])
            self._append_group_message(
                "来源同步", connected_sources.source_summary(
                    result.get("materials"), result.get("events"))
                + "；全文仅用于本轮，不写入群聊历史。", "system")
            callback = self._group_pending_start
            self._group_pending_start = None
            if callback:
                callback()

        def err(message):
            if generation != self._source_sync_generation:
                return
            self._group_starting = False
            self.group_stop.setEnabled(False)
            self._group_pending_start = None
            self.group_send.setEnabled(True)
            if self._group_stop_requested:
                self.group_status.setText("已取消来源同步，任务未启动。")
            else:
                self.group_status.setText("来源同步失败，自动任务未启动：" + str(message)[:400])
                self._group_notice("未启动：请修复连接或关闭“自动任务前同步”。" + str(message)[:500])

        self.run_job(work, ok, err)

    def open_group_settings(self):
        self._hide_drag_overlay()
        self.group_settings_dialog.exec()

    def open_group_members(self):
        self._hide_drag_overlay()
        self.refresh_group_members()
        self.group_members_dialog.exec()

    def choose_group_files(self, directory=False):
        self.choose_attachments(self.add_group_attachments, directory)

    def add_group_attachments(self, paths):
        if self._group_running:
            self.group_status.setText("本轮讨论进行中；附件将用于下一条消息，请先停止或等待完成后再添加。")
            return
        notice = self._attachment_result(paths, self._group_attachments)
        self._refresh_attachment_label(self.group_attachment_label,
                                       self._group_attachments, notice)
        self.group_attachment_remove.setVisible(bool(self._group_attachments))

    def clear_group_attachments(self):
        self._group_attachments = []
        self.group_attachment_label.setVisible(False)
        self.group_attachment_label.setText("")
        if hasattr(self, "group_attachment_remove"):
            self.group_attachment_remove.setVisible(False)

    # ---------- 外部底座 LoRA 梯度微调（PyTorch / Transformers / PEFT） ----------
    def _build_model_training(self):
        import local_training
        self.training_process = None
        self.training_log_handle = None
        self.training_current_run = ""
        self.training_active_run = ""
        self.training_poll_timer = QTimer(self)
        self.training_poll_timer.setInterval(1500)
        self.training_poll_timer.timeout.connect(self._poll_training)

        page = QWidget()
        page.setObjectName("PageRoot")
        page_outer = QVBoxLayout(page)
        page_outer.setContentsMargins(0, 0, 0, 0)
        page_outer.setSpacing(0)
        self.training_scroll = scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("PageRoot")
        root = QVBoxLayout(content)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)
        title_layout = _title(
            "模型训练", "外部底座 LoRA 梯度微调（PyTorch / Transformers / PEFT）。与“细胞生态仿真”的本模型训练是两条独立路径，互不写回。")
        root.addLayout(title_layout)
        eva_entry = QHBoxLayout()
        eva_entry_text = QLabel(
            "EVA 正规手册 v2.6 / 总计划 v1.6：附录 D 炉前检查单、附录 H 病历检索与源码依赖体检已接入。"
            "这是阅读和人工检查工作台，不等于三演主控、连续主炉或云端开炉已接入。")
        eva_entry_text.setObjectName("Muted")
        eva_entry_text.setWordWrap(True)
        eva_entry.addWidget(eva_entry_text, 1)
        eva_btn = QPushButton("打开 EVA 手册 / 炉前检查")
        eva_btn.setObjectName("Primary")
        eva_btn.clicked.connect(lambda: self.switch_page(12))
        eva_entry.addWidget(eva_btn)
        root.addLayout(eva_entry)
        parallel_row = QHBoxLayout()
        self.train_parallel_hint = QLabel(
            "后台并行：LoRA 训练由独立 Python 进程执行；训练期间可进入实战台、群聊和右侧 AI 工作栏。"
            "当前一次只启动一个训练/加载进程，不会在本次训练结束后自动排队下一组。")
        self.train_parallel_hint.setObjectName("Muted")
        self.train_parallel_hint.setWordWrap(True)
        parallel_row.addWidget(self.train_parallel_hint, 1)
        train_field_btn = QPushButton("去实战台 / 同题验收")
        train_field_btn.setObjectName("Primary")
        train_field_btn.clicked.connect(lambda: self.switch_page(13))
        parallel_row.addWidget(train_field_btn)
        root.addLayout(parallel_row)
        steps = QHBoxLayout()
        for text in ("1 导入问答数据", "2 选择底座与训练环境", "3 训练并保存 adapter", "4 加载测试"):
            label = QLabel(text)
            label.setObjectName("Muted")
            steps.addWidget(label)
            if not text.startswith("4"):
                arrow = QLabel("→")
                arrow.setObjectName("Muted")
                steps.addWidget(arrow)
        steps.addStretch(1)
        root.addLayout(steps)

        top = QHBoxLayout()
        data_box = QFrame()
        data_box.setObjectName("Card")
        data_layout = QVBoxLayout(data_box)
        data_title = QLabel("训练数据")
        data_title.setObjectName("SectionTitle")
        data_layout.addWidget(data_title)
        data_row = QHBoxLayout()
        self.train_dataset_combo = QComboBox()
        self.train_dataset_combo.setMinimumWidth(310)
        self.train_dataset_combo.currentIndexChanged.connect(self._update_dataset_info)
        data_row.addWidget(self.train_dataset_combo, 1)
        import_btn = QPushButton("导入 JSONL / CSV / TXT…")
        import_btn.setObjectName("Primary")
        import_btn.clicked.connect(self.import_training_dataset)
        data_row.addWidget(import_btn)
        data_layout.addLayout(data_row)
        self.train_dataset_info = QLabel("每行：instruction / input / output，或 messages。")
        self.train_dataset_info.setObjectName("Muted")
        self.train_dataset_info.setWordWrap(True)
        data_layout.addWidget(self.train_dataset_info)
        teacher_row = QHBoxLayout()
        self.train_teacher_combo = QComboBox()
        self.train_teacher_combo.setMinimumWidth(180)
        teacher_row.addWidget(self.train_teacher_combo)
        self.train_teacher_topic = QLineEdit()
        self.train_teacher_topic.setPlaceholderText("可选：让 API 教师围绕主题生成样本，例如“超负荷指令排错”")
        teacher_row.addWidget(self.train_teacher_topic, 1)
        teacher_btn = QPushButton("生成候选样本")
        teacher_btn.clicked.connect(self.generate_training_samples)
        teacher_row.addWidget(teacher_btn)
        data_layout.addLayout(teacher_row)
        teacher_note = QLabel("API 只生成 JSON 候选并自动校验、去重、导入；不会自动训练，也不会发送 API Key。")
        teacher_note.setObjectName("Muted")
        teacher_note.setWordWrap(True)
        data_layout.addWidget(teacher_note)
        data_box.setMinimumWidth(340)
        top.addWidget(data_box, 3)

        env_box = QFrame()
        env_box.setObjectName("Card")
        env_layout = QVBoxLayout(env_box)
        env_title = QLabel("本地训练环境")
        env_title.setObjectName("SectionTitle")
        env_layout.addWidget(env_title)
        python_row = QHBoxLayout()
        self.train_python_edit = QLineEdit(
            self.settings.value("training/python", "", str))
        self.train_python_edit.setPlaceholderText("选择含 torch / transformers / peft 的 python.exe")
        python_row.addWidget(self.train_python_edit, 1)
        python_btn = QPushButton("浏览…")
        python_btn.clicked.connect(self.choose_training_python)
        python_row.addWidget(python_btn)
        check_btn = QPushButton("检测")
        check_btn.clicked.connect(self.check_training_environment)
        python_row.addWidget(check_btn)
        env_layout.addLayout(python_row)
        endpoint_row = QHBoxLayout()
        endpoint_row.addWidget(QLabel("模型下载镜像"))
        self.train_hf_endpoint = QLineEdit(self.settings.value("training/hf_endpoint", "", str))
        self.train_hf_endpoint.setPlaceholderText("留空用官方源；网络受限时可填 https://hf-mirror.com")
        endpoint_row.addWidget(self.train_hf_endpoint, 1)
        env_layout.addLayout(endpoint_row)
        self.train_env_label = QLabel("尚未检测。聊天精简运行时通常不含训练依赖。")
        self.train_env_label.setObjectName("Muted")
        self.train_env_label.setWordWrap(True)
        env_layout.addWidget(self.train_env_label)
        open_data_btn = QPushButton("打开训练数据 / 输出目录")
        open_data_btn.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(local_training.training_dir()))))
        env_layout.addWidget(open_data_btn)
        env_box.setMinimumWidth(280)
        top.addWidget(env_box, 2)
        top_row = QWidget()
        top_row.setLayout(top)
        top_row.setMinimumWidth(660)
        root.addWidget(top_row)

        model_box = QFrame()
        model_box.setObjectName("Card")
        model_form = QGridLayout(model_box)
        model_box.setMinimumWidth(660)
        self.train_model_edit = QLineEdit(self.settings.value(
            "training/base_model", "", str))
        self.train_model_edit.setPlaceholderText("本地 Hugging Face 模型目录，或模型 ID；GGUF 不能直接用于此训练")
        browse_model = QPushButton("选择底座目录…")
        browse_model.clicked.connect(self.choose_base_model)
        model_form.addWidget(QLabel("底座模型"), 0, 0)
        model_form.addWidget(self.train_model_edit, 0, 1, 1, 3)
        model_form.addWidget(browse_model, 0, 4)
        self.train_epochs = QSpinBox()
        self.train_epochs.setRange(1, 100)
        self.train_epochs.setValue(1)
        self.train_epochs.setSuffix(" 轮")
        self.train_batch = QSpinBox()
        self.train_batch.setRange(1, 64)
        self.train_batch.setValue(1)
        self.train_batch.setSuffix(" 条/批")
        self.train_grad_accum = QSpinBox()
        self.train_grad_accum.setRange(1, 256)
        self.train_grad_accum.setValue(8)
        self.train_grad_accum.setSuffix(" 步")
        self.train_max_length = QSpinBox()
        self.train_max_length.setRange(64, 8192)
        self.train_max_length.setValue(512)
        self.train_max_length.setSuffix(" tokens")
        self.train_lora_r = QSpinBox()
        self.train_lora_r.setRange(1, 256)
        self.train_lora_r.setValue(8)
        self.train_lora_r.setSuffix(" r")
        self.train_lr = QLineEdit("0.0002")
        self.train_lr.setMaximumWidth(110)
        self.train_4bit = QCheckBox("4bit QLoRA（仅 NVIDIA CUDA + bitsandbytes）")
        self.train_4bit.setChecked(False)
        fields = [("训练轮数", self.train_epochs), ("批大小", self.train_batch),
                  ("梯度累积", self.train_grad_accum), ("最大长度", self.train_max_length),
                  ("LoRA rank", self.train_lora_r), ("学习率", self.train_lr)]
        for i, (label, widget) in enumerate(fields):
            row, col = 1 + i // 3, (i % 3) * 2
            model_form.addWidget(QLabel(label), row, col)
            model_form.addWidget(widget, row, col + 1)
        model_form.addWidget(self.train_4bit, 3, 0, 1, 3)
        for column, stretch in enumerate((0, 2, 0, 2, 0, 1)):
            model_form.setColumnStretch(column, stretch)
        root.addWidget(model_box)

        action_row = QHBoxLayout()
        self.train_start_btn = QPushButton("开始 LoRA 微调")
        self.train_start_btn.setObjectName("Primary")
        self.train_start_btn.clicked.connect(self.start_model_training)
        action_row.addWidget(self.train_start_btn)
        self.train_stop_btn = QPushButton(" step 后停止并保存")
        self.train_stop_btn.setEnabled(False)
        self.train_stop_btn.clicked.connect(self.stop_model_training)
        action_row.addWidget(self.train_stop_btn)
        self.train_test_btn = QPushButton("加载 adapter 并测试")
        self.train_test_btn.setEnabled(False)
        self.train_test_btn.clicked.connect(self.test_trained_adapter)
        action_row.addWidget(self.train_test_btn)
        self.train_open_adapter = QPushButton("打开 adapter 目录")
        self.train_open_adapter.clicked.connect(self.open_training_adapter)
        action_row.addWidget(self.train_open_adapter)
        action_row.addStretch(1)
        root.addLayout(action_row)
        self.model_train_progress = QProgressBar()
        self.model_train_progress.setRange(0, 100)
        self.model_train_progress.setValue(0)
        root.addWidget(self.model_train_progress)
        self.model_train_status = QLabel("准备数据后开始。首次加载模型可能需要下载，CPU 训练可能很慢。")
        self.model_train_status.setWordWrap(True)
        root.addWidget(self.model_train_status)
        self.model_train_log = QPlainTextEdit()
        self.model_train_log.setReadOnly(True)
        self.model_train_log.setMaximumBlockCount(500)
        self.model_train_log.setPlaceholderText("训练日志、loss 和错误会显示在这里")
        self.model_train_log.setMinimumHeight(130)
        self.model_train_log.setMaximumHeight(240)
        root.addWidget(self.model_train_log)
        self.train_runs = QListWidget()
        self.train_runs.setMaximumHeight(110)
        self.train_runs.currentItemChanged.connect(self._training_run_selected)
        root.addWidget(self.train_runs)
        root.addStretch(1)
        scroll.setWidget(content)
        page_outer.addWidget(scroll)
        self.stack.addWidget(page)
        self.refresh_training()

    def choose_training_python(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择训练 Python（python.exe / python）", "",
            "Python (python.exe python python3);;所有文件 (*)")
        if path:
            self.train_python_edit.setText(path)
            self.check_training_environment()

    def choose_base_model(self):
        path = QFileDialog.getExistingDirectory(self, "选择 Hugging Face 格式底座模型目录")
        if path:
            self.train_model_edit.setText(path)

    def _training_options(self):
        return {
            "python": self.train_python_edit.text().strip(),
            "base_model": self.train_model_edit.text().strip(),
            "output_name": "lora", "epochs": self.train_epochs.value(),
            "batch_size": self.train_batch.value(),
            "gradient_accumulation": self.train_grad_accum.value(),
            "max_length": self.train_max_length.value(),
            "lora_r": self.train_lora_r.value(),
            "learning_rate": float(self.train_lr.text().strip() or 0.0002),
            "use_4bit": self.train_4bit.isChecked(),
            "hf_endpoint": self.train_hf_endpoint.text().strip(),
        }

    def check_training_environment(self):
        python_path = self.train_python_edit.text().strip()
        self.settings.setValue("training/python", python_path)
        self.train_env_label.setText("正在目标 Python 中检测依赖…")

        def work(_p):
            import local_training
            return local_training.environment(python_path)

        def ok(data):
            versions = " · ".join(f"{k} {v}" for k, v in data.get("packages", {}).items()
                                  if v and not str(v).startswith("IMPORT_ERROR"))
            if data.get("ok"):
                self.train_env_label.setText("可用：" + versions)
                self.train_env_label.setStyleSheet(f"color:{OK};")
            else:
                self.train_env_label.setText(
                    (data.get("error") or "不可用") + "\n" + data.get("install_hint", ""))
                self.train_env_label.setStyleSheet(f"color:{ERR};")

        self.run_job(work, ok, lambda msg: self.train_env_label.setText(msg))

    def refresh_training(self, select_path=""):
        if not hasattr(self, "train_dataset_combo"):
            return
        import local_training
        current = select_path or self.train_dataset_combo.currentData()
        self.train_dataset_combo.blockSignals(True)
        self.train_dataset_combo.clear()
        for ds in local_training.list_datasets():
            label = f"{ds['name']} · {ds.get('total', 0)} 条（训练 {ds.get('train', 0)} / 验证 {ds.get('valid', 0)}）"
            self.train_dataset_combo.addItem(label, ds["path"])
        idx = self.train_dataset_combo.findData(current)
        self.train_dataset_combo.setCurrentIndex(max(0, idx))
        self.train_dataset_combo.blockSignals(False)
        members = self.group_store.members()
        previous_teacher = self.train_teacher_combo.currentData()
        self.train_teacher_combo.clear()
        for member in members:
            if member["kind"] == "external":
                self.train_teacher_combo.addItem(member["name"], member["id"])
        idx = self.train_teacher_combo.findData(previous_teacher)
        self.train_teacher_combo.setCurrentIndex(max(0, idx))
        self._update_dataset_info()
        selected_run = self.training_current_run
        self.train_runs.blockSignals(True)
        self.train_runs.clear()
        select_row = -1
        for row, run in enumerate(local_training.list_runs()[:20]):
            item = QListWidgetItem(
                f"{run['name']} · {run.get('state', '?')} · {run.get('message', '')[:100]}")
            item.setData(Qt.UserRole, run["path"])
            self.train_runs.addItem(item)
            if run["path"] == selected_run:
                select_row = row
        self.train_runs.setCurrentRow(select_row)
        self.train_runs.blockSignals(False)
        if select_row >= 0:
            self.train_test_btn.setEnabled(Path(selected_run, "adapter").is_dir())

    def _update_dataset_info(self):
        path = self.train_dataset_combo.currentData()
        if not path:
            self.train_dataset_info.setText("还没有导入数据。可选择文件，或让已配置的外部教师生成候选。")
            return
        import local_training
        for ds in local_training.list_datasets():
            if ds["path"] == path:
                self.train_dataset_info.setText(
                    f"有效 {ds.get('total')}；训练 {ds.get('train')}；验证 {ds.get('valid')}；"
                    f"去重 {ds.get('duplicates')}；无效 {ds.get('invalid')}。目录：{path}")
                return

    def import_training_dataset(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "导入训练样本", "",
            "训练数据 (*.jsonl *.ndjson *.json *.csv *.txt *.md *.docx);;所有文件 (*)")
        if not path:
            return
        self.model_train_status.setText("正在校验、去重并划分训练/验证集…")

        def work(_p):
            import local_training
            return local_training.import_dataset(path)

        def ok(data):
            self.model_train_status.setText(
                f"数据已导入：{data['total']} 条；去重 {data['duplicates']}，无效 {data['invalid']}。")
            self.refresh_training(select_path=data["path"])

        self.run_job(work, ok, lambda msg: self.show_error("导入训练数据失败", msg))

    def generate_training_samples(self):
        member_id = self.train_teacher_combo.currentData()
        member = self.group_store.get(member_id) if member_id else None
        topic = self.train_teacher_topic.text().strip()
        if not member:
            self.show_error("API 教师", "请先在群聊成员中添加并测试外部 API 成员。")
            return
        if not topic:
            self.show_error("API 教师", "请填写生成主题；它只用于生成候选训练样本。")
            return
        self.model_train_status.setText("教师模型正在生成 JSON 候选；不会开始训练…")

        def work(_p):
            import local_training
            rows = local_training.generate_api_samples(member, topic, count=20)
            return local_training.save_generated_samples(rows, member["name"] + "_教师")

        def ok(data):
            self.model_train_status.setText(f"教师候选已导入并校验：{data['total']} 条。请抽查后再训练。")
            self.refresh_training(select_path=data["path"])

        self.run_job(work, ok, lambda msg: self.show_error("生成样本失败", msg))

    def start_model_training(self):
        if self.training_process and self.training_process.poll() is None:
            return
        dataset = self.train_dataset_combo.currentData()
        if not dataset:
            self.show_error("开始训练", "请先导入并选择训练数据集。")
            return
        try:
            import local_training
            options = self._training_options()
            if not options["base_model"]:
                raise ValueError("请选择本地底座模型目录或填写模型 ID")
            if options["use_4bit"]:
                if os.name != "nt" and not Path("/dev/nvidia0").exists():
                    raise ValueError("未检测到 NVIDIA 设备；纯 CPU 请关闭 4bit QLoRA")
            self.settings.setValue("training/base_model", options["base_model"])
            self.settings.setValue("training/python", options["python"])
            self.settings.setValue("training/hf_endpoint", options["hf_endpoint"])
            run = local_training.create_run(dataset, options)
            self.training_current_run = str(run)
            self.training_active_run = str(run)
            self.training_process, self.training_log_handle = local_training.launch(
                run, options["python"])
        except Exception as exc:
            self.show_error("无法启动训练", str(exc))
            return
        self.model_train_log.clear()
        self.model_train_progress.setValue(0)
        self.train_start_btn.setEnabled(False)
        self.train_stop_btn.setEnabled(True)
        self.train_test_btn.setEnabled(False)
        self.training_poll_timer.start()
        self.model_train_status.setText("训练已转入后台独立进程；可切换到实战台、群聊或右侧 AI 工作栏继续工作。")
        self.status_job_text.setText("LoRA 后台训练中")
        self._set_panel_visible("output", True)
        work_trace.emit("training", "start", "LoRA 后台进程", str(run),
                        {"run_path": str(run), "options": options, "pid": self.training_process.pid})
        self.train_parallel_hint.setText(
            "训练进程在后台运行，本页日志每 1.5 秒读取一次；现在即可去实战台使用 API 成员、"
            "本机对话或查看已完成 adapter。正在写入的新 adapter 要等状态为 trained/stopped 后才会列出。")
        self.refresh_training()

    def stop_model_training(self):
        process_running = bool(self.training_process and self.training_process.poll() is None)
        run_path = (self.training_active_run if process_running
                    else self.training_current_run)
        if not run_path:
            return
        import local_training
        local_training.stop(run_path)
        self.model_train_status.setText("已请求停止；将在当前 step 结束后保存 adapter。")
        self.train_stop_btn.setEnabled(False)

    def _poll_training(self):
        if not self.training_current_run and not self.training_active_run:
            self.training_poll_timer.stop()
            return
        import local_training
        run_path = self.training_current_run or self.training_active_run
        status = local_training.read_status(run_path)
        state = status.get("state")
        active_path = self.training_active_run
        active_same_run = run_path == active_path
        process_running = bool(self.training_process and self.training_process.poll() is None)
        terminal_states = ("trained", "stopped", "failed", "load_ok", "load_failed")

        # 查看历史运行时不覆盖它的日志，但活动训练仍在后台轮询，停止按钮
        # 始终作用于真正由本窗口持有的进程。
        if active_same_run or not process_running:
            self.model_train_progress.setValue(int(status.get("progress") or 0))
            self.model_train_status.setText(
                str(status.get("message") or status.get("state") or "等待训练状态"))
            tail = str(status.get("log_tail") or "")
            if tail and self.model_train_log.toPlainText()[-6000:] != tail[-6000:]:
                self.model_train_log.setPlainText(tail)
                self.model_train_log.verticalScrollBar().setValue(
                    self.model_train_log.verticalScrollBar().maximum())

        active_state = state
        active_status = status
        if active_path and active_path != run_path:
            active_status = local_training.read_status(active_path)
            active_state = active_status.get("state")
        self.train_start_btn.setEnabled(not process_running)
        self.train_stop_btn.setEnabled(
            process_running and active_state not in ("stopping",))
        active_ended = bool(active_path and not process_running)
        if active_ended:
            ended_path = active_path
            self.training_active_run = ""
            self.status_job_text.setText("训练进程已结束")
            work_trace.emit("training", "exit", "LoRA 后台进程",
                            f"退出码 {self.training_process.returncode} · {active_state or '状态未知'}",
                            {"run_path": ended_path, "exit_code": self.training_process.returncode,
                             "state": active_state, "message": active_status.get("message"),
                             "test_answer": active_status.get("test_answer")},
                            ok=self.training_process.returncode == 0 and active_state != "failed")
            if hasattr(self, "field_target_list"):
                self._refresh_field_targets()
            if self.training_log_handle:
                self.training_log_handle.close()
                self.training_log_handle = None

        if not process_running:
            self.train_test_btn.setEnabled(Path(run_path, "adapter").is_dir())
            if active_ended and active_same_run and state not in terminal_states:
                self.model_train_status.setText(
                    f"训练进程已退出（退出码 {self.training_process.returncode}），"
                    f"最后状态为 {state or '未知'}；请查看日志和 adapter 是否已保存。")
                self.refresh_training()
                self.training_poll_timer.stop()
                return
            if not active_same_run and state not in terminal_states:
                self.model_train_status.setText(str(status.get("message") or state)
                    + "（这是历史运行，当前窗口未持有它的训练进程；不会自动继续。）")
                self.training_poll_timer.stop()
                return
            if state in terminal_states:
                self.refresh_training()
                if state == "load_ok":
                    answer = str(status.get("test_answer") or "").strip()
                    if answer:
                        self.model_train_status.setText("加载测试成功：" + answer[:700])
                self.training_poll_timer.stop()
                return
        # 进程仍在运行时保持定时器，即使用户正在查看另一条历史记录。
        self.training_poll_timer.start()

    def _training_run_selected(self, current, _previous):
        if not current:
            return
        path = current.data(Qt.UserRole)
        if path:
            self.training_current_run = path
            self.train_test_btn.setEnabled(Path(path, "adapter").is_dir())
            self._poll_training()

    def test_trained_adapter(self):
        if not self.training_current_run:
            return
        if self.training_process and self.training_process.poll() is None:
            self.model_train_status.setText("另一个训练或加载测试进程仍在运行，请先等待或停止。")
            return
        try:
            import local_training
            self.settings.setValue("training/python", self.train_python_edit.text().strip())
            self.settings.setValue("training/hf_endpoint", self.train_hf_endpoint.text().strip())
            self.training_current_run = str(Path(self.training_current_run))
            self.training_active_run = self.training_current_run
            self.training_process, self.training_log_handle = local_training.launch(
                self.training_current_run, self.train_python_edit.text().strip(), load_test=True)
        except Exception as exc:
            self.show_error("加载测试失败", str(exc))
            return
        self.train_start_btn.setEnabled(False)
        self.model_train_status.setText("正在重新加载底座和 adapter 并生成测试回答…")
        self.training_poll_timer.start()

    def open_training_adapter(self):
        if not self.training_current_run:
            return
        path = Path(self.training_current_run) / "adapter"
        if not path.is_dir():
            path = Path(self.training_current_run)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def quote_to_group(self, text):
        current = self.group_input.toPlainText().strip()
        addition = str(text or "").strip()
        if not addition:
            return
        self.group_input.setPlainText((current + "\n\n" + addition) if current else addition)
        cursor = self.group_input.textCursor()
        cursor.movePosition(QTextCursor.End)
        self.group_input.setTextCursor(cursor)
        self.group_status.setText("网页内容已加入群聊草稿；请检查/删减后再发送，不会自动外发。")

    def _group_mode_changed(self):
        mode = self.group_mode.currentData()
        free = mode == "free"
        host = mode == "host"
        self.group_rounds.setEnabled(free and not self._group_running)
        self.group_target.setEnabled(mode == "on_demand" and not self._group_running)
        self.group_host_box.setVisible(host)
        for widget in (self.group_host_label, self.group_host,
                       self.group_steps_label, self.group_max_steps,
                       self.group_review_enabled, self.group_review_label,
                       self.group_reviewer, self.group_review_hint):
            widget.setVisible(host)
        self.group_reviewer.setEnabled(
            host and self.group_review_enabled.isChecked() and not self._group_running)
        if host:
            self.group_status.setText(
                "主持人先决定下一位；总结后可做讨论回执复核。复核不是代码终检或 SSV1 快筛。")

    def refresh_group_members(self):
        if not hasattr(self, "group_members"):
            return
        members = self.group_store.members()
        self.group_members.blockSignals(True)
        self.group_members.clear()
        for member in members:
            endpoint = "本地总线检索" if member["kind"] == "local" else (
                f"{member.get('model', '')} · {member.get('base_url', '')}")
            item = QListWidgetItem(f"{member['name']}\n{endpoint}")
            item.setData(Qt.UserRole, member["id"])
            flags = (Qt.ItemIsEnabled | Qt.ItemIsSelectable |
                     Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if member["enabled"] else Qt.Unchecked)
            item.setFlags(flags)
            item.setToolTip("本地成员不可删除；外部成员的密钥不会显示在列表中。")
            self.group_members.addItem(item)
        self.group_members.blockSignals(False)

        previous_host = self.group_host.currentData() if hasattr(self, "group_host") else None
        if hasattr(self, "chat_model_box"):
            self._refresh_chat_models()
        self.group_host.blockSignals(True)
        self.group_host.clear()
        for member in members:
            if member["kind"] == "external" and member.get("enabled", True):
                self.group_host.addItem(member["name"], member["id"])
        host_idx = self.group_host.findData(previous_host)
        if host_idx < 0 and self.group_host.count():
            host_idx = 0
        self.group_host.setCurrentIndex(max(0, host_idx))
        self.group_host.blockSignals(False)

        previous_reviewer = self.group_reviewer.currentData() if hasattr(self, "group_reviewer") else None
        self.group_reviewer.blockSignals(True)
        self.group_reviewer.clear()
        self.group_reviewer.addItem("主持人自检（同源，非独立）", "__host__")
        preferred_idx = 0
        for member in members:
            if member["kind"] == "external" and member.get("enabled", True):
                self.group_reviewer.addItem(member["name"] + "（独立复核）", member["id"])
                if previous_reviewer == member["id"]:
                    preferred_idx = self.group_reviewer.count() - 1
        # 默认优先选择不同于主持人的外部成员；没有时才同源自检。
        if previous_reviewer is None and self.group_host.count() > 1:
            host_id = self.group_host.currentData()
            for i in range(1, self.group_reviewer.count()):
                if self.group_reviewer.itemData(i) != host_id:
                    preferred_idx = i
                    break
        self.group_reviewer.setCurrentIndex(preferred_idx)
        self.group_reviewer.blockSignals(False)

        previous = self.group_target.currentData()
        self.group_target.blockSignals(True)
        self.group_target.clear()
        self.group_target.addItem("群管家顺序分配（一次一位）", "")
        for member in members:
            if member.get("enabled", True):
                self.group_target.addItem(member["name"], member["id"])
        idx = self.group_target.findData(previous)
        self.group_target.setCurrentIndex(max(0, idx))
        self.group_target.blockSignals(False)
        enabled = [m for m in members if m.get("enabled", True)]
        self.group_badge.setText(f"群聊 · {len(enabled)} 位启用")
        self.group_header_count.setText(
            f"{len(enabled)} 位成员 · 密钥仅保存在本机 · 附件可直接拖入")
        self._group_session_id = str(self.group_store.data.get("session_id") or self._group_session_id)
        self._group_session_title = str(self.group_store.data.get("session_title") or "群聊会话")
        archive_hint = (f"\n长期归档：{self.archive_store.path}" if self.archive_store
                        else f"\n长期归档不可用：{self.archive_error}")
        self.group_config_label.setText(
            "本机配置：" + str(self.group_store.path) +
            "\n包含成员、API Key 和最近 500 条群聊；请勿直接分享此文件。" + archive_hint)
        if self.group_store.error:
            self.group_status.setText("旧配置读取失败：" + self.group_store.error +
                                      "。重新保存成员后会生成新配置。")
        self._group_history = list(self.group_store.data.get("messages", []))
        self._render_group_history()

    def _selected_group_member(self):
        item = self.group_members.currentItem()
        if not item:
            return None
        return self.group_store.get(item.data(Qt.UserRole))

    def add_group_member(self):
        dialog = GroupMemberDialog(parent=self)
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            self.group_store.upsert(dialog.payload())
            self.refresh_group_members()
            self.group_status.setText("外部模型成员已保存；发一条消息即可测试真实连接。")
        except Exception as exc:
            self.show_error("保存成员失败", str(exc))

    def edit_group_member(self):
        member = self._selected_group_member()
        if not member:
            self.show_error("编辑成员", "请先在右侧选择一位成员")
            return
        if member["kind"] == "local":
            QMessageBox.information(self, "本地成员", "本地小模型使用现有总线 /对话，无需 API 配置。")
            return
        dialog = GroupMemberDialog(member, self)
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            self.group_store.upsert(dialog.payload())
            self.refresh_group_members()
            self.group_status.setText("成员配置已更新。")
        except Exception as exc:
            self.show_error("保存成员失败", str(exc))

    def remove_group_member(self):
        member = self._selected_group_member()
        if not member:
            return
        if member["kind"] == "local":
            QMessageBox.information(self, "移除成员", "本地小模型成员不能移除。")
            return
        if QMessageBox.question(self, "移除成员", f"确定移除“{member['name']}”？群聊历史会保留。") != QMessageBox.Yes:
            return
        try:
            self.group_store.remove(member["id"])
            self.refresh_group_members()
        except Exception as exc:
            self.show_error("移除成员失败", str(exc))

    def group_member_toggled(self, item):
        member_id = item.data(Qt.UserRole)
        member = self.group_store.get(member_id)
        if not member:
            return
        try:
            self.group_store.set_enabled(member_id, item.checkState() == Qt.Checked)
            self.refresh_group_members()
        except Exception as exc:
            self.show_error("保存启停状态失败", str(exc))
            self.refresh_group_members()

    def clear_group_history(self):
        if self._group_running:
            return
        if QMessageBox.question(
                self, "开始新的群聊会话",
                "将清空当前群聊视图并开始新会话。\n\n"
                "已归档的消息不会删除；当前会话也会暂存在本机配置中。"
                "模型知识库、运行档案和归档库均不受影响。确定继续？") != QMessageBox.Yes:
            return
        try:
            self.group_store.new_session()
            self._group_session_id = self.group_store.data["session_id"]
            self._group_session_title = self.group_store.data["session_title"]
            self._group_history = []
            self.group_view.clear()
            self.group_status.setText("已开始新群聊会话；历史归档可在“记忆归档”中搜索和恢复。")
        except Exception as exc:
            self.show_error("清空失败", str(exc))

    @staticmethod
    def _linkify_group_text(body):
        # 先整体转义，再把完整公网 URL 转为 Qt 链接；不解析消息中的 HTML。
        import re
        # 此时正文已转义：只允许 &amp;（原 URL 查询参数中的 &），
        # 遇到 &lt; / &gt; / &quot; 等实体必须结束，不能把后续 HTML 吞进链接。
        pattern = re.compile(
            r"(https?://(?:[^\s<>&，。！？；：、）】》」』]|&amp;)+)")

        def link(match):
            url = match.group(1)
            trailing = ""
            while url and url[-1] in ".,;:!?，。！？；：、":
                trailing = url[-1] + trailing
                url = url[:-1]
            if not url:
                return match.group(0)
            return (f'<a href="{url}" style="color:#1d4ed8;">{url}</a>{trailing}')

        return pattern.sub(link, body)

    def open_group_link(self, url):
        value = url.toString()
        parsed = QUrl(value)
        if parsed.scheme() not in ("http", "https") or not parsed.host():
            self.show_error("打开链接", "只允许在内部浏览器打开 http(s) 公网/内网网页。")
            return
        self.switch_page(9)
        self.browser.load_url(value)

    @classmethod
    def _group_html(cls, name, content, role):
        content, attachment_count = chat_attachments.collapse_display(content)
        body = html.escape(str(content)).replace("\n", "<br>")
        if attachment_count:
            body += (f'<br><span style="color:{MUTED};font-size:12px;">附件：'
                     f'{attachment_count} 个文本文件（正文仅用于当次运行）</span>')
        body = cls._linkify_group_text(body)
        if role == "system":
            return (f'<div align="center" style="color:{MUTED};margin:8px;">'
                    f'<b>{html.escape(str(name))}</b> · {body}</div>')
        if role == "user":
            color, bg, align = "#0f766e", "#e7f4f0", "right"
        elif role == "assistant":
            color, bg, align = "#1d4ed8", "#f2f6fc", "left"
        else:
            color, bg, align = MUTED, "#f5f6f7", "center"
        return (
            f'<div align="{align}" style="margin:8px 0;">'
            f'<span style="color:{color};font-weight:700;">{html.escape(str(name))}</span>'
            f'<div style="display:inline-block;text-align:left;background:{bg};'
            f'border-radius:8px;padding:8px 11px;max-width:88%;">{body}</div></div>')

    @staticmethod
    def _并列权文本(命中, 片段):
        """判据 CE：把两条并列权排成可读文本；缺失显示「—」，不编造数字。"""
        def 数(v):
            if v is None:
                return "—"
            try:
                return "%d" % int(v)
            except (TypeError, ValueError):
                return "—"

        def 小(v):
            if v is None:
                return "—"
            try:
                return "%.2f" % float(v)
            except (TypeError, ValueError):
                return "—"

        行 = []
        for h in (命中 or [])[:3]:
            if not isinstance(h, dict):
                continue
            p = h.get("并列权") or {}
            if not p:
                continue
            w, m = p.get("工作权") or {}, p.get("记忆权") or {}
            行.append("· %s\n  工作权 词面=%s 外部=%s 激发=%s 结果=%s\n"
                      "  记忆权 证据=%s 情境=%s 经验=%s 工作=%s 锚=%s（%s）" % (
                          str(h.get("句", ""))[:40],
                          小(w.get("词面")), 小(w.get("外部")), 数(w.get("激发")), 数(w.get("结果")),
                          数(m.get("证据")), 数(m.get("情境")), 数(m.get("经验")),
                          数(m.get("工作")), 数(m.get("锚")), p.get("记忆态") or "—"))
        for f in (片段 or [])[:3]:
            if not isinstance(f, dict):
                continue
            w, m = f.get("工作权") or {}, f.get("记忆权") or {}
            row = ("· 片段 %s\n  工作权 词面=%s 外部=%s 激发=%s 结果=%s\n"
                   "  记忆权 证据=%s 情境=%s 经验=%s 工作=%s 锚=%s" % (
                       str(f.get("名称", ""))[:30],
                       小(w.get("词面")), 小(w.get("外部")), 数(w.get("激发")), 数(w.get("结果")),
                       数(m.get("证据")), 数(m.get("情境")), 数(m.get("经验")),
                       数(m.get("工作")), 数(m.get("锚"))))
            行.append(row)
        if not 行:
            return ""
        return "\n".join(行) + "\n（并列出证，不合成总分；记忆权未登记时显示 0）"

    @staticmethod
    def _记忆账文本(账, 联想):
        """判据 CF：前台只展示账——本问的权/对/在册/入流次数，以及联想出的句子。"""
        if not isinstance(账, dict) or not 账:
            return ""
        def 小(v):
            try:
                return "%.2f" % float(v)
            except (TypeError, ValueError):
                return "—"
        行 = ["· 本问 sha16=%s 权=%s 对=%s %s 入流=%s 拍=%s" % (
            str(账.get("sha16") or "—")[:12], 小(账.get("权")), str(账.get("对", "—")),
            "在册" if 账.get("在册") else str(账.get("态") or "未入流"),
            str(账.get("入流次数", 0)), str(账.get("拍", "—")))]
        for x in [y for y in (联想 or []) if isinstance(y, dict)][:3]:
            行.append("· 联想 %s（共享对=%s 共享分子=%s）" % (
                str(x.get("文", ""))[:40], x.get("共享对", 0), x.get("共享分子", 0)))
        return "\n".join(行) + "\n（一份账：训练与提问同一条流；权不截断，读即出证）"

    def _render_group_history(self):
        parts = [self._group_html(m.get("name", "成员"), m.get("content", ""),
                                  m.get("role", "assistant"))
                 for m in self._group_history]
        if self._group_streaming_name:
            parts.append(self._group_html(
                self._group_streaming_name,
                self._group_streaming_text + "\n▍", "assistant"))
        self.group_view.setHtml("".join(parts))
        self._group_scroll_bottom()

    def _group_scroll_bottom(self):
        bar = self.group_view.verticalScrollBar()
        QTimer.singleShot(0, lambda: bar.setValue(bar.maximum()))

    def _append_group_message(self, name, content, role="assistant", persist=True):
        if persist and role in ("user", "assistant", "system"):
            message = None
            try:
                # GroupStore 的底层签名是 (role, name, content)，与本界面
                # 方法的 (name, content, role) 顺序不同，不能直接透传。
                message = self.group_store.append_message(role, name, content)
                self._group_history = list(self.group_store.data.get("messages", []))
            except Exception as exc:
                # 磁盘/配置异常不应阻止当前回复显示；内存历史仍可供本轮使用。
                self._group_history = list(self.group_store.data.get("messages", []))
                if self._group_history:
                    message = self._group_history[-1]
                self.group_status.setText("本机群聊记录写盘失败：" + str(exc))
            if message is None:
                message = {"id": uuid.uuid4().hex, "role": role, "name": name,
                           "content": content, "ts": time.time()}
            self._archive_live_message(message, "group")
            if self.archive_error:
                self.group_status.setText("当前消息未能写入长期归档：" + self.archive_error)
        self.group_view.append(self._group_html(name, content, role))
        self._group_scroll_bottom()

    def _group_notice(self, text):
        self.group_view.append(
            f'<div align="center" style="color:{MUTED};margin:8px;">{html.escape(text)}</div>')
        self._group_scroll_bottom()

    def _mentioned_members(self, text, members):
        mentioned = []
        for member in members:
            if member.get("enabled", True) and "@" + member["name"] in text:
                mentioned.append(member)
        return mentioned

    def _group_rotation(self, members, count):
        if not members or count <= 0:
            return []
        start = 0
        ids = [m["id"] for m in members]
        if self._group_last_speaker in ids:
            start = (ids.index(self._group_last_speaker) + 1) % len(members)
        ordered = members[start:] + members[:start]
        return [dict(ordered[i % len(ordered)]) for i in range(count)]

    def send_group_message(self):
        if (self._group_running or getattr(self, "_group_starting", False)
                or self._closing):
            return
        text = self.group_input.toPlainText().strip()
        if not text and not self._group_attachments:
            return
        self._group_stop_requested = False
        # 先同步仓库/云盘，再进入原有主持人/轮流发言流程。
        self._prepare_group_sources(self._start_group_message)

    def _start_group_message(self):
        if self._group_running or self._closing:
            return
        text = self.group_input.toPlainText().strip()
        if not text and not self._group_attachments:
            return
        if not text:
            text = "请阅读我提供的附件资料，并总结要点。"
        attachment_materials = list(self._group_attachments)
        attachment_prompt = chat_attachments.format_for_prompt(attachment_materials)
        attachment_summary = chat_attachments.attachment_summary(attachment_materials)
        members = [m for m in self.group_store.members() if m.get("enabled", True)]
        if not members:
            self.show_error("群聊", "至少启用一位成员")
            return
        mode = self.group_mode.currentData()
        free = mode == "free"
        host_mode = mode == "host"
        mentioned = self._mentioned_members(text, members)
        host = None
        task = ""
        if host_mode:
            host = self.group_store.get(self.group_host.currentData()) if self.group_host.currentData() else None
            if not host or host["kind"] != "external" or not host.get("enabled", True):
                self.show_error("主持人模式", "请选择一位已启用的外部 API 成员作为主持人；本地小模型不能担任 JSON 主持人。")
                return
            if not any(m["id"] != host["id"] for m in members):
                self.show_error("主持人模式", "除主持人外，还需启用至少一位普通发言成员（可以是本地小模型）。")
                return
            if mentioned:
                queue = mentioned
                task = text
            else:
                queue = []
        elif free:
            queue = []
            for _round in range(self.group_rounds.value()):
                queue.extend(dict(m) for m in members)
        elif mentioned:
            queue = mentioned
        elif self.group_target.currentData():
            target = self.group_store.get(self.group_target.currentData())
            queue = [target] if target and target.get("enabled", True) else []
        else:
            queue = self._group_rotation(members, 1)
        if not queue and not host_mode:
            self.show_error("群聊", "指定成员不可用，请重新选择")
            return

        self.group_input.clear()
        self.clear_group_attachments()
        display_text = text + (("\n[" + attachment_summary + "]") if attachment_summary else "")
        # 界面、GroupStore 和后续上下文都只保留摘要；附件全文仅通过本轮
        # attachment_prompt 给外部成员，或作为临时材料给本地成员。
        self._append_group_message("我", display_text, "user")
        self._group_mode = mode
        self._group_goal = text
        self._group_attachment_materials = attachment_materials
        self._group_attachment_prompt = attachment_prompt
        self._group_current_question = text
        self._group_task = task
        self._group_local_web = {}
        self._group_host = host
        self._group_steps = 0
        self._group_summary = ""
        self._group_review = None
        self._group_review_revised = False
        self._group_review_active = False
        self._group_max_steps = self.group_max_steps.value()
        self._group_pending = queue
        self._group_total = self._group_max_steps if host_mode else len(queue)
        self._group_done = 0
        self._group_stop_requested = False
        self._group_cancel = CancelToken()
        self._group_generation += 1
        self._group_running = True
        self._group_set_controls(True)
        if host_mode:
            self.group_status.setText(
                f"主持人模式开始：最多 {self._group_max_steps} 次成员发言；主持人正在评估…")
        else:
            self.group_status.setText(f"讨论开始：共 {len(queue)} 次发言；上下文取最近 {self.group_context.value()} 条。")
        self._group_next()

    def _group_set_controls(self, running):
        self._group_running = running
        self.group_send.setEnabled(not running)
        self.group_input.setEnabled(not running)
        self.group_stop.setEnabled(running)
        self.group_mode.setEnabled(not running)
        self.group_rounds.setEnabled(not running and self.group_mode.currentData() == "free")
        mode = self.group_mode.currentData()
        self.group_target.setEnabled(not running and mode == "on_demand")
        self.group_context.setEnabled(not running)
        self.group_stream.setEnabled(not running)
        self.group_web_tools.setEnabled(not running)
        self.group_share_knowledge.setEnabled(not running)
        self.group_auto_sources.setEnabled(not running)
        self.group_sources_btn.setEnabled(not running)
        self.group_host.setEnabled(not running and mode == "host")
        self.group_max_steps.setEnabled(not running and mode == "host")
        self.group_review_enabled.setEnabled(not running and mode == "host")
        self.group_reviewer.setEnabled(
            not running and mode == "host" and self.group_review_enabled.isChecked())
        for widget in (self.group_add, self.group_edit, self.group_remove,
                       self.group_clear, self.group_members):
            widget.setEnabled(not running)
        if hasattr(self, "archive_restore_btn"):
            self.archive_restore_btn.setEnabled(not running and self.archive_store is not None)

    def stop_group_chat(self):
        if getattr(self, "_group_starting", False):
            self._group_stop_requested = True
            self._group_pending_start = None
            self.group_stop.setEnabled(False)
            self.group_status.setText("正在取消仓库 / 云盘同步，任务不会启动…")
            if getattr(self, "_source_sync_cancel", None):
                self._source_sync_cancel.cancel()
            return
        if not self._group_running:
            return
        self._group_stop_requested = True
        self._group_pending = []
        self.group_stop.setEnabled(False)
        self.group_status.setText("正在停止：取消当前请求，不再启动后续成员…")
        if self._group_cancel:
            self._group_cancel.cancel()

    def _group_finish(self, message, stopped=False):
        self._group_pending = []
        self._group_running = False
        self._group_cancel = None
        self._group_local_web = {}
        # 附件正文只在本轮存活；历史中已经只保留摘要。
        self._group_attachment_materials = []
        self._group_attachment_prompt = ""
        self._group_source_materials = []
        self._group_source_prompt = ""
        self._group_source_events = []
        self._group_current_question = ""
        self._group_goal = ""
        self._update_source_summary()
        self._group_set_controls(False)
        self.group_status.setText(message)
        if stopped:
            self._group_notice("群成员已停止发言；发送新消息后可恢复。")

    def _group_next(self):
        if not self._group_running or self._closing:
            return
        if self._group_stop_requested:
            self._group_finish("讨论已停止。", stopped=True)
            return
        if not self._group_pending:
            if self._group_mode == "host":
                if self._group_steps >= self._group_max_steps:
                    message = (f"主持人模式结束：已达到 {self._group_max_steps} 次成员发言上限；"
                               "主持人未生成总结，因此没有可复核的最终回执。")
                    self._append_group_message("复核状态", "未复核：缺少主持人最终总结。", "system")
                    self._group_finish(message)
                else:
                    self._group_host_next()
                return
            self._group_finish(f"本轮讨论结束：完成 {self._group_done}/{self._group_total} 次发言。")
            return
        member = self._group_pending.pop(0)
        self._group_done += 1
        if self._group_mode == "host":
            self._group_steps += 1
        generation = self._group_generation
        cancel = self._group_cancel
        task = self._group_task
        self._group_task = ""
        history = [dict(m) for m in self._group_history[-self.group_context.value():]]
        prefix = (f"第 {self._group_steps}/{self._group_max_steps} 次"
                  if self._group_mode == "host"
                  else f"第 {self._group_done}/{self._group_total} 位")
        waiting = "等待完整检索结果" if member["kind"] == "local" else "等待回复"
        self.group_status.setText(f"{prefix}：{member['name']} {waiting}…")
        bus = self.bus
        use_stream = member["kind"] == "external" and self.group_stream.isChecked()
        use_tools = self.group_web_tools.isChecked()
        share_knowledge = (member["kind"] == "external"
                           and self.group_share_knowledge.isChecked())

        def delta(piece):
            self.group_stream_signals.delta.emit(generation, piece)

        def tool_event(event):
            self.group_stream_signals.tool.emit(generation, event)

        def work(_progress):
            if member["kind"] == "local":
                return self._group_local_research(
                    member, history, task, cancel, tool_event, bus, use_tools)
            knowledge_events = []
            knowledge_text = ""
            if share_knowledge:
                focus = "\n".join(str(x or "") for x in (task, self._group_goal))[-6000:]
                try:
                    knowledge = bus.knowledge_search(focus, top=4)
                    raw_hits = knowledge.get("命中") or [] if isinstance(knowledge, dict) else []
                    hits = [hit for hit in raw_hits if isinstance(hit, dict)
                            and not hit.get("近似") and int(hit.get("分", 0) or 0) > 0][:4]
                    knowledge_text = format_knowledge_context({"命中": hits})
                    if not hits:
                        knowledge_text = ("本机知识库本次没有非近似、非零分的分子命中；"
                                          "不得声称已读取或引用本机教材。")
                    sources = []
                    for hit in hits[:4]:
                        source = str(hit.get("文件") or hit.get("层") or "分子链库")
                        sources.append({"title": str(hit.get("层") or "分子链")[:200],
                                        "url": "kb://" + source.replace("\\", "/").split("/")[-1]})
                    knowledge_events.append({
                        "name": "knowledge", "argument": "同一套分子链库",
                        "ok": True, "summary": f"{len(hits)} 条非近似命中，最多外发 4 条",
                        "sources": sources})
                except Exception as exc:
                    knowledge_events.append({
                        "name": "knowledge", "argument": "同一套分子链库",
                        "ok": False, "summary": "未附带知识库：" + str(exc)[:400]})
            messages = build_context(member, history, "", len(history), task=task,
                                     tools=use_tools, knowledge=knowledge_text,
                                     attachment=self._group_attachment_prompt,
                                     source=self._group_source_prompt)
            if use_tools:
                try:
                    result = research_external(
                        member, messages, cancel=cancel,
                        on_delta=delta if use_stream else None,
                        stream=use_stream, on_tool=tool_event)
                    result.setdefault("tool_events", [])
                    result["tool_events"].extend(knowledge_events)
                    return result
                except GroupError as exc:
                    text = str(exc).lower()
                    unsupported = ("http 400" in text and any(
                        word in text for word in ("tool", "function", "tools", "tool_calls")))
                    if not unsupported:
                        raise
                    event = {"name": "tools", "argument": "当前模型/网关",
                             "ok": False, "summary": "不支持 tools，已降级为普通回答；本轮未联网"}
                    tool_event(event)
                    content = generate_external(
                        member, messages, cancel=cancel,
                        on_delta=delta if use_stream else None, stream=use_stream)
                    return {"content": content,
                            "tool_events": knowledge_events + [event],
                            "tools_unsupported": True}
            content = generate_external(member, messages, cancel,
                                        on_delta=delta if use_stream else None,
                                        stream=use_stream)
            return {"content": content, "tool_events": knowledge_events}

        def ok(result):
            if generation != self._group_generation or not self._group_running:
                return
            content = result.get("content", "")
            self._group_clear_stream()
            events = result.get("tool_events") or []
            if events:
                web_lines = []
                knowledge_lines = []
                for event in events:
                    lines = (knowledge_lines if event.get("name") == "knowledge"
                             else web_lines)
                    label = {"web_search": "搜索", "web_fetch": "读取网页",
                             "knowledge": "共享知识库",
                             "tools": "工具兼容"}.get(event.get("name"), event.get("name"))
                    mark = "✓" if event.get("ok") else "!"
                    detail = event.get("argument") or event.get("summary") or ""
                    extra = event.get("summary") or ""
                    lines.append(f"{mark} {label}：{detail}" + (f"（{extra}）" if extra and extra != detail else ""))
                    for source in event.get("sources") or []:
                        url = str(source.get("url") or "")
                        title = str(source.get("title") or url)
                        if url:
                            shown_url = "" if url.startswith("kb://") else "\n  " + url
                            lines.append(f"  来源：{title}{shown_url}")
                if web_lines:
                    self._append_group_message(
                        "联网记录 · " + member["name"], "\n".join(web_lines), "system")
                if knowledge_lines:
                    self._append_group_message(
                        "知识库记录 · " + member["name"], "\n".join(knowledge_lines), "system")
            self._append_group_message(member["name"], content, "assistant")
            self._group_last_speaker = member["id"]
            if self._group_mode == "host" and not self._group_pending:
                self.group_status.setText(f"{member['name']} 已发言；主持人正在重新评估…")
            else:
                self.group_status.setText(f"{member['name']} 已发言；准备下一位…")
            QTimer.singleShot(20, self._group_next)

        def err(message):
            if generation != self._group_generation:
                return
            self._group_preserve_partial()
            if self._group_stop_requested or isinstance(message, GroupStopped):
                self._group_finish("讨论已停止。", stopped=True)
                return
            self._group_notice(f"{member['name']} 发言失败：{message}")
            self._group_finish(f"已在 {member['name']} 处停止：{message}")

        if use_stream:
            self._group_begin_stream(member["name"], generation)
        self.run_job(work, ok, err)

    def _group_local_research(self, member, history, task, cancel, tool_event, bus, use_tools):
        """本地成员：用户/规则指定工具 → 执行 → 临时材料交分子链检索。

        不生成 OpenAI tool_calls，不把网页自动写入知识库；函数在工作线程运行。
        """
        import web_tools
        if cancel and cancel.event.is_set():
            raise GroupStopped("讨论已停止")
        goal = str(self._group_goal or "")
        request_text = task or self._group_current_question or goal or (
            history[-1].get("content", "") if history else "")
        parsed = parse_local_tool_request(goal, enabled=use_tools)
        if parsed is None and task:
            parsed = parse_local_tool_request(task, enabled=use_tools)
        if parsed is None and self._group_current_question:
            parsed = parse_local_tool_request(self._group_current_question, enabled=use_tools)
        if parsed is None and not task:
            parsed = parse_local_tool_request(request_text, enabled=use_tools)
        focus = ""
        if parsed:
            focus = parsed.get("question") or parsed.get("query") or ""
        query = "\n".join(x for x in (task, focus) if str(x or "").strip())
        if not query:
            query = request_text
        query = query[-6000:]
        cache_key = ""
        if parsed:
            cache_key = parsed["action"] + "|" + (
                parsed.get("query") or parsed.get("url") or "")
        cached = self._group_local_web.get(cache_key) if cache_key else None
        materials = []
        events = []
        notices = []
        if cached is not None:
            materials = list(cached.get("materials") or [])
            events = list(cached.get("events") or [])
            notices.append("复用本轮已取得的网页材料，未重复联网。")
        elif parsed:
            if cancel and cancel.event.is_set():
                raise GroupStopped("讨论已停止")
            action = parsed["action"]
            reason = parsed.get("reason") or "用户指定"
            searches = []
            urls = []
            search_items = []
            if action in ("web_search", "web_research"):
                searches.append(parsed.get("query") or query)
            if action == "web_fetch":
                urls.append(parsed.get("url"))
            for search_query in searches:
                args = {"query": search_query, "count": 5}
                event = {"name": "web_search", "argument": search_query[:600],
                         "ok": False, "summary": "准备搜索", "scheduler": reason}
                try:
                    result = web_tools.execute_tool("web_search", args, cancel=cancel)
                    event.update(ok=True, summary=(
                        f"{result.get('source') or '网页'} {len(result.get('results', []))} 条结果"))
                    event["sources"] = [
                        {"title": str(item.get("title") or "")[:200],
                         "url": str(item.get("url") or "")[:1000]}
                        for item in result.get("results", [])[:5] if item.get("url")]
                    for item in result.get("results", [])[:5]:
                        if not item.get("url"):
                            continue
                        title = str(item.get("title") or item["url"])[:300]
                        snippet = str(item.get("snippet") or "")[:1800]
                        search_items.append({"url": item["url"], "title": title,
                                             "content": snippet, "kind": "搜索摘要"})
                    if action == "web_research":
                        urls.extend(item["url"] for item in result.get("results", [])[:2]
                                    if item.get("url"))
                except GroupStopped:
                    raise
                except Exception as exc:
                    event.update(ok=False, summary=str(exc)[:500])
                    notices.append("搜索工具失败：" + str(exc)[:500] + "；未使用搜索结果。")
                events.append(event)
                tool_event(event)
            if action == "web_search":
                materials.extend(search_items)
            seen = set()
            for url in urls:
                if not url or url in seen:
                    continue
                seen.add(url)
                if cancel and cancel.event.is_set():
                    raise GroupStopped("讨论已停止")
                event = {"name": "web_fetch", "argument": url[:600],
                         "ok": False, "summary": "准备读取", "scheduler": reason}
                try:
                    result = web_tools.execute_tool(
                        "web_fetch", {"url": url}, cancel=cancel)
                    event.update(ok=True, summary=(
                        result.get("title") or result.get("url") or "")[:300])
                    event["sources"] = [{"title": event["summary"] or url,
                                         "url": str(result.get("url") or url)[:1000]}]
                    materials.append({"url": result.get("url") or url,
                                      "title": result.get("title") or "",
                                      "content": result.get("content") or "",
                                      "kind": "已读正文"})
                except GroupStopped:
                    raise
                except Exception as exc:
                    event.update(ok=False, summary=str(exc)[:500])
                    notices.append(f"网页读取失败：{url}；{str(exc)[:300]}")
                events.append(event)
                tool_event(event)
            if action == "web_research":
                # 已读正文优先于摘要；最多带 4 条摘要补充其他来源。
                materials.extend(search_items[:4])
            if not materials:
                notices.append("本轮没有取得可用网页材料；以下只查询已入库分子链。")
            if cache_key:
                self._group_local_web[cache_key] = {
                    "materials": materials, "events": events}

        attachments = [dict(item, kind="用户附件")
                       for item in self._group_attachment_materials]
        attachments.extend(dict(item, kind="仓库/云盘资料")
                           for item in self._group_source_materials)
        local_materials = chat_attachments.select_temporary_materials(
            attachments, materials, limit=6)
        data = bus.chat(query, web_materials=local_materials)
        if local_materials and (not isinstance(data, dict) or "临时材料数" not in data):
            raise GroupError("当前运行的是旧版总线，不支持本轮网页/附件/来源资料；"
                             "请完全退出程序并启动本次新版后再试。")
        answer = data.get("答", "") if isinstance(data, dict) else str(data)
        if not str(answer).strip():
            raise GroupError("本地总线返回空回答")
        answer = str(answer).strip()
        web_hits = data.get("网页命中") or []
        if attachments and not materials:
            answer += ("\n\n——\n附件内容仅参与本轮临时检索，未自动写入知识库或训练；"
                       "本地小模型不保证完整阅读长文件。")
            if any(item.get("模态") == "图" for item in attachments):
                answer += ("\n图片按本地场外分解出五维摘要参与本轮，不是图像语义识别；"
                           "原图未上传、未外发。")
        if materials:
            read_urls = [m["url"] for m in materials if m.get("kind") == "已读正文"]
            search_urls = [m["url"] for m in materials if m.get("kind") == "搜索摘要"]
            answer += "\n\n——\n工具方式：" + (parsed.get("reason") if parsed else "复用本轮材料")
            answer += "；网页内容仅作本轮临时检索，未自动写入知识库或训练。"
            if read_urls:
                answer += "\n已读正文来源：\n" + "\n".join(read_urls[:5])
            if search_urls and not read_urls:
                answer += "\n以下来源仅为搜索摘要，尚未逐页读取：\n" + "\n".join(search_urls[:5])
            elif search_urls:
                answer += "\n搜索来源（摘要不等同正文证据）：\n" + "\n".join(search_urls[:5])
        elif parsed:
            answer += "\n\n[联网工具未取得材料；以上仅为已入库分子链检索结果]"
        for note in notices[:6]:
            answer += "\n[工具说明] " + note
        if not parsed and not materials and use_tools:
            # 普通本地发言不追加帮助，避免每条回答都像命令手册；仅在空结果时提示。
            if not (data.get("知识命中") or []):
                answer += "\n\n可明确输入：/web_search 关键词 或 /web_fetch 网址。"
        return {"content": answer[:30000], "hits": data.get("命", []),
                "tool_events": events, "local_web": True,
                "web_material_count": len(materials), "web_hit_count": len(web_hits)}

    def _group_host_next(self):
        if not self._group_running or self._group_stop_requested:
            return
        host = self._group_host
        if not host:
            self._group_finish("主持人不可用，请重新选择。")
            return
        generation = self._group_generation
        cancel = self._group_cancel
        members = [m for m in self.group_store.members() if m.get("enabled", True)]
        history = [dict(m) for m in self._group_history[-24:]]
        self.group_status.setText(
            f"主持人 {host['name']} 正在决定下一位（已发言 {self._group_steps}/{self._group_max_steps}）…")

        def work(_progress):
            return host_plan(host, members, history, self._group_goal,
                             self._group_steps, cancel=cancel,
                             source=self._group_source_prompt)

        def ok(plan):
            if generation != self._group_generation or not self._group_running:
                return
            if plan.get("action") == "finish":
                summary = plan.get("summary", "")
                self._group_summary = summary
                self._append_group_message(host["name"] + "（主持人）", summary, "assistant")
                if self.group_review_enabled.isChecked():
                    self._group_review_start()
                else:
                    self._append_group_message(
                        "复核状态", "已跳过：未开启“总结后复核”。", "system")
                    self._group_finish(
                        f"主持人已结束讨论：完成 {self._group_steps} 次成员发言；未复核。")
                return
            member_id = plan.get("member_id")
            member = self.group_store.get(member_id)
            if not member or not member.get("enabled", True):
                self._group_finish("主持人选择的成员已被停用，讨论停止。")
                return
            self._group_task = plan.get("task", "")
            self._append_group_message(
                host["name"] + " · 主持人",
                f"安排 {member['name']}：{self._group_task[:1000]}",
                "system")
            self._group_pending = [member]
            self._group_next()

        def err(message):
            if generation != self._group_generation:
                return
            if self._group_stop_requested or isinstance(message, GroupStopped):
                self._group_finish("讨论已停止。", stopped=True)
                return
            self._group_notice(f"主持人决策失败：{message}")
            self._group_finish("主持人模式已停止；未自动退回轮流发言。")

        self.run_job(work, ok, err)

    def _group_reviewer_config(self):
        reviewer_id = self.group_reviewer.currentData() or "__host__"
        if reviewer_id == "__host__":
            return self._group_host, True
        reviewer = self.group_store.get(reviewer_id)
        if not reviewer or reviewer["kind"] != "external" or not reviewer.get("enabled", True):
            raise GroupError("复核员已停用或不可用；请重新选择，或改用主持人自检")
        return reviewer, reviewer["id"] == self._group_host["id"]

    def _group_review_start(self):
        if not self._group_running or self._group_stop_requested:
            return
        try:
            reviewer, same_source = self._group_reviewer_config()
        except GroupError as exc:
            self._append_group_message("复核未完成", str(exc), "system")
            self._group_finish("主持人总结已保存，但复核未开始：" + str(exc))
            return
        generation = self._group_generation
        cancel = self._group_cancel
        host = self._group_host
        members = [m for m in self.group_store.members() if m.get("enabled", True)]
        history = [dict(m) for m in self._group_history[-30:]]
        summary = self._group_summary
        self._group_review_active = True
        kind = "同源自检" if same_source else "独立复核"
        self.group_status.setText(f"{reviewer['name']} 正在进行讨论回执{kind}（非终检）…")

        def work(_progress):
            return review_summary(
                reviewer, host, members, history, self._group_goal, summary,
                self._group_steps, same_source=same_source, cancel=cancel)

        def ok(review):
            if generation != self._group_generation or not self._group_running:
                return
            self._group_review_active = False
            self._group_review = review
            self._append_group_message(
                "回执复核 · " + kind, self._format_group_review(review), "system")
            if review.get("pass"):
                self._group_finish(
                    f"讨论结束：{self._group_steps} 次成员发言；回执复核通过"
                    f"（{kind}，非代码/数据终检）。")
                return
            if not self._group_review_revised:
                self._group_review_revised = True
                self._group_revise_start(review)
                return
            self._group_finish(
                "讨论结束：主持人已修订一次，但回执复核仍未通过；"
                "总结与问题均已保留，未标记为已验收。")

        def err(message):
            if generation != self._group_generation:
                return
            self._group_review_active = False
            if self._group_stop_requested or isinstance(message, GroupStopped):
                self._group_finish("讨论已停止；总结已保留，复核未完成。", stopped=True)
                return
            self._append_group_message(
                "复核未完成",
                f"{message}\n原总结已保留；这不等于复核通过，也不等于终检失败。",
                "system")
            self._group_finish("主持人总结已保存，但复核请求失败：" + str(message))

        self.run_job(work, ok, err)

    def _group_revise_start(self, review):
        generation = self._group_generation
        cancel = self._group_cancel
        history = [dict(m) for m in self._group_history[-30:]]
        previous = self._group_summary
        self._group_review_active = True
        self.group_status.setText("复核提出实质问题；主持人正在按意见修订一次总结…")

        def work(_progress):
            return revise_summary(self._group_host, history, self._group_goal,
                                  previous, review, cancel=cancel)

        def ok(summary):
            if generation != self._group_generation or not self._group_running:
                return
            self._group_review_active = False
            self._group_summary = summary
            self._append_group_message(
                self._group_host["name"] + "（主持人 · 复核后修订）",
                summary, "assistant")
            self._group_review_start()

        def err(message):
            if generation != self._group_generation:
                return
            self._group_review_active = False
            if self._group_stop_requested or isinstance(message, GroupStopped):
                self._group_finish("讨论已停止；原总结与复核问题已保留。", stopped=True)
                return
            self._append_group_message(
                "修订未完成", f"{message}\n保留上一版总结与复核问题，未标记为验收通过。",
                "system")
            self._group_finish("复核未通过，且主持人修订失败：" + str(message))

        self.run_job(work, ok, err)

    @staticmethod
    def _format_group_review(review):
        source = "同源自检（主持人自评，非独立）" if review.get("same_source") else "独立外部成员复核"
        verdict = "通过（仅讨论回执）" if review.get("pass") else "未通过 / 需修订"
        lines = [
            f"结论：{verdict}",
            f"复核员：{review.get('reviewer', '?')} · {source}",
            "边界：只核对目标覆盖、讨论遗漏/分歧、推测与已验措辞、待核实项；"
            "未调用工具，不是三验/全量终检，也不是 SSV1 快筛。",
        ]
        checks = review.get("checks") or {}
        for key, value in checks.items():
            lines.append(f"{key}：{value}")
        issues = review.get("issues") or []
        if issues:
            lines.append("问题：")
            lines.extend(f"{i}. {issue}" for i, issue in enumerate(issues, 1))
        if not review.get("pass") and review.get("revised_focus"):
            lines.append("修订要求：" + review["revised_focus"])
        return "\n".join(lines)

    def _group_begin_stream(self, name, generation):
        self._group_stream_generation = generation
        self._group_streaming_name = name
        self._group_streaming_text = ""
        self._group_stream_last_paint = 0.0

    def _group_on_tool(self, generation, event):
        if generation != self._group_generation or not self._group_running:
            return
        name = "搜索网页" if event.get("name") == "web_search" else "读取网页"
        target = event.get("argument") or ""
        self.group_status.setText(f"{self._group_streaming_name or '外部成员'}：{name} {target[:180]}…")
        self._group_notice(f"工具调用 · {name}：{target[:500]}")

    def _group_on_delta(self, generation, piece):
        if (generation != self._group_generation or not self._group_running
                or not self._group_streaming_name):
            return
        self._group_streaming_text += str(piece)
        now = time.monotonic()
        if now - self._group_stream_last_paint >= 0.08:
            self._group_stream_last_paint = now
            self._render_group_history()
            self.group_status.setText(
                f"{self._group_streaming_name} 正在流式回复… {len(self._group_streaming_text)} 字")

    def _group_clear_stream(self):
        self._group_streaming_name = ""
        self._group_streaming_text = ""
        self._group_stream_last_paint = 0.0
        self._render_group_history()

    def _group_preserve_partial(self):
        name = self._group_streaming_name
        text = self._group_streaming_text.strip()
        self._group_clear_stream()
        if name and text:
            self._append_group_message(
                name, text + "\n\n[连接中断，以上为已接收的部分内容]", "assistant")

    # ---------- 内嵌浏览器 ----------
    def _build_browser(self):
        page, root = self._page(
            "浏览器 · 网页引用到群聊",
            "真实 Qt WebEngine 页面，可登录网站、前进后退、选择文字；"
            "读取内容只在点击按钮后发生，引用先进入群聊草稿，不会自动发送。")
        self.browser = BrowserPanel()
        self.browser.quoteRequested.connect(self.quote_to_group)
        self.browser.statusMessage.connect(lambda msg: self.browser_badge.setToolTip(msg))
        root.addWidget(self.browser, 1)

    # ---------- 请求延迟测量 ----------
    @staticmethod
    def _latency_ms(value):
        """Bus 的秒 → 界面毫秒；空样本保持空值，不伪造 0。"""
        if value is None:
            return "—"
        ms = float(value) * 1000.0
        return f"{ms:.2f}"

    def _build_latency(self):
        page, root = self._page(
            "测量层 · 总线请求延迟",
            "统计本 Qt 进程到总线的 HTTP 耗时，不是模型单步内部耗时。"
            "成功与失败分桶，每接口保留最近 5000 个样本；p50/p95/p99 使用 nearest-rank。")
        cards = QHBoxLayout()
        self.latency_metric_labels = {}
        for key, caption in (("worst", "全局最慢（p99 / max）"), ("apis", "已记录接口"),
                             ("ok", "成功样本"), ("err", "失败样本")):
            box = QVBoxLayout()
            value = QLabel("—")
            value.setObjectName("Metric")
            cap = QLabel(caption)
            cap.setObjectName("Muted")
            box.addWidget(value)
            box.addWidget(cap)
            cards.addLayout(box)
            self.latency_metric_labels[key] = value
        root.addWidget(_card(cards))

        controls = QHBoxLayout()
        self.latency_auto = QCheckBox("切到本页时每 2 秒自动刷新")
        self.latency_auto.setChecked(True)
        self.latency_refresh_btn = QPushButton("立即刷新")
        self.latency_refresh_btn.clicked.connect(self.refresh_latency)
        self.latency_reset_btn = QPushButton("清零本机统计")
        self.latency_reset_btn.clicked.connect(self.reset_latency)
        controls.addWidget(self.latency_auto)
        controls.addStretch(1)
        controls.addWidget(self.latency_refresh_btn)
        controls.addWidget(self.latency_reset_btn)
        root.addLayout(controls)

        self.latency_table = QTableWidget(0, 10)
        self.latency_table.setHorizontalHeaderLabels(
            ["接口", "成功", "失败", "p50 ms", "p95 ms", "p99 ms",
             "max ms", "min ms", "avg ms", "置信 / 状态"])
        self.latency_table.verticalHeader().setVisible(False)
        self.latency_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.latency_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.latency_table.setAlternatingRowColors(True)
        header = self.latency_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, 10):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        root.addWidget(self.latency_table, 1)

        self.latency_env_label = QLabel("尚未读取运行环境")
        self.latency_env_label.setObjectName("Muted")
        self.latency_env_label.setWordWrap(True)
        root.addWidget(self.latency_env_label)
        note = QLabel(
            "n<5：不显示分位；n<20：标记低置信。按 p99 倒序，小样本用 max 兜底；"
            "只有失败的接口也会列出。颜色：绿 <50ms，黄 50–199ms，红 ≥200ms。"
            "统计仅存在当前 Qt 进程，重启后清零；刷新表格本身不发 HTTP 请求。")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        root.addWidget(note)

    def _invalidate_latency(self):
        self._latency_generation += 1
        self._latency_rows = []
        self.latency_table.setRowCount(0)
        for label in self.latency_metric_labels.values():
            label.setText("—")
        self.latency_env_label.setText("已切换总线；等待新请求样本")
        self._set_latency_badge(None, None)

    def _set_latency_badge(self, worst_ms, name):
        if worst_ms is None:
            self.latency_badge.setText("最慢 —")
            self.latency_badge.setStyleSheet(f"color: {MUTED}; font-weight: 600;")
            self.latency_badge.setToolTip("尚无成功请求样本；点击查看测量详情")
            return
        color = OK if worst_ms < 50 else (WARN if worst_ms < 200 else ERR)
        self.latency_badge.setText(f"最慢 {int(worst_ms)} ms")
        self.latency_badge.setStyleSheet(f"color: {color}; font-weight: 700;")
        self.latency_badge.setToolTip(
            f"{name or '未知接口'} · 全局最慢：n≥5 用 p99，n<5 用 max；"
            "点击查看测量详情\n仅当前 Qt 客户端到总线的请求耗时")

    @staticmethod
    def _latency_row_worst(row):
        value = row.get("p99")
        if value is None:
            value = row.get("max")
        return float(value or 0.0) * 1000.0

    def _latency_tick(self):
        if self._closing:
            return
        if self.stack.currentIndex() == 7 and self.latency_auto.isChecked():
            self.refresh_latency()
        elif self.stack.currentIndex() != 7:
            self.refresh_latency_badge()

    def refresh_latency_badge(self):
        if self._latency_fast_busy or self._closing:
            return
        bus = self.bus
        generation = self._latency_generation
        self._latency_fast_busy = True

        def work(_progress):
            return bus.latency_stats(fast=True)

        def ok(data):
            if generation != self._latency_generation or bus is not self.bus:
                return
            if data.get("接口"):
                self._set_latency_badge(data.get("worst_ms", 0), data.get("接口"))
            else:
                self._set_latency_badge(None, None)

        def finished():
            self._latency_fast_busy = False

        self.run_job(work, ok, on_err=lambda _msg: None, on_finished=finished)

    def refresh_latency(self):
        if self._latency_refreshing or self._closing:
            return
        bus = self.bus
        generation = self._latency_generation
        self._latency_refreshing = True
        self.latency_refresh_btn.setEnabled(False)
        self.latency_env_label.setText("正在读取本机样本…")

        def work(_progress):
            return bus.latency_stats(include_failed=True)

        def ok(rows):
            if generation != self._latency_generation or bus is not self.bus:
                return
            self._latency_rows = rows if isinstance(rows, list) else []
            self._render_latency_rows(self._latency_rows)
            env = bus.latency_env()
            self.latency_env_label.setText(
                f"计时：{env.get('timer')}（分辨率 {env.get('timer_res_s')} 秒） · "
                f"{env.get('platform')} · Python {env.get('python')} · "
                f"总线 {env.get('base')} · 最近刷新 {time.strftime('%H:%M:%S')}")

        def err(msg):
            if generation == self._latency_generation:
                self.latency_env_label.setText("读取测量样本失败：" + msg)

        def finished():
            self._latency_refreshing = False
            self.latency_refresh_btn.setEnabled(True)

        self.run_job(work, ok, err, on_finished=finished)

    def _render_latency_rows(self, rows):
        self.latency_table.setRowCount(len(rows))
        total_ok = total_err = 0
        worst_ms = 0.0
        worst_name = None
        for r, row in enumerate(rows):
            n = int(row.get("成功") or 0)
            total_ok += n
            total_err += int(row.get("失败") or 0)
            row_worst = self._latency_row_worst(row)
            # 失败耗时不进入成功 p99；仅有失败时全局最慢保持“—”。
            if n and row_worst >= worst_ms:
                worst_ms, worst_name = row_worst, row.get("接口")
            if row.get("仅失败"):
                confidence = "仅失败 · 无成功分位"
            elif n < 5:
                confidence = f"n={n} · 无分位"
            elif row.get("low_confidence"):
                confidence = "◇ 低置信（n<20）"
            else:
                confidence = "样本足够"
            values = [row.get("接口", ""), n, row.get("失败", 0),
                      self._latency_ms(row.get("p50")),
                      self._latency_ms(row.get("p95")),
                      self._latency_ms(row.get("p99")),
                      self._latency_ms(row.get("max")),
                      self._latency_ms(row.get("min")),
                      self._latency_ms(row.get("avg")), confidence]
            for c, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if c in range(1, 9):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c == 0:
                    item.setToolTip(
                        f"接口：{row.get('接口')}\n"
                        f"成功 {n}，失败 {row.get('失败', 0)}；"
                        "耗时均为当前进程滑动窗口样本。")
                if c == 5 and row.get("p99") is not None:
                    color = OK if row_worst < 50 else (WARN if row_worst < 200 else ERR)
                    item.setForeground(QColor(color))
                self.latency_table.setItem(r, c, item)

        self.latency_metric_labels["worst"].setText(
            f"{worst_ms:.1f} ms" if worst_name else "—")
        self.latency_metric_labels["apis"].setText(str(len(rows)))
        self.latency_metric_labels["ok"].setText(str(total_ok))
        self.latency_metric_labels["err"].setText(str(total_err))
        if worst_name:
            self._set_latency_badge(round(worst_ms), worst_name)
        else:
            self._set_latency_badge(None, None)

    def reset_latency(self):
        # 使清零前已排队的旧统计结果失效，避免它们又把表格填回来。
        self._latency_generation += 1
        self.bus.latency_reset()
        self._latency_rows = []
        self._render_latency_rows([])
        self.latency_env_label.setText("本机样本已清零；等待后续请求")
        if not self._latency_refreshing:
            self.refresh_latency()

    # ---------- 本机总线进程 ----------
    def _service_dir(self):
        source = os.environ.get("XIAOMOXING_SOURCE_DIR", "").strip()
        if source:
            return os.path.abspath(os.path.expanduser(source))
        return runtime_paths.resource_dir()

    def _data_dir(self):
        return runtime_paths.data_dir()

    def start_bus(self):
        if self._bus_process and self._bus_process.poll() is None:
            self._set_bus_state("内置总线运行中", OK)
            self.refresh_status(quiet=False)
            return
        base = self.base_edit.text().strip() or self.bus.base
        try:
            from urllib.parse import urlparse
            port = urlparse(base).port or 8765
        except ValueError:
            port = 8765
        import socket
        probe = socket.socket()
        probe.settimeout(0.4)
        try:
            reachable = probe.connect_ex(("127.0.0.1", port)) == 0
        finally:
            probe.close()
        if reachable:
            self._bus_mode = "external"
            self._set_bus_state("外部总线（本程序不会停止它）", OK)
            self.refresh_status(quiet=False)
            return
        frozen = bool(getattr(sys, "frozen", False)) and not os.environ.get("XIAOMOXING_SOURCE_DIR")
        service = os.path.join(self._service_dir(), "接口总线服务.py")
        if not frozen and not os.path.isfile(service):
            self._set_bus_state("未找到接口总线服务.py", ERR)
            return
        try:
            os.makedirs(self._data_dir(), exist_ok=True)
        except OSError as exc:
            self._set_bus_state("数据目录不可写：" + str(exc), ERR)
            return
        token = self._ensure_local_token()
        if not token:
            self._set_bus_state("本机令牌未配置", ERR)
            return
        self.bus = Bus(base, token=token)
        self.token_edit.setText(token)
        self._invalidate_latency()
        self._set_bus_state("正在启动本机总线…", WARN)
        try:
            log_path = os.path.join(self._data_dir(), "总线运行日志.txt")
            self._bus_log = open(log_path, "ab")
            if frozen:
                command = [sys.executable, "--xiaomoxing-bus", str(port)]
            else:
                command = [sys.executable, service, str(port)]
            env = dict(os.environ)
            env["XIAOMOXING_DATA"] = self._data_dir()
            # Windows 重定向总线日志时避免 GBK 无法编码状态符号而退出。
            env["PYTHONIOENCODING"] = "utf-8:replace"
            self._bus_process = subprocess.Popen(
                command, cwd=self._data_dir(), env=env,
                stdout=self._bus_log, stderr=subprocess.STDOUT,
                start_new_session=(os.name != "nt"))
        except OSError as exc:
            self._set_bus_state("启动失败：" + str(exc), ERR)
            return
        self._bus_mode = "internal"
        QTimer.singleShot(700, lambda: self.refresh_status(quiet=False))

    def _ensure_local_token(self):
        path = self._config_path()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if not os.path.isfile(path):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"允许跨域": ["http://127.0.0.1", "http://localhost"],
                               "令牌": "", "日限默认": 5, "已签卡": []},
                              f, ensure_ascii=False, indent=2)
            with open(path, encoding="utf-8") as f:
                cfg = json.load(f)
            token = str(cfg.get("令牌", "")).strip()
            if token:
                return token
            token = secrets.token_urlsafe(24)
            cfg["令牌"] = token
            tmp = path + ".qt.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
            return token
        except Exception as exc:
            self.show_error("令牌配置", f"无法读取或生成本机令牌：{exc}")
            return ""

    def _auto_step(self):
        if self.train_running or not self.autoplay:
            self.auto_timer.stop()
            return
        self.step_once()

    def closeEvent(self, event):
        self._closing = True
        self.status_timer.stop()
        self.art_timer.stop()
        self.auto_timer.stop()
        self.latency_timer.stop()
        if hasattr(self, "group_share_knowledge"):
            self.settings.setValue(
                "group/share_knowledge", self.group_share_knowledge.isChecked())
            self.settings.setValue("group/web_tools", self.group_web_tools.isChecked())
        if hasattr(self, "train_python_edit"):
            self.settings.setValue("training/python", self.train_python_edit.text().strip())
            self.settings.setValue("training/base_model", self.train_model_edit.text().strip())
            self.settings.setValue("training/hf_endpoint", self.train_hf_endpoint.text().strip())
        self._save_workspace_layout()
        self.settings.sync()
        try:
            for app in getattr(self, "studio_apps", []):
                app_studio.stop(app["id"])
        except Exception:
            pass
        work_trace.set_sink(None)
        if getattr(self, "_group_starting", False):
            self._closing = True
            if getattr(self, "_source_sync_cancel", None):
                self._source_sync_cancel.cancel()
        if hasattr(self, "training_poll_timer"):
            self.training_poll_timer.stop()
        if getattr(self, "code_process", None) is not None and self.code_process.poll() is None:
            self._stop_dev_code()
            try:
                self.code_process.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                self._kill_dev_code_if_running()
                try:
                    self.code_process.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            if self.code_log_handle:
                self.code_log_handle.close()
                self.code_log_handle = None
        self.stop_notes()
        if hasattr(self, "browser"):
            self.browser.shutdown()
        self.train_stop.set()
        if self._group_cancel:
            self._group_stop_requested = True
            self._group_cancel.cancel()
        if not self.pool.waitForDone(5000):
            # 宁可让用户稍后再关，也不能在 QRunnable 信号仍排队时销毁窗口。
            QMessageBox.information(self, "请稍候", "后台请求仍在结束，请稍后再次关闭。")
            event.ignore()
            return
        training = getattr(self, "training_process", None)
        if training and training.poll() is None:
            run_path = getattr(self, "training_active_run", "") or self.training_current_run
            try:
                if run_path:
                    import local_training
                    local_training.stop(run_path)
                # 先让 worker 在 step 边界保存 adapter；超时再强制结束。
                training.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    training.terminate()
                    training.wait(timeout=3)
                except (OSError, subprocess.TimeoutExpired):
                    try:
                        training.kill()
                        training.wait(timeout=3)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
        if getattr(self, "training_log_handle", None):
            try:
                self.training_log_handle.close()
            except OSError:
                pass
            self.training_log_handle = None
        if self._bus_process and self._bus_process.poll() is None:
            self._bus_process.terminate()
            try:
                self._bus_process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._bus_process.kill()
                try:
                    self._bus_process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
        event.accept()


def main():
    if "--xiaomoxing-code" in sys.argv:
        # 冻结后 sys.executable 同时承担代码运行器；在 QApplication 前执行。
        index = sys.argv.index("--xiaomoxing-code")
        if index + 1 >= len(sys.argv):
            raise SystemExit("缺少待运行的 Python 脚本路径")
        script = sys.argv[index + 1]
        sys.argv = [script] + sys.argv[index + 2:]
        import runpy
        runpy.run_path(script, run_name="__main__")
        return
    if "--xiaomoxing-bus" in sys.argv:
        # PyInstaller 冻结后 sys.executable 是本程序，不是 Python。
        # 必须在创建 QApplication 前分派，否则子进程会再次打开前台。
        index = sys.argv.index("--xiaomoxing-bus")
        port = int(sys.argv[index + 1]) if index + 1 < len(sys.argv) else 8765
        import 接口总线服务 as bus_service
        bus_service.serve(port)
        return
    # WebEngine 要求在创建 QApplication 前共享 OpenGL 上下文。
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    app.setApplicationName("小模型 Qt 前台")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    font = QFont("Microsoft YaHei UI", 10)
    app.setFont(font)
    if "--v8" in sys.argv or os.environ.get("XIAOMOXING_V8") == "1":
        # V8 复合工作台（IDE+Agent）保留为高级入口；日常默认走简洁对话窗口。
        from workbench_v8 import Workbench
        win = Workbench(classic=None)
        win.show()
    else:
        win = MainWindow()
        win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
