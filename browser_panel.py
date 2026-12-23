# -*- coding: utf-8 -*-
"""Qt WebEngine 浏览器组件。

独立成模块，便于在缺少 WebEngine 的 Python/Qt 环境中给出明确提示，
而不影响 qt_app.py 的其他页面。这里不绕过登录、验证码或网站权限。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import QEvent, Qt, QUrl, Signal
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QProgressBar, QPushButton,
    QVBoxLayout, QWidget,
)

try:
    from PySide6.QtWebEngineCore import (
        QWebEnginePage, QWebEngineProfile, QWebEngineSettings,
    )
    from PySide6.QtWebEngineWidgets import QWebEngineView
    WEBENGINE_AVAILABLE = True
    WEBENGINE_ERROR = ""
except ImportError as exc:  # 可选增强；主窗口仍可启动
    WEBENGINE_AVAILABLE = False
    WEBENGINE_ERROR = f"{type(exc).__name__}: {exc}"
    QWebEnginePage = QWebEngineProfile = QWebEngineSettings = QWebEngineView = None

MAX_EXTRACT_CHARS = 18000


def browser_data_dir():
    override = os.environ.get("XIAOMOXING_BROWSER_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    if getattr(sys, "frozen", False) or os.environ.get("XIAOMOXING_DATA", "").strip():
        import runtime_paths
        return Path(runtime_paths.data_dir()) / "浏览器配置"
    return Path.home() / ".xiaomoxing" / "browser"


def normalize_url(text):
    text = str(text or "").strip()
    if not text:
        return "about:blank"
    if text.lower().startswith("about:blank"):
        return "about:blank"
    candidate = text if "://" in text else "https://" + text
    parsed = urlsplit(candidate)
    host = (parsed.hostname or "").lower()
    looks_like_host = bool(host) and (
        "." in host or host == "localhost" or ":" in text or
        host in ("127.0.0.1", "::1"))
    if parsed.scheme.lower() in ("http", "https", "file") and looks_like_host:
        return candidate
    if parsed.scheme.lower() == "file":
        return candidate
    # 含空格或不像主机名的输入交给搜索引擎。
    from urllib.parse import quote
    return "https://www.bing.com/search?q=" + quote(text)


class BrowserPage(QWebEnginePage if WEBENGINE_AVAILABLE else object):
    """限制网页权限；新窗口在当前视图打开，避免弹出失控浏览器窗口。"""

    def __init__(self, profile, parent=None):
        super().__init__(profile, parent)

    def createWindow(self, _type):
        return self

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):
        scheme = url.scheme().lower()
        if scheme in ("http", "https", "about"):
            return True
        # 不把网页导航到本地文件或未知自定义协议；data 子资源仍可加载。
        return not is_main_frame and scheme == "data"

    def featurePermissionRequested(self, url, feature):
        # 摄像头、麦克风、定位、通知等默认拒绝；用户仍可在网页内正常登录。
        try:
            self.setFeaturePermission(url, feature, QWebEnginePage.PermissionDeniedByUser)
        except Exception:
            pass


class BrowserPanel(QWidget):
    quoteRequested = Signal(str)
    statusMessage = Signal(str)

    EXTRACT_JS = r"""
