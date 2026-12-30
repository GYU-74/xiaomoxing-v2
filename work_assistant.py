# -*- coding: utf-8 -*-
"""AI 实战工具循环：默认只读检索 + 限定目录交付。

右侧工作栏和实战不提供代码执行；只有用户显式点击“AI 构建并运行”后，
当前应用项目才额外开放受控文本写入与 app_run/app_stop。工具参数与结果都有
长度上限；连接信息只返回名称/类型/主机，不返回 Token 或完整带凭据 URL。
"""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import app_studio
import connected_sources
import eva_handbook
import field_work
import runtime_paths
import work_trace
from bus import Bus
from group_chat import CancelToken, generate_external_response

MAX_ROUNDS = 6
MAX_TOOL_RESULT = 50000
MAX_DELIVERY = 200000


class WorkToolError(RuntimeError):
    pass


def tool_specs(allow_build=False):
    def fn(name, description, properties, required=None):
        return {"type": "function", "function": {
            "name": name, "description": description,
            "parameters": {"type": "object", "properties": properties,
                            "required": required or []}}}
    specs = [
        fn("handbook_search", "只读搜索内置 EVA 训练手册、总计划和 41 条维修病历。返回章节、行号和片段。",
           {"query": {"type": "string", "description": "关键词或病历号，如 L-03 naked_acc"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 10}}, ["query"]),
        fn("archive_search", "搜索本机长期记忆归档中的历史群聊/单聊。无命中时如实返回空列表。",
           {"query": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 10}}, ["query"]),
        fn("knowledge_search", "搜索已导入的本机教材/知识库，返回命中片段及来源。",
           {"query": {"type": "string"}, "top": {"type": "integer", "minimum": 1, "maximum": 6}}, ["query"]),
        fn("runtime_status", "读取本机接口总线和细胞生态运行的只读状态；不会启动、停止或推进运行。", {}),
        fn("list_connections", "列出仓库/云盘连接名称、类型、启用状态和脱敏主机；不返回任何凭据。", {}),
        fn("training_runs", "列出最近本地训练运行及状态、adapter 是否存在；不会启动或停止训练。",
           {"limit": {"type": "integer", "minimum": 1, "maximum": 10}}),
        fn("save_delivery", "把任务交付草稿保存到 XiaoMoXingData/实战验收/交付物 的新建文件。不能覆盖已有文件。",
           {"title": {"type": "string", "description": "文件名标题，不含路径"},
            "content": {"type": "string", "description": "完整 Markdown 或文本交付内容"}},
           ["title", "content"]),
    ]
    if allow_build:
        specs.extend([
            fn("app_list_files", "列出当前应用项目中的源码和产物文件。", {}),
            fn("app_read_file", "读取当前应用项目内的文本文件。",
               {"path": {"type": "string"}}, ["path"]),
            fn("app_write_file", "在当前应用项目内新建或更新文本源码文件；不能越出项目目录，不能写密钥文件。",
               {"path": {"type": "string", "description": "相对路径，如 index.html、app.py、style.css"},
                "content": {"type": "string", "description": "完整文件内容，不是片段或 diff"}},
               ["path", "content"]),
            fn("app_run", "运行当前应用。HTML 项目启动本地静态服务；Python 项目使用随包/所选 Python；"
                          "PySide6 桌面项目打开独立窗口。Web 服务只监听 127.0.0.1。"
                          "返回 URL（桌面程序为空）、kind、进程和新增控制台输出。",
               {"entry": {"type": "string", "description": "可选入口，如 app.py；HTML 项目忽略"}}),
            fn("app_stop", "停止当前应用的运行进程。", {}),
        ])
    return specs


def _clip(value, limit=MAX_TOOL_RESULT):
    text = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
    if len(text) > limit:
        text = text[:limit] + "\n…[结果已截断]"
    return text


def _safe_host(url):
    try:
        parsed = urlsplit(str(url or ""))
        return parsed.hostname or ""
    except ValueError:
        return ""


