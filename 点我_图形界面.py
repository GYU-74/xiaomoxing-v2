# -*- coding: utf-8 -*-
"""小模型 本地版 v1 —— 图形界面（tkinter，零第三方依赖）

双击本文件，或用 双击我_图形界面_Windows.bat 打开。

它不重写模型，只做三件事：
  1. 调 跑起来.py 跑指定拍数（子进程，模型代码一字不改）
  2. 把进度实时显示出来
  3. 跑完把 摘要.json 摊成表，并提供「打开输出目录 / 播放音符」

需要 Python 3.6+ 且带 tkinter（Windows 官方安装包自带；部分 Linux 需 apt install python3-tk）。
"""

import os
import sys
import json
import time
import threading
import queue
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "输出")
RUNNER = os.path.join(BASE, "跑起来.py")

PRESETS = ["300", "1200", "3000", "6000"]

SUMMARY_ROWS = [
    ("事件数", "事件数"),
    ("耗时秒", "耗时秒"),
    ("末活胞", "末活胞"),
    ("总胞数", "总胞数"),
    ("反应次数", "反应次数"),
    ("相接次数", "相接次数"),
    ("拾碎次数", "拾碎次数"),
    ("分解次数", "分解次数"),
    ("归I次数", "归I次数"),
    ("活胞权中位", "活胞权中位"),
    ("活胞权范围", "活胞权范围"),
]


def open_path(path):
    """用系统默认程序打开文件或目录。"""
    if not os.path.exists(path):
        messagebox.showwarning("找不到", "路径不存在：\n%s" % path)
        return
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa: 平台专有
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as e:  # 打不开就说清楚，不静默
        messagebox.showerror("打不开", "%s\n%s" % (path, e))