(() => {
  const kind = __EXTRACT_KIND__;
  function clean(s) {
    return (s || '').replace(/\r/g, '').replace(/[\t ]+\n/g, '\n')
      .replace(/\n{3,}/g, '\n\n').trim();
  }
  let text = '';
  if (kind === 'selection') {
    text = window.getSelection ? String(window.getSelection().toString()) : '';
  } else {
    const root = document.querySelector('article') || document.querySelector('main') || document.body;
    if (root) {
      const clone = root.cloneNode(true);
      clone.querySelectorAll('script,style,noscript,template,svg,canvas,nav,footer,header')
        .forEach(n => n.remove());
      text = clone.innerText || clone.textContent || '';
    }
  }
  return JSON.stringify({
    title: document.title || '',
    url: location.href,
    text: clean(text).slice(0, 18000),
    chars: text.length
  });
})()
"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.profile = None
        self.view = None
        self.page = None
        self._extract_callback = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)
        if not WEBENGINE_AVAILABLE:
            message = QLabel(
                "当前 Python / PySide6 没有 Qt WebEngine，内嵌浏览器未启用。\n\n"
                "请使用 Python 3.10–3.13（或当前平台提供 WebEngine 的版本），"
                "安装完整依赖：python -m pip install -r requirements-qt.txt\n"
                "Linux 还需 Qt WebEngine 运行库；Windows/macOS 请使用官方 PySide6 轮子。\n\n"
                "其他群聊、训练和测量功能仍可使用，不会自动改用外部浏览器。\n"
                + WEBENGINE_ERROR)
            message.setWordWrap(True)
            message.setObjectName("Muted")
            message.setTextInteractionFlags(Qt.TextSelectableByMouse)
            root.addWidget(message)
            return

        data_dir = browser_data_dir()
        data_dir.mkdir(parents=True, exist_ok=True)
        self.profile = QWebEngineProfile("xiaomoxing-browser")
        self.profile.setPersistentStoragePath(str(data_dir / "storage"))
        self.profile.setCachePath(str(data_dir / "cache"))
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.AllowPersistentCookies)
        self.profile.setHttpUserAgent(
            self.profile.httpUserAgent() + " XiaoMoXingQt/1.0")
        self.page = BrowserPage(self.profile, self)
        self.view = QWebEngineView(self)
        self.view.setPage(self.page)
        settings = self.page.settings()
        settings.setAttribute(QWebEngineSettings.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.JavascriptCanOpenWindows, True)
        settings.setAttribute(QWebEngineSettings.AllowWindowActivationFromJavaScript, False)
        try:
            settings.setAttribute(QWebEngineSettings.FullScreenSupportEnabled, False)
        except AttributeError:
            pass

        nav = QHBoxLayout()
        self.back_btn = QPushButton("←")
        self.back_btn.setToolTip("后退")
        self.back_btn.clicked.connect(self.view.back)
        self.forward_btn = QPushButton("→")
        self.forward_btn.setToolTip("前进")
        self.forward_btn.clicked.connect(self.view.forward)
        self.reload_btn = QPushButton("刷新")
        self.reload_btn.clicked.connect(self.view.reload)
        self.home_btn = QPushButton("空白页")
        self.home_btn.clicked.connect(lambda: self.load_url("about:blank"))
        self.address = QLineEdit()
        self.address.setPlaceholderText("输入网址或搜索词，回车在内嵌浏览器打开")
        self.address.returnPressed.connect(self.navigate_address)
        self.go_btn = QPushButton("打开")
        self.go_btn.clicked.connect(self.navigate_address)
        for btn in (self.back_btn, self.forward_btn, self.reload_btn, self.home_btn):
            nav.addWidget(btn)
        nav.addWidget(self.address, 1)
        nav.addWidget(self.go_btn)
        root.addLayout(nav)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setMaximumHeight(5)
        self.progress.setTextVisible(False)
        self.progress.setValue(0)
        root.addWidget(self.progress)

        self.view.urlChanged.connect(self._url_changed)
        self.view.titleChanged.connect(self._title_changed)
        self.view.loadProgress.connect(self.progress.setValue)
        self.view.loadStarted.connect(lambda: self.statusMessage.emit("网页加载中…"))
        self.view.loadFinished.connect(self._load_finished)
        root.addWidget(self.view, 1)

        tools = QHBoxLayout()
        self.quote_selection_btn = QPushButton("引用选中文字到群聊")
        self.quote_selection_btn.clicked.connect(lambda: self.extract("selection", self._quote))
        self.quote_body_btn = QPushButton("引用正文到群聊")
        self.quote_body_btn.clicked.connect(lambda: self.extract("body", self._quote))
        self.link_btn = QPushButton("引用标题和链接")
        self.link_btn.clicked.connect(self.quote_link)
        for btn in (self.quote_selection_btn, self.quote_body_btn, self.link_btn):
            tools.addWidget(btn)
        tools.addStretch(1)
        root.addLayout(tools)
        self.status = QLabel("网页登录状态与缓存仅保存在本机 ~/.xiaomoxing/browser；"
                             "摄像头、麦克风、定位等权限默认拒绝。")
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.load_url("https://www.bing.com/")

    def load_url(self, text):
        if not self.view:
            return
        url = normalize_url(text)
        self.address.setText(url)
        self.view.setUrl(QUrl(url))

    def navigate_address(self):
        self.load_url(self.address.text())

    def _url_changed(self, url):
        if self.view and not self.address.hasFocus():
            self.address.setText(url.toString())
        self.back_btn.setEnabled(self.view.history().canGoBack())
        self.forward_btn.setEnabled(self.view.history().canGoForward())

    def _title_changed(self, title):
        self.statusMessage.emit(title or "网页")

    def _load_finished(self, ok):
        self.progress.setValue(100 if ok else 0)
        self.status.setText("加载完成" if ok else "网页加载失败；可检查网址、网络或网站证书。")
        self.statusMessage.emit("网页加载完成" if ok else "网页加载失败")
        self._url_changed(self.view.url())

    def extract(self, kind, callback):
        if not self.page:
            return
        self._extract_kind = kind
        self._extract_callback = callback
        script = self.EXTRACT_JS.replace(
            "__EXTRACT_KIND__", json.dumps(kind if kind == "selection" else "body"))
        self.page.runJavaScript(script, self._extracted)

    def _extracted(self, result):
        callback = self._extract_callback
        self._extract_callback = None
        if not callback:
            return
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except (ValueError, TypeError):
                result = None
        if not isinstance(result, dict):
            self.status.setText("无法读取网页内容（可能是空白页、受限页面或尚未加载完成）。")
            return
        callback(result)

    @staticmethod
    def format_quote(data, kind):
        title = str(data.get("title") or "未命名网页").strip()
        url = str(data.get("url") or "").strip()
        text = str(data.get("text") or "").strip()
        if kind == "selection" and not text:
            raise ValueError("网页中没有选中文字；请先在页面内选择一段文字。")
        if kind == "body" and not text:
            raise ValueError("没有提取到正文；可改为手动选中文字后引用。")
        if len(text) > MAX_EXTRACT_CHARS:
            text = text[:MAX_EXTRACT_CHARS] + "\n…[已截断]"
        if kind == "link":
            return f"【网页】{title}\n{url}"
        label = "网页选中文字" if kind == "selection" else "网页正文"
        return f"【{label}】{title}\n来源：{url}\n\n{text}"

    def _quote(self, data):
        kind = getattr(self, "_extract_kind", "body")
        try:
            text = self.format_quote(data, kind)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.quoteRequested.emit(text)
        self.status.setText("已引用到群聊输入框；请检查后发送，不会自动外发。")

    def quote_link(self):
        if not self.view:
            return
        self.quoteRequested.emit(
            f"【网页】{self.view.title() or '未命名网页'}\n{self.view.url().toString()}")

    def quote_selection(self):
        self._extract_kind = "selection"
        self.extract("selection", self._quote)

    def quote_body(self):
        self._extract_kind = "body"
        self.extract("body", self._quote)

    def shutdown(self):
        if getattr(self, "_shutdown_done", False):
            return
        self._shutdown_done = True
        if self.page:
            try:
                self.page.runJavaScript("window.stop();")
            except Exception:
                pass
        # 先解除 view 对 page 的持有，再按 page → profile 顺序释放，
        # 避免 “WebEnginePage still not deleted” 和残留渲染进程。
        if self.view:
            try:
                self.view.setPage(None)
            except Exception:
                pass
        if self.page:
            self.page.deleteLater()
            self.page = None
        if self.profile:
            self.profile.deleteLater()
            self.profile = None
        self.view = None
        app = QApplication.instance()
        if app is not None:
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()
