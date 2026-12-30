# -*- coding: utf-8 -*-
"""HTTP 新空账生产默认差分专项；隔离数据目录，不触正式记忆账。"""
import json
import math
import os
import socket
import subprocess
import sys
import shutil
import tempfile
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
结果 = []
服务们 = []
测试令牌 = "local-isolated-acceptance-only"


def 记(名, 过, 实测):
    行 = {"项": 名, "过": bool(过), "实测": 实测}
    结果.append(行)
    print(("[通过] " if 过 else "[未过] ") + 名 + " " +
          json.dumps(实测, ensure_ascii=False), flush=True)


def 日志行(data):
    p = os.path.join(data, "场域编程", "记忆账.jsonl")
    if not os.path.isfile(p):
        return []
    with open(p, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


class 隔离服务:
    def __init__(self, 名):
        self.data = tempfile.mkdtemp(prefix="eva_prod_accept_" + 名 + "_")
        with open(os.path.join(self.data, "总线配置.json"), "w", encoding="utf-8") as f:
            json.dump({"令牌": 测试令牌, "允许跨域": []}, f, ensure_ascii=False)
        self.p = None
        self.port = None
        self.out = None
        self.err = None
        self.启动错误 = ""
        服务们.append(self)

    def 起(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.port = s.getsockname()[1]
        s.close()
        self.out = open(os.path.join(self.data, "专项服务.out"), "a", encoding="utf-8")
        self.err = open(os.path.join(self.data, "专项服务.err"), "a", encoding="utf-8")
        env = dict(os.environ, XIAOMOXING_DATA=self.data, PYTHONUNBUFFERED="1")
        self.p = subprocess.Popen([sys.executable, "接口总线服务.py", str(self.port)],
                                  cwd=BASE, env=env, stdout=self.out, stderr=self.err)
        for _ in range(160):
            if self.p.poll() is not None:
                self.out.flush(); self.err.flush()
                with open(os.path.join(self.data, "专项服务.out"), encoding="utf-8") as f:
                    出 = f.read()
                with open(os.path.join(self.data, "专项服务.err"), encoding="utf-8") as f:
                    错 = f.read()
                raise RuntimeError("服务提前退出 rc=%s；stdout=%s；stderr=%s" %
                                   (self.p.returncode, 出[-2000:], 错[-2000:]))
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=.2):
                    return
            except OSError:
                time.sleep(.25)
        raise RuntimeError("readiness 超时；不再继续发业务请求")

    def 停(self):
        if self.p is not None and self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(10)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()
        if self.out:
            self.out.close()
        if self.err:
            self.err.close()
        self.p = None

    def 请求(self, path, body=None, method=None):
        url = "http://127.0.0.1:%d" % self.port + urllib.parse.quote(path, safe="/?=&%")
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json",
                                              "Authorization": "Bearer " + 测试令牌})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8")

    def json(self, path, body=None, method=None):
        code, text = self.请求(path, body, method)
        return code, json.loads(text)


def 场景(名, fn):
    try:
        fn()
    except Exception as exc:
        记(名 + "_场景异常", False,
           {"异常": "%s: %s" % (type(exc).__name__, exc), "栈": traceback.format_exc()})