def _list_connections():
    try:
        profiles = connected_sources.load_profiles()
    except Exception as exc:
        return {"error": "连接配置读取失败：" + str(exc)[:300]}
    rows = []
    for p in profiles:
        rows.append({"name": p.get("name") or p.get("id"), "kind": p.get("kind"),
                     "enabled": bool(p.get("enabled", True)),
                     "host": _safe_host(p.get("url")) if p.get("kind") == "webdav" else "",
                     "note": "凭据未返回"})
    return {"connections": rows, "count": len(rows)}


def _training_runs(limit=5):
    rows = []
    root = Path(runtime_paths.data_dir()) / "模型训练" / "训练运行"
    if not root.is_dir():
        return {"runs": []}
    paths = [p for p in root.iterdir() if p.is_dir()]
    for path in sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
        status = {}
        try:
            status = json.loads((path / "status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        rows.append({"run": path.name, "state": status.get("state"),
                     "message": str(status.get("message") or "")[:300],
                     "adapter_ready": (path / "adapter").is_dir(),
                     "created": time.strftime("%Y-%m-%d %H:%M", time.localtime(path.stat().st_mtime))})
    return {"runs": rows}


def execute_tool(name, args, context=None):
    """同步执行只读工具，以及显式授权的应用项目工具。"""
    context = context or {}
    args = args if isinstance(args, dict) else {}
    app_names = {"app_list_files", "app_read_file", "app_write_file", "app_run", "app_stop"}
    if name in app_names and not context.get("allow_build"):
        raise WorkToolError("未启用应用构建；只有用户点击 AI 构建并运行后才可使用")
    if name in app_names and not context.get("app_id"):
        raise WorkToolError("没有当前应用项目")
    if name == "handbook_search":
        query = str(args.get("query") or "").strip()[:300]
        if not query:
            raise WorkToolError("query 不能为空")
        return {"query": query, "hits": eva_handbook.search(query, limit=min(10, int(args.get("limit") or 6)))}
    if name == "archive_search":
        import memory_archive
        query = str(args.get("query") or "").strip()[:300]
        if not query:
            raise WorkToolError("query 不能为空")
        store = context.get("archive") or memory_archive.MemoryArchive()
        result = store.query(text=query, limit=min(10, int(args.get("limit") or 6)))
        return {"total": result["total"], "rows": [
            {"time": time.strftime("%Y-%m-%d %H:%M", time.localtime(r["ts"])),
             "source": r["source"], "name": r["name"],
             "session_title": r["session_title"], "content": r["content"][:3000]}
            for r in result["rows"]]}
    if name == "knowledge_search":
        bus = context.get("bus") or Bus(timeout=25)
        query = str(args.get("query") or "").strip()[:300]
        if not query:
            raise WorkToolError("query 不能为空")
        return bus.knowledge_search(query, top=min(6, int(args.get("top") or 4)))
    if name == "runtime_status":
        bus = context.get("bus") or Bus(timeout=15)
        status = bus.status()
        brief = None
        try:
            brief = bus.runs()
        except Exception:
            pass
        return {"status": status, "runs_brief": brief}
    if name == "list_connections":
        return _list_connections()
    if name == "training_runs":
        return _training_runs(max(1, min(10, int(args.get("limit") or 5))))
    if name == "save_delivery":
        title = str(args.get("title") or "").strip()
        content = str(args.get("content") or "")
        if not title or not content.strip():
            raise WorkToolError("title 和 content 不能为空")
        if len(content) > MAX_DELIVERY:
            raise WorkToolError("交付内容超过 200000 字符，请拆分")
        stem = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", title)[:60].strip("._")
        if not stem:
            raise WorkToolError("标题没有可用文件名字符")
        folder = field_work.base_dir() / "交付物"
        folder.mkdir(parents=True, exist_ok=True)
        filename = time.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6] + "_" + stem + ".md"
        path = folder / filename
        # O_EXCL：永远不覆盖已有交付。
        with path.open("x", encoding="utf-8") as f:
            f.write(content)
        return {"saved": True, "file": filename, "path": str(path),
                "note": "仅保存到实战交付目录，未同步、未入库、未执行"}
    if name == "app_list_files":
        return app_studio.list_files(context["app_id"])
    if name == "app_read_file":
        return {"path": args.get("path"), "content": app_studio.read_file(context["app_id"], args.get("path"))}
    if name == "app_write_file":
        result = app_studio.write_file(context["app_id"], args.get("path"), args.get("content"))
        context.setdefault("written_files", []).append(result["path"])
        if context.get("on_app_changed"):
            context["on_app_changed"]("write", result)
        return result
    if name == "app_run":
        result = run_app(context, args)
        return result
    if name == "app_stop":
        result = app_studio.stop(context["app_id"])
        if context.get("on_app_changed"):
            context["on_app_changed"]("stop", result)
        return result
    raise WorkToolError("未允许的工具：" + str(name)[:80])


