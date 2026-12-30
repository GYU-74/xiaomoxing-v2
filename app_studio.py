# -*- coding: utf-8 -*-
"""应用工坊：AI/用户可授权写入的小项目、进程运行和本地产物。

不是安全沙箱：运行项目代码等于运行当前用户权限的本机代码。
仅监听 127.0.0.1；AI 构建工具只在用户主动启用时提供。
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import quote

import dev_code
import runtime_paths

TEXT_SUFFIXES = {
    ".py", ".html", ".htm", ".css", ".js", ".json", ".md", ".txt", ".csv",
    ".tsv", ".svg", ".xml", ".yaml", ".yml", ".ini", ".cfg", ".sql",
}
DENY_PARTS = {".git", "__pycache__", ".venv", "node_modules", ".idea", ".vscode"}
MAX_FILE_CHARS = 400000
MAX_FILES = 300
AGENT_TASKS_FILE = "agent_tasks.json"
RUNS = {}
RUN_LOCK = threading.RLock()


def apps_root() -> Path:
    root = Path(runtime_paths.data_dir()) / "应用工坊"
    root.mkdir(parents=True, exist_ok=True)
    return root


def app_dir(app_id) -> Path:
    if not re.fullmatch(r"app_[0-9A-Za-z_]{6,80}", str(app_id or "")):
        raise ValueError("无效应用 ID")
    path = (apps_root() / str(app_id)).resolve()
    if path.parent != apps_root().resolve():
        raise ValueError("应用路径越界")
    return path


def _meta_path(app_id):
    return app_dir(app_id) / "app.json"


def load_app(app_id) -> dict:
    path = _meta_path(app_id)
    if not path.is_file():
        raise ValueError("应用不存在：" + str(app_id))
    meta = json.loads(path.read_text(encoding="utf-8"))
    meta["dir"] = str(path.parent)
    return meta


def save_meta(meta):
    path = Path(meta["dir"]) / "app.json"
    payload = {k: v for k, v in meta.items() if k != "dir"}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def list_apps() -> list[dict]:
    rows = []
    root = apps_root()
    for path in root.iterdir():
        if not path.is_dir():
            continue
        try:
            meta = load_app(path.name)
            rows.append(meta)
        except (OSError, ValueError):
            continue
    rows.sort(key=lambda item: item.get("updated", 0), reverse=True)
    return rows[:100]


def create_app(title, template="html") -> dict:
    title = str(title or "我的小应用").strip()[:80] or "我的小应用"
    if template not in ("html", "python", "python_web", "desktop", "blank"):
        raise ValueError("模板只能是 html / python / python_web / desktop / blank")
    app_id = "app_" + time.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6]
    folder = apps_root() / app_id
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "产物").mkdir(exist_ok=True)
    now = time.time()
    entry = {"html": "index.html", "python": "app.py", "python_web": "app.py",
             "desktop": "desktop.py", "blank": "README.md"}[template]
    meta = {"id": app_id, "title": title, "template": template,
            "entry": entry,
            "created": now, "updated": now}
    save_meta({**meta, "dir": str(folder)})
    if template == "html":
        write_file(app_id, "index.html", html_template(title))
    elif template == "python":
        write_file(app_id, "app.py", python_console_template(title))
    elif template == "python_web":
        write_file(app_id, "app.py", python_template(title))
        write_file(app_id, "index.html", python_index_template(title))
        helper = runtime_paths.helper_path("studio_web.py")
        if helper.is_file():
            (folder / "studio_web.py").write_bytes(helper.read_bytes())
    elif template == "desktop":
        write_file(app_id, "desktop.py", desktop_template(title))
    else:
        write_file(app_id, "README.md", "# " + title + "\n\n在此编写应用。\n")
    return {**meta, "dir": str(folder)}


def safe_rel(relative) -> str:
    text = str(relative or "").replace("\\", "/").strip()
    if not text or text.startswith("/") or re.match(r"^[A-Za-z]:", text):
        raise ValueError("必须是项目内相对路径")
    parts = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ValueError("不允许 .. 路径越界")
        if part in DENY_PARTS:
            raise ValueError("不允许写入目录：" + part)
        parts.append(part)
    if not parts:
        raise ValueError("文件名无效")
    name = parts[-1].lower()
    if name.startswith(".env") or any(s in name for s in ("credential", "secret", "token", "password")):
        raise ValueError("拒绝写入可能含凭据的文件名")
    if Path(name).suffix.lower() not in TEXT_SUFFIXES:
        raise ValueError("AI 构建仅允许文本源码/数据后缀：" + ", ".join(sorted(TEXT_SUFFIXES)))
    return "/".join(parts)


def resolve_project_file(app_id, relative) -> Path:
    root = app_dir(app_id).resolve()
    rel = safe_rel(relative)
    path = (root / rel).resolve()
    if root not in path.parents:
        raise ValueError("文件路径越界")
    return path


def write_file(app_id, relative, content) -> dict:
    path = resolve_project_file(app_id, relative)
    text = str(content or "")
    if len(text) > MAX_FILE_CHARS:
        raise ValueError("单文件超过 400000 字符，请拆分")
    rel = path.relative_to(app_dir(app_id)).as_posix()
    if rel == "app.json":
        # AI 可改标题/入口，但不能借元数据换掉 app_id、目录或创建时间。
        try:
            patch = json.loads(text)
        except (TypeError, ValueError) as exc:
            raise ValueError("app.json 必须是完整合法 JSON") from exc
        if not isinstance(patch, dict):
            raise ValueError("app.json 必须是对象")
        meta = load_app(app_id)
        if "title" in patch:
            meta["title"] = str(patch["title"])[:80] or meta["title"]
        if "entry" in patch:
            # blank 项目允许 README.md；真正运行时再校验 Python/HTML 入口类型。
            meta["entry"] = safe_rel(patch["entry"])
        if "template" in patch and patch["template"] in (
                "html", "python", "python_web", "desktop", "blank"):
            meta["template"] = patch["template"]
        meta["updated"] = time.time()
        save_meta(meta)
    else:
        if rel in ("console.log", AGENT_TASKS_FILE):
            raise ValueError("运行日志和 Agent 任务记录由程序维护，不能覆盖")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        meta = load_app(app_id)
        meta["updated"] = time.time()
        save_meta(meta)
    return {"saved": True, "path": rel,
            "chars": len(text), "absolute_path": str(path)}


def read_file(app_id, relative) -> str:
    path = resolve_project_file(app_id, relative)
    if path.name == AGENT_TASKS_FILE:
        raise ValueError("Agent 任务记录仅供任务面板读取，不作为项目源码")
    if not path.is_file():
        raise ValueError("文件不存在：" + relative)
    if path.stat().st_size > 1024 * 1024:
        raise ValueError("文件超过 1 MiB，请在外部编辑器打开")
    return path.read_text(encoding="utf-8", errors="replace")


def list_files(app_id) -> dict:
    root = app_dir(app_id)
    rows = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in DENY_PARTS for part in rel.parts):
            continue
        if path.name in ("console.log", "app.json", AGENT_TASKS_FILE):
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        rows.append({"path": rel.as_posix(), "size": stat.st_size,
                     "mtime": stat.st_mtime,
                     "kind": "artifact" if rel.parts and rel.parts[0] == "产物" else "source"})
    rows.sort(key=lambda row: (row["kind"], row["path"]))
    return {"app": load_app(app_id), "files": rows[:MAX_FILES], "count": len(rows)}


def load_agent_tasks(app_id) -> list:
    path = app_dir(app_id) / AGENT_TASKS_FILE
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Agent 任务记录格式无效")
    return data[-20:]


def save_agent_tasks(app_id, tasks) -> None:
    path = app_dir(app_id) / AGENT_TASKS_FILE
    payload = list(tasks)[-20:]
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def import_folder(source, title="") -> dict:
    """把本地目录中的安全文本源码导入为受控项目副本，不修改原目录。"""
    source = Path(source).expanduser().resolve()
    if not source.is_dir():
        raise ValueError("请选择存在的本地文件夹")
    managed = apps_root().resolve()
    if source == managed or source in managed.parents:
        raise ValueError("不能导入应用工坊自身或其上级目录")
    app = create_app(title or source.name or "导入项目", "blank")
    imported = 0
    skipped = []
    total_chars = 0
    try:
        candidates = sorted((p for p in source.rglob("*") if p.is_file()),
                            key=lambda p: p.as_posix())
        for path in candidates[:5000]:
            if imported >= MAX_FILES:
                skipped.append("达到文件数量上限，其余文件未导入")
                break
            rel = path.relative_to(source).as_posix()
            try:
                if path.is_symlink():
                    raise ValueError("跳过符号链接")
                safe = safe_rel(rel)
                text = path.read_text(encoding="utf-8-sig")
                if len(text) > MAX_FILE_CHARS or total_chars + len(text) > 4_000_000:
                    raise ValueError("文件过大或项目超过 400 万字符")
                write_file(app["id"], safe, text)
                total_chars += len(text)
                imported += 1
            except (ValueError, UnicodeError, OSError) as exc:
                if len(skipped) < 20:
                    skipped.append(f"{rel}：{exc}")
        files = {row["path"] for row in list_files(app["id"])["files"]}
        entry = next((name for name in ("app.py", "main.py", "server.py", "index.html", "desktop.py")
                      if name in files), "README.md")
        meta = load_app(app["id"])
        meta["entry"] = entry
        save_meta(meta)
    except Exception:
        # 已导入的文件保留在项目目录中，交由用户查看或手动删除；不删除原目录。
        raise
    return {"app": load_app(app["id"]), "imported": imported,
            "skipped": skipped, "scanned_limit": len(candidates) > 5000}


def delete_app(app_id):
    stop(app_id)
    # 只删除应用元数据之外的目录由 UI 确认后调用；这里不做递归删除，避免误删。
    raise RuntimeError("为保护文件，应用目录请在文件管理器中手动删除")


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def port_ready(port, timeout=0.12) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def static_url(app) -> str:
    entry = app.get("entry") or "index.html"
    path = app_dir(app["id"]) / entry
    if not path.is_file():
        candidates = [app_dir(app["id"]) / "index.html", app_dir(app["id"]) / "产物" / "index.html"]
        path = next((p for p in candidates if p.is_file()), path)
    if not path.is_file():
        raise ValueError("找不到 HTML 入口：" + entry)
    return path.resolve().as_uri()


def discover_python_entry(app, entry="") -> Path | None:
    """找到明确的 Python 入口；只有一个脚本时允许 AI 省略 entry。"""
    folder = app_dir(app["id"])
    explicit = str(entry or "").strip()
    if explicit:
        rel = safe_rel(explicit)
        if Path(rel).suffix.lower() != ".py":
            raise ValueError("指定的 Python 入口必须是 .py 文件")
        script = folder / rel
        if not script.is_file():
            raise ValueError("指定的 Python 入口不存在：" + rel)
        return script
    configured = str(app.get("entry") or "").strip()
    if configured:
        try:
            rel = safe_rel(configured)
        except ValueError:
            rel = ""
        if rel.lower().endswith(".py") and (folder / rel).is_file():
            return folder / rel
        if rel.lower().endswith((".html", ".htm")) and (folder / rel).is_file():
            # HTML 项目中后来出现的辅助 .py 不应在手动运行时抢占页面。
            return None
    for name in ("app.py", "main.py", "server.py", "desktop.py"):
        if (folder / name).is_file():
            return folder / name
    # 兼容模型直接生成 hello.py、工具.py 等单文件程序；不要把随项目复制的
    # Web 助手或包初始化文件误当成入口。多个候选时必须由模型/用户指定。
    candidates = sorted(
        path for path in folder.glob("*.py")
        if path.is_file() and path.name not in ("studio_web.py", "__init__.py"))
    if len(candidates) == 1:
        return candidates[0]
    return None


def has_python_entry(app, entry="") -> bool:
    explicit = str(entry or "").strip()
    if explicit and not explicit.lower().endswith(".py"):
        return False
    if discover_python_entry(app, entry) is not None:
        return True
    configured = str(app.get("entry") or "").lower()
    if not explicit and configured.endswith((".html", ".htm")):
        return False
    # 多个候选时也交给 start()，由它返回“请指定 entry”，不要误走静态 HTML。
    folder = app_dir(app["id"])
    return any(path.is_file() for path in folder.glob("*.py")
               if path.name not in ("studio_web.py", "__init__.py"))


def _looks_desktop(script: Path, app, text="") -> bool:
    if not text:
        try:
            text = script.read_text(encoding="utf-8", errors="replace")[:30000]
        except OSError:
            text = ""
    if "StudioApp" in text:
        return False
    if app.get("template") == "desktop" or script.name == "desktop.py":
        return True
    # 只用于区分状态显示；真正的运行方式仍由同一个 Python 入口决定。
    return re.search(r"(?m)^\s*(?:from|import)\s+(?:PySide6|PyQt6|PyQt5)\b", text) is not None


def _remember_entry(app_id, entry, kind):
    """记住最近运行入口，供之后手动运行；不改变 created/updated 排序时间。"""
    try:
        meta = load_app(app_id)
        meta["entry"] = entry
        if kind == "console":
            meta["template"] = "python"
        elif kind == "web" and Path(entry).suffix.lower() == ".py":
            meta["template"] = "python_web"
        elif kind == "native":
            meta["template"] = "desktop"
        elif kind == "web":
            meta["template"] = "html"
        save_meta(meta)
    except (OSError, ValueError, TypeError):
        # 元数据损坏不应阻止本次进程运行；AI 写 app.json 时仍会明确报错。
        pass


def _python_kind(script: Path, app) -> str:
    try:
        text = script.read_text(encoding="utf-8", errors="replace")[:30000]
    except OSError:
        text = ""
    if _looks_desktop(script, app, text):
        return "native"
    web_patterns = (
        r"\bStudioApp\s*\(", r"\bHTTPServer\s*\(", r"\bThreadingHTTPServer\s*\(",
        r"\bsocketserver\.(?:Threading)?TCPServer\s*\(",
        r"(?m)^\s*(?:from|import)\s+(?:flask|fastapi|uvicorn|streamlit|aiohttp)\b",
        r"\b(?:app|server)\.run\s*\(", r"\buvicorn\.run\s*\(",
        r"\bserve_forever\s*\(", r"\bstreamlit\s+run\b",
    )
    if any(re.search(pattern, text) for pattern in web_patterns):
        return "web"
    return "console"


def start_static(app, restart=False, entry="") -> dict:
    """启动仅服务本项目的回环静态服务器；HTML/JS 无需 Node。"""
    app_id = app["id"]
    with RUN_LOCK:
        current = RUNS.get(app_id)
        running = bool(current and current["process"].poll() is None)
    if running and not restart:
        return status(app_id)
    if running:
        stop(app_id)
    folder = app_dir(app_id)
    explicit_entry = str(entry or "").strip()
    try:
        entry = safe_rel(explicit_entry or app.get("entry") or "")
    except ValueError:
        entry = ""
    if entry and not entry.lower().endswith((".html", ".htm")):
        if explicit_entry:
            raise ValueError("HTML 入口必须是 .html / .htm 文件")
        # blank 模板的 README.md 不是 Web 入口；允许随后生成 index.html。
        entry = ""
    if explicit_entry and not (folder / entry).is_file():
        raise ValueError("指定的 HTML 入口不存在：" + entry)
    candidates = []
    if entry:
        candidates.append(folder / entry)
    candidates.extend([folder / "index.html", folder / "index.htm",
                       folder / "产物" / "index.html"])
    if not any(path.is_file() for path in candidates):
        raise ValueError("找不到 HTML 入口；请先创建 index.html 或改用 Python 入口")
    port = free_port()
    script = runtime_paths.helper_path("studio_static.py")
    if not script.is_file():
        raise ValueError("缺少 studio_static.py")
    env = dev_code.cleanup_env()
    env["XIAOMOXING_APP_ROOT"] = str(folder)
    env["XIAOMOXING_APP_PORT"] = str(port)
    executable, args = dev_code.command(script, "")
    log_path = folder / "console.log"
    log = open(log_path, "a", encoding="utf-8")
    log.write(f"\n===== static start port {port} =====\n"); log.flush()
    process = subprocess.Popen(
        [executable] + args, cwd=str(folder), env=env,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
        start_new_session=(os.name != "nt"),
        creationflags=(subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0))
    default_page = entry if entry and (folder / entry).is_file() else "index.html"
    _remember_entry(app_id, default_page, "web")
    page_suffix = "" if default_page in ("", "index.html", "index.htm") else quote(default_page)
    state = {"process": process, "port": port, "url": f"http://127.0.0.1:{port}/{page_suffix}",
             "lines": [], "offset": 0, "ready": False, "exit_code": None,
             "log": log, "started": time.time(), "entry": "static",
             "kind": "web", "preview": "embedded", "pid": process.pid}
    with RUN_LOCK:
        RUNS[app_id] = state

    def reader():
        try:
            for line in process.stdout:
                line = line.rstrip("\n")
                with RUN_LOCK:
                    state["lines"].append(line)
                    if len(state["lines"]) > 3000:
                        del state["lines"][:-3000]
                try:
                    log.write(line + "\n"); log.flush()
                except (OSError, ValueError):
                    pass
        except (OSError, ValueError):
            pass
        code = process.wait()
        with RUN_LOCK:
            state["exit_code"] = code
            state["lines"].append(f"[进程退出] code={code}")
        try:
            log.write(f"[进程退出] code={code}\n"); log.close()
        except (OSError, ValueError):
            pass

    reader_thread = threading.Thread(target=reader, daemon=True)
    state["reader_thread"] = reader_thread
    reader_thread.start()
    for _ in range(40):
        if port_ready(port, 0.1):
            state["ready"] = True
            break
        if process.poll() is not None:
            break
        time.sleep(0.05)
    return status(app_id)


def start(app, python_path="", entry="", restart=False) -> dict:
    app_id = app["id"]
    folder = app_dir(app_id)
    script = discover_python_entry(app, entry)
    if script is None:
        candidates = sorted(path.name for path in folder.glob("*.py")
                            if path.name not in ("studio_web.py", "__init__.py"))
        if len(candidates) > 1:
            raise ValueError("项目有多个 Python 文件，请指定 entry；可选：" + "、".join(candidates[:12]))
        raise ValueError("找不到可运行的 Python 入口，请生成 app.py 或指定 entry")
    with RUN_LOCK:
        current = RUNS.get(app_id)
        running = bool(current and current["process"].poll() is None)
    if running and not restart and current.get("entry") == script.name:
        return status(app_id)
    if running:
        stop(app_id)
    kind = _python_kind(script, app)
    _remember_entry(app_id, script.relative_to(folder).as_posix(), kind)
    desktop = kind == "native"
    if kind == "web" and not (folder / "studio_web.py").is_file():
        helper = runtime_paths.helper_path("studio_web.py")
        if helper.is_file() and helper.resolve() != (folder / "studio_web.py").resolve():
            (folder / "studio_web.py").write_bytes(helper.read_bytes())
    port = free_port()
    env = dev_code.cleanup_env()
    old_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(folder) + (os.pathsep + old_pythonpath if old_pythonpath else "")
    env["XIAOMOXING_APP_ID"] = app_id
    env["XIAOMOXING_APP_ROOT"] = str(folder)
    env["XIAOMOXING_APP_PORT"] = str(port)
    executable, args = dev_code.command(script, python_path)
    log_path = folder / "console.log"
    log = open(log_path, "a", encoding="utf-8")
    log.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} start {script.name} port {port} =====\n")
    log.flush()
    process = subprocess.Popen(
        [executable] + args, cwd=str(folder), env=env,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
        start_new_session=(os.name != "nt"),
        creationflags=(subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0))
    state = {"process": process, "stdin": process.stdin,
             "port": (port if kind == "web" else None),
             "url": (f"http://127.0.0.1:{port}/" if kind == "web" else ""),
             "lines": [], "offset": 0, "ready": False, "exit_code": None,
             "log": log, "started": time.time(), "entry": script.name,
             "kind": kind,
             "preview": {"web": "embedded", "native": "native", "console": "terminal"}[kind],
             "pid": process.pid}
    with RUN_LOCK:
        RUNS[app_id] = state

    def reader():
        try:
            for line in process.stdout:
                line = line.rstrip("\n")
                with RUN_LOCK:
                    state["lines"].append(line)
                    if len(state["lines"]) > 3000:
                        del state["lines"][:-3000]
                try:
                    log.write(line + "\n"); log.flush()
                except (OSError, ValueError):
                    pass
        except (OSError, ValueError):
            pass
        code = process.wait()
        with RUN_LOCK:
            state["exit_code"] = code
            state["lines"].append(f"[进程退出] code={code}")
        try:
            log.write(f"[进程退出] code={code}\n"); log.close()
        except (OSError, ValueError):
            pass

    reader_thread = threading.Thread(target=reader, daemon=True)
    state["reader_thread"] = reader_thread
    reader_thread.start()
    return status(app_id)


def poll(app_id) -> dict:
    with RUN_LOCK:
        state = RUNS.get(app_id)
        if not state:
            return {"running": False, "lines": [], "ready": False,
                    "kind": "none", "preview": "none", "url": "", "port": None}
        code = state["process"].poll()
        thread = state.get("reader_thread")
        draining = False
        if code is not None and thread is not None and thread.is_alive():
            since = state.setdefault("drain_since", time.time())
            draining = time.time() - since < 1.5
        elif code is None:
            state.pop("drain_since", None)
        new_lines = state["lines"][state["offset"]:]
        state["offset"] = len(state["lines"])
        if code is not None and state["exit_code"] is None:
            state["exit_code"] = code
        running = code is None or draining
        if (running and state["kind"] == "web" and not state["ready"]
                and state.get("port") and port_ready(state["port"])):
            state["ready"] = True
        if state["kind"] == "console" and code == 0:
            state["ready"] = True
        return {"running": running, "ready": state["ready"], "url": state["url"],
                "port": state["port"], "exit_code": state["exit_code"],
                "lines": new_lines, "entry": state["entry"],
                "kind": state.get("kind", "web"),
                "preview": state.get("preview", "embedded"),
                "pid": state.get("pid"),
                "elapsed": time.time() - state["started"]}


def process_rows() -> list[dict]:
    """后台进程中心只读快照；不消费日志偏移，也不改变 ready 状态。"""
    with RUN_LOCK:
        items = list(RUNS.items())
    rows = []
    for app_id, state in items:
        process = state.get("process")
        code = process.poll() if process is not None else None
        try:
            meta = load_app(app_id)
            title = meta.get("title") or app_id
        except (OSError, ValueError):
            title = app_id
        rows.append({
            "app_id": app_id,
            "title": title,
            "pid": state.get("pid"),
            "kind": state.get("kind", "unknown"),
            "running": code is None,
            "exit_code": code if code is not None else state.get("exit_code"),
            "url": state.get("url", ""),
            "port": state.get("port"),
            "elapsed": max(0, time.time() - state.get("started", time.time())),
        })
    rows.sort(key=lambda row: (not row["running"], row["title"]))
    return rows


def settle_exit(app_id, timeout=1.0) -> dict:
    """进程已退出时等待管道读取线程收尾，再取最后一批日志。"""
    with RUN_LOCK:
        state = RUNS.get(app_id)
        if not state:
            return {"lines": []}
        thread = state.get("reader_thread")
        exited = state["process"].poll() is not None
    if exited and thread is not None and thread.is_alive():
        thread.join(timeout=max(0.05, timeout))
    return poll(app_id)


def status(app_id) -> dict:
    with RUN_LOCK:
        state = RUNS.get(app_id)
        if not state:
            return {"running": False, "ready": False, "lines": [],
                    "kind": "none", "preview": "none", "url": "", "port": None,
                    "exit_code": None}
        result = poll(app_id)
        result["url"] = state["url"]
        return result


def send_input(app_id, text) -> dict:
    """向仍在运行的当前项目标准输入发送一行，不代表程序一定读取。"""
    data = str(text if text is not None else "")
    if len(data) > 10000:
        raise ValueError("一次最多发送 10000 字符")
    if not data.strip():
        raise ValueError("输入不能为空")
    if not data.endswith("\n"):
        data += "\n"
    with RUN_LOCK:
        state = RUNS.get(app_id)
        if not state or state["process"].poll() is not None:
            raise ValueError("程序已结束，无法发送输入")
        if state.get("kind") != "console":
            raise ValueError("只有控制台 Python 程序支持标准输入；Web/桌面程序请在自己的界面中操作")
        stream = state.get("stdin")
        if stream is None or stream.closed:
            raise ValueError("该程序不接受标准输入")
        try:
            stream.write(data)
            stream.flush()
        except (BrokenPipeError, OSError, ValueError) as exc:
            raise ValueError("标准输入已关闭：" + str(exc)) from exc
        return {"sent": True, "running": True, "chars": len(data)}


def stop(app_id) -> dict:
    with RUN_LOCK:
        state = RUNS.get(app_id)
    if not state:
        return {"stopped": False, "note": "没有运行中的进程"}
    process = state["process"]
    if process.poll() is not None:
        return {"stopped": True, "exit_code": process.returncode}
    try:
        stdin = state.get("stdin")
        if stdin is not None and not stdin.closed:
            stdin.close()
    except (OSError, ValueError):
        pass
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
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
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
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
    return {"stopped": True, "exit_code": process.returncode}


def html_template(title):
    import html
    safe = html.escape(title)
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{safe}</title>
<style>
:root {{ color-scheme:dark; font-family:system-ui,'Microsoft YaHei',sans-serif; }}
body {{ margin:0; background:#0d151e; color:#e7eef5; }}
main {{ max-width:760px; margin:8vh auto; padding:32px; background:#15212d; border:1px solid #2a3d4e; border-radius:16px; }}
h1 {{ margin-top:0; color:#7db8ff; }}
.row {{ display:flex; gap:10px; }}
input {{ flex:1; padding:12px; border-radius:8px; border:1px solid #3b5267; background:#0b131b; color:#fff; }}
button {{ padding:11px 18px; border:0; border-radius:8px; background:#347fd1; color:white; cursor:pointer; }}
li {{ padding:12px; margin:8px 0; background:#0e1821; border-radius:8px; }}
small {{ color:#93a8ba; }}
</style></head><body><main>
<h1>{safe}</h1><p>这个应用由小模型应用工坊生成，直接在本机运行，无需 Node。</p>
<div class="row"><input id="task" placeholder="输入一件要记录的事"><button id="add">添加</button></div>
<ul id="list"></ul><small id="count">0 项</small>
</main><script>
const task=document.querySelector('#task'), list=document.querySelector('#list');
function add(){{ const text=task.value.trim(); if(!text)return;
 const li=document.createElement('li'); li.textContent=text; list.appendChild(li); task.value='';
 document.querySelector('#count').textContent=list.children.length+' 项'; }}
document.querySelector('#add').onclick=add;
task.addEventListener('keydown',e=>{{if(e.key==='Enter')add();}});
</script></body></html>"""