def 入流与重启():
    s = 隔离服务("入流")
    s.起()
    try:
        n0 = len(日志行(s.data))
        code, d = s.json("/入流", {"文本": "孤独事件", "权": 1})
        记("P01_入流无前例记真实事件且得到UNKNOWN", code == 200 and
           (d.get("E8借路") or {}).get("状态") == "UNKNOWN" and
           (d.get("账") or {}).get("权") is None and len(日志行(s.data)) == n0 + 1,
           {"HTTP": code, "E8": d.get("E8借路"), "公开权": (d.get("账") or {}).get("权"),
            "日志增量": len(日志行(s.data)) - n0})
        n0 = len(日志行(s.data))

        code, d = s.json("/入流", {"文本": "甲＞乙", "权": 1, "差分得到": float("nan")})
        记("P02_根得到NaN拒绝", code == 400 and len(日志行(s.data)) == n0,
           {"HTTP": code, "错误": d.get("错误"), "日志数": len(日志行(s.data))})

        bad = {"文本": "甲＞乙", "权": 1, "差分得到": 7, "得到们": {"甲＞乙": float("nan")}}
        code, d = s.json("/入流", bad)
        记("P03_得到们NaN拒绝", code == 400 and "有限数" in str(d.get("错误"))
           and len(日志行(s.data)) == n0, {"HTTP": code, "答": d})

        bad["得到们"]["甲＞乙"] = float("inf")
        code, d = s.json("/入流", bad)
        记("P04_得到们Infinity拒绝", code == 400 and "有限数" in str(d.get("错误"))
           and len(日志行(s.data)) == n0, {"HTTP": code, "答": d})

        首体 = {"文本": "甲＞乙", "权": 1, "差分得到": 7}
        code, d = s.json("/入流", 首体)
        边 = ((d.get("账") or {}).get("边差分明细") or [{}])[0]
        细 = (边.get("明细") or [{}])[0]
        过 = (code == 200 and (d.get("账") or {}).get("权") == 7.0 and
              细.get("期待") == 0.0 and 细.get("得到") == 7.0 and
              细.get("暂时得数") == 7.0 and 细.get("α") is None and
              边.get("期待口径") == "上一回暂时得数" and
              (d.get("账") or {}).get("当前浮点权") == 1.0)
        记("P05_默认新尺第一回7", 过, {"HTTP": code, "公开新权": (d.get("账") or {}).get("权"),
           "旧当前浮点权": (d.get("账") or {}).get("当前浮点权"), "边明细": 细})

        次体 = {"文本": "甲＞乙", "权": 1, "差分得到": 7, "维": {"回": 2}}
        code, d = s.json("/入流", 次体)
        边 = ((d.get("账") or {}).get("边差分明细") or [{}])[0]
        细 = (边.get("明细") or [{}, {}])[-1]
        过 = (code == 200 and (d.get("账") or {}).get("权") == -1.0 and
              细.get("期待") == 7.0 and 细.get("差") == 0.0 and
              细.get("扣") == -1.0 and 细.get("暂时得数") == -1.0)
        记("P06_默认新尺第二回负1", 过, {"HTTP": code, "公开新权": (d.get("账") or {}).get("权"),
                                         "边明细": 细})
    finally:
        s.停()

    重启前 = 日志行(s.data)
    s.起()
    try:
        code, d = s.json("/入流", 次体)
        重启后 = 日志行(s.data)
        过 = (code == 200 and d.get("调用") is True and
              (d.get("账") or {}).get("权") == -1.0 and 重启后 == 重启前)
        记("P07_服务重启唯一日志重放一致", 过,
           {"HTTP": code, "重复调用": d.get("调用"), "重放权": (d.get("账") or {}).get("权"),
            "日志不变": 重启后 == 重启前, "日志数": len(重启后)})

        code, d = s.json("/入流", {"文本": "旧对照＞事件", "权": 1, "差分尺": False})
        记("P08_显式OFF才走旧对照", code == 200 and
           ((d.get("账") or {}).get("边差分") or {}).get("状态") == "OFF",
           {"HTTP": code, "边状态": ((d.get("账") or {}).get("边差分") or {}).get("状态"),
            "旧权": (d.get("账") or {}).get("权")})
    finally:
        s.停()


def 无候选根问():
    s = 隔离服务("根问"); s.起()
    try:
        code, d = s.json("/对话", {"文本": "丙＞丁", "模式": "手动", "差分得到": 5})
        根行 = [x for x in 日志行(s.data) if x.get("文") == "丙＞丁" and x.get("关系") == "根"]
        过 = (code == 200 and (d.get("账") or {}).get("权") == 5.0 and
              ((d.get("账") or {}).get("边差分") or {}).get("状态") == "READY" and
              len(根行) == 1 and 根行[0].get("差分得到") == 5.0)
        记("P09_对话根事件入日志且问W走新边", 过,
           {"HTTP": code, "问W": (d.get("账") or {}).get("权"),
            "边状态": ((d.get("账") or {}).get("边差分") or {}).get("状态"),
            "根日志": 根行})
    finally:
        s.停()