def _missing_dependency(lines):
    """识别常见 ModuleNotFoundError，给模型可执行的修复方向而非安装命令。"""
    for line in lines or []:
        match = re.search(r"ModuleNotFoundError:\s*No module named ['\"]([^'\"]+)['\"]", str(line))
        if match:
            module = match.group(1).split(".")[0]
            friendly = {"flask": "Flask", "fastapi": "FastAPI", "uvicorn": "uvicorn",
                        "streamlit": "Streamlit", "requests": "requests",
                        "pandas": "pandas", "numpy": "numpy", "PIL": "Pillow"}.get(module, module)
            return (f"缺少第三方模块 {module}（{friendly}）。当前便携运行时未保证安装它；"
                    "请优先改用标准库/已内置模块重写，或明确告诉用户需要自行安装，"
                    "不要假装已经安装，也不要执行 pip 或任意 shell。")
    return ""


def _project_build_context(app_id):
    """多轮修改时提供当前项目源码；仅限白名单文本源码，不含日志/产物。"""
    app = app_studio.load_app(app_id)
    files = app_studio.list_files(app_id)["files"]
    parts = []
    total = 0
    for row in files:
        rel = row["path"]
        if rel.startswith("产物/") or rel in ("README.md", "studio_web.py"):
            continue
        if not rel.lower().endswith((".py", ".html", ".htm", ".css", ".js")):
            continue
        try:
            content = app_studio.read_file(app_id, rel)
        except (OSError, ValueError):
            continue
        if total + len(content) > 24000:
            parts.append("[其余源码因上下文长度未展开；可用 app_read_file 按需读取]")
            break
        total += len(content)
        parts.append(f"--- {rel} ---\n{content}")
    entry = app.get("entry") or ""
    return ("当前项目已有文件（可能包含上一轮代码）。修改时优先在现有文件基础上做完整替换，"
            "不要重新创建无关项目；需要未展开文件时先调用 app_read_file。"
            f"当前记住的入口：{entry}\n" + "\n".join(parts))[:30000]


