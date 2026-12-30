# -*- coding: utf-8 -*-
"""源码、便携 Python 与冻结 exe 的资源/可写数据目录。

源码直跑时两者都是模型目录，保持旧版习惯；设置 XIAOMOXING_DATA 或运行
冻结程序时，只读源式随包存放，清单、原件、索引、配置和产物放到可写数据目录。
"""
from __future__ import annotations

import atexit
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path


def _验收运行() -> bool:
    """当前进程是不是一支验收脚本（`_验收_*.py`）。

    审核 12-28 指出：85 支验收里只有 30 支设了 XIAOMOXING_DATA，照 README 原样跑会改脏
    仓库自带的活账（场域编程/记忆账.jsonl、场状态.json）。验收一律不碰活账，所以没显式
    指定数据目录时，验收脚本自动落到一次性临时目录，进程退出即清。
    """
    return os.path.basename(sys.argv[0] or "").startswith("_验收_")


def resource_dir() -> str:
    """随程序发布的只读资源目录；onefile 下指向临时解压目录。"""
    if getattr(sys, "frozen", False):
        return os.path.abspath(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)))
    return os.path.dirname(os.path.abspath(__file__))


def _can_write(directory: str) -> bool:
    try:
        os.makedirs(directory, exist_ok=True)
        fd, path = tempfile.mkstemp(prefix=".write-test-", dir=directory)
        os.close(fd)
        os.remove(path)
        return True
    except OSError:
        return False


def data_dir() -> str:
    """返回可写数据目录，不在 onefile 临时目录里保存用户档案。"""
    override = os.environ.get("XIAOMOXING_DATA", "").strip()
    if not override and not getattr(sys, "frozen", False) and _验收运行():
        override = tempfile.mkdtemp(prefix="xm_验收_")
        os.environ["XIAOMOXING_DATA"] = override
        atexit.register(shutil.rmtree, override, True)
    if override:
        return os.path.abspath(os.path.expandvars(os.path.expanduser(override)))
    if not getattr(sys, "frozen", False):
        return resource_dir()

    preferred = os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "XiaoMoXingData")
    if _can_write(preferred):
        return preferred
    fallback = os.path.join(os.path.expanduser("~"), ".xiaomoxing", "数据")
    os.makedirs(fallback, exist_ok=True)
    return fallback


def config_path() -> str:
    return os.path.join(data_dir(), "总线配置.json")


def helper_path(filename: str) -> Path:
    """返回外部 Python 可直接读取的随包脚本路径。

    源码模式和普通 onedir 冻结都能从资源目录读取；onefile 的 _MEIPASS
    同样可读。需要复制到可写运行目录时，由调用方复制，避免写临时资源目录。
    """
    return Path(resource_dir()) / filename


def ensure_data_files() -> str:
    """首次使用新数据目录时复制默认知识库，并生成空令牌配置。

    已存在的用户清单、原件和索引绝不覆盖；源式 01/02/03 仍从资源目录读取。
    """
    target = data_dir()
    source = resource_dir()
    if os.path.abspath(target) == os.path.abspath(source):
        return target

    os.makedirs(target, exist_ok=True)
    for name in ("输出", "存档", "榜样原件", "分子链库"):
        os.makedirs(os.path.join(target, name), exist_ok=True)

    manifest = "04_榜样输入清单.json"
    dst_manifest = os.path.join(target, manifest)
    src_manifest = os.path.join(source, manifest)
    if not os.path.isfile(dst_manifest) and os.path.isfile(src_manifest):
        shutil.copy2(src_manifest, dst_manifest)

    for dirname in ("榜样原件", "分子链库"):
        dst = os.path.join(target, dirname)
        src = os.path.join(source, dirname)
        if not os.path.isdir(dst) and os.path.isdir(src):
            shutil.copytree(src, dst)
        elif os.path.isdir(src):
            # 新数据目录通常为空；只补缺失文件，不覆盖同名用户材料。
            for item in Path(src).rglob("*"):
                if not item.is_file():
                    continue
                rel = item.relative_to(src)
                out = Path(dst) / rel
                if not out.exists():
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(item, out)

    cfg = os.path.join(target, "总线配置.json")
    if not os.path.isfile(cfg):
        default = {
            "允许跨域": ["http://127.0.0.1", "http://localhost"],
            "令牌": "",
            "日限默认": 5,
            "已签卡": [],
            "环境自检测": {
                "放行": ["读", "写", "问", "说", "时钟"],
                "考察": [],
                "缺口": [],
            },
        }
        tmp = cfg + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(default, f, ensure_ascii=False, indent=2)
        os.replace(tmp, cfg)
        try:
            os.chmod(cfg, 0o600)
        except OSError:
            pass

    # 新数据目录没有索引时，从随包教材构建一次；已有索引不覆盖。
    index_dir = os.path.join(target, "分子链库")
    if not os.path.isfile(os.path.join(index_dir, "层目录.txt")):
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location(
                "分子链检索", os.path.join(source, "分子链检索.py"))
            if spec and spec.loader:
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                module.建库(os.path.join(target, "榜样原件"), index_dir)
        except Exception as exc:
            # 不阻断总线启动；后续 /投喂 或知识库填充可重试。
            print("初始文本索引构建失败：%s: %s" % (type(exc).__name__, exc),
                  file=sys.stderr, flush=True)
    return target