def 候选显式得到():
    s = 隔离服务("候选READY"); s.起()
    try:
        s.json("/入流", {"文本": "甲问＞乙答", "权": 1, "差分得到": 7})
        n0 = len(日志行(s.data))
        code, d = s.json("/对话", {"文本": "丙问＞丁答", "模式": "手动"})
        根痕 = ((d.get("差分比较器") or {}).get("根差分") or {})
        记("P10_对话有前例时E8自动得到且不再400", code == 200 and
           根痕.get("状态") == "READY" and 根痕.get("得到") == 7.0 and
           ((根痕.get("E8借路") or {}).get("来源事件不变") is True) and
           any(x.get("文") == "丙问＞丁答" and x.get("差分得到") == 7.0
               and x.get("差分得到来源") == "E8前例暂时得数相加" for x in 日志行(s.data)),
           {"HTTP": code, "根差分": 根痕, "日志增量": len(日志行(s.data)) - n0})

        s.停()
        s = 隔离服务("候选READY_显式新刺激"); s.起()
        s.json("/入流", {"文本": "甲问＞乙答", "权": 1, "差分得到": 7})
        code, d = s.json("/对话", {"文本": "丙问＞丁答", "模式": "手动", "差分得到": 4,
                                    "得到们": {"甲问＞乙答": 9}})
        痕 = d.get("差分比较器") or {}
        候选 = 痕.get("候选") or []
        过 = (code == 200 and 痕.get("状态") == "READY" and
              (痕.get("记忆边差分") or {}).get("状态") == "READY" and
              len(候选) == 1 and 候选[0].get("得到") == 9.0 and
              候选[0].get("得到来源") == "按文本显式给得到" and
              "甲问＞乙答" in str(d.get("答")))
        记("P11_得到们驱动公开候选READY", 过,
           {"HTTP": code, "答": d.get("答"), "差分状态": 痕.get("状态"),
            "边状态": (痕.get("记忆边差分") or {}).get("状态"), "候选": 候选})
        根行 = [x for x in 日志行(s.data) if x.get("文") == "丙问＞丁答" and x.get("关系") == "根"]
        记("P12_READY轮根刺激未被候选覆盖", any(x.get("差分得到") == 4.0 and
           x.get("差分得到来源") == "事件显式差分得到" for x in 根行),
           {"根日志": 根行})
    finally:
        s.停()


def 候选缺得到():
    s = 隔离服务("候选UNKNOWN"); s.起()
    try:
        s.json("/入流", {"文本": "甲问＞乙答", "权": 1, "差分尺": False})
        code, d = s.json("/对话", {"文本": "丙问＞丁答", "模式": "手动", "差分得到": 4})
        痕 = d.get("差分比较器") or {}
        过 = (code == 200 and str(d.get("答")).startswith("CONFLICT：差分比较器UNKNOWN") and
              "不以旧权代算" in str(d.get("答")) and 痕.get("状态") == "UNKNOWN" and
              "候选没有显式得到" in str(痕.get("原因")))
        记("P13_候选缺当前得到公开CONFLICT", 过,
           {"HTTP": code, "答": d.get("答"), "状态": 痕.get("状态"), "原因": 痕.get("原因")})
        记("P14_UNKNOWN仍保留候选证据但不代算", len(d.get("知识命中") or []) >= 1 and
           all(h.get("差分占比") is None for h in d.get("知识命中") or []),
           {"候选句": [h.get("句") for h in d.get("知识命中") or []],
            "差分占比": [h.get("差分占比") for h in d.get("知识命中") or []]})
    finally:
        s.停()