def run_app(context, args=None, timeout=None):
    """运行当前项目并等待可判断的结果；供工具和代码块兼容模式共用。"""
    args = args or {}
    app = app_studio.load_app(context["app_id"])
    entry_name = str(args.get("entry") or "").strip()
    if not entry_name and context.get("written_files"):
        # 本轮新写的文件代表用户当前目标，避免旧 app.py 抢占新 HTML 页面。
        written = list(dict.fromkeys(context["written_files"]))
        py_written = [p for p in written if p.lower().endswith(".py")]
        html_written = [p for p in written if p.lower().endswith((".html", ".htm"))]
        if py_written:
            preferred = next((p for p in ("app.py", "main.py", "server.py")
                              if p in py_written), "")
            if preferred:
                entry_name = preferred
            elif len(py_written) == 1:
                entry_name = py_written[0]
            # 本轮写了多个脚本且没有主入口时，不猜“最后一个”；交由 start()
            # 返回明确错误，要求模型在下一轮指定 entry。
        elif html_written:
            python_web_entry = app_studio.discover_python_entry(app)
            if (app.get("template") == "python_web" and python_web_entry is not None
                    and app_studio._python_kind(python_web_entry, app) == "web"):
                entry_name = python_web_entry.name
            else:
                entry_name = "index.html" if "index.html" in html_written else html_written[-1]
    if app_studio.has_python_entry(app, entry_name):
        result = app_studio.start(app, context.get("python_path", ""), entry_name, restart=True)
    else:
        result = app_studio.start_static(app, restart=True, entry=entry_name)
    kind = result.get("kind", "web")
    if timeout is None:
        timeout = {"console": 20, "web": 10, "native": 3}.get(kind, 10)
    deadline = time.time() + max(1, float(timeout))
    accumulated = list(result.get("lines") or [])
    while time.time() < deadline:
        current = app_studio.poll(app["id"])
        accumulated.extend(current.get("lines") or [])
        result.update({k: current.get(k) for k in
                       ("ready", "running", "exit_code", "url", "port", "entry",
                        "kind", "preview", "pid")})
        if kind == "console" and not current.get("running"):
            break
        if kind == "web" and (current.get("ready") or not current.get("running")):
            break
        if kind == "native" and current.get("running"):
            break
        if not current.get("running") and current.get("exit_code") is not None:
            break
        time.sleep(0.12)
    if not result.get("running") and result.get("exit_code") is not None:
        final = app_studio.settle_exit(app["id"])
        accumulated.extend(final.get("lines") or [])
        result.update({k: final.get(k) for k in ("exit_code", "ready", "running")})
    result["lines"] = accumulated[-120:]
    result["completed"] = bool(kind == "console" and not result.get("running")
                               and result.get("exit_code") is not None)
    result["success"] = bool(
        (kind == "console" and result.get("exit_code") == 0)
        or (kind == "web" and result.get("ready"))
        or (kind == "native" and result.get("running")))
    if result["success"]:
        result["status_text"] = {
            "console": "Python 程序执行成功并正常退出",
            "web": "Web 服务已启动，页面可访问",
            "native": "桌面进程已启动，应查看独立窗口",
        }[kind]
    elif kind == "console" and result.get("exit_code") not in (None, 0):
        result["error"] = f"Python 退出码 {result['exit_code']}；请根据 lines 中的 traceback 修复"
    elif kind == "web" and not result.get("running"):
        result["error"] = f"Web 进程退出，代码 {result.get('exit_code')}；请根据 lines 修复"
    elif kind == "web":
        result["error"] = "等待端口就绪超时；请检查是否监听 127.0.0.1 和 XIAOMOXING_APP_PORT"
    elif kind == "console":
        result["error"] = (f"控制台程序超过 {timeout:g} 秒仍在运行，可能正在等待标准输入或属于长任务；"
                           "这不是退出崩溃，不要重复启动。若用户需要交互，请让其在终端输入框发送内容，"
                           "或停止进程后改为 HTML 界面。")
    dependency = _missing_dependency(result.get("lines"))
    if dependency:
        result["missing_dependency"] = dependency
        result["error"] = (str(result.get("error") or "Python 未能运行") + "。" + dependency)
    if context.get("on_app_changed"):
        context["on_app_changed"]("run", result)
    return result


_FENCE_RE = re.compile(
    r"(?ms)^[ \t]*```(?P<lang>[A-Za-z0-9_+.-]*)(?P<info>[^\n`]*)\n"
    r"(?P<code>.*?)(?:^[ \t]*```[ \t]*$|\Z)")
_CODE_SUFFIXES = {".py", ".html", ".htm", ".css", ".js", ".json", ".md", ".txt", ".csv"}


def _fallback_path(lang, info, prefix, index):
    """从 ```python app.py、标题或上一行提取文件名；只接受相对路径。"""
    candidates = []
    info = str(info or "").strip()
    for match in re.finditer(
            r"(?i)(?:path|file|filename|title|文件名)\s*=\s*[\"']?([^\s\"'<>]+)", info):
        candidates.append(match.group(1))
    if info:
        candidates.extend(re.findall(r"[^\s`\"'<>]+", info))
    previous = [line.strip() for line in prefix.strip().splitlines() if line.strip()]
    if previous:
        line = previous[-1]
        candidates.extend(re.findall(
            r"(?i)([A-Za-z0-9_\-\u4e00-\u9fff./]+\.(?:py|html?|css|js|json|md|txt|csv))", line))
    for candidate in candidates:
        candidate = candidate.strip("`*_ :：()[]【】")
        try:
            rel = app_studio.safe_rel(candidate)
        except ValueError:
            # 越界/密钥路径留给写入阶段报错；明显不是文件名的 token 则忽略。
            if "/" in candidate or "\\" in candidate or candidate.lower().startswith(".env"):
                return candidate
            continue
        if Path(rel).suffix.lower() in _CODE_SUFFIXES:
            return rel
    language = (lang or "").lower()
    return {"python": "app.py", "py": "app.py", "html": "index.html",
            "htm": "index.html", "css": "style.css", "javascript": "script.js",
            "js": "script.js"}.get(language, "")


