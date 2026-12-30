# -*- coding: utf-8 -*-
"""开发者观测事件：线程上下文、脱敏和轻量内存广播。

不依赖 Qt。Qt 把 sink 接到 Signal；后端测试可直接收集事件。
这里只记录程序实际发出的请求、工具参数/结果、可见正文和异常，
不把模型隐藏推理伪装成可读取的数据，也不默认持久化聊天内容。
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import re
import time
import uuid

_sink = None
_enabled = True
_trace_context = contextvars.ContextVar("xiaomoxing_trace", default=None)
MAX_STRING = 60000
MAX_DETAIL = 160000
_SECRET_KEY = re.compile(
    r"(?:api[_-]?key|authorization|password|passwd|secret|access[_-]?token|"
    r"refresh[_-]?token|token|cookie|凭据|密码|令牌|密钥)", re.I)
_BEARER = re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]{6,}")
_SK_KEY = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}")


def set_sink(sink):
    """设置进程级事件接收函数；None 停止广播。sink 异常绝不影响业务。"""
    global _sink
    _sink = sink


@contextlib.contextmanager
def context(trace):
    token = _trace_context.set(dict(trace or {}))
    try:
        yield
    finally:
        _trace_context.reset(token)


def set_enabled(enabled):
    global _enabled
    _enabled = bool(enabled)


def enabled():
    return _enabled


def current_trace():
    value = _trace_context.get()
    return dict(value) if value else {}


def _clean_text(value):
    text = _BEARER.sub(r"\1[已脱敏]", str(value))
    text = _SK_KEY.sub("sk-[已脱敏]", text)
    if len(text) > MAX_STRING:
        text = text[:MAX_STRING] + "\n…[观测内容已截断]"
    return text


def sanitize(value, depth=0):
    """递归脱敏并限制体积，避免日志面板/导出携带密钥。"""
    if depth > 8:
        return "[超过嵌套深度，已省略]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return _clean_text(value)
    if isinstance(value, (list, tuple)):
        rows = [sanitize(v, depth + 1) for v in list(value)[:200]]
        if len(value) > 200:
            rows.append("…[列表已截断]")
        return rows
    if isinstance(value, dict):
        result = {}
        for key, raw in list(value.items())[:300]:
            name = str(key)
            if _SECRET_KEY.search(name):
                result[name] = "[已脱敏]"
            else:
                result[name] = sanitize(raw, depth + 1)
        if len(value) > 300:
            result["_truncated_keys"] = len(value) - 300
        return result
    return _clean_text(value)


def emit(kind, phase="event", name="", summary="", detail=None,
         ok=None, elapsed_ms=None, trace=None):
    """发出一条观测事件；任何观测错误都不得中断模型/工具/训练流程。"""
    sink = _sink
    if sink is None or not _enabled:
        return None
    try:
        merge = current_trace()
        if trace:
            merge.update(trace)
        event = {
            "id": uuid.uuid4().hex[:12],
            "ts": time.time(),
            "time": time.strftime("%H:%M:%S"),
            "kind": str(kind or "event"),
            "phase": str(phase or "event"),
            "name": str(name or "")[:120],
            "summary": _clean_text(summary)[:1200],
            "detail": sanitize(dict(detail or {}) if isinstance(detail, dict) else detail),
            "ok": ok,
            "elapsed_ms": round(float(elapsed_ms), 1) if elapsed_ms is not None else None,
            "trace": sanitize(merge),
        }
        try:
            encoded = json.dumps(event["detail"], ensure_ascii=False)
            if len(encoded) > MAX_DETAIL:
                event["detail"] = {"_note": "详情过大，已截断", "preview": encoded[:MAX_DETAIL]}
        except (TypeError, ValueError):
            event["detail"] = {"preview": _clean_text(event["detail"])}
        sink(event)
        return event
    except Exception:
        return None
