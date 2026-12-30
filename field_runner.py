# -*- coding: utf-8 -*-
"""实战运行编排：API/本机逐题执行，LoRA 每个 adapter 独立子进程执行。"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import field_work
import local_training
import runtime_paths
import work_assistant
import work_trace
from group_chat import CancelToken, GroupStopped, GroupStore, normalize_member


def _members():
    try:
        store = GroupStore()
        return [normalize_member(m) for m in store.data.get("members", []) if m.get("enabled", True)]
    except Exception:
        return []


def execute_run(run, cancel=None, progress=None, context=None):
    cancel = cancel or CancelToken()
    context = context or {}
    run_id = run["id"]
    run["status"] = "running"
    field_work.save_run(run)
    members = {m["id"]: m for m in _members()}
    try:
        for target in run["targets"]:
            if cancel.event.is_set():
                run["status"] = "stopped"
                field_work.save_run(run)
                return run_id
            if target["kind"] == "adapter":
                _run_adapter_target(run, target, cancel, progress)
                continue
            for task in run["tasks"]:
                if cancel.event.is_set():
                    run["status"] = "stopped"
                    field_work.save_run(run)
                    return run_id
                if progress:
                    progress({"phase": "task", "target": target["name"], "task": task["title"]})
                started = time.time()
                trace = {"run_id": run_id, "target": target["name"], "task": task["title"],
                         "capture_content": True}
                try:
                    with work_trace.context(trace):
                        work_trace.emit("run", "task_start", target["name"], task["title"],
                                        {"instruction": task["instruction"]})
                        if target["kind"] == "member":
                            member = members.get(target["id"])
                            if not member:
                                raise RuntimeError("成员已删除或停用：" + target["id"])
                            result = work_assistant.run_external(
                                member, task["instruction"], cancel=cancel, context=context,
                                on_event=lambda e: progress and progress({
                                    "phase": "tool", "target": target["name"],
                                    "task": task["title"], "event": e}))
                        else:
                            result = work_assistant.run_local_bus(task["instruction"], context=context)
                    result["started_at"] = started
                except GroupStopped:
                    raise
                except Exception as exc:
                    result = {"response": "", "error": type(exc).__name__ + ": " + str(exc)[:3000],
                              "tool_events": [], "started_at": started}
                saved = field_work.upsert_result(run, target, task, result)
                work_trace.emit("output", "field_result", target["name"],
                                f"{task['title']} · {(saved.get('evaluation') or {}).get('auto_status')}",
                                {"run_id": run_id, "key": saved["key"], "response": saved.get("response"),
                                 "error": saved.get("error"), "evaluation": saved.get("evaluation"),
                                 "tool_events": saved.get("tool_events")},
                                ok=not bool(saved.get("error")), trace=trace)
                if progress:
                    progress({"phase": "result", "key": saved["key"], "run_id": run_id})
        run["status"] = "completed" if not cancel.event.is_set() else "stopped"
        field_work.save_run(run)
        return run_id
    except GroupStopped:
        run["status"] = "stopped"
        field_work.save_run(run)
        return run_id
    except Exception as exc:
        run["status"] = "failed"
        run["fatal_error"] = type(exc).__name__ + ": " + str(exc)[:3000]
        field_work.save_run(run)
        raise


def _run_adapter_target(run, target, cancel, progress):
    adapter, train_run = field_work.adapter_layout(target["path"])
    target["path"] = str(adapter)
    cfg = json.loads((train_run / "run_config.json").read_text(encoding="utf-8"))
    python_path = local_training.resolve_python(cfg.get("python"))
    token = field_work.adapter_token(adapter)
    request = {
        "base_model": cfg["base_model"], "adapter": str(adapter),
        "tasks": [field_work.public_task(t) for t in run["tasks"]],
        "max_new_tokens": 512, "max_length": int(cfg.get("max_length") or 1024),
    }
    folder = field_work.run_path(run["id"])
    request_path = folder / ("request_" + token + ".json")
    output_path = folder / ("output_" + token + ".json")
    stop_file = folder / ("stop_" + token)
    request["stop_file"] = str(stop_file)
    request_path.write_text(json.dumps(request, ensure_ascii=False, indent=2), encoding="utf-8")
    worker = folder / "field_worker.py"
    shutil.copy2(runtime_paths.helper_path("field_worker.py"), worker)
    env = dict(os.environ, PYTHONIOENCODING="utf-8:replace", TOKENIZERS_PARALLELISM="false",
               HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    env.pop("XIAOMOXING_TOKEN", None)
    log_path = folder / ("worker_" + token + ".log")
    with log_path.open("wb") as log:
        process = subprocess.Popen(
            [python_path, "-u", str(worker), "--request", str(request_path),
             "--output", str(output_path)], cwd=str(folder), env=env,
            stdout=log, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        while process.poll() is None:
            if cancel.event.is_set() and not stop_file.exists():
                stop_file.write_text("stop", encoding="ascii")
            time.sleep(0.5)
        if progress:
            progress({"phase": "adapter_done", "target": target["name"], "code": process.returncode})
    rows = []
    if output_path.is_file():
        try:
            rows = json.loads(output_path.read_text(encoding="utf-8")).get("results", [])
        except (ValueError, OSError):
            rows = []
    by_id = {r.get("task_id"): r for r in rows}
    for task in run["tasks"]:
        result = by_id.get(task["id"]) or {
            "response": "", "error": f"adapter worker 未返回该题结果（退出码 {process.returncode}），见 {log_path.name}",
            "tool_events": [], "started_at": time.time()}
        field_work.upsert_result(run, target, task, result)
        if progress:
            progress({"phase": "result", "run_id": run["id"]})