def parse_code_blocks(content):
    matches = list(_FENCE_RE.finditer(content or ""))
    parsed = []
    for match in matches:
        lang = (match.group("lang") or "").lower()
        code = match.group("code")
        if not code.strip():
            continue
        info = match.group("info") or ""
        before = content[:match.start()]
        explicit = bool(re.search(
            r"(?i)(?:path|file|filename|title|文件名)\s*=\s*[\"']?[^\s\"'=]+\.(?:py|html?|css|js|json|md|txt|csv)"
            r"|[A-Za-z0-9_\-\u4e00-\u9fff./]+\.(?:py|html?|css|js|json|md|txt|csv)",
            info))
        if not explicit:
            previous = [line.strip() for line in before.strip().splitlines() if line.strip()]
            if previous and re.search(r"(?i)[A-Za-z0-9_\-\u4e00-\u9fff./]+\.(?:py|html?|css|js|json|md|txt|csv)", previous[-1]):
                explicit = True
        path = _fallback_path(lang, info, before, len(parsed))
        if not path:
            continue
        parsed.append({"path": path, "content": code.rstrip("\n") + "\n",
                       "language": lang, "explicit": explicit})
    counts = {}
    for block in parsed:
        counts[block["path"]] = counts.get(block["path"], 0) + 1
    for path, count in counts.items():
        if count > 1 and not any(b["explicit"] and b["path"] == path for b in parsed):
            raise WorkToolError(f"模型返回了多个未标明文件名的代码块（{path}）；请在每个代码块旁标明完整相对路径")
    # 同名块若都有显式路径，可能是分段修订；后者覆盖前者，保持出现顺序。
    unique = {}
    for block in parsed:
        unique[block["path"]] = block
    return list(unique.values())


def _fallback_build(content, context, events, on_event):
    """把纯代码回复转成受控写文件 + 运行；返回给下一轮模型的用户消息。"""
    try:
        blocks = parse_code_blocks(content)
        if not blocks:
            return "", False
        written = []
        for block in blocks:
            args = {"path": block["path"], "content": block["content"]}
            result = execute_tool("app_write_file", args, context)
            written.append(result["path"])
            event = _event("app_write_file", {"path": result["path"]}, True,
                           f"代码块已保存：{result['path']}", result)
            events.append(event)
            if on_event:
                on_event(event)
        py_files = [p for p in written if p.lower().endswith(".py")]
        html_files = [p for p in written if p.lower().endswith((".html", ".htm"))]
        entry = ""
        if py_files:
            for preferred in ("app.py", "main.py", "server.py"):
                if preferred in py_files:
                    entry = preferred
                    break
            if not entry and len(py_files) == 1:
                entry = py_files[0]
            if not entry:
                # 把可纠正的歧义作为本轮工具错误反馈给模型，而不是直接终止
                # 整个构建；模型下一轮可用 app_run(entry=...) 或补 app.py。
                run_result = {"success": False, "running": False,
                              "error": "多个 Python 文件且没有主入口，请在 app_run 指定 entry",
                              "lines": []}
                event = _event("app_run", {"entry": ""}, False,
                               run_result["error"], run_result)
                events.append(event)
                if on_event:
                    on_event(event)
                feedback = json.dumps({"written": written, "run": _redact_app_paths(run_result, context)},
                                      ensure_ascii=False)
                return feedback + "\n请在下一轮用 app_run 的 entry 指定主 Python 文件，不要重复写无关文件。", False
        elif html_files:
            entry = "index.html" if "index.html" in html_files else html_files[0]
        run_result = run_app(context, {"entry": entry} if entry else {})
        event = _event("app_run", {"entry": entry}, bool(run_result.get("success")),
                       run_result.get("status_text") or run_result.get("error") or "运行结束",
                       run_result)
        events.append(event)
        if on_event:
            on_event(event)
        model_result = _redact_app_paths(run_result, context)
        feedback = json.dumps({"written": written, "entry": entry or None,
                                "run": model_result}, ensure_ascii=False)
        instruction = (
            "以上是你刚返回的代码块经系统保存后的真实运行结果。"
            "若 success=false，请根据 error 和 lines 输出完整修复代码块，并在代码块信息或上一行标明文件路径；"
            "若 success=true，不要再重复代码，也不要再次运行，直接简要说明已实现功能、运行状态和限制。")
        return feedback + "\n" + instruction, bool(run_result.get("success"))
    except Exception as exc:
        error_text = _redact_app_paths(str(exc), context)
        feedback = json.dumps({"error": error_text[:4000]}, ensure_ascii=False)
        return feedback + "\n请修正后重新返回完整代码块，并标明相对路径；不要声称已运行成功。", False