def desktop_template(title):
    import json
    return f'''# -*- coding: utf-8 -*-
"""应用工坊桌面程序模板；使用随包/当前 Python 的 PySide6。"""
import sys
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
                               QLineEdit, QPushButton, QListWidget, QLabel)

app = QApplication(sys.argv)
window = QWidget()
window.setWindowTitle({json.dumps(title, ensure_ascii=False)})
window.resize(680, 520)
layout = QVBoxLayout(window)
title_label = QLabel({json.dumps(title, ensure_ascii=False)})
title_label.setStyleSheet("font-size:22px;color:#7db8ff;font-weight:bold")
layout.addWidget(title_label)
row = QHBoxLayout()
entry = QLineEdit(); entry.setPlaceholderText("输入一条待办")
button = QPushButton("添加")
row.addWidget(entry); row.addWidget(button); layout.addLayout(row)
items = QListWidget(); layout.addWidget(items)
count = QLabel("0 项"); layout.addWidget(count)

def add_item():
    text = entry.text().strip()
    if not text:
        return
    items.addItem(text); entry.clear()
    count.setText(str(items.count()) + " 项")

button.clicked.connect(add_item)
entry.returnPressed.connect(add_item)
window.show()
sys.exit(app.exec())
'''


def python_console_template(title):
    import json
    return f'''# -*- coding: utf-8 -*-
"""{title}：Python 控制台程序示例。运行结果显示在下方终端。"""
from pathlib import Path

print({json.dumps(title, ensure_ascii=False)} + " 已启动")
out = Path("产物")
out.mkdir(exist_ok=True)
path = out / "运行结果.txt"
path.write_text("程序运行成功。\\n", encoding="utf-8")
print("已生成：" + str(path))
print("Python 控制台程序执行完毕。")
'''


