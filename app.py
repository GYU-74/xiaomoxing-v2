# -*- coding: utf-8 -*-
"""小模型 本地版 v2 · 桌面客户端
对接「接口总线服务.py」（默认 127.0.0.1:8765），仅标准库。
"""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from html.parser import HTMLParser
from tkinter import filedialog, messagebox, ttk

from bus import Bus, BusError
from 表情 import 面, 判面, 说明

BG = "#f4f6f8"
PANEL = "#ffffff"
INK = "#111827"
MUTED = "#6b7280"
ACCENT = "#0f766e"
ACCENT_DARK = "#0b5a54"
LINE = "#e5e7eb"
HAIR = "#eceff3"
TAB_BG = "#fafbfc"
OK = "#15803d"
ERR = "#b91c1c"
DEAD = "#c8c4ba"
SIDE = "#fbfcfd"
SIDE_HOVER = "#e6f0ed"
SIDE_TEXT = "#5f6b7a"
CHAT_BG = "#ffffff"
FONT = ("Microsoft YaHei UI", 10)
FONT_B = ("Microsoft YaHei UI", 10, "bold")
FONT_NUM = ("Consolas", 18, "bold")
FONT_MONO = ("Consolas", 9)
FONT_FACE = ("Microsoft YaHei UI", 14, "bold")     # 产物页：比正文大 4 号
FONT_FACE_SM = ("Microsoft YaHei UI", 13, "bold")  # 训练页：小一点

GEN_COLORS = ["#0f766e", "#b45309", "#6d28d9", "#be123c", "#1d4ed8",
              "#4d7c0f", "#0e7490", "#a21caf", "#78350f", "#374151"]

# 设置页「推荐」预设：常用学习/资料站，选中即用，不用手填
RECOMMEND_DOMAINS = ["baike.baidu.com", "zh.wikipedia.org", "www.gov.cn",
                     "developer.mozilla.org", "docs.python.org"]

# 工作区里的“模型”：同一套检索总线，不同入口/配色，便于并排分栏对照
MODELS = [
    {"名": "检索型", "号": "◉", "色": "#0f766e", "说明": "按句检索知识库"},
    {"名": "训练型", "号": "◈", "色": "#b45309", "说明": "偏向本次训练语料"},
    {"名": "融合型", "号": "◆", "色": "#6d28d9", "说明": "多来源混合"},
]
TEXT_EXT = (".md", ".txt", ".py", ".json", ".csv", ".html", ".htm")


def run_async(root, fn, on_ok=None, on_err=None):
    """后台线程执行 fn，结果回主线程。on_err 缺省弹错误框。"""
    q = queue.Queue()

    def work():
        try:
            q.put(("ok", fn()))
        except Exception as e:  # noqa: BLE001 界面层统一兜底
            q.put(("err", e))

    def poll():
        try:
            kind, val = q.get_nowait()
        except queue.Empty:
            root.after(80, poll)
            return
        if kind == "ok":
            if on_ok:
                on_ok(val)
        else:
            if on_err:
                on_err(val)
            elif "尚未新建模型" in str(val):
                messagebox.showinfo(
                    "还没有模型",
                    "现在还没有模型，所以查不到东西。\n\n"
                    "去左侧「训练」页：\n"
                    "1）选「新建模型再跑（重置）」\n"
                    "2）目标拍数填 200（先试试）\n"
                    "3）点「开始训练」\n\n"
                    "跑完再回来点「查记忆」，就有了。")
            else:
                messagebox.showerror("出错", str(val))

    threading.Thread(target=work, daemon=True).start()
    root.after(80, poll)


class CellCanvas(tk.Canvas):
    """细胞画布：坐标自适应，活胞实心、死胞灰圈，半径随权，颜色随代。"""

    def __init__(self, master, on_select=None):
        super().__init__(master, bg=PANEL, highlightthickness=1,
                         highlightbackground=LINE, cursor="crosshair")
        self.cells = []
        self.on_select = on_select
        self._dots = {}
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self._click)

    def set_cells(self, cells):
        self.cells = cells or []
        self.redraw()

    def redraw(self):
        self.delete("all")
        self._dots = {}
        w, h = self.winfo_width(), self.winfo_height()
        if w < 30 or h < 30:
            return
        if not self.cells:
            self.create_text(w / 2, h / 2, text="暂无数据\n先连接总线，再推进或新跑",
                             fill=MUTED, font=FONT, justify="center")
            return
        xs = [c.get("x", 0) for c in self.cells]
        ys = [c.get("y", 0) for c in self.cells]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        pad = 30
        sx = (w - 2 * pad) / (x1 - x0) if x1 > x0 else 1
        sy = (h - 2 * pad) / (y1 - y0) if y1 > y0 else 1
        s = min(sx, sy)
        if s <= 0:
            s = 1
        for c in self.cells:
            cx = pad + (c.get("x", 0) - x0) * s + (w - 2 * pad - (x1 - x0) * s) / 2
            cy = pad + (c.get("y", 0) - y0) * s + (h - 2 * pad - (y1 - y0) * s) / 2
            weight = c.get("w", 1) or 1
            r = max(4, min(16, 4 + 4 * weight))
            alive = c.get("alive", True)
            color = GEN_COLORS[(c.get("代", 0) or 0) % len(GEN_COLORS)] if alive else DEAD
            item = self.create_oval(cx - r, cy - r, cx + r, cy + r,
                                    fill=color if alive else "",
                                    outline=color, width=2)
            self._dots[item] = c
            self.create_text(cx, cy - r - 9, text=str(c.get("i", "?")),
                             fill=MUTED, font=("Consolas", 8))

    def _click(self, event):
        item = self.find_closest(event.x, event.y)
        if item and item[0] in self._dots and self.on_select:
            self.on_select(self._dots[item[0]])


class TrainWindow(tk.Toplevel):
    """后台训练：新跑或续训，分片推进，不阻塞主窗口。"""

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("后台训练")
        self.configure(bg=BG)
        self.geometry("640x560")
        self.stop_event = threading.Event()
        self.running = False

        frm = tk.Frame(self, bg=BG)
        frm.pack(fill="x", padx=16, pady=(16, 8))
        tk.Label(frm, text="目标拍数", bg=BG, fg=INK, font=FONT).grid(row=0, column=0, sticky="w")
        self.ticks = tk.StringVar(value="1200")
        ttk.Entry(frm, textvariable=self.ticks, width=10).grid(row=0, column=1, padx=(6, 16))
        tk.Label(frm, text="分片大小", bg=BG, fg=INK, font=FONT).grid(row=0, column=2, sticky="w")
        self.chunk = tk.StringVar(value="100")
        ttk.Combobox(frm, textvariable=self.chunk, width=6, state="readonly",
                     values=["10", "50", "100", "200"]).grid(row=0, column=3, padx=(6, 16))
        self.mode = tk.StringVar(value="续训")
        ttk.Radiobutton(frm, text="从当前状态续训", variable=self.mode,
                        value="续训").grid(row=1, column=0, columnspan=2, sticky="w", pady=8)
        ttk.Radiobutton(frm, text="新建模型再跑（重置）", variable=self.mode,
                        value="新跑").grid(row=1, column=2, columnspan=2, sticky="w", pady=8)

        btns = tk.Frame(self, bg=BG)
        btns.pack(fill="x", padx=16)
        self.start_btn = ttk.Button(btns, text="开始训练", command=self.start)
        self.start_btn.pack(side="left")
        self.stop_btn = ttk.Button(btns, text="停止", command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", padx=8)

        self.progress = ttk.Progressbar(self, mode="determinate")
        self.progress.pack(fill="x", padx=16, pady=(12, 4))
        self.stat = tk.Label(self, text="空闲", bg=BG, fg=MUTED, font=FONT, anchor="w")
        self.stat.pack(fill="x", padx=16)

        self.log = tk.Text(self, bg="#1e2227", fg="#d7e0e0", font=FONT_MONO,
                           state="disabled", wrap="none")
        self.log.pack(fill="both", expand=True, padx=16, pady=(10, 16))
        self.protocol("WM_DELETE_WINDOW", self._close)

    MAX_LOG_LINES = 300  # 界面日志只保留尾部，全文在落盘产物里

    def write(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        # 超出上限就裁掉最早的行，避免长跑把整个日志压在界面里
        lines = int(self.log.index("end-1c").split(".")[0])
        if lines > self.MAX_LOG_LINES:
            self.log.delete("1.0", "%d.0" % (lines - self.MAX_LOG_LINES))
        self.log.see("end")
        self.log.configure(state="disabled")

    def start(self):
        if self.running:
            return
        try:
            ticks = int(self.ticks.get())
            chunk = max(1, min(int(self.chunk.get()), 200))
            assert ticks > 0
        except (ValueError, AssertionError):
            messagebox.showwarning("参数", "拍数需为正整数", parent=self)
            return
        self.running = True
        self.stop_event.clear()
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.progress.configure(maximum=ticks, value=0)
        mode = self.mode.get()
        self.write("开始：%s，目标 %s 拍，分片 %s" % (mode, ticks, chunk))
        threading.Thread(target=self._loop, args=(ticks, chunk, mode),
                         daemon=True).start()

    def _loop(self, ticks, chunk, mode):
        done = 0
        try:
            if mode == "新跑":
                first = min(chunk, ticks)
                r = self.app.bus.new_run(first)  # 新跑与拍共用锁，单飞
                done = r.get("走了", first)
                self.after(0, lambda r=r, d=done: self._tick_ui(r, d, ticks))
            while done < ticks and not self.stop_event.is_set():
                n = min(chunk, ticks - done)
                r = self.app.bus.step(n)
                done += r.get("走了", n)
                self.after(0, lambda r=r, d=done: self._tick_ui(r, d, ticks))
            msg = "已停止" if self.stop_event.is_set() else "训练完成"
            self.after(0, lambda: self._finish(msg))
            if not self.stop_event.is_set():
                self._archive()
        except Exception as e:  # noqa: BLE001
            self.after(0, lambda e=e: self._finish("出错：" + str(e)))

    def _archive(self):
        """训练结束自动落盘到 输出/，使其出现在「运行记录」并可查日志/音符。"""
        def ok(r):
            name = r.get("目录", "?")
            self.write("已落盘：%s（%s 拍）" % (name, r.get("拍", "?")))
            if r.get("正本"):
                self.write("三件齐：%s（家档正本）+ %s（人读）+ 原 JSON 影子，指纹 %s"
                           % (r["正本"], r.get("人读", "总司令版.md"), r.get("指纹", "?")))
            elif r.get("错误"):
                self.write("转档未成：%s" % r["错误"])
            self.write("逐拍全文已归档，界面只留最近 %d 行；到「运行记录」页分页查看。"
                       % self.MAX_LOG_LINES)
            self.app.load_runs()

        def err(e):
            msg = str(e)
            if "未知路由" in msg or "404" in msg:
                self.write("落盘失败：服务端没有 /落盘 接口。\n"
                           "请用随附的《接口总线服务.py》替换原服务后重启。")
            else:
                self.write("落盘失败：" + msg)
        run_async(self.app.root, self.app.bus.archive, on_ok=ok, on_err=err)

    def _tick_ui(self, rec, done, ticks):
        if not self.running:
            return
        self.app._train_beat()   # 一片落地＝来料，训练页表情随即「喜」一下
        self.progress.configure(value=done)
        summary = rec.get("摘要") or {}
        self.stat.configure(text="已走 %s / %s 拍 · ev=%s" % (done, ticks, rec.get("ev", "?")))
        alive = summary.get("末活", summary.get("末活胞", "?"))
        total = summary.get("总胞", summary.get("总胞数", "?"))
        lib = summary.get("库", summary.get("反应次数", "?"))
        self.write("拍 %s：ev=%s 末活=%s 总胞=%s 库=%s" % (done, rec.get("ev"), alive, total, lib))
        self.app.refresh_status(quiet=True)

    def _finish(self, msg):
        self.running = False
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.stat.configure(text=msg)
        self.write(msg)
        self.app.refresh_status(quiet=True)

    def stop(self):
        self.stop_event.set()

    def _close(self):
        self.stop_event.set()
        self.destroy()


def send_text_to_foreground(text, press_enter=False):
    """把文字用 SendInput 打到当前前台窗口（仅 Windows）。返回 (ok, msg)。"""
    if sys.platform != "win32":
        return False, "自动输入只能在 Windows 上用"
    import ctypes
    from ctypes import wintypes

    uptr = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", uptr)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", uptr)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                    ("wParamH", wintypes.WORD)]

    class _U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    unicode_f, keyup = 0x0004, 0x0002
    seq = []
    for ch in text.replace("\r\n", " ").replace("\n", " ").replace("\r", " "):
        code = ord(ch)
        if code > 0xFFFF:      # 单次 SendInput 只送 16 位，生僻字先用 ? 占位
            code = 0x3F
        seq.append((code, 0))
        seq.append((code, keyup))
    if press_enter:
        seq.append((0x0D, 0))
        seq.append((0x0D, keyup))
    if not seq:
        return False, "没有可输入的内容"
    arr = (INPUT * len(seq))()
    for i, (code, flags) in enumerate(seq):
        arr[i].type = 1
        arr[i].ki = KEYBDINPUT(0, code, unicode_f | flags, 0, 0)
    user32 = ctypes.windll.user32
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    n = user32.SendInput(len(seq), arr, ctypes.sizeof(INPUT))
    if n != len(seq):
        return False, "系统只接收了 %d/%d 个按键" % (n, len(seq))
    return True, "已输入 %d 个字符" % len(text)


def copy_foreground_hotkeys():
    """对当前前台窗口发 Ctrl+C（仅 Windows），老师模式抓取用。"""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        u = ctypes.windll.user32
        u.keybd_event(0x11, 0, 0, 0)
        u.keybd_event(0x43, 0, 0, 0)
        u.keybd_event(0x43, 0, 2, 0)
        u.keybd_event(0x11, 0, 2, 0)
        return True
    except Exception:  # noqa: BLE001
        return False


class ChatColumn:
    """工作区里的一栏：一个会话 = 栏头 + 消息区 + 输入区。"""

    def __init__(self, app, parent, group, sess):
        self.app = app
        self.root = app.root
        self.group = group
        self.sess = sess
        self.sid = sess["id"]
        self.model_idx = int(sess.get("model", 0)) % len(MODELS)
        self.model = MODELS[self.model_idx]
        self.alive = True
        self.frame = tk.Frame(parent, bg=PANEL)
        self._last_w = 0
        self._reflow_job = None
        self._build()
        self.frame.after(60, self.render_history)
        self._bind_active(self.frame)

    # ---- 界面 ----
    def _build(self):
        hd = tk.Frame(self.frame, bg=PANEL)
        hd.pack(fill="x")
        icon = tk.Canvas(hd, width=24, height=24, bg=PANEL, highlightthickness=0)
        icon.pack(side="left", padx=(10, 6), pady=8)
        icon.create_oval(3, 3, 21, 21, fill=self.model["色"], outline="")
        icon.create_text(12, 12, text=self.model["号"], fill="#ffffff",
                         font=("Microsoft YaHei UI", 9, "bold"))
        tk.Label(hd, text=self.sess.get("name", "会话"), bg=PANEL, fg=INK,
                 font=FONT_B, anchor="w").pack(side="left", fill="x", expand=True)
        tk.Button(hd, text="✕", bg=PANEL, fg=MUTED, font=FONT, bd=0, padx=8,
                  cursor="hand2", activebackground="#f2f4f7", activeforeground=ERR,
                  highlightthickness=0,
                  command=lambda: self.app.close_column(self.sid)
                  ).pack(side="right")
        tk.Button(hd, text="−", bg=PANEL, fg=MUTED, font=FONT, bd=0, padx=6,
                  cursor="hand2", activebackground="#f2f4f7",
                  highlightthickness=0,
                  command=lambda: self.app.minimize_column(self.sid)
                  ).pack(side="right")
        tk.Button(hd, text="→ 投送", bg=PANEL, fg=ACCENT_DARK, font=FONT, bd=0,
                  padx=4, cursor="hand2", activebackground="#f2f4f7",
                  highlightthickness=0,
                  command=self.push_out).pack(side="right")
        tk.Frame(self.frame, bg=HAIR, height=1).pack(fill="x")

        tb = tk.Frame(self.frame, bg=PANEL)
        tb.pack(fill="x")
        self.btn_browser = tk.Button(
            tb, text="▣ 浏览器", bg=PANEL, fg=MUTED, font=FONT, bd=0, padx=8,
            pady=4, cursor="hand2", activebackground="#f2f4f7",
            highlightthickness=0,
            command=lambda: self.app.open_browser(self.sid))
        self.btn_browser.pack(side="left", padx=(8, 2))
        self.folder_btn = tk.Button(
            tb, text="▤ 文件夹", bg=PANEL, fg=MUTED, font=FONT, bd=0,
            padx=8, pady=4, cursor="hand2", activebackground="#f2f4f7",
            highlightthickness=0, command=self.mount_folder)
        self.folder_btn.pack(side="left")
        if self.sess.get("folder"):
            self.folder_btn.configure(text="▤ 已挂载")

        self.msg_body = tk.Frame(self.frame, bg=CHAT_BG)
        self.msg_body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(self.msg_body, bg=CHAT_BG, highlightthickness=0)
        sb = ttk.Scrollbar(self.msg_body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=CHAT_BG)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._on_resize)

        foot = tk.Frame(self.frame, bg=PANEL)
        foot.pack(fill="x")
        tk.Frame(foot, bg=HAIR, height=1).pack(fill="x", side="top")
        self.in_var = tk.StringVar()
        ibox = tk.Frame(foot, bg=PANEL, highlightthickness=1,
                        highlightbackground=HAIR)
        ibox.pack(side="left", fill="x", expand=True, padx=(8, 0), pady=8)
        self.entry = tk.Entry(ibox, textvariable=self.in_var, font=FONT, bd=0,
                              relief="flat", bg=PANEL, fg=INK,
                              insertbackground=INK, highlightthickness=0)
        self.entry.pack(fill="x", padx=8, pady=8)
        self.entry.bind("<Return>", lambda _e: self.send())
        self.entry.bind("<Control-Return>", lambda _e: self.send())
        self.entry.bind("<FocusIn>", lambda _e: self.app._set_active(self.sid))
        tk.Button(foot, text="发送", bg=ACCENT, fg="white", font=FONT_B, bd=0,
                  padx=16, pady=8, cursor="hand2", activebackground=ACCENT_DARK,
                  activeforeground="white", highlightthickness=0,
                  command=self.send).pack(side="left", padx=6, pady=8)

    def _bind_active(self, widget):
        widget.bind("<Button-1>",
                    lambda _e: self.app._set_active(self.sid), add="+")
        if not isinstance(widget, (tk.Text, ttk.Scrollbar)):
            widget.bind("<MouseWheel>", self._wheel, add="+")
        for child in widget.winfo_children():
            self._bind_active(child)

    def _on_resize(self, e):
        self.canvas.itemconfigure(self.win, width=e.width)
        if abs(e.width - self._last_w) < 30:
            return
        self._last_w = e.width
        if self._reflow_job:
            try:
                self.frame.after_cancel(self._reflow_job)
            except Exception:
                pass
        self._reflow_job = self.frame.after(260, self.render_history)

    def _wheel(self, e):
        self.canvas.yview_scroll(int(-e.delta / 120) or -1, "units")

    def focus_entry(self):
        self.entry.focus_set()

    # ---- 消息 ----
    def render_history(self):
        self._reflow_job = None
        if not self.alive:
            return
        for w in self.inner.winfo_children():
            w.destroy()
        msgs = self.sess.get("msgs") or []
        if not msgs:
            self._draw_bubble("小模型", "这是%s。直接在下面提问，答案按句从知识库检索。\n"
                              "点「▣ 浏览器」可以在这一栏里抓网页、读其他窗口的对话。"
                              % self.model["名"], "bot")
            return
        for m in msgs:
            self._draw_bubble(m.get("who", "小模型"), m.get("text", ""),
                              m.get("kind", "bot"))

    def add_bubble(self, who, text, kind, remember=True):
        if not self.alive:
            return
        if remember:
            self.sess.setdefault("msgs", []).append(
                {"who": who, "text": text, "kind": kind})
            self.app._save_ws()
        self._draw_bubble(who, text, kind)

    def _draw_bubble(self, who, text, kind):
        row = tk.Frame(self.inner, bg=CHAT_BG)
        row.pack(fill="x", padx=10, pady=5)
        width = self.canvas.winfo_width()
        if width < 100:          # 还没排版时给一个保守宽度，避免气泡溢出被裁
            width = 240
        width = max(150, width - 56)
        if kind == "me":
            bubble = tk.Frame(row, bg=ACCENT)
            bubble.pack(side="right")
            tk.Label(bubble, text=text, bg=ACCENT, fg="#ffffff", font=FONT,
                     wraplength=width, justify="left", padx=10, pady=7).pack()
        else:
            bubble = tk.Frame(row, bg="#f4f6f8")
            bubble.pack(side="left")
            tk.Label(bubble, text=text, bg="#f4f6f8", fg=INK, font=FONT,
                     wraplength=width, justify="left", padx=10, pady=7).pack()
        self.canvas.update_idletasks()
        self.canvas.yview_moveto(1.0)

    def _draw_src(self, text):
        if not self.alive:
            return
        row = tk.Frame(self.inner, bg=CHAT_BG)
        row.pack(fill="x", padx=12, pady=(0, 2))
        tk.Label(row, text=text, bg=CHAT_BG, fg=MUTED, font=FONT_MONO,
                 anchor="w", justify="left").pack(side="left")
        self.canvas.update_idletasks()
        self.canvas.yview_moveto(1.0)

    def send(self, text=None):
        text = (text if text is not None else self.in_var.get()).strip()
        if not text:
            return
        self.in_var.set("")
        self.app._set_active(self.sid)
        self.add_bubble("你", text, "me")

        def ok(r):
            self.add_bubble("小模型", r.get("答") or "", "bot")
            seen = set()
            for h in (r.get("命中") or [])[:3]:
                src = h.get("来源", "")
                if src and src not in seen:
                    seen.add(src)
                    self._draw_src("来源：" + src)

        def err(e):
            self.add_bubble("小模型", "发送失败：" + str(e), "bot")
        run_async(self.root, lambda: self.app.bus.chat(text), on_ok=ok, on_err=err)

    # ---- 挂载文件夹 ----
    def mount_folder(self):
        path = filedialog.askdirectory(title="选择要挂载的文件夹", parent=self.root)
        if not path:
            return
        self.sess["folder"] = path
        self.folder_btn.configure(text="▤ 已挂载")
        self.app._save_ws()
        if not messagebox.askyesno(
                "挂载文件夹",
                "把该文件夹里的文本材料投喂进知识库吗？\n"
                "（只收 .md/.txt/.py/.json/.csv/.html，最多 40 个）",
                parent=self.root):
            return
        files = []
        try:
            for name in sorted(os.listdir(path)):
                fp = os.path.join(path, name)
                if os.path.isfile(fp) and name.lower().endswith(TEXT_EXT):
                    files.append(fp)
                if len(files) >= 40:
                    break
        except Exception as e:  # noqa: BLE001
            messagebox.showwarning("读取文件夹失败", str(e), parent=self.root)
            return
        if not files:
            messagebox.showinfo("没有文本文件", "这个文件夹里没有可投喂的文本文件。",
                                parent=self.root)
            return

        def ok(r):
            messagebox.showinfo("已挂载", "文件夹已挂载，投喂新增 %d 件，清单 %s 件。"
                                % (len(r.get("新增") or []), r.get("清单件数")),
                                parent=self.root)
            self.app.load_kb()

        def err(e):
            messagebox.showerror("投喂失败", str(e), parent=self.root)
        run_async(self.root, lambda: self.app.bus.feed({"文件": files, "模态": "文"}),
                  on_ok=ok, on_err=err)

    # ---- 投送到其他窗口 ----
    def push_out(self):
        text = self.in_var.get().strip()
        if not text:
            for m in reversed(self.sess.get("msgs") or []):
                if m.get("kind") == "bot":
                    text = (m.get("text") or "").strip()
                    break
        if not text:
            messagebox.showinfo("投送", "输入框是空的，也没有可投送的回复。",
                                parent=self.root)
            return
        self.app.push_to_window(text)


UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


class _ArticleParser(HTMLParser):
    """极简正文抽取：去掉导航/脚本，优先 article/main。"""
    SKIP = {"script", "style", "noscript", "svg", "iframe", "canvas"}
    BLOCK = {"p", "div", "section", "article", "main", "br", "li", "tr",
             "h1", "h2", "h3", "h4", "blockquote", "pre"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.blocks = []
        self._buf = []
        self._skip = 0
        self._in_title = False
        self._kind = "p"
        self._main = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in self.SKIP:
            self._skip += 1
            return
        if tag == "title":
            self._in_title = True
        if tag in self.BLOCK:
            self._flush()
        if tag in ("article", "main"):
            self._main += 1
        if tag in self.BLOCK:
            if re.fullmatch(r"h[1-6]", tag):
                self._kind = tag
            elif tag == "li":
                self._kind = "li"
            elif tag == "blockquote":
                self._kind = "quote"
            else:
                self._kind = "p"

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self.SKIP:
            if self._skip:
                self._skip -= 1
            return
        if tag == "title":
            self._in_title = False
        if tag in self.BLOCK:
            self._flush()
        if tag in ("article", "main") and self._main:
            self._main -= 1

    def handle_data(self, data):
        if self._skip:
            return
        if self._in_title:
            self.title += data
            return
        text = re.sub(r"\s+", " ", data)
        if text.strip():
            self._buf.append(text)

    def _flush(self):
        text = "".join(self._buf).strip()
        self._buf = []
        if text:
            self.blocks.append((self._kind, text, self._main > 0))


def fetch_reader(url, timeout=20):
    """抓网页并抽成阅读模式：标题 + 段落块。纯标准库。"""
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(3_000_000)
        final = resp.geturl()
        head = raw[:4096].decode("ascii", "ignore")
        cs = resp.headers.get_content_charset()
        m = re.search(r'charset=["\']?([\w-]+)', head, re.I)
        if m:
            cs = m.group(1)
        cs = (cs or "utf-8").lower()
        try:
            html = raw.decode(cs, "replace")
        except LookupError:
            html = raw.decode("utf-8", "replace")
        if html.count("\ufffd") > 50:
            try:
                html = raw.decode("gb18030", "replace")
            except Exception:
                pass
    p = _ArticleParser()
    p.feed(html)
    blocks = p.blocks
    main = [b for b in blocks if b[2]]
    total = sum(len(b[1]) for b in blocks)
    if main and (sum(len(b[1]) for b in main) >= 100 or total < 500):
        blocks = main
    blocks = [b for b in blocks if len(b[1]) > 1][:900]
    title = p.title.strip()
    if not title:
        for k, t, _m in blocks:
            if k == "h1":
                title = t
                break
    if not title:
        title = urllib.parse.urlparse(final).netloc
    return {"网址": final, "标题": title, "块": blocks,
            "字符": sum(len(b[1]) for b in blocks)}


def find_edge():
    cands = []
    for env in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            cands.append(os.path.join(base, "Microsoft", "Edge",
                                      "Application", "msedge.exe"))
    for p in cands:
        if os.path.isfile(p):
            return p
    return None


class EdgeEmbed:
    """把 Edge 的 --app 窗口嵌进 Tk（仅 Windows，失败自动退回）。"""

    def __init__(self, parent):
        self.parent = parent
        self.proc = None
        self.hwnd = None
        self._profile = None
        self._job = None

    def open(self, url):
        if sys.platform != "win32":
            return False, "内嵌 Edge 仅 Windows 可用；请用「外置打开」"
        exe = find_edge()
        if not exe:
            return False, "没找到 Edge；请用「外置打开」"
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        self.close()
        old = set()
        enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND,
                                       wintypes.LPARAM)

        def collect(h, _lp):
            buf = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(h, buf, 128)
            if buf.value == "Chrome_WidgetWin_1":
                old.add(h)
            return True

        user32.EnumWindows(enum_proc(collect), 0)
        self._profile = tempfile.mkdtemp(prefix="xm_edge_")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.proc = subprocess.Popen([
            exe, "--app=" + url,
            "--user-data-dir=" + self._profile,
            "--no-first-run", "--no-default-browser-check",
            "--disable-features=msEdgeSidebarV2",
            "--window-size=1100,800",
        ], creationflags=flags)
        hwnd = None
        for _ in range(40):
            time.sleep(0.25)
            found = []

            def pick(h, _lp2):
                buf = ctypes.create_unicode_buffer(128)
                user32.GetClassNameW(h, buf, 128)
                if (buf.value == "Chrome_WidgetWin_1" and h not in old
                        and user32.IsWindowVisible(h)):
                    found.append(h)
                return True
            user32.EnumWindows(enum_proc(pick), 0)
            if found:
                hwnd = found[0]
                break
        if not hwnd:
            self.close()
            return False, "Edge 窗口没出现，已取消内嵌"
        try:
            self.parent.update_idletasks()
            pw = max(200, self.parent.winfo_width())
            ph = max(200, self.parent.winfo_height())
            gwl = -16
            ws_child, ws_cap = 0x40000000, 0x00C00000
            ws_thick, ws_min = 0x00040000, 0x00020000
            ws_max, ws_sys, ws_pop = 0x00010000, 0x00080000, 0x80000000
            style = user32.GetWindowLongW(hwnd, gwl)
            style = (style | ws_child) & ~(ws_cap | ws_thick | ws_min
                                           | ws_max | ws_sys | ws_pop)
            user32.SetWindowLongW(hwnd, gwl, style)
            user32.SetParent(hwnd, self.parent.winfo_id())
            user32.SetWindowPos(hwnd, 0, 0, 0, pw, ph,
                                0x0020 | 0x0004 | 0x0010)
            user32.ShowWindow(hwnd, 5)
            self.hwnd = hwnd
            self.parent.bind("<Configure>", self._resize)
            return True, "已在应用内嵌入 Edge（实验，可点标签正常上网）"
        except Exception as e:  # noqa: BLE001
            self.close()
            return False, "内嵌失败：" + str(e)

    def _resize(self, _e=None):
        if not self.hwnd:
            return
        if self._job:
            try:
                self.parent.after_cancel(self._job)
            except Exception:
                pass
        self._job = self.parent.after(120, self._do_resize)

    def _do_resize(self):
        self._job = None
        if not self.hwnd:
            return
        try:
            import ctypes
            self.parent.update_idletasks()
            ctypes.windll.user32.SetWindowPos(
                self.hwnd, 0, 0, 0,
                max(100, self.parent.winfo_width()),
                max(100, self.parent.winfo_height()),
                0x0004 | 0x0010)
        except Exception:
            pass

    def close(self):
        if self.hwnd and sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.user32.ShowWindow(self.hwnd, 0)
            except Exception:
                pass
        self.hwnd = None
        if self.proc:
            try:
                self.proc.terminate()
            except Exception:
                pass
            self.proc = None
        if self._profile:
            p, self._profile = self._profile, None
            threading.Thread(target=lambda: shutil.rmtree(p, ignore_errors=True),
                             daemon=True).start()