def _tools_unsupported(exc):
    text = str(exc)
    return ("HTTP 400" in text and bool(re.search(
        r"(?i)tools?|tool_choice|function[ _-]?call", text)))


def _redact_app_paths(value, context):
    """发往外部模型前移除本机目录；Qt 本地观测仍保留原始结果。"""
    roots = []
    app_id = context.get("app_id")
    if app_id:
        try:
            roots.append((app_studio.app_dir(app_id), "<项目>"))
        except (OSError, ValueError):
            pass
    try:
        roots.append((Path(runtime_paths.data_dir()).resolve(), "<数据目录>"))
        roots.append((Path(runtime_paths.resource_dir()).resolve(), "<程序目录>"))
        roots.append((Path.home().resolve(), "<用户目录>"))
    except (OSError, RuntimeError):
        pass

    def clean(node):
        if isinstance(node, dict):
            return {str(k): clean(v) for k, v in node.items()}
        if isinstance(node, (list, tuple)):
            return [clean(v) for v in node]
        if isinstance(node, Path):
            node = str(node)
        if isinstance(node, str):
            for root, label in roots:
                variants = {str(root), root.as_posix()}
                if os.name == "nt":
                    variants.add(str(root).replace("/", "\\"))
                for variant in variants:
                    if variant:
                        node = node.replace(variant, label)
        return node
    return clean(value)


def _event(name, args, ok, summary, result=None):
    event = {"type": "tool_done", "name": name,
             "argument": json.dumps(args, ensure_ascii=False)[:1000],
             "ok": bool(ok), "summary": str(summary)[:1000]}
    if name == "save_delivery" and ok and isinstance(result, dict):
        event["artifact_path"] = result.get("path")
    return event


SYSTEM_PROMPT = """你是小模型工作台里的实战成员，不是只会聊天的客服。
你可以通过提供的只读工具查手册、历史归档、知识库、训练与运行状态，也可把交付保存到限定目录。
工作规则：
1. 需要事实依据时先调用工具；不要编造病历、来源、运行状态、历史记录或连接。
2. 工具返回错误或没有命中时，明确说明，不要假装查询成功。
3. 不索取或输出 Token、API Key、密码、完整带凭据 URL；不执行代码或 shell 命令。
4. 保存文件不等于同步、入库或训练完成；只有工具明确返回 saved=true 才能说已保存。
5. 最终回答先给结论，再列依据/来源和未完成项。回答简洁但完整。
"""


