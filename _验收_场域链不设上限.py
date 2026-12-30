#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 AV：链不设深度上限，靠防环与预算。"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程

通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 造链(n, 前缀="段"):
    """造 n 段 str→t1→…→tn 的链，返回 pool（不落库）。"""
    pool = [{"id": "s", "name": "起", "need": "开头", "fin": "str", "fout": "t1",
             "source": "x", "probed": 1}]
    for i in range(1, n):
        pool.append({"id": "p%d" % i, "name": "%s%d" % (前缀, i), "need": "中间 步骤",
                     "fin": "t%d" % i, "fout": ("t%d" % (i + 1)) if i < n - 1 else "end",
                     "source": "", "probed": 1})
    return pool


def 接序(链):
    return all(链[i]["fout"] == 链[i + 1]["fin"] for i in range(len(链) - 1))


# AV1 8 段不再被截断
p8 = 造链(8)
c8, why8 = expbook._chain(p8, "开头", "str", "end", None, {})
判(c8 is not None and len(c8) == 8 and 接序(c8),
   "AV1 8 段链完整返回（旧上限 6 会断）",
   {"段数": len(c8) if c8 else 0, "原因": why8,
    "首尾": (c8[0]["fin"], c8[-1]["fout"]) if c8 else None})

# AV2 20 段完整
p20 = 造链(20)
c20, why20 = expbook._chain(p20, "开头", "str", "end", None, {})
判(c20 is not None and len(c20) == 20 and 接序(c20),
   "AV2 20 段链完整返回", {"段数": len(c20) if c20 else 0, "原因": why20})

# AV3 预算打断且与缺件措辞不同
# 造大量分叉：每层 6 个候选，目标不可达
分叉 = [{"id": "s", "name": "起 转接", "need": "开头 转接", "fin": "str", "fout": "t0",
         "source": "x", "probed": 1}]
for i in range(6):
    for j in range(6):
        分叉.append({"id": "f%d_%d" % (i, j), "name": "岔%d_%d 转接" % (i, j),
                     "need": "转接 步骤", "fin": "t%d" % i, "fout": "t%d" % (i + 1),
                     "source": "", "probed": 1})
c3, why3 = expbook._chain(分叉, "开头 转接 步骤", "str", "no_such_end", None, {}, 预算=50)
判(c3 is None and "预算" in (why3 or ""), "AV3 预算耗尽明说，不说成缺件",
   {"原因": why3})

# AV4 输出按顺序首尾相接（用真实库跑一条）
td = tempfile.mkdtemp(prefix="av_")
expbook.DB = os.path.join(td, "t.db")
with open(os.path.join(td, "三行两列.csv"), "w", encoding="utf-8") as f:
    f.write("a,b\n1,2\n3,4\n")
S = 场域编程.场域编程会话(td)
r = S.执行("统计表格行列并输出 JSON", [r'regex:"rows"\s*:\s*3'], 输入="三行两列.csv")
sg = r.get("策略组") or {}
问 = sg.get("问") or {}
预演 = 问.get("回路", {}).get("预演链") or []
片段 = r.get("片段") or []
判(预演 == [f["name"] for f in 片段]
   and all(片段[i]["fout"] == 片段[i + 1]["fin"] for i in range(len(片段) - 1)),
   "AV4 预演链 == 实际链，且逐段首尾相接",
   {"预演": 预演, "实际": [f["name"] for f in 片段],
    "相接": all(片段[i]["fout"] == 片段[i + 1]["fin"]
                for i in range(len(片段) - 1))})

# AV5 有环不死循环
环 = [{"id": "a", "name": "A 转接", "need": "开头 转接", "fin": "str", "fout": "x",
       "source": "x"},
      {"id": "b", "name": "B 转接", "need": "转接 步骤", "fin": "x", "fout": "str",
       "source": ""},
      {"id": "c", "name": "C 转接", "need": "转接 步骤", "fin": "x", "fout": "end",
       "source": ""}]
import signal


def _超时(*_):
    raise TimeoutError("挂了 10 秒")


signal.signal(signal.SIGALRM, _超时)
try:
    signal.alarm(10)
    c5, why5 = expbook._chain(环, "开头 转接 步骤", "str", "end", None, {})
    signal.alarm(0)
    判(c5 is not None and len(c5) == 2, "AV5 有环不死循环，仍能找出去环最短链",
       {"段数": len(c5) if c5 else 0, "名称": [f["name"] for f in (c5 or [])]})
except TimeoutError:
    signal.alarm(0)
    判(False, "AV5 有环不死循环", {"结果": "超时 10 秒，说明 used 防环失效"})

# AV6 显式上限仍生效
r6 = S.执行("统计表格行列并输出 JSON", [r'regex:"rows"\s*:\s*3'],
            输入="三行两列.csv", 最长链=3)
sg6 = r6.get("策略组") or {}
判(sg6.get("问", {}).get("回路", {}).get("上限") == 3,
   "AV6 显式最长链=3 仍生效", {"上限": sg6.get("问", {}).get("回路", {}).get("上限"),
                            "状态": r6["状态"]})

# AV7 默认不限
判(问.get("回路", {}).get("上限") == "不限", "AV7 默认不设上限",
   {"上限": 问.get("回路", {}).get("上限"), "实际段数": len(片段)})

# AV8 compose 默认也不限
判(expbook.compose.__defaults__ is not None
   and None in expbook.compose.__defaults__,
   "AV8 compose 默认 max_len 为 None", {"默认值": str(expbook.compose.__defaults__)[:80]})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