def python_index_template(title):
    import html
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>
<style>body{{font-family:system-ui,'Microsoft YaHei';background:#0d151e;color:#e7eef5;padding:40px}}
main{{max-width:760px;margin:auto;background:#15212d;padding:28px;border-radius:14px;border:1px solid #2a3d4e}}
button{{padding:10px 16px;border:0;border-radius:8px;background:#347fd1;color:white}}pre{{white-space:pre-wrap}}</style></head>
<body><main><h1>{html.escape(title)}</h1><p>Python 标准库后端已连接到这个页面。</p>
<button id="hello">请求 /api/hello</button><pre id="out">等待请求…</pre></main>
<script>document.querySelector('#hello').onclick=async()=>{{
 const r=await fetch('/api/hello'); document.querySelector('#out').textContent=JSON.stringify(await r.json(),null,2);
}};</script></body></html>"""


def python_template(title):
    import json
    return f'''# -*- coding: utf-8 -*-
"""仅使用 Python 标准库和随项目复制的 studio_web.py。"""
from studio_web import StudioApp

app = StudioApp({json.dumps(title, ensure_ascii=False)})

@app.get("/api/hello")
def hello(query):
    return {{"ok": True, "message": "Python 后端已运行"}}

@app.post("/api/echo")
def echo(payload):
    return {{"received": payload}}

if __name__ == "__main__":
    app.run()
'''