class App:
    def __init__(self, root):
        self.root = root
        self.proc = None
        self.run_dir = None
        self.worker = None
        self.q = queue.Queue()      # 工作线程 → 主线程，只放元组，不碰 Tk
        self.poller = None

        root.title("小模型 本地版 v1 —— 图形界面")
        root.geometry("880x640")
        root.minsize(760, 560)

        # ---- 顶部：拍数与按钮 ----
        bar = ttk.Frame(root, padding=(10, 10, 10, 4))
        bar.pack(fill="x")

        ttk.Label(bar, text="拍数：").pack(side="left")
        self.nev = tk.StringVar(value="1200")
        self.combo = ttk.Combobox(bar, textvariable=self.nev, values=PRESETS, width=8)
        self.combo.pack(side="left")

        self.btn_run = ttk.Button(bar, text="开始跑", command=self.start)
        self.btn_run.pack(side="left", padx=(10, 4))

        self.btn_stop = ttk.Button(bar, text="停止", command=self.stop, state="disabled")
        self.btn_stop.pack(side="left", padx=4)

        ttk.Button(bar, text="打开输出目录", command=self.open_out).pack(side="left", padx=4)
        ttk.Button(bar, text="播放音符", command=self.play_midi).pack(side="left", padx=4)
        ttk.Button(bar, text="打开本次目录", command=self.open_run).pack(side="left", padx=4)

        # ---- 进度条 ----
        self.pb = ttk.Progressbar(root, mode="determinate", maximum=100)
        self.pb.pack(fill="x", padx=10, pady=(0, 6))

        # ---- 主体：左边日志，右边摘要 ----
        body = ttk.Panedwindow(root, orient="horizontal")
        body.pack(fill="both", expand=True, padx=10, pady=(0, 6))

        left = ttk.Frame(body)
        ttk.Label(left, text="运行日志（实时）").pack(anchor="w")
        self.log = tk.Text(left, wrap="none", height=20, font=("Consolas", 9))
        self.log.pack(fill="both", expand=True)
        body.add(left, weight=3)

        right = ttk.Frame(body)
        ttk.Label(right, text="摘要（摘要.json）").pack(anchor="w")
        self.tree = ttk.Treeview(right, columns=("k", "v"), show="headings", height=20)
        self.tree.heading("k", text="项")
        self.tree.heading("v", text="值")
        self.tree.column("k", width=110)
        self.tree.column("v", width=210)
        self.tree.pack(fill="both", expand=True)
        body.add(right, weight=2)

        # ---- 底部状态 ----
        self.status = tk.StringVar(value="就绪。点「开始跑」即可。模型文件一个都不会被改动。")
        ttk.Label(root, textvariable=self.status, padding=(10, 0, 10, 8)).pack(fill="x")

        self._start_polling()
        self.write_log("目录：%s" % BASE)
        if not os.path.exists(RUNNER):
            self.write_log("⚠ 缺少 跑起来.py，无法运行。")
            self.btn_run.configure(state="disabled")
        self.check_env()

    # ---------- 跨线程 ----------
    def _start_polling(self):
        """主线程定时取队列；所有 Tk 操作都在主线程完成。"""
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self.write_log(payload)
                elif kind == "pct":
                    self.pb.configure(value=payload)
                elif kind == "done":
                    self._finish(payload)
                elif kind == "fail":
                    self._fail(payload)
        except queue.Empty:
            pass
        except Exception as e:
            self.write_log("⚠ 界面更新异常：%s" % e)
        self.poller = self.root.after(120, self._start_polling)

    # ---------- 工具 ----------
    def write_log(self, text):
        self.log.insert("end", text + "\n")
        self.log.see("end")

    def check_env(self):
        try:
            import tkinter  # noqa: F401
        except Exception as e:
            self.write_log("⚠ tkinter 不可用：%s" % e)
        self.write_log("Python %s" % sys.version.split()[0])

    def open_out(self):
        os.makedirs(OUT, exist_ok=True)
        open_path(OUT)

    def open_run(self):
        if self.run_dir and os.path.isdir(self.run_dir):
            open_path(self.run_dir)
        else:
            messagebox.showinfo("还没有跑", "先点「开始跑」，跑完再点这里。")

    def play_midi(self):
        if not self.run_dir:
            messagebox.showinfo("还没有跑", "先点「开始跑」，跑完才有音符。")
            return
        mid = os.path.join(self.run_dir, "音符.mid")
        if os.path.exists(mid):
            open_path(mid)
        else:
            messagebox.showwarning("没有音符", "本次运行没有生成 音符.mid。")

    # ---------- 运行 ----------
    def start(self):
        raw = self.nev.get().strip()
        try:
            nev = int(raw)
            if nev < 1:
                raise ValueError
        except ValueError:
            messagebox.showerror("拍数不对", "请输入正整数，例如 1200。")
            return

        self.log.delete("1.0", "end")
        for i in self.tree.get_children():
            self.tree.delete(i)
        self.pb["value"] = 0
        self.run_dir = None
        self.btn_run.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.status.set("正在跑 %d 拍…（先跑模型，再生成音符）" % nev)

        self.worker = threading.Thread(target=self._run, args=(nev,), daemon=True)
        self.worker.start()

    def _run(self, nev):
        t0 = time.time()
        try:
            self.proc = subprocess.Popen(
                [sys.executable, "-u", RUNNER, str(nev)],
                cwd=BASE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        except Exception as e:
            self.q.put(("fail", "启动失败：%s" % e))
            return

        seen_run = None
        for line in self.proc.stdout:
            line = line.rstrip("\n")
            self.q.put(("log", line))
            # 从日志里抓 "产物在：<dir>" 那一行，确认这次目录
            if "产物在：" in line:
                seen_run = line.split("产物在：", 1)[1].strip()
            # 进度：ev=200 / 400 ...
            if "ev=" in line:
                try:
                    ev = int(line.split("ev=")[1].split()[0])
                    pct = min(95.0, ev * 100.0 / max(1, nev))
                    self.q.put(("pct", pct))
                except Exception:
                    pass

        rc = self.proc.wait()
        dt = time.time() - t0
        if rc != 0:
            self.q.put(("fail", "跑起来.py 退出码 %s（详见左侧日志）" % rc))
            return

        if seen_run:
            self.run_dir = seen_run if os.path.isabs(seen_run) else os.path.join(BASE, seen_run)

        self.q.put(("done", dt))

    def _finish(self, dt):
        self.pb["value"] = 100
        self.btn_run.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.proc = None

        summary_path = os.path.join(self.run_dir, "摘要.json") if self.run_dir else None
        if summary_path and os.path.exists(summary_path):
            try:
                with open(summary_path, encoding="utf-8") as f:
                    s = json.load(f)
                for label, key in SUMMARY_ROWS:
                    v = s.get(key)
                    if isinstance(v, list):
                        v = " ~ ".join(str(x) for x in v)
                    self.tree.insert("", "end", values=(label, v if v is not None else "—"))
                note = s.get("音符", {})
                if isinstance(note, dict) and note:
                    self.tree.insert("", "end", values=("音符条数", note.get("音符数", note.get("条数", "见明细"))))
                self.write_log("")
                self.write_log("摘要：%s" % summary_path)
            except Exception as e:
                self.write_log("⚠ 摘要读取失败：%s" % e)
        else:
            self.write_log("⚠ 没找到 摘要.json，目录：%s" % self.run_dir)

        self.status.set("完成，用时 %.1f 秒。产物在：%s" % (dt, self.run_dir or "（未知）"))
        self.write_log("完成，用时 %.1f 秒。" % dt)

    def _fail(self, msg):
        self.btn_run.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.proc = None
        self.status.set(msg)
        self.write_log("✗ " + msg)
        self.pb["value"] = 0

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            self.write_log("已请求停止…")
            self.status.set("已请求停止。")
            self.btn_stop.configure(state="disabled")


def main():
    root = tk.Tk()
    try:
        root.call("tk", "scaling", 1.25)
    except Exception:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