BUILD_SYSTEM_PROMPT = SYSTEM_PROMPT + """

你已获得当前“应用工坊”项目的显式构建授权，可以使用 app_list_files/app_read_file/
app_write_file/app_run/app_stop。覆盖通用规则中“不执行代码”的限制：允许通过
app_run 运行当前项目，但仍不能执行任意 shell、不能读取项目外文件。规则：
1. 用户要程序时，优先做无需安装的 HTML/CSS/JavaScript 单页应用；不要引用 CDN、Node、npm、React、Streamlit。
2. 先判断程序类型：计算、文本/CSV/JSON 处理、小工具等用普通 Python，直接 print 和写“产物/”，
   不要为了做控制台工具而引入 HTTP 服务。确需网页后端时才用标准库和 studio_web.py，静态页面 index.html；
   路由示例：@app.get('/api/hello')、@app.post('/api/echo')，最后 app.run()。
3. 每次写完整文件，不返回 diff 或省略号。写完用 app_run 运行，检查 success、completed、exit_code、
   URL、ready、running、kind、lines。普通 Python 会等待结束，exit_code=0 且 success=true 才算执行成功；
   Web 要 ready=true；桌面只确认进程存活。失败就根据 traceback 修复后重跑。
   若 running=true、completed=false 且只是超过等待时间，说明可能在等待 input 或属于长任务，
   不是崩溃；不要反复重跑，应如实告诉用户可在终端“发送输入”，或停止后改成 HTML 界面。
   遇到 missing_dependency，优先改用标准库重写，不要声称已安装第三方包或执行 pip。
4. 若接口不支持 tools 或你没有调用工具：直接返回一个或多个完整 Markdown 代码块。Python 标 ```python app.py，
   HTML 标 ```html index.html，CSS/JS 也标明相对文件名；不要只给操作步骤。系统会保存并运行代码块，
   再把真实结果发给你。不要把多个不同文件塞进同一个代码块，也不要用省略号。
5. 不写密钥、不读取项目外文件、不执行任意 shell。桌面 GUI 可用 PySide6，但会打开独立原生窗口；
   Web 界面才会嵌入应用工坊。若新建 desktop.py，把 app.json 的 entry 保持为 desktop.py；
   若把桌面程序改为 app.py 等入口，必须先更新 app.json。不要假设其他第三方包已安装。
6. 最终给出实际实现的功能、运行地址/退出状态和仍需用户确认的限制。
"""


