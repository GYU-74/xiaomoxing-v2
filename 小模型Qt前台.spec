# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 入口：Qt 前台 + 同一 exe 的隐藏总线子命令。

在 Windows/Linux 上分别构建；不能在 Linux 上交叉生成 Windows exe。
"""
import os

HERE = os.path.abspath(os.getcwd())

resource_files = [
    "01_细胞源式主件.txt",
    "02_环境源式主件.txt",
    "03_事件泵源式.txt",
    "04_榜样输入清单.json",
    "05_宿主解释器.py",
    "分子链检索.py",
    "教材提取.py",
    "分子账.py",
    "投喂.py",
    "frags.example.json",
    "frags.assoc.json",
    "yinfu.py",
    "web_tools.py",
    "chat_attachments.py",
    "connected_sources.py",
    "source_sync.py",
    "memory_archive.py",
    "eva_handbook.py",
    "local_training.py",
    "training_worker.py",
    "field_work.py",
    "field_runner.py",
    "field_worker.py",
    "work_assistant.py",
    "work_trace.py",
    "dev_code.py",
    "app_studio.py",
    "studio_web.py",
    "studio_static.py",
    "workbench_v8.py",
    "记忆账.py",
    "外部能力.py",
    "权重库.py",
    "命名.py",
    "从零配置自学习模型教科书.md",
    "权限.md",
]
datas = [(os.path.join(HERE, name), ".") for name in resource_files]
for name in ("05_宿主解释器_v5.2.py", "01_一式源式主件_v5.txt"):
    datas.append((os.path.join(HERE, "一式引擎", name), "一式引擎"))
for dirname in ("榜样原件", "分子链库", "EVA训练手册"):
    source = os.path.join(HERE, dirname)
    if os.path.isdir(source):
        datas.append((source, dirname))

hiddenimports = [
    "runtime_paths",
    "接口总线服务",
    "投喂",
    "分子链检索",
    "教材提取",
    "分子账",
    "yinfu",
    "场域编程",
    "expbook",
    "引擎门面",
    "web_tools",
    "chat_attachments",
    "connected_sources",
    "source_sync",
    "memory_archive",
    "eva_handbook",
    "local_training",
    "training_worker",
    "field_work",
    "field_runner",
    "field_worker",
    "work_assistant",
    "work_trace",
    "dev_code",
    "app_studio",
    "studio_web",
    "studio_static",
    "workbench_v8",
    "记忆账",
    "外部能力",
    "权重库",
    "bus",
    "browser_panel",
    "group_chat",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtMultimedia",
]

a = Analysis(
    ["qt_app.py"],
    pathex=[HERE],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "test", "unittest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="小模型Qt前台",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="小模型Qt前台",
)