def 流式场景(名, get):
    s = 隔离服务(名); s.起()
    try:
        s.json("/入流", {"文本": "甲问＞乙答", "权": 1, "差分得到": 7})
        if get:
            path = "/对话/流式?" + urllib.parse.urlencode({"文本": "丙问＞丁答"})
            code, text0 = s.请求(path, method="GET")
            记("P15_GET流式E8自动得到不再400", code == 200 and
               "CONFLICT：差分比较器UNKNOWN" not in text0 and
               any(x.get("文") == "丙问＞丁答" and x.get("差分得到") == 7.0
                   for x in 日志行(s.data)), {"HTTP": code, "SSE": text0})
            path = "/对话/流式?" + urllib.parse.urlencode({"文本": "丙问＞丁答", "差分得到": 4})
            code, text = s.请求(path, method="GET")
            名过 = "P16_GET流式与整包同闸"
        else:
            code, text0 = s.请求("/对话/流式", {"文本": "丙问＞丁答"})
            记("P17_POST流式E8自动得到不再400", code == 200 and
               "CONFLICT：差分比较器UNKNOWN" not in text0 and
               any(x.get("文") == "丙问＞丁答" and x.get("差分得到") == 7.0
                   for x in 日志行(s.data)), {"HTTP": code, "SSE": text0})
            code, text = s.请求("/对话/流式", {"文本": "丙问＞丁答", "差分得到": 4})
            名过 = "P18_POST流式UNKNOWN不流候选"
        过 = (code == 200 and "CONFLICT：差分比较器UNKNOWN" in text and
              '"句": "甲问＞乙答"' not in text and "不以旧权代算" in text)
        记(名过, 过, {"HTTP": code, "SSE": text})
        根行 = [x for x in 日志行(s.data) if x.get("文") == "丙问＞丁答" and x.get("关系") == "根"]
        记("P19_流式根刺激落账_" +名, any(x.get("差分得到") == 4.0 and
           x.get("差分得到来源") == "事件显式差分得到" for x in 根行),
           {"根日志": 根行})
    finally:
        s.停()


def 流式显式OFF():
    s = 隔离服务("流式OFF"); s.起()
    try:
        s.json("/入流", {"文本": "甲问＞乙答", "权": 1, "差分尺": False})
        path = "/对话/流式?" + urllib.parse.urlencode({"文本": "丙问＞丁答", "差分尺": "false"})
        code, text = s.请求(path, method="GET")
        记("P20_GET流式显式OFF保留旧对照", code == 200 and "CONFLICT：差分比较器UNKNOWN" not in text
           and "甲问＞乙答" in text, {"HTTP": code, "SSE": text})
    finally:
        s.停()


场景("入流与重启", 入流与重启)
场景("无候选根问", 无候选根问)
场景("候选显式得到", 候选显式得到)
场景("候选缺得到", 候选缺得到)
场景("GET流式", lambda: 流式场景("GET流式", True))
场景("POST流式", lambda: 流式场景("POST流式", False))
场景("流式显式OFF", 流式显式OFF)

for s in 服务们:
    s.停()
过 = sum(1 for x in 结果 if x["过"])
证据 = {
    "汇总": {"通过": 过, "未过": len(结果) - 过, "总数": len(结果)},
    "检查": 结果,
    "范围": "新空账 HTTP /入流、/对话、/对话/流式（POST与GET）默认新差分；显式OFF保留旧对照。",
    "边界": "不证明直接Python函数全局切换、自由生成、W_core审计、六门整门或网络游戏联网。",
    "隔离": "每场景独立临时XIAOMOXING_DATA；未读写正式记忆账。"
}
with open(os.path.join(BASE, "差分比较器生产主链接入_实测证据.json"), "w", encoding="utf-8") as f:
    json.dump(证据, f, ensure_ascii=False, indent=2)
print("合计 通过 %d / 未过 %d" % (过, len(结果) - 过), flush=True)
for s in 服务们:
    s.停()
    if os.path.isdir(s.data):
        shutil.rmtree(s.data)
sys.exit(0 if 过 == len(结果) else 1)