class BrowserPanel:
    """浏览器内容：阅读模式 / 外置浏览器 / 内嵌 Edge。可放进悬浮窗。"""

    def __init__(self, app, parent, floating=False):
        self.app = app
        self.root = app.root
        self.floating = floating
        self.frame = tk.Frame(parent, bg=PANEL)
        self._history = []
        self._hidx = -1
        self._url = ""
        self._page = None
        self.edge = EdgeEmbed(self.frame)
        self._build()

    def _build(self):
        if not self.floating:
            tk.Frame(self.frame, bg=HAIR, width=1).pack(side="left", fill="y")
        box = tk.Frame(self.frame, bg=PANEL)
        box.pack(side="left", fill="both", expand=True)

        head = tk.Frame(box, bg=PANEL, cursor="fleur")
        self.head = head
        head.pack(fill="x", padx=10, pady=(8, 4))
        self.title_lbl = tk.Label(head, text="浏览器", bg=PANEL, fg=INK,
                                  font=FONT_B, cursor="fleur")
        self.title_lbl.pack(side="left")
        self.mode_lbl = tk.Label(head, text="阅读模式", bg="#eef7f5",
                                 fg=ACCENT_DARK,
                                 font=("Microsoft YaHei UI", 8),
                                 padx=6, pady=1)
        self.mode_lbl.pack(side="left", padx=8)
        tk.Button(head, text="✕", bg=PANEL, fg=MUTED, font=FONT, bd=0, padx=6,
                  cursor="hand2", activebackground="#f2f4f7",
                  highlightthickness=0,
                  command=self.app.close_browser_panel).pack(side="right")

        nav = tk.Frame(box, bg=PANEL)
        nav.pack(fill="x", padx=10)
        flat = dict(bg=PANEL, fg=MUTED, font=FONT, bd=0, padx=5,
                    cursor="hand2", activebackground="#f2f4f7",
                    highlightthickness=0)
        tk.Button(nav, text="←", command=self.back, **flat).pack(side="left")
        tk.Button(nav, text="→", command=self.forward, **flat).pack(side="left")
        tk.Button(nav, text="⟳", command=self.reload, **flat
                  ).pack(side="left", padx=(0, 5))
        self.url_var = tk.StringVar()
        self.url_entry = tk.Entry(nav, textvariable=self.url_var, font=FONT,
                                  bd=0, relief="flat", bg=PANEL, fg=INK,
                                  insertbackground=INK,
                                  highlightthickness=1,
                                  highlightbackground=HAIR)
        self.url_entry.pack(side="left", fill="x", expand=True, ipady=5)
        self.url_entry.bind("<Return>", lambda _e: self.go())
        tk.Button(nav, text="阅读", command=self.go, bg=ACCENT, fg="white",
                  font=("Microsoft YaHei UI", 9, "bold"), bd=0, padx=10,
                  pady=3, cursor="hand2", activebackground=ACCENT_DARK,
                  activeforeground="white", highlightthickness=0
                  ).pack(side="left", padx=(5, 0))

        tools = tk.Frame(box, bg=PANEL)
        tools.pack(fill="x", padx=10, pady=(5, 0))
        small = dict(bg="#f4f6f8", fg=INK,
                     font=("Microsoft YaHei UI", 8), bd=0, padx=7, pady=3,
                     cursor="hand2", activebackground="#e9eef1",
                     highlightthickness=0)
        tk.Button(tools, text="外置打开", command=self.open_external,
                  **small).pack(side="left")
        tk.Button(tools, text="内嵌 Edge", command=self.embed_edge,
                  **small).pack(side="left", padx=(4, 0))
        tk.Button(tools, text="读他窗", command=self.read_clipboard,
                  **small).pack(side="left", padx=(4, 0))
        tk.Button(tools, text="存入知识库", command=self.to_kb,
                  **small).pack(side="left", padx=(4, 0))

        self.status = tk.Label(
            box, text="粘贴网址，点「阅读」；要完整网页就点「外置打开」或「内嵌 Edge」。",
            bg=PANEL, fg=MUTED, font=("Microsoft YaHei UI", 8), anchor="w",
            justify="left", wraplength=320)
        self.status.pack(fill="x", padx=10, pady=(5, 0))

        body = tk.Frame(box, bg=PANEL)
        body.pack(fill="both", expand=True, padx=(10, 0), pady=(5, 8))
        self.text = tk.Text(body, bg=PANEL, fg=INK, relief="flat", wrap="word",
                            bd=0, highlightthickness=0, padx=4, pady=4,
                            font=FONT, cursor="arrow", insertwidth=0)
        sb = ttk.Scrollbar(body, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("h1", font=("Microsoft YaHei UI", 15, "bold"),
                                spacing1=6, spacing3=8)
        self.text.tag_configure("h2", font=("Microsoft YaHei UI", 12, "bold"),
                                spacing1=10, spacing3=5)
        self.text.tag_configure("h3", font=("Microsoft YaHei UI", 11, "bold"),
                                spacing1=8, spacing3=4)
        self.text.tag_configure("p", font=("Microsoft YaHei UI", 10),
                                spacing1=2, spacing3=6, rmargin=12)
        self.text.tag_configure("li", font=("Microsoft YaHei UI", 10),
                                lmargin1=14, lmargin2=22, spacing3=4)
        self.text.tag_configure("quote",
                                font=("Microsoft YaHei UI", 10, "italic"),
                                foreground=MUTED, lmargin1=16, lmargin2=16,
                                spacing3=6)
        self.text.tag_configure("meta", font=("Microsoft YaHei UI", 8),
                                foreground=MUTED, spacing3=10)
        self.text.bind("<Key>", self._block_keys)

    def _block_keys(self, e):
        if (e.state & 0x4) and e.keysym.lower() in ("c", "a"):
            return
        if e.keysym in ("Up", "Down", "Left", "Right", "Prior", "Next",
                        "Home", "End"):
            return
        return "break"

    def status_msg(self, text, ok=True):
        self.status.configure(text=text, fg=OK if ok else ERR)

    def go(self, url=None, remember=True):
        url = (url or self.url_var.get()).strip()
        if not url:
            self.status_msg("先填网址", ok=False)
            return
        if not re.match(r"^https?://", url, re.I):
            url = "https://" + url
            self.url_var.set(url)
        self.app.ensure_browser()
        self.status_msg("读取中…")

        def ok(page):
            self._page = page
            self._url = page["网址"]
            self.url_var.set(self._url)
            if remember:
                self._history = self._history[:self._hidx + 1]
                self._history.append(self._url)
                self._hidx = len(self._history) - 1
            self._render(page)
            self.status_msg("已载入：%s · %d 字"
                            % (page["标题"], page["字符"]))

        def err(e):
            self.status_msg("打不开：" + str(e), ok=False)
        run_async(self.root, lambda: fetch_reader(url), on_ok=ok, on_err=err)

    def _render(self, page):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", page["标题"] + "\n", "h1")
        self.text.insert("end", "%s　·　%d 字\n\n"
                         % (page["网址"], page["字符"]), "meta")
        for kind, txt, _m in page["块"]:
            tag = kind if kind in ("h1", "h2", "h3", "li", "quote") else "p"
            prefix = "• " if kind == "li" else ""
            self.text.insert("end", prefix + txt + "\n", tag)
        self.text.see("1.0")

    def _cur_url(self):
        url = (self._url or self.url_var.get()).strip()
        if url and not re.match(r"^https?://", url, re.I):
            url = "https://" + url
        return url

    def back(self):
        if self._hidx > 0:
            self._hidx -= 1
            self.go(self._history[self._hidx], remember=False)

    def forward(self):
        if 0 <= self._hidx < len(self._history) - 1:
            self._hidx += 1
            self.go(self._history[self._hidx], remember=False)

    def reload(self):
        if self._cur_url():
            self.go(self._cur_url(), remember=False)

    def open_external(self):
        url = self._cur_url()
        if not url:
            self.status_msg("先填网址", ok=False)
            return
        webbrowser.open(url)
        self.status_msg("已在系统浏览器打开")

    def embed_edge(self):
        url = self._cur_url()
        if not url:
            self.status_msg("先填网址", ok=False)
            return
        ok, msg = self.edge.open(url)
        self.mode_lbl.configure(text="内嵌 Edge" if ok else "阅读模式")
        self.status_msg(msg, ok=ok)

    def read_clipboard(self):
        try:
            text = self.root.clipboard_get().strip()
        except Exception:
            self.status_msg("剪贴板里没有文字", ok=False)
            return
        if not text:
            self.status_msg("剪贴板里没有文字", ok=False)
            return
        col = self.app._active_column()
        if not col:
            self.status_msg("先打开一个会话，再读他窗对话", ok=False)
            return
        col.in_var.set(text)
        col.entry.icursor("end")
        col.focus_entry()
        self.status_msg("已读入 %d 字到当前对话输入框" % len(text))

    def to_kb(self):
        if self._page:
            text = self._page["标题"] + "\n" + "\n".join(
                b[1] for b in self._page["块"])
        else:
            try:
                text = self.root.clipboard_get()
            except Exception:
                self.status_msg("还没有网页，剪贴板也是空的", ok=False)
                return
        if len(text.strip()) < 10:
            self.status_msg("内容太短", ok=False)
            return
        self.app.feed_text(text, self.status_msg)

    def close(self):
        self.edge.close()


class GroupChat:
    """群聊圆桌：本地检索自动答，外部 AI 手动引入，可把本轮回灌知识库。"""

    def __init__(self, app):
        self.app = app
        self.root = app.root
        self.win = tk.Toplevel(self.root)
        self.win.title("群聊 · 圆桌")
        self.win.configure(bg=BG)
        self.win.geometry("660x640")
        self.win.minsize(520, 460)
        self.win.transient(self.root)
        self.win.protocol("WM_DELETE_WINDOW", self.hide)
        self.win.withdraw()
        self.state = app.ws.setdefault("群聊", {})
        self.msgs = self.state.setdefault("msgs", [])
        self.busy = False
        self.goal_var = tk.StringVar(value=self.state.get("goal", ""))
        self.auto_public = tk.BooleanVar(
            value=bool(self.state.get("auto_public", True)))
        self._build()
        self.render()
        geo = self.state.get("geo") or {}
        if geo:
            try:
                self.win.geometry("+%d+%d" % (int(geo["x"]), int(geo["y"])))
            except Exception:
                pass

    def _build(self):
        head = tk.Frame(self.win, bg=PANEL)
        head.pack(fill="x")
        tk.Label(head, text="群聊 · 圆桌", bg=PANEL, fg=INK,
                 font=("Microsoft YaHei UI", 13, "bold")
                 ).pack(side="left", padx=(14, 8), pady=10)
        tk.Label(head, text="老师出题 · 小模型作答 · 老师批改",
                 bg=PANEL, fg=MUTED,
                 font=("Microsoft YaHei UI", 8)).pack(side="left")
        tk.Button(head, text="清空", bg=PANEL, fg=MUTED, font=FONT, bd=0,
                  padx=6, cursor="hand2", activebackground="#f2f4f7",
                  highlightthickness=0, command=self.clear
                  ).pack(side="right", padx=(0, 12))
        tk.Button(head, text="引入外部 AI", bg=ACCENT, fg="white",
                  font=("Microsoft YaHei UI", 9, "bold"), bd=0, padx=9,
                  pady=3, cursor="hand2", activebackground=ACCENT_DARK,
                  activeforeground="white", highlightthickness=0,
                  command=self.import_external
                  ).pack(side="right", padx=(0, 6))
        tk.Frame(self.win, bg=HAIR, height=1).pack(fill="x")

        tp = tk.Frame(self.win, bg=PANEL)
        tp.pack(fill="x")
        r0 = tk.Frame(tp, bg=PANEL)
        r0.pack(fill="x", padx=10, pady=(8, 4))
        tk.Label(r0, text="老师模式", bg=PANEL, fg=INK,
                 font=("Microsoft YaHei UI", 9, "bold")).pack(side="left")
        tk.Label(r0, text="目标", bg=PANEL, fg=MUTED,
                 font=("Microsoft YaHei UI", 8)).pack(side="left", padx=(8, 4))
        self.goal_entry = tk.Entry(
            r0, textvariable=self.goal_var, font=FONT, relief="flat",
            bd=0, bg="white", fg=INK, insertbackground=INK,
            highlightthickness=1, highlightbackground="#cfd6dd",
            highlightcolor=ACCENT)
        self.goal_entry.pack(side="left", fill="x", expand=True,
                             padx=(0, 6), ipady=4)
        self.goal_entry.bind("<FocusOut>", lambda _e: self._save_goal())
        tsmall = dict(bg=PANEL, fg=ACCENT_DARK,
                      font=("Microsoft YaHei UI", 9), bd=0, padx=8, pady=3,
                      cursor="hand2", activebackground="#e9eef1",
                      highlightthickness=0)
        tk.Button(r0, text="老师提问", command=self.teacher_ask,
                  **tsmall).pack(side="left")
        r1 = tk.Frame(tp, bg=PANEL)
        r1.pack(fill="x", padx=10, pady=(0, 2))
        tk.Button(r1, text="抓回复", command=self.grab_teacher,
                  **tsmall).pack(side="left")
        tk.Button(r1, text="小模型作答 / 改进", command=self.model_answer,
                  **tsmall).pack(side="left", padx=(4, 0))
        tk.Button(r1, text="请批改", command=self.teacher_critique,
                  **tsmall).pack(side="left", padx=(4, 0))
        tk.Button(r1, text="通过入库", command=self.approve,
                  **tsmall).pack(side="left", padx=(4, 0))
        r2 = tk.Frame(tp, bg=PANEL)
        r2.pack(fill="x", padx=10, pady=(0, 8))
        ttk.Checkbutton(r2, text="老师内容自动进公共记忆",
                        variable=self.auto_public,
                        command=self._save_public_opt
                        ).pack(side="left")
        tk.Label(r2, text="流程：提问 → 抓回复 → 作答 → 批改 → 入库",
                 bg=PANEL, fg=MUTED,
                 font=("Microsoft YaHei UI", 8)).pack(side="right")
        tk.Frame(self.win, bg=HAIR, height=1).pack(fill="x")

        body = tk.Frame(self.win, bg=PANEL)
        body.pack(fill="both", expand=True)
        self.text = tk.Text(body, bg=PANEL, fg=INK, relief="flat",
                            wrap="word", bd=0, highlightthickness=0,
                            padx=8, pady=8, font=FONT, cursor="arrow",
                            insertwidth=0, height=8, width=60)
        sb = ttk.Scrollbar(body, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("who_me",
                                font=("Microsoft YaHei UI", 9, "bold"),
                                foreground="#4b5563", spacing1=8)
        self.text.tag_configure("who_local",
                                font=("Microsoft YaHei UI", 9, "bold"),
                                foreground=ACCENT, spacing1=8)
        self.text.tag_configure("who_ext",
                                font=("Microsoft YaHei UI", 9, "bold"),
                                foreground="#b45309", spacing1=8)
        self.text.tag_configure("body", font=FONT, lmargin1=8, lmargin2=8,
                                spacing3=3)
        self.text.tag_configure("sys", font=("Microsoft YaHei UI", 9),
                                foreground=MUTED, lmargin1=8, lmargin2=8,
                                spacing1=6, spacing3=6)
        self.text.bind("<Key>", self._block_keys)

        self.status = tk.Label(self.win, text="", bg=PANEL, fg=MUTED,
                               font=("Microsoft YaHei UI", 8), anchor="w")
        self.status.pack(fill="x", padx=12, pady=(4, 0))
        foot = tk.Frame(self.win, bg=PANEL)
        foot.pack(fill="x", padx=10, pady=(4, 10))
        tk.Frame(foot, bg=HAIR, height=1).pack(fill="x", side="top")
        self.in_var = tk.StringVar()
        ibox = tk.Frame(foot, bg=PANEL, highlightthickness=1,
                        highlightbackground=HAIR)
        ibox.pack(side="left", fill="x", expand=True, pady=(8, 0))
        self.entry = tk.Entry(ibox, textvariable=self.in_var, font=FONT,
                              bd=0, relief="flat", bg=PANEL, fg=INK,
                              insertbackground=INK, highlightthickness=0)
        self.entry.pack(fill="x", padx=8, pady=8)
        self.entry.bind("<Return>", lambda _e: self.send())
        self.entry.bind("<Control-Return>", lambda _e: self.send())
        self.send_btn = tk.Button(
            foot, text="发送", bg=ACCENT, fg="white", font=FONT_B, bd=0,
            padx=14, pady=6, cursor="hand2", activebackground=ACCENT_DARK,
            activeforeground="white", highlightthickness=0,
            command=self.send)
        self.send_btn.pack(side="left", padx=(6, 0), pady=(8, 0))

    def _block_keys(self, e):
        if (e.state & 0x4) and e.keysym.lower() in ("c", "a"):
            return
        if e.keysym in ("Up", "Down", "Left", "Right", "Prior", "Next",
                        "Home", "End"):
            return
        return "break"

    def status_msg(self, text, ok=True):
        self.status.configure(text=text, fg=OK if ok else ERR)

    def _add(self, who, text, kind):
        self.msgs.append({"who": who, "text": text, "kind": kind})
        self.app._save_ws()
        self.render()

    def render(self):
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not self.msgs:
            t.insert("end",
                     "这里是群聊圆桌，也是老师模式。\n"
                     "1. 上面填目标，点「老师提问」，提示词会自动复制，"
                     "粘到浏览器 AI。\n"
                     "2. AI 回复后，点「抓老师回复」，3 秒内选中回答文字，"
                     "自动复制回来。\n"
                     "3. 点「小模型作答 / 改进」，再「请老师批改」，循环。\n"
                     "4. 「通过并入库」把最终结果存公共记忆；"
                     "小模型草稿只在本群聊。\n"
                     "说明：回灌是加知识，不是改权重，也不是自学习。\n", "sys")
        for m in self.msgs:
            who = m.get("who", "")
            kind = m.get("kind", "me")
            tag = {"me": "who_me", "local": "who_local",
                   "ext": "who_ext"}.get(kind, "who_me")
            t.insert("end", who + "\n", tag)
            t.insert("end", m.get("text", "") + "\n", "body")
        t.see("end")

    def send(self):
        if self.busy:
            return
        text = self.in_var.get().strip()
        if not text:
            return
        self.in_var.set("")
        self._add("你", text, "me")
        self.busy = True
        self.send_btn.configure(state="disabled")
        self.status_msg("本地检索思考中…")

        def ok(r):
            ans = (r.get("答") or "").strip() or "（没有检索到相关内容）"
            self._add("小模型", ans, "local")
            self.status_msg("小模型已回答")
            self._done()

        def err(e):
            self.status_msg("本地检索失败：" + str(e), ok=False)
            self._done()
        run_async(self.root, lambda: self.app.bus.chat(text),
                  on_ok=ok, on_err=err)

    def _done(self):
        self.busy = False
        try:
            self.send_btn.configure(state="normal")
        except Exception:
            pass

    def import_external(self):
        try:
            text = self.root.clipboard_get().strip()
        except Exception:
            text = ""
        if not text:
            self.status_msg("剪贴板里没有文字", ok=False)
            return
        self._ingest_teacher("外部 AI", text)

    def _save_public_opt(self):
        self.state["auto_public"] = bool(self.auto_public.get())
        self.app._save_ws()

    def _save_goal(self):
        g = self.goal_var.get().strip()
        if g:
            self.state["goal"] = g
            self.app._save_ws()

    def _goal(self):
        g = self.goal_var.get().strip()
        if g:
            self.state["goal"] = g
            self.app._save_ws()
            return g
        for m in reversed(self.msgs):
            if m.get("kind") == "me":
                return (m.get("text") or "").strip()
        return ""

    def _last(self, kind):
        for i in range(len(self.msgs) - 1, -1, -1):
            if self.msgs[i].get("kind") == kind:
                return i, self.msgs[i]
        return -1, None

    def _copy_prompt(self, text, msg):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.status_msg(msg)
        except Exception as e:  # noqa: BLE001
            self.status_msg("复制失败：" + str(e), ok=False)

    def teacher_ask(self):
        goal = self._goal()
        if not goal:
            self.status_msg("先填目标，或在输入框发一句话开头", ok=False)
            return
        prompt = ("你是老师。我的目标是：%s。\n"
                  "请先向我提出 3 个引导问题，帮我一步步完成目标。"
                  "只提问，不要直接给答案。" % goal)
        self._copy_prompt(
            prompt, "已复制老师提示词：粘到浏览器 AI，拿到回复后点「抓老师回复」")

    def teacher_critique(self):
        goal = self._goal()
        _ti, teacher = self._last("ext")
        _li, local = self._last("local")
        if not teacher or not local:
            self.status_msg("先有老师要求和小模型回答，再请老师批改", ok=False)
            return
        prompt = ("你是老师。目标：%s\n你的要求：%s\n小模型的回答：%s\n"
                  "请指出问题并给出具体改进要求，不要直接重写答案。"
                  % (goal, teacher["text"], local["text"]))
        self._copy_prompt(
            prompt, "已复制批改提示词：粘到浏览器 AI，拿到批改后点「抓老师回复」")

    def grab_teacher(self):
        var = getattr(self.app, "grab_front", None)
        if var is None or not var.get():
            if not messagebox.askyesno(
                    "允许自动抓取",
                    "「抓老师回复」需要打开「允许从其他窗口抓取」。\n\n"
                    "只会在 3 秒倒计时后，对前台窗口发 Ctrl+A / Ctrl+C；"
                    "不会点网页按钮，也不会替你登录。",
                    parent=self.win):
                return
            if var is not None:
                var.set(True)
            self.app._save_local_settings()
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append("")
        except Exception:
            pass
        self.status_msg("3 秒内用鼠标选中老师回答的文字…")
        self.win.withdraw()
        self.app.root.withdraw()
        self.root.after(3000, self._grab_now)

    def _grab_now(self):
        copy_foreground_hotkeys()
        self.root.after(600, self._finish_grab)

    def _finish_grab(self):
        try:
            self.app.root.deiconify()
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
        except Exception:
            pass
        try:
            text = self.root.clipboard_get().strip()
        except Exception:
            text = ""
        if not text:
            self.status_msg("没抓到文字：倒计时里先用鼠标选中老师回答，再试一次",
                            ok=False)
            return
        self._ingest_teacher("老师 AI", text)

    def _ingest_teacher(self, who, text):
        self._add(who, text, "ext")
        if self.auto_public.get() and len(text.strip()) >= 10:
            self.status_msg("已抓 %d 字，正在存公共记忆…" % len(text))

            def on_status(msg, ok=True):
                self.status_msg(msg + "（公共记忆；小模型的回答只在本群聊）", ok)
            self.app.feed_text("老师：" + text, on_status)
        else:
            self.status_msg("已引入 %s %d 字" % (who, len(text)))

    def model_answer(self):
        if self.busy:
            return
        goal = self._goal()
        ti, teacher = self._last("ext")
        li, prev = self._last("local")
        if not teacher and not goal:
            self.status_msg("先写目标，或抓一段老师要求", ok=False)
            return
        if teacher:
            if prev and li < ti:
                q = ("目标：%s\n老师批改：%s\n上一版回答：%s\n"
                     "请按老师要求改进，只给改进后的回答。"
                     % (goal, teacher["text"], prev["text"]))
            else:
                q = ("目标：%s\n老师要求：%s\n请给出你的回答。"
                     % (goal, teacher["text"]))
        else:
            q = goal
        self.busy = True
        self.send_btn.configure(state="disabled")
        self.status_msg("小模型作答中…")

        def ok(r):
            ans = (r.get("答") or "").strip() or "（没有检索到相关内容）"
            self._add("小模型", ans, "local")
            self._done()
            self.status_msg("小模型已回答；可点「请老师批改」")

        def err(e):
            self._done()
            self.status_msg("小模型失败：" + str(e), ok=False)
        run_async(self.root, lambda: self.app.bus.chat(q),
                  on_ok=ok, on_err=err)

    def approve(self):
        goal = self._goal()
        _ti, teacher = self._last("ext")
        _li, local = self._last("local")
        if not local:
            self.status_msg("还没有小模型的回答", ok=False)
            return
        parts = ["目标：" + (goal or "（未填）")]
        if teacher:
            parts.append("老师：" + teacher["text"])
        parts.append("最终回答：" + local["text"])
        text = "\n\n".join(parts)
        self.status_msg("正在存入公共记忆…")

        def on_status(msg, ok=True):
            self.status_msg(msg + "（公共记忆；小模型草稿仍在本群聊）", ok)
        self.app.feed_text(text, on_status)

    def clear(self):
        if not self.msgs:
            return
        if not messagebox.askyesno("清空群聊", "清空这个群聊窗口里的记录？",
                                   parent=self.win):
            return
        self.msgs.clear()
        self.app._save_ws()
        self.render()
        self.status_msg("已清空")

    def _save_geo(self):
        if not self.win.winfo_viewable():
            return
        self.state["geo"] = {"x": self.win.winfo_x(),
                             "y": self.win.winfo_y()}
        self.app._save_ws()

    def show(self):
        self.win.deiconify()
        self.win.lift()
        try:
            self.win.focus_force()
            self.entry.focus_set()
        except Exception:
            pass

    def hide(self):
        self._save_geo()
        self.win.withdraw()

    def destroy(self):
        self._save_geo()
        self.win.destroy()


class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("小模型 · 本地版 v2 · 工作区")
        self.root.geometry("1360x860")
        self.root.minsize(1080, 660)
        self.root.configure(bg=BG)
        self.bus = Bus()
        self.addr = tk.StringVar(value=self.bus.base)
        self.autoplay = False
        self._auto_job = None
        self.train_win = None
        self._bus_thread = None
        self._bus_server = None     # 同进程总线 server，stop_bus 时 shutdown
        self._art_last = 0          # 产物增量末序
        self._art_cards = []        # 产物卡片（新→旧）
        self._art_busy = False
        self._art_wait = 0          # 等拍：距上次拿到新产物的轮询次数
        self._art_arrival = None    # 上次来料的时刻（monotonic），用于 2 秒「喜」窗口
        self._art_baseline = True   # 首次/重置后的整批拉取只当底数，不算新料
        # 工作区：群（母层）/ 会话（子层）/ 分栏 / 本地设置
        self.data_dir = self._pick_data_dir()
        self.ws = self._load_ws()
        self._cols = {}
        self._open = []
        self._tab_order = []
        self._active = None
        self._save_job = None
        self._rendering = False
        self._even_pending = False
        self._tree_visible = bool(self.ws.get("设置", {}).get("会话栏", True))
        # 训练页表情：等拍按秒走，来料（开跑/后台分片落地）那一拍显示「喜」
        self._train_wait = 0
        self._train_active_prev = False
        self._style()
        self._tabs()
        self.refresh_status(quiet=True)
        # 启动即自动拉起总线（同进程），用户双击就能用，不必手动点
        self.root.after(200, self.start_bus)
        self.root.after(1500, self._art_tick)
        self.root.after(1000, self._face_tick)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self):
        try:
            self._remember_browser_geo()
        except Exception:
            pass
        try:
            if getattr(self, "group_chat", None):
                self.group_chat.destroy()
        except Exception:
            pass
        try:
            self.browser_panel.close()
        except Exception:
            pass
        self._save_ws_now()
        self.root.destroy()

    # ---------- 界面骨架 ----------
    def _style(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("TButton", font=FONT, padding=(12, 6))
        st.configure("Accent.TButton", background=ACCENT, foreground="white")
        st.map("Accent.TButton", background=[("active", ACCENT_DARK)])
        st.configure("TNotebook", background=BG)
        st.configure("TNotebook.Tab", font=FONT, padding=(14, 7))
        st.configure("Switch.TCheckbutton", font=("Microsoft YaHei UI", 11, "bold"))
        st.configure("Treeview", font=FONT, rowheight=26, background=PANEL,
                     fieldbackground=PANEL, borderwidth=0, relief="flat")
        st.configure("Treeview.Heading", font=FONT_B)
        st.map("Treeview", background=[("selected", "#dcefe9")],
               foreground=[("selected", ACCENT_DARK)])
        st.configure("TProgressbar", background=ACCENT)

    def _apply_addr(self):
        self.bus = Bus(self.addr.get().strip())
        self.refresh_all()

    # ---------- 启动总线 ----------
    def _service_path(self):
        """源式所在目录里的 接口总线服务.py；打包后从解压目录取。"""
        import os
        if getattr(sys, "frozen", False):
            p = os.path.join(getattr(sys, "_MEIPASS", ""), "接口总线服务.py")
            return p if os.path.isfile(p) else None
        return self._find_service()

    def _find_service(self):
        import os
        cands = []
        env = os.environ.get("XIAOMOXING_DIR")
        if env:
            cands.append(env)
        here = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False)
                                               else __file__))
        cands += [os.getcwd(), os.path.join(os.getcwd(), "小模型_本地版_v2"),
                  here, os.path.join(here, "小模型_本地版_v2"),
                  # exe 在 dist/ 下时，模型包在上一级
                  os.path.dirname(here),
                  os.path.join(os.path.dirname(here), "小模型_本地版_v2")]
        for d in cands:
            p = os.path.join(d, "接口总线服务.py")
            if os.path.isfile(p):
                return p
        return None

    # ============================================================
    # 总线状态机（v3 · 枚举，一状态一按钮一颜色，无歧义）
    # ============================================================
    BUS_STOPPED  = ("#d1d5db", MUTED,              "▶  启动总线",       ACCENT, False, None)
    BUS_BOOTING  = ("#d97706", "#b45309",           "■  取消启动",       "#b91c1c", True,  "internal")
    BUS_RUNNING  = ("#15803d", "#15803d",           "■  停止总线",       "#b91c1c", True,  "internal")
    BUS_EXTERNAL = ("#1d4ed8", "#1d4ed8",           "✕  外部总线（关不掉）", "#9ca3af", False, "external")
    BUS_FAILED   = ("#b91c1c", "#b91c1c",           "▶  重试",           ACCENT, False, None)
    BUS_OFFLINE  = ("#6b7280", "#6b7280",           "▶  启动总线",       ACCENT, False, None)

    def _bus_set(self, state, label):
        """统一入口：颜色 + 连接文字 + 按钮文字 + 按钮 enable/disable。
        一个状态一个语义，无 amber 身兼两事这种坑。"""
        dot_color, fg, btn_text, btn_bg, btn_enable, _mode = state
        self._dot.itemconfigure(self._dot_dot, fill=dot_color)
        self.conn.configure(text=label, fg=fg)
        self._bus_toggle_btn.configure(
            text=btn_text, bg=btn_bg,
            state=("normal" if btn_enable else "disabled"),
            activebackground=("#991b1b" if btn_bg == "#b91c1c" else ACCENT_DARK))
        self._bus_mode = _mode   # "internal" / "external" / None

    # ---------- 启动/停止 ----------
    def start_bus(self):
        """同进程后台线程起总线。三分支：已启动/外部总线/自己拉起。"""
        import importlib.util, urllib.parse
        if self._bus_thread and self._bus_thread.is_alive():
            self._bus_set(self.BUS_RUNNING, "已运行")
            return
        path = self._service_path()
        if not path:
            self._bus_set(self.BUS_FAILED, "未找到 接口总线服务.py")
            messagebox.showinfo(
                "没找到服务文件",
                "把 接口总线服务.py 和本客户端放同一目录。")
            return
        try: port = urllib.parse.urlparse(self.addr.get().strip()).port or 8765
        except ValueError: port = 8765

        self._bus_set(self.BUS_BOOTING, "启动中…")

        def run():
            import socket
            # 分支 A：外部总线已在跑
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.6):
                    self._bus_mode = "external"   # 同步设
                    self._safe_after(0, lambda: self._bus_set(self.BUS_EXTERNAL, "外部总线"))
                    self._safe_after(0, lambda: self.refresh_status(quiet=True))
                    return
            except OSError: pass
            # 分支 B：自己拉起
            try:
                spec = importlib.util.spec_from_file_location("bus_service", path)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                srv = mod.ThreadingHTTPServer(("127.0.0.1", port), mod.H)
                self._bus_server = srv
                self._bus_mode = "internal"   # 同步设，不再等 after 回调
                self._safe_after(0, lambda: self._bus_set(self.BUS_RUNNING, "运行中"))
                srv.serve_forever()
            except OSError as e:
                if getattr(e, "errno", None) not in (48, 98, 10048):
                    self._safe_after(0, lambda e=e: self._bus_failed(e))
                else:
                    self._safe_after(0, lambda: self._bus_set(self.BUS_EXTERNAL, "外部总线"))
            except Exception as e:
                self._safe_after(0, lambda e=e: self._bus_failed(e))

        self._bus_server = None
        self._bus_thread = threading.Thread(target=run, daemon=True)
        self._bus_thread.start()
        # 修跨线程 after 不生效：后台线程只设变量，主线程轮询后调状态回调
        self.root.after(80, self._poll_bus_ready)

    def _poll_bus_ready(self):
        """主线程轮询后台状态——后台线程只负责设 _bus_server / _bus_mode，
        跨线程 root.after 在当前环境里不生效，所以用主线程轮询代替。"""
        t = getattr(self, '_bus_thread', None)
        mode = getattr(self, '_bus_mode', None)
        if mode == 'internal' and self._bus_server is not None:
            # 内部总线就绪
            self._bus_set(self.BUS_RUNNING, "运行中")
            self.refresh_status(quiet=True)
        elif mode == 'external':
            self._bus_set(self.BUS_EXTERNAL, "外部总线")
            self.refresh_status(quiet=True)
        elif mode is None and t and not t.is_alive():
            # 后台线程已退出但 mode 还是 None → 启动失败
            self._bus_set(self.BUS_FAILED, "启动失败")
        else:
            # 还没就绪，继续轮询（最多 30 秒）
            self.root.after(80, self._poll_bus_ready)

    def stop_bus(self):
        """只对 internal 总线 shutdown；external 关不掉，灰按钮。"""
        self._bus_stopping = True   # 阻止并发 refresh_status 覆盖状态
        if self._bus_mode == "internal" and self._bus_server is not None:
            try: self._bus_server.shutdown()
            except Exception: pass
            self._bus_server = None
        self._bus_mode = None
        self._bus_set(self.BUS_STOPPED, "已停止")
        self.root.after(500, lambda: setattr(self, '_bus_stopping', False))

    # ---------- 防抖开关 ----------
    def test_bus(self):
        """测 /状态。修硬伤：加 _bus_guard 防抖，不再并发。"""
        if getattr(self, "_bus_guard", threading.Lock()).acquire(blocking=False):
            try:
                self._bus_set(self.BUS_BOOTING, "测试中…")
                def ok(_s):
                    self._bus_set(self.BUS_RUNNING, "连接正常")
                    self.refresh_status(quiet=True)
                def err(e):
                    self._bus_set(self.BUS_FAILED, "连接失败")
                    self.conn.configure(text="连接失败：%s" % str(e)[:40], fg="#b91c1c")
                run_async(self.root, self.bus.status, on_ok=ok, on_err=err)
            finally:
                self.root.after(300, lambda: getattr(self, "_bus_guard", threading.Lock()).release())

    def refresh_all(self):
        """总刷新：加防抖，不再连点乱跳。"""
        if getattr(self, "_refresh_guard", threading.Lock()).acquire(blocking=False):
            try:
                self._bus_toggle_btn.configure(state="disabled")
                self.bus = Bus(self.addr.get().strip())
                self.refresh_status()
                self.load_runs()
                self._art_tick(reset=True)
            finally:
                self.root.after(400, lambda: (
                    getattr(self, "_refresh_guard", threading.Lock()).release(),
                    self._bus_toggle_btn.configure(state="normal" if self._bus_mode != "external" else "disabled")))

    def _toggle_bus(self):
        """大开关：查模式——internal 且 running → 停；其他 → 启。"""
        if getattr(self, "_bus_mode", None) == "internal":
            self.stop_bus()
        else:
            self.start_bus()

    def _safe_after(self, ms, fn):
        try:
            if self.root.winfo_exists(): self.root.after(ms, fn)
        except Exception: pass

    def _bus_failed(self, e):
        self._bus_set(self.BUS_FAILED, "启动失败")
        messagebox.showerror("总线启动失败", "%s: %s" % (type(e).__name__, e))

    def _tabs(self):
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True)

        # 浅色侧边栏：平时是对话，点「训练」才进训练页
        side = tk.Frame(body, bg=SIDE, width=188)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Frame(body, bg=HAIR, width=1).pack(side="left", fill="y")

        brand = tk.Frame(side, bg=SIDE)
        brand.pack(fill="x", padx=20, pady=(22, 16))
        tk.Label(brand, text="小模型", bg=SIDE, fg=INK,
                 font=("Microsoft YaHei UI", 17, "bold")).pack(anchor="w")
        tk.Label(brand, text="本地版 v2 · 工作区", bg=SIDE, fg=SIDE_TEXT,
                 font=FONT).pack(anchor="w")

        nav = tk.Frame(side, bg=SIDE)
        nav.pack(fill="x", pady=4)
        self.content = tk.Frame(body, bg=BG)
        self.content.pack(side="left", fill="both", expand=True)

        names = ["对话", "训练", "记忆 / 借阅", "运行记录", "产物", "投喂材料", "设置"]
        self.pages = {}
        self._nav_btns = {}
        for key in names:
            self.pages[key] = tk.Frame(self.content, bg=BG)
            b = tk.Button(nav, text=key, bg=SIDE, fg=SIDE_TEXT, font=FONT, bd=0,
                          anchor="w", padx=22, pady=12,
                          activebackground=SIDE_HOVER, activeforeground=ACCENT_DARK,
                          cursor="hand2", highlightthickness=0,
                          command=lambda k=key: self.show_page(k))
            b.pack(fill="x")
            self._nav_btns[key] = b

        # ========== 总线控制面板（常驻侧边栏底部） ==========
        foot = tk.Frame(side, bg=SIDE)
        foot.pack(side="bottom", fill="x", padx=14, pady=12)
        bus_panel = tk.Frame(foot, bg=PANEL, highlightthickness=1,
                             highlightbackground=HAIR)
        bus_panel.pack(fill="x")
        # 顶部：标题 + 状态灯
        head = tk.Frame(bus_panel, bg=PANEL)
        head.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(head, text="总线", bg=PANEL, fg=INK,
                 font=FONT_B).pack(side="left")
        # 状态指示灯：红/黄/绿/灰圆点
        self._dot = tk.Canvas(head, width=12, height=12, bg=PANEL,
                              highlightthickness=0)
        self._dot.pack(side="right")
        self._dot_dot = self._dot.create_oval(2, 2, 10, 10, fill="#d1d5db", outline="")
        self.conn = tk.Label(head, text="未连接", bg=PANEL, fg=MUTED, font=FONT)
        self.conn.pack(side="right", padx=(0, 6))
        # 四格实时指标（含测量层：延迟）
        metric_row = tk.Frame(bus_panel, bg=PANEL)
        metric_row.pack(fill="x", padx=8, pady=(6, 2))
        self._bus_metrics = {}
        METRIC_DEFS = [("ev", "拍号", False), ("末活", "活胞", False),
                       ("库", "记忆", False), ("延迟", "p95ms", True)]
        for k, label, clickable in METRIC_DEFS:
            cell = tk.Frame(metric_row, bg=PANEL, cursor="hand2" if clickable else "")
            cell.pack(side="left", expand=True, fill="x", padx=1)
            num = tk.Label(cell, text="—", bg=PANEL, fg=INK,
                           font=("Consolas", 11, "bold"), anchor="center")
            num.pack(fill="x")
            tk.Label(cell, text=label, bg=PANEL, fg=MUTED,
                     font=("Microsoft YaHei UI", 8), anchor="center").pack(fill="x")
            self._bus_metrics[k] = num
            if clickable:
                # 测量层格子：点一下弹详细延迟统计表
                for w in (cell, num):
                    w.bind("<Button-1>", lambda _e: self._open_latency_window())
        # 大开关按钮
        self._bus_toggle_btn = tk.Button(
            bus_panel, text="▶  启动总线", bg=ACCENT, fg="white",
            font=("Microsoft YaHei UI", 10, "bold"), bd=0,
            activebackground=ACCENT_DARK, activeforeground="white",
            cursor="hand2", highlightthickness=0,
            command=self._toggle_bus)
        self._bus_toggle_btn.pack(fill="x", padx=10, pady=(6, 4))
        # 地址行
        addr_row = tk.Frame(bus_panel, bg=PANEL)
        addr_row.pack(fill="x", padx=10, pady=(2, 4))
        tk.Entry(addr_row, textvariable=self.addr, font=("Consolas", 9),
                 bg="#f9fafb", fg=INK, bd=1, relief="solid",
                 highlightthickness=1, highlightbackground=HAIR,
                 highlightcolor=ACCENT, width=20).pack(side="left", fill="x", expand=True)
        ttk.Button(addr_row, text="试", width=3,
                   command=self.test_bus).pack(side="left", padx=(4, 0))
        # 底部刷新
        tk.Button(bus_panel, text="↻  刷新全部状态", bg=PANEL, fg=MUTED,
                  font=("Microsoft YaHei UI", 9), bd=0, anchor="w",
                  padx=10, pady=4, cursor="hand2",
                  activebackground="#f2f4f7", activeforeground=ACCENT_DARK,
                  highlightthickness=0,
                  command=self.refresh_all).pack(fill="x", pady=(2, 6))

        self.chat_tab = self.pages["对话"]
        self.main_tab = self.pages["训练"]
        self.query_tab = self.pages["记忆 / 借阅"]
        self.runs_tab = self.pages["运行记录"]
        self.artifacts_tab = self.pages["产物"]
        self.feed_tab = self.pages["投喂材料"]
        self.set_tab = self.pages["设置"]

        self._build_chat(self.chat_tab)
        self._build_main()
        self._build_query()
        self._build_runs()
        self._build_artifacts()
        self._build_feed()
        self._build_settings()
        self.show_page("对话")

    def show_page(self, key):
        for k, f in self.pages.items():
            if k == key:
                if key == "对话":
                    f.pack(fill="both", expand=True)
                else:
                    f.pack(fill="both", expand=True, padx=16, pady=14)
            else:
                f.pack_forget()
        for k, b in self._nav_btns.items():
            if k == key:
                b.configure(bg=SIDE_HOVER, fg=ACCENT_DARK,
                            font=("Microsoft YaHei UI", 10, "bold"),
                            activebackground=SIDE_HOVER,
                            activeforeground=ACCENT_DARK)
            else:
                b.configure(bg=SIDE, fg=SIDE_TEXT, font=FONT,
                            activebackground=SIDE_HOVER,
                            activeforeground=ACCENT_DARK)

    # ---------- 对话页：工作区（群 / 会话 / 分栏） ----------
    def _build_chat(self, parent):
        head = tk.Frame(parent, bg=PANEL)
        head.pack(fill="x")
        tk.Button(head, text="☰", bg=PANEL, fg=INK,
                  font=("Microsoft YaHei UI", 13), bd=0, padx=10,
                  cursor="hand2", activebackground="#f2f4f7",
                  highlightthickness=0, command=self._toggle_tree
                  ).pack(side="left", padx=(10, 2), pady=5)
        self.tab_strip = tk.Frame(head, bg=TAB_BG)
        self.tab_strip.pack(side="left", fill="x", expand=True,
                            padx=(2, 8), pady=(2, 0))
        tk.Button(head, text="快捷键", bg=PANEL, fg=MUTED, font=FONT, bd=0,
                  padx=7, cursor="hand2", activebackground="#f2f4f7",
                  highlightthickness=0, command=self._shortcut_help
                  ).pack(side="right", padx=(0, 4), pady=5)
        tk.Button(head, text="说明书", bg=PANEL, fg=ACCENT_DARK, font=FONT,
                  bd=0, padx=7, cursor="hand2",
                  activebackground="#f2f4f7", highlightthickness=0,
                  command=self._open_manual
                  ).pack(side="right", padx=(0, 4), pady=5)
        tk.Button(head, text="◎ 群聊", bg=PANEL, fg=ACCENT_DARK, font=FONT,
                  bd=0, padx=7, cursor="hand2",
                  activebackground="#f2f4f7", highlightthickness=0,
                  command=self._open_group_chat
                  ).pack(side="right", padx=(0, 4), pady=5)
        self.new_model_btn = tk.Button(
            head, text="＋ 新建模型", bg=ACCENT, fg="white", font=FONT_B, bd=0,
            padx=12, pady=5, cursor="hand2", activebackground=ACCENT_DARK,
            activeforeground="white", highlightthickness=0,
            command=self._new_model_menu)
        self.new_model_btn.pack(side="right", padx=(0, 6), pady=5)
        tk.Button(head, text="＋ 新建分组", bg=PANEL, fg=INK, font=FONT, bd=0,
                  padx=9, pady=5, cursor="hand2", activebackground="#f2f4f7",
                  highlightthickness=0, command=self._new_group
                  ).pack(side="right", padx=(0, 6), pady=5)
        tk.Button(head, text="▣ 浏览器", bg=PANEL, fg=INK, font=FONT, bd=0,
                  padx=9, pady=5, cursor="hand2", activebackground="#f2f4f7",
                  highlightthickness=0, command=self._active_browser
                  ).pack(side="right", padx=(0, 6), pady=5)
        tk.Frame(head, bg=HAIR, height=1).pack(side="bottom", fill="x")

        body = tk.Frame(parent, bg=BG)
        body.pack(fill="both", expand=True)
        self.chat_pane = tk.PanedWindow(body, orient="horizontal", sashwidth=6,
                                        bg=BG, bd=0, opaqueresize=True)
        self.chat_pane.pack(fill="both", expand=True, padx=8, pady=(6, 8))

        self.chat_side = tk.Frame(self.chat_pane, bg=TAB_BG)
        self.chat_pane.add(self.chat_side, minsize=180, width=220,
                           stretch="never")
        tk.Frame(self.chat_side, bg=HAIR, width=1).pack(side="right", fill="y")
        sbar = tk.Frame(self.chat_side, bg=TAB_BG)
        sbar.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(sbar, text="分组 / 对话", bg=TAB_BG, fg=INK,
                 font=FONT_B).pack(side="left")
        tk.Label(sbar, text="点击打开", bg=TAB_BG, fg=MUTED,
                 font=("Microsoft YaHei UI", 8)).pack(side="right")

        nbar = tk.Frame(self.chat_side, bg=TAB_BG)
        nbar.pack(fill="x", padx=10, pady=(0, 4))
        tk.Button(nbar, text="＋ 新建对话", bg=ACCENT, fg="white",
                  font=("Microsoft YaHei UI", 9, "bold"), bd=0, pady=4,
                  cursor="hand2", activebackground=ACCENT_DARK,
                  activeforeground="white", highlightthickness=0,
                  command=lambda: self._new_session(0)).pack(fill="x")
        nbar2 = tk.Frame(self.chat_side, bg=TAB_BG)
        nbar2.pack(fill="x", padx=10, pady=(0, 6))
        ghost = dict(bg=TAB_BG, fg=MUTED, font=("Microsoft YaHei UI", 8),
                     bd=0, padx=0, pady=2, cursor="hand2",
                     activebackground=TAB_BG, activeforeground=ACCENT_DARK,
                     highlightthickness=0)
        tk.Button(nbar2, text="＋ 新建分组", command=self._new_group,
                  **ghost).pack(side="left")
        tk.Button(nbar2, text="◉ 新建模型", command=self._new_model_menu,
                  **ghost).pack(side="right")
        tk.Button(self.chat_side, text="◎ 群聊圆桌", bg=TAB_BG,
                  fg=ACCENT_DARK, font=("Microsoft YaHei UI", 8), bd=0,
                  pady=2, cursor="hand2", activebackground=TAB_BG,
                  activeforeground=ACCENT_DARK, highlightthickness=0,
                  command=self._open_group_chat
                  ).pack(fill="x", padx=10, pady=(0, 6))

        self.ws_tree = ttk.Treeview(self.chat_side, show="tree", selectmode="browse")
        vs = ttk.Scrollbar(self.chat_side, orient="vertical",
                           command=self.ws_tree.yview)
        self.ws_tree.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y")
        self.ws_tree.pack(side="left", fill="both", expand=True,
                          padx=(8, 0), pady=(0, 8))
        self.ws_tree.tag_configure("group", font=FONT_B, foreground=INK)
        for i, md in enumerate(MODELS):
            self.ws_tree.tag_configure("m%d" % i, foreground=md["色"])
        self.ws_tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        tk.Label(self.chat_side, bg=TAB_BG, fg=MUTED,
                 font=("Microsoft YaHei UI", 8), justify="left", anchor="w",
                 text="Ctrl+N 新建对话 · Ctrl+Shift+N 新建分组\n"
                      "Ctrl+B 浏览器 · Ctrl+Enter 发送\n"
                      "Ctrl+W 关栏 · Ctrl+M 收起 · Ctrl+L 会话栏"
                 ).pack(fill="x", padx=12, pady=(0, 10))

        center = tk.Frame(self.chat_pane, bg=BG)
        self.chat_right = center
        self.chat_pane.add(center, minsize=420, stretch="always")
        self.col_pane = tk.PanedWindow(center, orient="horizontal", sashwidth=6,
                                       bg=BG, bd=0, opaqueresize=True)
        self.col_pane.bind("<Configure>", self._on_col_configure)
        self.empty = tk.Frame(center, bg=BG)
        tk.Label(self.empty, text="＋", bg=BG, fg="#cbd5e1",
                 font=("Microsoft YaHei UI", 44, "bold")).pack(pady=(70, 0))
        self.empty_title = tk.Label(self.empty, text="还没有打开的对话", bg=BG,
                                    fg=INK, font=FONT_B)
        self.empty_title.pack()
        self.empty_desc = tk.Label(self.empty, text="点左侧对话打开，或点「新建对话」",
                                   bg=BG, fg=MUTED, font=FONT)
        self.empty_desc.pack(pady=4)
        tk.Button(self.empty, text="◉ 新建模型", bg=ACCENT, fg="white",
                  font=FONT_B, bd=0, padx=18, pady=8, cursor="hand2",
                  activebackground=ACCENT_DARK, activeforeground="white",
                  highlightthickness=0, command=self._new_model_menu
                  ).pack(pady=(10, 2))
        tk.Button(self.empty, text="＋ 新建对话", bg=BG, fg=ACCENT_DARK,
                  font=FONT, bd=0, padx=10, pady=4, cursor="hand2",
                  activebackground="#eef4f2", highlightthickness=0,
                  command=lambda: self._new_session(0)).pack(pady=(0, 8))

        self._build_browser_window()

        self._refresh_empty()
        self._render_tabs()
        if not self._tree_visible:
            self.chat_pane.forget(self.chat_side)

        self._bind_chat_keys()
        self._render_tree()
        if not self._open and self.ws["groups"]:
            first = (self.ws["groups"][0]["sessions"] or [None])[0]
            if first:
                self.open_session(first["id"])

    # ---- 工作区数据 ----
    def _pick_data_dir(self):
        base = os.path.dirname(os.path.abspath(
            sys.executable if getattr(sys, "frozen", False) else __file__))
        probe = os.path.join(base, ".write_test")
        try:
            with open(probe, "w", encoding="utf-8") as f:
                f.write("1")
            os.remove(probe)
            return base
        except Exception:  # noqa: BLE001
            d = os.path.join(os.path.expanduser("~"), ".小模型")
            try:
                os.makedirs(d, exist_ok=True)
            except Exception:
                pass
            return d

    def _ws_path(self):
        return os.path.join(self.data_dir, "工作区.json")

    def _nid(self):
        return uuid.uuid4().hex[:8]

    def _default_ws(self):
        gid, sid = self._nid(), self._nid()
        return {"groups": [{"id": gid, "name": "默认分组", "sessions": [
                    {"id": sid, "name": "检索型 1", "model": 0,
                     "folder": "", "msgs": []}]}],
                "active_group": gid,
                "设置": {"自动输入": False, "回车": True, "会话栏": True}}

    def _load_ws(self):
        try:
            with open(self._ws_path(), encoding="utf-8") as f:
                ws = json.load(f)
            if not ws.get("groups"):
                return self._default_ws()
            for g in ws["groups"]:
                g.setdefault("sessions", [])
                for s in g["sessions"]:
                    s.setdefault("msgs", [])
                    s.setdefault("folder", "")
                    s.setdefault("model", 0)
            ws.setdefault("设置", {"自动输入": False, "回车": True, "会话栏": True})
            ws["设置"].setdefault("会话栏", True)
            ws.setdefault("active_group", ws["groups"][0]["id"])
            return ws
        except Exception:  # noqa: BLE001
            return self._default_ws()

    def _save_ws(self):
        if self._save_job:
            try:
                self.root.after_cancel(self._save_job)
            except Exception:
                pass
        self._save_job = self.root.after(500, self._save_ws_now)

    def _save_ws_now(self):
        self._save_job = None
        try:
            with open(self._ws_path(), "w", encoding="utf-8") as f:
                json.dump(self.ws, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def _find_session(self, sid):
        for g in self.ws["groups"]:
            for s in g["sessions"]:
                if s["id"] == sid:
                    return g, s
        return None, None

    # ---- 群 / 会话 ----
    def _new_group(self):
        from tkinter import simpledialog
        name = simpledialog.askstring(
            "新建分组", "分组名：", initialvalue="分组 %d" % (len(self.ws["groups"]) + 1),
            parent=self.root)
        if not name or not name.strip():
            return
        gid, sid = self._nid(), self._nid()
        self.ws["groups"].append({"id": gid, "name": name.strip(), "sessions": [
            {"id": sid, "name": "检索型 1", "model": 0, "folder": "", "msgs": []}]})
        self.ws["active_group"] = gid
        self._render_tree()
        self.open_session(sid)
        self._save_ws()

    def _new_session(self, model_idx=0):
        g = None
        for x in self.ws["groups"]:
            if x["id"] == self.ws.get("active_group"):
                g = x
                break
        if g is None and self.ws["groups"]:
            g = self.ws["groups"][0]
        if g is None:
            self._new_group()
            return
        m = MODELS[model_idx % len(MODELS)]
        n = sum(1 for s in g["sessions"]
                if int(s.get("model", 0)) == model_idx) + 1
        sid = self._nid()
        g["sessions"].append({"id": sid, "name": "%s %d" % (m["名"], n),
                              "model": model_idx, "folder": "", "msgs": []})
        self.ws["active_group"] = g["id"]
        self._render_tree()
        self.open_session(sid)
        self._save_ws()

    def _new_model_menu(self):
        m = tk.Menu(self.root, tearoff=0)
        for i, md in enumerate(MODELS):
            m.add_command(label="%s  %s（%s）" % (md["号"], md["名"], md["说明"]),
                          command=lambda i=i: self._new_session(i))
        try:
            m.tk_popup(self.new_model_btn.winfo_rootx(),
                       self.new_model_btn.winfo_rooty()
                       + self.new_model_btn.winfo_height())
        finally:
            m.grab_release()

    # ---- 会话树 ----
    def _render_tree(self):
        self._rendering = True
        try:
            self.ws_tree.delete(*self.ws_tree.get_children())
            for g in self.ws["groups"]:
                gid = "g:" + g["id"]
                self.ws_tree.insert("", "end", iid=gid, text="▤  " + g["name"],
                                    open=True, tags=("group",))
                for s in g["sessions"]:
                    idx = int(s.get("model", 0)) % len(MODELS)
                    if s["id"] in self._open:
                        mark = "◉"
                    elif s["id"] in self._cols:
                        mark = "◌"
                    else:
                        mark = "○"
                    self.ws_tree.insert(
                        gid, "end", iid="s:" + s["id"],
                        text="%s  %s" % (mark, s["name"]),
                        tags=("m%d" % idx,))
            if self._active:
                iid = "s:" + self._active
                if self.ws_tree.exists(iid):
                    self.ws_tree.selection_set(iid)
                    self.ws_tree.see(iid)
        finally:
            self._rendering = False

    def _on_tree_select(self, _e=None):
        if self._rendering:
            return
        sel = self.ws_tree.selection()
        if not sel:
            return
        iid = sel[0]
        if iid.startswith("s:"):
            sid = iid[2:]
            if sid == self._active:      # 防止树重绘触发的事件自我循环
                return
            g, _s = self._find_session(sid)
            if g:
                self.ws["active_group"] = g["id"]
            self.open_session(sid)
        elif iid.startswith("g:"):
            self.ws["active_group"] = iid[2:]
            self._save_ws()

    # ---- 分栏 ----
    def open_session(self, sid):
        g, s = self._find_session(sid)
        if not s:
            return
        self.ws["active_group"] = g["id"]

        if sid not in self._cols:
            col = ChatColumn(self, self.col_pane, g, s)
            self._cols[sid] = col
            if sid not in self._tab_order:
                self._tab_order.append(sid)
            self._open.append(sid)
            self.col_pane.add(col.frame, minsize=270, stretch="always")
        elif sid not in self._open:
            self.col_pane.add(self._cols[sid].frame, minsize=270, stretch="always")
            self._open.append(sid)
        self._set_active(sid)
        self._refresh_empty()
        self._render_tree()
        self._render_tabs()
        self._schedule_even()
        self.root.after(200, self._fit_columns)

    def minimize_column(self, sid):
        """收起这一栏：不销毁，归到顶部标签条，点标签可恢复。"""
        if sid not in self._open:
            return
        col = self._cols.get(sid)
        try:
            self.col_pane.forget(col.frame)
        except Exception:
            pass
        self._open.remove(sid)
        if self._active == sid:
            self._active = self._open[-1] if self._open else None
            if self._active:
                self._set_active(self._active)
        self._refresh_empty()
        self._render_tree()
        self._render_tabs()
        self._schedule_even()
        self._save_ws()

    def restore_column(self, sid):
        col = self._cols.get(sid)
        if not col:
            return
        if sid not in self._open:
            self.col_pane.add(col.frame, minsize=270, stretch="always")
            self._open.append(sid)
        self._set_active(sid)
        self._refresh_empty()
        self._render_tree()
        self._render_tabs()
        self._schedule_even()
        self._save_ws()

    def _tab_click(self, sid):
        if sid in self._open:
            self._set_active(sid)
        else:
            self.restore_column(sid)

    def _render_tabs(self):
        if not hasattr(self, "tab_strip"):
            return
        for w in self.tab_strip.winfo_children():
            w.destroy()
        for sid in self._tab_order:
            _g, s = self._find_session(sid)
            if not s:
                continue
            m = MODELS[int(s.get("model", 0)) % len(MODELS)]
            visible = sid in self._open
            active = sid == self._active
            bg = PANEL if visible else TAB_BG
            tab = tk.Frame(self.tab_strip, bg=bg, cursor="hand2")
            tab.pack(side="left", pady=(5, 0))
            inner = tk.Frame(tab, bg=bg)
            inner.pack(padx=9, pady=4)
            dot = tk.Canvas(inner, width=10, height=10, bg=bg, highlightthickness=0)
            dot.pack(side="left", padx=(0, 5))
            dot.create_oval(1, 1, 9, 9,
                            fill=m["色"] if visible else "#c4c9d0", outline="")
            name = s.get("name", "")
            if len(name) > 9:
                name = name[:8] + "…"
            lbl = tk.Label(inner, text=name, bg=bg,
                           fg=INK if visible else MUTED,
                           font=("Microsoft YaHei UI", 9,
                                 "bold" if active else "normal"))
            lbl.pack(side="left")
            if not visible:
                tk.Label(inner, text="· 收起", bg=bg, fg="#9aa4b2",
                         font=("Microsoft YaHei UI", 7)).pack(side="left",
                                                              padx=(4, 0))
            close_lbl = tk.Label(inner, text="✕", bg=bg, fg="#9aa4b2",
                                 font=("Microsoft YaHei UI", 8), cursor="hand2")
            close_lbl.pack(side="left", padx=(7, 0))
            line_color = ACCENT if active else (HAIR if visible else TAB_BG)
            tk.Frame(tab, bg=line_color, height=2).pack(fill="x", side="bottom")

            def click(_e=None, sid=sid):
                self._tab_click(sid)

            def bind_all(w):
                w.bind("<Button-1>", click, add="+")
                for ch in w.winfo_children():
                    bind_all(ch)
            bind_all(tab)
            close_lbl.bind("<Button-1>",
                           lambda _e, sid=sid: self.close_column(sid))

    def _schedule_even(self):
        """等分栏真正完成布局后再均分，避免拿到旧宽度。"""
        self._even_pending = True
        self.root.after(60, self._even_columns)

    def _on_col_configure(self, _e=None):
        if getattr(self, "_even_pending", False):
            self._even_columns()

    def _even_columns(self):
        """新建/关闭栏后把分栏宽度均分；之后用户仍可拖分隔条。"""
        self._even_pending = False
        n = len(self._open)
        if n < 1:
            return
        w = self.col_pane.winfo_width()
        if w < 60:
            return
        for i in range(n - 1):
            try:
                self.col_pane.sash_place(i, int(w * (i + 1) / n), 0)
            except Exception:
                pass

    def close_column(self, sid):
        col = self._cols.pop(sid, None)
        if not col:
            return
        col.alive = False
        if getattr(col, "_reflow_job", None):
            try:
                col.frame.after_cancel(col._reflow_job)
            except Exception:
                pass
        try:
            self.col_pane.forget(col.frame)
        except Exception:
            pass
        try:
            col.frame.destroy()
        except Exception:
            pass
        if sid in self._open:
            self._open.remove(sid)
        if sid in self._tab_order:
            self._tab_order.remove(sid)
        if self._active == sid:
            self._active = self._open[-1] if self._open else None
            if self._active:
                self._set_active(self._active)
        self._refresh_empty()
        self._render_tree()
        self._render_tabs()
        self._schedule_even()
        self._save_ws()

    def _set_active(self, sid):
        changed = self._active != sid
        self._active = sid
        g, _s = self._find_session(sid)
        if g:
            self.ws["active_group"] = g["id"]
        if changed:
            self._render_tabs()

    def _active_column(self):
        return self._cols.get(self._active) if self._active else None

    def _refresh_empty(self):
        if self._open:
            self.empty.pack_forget()
            self.col_pane.pack(fill="both", expand=True)
        else:
            if getattr(self, "_tab_order", None):
                self.empty_title.configure(text="会话已收起到上方标签")
                self.empty_desc.configure(text="点上方标签恢复；也可以从左侧会话树打开")
            else:
                self.empty_title.configure(text="还没有打开的对话")
                self.empty_desc.configure(text="点左侧对话打开，或点「新建对话」")
            self.col_pane.pack_forget()
            self.empty.pack(fill="both", expand=True)

    def _toggle_tree(self):
        """隐藏 / 显示左侧的会话列表。"""
        self._tree_visible = not self._tree_visible
        if self._tree_visible:
            try:
                self.chat_pane.add(self.chat_side, minsize=180, width=220,
                                   before=self.chat_right, stretch="never")
            except Exception:
                pass
        else:
            try:
                self.chat_pane.forget(self.chat_side)
            except Exception:
                pass
        self.ws.setdefault("设置", {})["会话栏"] = self._tree_visible
        self._schedule_even()
        self._save_ws()

    # ---- 快捷键 ----
    def _bind_chat_keys(self):
        self.root.bind("<Control-n>", lambda _e: self._new_session(0))
        self.root.bind("<Control-N>", lambda _e: self._new_group())
        self.root.bind("<Control-Shift-N>", lambda _e: self._new_group())
        self.root.bind("<Control-b>", lambda _e: self._active_browser())
        self.root.bind("<Control-B>", lambda _e: self._active_browser())
        self.root.bind("<Control-w>",
                       lambda _e: self.close_column(self._active)
                       if self._active else None)
        self.root.bind("<Control-W>",
                       lambda _e: self.close_column(self._active)
                       if self._active else None)
        for i in range(1, 10):
            self.root.bind("<Control-Key-%d>" % i,
                           lambda _e, i=i: self._focus_column(i - 1))
        self.root.bind("<Control-Return>", lambda _e: self._active_send())
        self.root.bind("<Control-l>", lambda _e: self._toggle_tree())
        self.root.bind("<Control-L>", lambda _e: self._toggle_tree())
        self.root.bind("<Control-m>",
                       lambda _e: self.minimize_column(self._active)
                       if self._active else None)
        self.root.bind("<Control-M>",
                       lambda _e: self.minimize_column(self._active)
                       if self._active else None)
        self.root.bind("<Control-g>", lambda _e: self._open_group_chat())
        self.root.bind("<Control-G>", lambda _e: self._open_group_chat())

    def _active_browser(self):
        self._set_browser_visible(not self._browser_on)

    def open_browser(self, sid=None):
        if sid:
            self._set_active(sid)
            _g, s = self._find_session(sid)
            if s:
                self.browser_panel.status_msg("当前对话：%s"
                                              % s.get("name", ""))
        self._set_browser_visible(True)

    def ensure_browser(self):
        self._set_browser_visible(True)

    def close_browser_panel(self):
        self._set_browser_visible(False)

    def _build_browser_window(self):
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        win.configure(bg="#cfd6dc")
        win.transient(self.root)
        shell = tk.Frame(win, bg=PANEL)
        shell.pack(fill="both", expand=True, padx=1, pady=1)
        self.browser_win = win
        self.browser_shell = shell
        self.browser_panel = BrowserPanel(self, shell, floating=True)
        self.browser_panel.frame.pack(fill="both", expand=True)
        self._browser_on = False
        self._drag_off = (0, 0)
        self._rs = None

        for w in (self.browser_panel.head, self.browser_panel.title_lbl,
                  self.browser_panel.mode_lbl):
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag_move)

        grip = tk.Label(shell, text="◢", bg=PANEL, fg="#9aa5b1",
                        font=("Consolas", 10), cursor="fleur")
        grip.place(relx=1.0, rely=1.0, anchor="se", x=-2, y=-2)
        grip.bind("<ButtonPress-1>", self._resize_start)
        grip.bind("<B1-Motion>", self._resize_move)
        self.grip = grip

    def _drag_start(self, e):
        self._drag_off = (e.x_root - self.browser_win.winfo_x(),
                          e.y_root - self.browser_win.winfo_y())

    def _drag_move(self, e):
        self.browser_win.geometry("%+d%+d" % (
            e.x_root - self._drag_off[0], e.y_root - self._drag_off[1]))

    def _resize_start(self, e):
        self._rs = (e.x_root, e.y_root,
                    self.browser_win.winfo_width(),
                    self.browser_win.winfo_height())

    def _resize_move(self, e):
        if not self._rs:
            return
        rx, ry, rw, rh = self._rs
        w = max(360, rw + e.x_root - rx)
        h = max(320, rh + e.y_root - ry)
        self.browser_win.geometry("%dx%d" % (w, h))

    def _remember_browser_geo(self):
        if not self.browser_win.winfo_viewable():
            return
        self.ws["浏览器窗口"] = {
            "x": self.browser_win.winfo_x(),
            "y": self.browser_win.winfo_y(),
            "w": self.browser_win.winfo_width(),
            "h": self.browser_win.winfo_height(),
        }

    def _set_browser_visible(self, show):
        if show == self._browser_on:
            if show:
                self.browser_win.deiconify()
                self.browser_win.lift()
                try:
                    self.browser_panel.url_entry.focus_set()
                except Exception:
                    pass
            return
        self._browser_on = show
        if show:
            geo = self.ws.get("浏览器窗口") or {}
            w = max(360, int(geo.get("w", 430)))
            h = max(320, int(geo.get("h", 620)))
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            x = int(geo.get("x", self.root.winfo_rootx()
                            + max(0, self.root.winfo_width() - w - 24)))
            y = int(geo.get("y", self.root.winfo_rooty() + 70))
            x = max(0, min(x, max(0, sw - w)))
            y = max(0, min(y, max(0, sh - h)))
            self.browser_win.geometry("%dx%d%+d%+d" % (w, h, x, y))
            self.browser_win.deiconify()
            self.browser_win.lift()
            try:
                self.browser_win.focus_force()
                self.browser_panel.url_entry.focus_set()
            except Exception:
                pass
        else:
            self._remember_browser_geo()
            self.browser_panel.close()
            self.browser_panel.mode_lbl.configure(text="阅读模式")
            self.browser_win.withdraw()
            self._save_ws()

    def _fit_columns(self):
        """空间不够时，把非当前栏自动收进顶部标签，避免挤成一条。"""
        avail = self.col_pane.winfo_width()
        if avail < 100:
            return
        minw = 240
        while len(self._open) > 1 and len(self._open) * minw > avail:
            victim = None
            for sid in reversed(self._open):
                if sid != self._active:
                    victim = sid
                    break
            if not victim:
                break
            self.minimize_column(victim)

    def _active_send(self):
        c = self._active_column()
        if c:
            c.send()

    def _focus_column(self, i):
        if 0 <= i < len(self._open):
            sid = self._open[i]
            self._set_active(sid)
            self._cols[sid].focus_entry()

    def _open_group_chat(self):
        if not getattr(self, "group_chat", None):
            self.group_chat = GroupChat(self)
        self.group_chat.show()

    def _open_manual(self):
        base = os.path.dirname(os.path.abspath(
            sys.executable if getattr(sys, "frozen", False) else __file__))
        cands = [os.path.join(base, "使用说明.txt"),
                 os.path.join(os.path.dirname(base), "使用说明.txt")]
        path = next((p for p in cands if os.path.isfile(p)), None)
        if not path:
            messagebox.showinfo(
                "说明书", "没找到 使用说明.txt。\n请重新解压完整压缩包。",
                parent=self.root)
            return
        try:
            if sys.platform == "win32":
                os.startfile(path)
            else:
                webbrowser.open("file://" + path)
        except Exception as e:  # noqa: BLE001
            messagebox.showinfo("说明书", "请手动打开：\n" + path,
                                parent=self.root)

    def _shortcut_help(self):
        messagebox.showinfo(
            "快捷键",
            "Ctrl+N          新建对话（检索型）\n"
            "Ctrl+Shift+N    新建分组\n"
            "Ctrl+B          打开/收起悬浮浏览器（拖标题移动）\n"
            "Ctrl+G          打开群聊圆桌\n"
            "Ctrl+Enter      发送当前栏内容\n"
            "Ctrl+M          收起当前栏到顶部标签\n"
            "Ctrl+W          关闭当前栏（连标签一起关）\n"
            "Ctrl+L          隐藏/显示左侧会话列表\n"
            "Ctrl+1 … Ctrl+9  切到第 1…9 栏\n\n"
            "顶部标签条：实心标签是展开的栏，灰标签是收起的栏，点一下恢复。\n"
            "悬浮浏览器：拖标题移动，拖右下角 ◢ 缩放；阅读模式看正文，\n"
            "「外置打开」用系统浏览器；Windows 上「内嵌 Edge」把真浏览器嵌进来。",
            parent=self.root)

    # ---- 投喂 / 投送（供各栏调用） ----
    def feed_text(self, text, on_status=None):
        import tempfile
        fd, fp = tempfile.mkstemp(suffix=".md", prefix="他窗_")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)

        def ok(r):
            try:
                os.remove(fp)
            except Exception:
                pass
            msg = "已入库：新增 %d 件，清单 %s 件" % (
                len(r.get("新增") or []), r.get("清单件数"))
            if on_status:
                on_status(msg, True)
            self.load_kb()
            self.refresh_status(quiet=True)

        def err(e):
            try:
                os.remove(fp)
            except Exception:
                pass
            if on_status:
                on_status("投喂失败：" + str(e), False)
            else:
                messagebox.showerror("投喂失败", str(e))
        run_async(self.root,
                  lambda: self.bus.feed({"文件": [fp], "模态": "文"}),
                  on_ok=ok, on_err=err)

    def push_to_window(self, text):
        text = (text or "").strip()
        if not text:
            messagebox.showinfo("投送", "没有可投送的内容。", parent=self.root)
            return
        if sys.platform != "win32":
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            messagebox.showinfo("已复制",
                                "自动输入只在 Windows 上可用。\n"
                                "内容已复制到剪贴板，到目标窗口按 Ctrl+V 粘贴。",
                                parent=self.root)
            return
        if not self.auto_type.get():
            if not messagebox.askyesno(
                    "自动输入未开启",
                    "「允许自动输入到其他窗口」现在是关闭的。\n要在设置里开启吗？",
                    parent=self.root):
                self.root.clipboard_clear()
                self.root.clipboard_append(text)
                messagebox.showinfo("已复制",
                                    "内容已复制到剪贴板，到目标窗口按 Ctrl+V 粘贴。",
                                    parent=self.root)
                return
            self.auto_type.set(True)
            self._save_local_settings()
        if not messagebox.askokcancel(
                "投送",
                "客户端会最小化，2 秒后把内容输入到当前窗口。\n"
                "请在这 2 秒内切到目标窗口的输入框。",
                parent=self.root):
            return
        self.root.iconify()
        enter = bool(self.auto_enter.get())

        def go():
            ok, msg = send_text_to_foreground(text, press_enter=enter)
            try:
                self.root.deiconify()
            except Exception:
                pass
            if ok:
                self.conn.configure(text="已投送到目标窗口", fg=ACCENT)
            else:
                self.root.clipboard_clear()
                self.root.clipboard_append(text)
                messagebox.showwarning("投送失败",
                                       msg + "\n已把内容复制到剪贴板。",
                                       parent=self.root)
        self.root.after(2200, go)

    def _save_local_settings(self):
        s = self.ws.setdefault("设置", {})
        s["自动输入"] = bool(self.auto_type.get())
        s["回车"] = bool(self.auto_enter.get())
        if hasattr(self, "grab_front"):
            s["抓前台"] = bool(self.grab_front.get())
        self._save_ws()

    # ---------- 训练页 ----------
    def _build_main(self):
        head = tk.Frame(self.main_tab, bg=BG)
        head.pack(fill="x", pady=(0, 10))
        tk.Label(head, text="训练", bg=BG, fg=INK,
                 font=("Microsoft YaHei UI", 16, "bold")).pack(side="left")
        tk.Label(head, text="推进 / 自动播放 / 后台训练", bg=BG, fg=MUTED,
                 font=FONT).pack(side="left", padx=10)
        self.train_face = tk.Label(head, text=面["待"], bg=BG, fg=ACCENT_DARK,
                                   font=FONT_FACE_SM)
        self.train_face.pack(side="right")
        self.train_face_desc = tk.Label(head, text=说明("待"), bg=BG, fg=MUTED, font=FONT)
        self.train_face_desc.pack(side="right", padx=(0, 10))

        left = tk.Frame(self.main_tab, bg=BG, width=290)
        left.pack(side="left", fill="y", padx=(0, 12))
        left.pack_propagate(False)

        stats = tk.Frame(left, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        stats.pack(fill="x", pady=(0, 10))
        self.stat_vars = {}
        items = [("ev", "当前拍号"), ("末活", "末活胞"), ("总胞", "总胞数"),
                 ("库", "记忆库"), ("借阅证", "借阅证"), ("权中位", "活胞权中位")]
        for k, (key, label) in enumerate(items):
            r, c = divmod(k, 2)
            box = tk.Frame(stats, bg=PANEL)
            box.grid(row=r, column=c, padx=14, pady=8, sticky="w")
            var = tk.StringVar(value="—")
            self.stat_vars[key] = var
            tk.Label(box, textvariable=var, bg=PANEL, fg=INK, font=FONT_NUM).pack(anchor="w")
            tk.Label(box, text=label, bg=PANEL, fg=MUTED, font=FONT).pack(anchor="w")

        ctl = tk.Frame(left, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        ctl.pack(fill="x", pady=(0, 10))
        tk.Label(ctl, text="推进", bg=PANEL, fg=INK, font=FONT_B).pack(anchor="w", padx=14, pady=(12, 4))
        row = tk.Frame(ctl, bg=PANEL)
        row.pack(fill="x", padx=14)
        self.step_n = tk.StringVar(value="10")
        ttk.Combobox(row, textvariable=self.step_n, width=6, state="readonly",
                     values=["1", "10", "50", "100", "200"]).pack(side="left")
        self.step_btn = ttk.Button(row, text="走 N 拍", style="Accent.TButton",
                                   command=self.step_once)
        self.step_btn.pack(side="left", padx=8)
        row2 = tk.Frame(ctl, bg=PANEL)
        row2.pack(fill="x", padx=14, pady=(8, 4))
        self.auto_btn = ttk.Button(row2, text="自动播放", command=self.toggle_auto)
        self.auto_btn.pack(side="left")
        ttk.Button(row2, text="后台训练…", command=self.open_train).pack(side="left", padx=8)
        row3 = tk.Frame(ctl, bg=PANEL)
        row3.pack(fill="x", padx=14, pady=(4, 12))
        ttk.Button(row3, text="存档", command=self.save).pack(side="left")
        ttk.Button(row3, text="读档…", command=self.load).pack(side="left", padx=8)

        detail = tk.Frame(left, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        detail.pack(fill="both", expand=True)
        tk.Label(detail, text="细胞明细（点画布圆点）", bg=PANEL, fg=INK,
                 font=FONT_B).pack(anchor="w", padx=14, pady=(12, 4))
        self.cell_detail = tk.Text(detail, height=10, bg=PANEL, fg=INK, font=FONT_MONO,
                                   state="disabled", wrap="word", relief="flat")
        self.cell_detail.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.canvas = CellCanvas(self.main_tab, on_select=self.show_cell)
        self.canvas.pack(side="left", fill="both", expand=True)

    def show_cell(self, c):
        """画布只带摘要字段，点选后向 /细胞 拉全字段明细。"""
        idx = c.get("i")
        self._render_cell(c, prefix="拉取明细…\n")
        run_async(self.root, self.bus.cells,
                  on_ok=lambda cells: self._render_cell(
                      next((x for x in cells if x.get("i") == idx), c)),
                  on_err=lambda _e: None)

    def _render_cell(self, c, prefix=""):
        self.cell_detail.configure(state="normal")
        self.cell_detail.delete("1.0", "end")
        self.cell_detail.insert("end", prefix + json.dumps(c, ensure_ascii=False, indent=2))
        self.cell_detail.configure(state="disabled")

    # ---------- 等待表情（训练页） ----------
    def _train_running(self):
        """复用后台训练窗口的 running，不另造状态。"""
        tw = self.train_win
        if tw is None:
            return False
        try:
            return bool(tw.winfo_exists() and tw.running)
        except tk.TclError:
            return False

    def _train_beat(self):
        """后台训练每落一片，等拍归零，下一拍显示「喜」再回落。"""
        self._train_wait = 0

    def _set_train_face(self, st, desc):
        self.train_face.configure(text=面[st])
        self.train_face_desc.configure(text=desc)

    def _face_tick(self):
        try:
            self._face_tick_once()
        finally:
            self.root.after(1000, self._face_tick)

    def _face_tick_once(self):
        active = self.autoplay or self._train_running()
        if not active:
            self._train_wait = 0
            self._train_active_prev = False
            self._set_train_face("待", 说明("待"))
            return
        if self._train_active_prev:
            self._train_wait += 1
        else:
            self._train_active_prev = True
            self._train_wait = 0
        st = 判面(self._train_wait, 刚来料=(self._train_wait == 0))
        self._set_train_face(st, "%s · 已等 %d 拍" % (说明(st), self._train_wait))

    # ---------- 查询页 ----------
    def _build_query(self):
        top = tk.Frame(self.query_tab, bg=BG)
        top.pack(fill="x", pady=(0, 8))
        tk.Label(top, text="胞号", bg=BG, fg=INK, font=FONT).pack(side="left")
        self.mem_cell = tk.StringVar()
        ttk.Entry(top, textvariable=self.mem_cell, width=8).pack(side="left", padx=(4, 10))
        tk.Label(top, text="条数", bg=BG, fg=INK, font=FONT).pack(side="left")
        self.mem_limit = tk.StringVar(value="200")
        ttk.Entry(top, textvariable=self.mem_limit, width=7).pack(side="left", padx=4)
        ttk.Button(top, text="查记忆", command=self.load_memory).pack(side="left", padx=6)
        ttk.Button(top, text="查借阅证", command=self.load_borrows).pack(side="left")
        self.mem_info = tk.Label(top, text="", bg=BG, fg=MUTED, font=FONT)
        self.mem_info.pack(side="left", padx=12)

        cols = ("胞", "符", "ev", "模", "强", "激", "sha")
        self.mem_tree = ttk.Treeview(self.query_tab, columns=cols, show="headings")
        for c in cols:
            self.mem_tree.heading(c, text=c)
            self.mem_tree.column(c, width=110 if c != "sha" else 200)
        self.mem_tree.pack(fill="both", expand=True)
        self._fill_tree(self.mem_tree, cols, [])

        tk.Label(self.query_tab, text="借阅证（只增不减）", bg=BG, fg=INK,
                 font=FONT_B).pack(anchor="w", pady=(12, 4))
        self.borrow_tree = ttk.Treeview(self.query_tab, columns=("借者", "原主", "ev"),
                                        show="headings", height=6)
        for c in ("借者", "原主", "ev"):
            self.borrow_tree.heading(c, text=c)
        self.borrow_tree.pack(fill="x")
        self.borrow_info = tk.Label(self.query_tab, text="", bg=BG, fg=MUTED, font=FONT)
        self.borrow_info.pack(anchor="w", pady=(4, 0))

    def _fill_tree(self, tree, cols, rows):
        tree.delete(*tree.get_children())
        for r in rows:
            tree.insert("", "end", values=[r.get(c, "") for c in cols])

    def load_memory(self):
        cell = self.mem_cell.get().strip()
        try:
            limit = max(1, int(self.mem_limit.get()))
            cell_n = int(cell) if cell else None
        except ValueError:
            messagebox.showwarning("参数", "胞号 / 条数需为整数")
            return
        run_async(self.root, lambda: self.bus.memory(cell_n, limit),
                  on_ok=lambda rows: self._show_memory(rows))

    def _show_memory(self, data):
        # 真实服务返回 {"总条": n, "条": [...]}；兼容裸数组
        total = None
        if isinstance(data, dict):
            total = data.get("总条")
            rows = data.get("条", data.get("记忆", data.get("rows", [])))
        else:
            rows = data or []
        self._fill_tree(self.mem_tree, ("胞", "符", "ev", "模", "强", "激", "sha"), rows)
        if total is not None:
            self.mem_info.configure(text="显示 %d / 共 %d 条" % (len(rows), total))
        else:
            self.mem_info.configure(text="%d 条" % len(rows))

    def load_borrows(self):
        def ok(rows):
            if isinstance(rows, dict):
                rows = rows.get("借阅", rows.get("borrow", []))
            self._fill_tree(self.borrow_tree, ("借者", "原主", "ev"), rows)
            self.borrow_info.configure(text="借阅证 %d 条（只增不减）" % len(rows))
        run_async(self.root, self.bus.borrows, on_ok=ok)

    # ---------- 运行记录页 ----------
    def _build_runs(self):
        top = tk.Frame(self.runs_tab, bg=BG)
        top.pack(fill="x", pady=(0, 8))
        ttk.Button(top, text="刷新列表", command=self.load_runs).pack(side="left")
        ttk.Button(top, text="落盘当前会话", command=self.archive_now).pack(side="left", padx=6)
        ttk.Button(top, text="查看日志", command=self.show_log).pack(side="left", padx=6)
        ttk.Button(top, text="查看音符", command=self.show_notes).pack(side="left")
        nav = tk.Frame(self.runs_tab, bg=BG)
        nav.pack(fill="x", pady=(6, 0))
        self.log_prev = ttk.Button(nav, text="上一页", state="disabled",
                                   command=lambda: self.page_log(-1))
        self.log_prev.pack(side="left")
        self.log_next = ttk.Button(nav, text="下一页", state="disabled",
                                   command=lambda: self.page_log(1))
        self.log_next.pack(side="left", padx=6)
        self.log_info = tk.Label(nav, text="日志按页加载，不整份灌进界面", bg=BG, fg=MUTED, font=FONT)
        self.log_info.pack(side="left", padx=6)
        self.log_raw = tk.BooleanVar(value=False)
        ttk.Checkbutton(nav, text="原始 JSON", variable=self.log_raw,
                        command=lambda: self._render_log_rows(getattr(self, "log_rows", []))
                        ).pack(side="right")
        self.runs_tree = ttk.Treeview(self.runs_tab, columns=("运行", "摘要"), show="headings",
                                      height=8)
        self.runs_tree.heading("运行", text="运行目录")
        self.runs_tree.heading("摘要", text="摘要")
        self.runs_tree.column("运行", width=260)
        self.runs_tree.column("摘要", width=700)
        self.runs_tree.pack(fill="x")
        self.run_text = tk.Text(self.runs_tab, bg="#1e2227", fg="#d7e0e0",
                                font=FONT_MONO, wrap="none")
        self.run_text.pack(fill="both", expand=True, pady=(10, 0))

    def load_runs(self):
        def ok(data):
            rows = data if isinstance(data, list) else data.get("运行", data.get("runs", []))
            self.runs_tree.delete(*self.runs_tree.get_children())
            for r in rows:
                if isinstance(r, dict):
                    name = r.get("运行", r.get("目录", r.get("name", "")))
                    summary = r.get("摘要", r.get("summary", ""))
                    if not isinstance(summary, str):
                        summary = json.dumps(summary, ensure_ascii=False)
                    self.runs_tree.insert("", "end", values=(name, summary))
                else:
                    self.runs_tree.insert("", "end", values=(str(r), ""))
            if not rows:
                self.run_text.delete("1.0", "end")
                self.run_text.insert("end",
                    "暂无运行记录。\n\n"
                    "本页只列「输出/」目录下由命令行或续训脚本产生的运行。\n"
                    "在「后台训练」里跑的结果不会落盘到这里——训练窗口实时日志已足够看进度；\n"
                    "如需留档，用 跑起来.py / 接着练.py 跑，或点主面板「存档」。")
        run_async(self.root, self.bus.runs, on_ok=ok)

    def archive_now(self):
        def ok(r):
            self.load_runs()
            self._show_run_text(r)
            messagebox.showinfo("落盘完成", "已写入：%s\n共 %s 拍" % (r.get("目录"), r.get("拍")))

        def err(e):
            msg = str(e)
            if "未知路由" in msg or "404" in msg:
                messagebox.showwarning(
                    "服务端未升级", "当前服务没有 /落盘 接口。\n请用随附的《接口总线服务.py》替换后重启服务。")
            else:
                messagebox.showerror("落盘失败", msg)
        run_async(self.root, self.bus.archive, on_ok=ok, on_err=err)

    def _selected_run(self):
        sel = self.runs_tree.selection()
        if not sel:
            messagebox.showinfo("提示", "先在列表里选一条运行记录")
            return None
        return self.runs_tree.item(sel[0], "values")[0]

    def _show_run_text(self, data):
        self.run_text.delete("1.0", "end")
        self.run_text.insert("end", json.dumps(data, ensure_ascii=False, indent=2))

    LOG_PAGE = 50   # 每页拍数：界面只装当前页，不整份加载

    def show_log(self):
        name = self._selected_run()
        if name:
            self.log_run = name
            self.log_page = 0
            self._load_log_page()

    def page_log(self, delta):
        if getattr(self, "log_run", None) is None:
            return
        self.log_page = max(0, self.log_page + delta)
        self._load_log_page()

    def _render_log_rows(self, rows):
        """紧凑视图：一拍一行；勾选“原始 JSON”才展开全文。"""
        self.run_text.delete("1.0", "end")
        if self.log_raw.get():
            self.run_text.insert("end", json.dumps(rows, ensure_ascii=False, indent=2))
            return
        out = []
        for r in rows:
            st = r.get("stim") or {}
            q = st.get("强")
            out.append(
                "#%-4s ev=%-5s seg=%s 活=%-3s 模态=%s 强=%s 反=%s 吸=%s 死=%s 殖=%s 权max=%-7.4f %s"
                % (r.get("ev"), r.get("ev"), r.get("seg"), r.get("alive", "?"),
                   st.get("模态", "-"),
                   ("%.3f" % q) if isinstance(q, (int, float)) else "-",
                   r.get("反", len(r.get("react") or [])), r.get("吸", len(r.get("absorb") or [])),
                   r.get("死", len(r.get("dead") or [])), r.get("殖", len(r.get("repro") or [])),
                   r.get("权max", max(r.get("weights") or [0])), r.get("hash", "")))
        self.run_text.insert("end", "\n".join(out))

    def _load_log_page(self):
        start = self.log_page * self.LOG_PAGE
        stop = start + self.LOG_PAGE
        run_name, page = self.log_run, self.log_page

        def ok(rows):
            if page > 0 and not rows:            # 已到尾部，回退一页
                self.log_page = page - 1
                self._load_log_page()
                return
            self.log_rows = rows or []
            self._render_log_rows(self.log_rows)
            if rows:
                self.log_info.configure(
                    text="%s · 第 %d–%d 拍（每页 %d）%s"
                         % (run_name, start + 1, start + len(rows), self.LOG_PAGE,
                            "，后面还有" if len(rows) == self.LOG_PAGE else "，已到末尾"))
            else:
                self.log_info.configure(text="%s · 这份记录没有逐拍日志" % run_name)
            self.log_prev.configure(state="normal" if page > 0 else "disabled")
            self.log_next.configure(state="normal" if len(rows) == self.LOG_PAGE else "disabled")
        run_async(self.root, lambda: self.bus.log(run_name, start, stop), on_ok=ok)

    def show_notes(self):
        name = self._selected_run()
        if name:
            run_async(self.root, lambda: self.bus.notes(name), on_ok=self._show_run_text)

    # ---------- 产物页（边跑边出） ----------
    def _build_artifacts(self):
        # 表情栏：左大字表情，右小字「说明 · 已等 N 拍」，语义见 表情.py
        face_bar = tk.Frame(self.artifacts_tab, bg=PANEL, highlightthickness=1,
                            highlightbackground=LINE)
        face_bar.pack(fill="x", pady=(0, 8))
        self.art_face = tk.Label(face_bar, text=面["等"], bg=PANEL, fg=ACCENT_DARK,
                                 font=FONT_FACE)
        self.art_face.pack(side="left", padx=(14, 10), pady=6)
        self.art_face_desc = tk.Label(face_bar, text="%s · 已等 0 拍" % 说明("等"),
                                      bg=PANEL, fg=MUTED, font=FONT)
        self.art_face_desc.pack(side="left")

        top = tk.Frame(self.artifacts_tab, bg=BG)
        top.pack(fill="x", pady=(0, 8))
        tk.Label(top, text="产物", bg=BG, fg=INK,
                 font=("Microsoft YaHei UI", 16, "bold")).pack(side="left")
        tk.Label(top, text="任务边跑边出，不必等跑完", bg=BG, fg=MUTED,
                 font=FONT).pack(side="left", padx=10)
        self.art_count = tk.Label(top, text="共 0 件", bg=BG, fg=MUTED, font=FONT)
        self.art_count.pack(side="left", padx=10)
        ttk.Button(top, text="刷新", command=lambda: self._art_tick(reset=True)).pack(side="right")
        ttk.Button(top, text="家档账", command=self._art_ledger).pack(side="right", padx=6)

        body = tk.Frame(self.artifacts_tab, bg=BG)
        body.pack(fill="both", expand=True)
        self.art_canvas = tk.Canvas(body, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(body, orient="vertical", command=self.art_canvas.yview)
        self.art_canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.art_canvas.pack(side="left", fill="both", expand=True)
        self.art_inner = tk.Frame(self.art_canvas, bg=BG)
        self.art_win = self.art_canvas.create_window((0, 0), window=self.art_inner,
                                                     anchor="nw")
        self.art_inner.bind("<Configure>", lambda _e: self.art_canvas.configure(
            scrollregion=self.art_canvas.bbox("all")))
        self.art_canvas.bind("<Configure>", lambda e: self.art_canvas.itemconfigure(
            self.art_win, width=e.width))
        self.art_canvas.bind("<MouseWheel>", self._art_wheel)
        self.art_empty = tk.Label(
            self.art_inner, text="暂无产物。跑一次落盘 / 存档 / 抓取，这里会实时出现。",
            bg=BG, fg=MUTED, font=FONT)
        self.art_empty.pack(pady=30)

    def _art_wheel(self, e):
        if self.pages["产物"].winfo_ismapped():
            self.art_canvas.yview_scroll(int(-e.delta / 120) or -1, "units")

    def _art_ledger(self):
        """家档账（.mzk）：列面；双击只取一片——秒开靠的就是这个，不等整面解压。"""
        win = tk.Toplevel(self.root)
        win.title("家档账 · 分子账 .mzk")
        win.geometry("780x520"); win.configure(bg=BG)
        head = tk.Frame(win, bg=BG); head.pack(fill="x", padx=14, pady=(12, 6))
        tk.Label(head, text="家档账", bg=BG, fg=INK,
                 font=("Microsoft YaHei UI", 15, "bold")).pack(side="left")
        self._lgr_info = tk.Label(head, text="读取中…", bg=BG, fg=MUTED, font=FONT)
        self._lgr_info.pack(side="left", padx=10)

        body = tk.Frame(win, bg=BG); body.pack(fill="both", expand=True, padx=14)
        tv = ttk.Treeview(body, columns=("面", "字节", "分子"), show="headings", height=12)
        for c, w in (("面", 460), ("字节", 110), ("分子", 80)):
            tv.heading(c, text=c); tv.column(c, width=w, anchor="w" if c == "面" else "e")
        sb = ttk.Scrollbar(body, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y"); tv.pack(side="left", fill="both", expand=True)

        tk.Label(win, text="双击一行 = 取这一面的第一片（64 KB 内），看内容与体量",
                 bg=BG, fg=MUTED, font=FONT).pack(anchor="w", padx=14, pady=(8, 2))
        txt = tk.Text(win, height=9, bg="#ffffff", fg=INK, font=("Consolas", 10),
                      relief="solid", borderwidth=1, wrap="word")
        txt.pack(fill="both", expand=True, padx=14, pady=(0, 12))

        try:
            d = self.bus.ledger_faces()
        except Exception as e:  # noqa: BLE001
            self._lgr_info.configure(text="读不到：%s" % e, fg="#be123c")
            return
        面 = d.get("面") or []
        self._lgr_info.configure(
            text="共 %d 面 · 分子池 %d · 账体 %.1f KB"
                 % (len(面), d.get("分子池", 0), (d.get("字节") or 0) / 1024.0))
        for x in 面:
            tv.insert("", "end", values=(x["面"], self._fmt_size(x["字节"]), x["分子"]))

        def 看(_e=None):
            sel = tv.selection()
            if not sel:
                return
            名 = tv.item(sel[0], "values")[0]
            try:
                r = self.bus.ledger_piece(名, 0, 1)
            except Exception as e:  # noqa: BLE001
                txt.delete("1.0", "end"); txt.insert("1.0", "取片失败：%s" % e); return
            txt.delete("1.0", "end")
            txt.insert("1.0", r.get("文") or "")

        tv.bind("<Double-1>", 看)

    @staticmethod
    def _fmt_size(n):
        try:
            n = int(n)
        except (TypeError, ValueError):
            return "—"
        if n < 1024:
            return "%d B" % n
        if n < 1024 * 1024:
            return "%.1f KB" % (n / 1024.0)
        return "%.1f MB" % (n / 1024.0 / 1024.0)

    def _art_tick(self, reset=False):
        """后台线程拉增量，结果回主线程；每 1.5 秒一次。"""
        if self._art_busy:
            self.root.after(300, lambda: self._art_tick(reset))
            return
        if reset:
            self._art_last = 0
            self._art_baseline = True     # 整批重拉只记底数，不算「刚来料」
            self._art_wait = 0
            self._art_arrival = None
            for c in self._art_cards:
                c.destroy()
            self._art_cards = []
            self.art_empty.pack(pady=30)
            self.art_count.configure(text="共 0 件")
        self._art_busy = True
        since = self._art_last

        def ok(data):
            self._art_busy = False
            self._art_apply(data)
            self.root.after(1500, self._art_tick)

        def err(_e):
            self._art_busy = False
            self.root.after(1500, self._art_tick)

        run_async(self.root, lambda: self.bus.artifacts(since), on_ok=ok, on_err=err)

    def _art_apply(self, data):
        if not isinstance(data, dict):
            return
        items = data.get("产物") or []
        last = data.get("末序")
        baseline = self._art_baseline     # 本次是整批底数（首次/手动刷新后）
        self._art_baseline = False
        if isinstance(last, int) and last < self._art_last:   # 服务重启，账已清空
            for c in self._art_cards:
                c.destroy()
            self._art_cards = []
            self.art_empty.pack(pady=30)
            self._art_last = 0
            self._art_wait = 0
            self._art_arrival = None
            self._art_baseline = True
            return
        for a in items:
            self._art_add_card(a)
        if isinstance(last, int):
            self._art_last = last
        if self._art_cards:
            self.art_empty.pack_forget()
        self.art_count.configure(text="共 %d 件" % len(self._art_cards))
        # 等拍：拿到新产物清零并开 2 秒「喜」窗；这一轮没新料就 +1
        if items:
            self._art_wait = 0
            if not baseline:
                self._art_arrival = time.monotonic()
                self.root.after(2100, self._art_face_update)
        elif not baseline:
            self._art_wait += 1
        self._art_face_update()
        self.art_canvas.update_idletasks()
        self.art_canvas.configure(scrollregion=self.art_canvas.bbox("all"))

    def _art_face_update(self):
        """把 等拍/刚来料 换算成四态里的一张脸，画在产物页顶部。"""
        fresh = (self._art_arrival is not None
                 and time.monotonic() - self._art_arrival < 2.0)
        st = 判面(self._art_wait, 刚来料=fresh)
        self.art_face.configure(text=面[st])
        self.art_face_desc.configure(
            text="%s · 已等 %d 拍" % (说明(st), self._art_wait))

    def _art_add_card(self, a):
        card = tk.Frame(self.art_inner, bg=PANEL, highlightthickness=1,
                        highlightbackground=LINE)
        if self._art_cards:
            card.pack(fill="x", padx=2, pady=(0, 8), before=self._art_cards[0])
        else:
            card.pack(fill="x", padx=2, pady=(0, 8))
        self._art_cards.insert(0, card)
        left = tk.Frame(card, bg=PANEL)
        left.pack(side="left", fill="x", expand=True, padx=14, pady=10)
        tk.Label(left, text=a.get("名", "?"), bg=PANEL, fg=INK, font=FONT_B,
                 anchor="w", justify="left").pack(anchor="w")
        meta = "%s  ·  %s  ·  %s" % (self._fmt_size(a.get("字节", 0)),
                                     a.get("时", "-"), a.get("型", "文件"))
        tk.Label(left, text=meta, bg=PANEL, fg=MUTED, font=FONT).pack(anchor="w", pady=(2, 0))
        right = tk.Frame(card, bg=PANEL)
        right.pack(side="right", padx=12, pady=10)
        ttk.Button(right, text="打开",
                   command=lambda p=a.get("路径", ""): self._open_target(p, False)).pack(side="left")
        ttk.Button(right, text="所在文件夹",
                   command=lambda p=a.get("路径", ""): self._open_target(p, True)
                   ).pack(side="left", padx=(6, 0))

    def _open_target(self, path, folder):
        """系统默认程序打开文件/目录；失败弹提示，不崩。"""
        import os
        import subprocess
        if not path:
            messagebox.showinfo("打开", "没有可打开的路径")
            return
        target = os.path.dirname(path) if folder else path
        if not os.path.exists(target):
            messagebox.showinfo("打开", "路径不存在：\n%s" % target)
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(target)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", target])
            else:
                subprocess.Popen(["xdg-open", target])
        except Exception as e:  # noqa: BLE001 界面层统一兜底
            messagebox.showerror("打开失败", "打不开：\n%s\n\n%s" % (target, e))

    # ---------- 投喂页 ----------
    def _build_feed(self):
        tk.Label(self.feed_tab, text="投喂新材料", bg=BG, fg=INK,
                 font=("Microsoft YaHei UI", 12, "bold")).pack(anchor="w", pady=(0, 4))
        tk.Label(self.feed_tab, bg=BG, fg=MUTED, font=FONT, justify="left",
                 text="支持 图(.jpg/.png…)、声(.wav/.mp3…)、文(.md/.txt/.py…)，按扩展名自动认模态。\n"
                      "同内容（sha256 相同）会自动跳过。加入后立即重载，无需重启客户端。").pack(anchor="w")

        bar = tk.Frame(self.feed_tab, bg=BG)
        bar.pack(fill="x", pady=10)
        ttk.Button(bar, text="选择文件…", command=self.pick_files).pack(side="left")
        ttk.Button(bar, text="清空", command=self.clear_files).pack(side="left", padx=6)
        ttk.Button(bar, text="开始投喂", style="Accent.TButton",
                   command=self.do_feed).pack(side="left", padx=6)
        self.feed_force = tk.StringVar(value="自动识别")
        ttk.Combobox(bar, textvariable=self.feed_force, width=10, state="readonly",
                     values=["自动识别", "图", "声", "文"]).pack(side="left", padx=(10, 4))
        self.feed_info = tk.Label(bar, text="", bg=BG, fg=MUTED, font=FONT)
        self.feed_info.pack(side="left", padx=8)

        self.feed_list = tk.Listbox(self.feed_tab, bg=PANEL, fg=INK, font=FONT,
                                    selectmode="extended", highlightthickness=1,
                                    highlightbackground=LINE, relief="flat")
        self.feed_list.pack(fill="both", expand=True)
        self.feed_log = tk.Text(self.feed_tab, height=7, bg="#1e2227", fg="#d7e0e0",
                                font=FONT_MONO, state="disabled", wrap="word")
        self.feed_log.pack(fill="x", pady=(8, 0))
        self.feed_files = []

    def pick_files(self):
        files = filedialog.askopenfilenames(
            title="选择要投喂的材料",
            filetypes=[("全部支持", "*.jpg *.jpeg *.png *.gif *.bmp *.webp *.wav *.mp3 *.flac *.ogg *.m4a *.md *.txt *.py *.json *.csv *.html"),
                       ("图片", "*.jpg *.jpeg *.png *.gif *.bmp *.webp"),
                       ("声音", "*.wav *.mp3 *.flac *.ogg *.m4a"),
                       ("文本", "*.md *.txt *.py *.json *.csv *.html"),
                       ("全部文件", "*.*")])
        if files:
            for f in files:
                if f not in self.feed_files:
                    self.feed_files.append(f)
            self._refresh_feed_list()

    def _refresh_feed_list(self):
        self.feed_list.delete(0, "end")
        for f in self.feed_files:
            self.feed_list.insert("end", f)
        self.feed_info.configure(text="待投喂 %d 件" % len(self.feed_files))

    def clear_files(self):
        self.feed_files = []
        self._refresh_feed_list()

    def _feed_write(self, text):
        self.feed_log.configure(state="normal")
        self.feed_log.insert("end", text + "\n")
        self.feed_log.see("end")
        self.feed_log.configure(state="disabled")

    def do_feed(self):
        if not self.feed_files:
            messagebox.showinfo("投喂", "先选择要投喂的文件")
            return
        forced = self.feed_force.get()
        forced = None if forced == "自动识别" else forced
        payload = {"文件": list(self.feed_files), "模态": forced}

        def ok(r):
            added = r.get("新增") or []
            skipped = r.get("跳过") or []
            self._feed_write("新增 %d 件，跳过 %d 件；清单现有 %s 件；生效：%s"
                             % (len(added), len(skipped), r.get("清单件数"), r.get("生效")))
            for a in added:
                self._feed_write("  + " + a)
            for s in skipped:
                self._feed_write("  - %s（%s）" % (s.get("文件"), s.get("原因")))
            if r.get("说明"):
                self._feed_write("  说明：" + r["说明"])
            self.feed_files = [f for f in self.feed_files
                               if os.path.basename(f) not in [os.path.basename(x.get("文件", "")) for x in skipped]]
            self._refresh_feed_list()
            self.refresh_status(quiet=True)

        def err(e):
            self._feed_write("投喂失败：" + str(e))
            messagebox.showerror("投喂失败", str(e))
        run_async(self.root, lambda: self.bus.feed(payload), on_ok=ok, on_err=err)

    # ---------- 设置页（权限 / 抓取 / 知识库） ----------
    def _build_settings(self):
        box = tk.Frame(self.set_tab, bg=BG)
        box.pack(fill="x")
        tk.Label(box, text="总线地址", bg=BG, fg=INK, font=FONT_B).pack(anchor="w")
        arow = tk.Frame(box, bg=BG)
        arow.pack(fill="x", pady=(2, 12))
        ae = ttk.Entry(arow, textvariable=self.addr, width=30)
        ae.pack(side="left")
        ae.bind("<Return>", lambda _e: self._apply_addr())
        ttk.Button(arow, text="连接 / 刷新", command=self._apply_addr).pack(side="left", padx=8)
        tk.Label(arow, text="默认 127.0.0.1:8765", bg=BG, fg=MUTED, font=FONT).pack(side="left")

        tk.Label(box, text="AI 浏览器 · 权限", bg=BG, fg=INK,
                 font=("Microsoft YaHei UI", 12, "bold")).pack(anchor="w")
        tk.Label(box, bg=BG, fg=MUTED, font=FONT, justify="left",
                 text="让小模型自己上网抓资料。抓到的正文自动按句存进知识库，训练时直接能用。").pack(anchor="w", pady=(2, 6))

        # 总开关：一开一关，下面的选项跟着变灰，不用懂术语
        self.auth_on = tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text="允许 AI 浏览器上网抓资料",
                        style="Switch.TCheckbutton", variable=self.auth_on,
                        command=self._auth_sync).pack(anchor="w")

        # 上网范围：三选一
        self.auth_scope = tk.StringVar(value="推荐")
        scope_box = tk.Frame(box, bg=BG)
        scope_box.pack(fill="x", padx=(24, 0), pady=(8, 0))
        tk.Label(scope_box, text="上网范围", bg=BG, fg=INK, font=FONT_B).pack(anchor="w")
        self.auth_r_reco = ttk.Radiobutton(scope_box, text="只看推荐的学习网站（推荐）",
                                           value="推荐", variable=self.auth_scope,
                                           command=self._auth_sync)
        self.auth_r_reco.pack(anchor="w")
        self.auth_r_custom = ttk.Radiobutton(scope_box, text="只看我填写的网站",
                                             value="自定", variable=self.auth_scope,
                                             command=self._auth_sync)
        self.auth_r_custom.pack(anchor="w")
        self.auth_r_all = ttk.Radiobutton(scope_box, text="任何网站（有风险，谨慎选）",
                                          value="全部", variable=self.auth_scope,
                                          command=self._auth_sync)
        self.auth_r_all.pack(anchor="w")

        # 只有选「我填写的网站」才露出来的输入框
        self.auth_dom_frame = tk.Frame(box, bg=BG)
        self.auth_dom = tk.Text(self.auth_dom_frame, height=3, font=FONT, bg=PANEL, fg=INK,
                                relief="flat", highlightthickness=1, highlightbackground=LINE)
        self.auth_dom.pack(fill="x")
        tk.Label(self.auth_dom_frame, text="一行一个网站，例如 baike.baidu.com；不用写 https://",
                 bg=BG, fg=MUTED, font=FONT).pack(anchor="w", pady=(2, 0))

        # 每天最多抓多少：三选一
        self.auth_daily = tk.StringVar(value="200")
        self.auth_day_box = tk.Frame(box, bg=BG)
        self.auth_day_box.pack(fill="x", padx=(24, 0), pady=(8, 0))
        tk.Label(self.auth_day_box, text="每天最多抓", bg=BG, fg=INK, font=FONT_B).pack(anchor="w")
        drow = tk.Frame(self.auth_day_box, bg=BG)
        drow.pack(anchor="w")
        self.auth_d_values = []
        for val, txt in (("50", "50 页"), ("200", "200 页"), ("0", "不限")):
            r = ttk.Radiobutton(drow, text=txt, value=val, variable=self.auth_daily)
            r.pack(side="left", padx=(0, 14))
            self.auth_d_values.append(r)

        save_row = tk.Frame(box, bg=BG)
        save_row.pack(fill="x", pady=(10, 2))
        ttk.Button(save_row, text="保存设置", style="Accent.TButton",
                   command=self.save_settings).pack(side="left")
        self.auth_msg = tk.Label(save_row, text="", bg=BG, fg=OK, font=FONT)
        self.auth_msg.pack(side="left", padx=10)
        tk.Label(box, text="改完点保存，立刻生效，不用重启。", bg=BG, fg=MUTED,
                 font=FONT).pack(anchor="w")

        arow2 = tk.Frame(box, bg=BG)
        arow2.pack(fill="x", pady=(10, 0))
        tk.Label(arow2, text="自动沟通", bg=BG, fg=INK, font=FONT_B).pack(side="left")
        self.auto_type = tk.BooleanVar(
            value=bool(self.ws.get("设置", {}).get("自动输入")))
        ttk.Checkbutton(arow2, text="允许输入到其他窗口",
                        variable=self.auto_type,
                        command=self._save_local_settings).pack(side="left", padx=(10, 0))
        self.auto_enter = tk.BooleanVar(
            value=bool(self.ws.get("设置", {}).get("回车", True)))
        ttk.Checkbutton(arow2, text="自动回车", variable=self.auto_enter,
                        command=self._save_local_settings).pack(side="left", padx=10)
        arow3 = tk.Frame(box, bg=BG)
        arow3.pack(fill="x", pady=(4, 0))
        self.grab_front = tk.BooleanVar(
            value=bool(self.ws.get("设置", {}).get("抓前台", False)))
        ttk.Checkbutton(arow3, text="允许从其他窗口抓取（老师模式：选中后自动 Ctrl+C）",
                        variable=self.grab_front,
                        command=self._save_local_settings).pack(side="left")
        tk.Label(box, bg=BG, fg=MUTED, font=FONT, justify="left", anchor="w",
                 text="仅 Windows 生效：点群聊「抓老师回复」后客户端会收起，"
                      "3 秒内用鼠标选中老师回答的文字，自动复制回来。默认关闭。"
                 ).pack(fill="x", pady=(2, 0))

        tk.Label(box, text="网页抓取（手动）", bg=BG, fg=INK,
                 font=("Microsoft YaHei UI", 12, "bold")).pack(anchor="w", pady=(12, 2))
        frow = tk.Frame(box, bg=BG)
        frow.pack(fill="x")
        self.url_var = tk.StringVar()
        tk.Entry(frow, textvariable=self.url_var, font=FONT).pack(side="left", fill="x", expand=True)
        ttk.Button(frow, text="抓取入库", command=self.do_fetch).pack(side="left", padx=6)
        ttk.Button(frow, text="从剪贴板投喂", command=self.feed_clipboard).pack(side="left")
        self.set_log = tk.Label(box, text="", bg=BG, fg=MUTED, font=FONT, anchor="w", justify="left")
        self.set_log.pack(fill="x", pady=4)

        kbrow = tk.Frame(self.set_tab, bg=BG)
        kbrow.pack(fill="x", pady=(10, 2))
        tk.Label(kbrow, text="知识库（公共层）", bg=BG, fg=INK,
                 font=("Microsoft YaHei UI", 12, "bold")).pack(side="left")
        ttk.Button(kbrow, text="刷新", command=self.load_kb).pack(side="left", padx=8)
        self.kb_tree = ttk.Treeview(self.set_tab, columns=("sha", "模", "句", "路"),
                                    show="headings", height=6)
        for c, t, w in (("sha", "指纹", 170), ("模", "模态", 60), ("句", "句数", 60), ("路", "路径", 620)):
            self.kb_tree.heading(c, text=t); self.kb_tree.column(c, width=w)
        self.kb_tree.pack(fill="both", expand=True)
        self.root.after(600, self.load_settings)

    def _set_msg(self, text, ok=True):
        self.set_log.configure(text=text, fg=OK if ok else ERR)

    def _auth_sync(self):
        """总开关/范围变化时联动：关了就灰显；选「自定」才露输入框。"""
        on = self.auth_on.get()
        st = "normal" if on else "disabled"
        for w in (self.auth_r_reco, self.auth_r_custom, self.auth_r_all) + tuple(self.auth_d_values):
            w.configure(state=st)
        self.auth_dom.configure(state=st)
        if on and self.auth_scope.get() == "自定":
            self.auth_dom_frame.pack(fill="x", padx=(40, 0), pady=(2, 0),
                                     before=self.auth_day_box)
        else:
            self.auth_dom_frame.pack_forget()

    def load_settings(self):
        def ok(a):
            tools = a.get("可调") or []
            self.auth_on.set(("抓取" in tools) and bool(a.get("写")))
            dom = [str(x) for x in (a.get("域") or [])]
            if "*" in dom:
                self.auth_scope.set("全部")
                dom_text = ""
            elif (not dom) or sorted(dom) == sorted(RECOMMEND_DOMAINS):
                self.auth_scope.set("推荐")
                dom_text = ""
            else:
                self.auth_scope.set("自定")
                dom_text = "\n".join(dom)
            self.auth_dom.configure(state="normal")
            self.auth_dom.delete("1.0", "end")
            self.auth_dom.insert("end", dom_text)
            d = str(a.get("日限") or 0)
            self.auth_daily.set(d if d in ("50", "200", "0") else "200")
            self._auth_sync()
        run_async(self.root, self.bus.auth, on_ok=ok,
                  on_err=lambda e: self.auth_msg.configure(text="未连接", fg=ERR))

    def _auth_payload(self):
        """按当前界面拼权限载荷；None 表示参数不合法（勾了却没给网站）。"""
        scope = self.auth_scope.get()
        if scope == "推荐":
            dom = list(RECOMMEND_DOMAINS)
        elif scope == "全部":
            dom = ["*"]
        else:
            dom = [x.strip() for x in self.auth_dom.get("1.0", "end").splitlines() if x.strip()]
        on = self.auth_on.get()
        if on and not dom:
            return None
        return {"域": dom, "日限": int(self.auth_daily.get() or 0),
                "可调": ["投喂", "落盘"] + (["抓取"] if on else []),
                "写": 1 if on else 0}

    def save_settings(self):
        payload = self._auth_payload()
        if payload is None:
            self.auth_msg.configure(text="先填至少一个网站，或选「任何网站」", fg=ERR)
            return
        def ok(r):
            self.auth_msg.configure(text="已保存，立刻生效", fg=OK)
        def err(e):
            self.auth_msg.configure(text="保存失败：" + str(e), fg=ERR)
        run_async(self.root, lambda: self.bus.set_auth(payload), on_ok=ok, on_err=err)

    def do_fetch(self):
        url = self.url_var.get().strip()
        if not url:
            messagebox.showinfo("抓取", "先填网址，例如 https://example.com/a")
            return
        payload = self._auth_payload()
        if payload is None:
            self._set_msg("先选「任何网站」或填一个网站，再抓取", ok=False)
            return
        self._set_msg("抓取中…")
        def job():
            # 先按当前界面落一次权限：勾了「允许」就等于 写=1，
            # 避免「勾了但忘了点保存设置」导致 403。
            self.bus.set_auth(payload)
            return self.bus.fetch(url)
        def ok(r):
            if r.get("新增"):
                self._set_msg("已入库：%s（%s 件）" % (r.get("标题", ""), r.get("清单件数")))
            elif r.get("错误"):
                self._set_msg("失败：" + r["错误"], ok=False)
            else:
                self._set_msg("同内容已在库，未重复入库")
            self.load_kb(); self.refresh_status(quiet=True)
        def err(e):
            msg = str(e)
            if "未获" in msg and "写" in msg:
                msg = "没有写入权限：勾上「允许 AI 浏览器上网抓资料」再点抓取即可"
            self._set_msg("失败：" + msg, ok=False)
        run_async(self.root, job, on_ok=ok, on_err=err)

    def feed_clipboard(self):
        try:
            text = self.root.clipboard_get()
        except Exception:
            messagebox.showinfo("剪贴板投喂", "剪贴板里没有文字")
            return
        if len(text.strip()) < 10:
            messagebox.showinfo("剪贴板投喂", "文字太短")
            return
        import tempfile
        fd, fp = tempfile.mkstemp(suffix=".md", prefix="剪贴板_")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        def ok(r):
            self._set_msg("剪贴板已投喂：新增 %d 件，清单 %s 件"
                          % (len(r.get("新增") or []), r.get("清单件数")))
            self.load_kb()
            try: os.remove(fp)
            except Exception: pass
        def err(e):
            self._set_msg("投喂失败：" + str(e), ok=False)
        run_async(self.root, lambda: self.bus.feed({"文件": [fp], "模态": "文"}),
                  on_ok=ok, on_err=err)

    def load_kb(self):
        def ok(rows):
            self.kb_tree.delete(*self.kb_tree.get_children())
            for x in (rows or []):
                self.kb_tree.insert("", "end", values=(x.get("sha16"), x.get("模态"),
                                                       x.get("句数"), x.get("路")))
        run_async(self.root, self.bus.kb, on_ok=ok)

    # ---------- 动作 ----------
    def refresh_status(self, quiet=False):
        """状态机驱动：ok→BUS_RUNNING，尚未建模→BUS_RUNNING，连不上→BUS_OFFLINE。"""
        def ok(s):
            for k, lbl in self._bus_metrics.items():
                if k == "延迟": continue
                v = s.get(k, "—")
                if isinstance(v, float): v = round(v, 2)
                lbl.configure(text=str(v))
            self._refresh_latency_cell()
            for key, var in self.stat_vars.items():
                v = s.get(key, "—")
                if isinstance(v, float): v = round(v, 4)
                var.set(str(v))
            self.canvas.set_cells(s.get("cells", []))
            self._bus_set(self.BUS_RUNNING, "已连接")
        def err(e):
            # 修 race：stop_bus 时并发的 err 回调不覆盖状态
            if getattr(self, '_bus_stopping', False): return
            msg = str(e)
            if "尚未新建模型" in msg or "尚未新建" in msg:
                self._bus_set(self.BUS_RUNNING, "已连接 · 未建模")
                for k, lbl in self._bus_metrics.items():
                    if k != "延迟": lbl.configure(text="—")
                self._refresh_latency_cell()
            elif "连不上" in msg or "URLError" in msg or "Connection refused" in msg:
                self._bus_set(self.BUS_OFFLINE, "不可用")
                for lbl in self._bus_metrics.values(): lbl.configure(text="—")
            else:
                self._bus_set(self.BUS_FAILED, msg[:30])
                for lbl in self._bus_metrics.values(): lbl.configure(text="—")
                if not quiet: messagebox.showerror("连接总线失败", msg)
        run_async(self.root, self.bus.status, on_ok=ok, on_err=err)

    def _refresh_latency_cell(self):
        """测量层·口径唯一：p99 统一。修硬伤 #2/#6/#7：主线程 fast=True，不 O(n)。"""
        cell = self._bus_metrics.get("延迟")
        if cell is None: return
        try:
            # fast=True：单次遍历，O(1) 空间，只拿全局 worst_p99
            info = self.bus.latency_stats(fast=True)
        except Exception:
            cell.configure(text="测不到", fg="#b91c1c")
            return
        ms = info.get("worst_ms", 0)
        if not info.get("接口") or ms == 0:
            cell.configure(text="—", fg=MUTED)
            return
        cell.configure(text="%dms" % ms,
                       fg="#15803d" if ms < 50 else ("#d97706" if ms < 200 else "#b91c1c"))

    def _open_latency_window(self):
        """测量层：延迟表。修硬伤 #5/#7：元数据 + grab_set 替换 disable 主按钮。"""
        top = tk.Toplevel(self.root)
        top.title("总线延迟测量 · p99 倒序")
        top.geometry("780x500")
        top.configure(bg=BG)
        top.transient(self.root)
        # 不再 grab_set（硬伤 #7 模态卡主线程），改成 disable 主窗口按钮防并发
        top.protocol("WM_DELETE_WINDOW", lambda: (
            self._lat_win_enable_main(), top.destroy()))
        self._lat_win_disable_main()

        head = tk.Frame(top, bg=BG); head.pack(fill="x", padx=16, pady=(14, 6))
        tk.Label(head, text="测量层 · 口径统一 p99 · 样本数上限 %d/接口" % 5000,
                 bg=BG, fg=INK, font=FONT_B).pack(side="left")
        try:
            env = self.bus.latency_env()
            tk.Label(head,
                     text="%s · Py%s · 计时器 %ss" % (
                         env.get("platform", "?"), env.get("python", "?"),
                         env.get("timer_res_s", "?")),
                     bg=BG, fg=MUTED, font=("Microsoft YaHei UI", 8)
                     ).pack(side="left", padx=(10, 0))
        except Exception: pass
        ttk.Button(head, text="清零", command=lambda: (self.bus.latency_reset(), self._redraw_latency_tree(tree))
                   ).pack(side="right")
        ttk.Button(head, text="刷新", command=lambda: self._redraw_latency_tree(tree)
                   ).pack(side="right", padx=(0, 6))

        cols = ("接口", "成功", "失败", "p50ms", "p95ms", "p99ms", "maxms", "avgms", "置信")
        tree = ttk.Treeview(top, columns=cols, show="headings", height=16)
        widths = [140, 55, 55, 65, 65, 65, 65, 65, 55]
        for c, w in zip(cols, widths):
            tree.heading(c, text=c)
            tree.column(c, width=w, anchor="center")
        tree.column("接口", anchor="w")
        tree.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        self._lat_tree = tree
        self._redraw_latency_tree(tree)

        foot = tk.Frame(top, bg=BG); foot.pack(fill="x", padx=16, pady=(0, 12))
        tk.Label(foot,
                 text="按 p99 倒序（修硬伤 #6 口径唯一）· 绿<50ms  黄<200ms  红≥200ms  ◇样本<20低置信  ⓘ样本<5无分位（修硬伤 #4）· 成功失败分桶不混记（修硬伤 #3）",
                 bg=BG, fg=MUTED, font=("Microsoft YaHei UI", 8)).pack(anchor="w")

    def _lat_win_disable_main(self):
        """打开延迟窗：disable 主窗口启动/刷新/测试，防并发。"""
        try:
            self._bus_toggle_btn.configure(state="disabled")
        except Exception: pass

    def _lat_win_enable_main(self):
        """关延迟窗：恢复按钮 enable（修硬伤 #7）。"""
        try:
            self._bus_toggle_btn.configure(
                state=("disabled" if getattr(self, "_bus_mode", None) == "external" else "normal"))
        except Exception: pass

    def _redraw_latency_tree(self, tree):
        """修硬伤 #7：全删全插→diff 更新。修硬伤 #3：口径统一 p99。"""
        try:
            rows = self.bus.latency_stats(fast=False)
        except Exception:
            rows = []
        # diff：用 item id=接口名
        existing = {tree.item(i, "values")[0]: i for i in tree.get_children()}
        incoming = {r["接口"]: r for r in rows}
        # 删除旧的
        for name in existing:
            if name not in incoming:
                tree.delete(existing[name])
        # 插入或更新
        for r in rows:
            def fmt(v):
                if v is None: return "—"
                return str(int(v * 1000))
            ms = {k: fmt(r.get(k)) for k in ("p50", "p95", "p99", "max", "avg")}
            p99v = r.get("p99") if r.get("p99") is not None else r.get("max", 0)
            color = "warn" if p99v >= 0.2 else ("slow" if p99v >= 0.05 else "fast")
            conf = "◇低置信" if r.get("low_confidence") else ""
            values = (r["接口"], r["成功"], r.get("失败", 0),
                      ms["p50"], ms["p95"], ms["p99"], ms["max"], ms["avg"], conf)
            if r["接口"] in existing:
                tree.item(existing[r["接口"]], values=values, tags=(color,))
            else:
                tree.insert("", "end", iid=r["接口"], values=values, tags=(color,))
        tree.tag_configure("fast", foreground="#15803d")
        tree.tag_configure("slow", foreground="#b45309")
        tree.tag_configure("warn", foreground="#b91c1c")

    def refresh_all(self):
        self.bus = Bus(self.addr.get().strip())
        self.refresh_status()
        self.load_runs()
        self._art_tick(reset=True)

    def step_once(self):
        self.step_btn.configure(state="disabled")
        n = int(self.step_n.get())

        def ok(_r):
            self.step_btn.configure(state="normal")
            self.refresh_status(quiet=True)

        def err(e):
            self.step_btn.configure(state="normal")
            messagebox.showerror("推进失败", str(e))
        run_async(self.root, lambda: self.bus.step(n), on_ok=ok, on_err=err)

    def toggle_auto(self):
        self.autoplay = not self.autoplay
        self.auto_btn.configure(text="停止播放" if self.autoplay else "自动播放")
        if self.autoplay:
            self._auto_tick()
        elif self._auto_job:
            self.root.after_cancel(self._auto_job)
            self._auto_job = None

    def _auto_tick(self):
        if not self.autoplay:
            return

        def ok(_r):
            self.refresh_status(quiet=True)
            if self.autoplay:
                self._auto_job = self.root.after(400, self._auto_tick)

        def err(e):
            self.autoplay = False
            self.auto_btn.configure(text="自动播放")
            messagebox.showerror("自动播放中断", str(e))
        run_async(self.root, lambda: self.bus.step(int(self.step_n.get())),
                  on_ok=ok, on_err=err)

    def open_train(self):
        if self.train_win and self.train_win.winfo_exists():
            self.train_win.lift()
            return
        self.train_win = TrainWindow(self)

    def save(self):
        run_async(self.root, self.bus.save,
                  on_ok=lambda r: messagebox.showinfo("存档完成", json.dumps(r, ensure_ascii=False)))

    def load(self):
        path = filedialog.askopenfilename(title="选择存档 JSON",
                                          filetypes=[("存档", "*.json")])
        if path:
            run_async(self.root, lambda: self.bus.load(path),
                      on_ok=lambda _r: self.refresh_status())

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    if "--serve" in sys.argv:
        # 打包版子进程：在本进程内起接口总线（解释器已内嵌，无需系统 Python）
        import importlib.util as _ilu
        import os as _os
        _src = getattr(sys, "_MEIPASS", _os.path.dirname(_os.path.abspath(__file__)))
        _spec = _ilu.spec_from_file_location(
            "bus_service", _os.path.join(_src, "接口总线服务.py"))
        _mod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        _mod.serve(int(_os.environ.get("XIAOMOXING_PORT") or 8765))
    else:
        App().run()
