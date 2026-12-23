# -*- coding: utf-8 -*-
"""开发者手动代码运行的目录、Python 选择和产物清单。

注意：这不是安全沙箱。代码由用户主动输入并以当前用户权限运行；
独立进程只用于不阻塞 Qt 和可停止，不提供文件/网络/系统权限隔离。
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import runtime_paths

RUNS_DIRNAME = "开发者代码"
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_TABLE_ROWS = 500
TEXT_SUFFIXES = {
    ".txt", ".md", ".markdown", ".json", ".jsonl", ".csv", ".tsv", ".py",
    ".log", ".yaml", ".yml", ".xml", ".svg", ".html", ".htm", ".css", ".js",
}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
TABLE_SUFFIXES = {".csv", ".tsv"}
HTML_SUFFIXES = {".html", ".htm"}


def runs_root() -> Path:
    root = Path(runtime_paths.data_dir()) / RUNS_DIRNAME
    root.mkdir(parents=True, exist_ok=True)
    return root


def create_run() -> dict:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for index in range(1000):
        name = stamp + (f"_{index}" if index else "")
        folder = runs_root() / name
        try:
            folder.mkdir(parents=True, exist_ok=False)
            (folder / "产物").mkdir()
            return {"id": name, "dir": str(folder), "artifacts": str(folder / "产物")}
        except FileExistsError:
            continue
    raise RuntimeError("无法创建独立代码运行目录")


def portable_python() -> str:
    """优先外部 Python，其次随包运行时；冻结主程序也可执行内置模块脚本。"""
    candidates = []
    env_python = os.environ.get("XIAOMOXING_PYTHON", "").strip()
    if env_python:
        candidates.append(env_python)
    base = Path(runtime_paths.resource_dir())
    candidates.extend([
        base / "python" / "python.exe",
        base.parent / "python" / "python.exe",
        base / "python" / "python3",
        base.parent / "python" / "python3",
        base / "python" / "python",
        base.parent / "python" / "python",
    ])
    for candidate in candidates:
        path = Path(candidate)
        if path.is_file():
            return str(path)
    if not getattr(sys, "frozen", False):
        return sys.executable
    # Linux 冻结主程序可用 --xiaomoxing-code 执行随包模块；Windows 优先使用
    # 随包 python.exe，找不到时也可回退到主程序的脚本分派。
    if getattr(sys, "frozen", False):
        return sys.executable
    return ""


def cleanup_env() -> dict:
    """保留运行所需变量，不把群聊/模型密钥主动传给用户代码。

    用户代码仍可读取当前用户有权读取的文件和环境，所以这不是保密沙箱；
    这里只是避免把本应用进程里的令牌额外注入子进程。
    """
    blocked = re.compile(
        r"(?i)(?:api[_-]?key|access[_-]?token|refresh[_-]?token|secret|password|"
        r"passwd|authorization|cookie|xiaomoxing.*(?:token|key|secret)|"
        r"bus.*token|群聊.*(?:令牌|密钥))")
    env = {}
    for key, value in os.environ.items():
        if blocked.search(key):
            continue
        env[key] = value
    env["PYTHONIOENCODING"] = "utf-8:replace"
    env["PYTHONUNBUFFERED"] = "1"
    env["XIAOMOXING_CODE_RUN"] = "1"
    return env


def command(script_path: Path, python_path: str = "") -> tuple[str, list[str]]:
    python_path = str(python_path or portable_python()).strip()
    if not python_path:
        raise RuntimeError("没有可用的 Python；请在代码页选择 python.exe 或训练用 Python")
    if getattr(sys, "frozen", False) and Path(python_path).resolve() == Path(sys.executable).resolve():
        return python_path, ["--xiaomoxing-code", str(script_path)]
    return python_path, ["-u", str(script_path)]


def launch(script_path: Path, work_dir: Path, python_path: str = "") -> subprocess.Popen:
    executable, args = command(script_path, python_path)
    return subprocess.Popen(
        [executable] + args, cwd=str(work_dir), env=cleanup_env(),
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
        start_new_session=(os.name != "nt"),
        creationflags=(subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0))


def safe_run_path(run_dir, relative: str) -> Path:
    root = Path(run_dir).resolve()
    path = (root / relative).resolve()
    if path != root and root not in path.parents:
        raise ValueError("产物路径越出本次运行目录")
    return path


def list_artifacts(run_dir) -> list[dict]:
    root = Path(run_dir).resolve()
    artifact_root = root / "产物"
    rows = []
    files = list(artifact_root.rglob("*")) if artifact_root.is_dir() else []
    # 根目录中用户代码直接写出的常见产物也列出，但排除脚本/日志/结果清单。
    excluded_root = {"代码.py", "stdout.log", "运行结果.json"}
    files += [p for p in root.iterdir() if p.is_file() and p.name not in excluded_root]
    for path in files:
        if not path.is_file():
            continue
        try:
            resolved = path.resolve()
            resolved.relative_to(root)
            stat = path.stat()
        except (OSError, ValueError):
            continue
        suffix = path.suffix.lower()
        if suffix in IMAGE_SUFFIXES:
            kind = "image"
        elif suffix in TABLE_SUFFIXES:
            kind = "table"
        elif suffix in HTML_SUFFIXES:
            kind = "html"
        elif suffix in TEXT_SUFFIXES:
            kind = "text"
        else:
            kind = "binary"
        rows.append({
            "name": path.name,
            "relative": path.relative_to(root).as_posix(),
            "size": stat.st_size,
            "mtime": stat.st_mtime,
            "kind": kind,
            "path": str(path),
        })
    rows.sort(key=lambda row: row["mtime"], reverse=True)
    return rows


def read_artifact(path, kind: str, max_bytes: int = MAX_FILE_BYTES):
    path = Path(path)
    size = path.stat().st_size
    if size > max_bytes:
        raise ValueError(f"文件 {size} 字节，超过预览上限 {max_bytes}；请用外部程序打开")
    if kind == "image":
        return str(path)
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("无法按 UTF-8/GB18030 解码为文本")
    if kind == "table":
        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        rows = []
        truncated = False
        for index, row in enumerate(reader):
            if index >= MAX_TABLE_ROWS + 1:
                truncated = True
                break
            rows.append(row)
        return {"rows": rows[:MAX_TABLE_ROWS + 1], "truncated": truncated or len(rows) > MAX_TABLE_ROWS + 1,
                "columns": max((len(row) for row in rows), default=0)}
    return text[:max_bytes]


def markdown_to_html(text: str) -> str:
    """优先使用教材模块的 Markdown 渲染；失败时使用转义后的 pre。"""
    try:
        import eva_handbook
        rendered = eva_handbook.markdown_to_html(text)
        if rendered:
            return rendered
    except Exception:
        pass
    import html
    return "<pre style='white-space:pre-wrap'>" + html.escape(text) + "</pre>"


def static_html(path: Path) -> str:
    """读取本地 HTML 供 QTextBrowser；移除脚本/远程资源，不执行 JS。"""
    import html
    text = path.read_text(encoding="utf-8", errors="replace")[:MAX_FILE_BYTES]
    text = re.sub(r"(?is)<(script|iframe|object|embed|link|meta)\b.*?</\1\s*>", "", text)
    text = re.sub(r"(?is)<(script|iframe|object|embed|link|meta)\b[^>]*>", "", text)
    text = re.sub(r"(?i)\son\w+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", "", text)
    text = re.sub(r"(?i)(?:src|href)\s*=\s*(?:\"(?:https?:)?//[^\"]*\"|'(?:https?:)?//[^']*')",
                  "", text)
    # 本地图片仍由 Qt 按 file URL 加载；其余链接不主动打开。
    return text


def save_run_manifest(run: dict, code: str, result: dict):
    path = Path(run["dir"]) / "运行结果.json"
    payload = {"id": run["id"], "code": code, **result}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
