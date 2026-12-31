# -*- coding: utf-8 -*-
"""接口总线通信层：仅标准库。

测量层（v3 · 七硬伤全修）：
  1 分位数公式 → nearest-rank：ceil(p/100*n)-1，统一 _percentile()
  2 样本无限增 → 滑动窗口 MAX_SAMPLES=5000（成功/失败各自）
  3 成功失败混记 → 成功进 _latencies，失败进 _lat_errs（finally 拆成两条路径）
  4 最小样本保护 → n<20 打 low_confidence；n<5 不分位（p50/p95/p99=None）
  5 缺元数据 → latency_env() 出平台/Python/计时器精度/基地址
  6 三处 p95/p99 不一致 → latency_stats() 内部统一按 p99 排序，口径唯一
  7 主线程刷新 → fast=True 不构造完整结果表，只算全局 worst_p99
"""
import json
import math
import os
import platform
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import work_trace

MAX_SAMPLES = 5000       # 每个接口成功样本上限
LOW_CONF_N = 20           # n<20 标记低置信
MIN_N_FOR_PERCENTILE = 5  # n<5 不给出 p 分位


class BusError(Exception):
    pass


class Bus:
    def __init__(self, base="http://127.0.0.1:8765", timeout=180, token=None,
                 config_path=None):
        self.base = base.rstrip("/")
        self.timeout = timeout
        if token is None:
            token = os.environ.get("XIAOMOXING_TOKEN", "")
            if not token:
                try:
                    if config_path is None:
                        import runtime_paths
                        config_path = runtime_paths.config_path()
                    with open(config_path, encoding="utf-8") as f:
                        token = json.load(f).get("令牌", "")
                except (OSError, ValueError):
                    token = ""
        self.token = str(token or "").strip()
        self._step_lock = threading.Lock()
        # 测量层：成功/失败 分桶
        self._ok = {}          # {接口: [dt, ...]}       # 只成功
        self._err = {}         # {接口: [(dt, tag), ...]}  # 失败带 tag（HTTP_500/connect/bad_json）
        self._m = threading.Lock()

    # ---------- URL ----------
    def _url(self, path, params=None):
        url = self.base + urllib.parse.quote(path, safe="/")
        if params:
            url += "?" + urllib.parse.urlencode(params)
        return url

    # ---------- 测量层核心 ----------
    def _push(self, bucket, dt, maxlen):
        bucket.append(dt)
        if len(bucket) > maxlen:
            del bucket[: len(bucket) - maxlen]

    @staticmethod
    def _percentile(sorted_list, p):
        """nearest-rank: ceil(p/100 * n) - 1。修硬伤 #1。"""
        n = len(sorted_list)
        if n == 0: return 0.0
        if n == 1: return float(sorted_list[0])
        idx = math.ceil(p / 100.0 * n) - 1
        return float(sorted_list[max(0, min(idx, n - 1))])

    def latency_env(self):
        """修硬伤 #5：元数据。"""
        ci = time.get_clock_info("perf_counter")
        return {
            "timer": "perf_counter",
            "timer_res_s": ci.resolution,
            "platform": platform.system(),
            "python": "%d.%d.%d" % sys.version_info[:3],
            "base": self.base,
        }

    def latency_stats(self, fast=False, include_failed=False):
        """测量层。口径唯一：成功样本排序，p99 决定颜色和排序基准。
        fast=True  → 不构造完整结果表，只返回 {'worst_ms', '接口'}，供 UI 定时刷新。
        fast=False → 完整表，按 p99 倒序（修硬伤 #6：三处不再各搞各的）。
        include_failed=True → 也列出只有失败、尚无成功样本的接口。"""
        with self._m:
            # 必须复制列表本身；只复制字典仍会与 append/淘汰并发修改同一列表。
            ok = {k: list(v) for k, v in self._ok.items()}
            er = {k: list(v) for k, v in self._err.items()}

        # fast 模式：不构造完整结果表，但分位仍需排序样本副本。
        if fast:
            worst_name, worst_p99 = None, 0.0
            for name, dts in ok.items():
                if not dts: continue
                if len(dts) >= MIN_N_FOR_PERCENTILE:
                    p99 = self._percentile(sorted(dts), 99)
                else:
                    p99 = max(dts)
                if p99 > worst_p99:
                    worst_p99 = p99; worst_name = name
            # 四舍五入而非 int 截断，避免亚毫秒请求总显示 0ms。
            return {"worst_ms": round(worst_p99 * 1000), "接口": worst_name}

        # 完整表
        rows = []
        names = set(ok) | (set(er) if include_failed else set())
        for name in names:
            dts = ok.get(name, [])
            n = len(dts)
            if n == 0 and not (include_failed and er.get(name)):
                continue
            s = sorted(dts)
            low_conf = n < LOW_CONF_N
            can_pct = n >= MIN_N_FOR_PERCENTILE
            r = {
                "接口": name, "成功": n,
                "失败": len(er.get(name, [])),
                "max": round(s[-1], 4) if s else None,
                "min": round(s[0], 4) if s else None,
                "avg": round(sum(s) / n, 4) if n else None,
                "low_confidence": low_conf,
                "仅失败": n == 0 and bool(er.get(name)),
            }
            if can_pct:
                r["p50"] = round(self._percentile(s, 50), 4)
                r["p95"] = round(self._percentile(s, 95), 4)
                r["p99"] = round(self._percentile(s, 99), 4)
            else:
                r["p50"] = r["p95"] = r["p99"] = None
            rows.append(r)
        # 统一按 p99 倒序；小样本/仅失败用 max 或 0 兜底。
        rows.sort(key=lambda r: r["p99"] if r["p99"] is not None else (r["max"] or 0.0),
                  reverse=True)
        return rows

    def latency_reset(self):
        with self._m:
            self._ok.clear()
            self._err.clear()

    # ---------- HTTP ----------
    def _request(self, path, params=None, payload=None):
        data = None
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        req = urllib.request.Request(self._url(path, params), data=data, headers=headers)
        t0 = time.perf_counter()
        trace = {"channel": "local_bus", "endpoint": path}
        if path in ("/对话", "/知识检索", "/入流", "/落盘", "/一键训练", "/工作区"):
            work_trace.emit("bus", "request", path, "本机总线请求",
                            {"method": "POST" if payload is not None else "GET",
                             "url": self._url(path, params), "payload": payload}, trace=trace)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read()
                result = json.loads(body.decode("utf-8"))
        except urllib.error.HTTPError as e:
            dt = time.perf_counter() - t0
            with self._m:
                self._push(self._err.setdefault(path, []), dt, MAX_SAMPLES)
            body = ""
            try: body = e.read().decode("utf-8", "replace")[:300]
            except Exception: pass
            work_trace.emit("bus", "error", path, f"HTTP {e.code}", {"body": body},
                            ok=False, elapsed_ms=dt * 1000, trace=trace)
            raise BusError("HTTP %s %s %s" % (e.code, path, body))
        except urllib.error.URLError as e:
            dt = time.perf_counter() - t0
            with self._m:
                self._push(self._err.setdefault(path, []), dt, MAX_SAMPLES)
            if path in ("/对话", "/知识检索"):
                work_trace.emit("bus", "error", path, str(e.reason), {"error": str(e)},
                                ok=False, elapsed_ms=dt * 1000, trace=trace)
            raise BusError("连不上总线 %s（%s）" % (self.base, e.reason))
        except json.JSONDecodeError as e:
            dt = time.perf_counter() - t0
            with self._m:
                self._push(self._err.setdefault(path, []), dt, MAX_SAMPLES)
            work_trace.emit("bus", "error", path, "返回不是合法 JSON", {"error": str(e)},
                            ok=False, elapsed_ms=dt * 1000, trace=trace)
            raise BusError("返回不是合法 JSON：%s" % e)
        # 修硬伤 #3：成功独立路径，不再 finally 里混记
        dt = time.perf_counter() - t0
        with self._m:
            self._push(self._ok.setdefault(path, []), dt, MAX_SAMPLES)
        if path in ("/对话", "/知识检索", "/入流", "/落盘", "/一键训练", "/工作区"):
            detail = {"response": result}
            if path == "/对话":
                detail["content"] = result.get("答") or result.get("回答") or ""
            work_trace.emit("bus", "response", path, "本机总线已返回", detail,
                            ok=True, elapsed_ms=dt * 1000, trace=trace)
        return result

    # ---------- 纯局部唯一记忆账 ----------
    def status(self):
        return self._request("/状态")

    def memory(self, text, limit=200):
        """只读指定文本点亮的局部记忆；没有胞号过滤或全账倾倒。"""
        return self._request("/记忆", {"文本": str(text or ""), "limit": int(limit)})

    def runs(self):         return self._request("/运行列表")
    def log(self, run, start=0, stop=200, raw=False):
        params = {"运行": run, "起": start, "止": stop}
        if raw:
            params["原始"] = 1
        return self._request("/日志", params)
    def notes(self, run):   return self._request("/音符", {"运行": run})
    def artifacts(self, since=0):
        return self._request("/产物", {"since": int(since)})
    def ledger_faces(self): return self._request("/家档账")
    def weight_libs(self): return self._request("/权重库")
    def fetch_status(self): return self._request("/抓取状态")
    def ledger_piece(self, face, start=0, count=1):
        return self._request("/家档片", {"面": face, "起": int(start), "数": int(count)})

    def one_click_train(self, text=None, texts=None, persist=True, source="界面训练"):
        """真实文本逐条进入唯一记忆账；不提供拍数、新建细胞或旧档恢复。"""
        payload = {"落盘": bool(persist), "源": str(source or "界面训练")}
        if texts is not None:
            payload["句们"] = [str(x) for x in texts]
        else:
            payload["文本"] = str(text or "")
        with self._step_lock:
            return self._request("/一键训练", payload=payload)

    def save(self):         return self._request("/存档", payload={})
    def archive(self):      return self._request("/落盘", payload={})

    def workspace(self, limit=50):
        return self._request("/工作区", {"limit": max(1, min(int(limit), 200))})

    def workspace_stage(self, text, source="工作区", payload=None):
        """只暂存当前工作／公式／中间数值，不提交长期记忆慢压队列。"""
        body = {"文本": str(text or ""), "源": str(source or "工作区"), "压入": False}
        if payload:
            body["载荷"] = dict(payload)
        return self._request("/工作区", payload=body)

    def workspace_retry_failed(self):
        return self._request("/工作区", payload={"动作": "重试失败"})

    def field_code(self, payload):
        return self._request("/场域编程", payload=payload)
    def field_code_status(self): return self._request("/场域编程")
    def field_code_sleep(self, ticks=3):
        return self._request("/场域编程", payload={"动作": "推进睡窗", "拍数": int(ticks)})

    def feed(self, payload): return self._request("/投喂", payload=payload)
    def reload(self):        return self._request("/重载", payload={})
    def config(self, payload): return self._request("/配置", payload=payload)

    def auth(self):          return self._request("/权限")
    def set_auth(self, p):   return self._request("/权限", payload=p)
    def kb(self):            return self._request("/知识库")
    def fetch(self, url):    return self._request("/工具/抓取", payload={"网址": url})

    def knowledge_search(self, text, top=4):
        """只读检索同一套分子链库；返回可靠非零命中，供外部成员按需引用。"""
        return self._request("/知识检索", payload={
            "文本": str(text or "")[:6000], "top": max(1, min(8, int(top or 4)))})

    def chat(self, text, web_materials=None, window=None):
        payload = {"文本": text}
        # 判据 DV：窗口名由调用方给（前台每次运行一个窗），窗口态只活内存、掉电即失。
        if window:
            payload["窗口"] = str(window)
        if web_materials:
            # 仅本轮临时检索，不自动写库/训练；每项应含 url/title/content。
            payload["网页材料"] = list(web_materials)[:6]
        return self._request("/对话", payload=payload)

    def ingest(self, text, source="真人", weight=1.0):
        # 判据 CY：单聊新要求立即进同一份记忆账（事件流），不等旧工具/旧轮。
        return self._request("/入流", payload={"文本": text, "源": source, "权": weight})