def run_external(member, instruction, history=None, cancel=None, on_event=None,
                 context=None, max_rounds=MAX_ROUNDS, allow_build=False, system_prompt=None,
                 on_stage=None):
    """真实 OpenAI 兼容 tools 循环，返回 response/tool_events/error。"""
    cancel = cancel or CancelToken()
    context = context or {}
    if allow_build:
        context = {**context, "allow_build": True, "written_files": []}
    prompt = system_prompt or (BUILD_SYSTEM_PROMPT if allow_build else SYSTEM_PROMPT)
    if allow_build and context.get("app_id") and not system_prompt:
        prompt += "\n\n" + _project_build_context(context["app_id"])
    conversation = [{"role": "system", "content": prompt}]
    for item in (history or [])[-12:]:
        if item.get("role") in ("user", "assistant") and item.get("content"):
            limit = 8000 if allow_build else 20000
            conversation.append({"role": item["role"], "content": str(item["content"])[:limit]})
    conversation.append({"role": "user", "content": instruction[:30000]})
    events = []
    started = time.time()

    def stage(phase, message, round_index=0):
        if on_stage:
            on_stage({"phase": phase, "message": str(message),
                      "round": round_index + 1, "time": time.time()})

    for round_index in range(max(1, max_rounds)):
        if cancel.event.is_set():
            from group_chat import GroupStopped
            raise GroupStopped("任务已停止")
        stage("model_request", f"等待模型回应（第 {round_index + 1}/{max(1, max_rounds)} 轮）", round_index)
        try:
            response = generate_external_response(
                member, conversation, cancel=cancel, stream=False,
                tools=tool_specs(allow_build=allow_build))
        except Exception as exc:
            if not (allow_build and round_index == 0 and _tools_unsupported(exc)):
                raise
            # 一些 OpenAI 兼容网关看到 tools/tool_choice 会直接 400。只在构建
            # 模式降级一次：移除 tools，要求模型用带文件名的完整代码块交付。
            stage("fallback", "接口不接受 tools，切换为带文件名的代码块模式", round_index)
            response = generate_external_response(
                member, conversation, cancel=cancel, stream=False, tools=None)
        calls = response.get("tool_calls") or []
        stage("model_response",
              f"模型返回 {len(calls)} 个工具调用" if calls else "模型返回正文", round_index)
        if not calls:
            content = str(response.get("content") or "").strip()
            if not content:
                raise WorkToolError("模型没有返回正文或工具调用")
            if allow_build and context.get("app_id"):
                feedback, ran = _fallback_build(content, context, events, on_event)
                if feedback:
                    if round_index >= max_rounds - 1:
                        raise WorkToolError("代码块已执行，但模型轮次已达上限；请查看终端中的真实结果")
                    conversation.append({"role": "assistant", "content": content})
                    conversation.append({"role": "user", "content": feedback})
                    continue
            return {"response": content, "tool_events": events, "started_at": started}
        if round_index >= max_rounds - 1:
            raise WorkToolError("工具调用轮次已达上限，模型仍未给出最终回答")
        conversation.append({"role": "assistant", "content": response.get("content") or "",
                             "tool_calls": calls})
        for call in calls:
            function = call.get("function") or {}
            name = str(function.get("name") or "")
            raw_args = function.get("arguments") or "{}"
            tool_started = time.perf_counter()
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                if not isinstance(args, dict):
                    raise WorkToolError("工具参数必须是 JSON 对象")
                work_trace.emit("tool", "start", name, "调用工具", {"arguments": args},
                                trace={"call_id": call.get("id"), "round": round_index + 1})
                stage("tool_start", f"执行工具 {name}", round_index)
                result = execute_tool(name, args, context=context)
                if name == "handbook_search":
                    hits = result.get("hits", [])
                    summary = f"命中 {len(hits)} 条"
                elif name == "archive_search":
                    summary = f"共 {result.get('total', 0)} 条，返回 {len(result.get('rows', []))} 条"
                elif name == "knowledge_search":
                    summary = "知识库检索完成"
                elif name == "save_delivery":
                    summary = "已保存：" + str(result.get("file") or "")
                elif name == "app_write_file":
                    summary = "已写入：" + str(result.get("path") or "")
                elif name == "app_run":
                    summary = str(result.get("status_text") or result.get("error") or "运行结束")
                elif name == "app_stop":
                    summary = "应用进程已停止"
                else:
                    summary = "读取完成"
                event = _event(name, args, True, summary, result)
                work_trace.emit("tool", "done", name, summary,
                                {"arguments": args, "result": result, "call_id": call.get("id")},
                                ok=True, elapsed_ms=(time.perf_counter() - tool_started) * 1000,
                                trace={"call_id": call.get("id"), "round": round_index + 1})
                model_result = (_redact_app_paths(result, context)
                                if name.startswith("app_") else result)
                content = _clip(model_result)
            except Exception as exc:
                error_text = str(exc)[:2000]
                if name.startswith("app_"):
                    error_text = _redact_app_paths(error_text, context)
                content = json.dumps({"error": error_text,
                                      "note": "工具未成功执行；请如实说明，不要伪造结果。"}, ensure_ascii=False)
                event = _event(name, args, False, str(exc)[:500])
                work_trace.emit("tool", "error", name, str(exc)[:500],
                                {"arguments": args, "error": str(exc), "call_id": call.get("id")},
                                ok=False, elapsed_ms=(time.perf_counter() - tool_started) * 1000,
                                trace={"call_id": call.get("id"), "round": round_index + 1})
            event["elapsed_ms"] = round((time.perf_counter() - tool_started) * 1000, 1)
            events.append(event)
            if on_event:
                on_event(event)
            conversation.append({"role": "tool", "tool_call_id": call.get("id"),
                                 "name": name, "content": content})
    raise WorkToolError("工具循环未完成")


def run_local_bus(instruction, context=None):
    """未配置外部模型时的真实本机分子链对话；不声称它能自主调用工具。"""
    bus = (context or {}).get("bus") or Bus(timeout=180)
    result = bus.chat(instruction)
    response = (result.get("回答") or result.get("答") or result.get("回复")
                or result.get("文本") or result.get("content") or "")
    if isinstance(response, (dict, list)):
        response = json.dumps(response, ensure_ascii=False)
    return {"response": str(response), "tool_events": [],
            "navigation": [], "started_at": time.time(),
            "note": "本机分子链对话；未获得 OpenAI 工具调用能力，规则中的工具项不会自动通过。"}
