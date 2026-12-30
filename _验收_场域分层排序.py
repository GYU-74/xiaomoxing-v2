#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 AS：权重分层与排序同源（守卫）。"""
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


def 新会话():
    td = tempfile.mkdtemp(prefix="as_")
    expbook.DB = os.path.join(td, "t.db")
    return 场域编程.场域编程会话(td)


S = 新会话()
a = S.exp.frag_add("代码/表格", "算行数A", "数一下这张表有几行", "str", "int",
                   "def fa(x):\n    return 1\n")
b = S.exp.frag_add("代码/表格", "算行数B", "数一下这张表有几行", "str", "int",
                   "def fb(x):\n    return 2\n")
S.exp.frag_mark(a["id"], 1)
S.exp.frag_mark(b["id"], 1)
S.exp.证据_add("片段:%s" % b["id"], "情境:代码/表格", 10.0, "知识", "记忆",
               "迁移:题和+", 证据态="FILED")   # b 权 → 2.0

pool = S.exp.frag(含码=False)
行 = S._内部候选(pool, "数一下这张表有几行", 功能="代码/表格")
表 = {r["名称"]: r for r in 行}

# AS1 不等式占优：同字面下支持维多的 B 逐维 >= A 且至少一维 >，排前
高, 低 = 表.get("算行数B"), 表.get("算行数A")
def 占优(wa, wb):
    return all(wa[k] >= wb[k] for k in 场域编程.工作权维) and any(
        wa[k] > wb[k] for k in 场域编程.工作权维)
判(高 and 低 and 占优(高["工作权"], 低["工作权"])
   and 行[0]["名称"] == "算行数B"
   and all(k not in 高 for k in ("调制", "参与度", "片段权")),
   "AS1 同字面下支持维多者按不等式占优排前（非等值比值）",
   {"B工作权": (高 or {}).get("工作权"), "A工作权": (低 or {}).get("工作权"),
    "首位": 行[0]["名称"] if 行 else None})

# AS2 / AS2b：独立会话，只放两片，确保都进候选
S2 = 新会话()
近 = S2.exp.frag_add("代码/表格", "算行数", "数一下这张表有几行", "str", "int",
                    "def f1(x):\n    return 1\n")
远 = S2.exp.frag_add("代码/物理", "胶子禁闭", "量子色动力学 胶子 禁闭 渐近自由", "str", "int",
                    "def f2(x):\n    return 2\n")
S2.exp.frag_mark(近["id"], 1)
S2.exp.frag_mark(远["id"], 1)
S2.exp.证据_add("片段:%s" % 远["id"], "情境:代码/物理", 20.0, "知识", "记忆",
                "迁移:题和+", 证据态="FILED")
行2 = S2._内部候选(S2.exp.frag(含码=False), "数一下这张表有几行", 功能="代码/表格")
表2 = {r["名称"]: r for r in 行2}
判(表2.get("算行数") and "胶子禁闭" not in 表2
   and (S2._工作全表.get(远["id"]) or {}).get("激发") == 0
   and (S2._工作全表.get(远["id"]) or {}).get("证据") == 0,
   "AS2 无关高记忆片段未激发（记忆维沉默），不能压过相关片段",
   {"相关层": 表2.get("算行数", {}).get("并列层"),
    "无关进前5": "胶子禁闭" in 表2,
    "无关工作权": S2._工作全表.get(远["id"])})

# AS2b 工作权是并列结构，不合成 调制/参与度
坏 = [r for r in 行2 if any(k in r for k in ("调制", "参与度", "片段权"))]
缺 = [r for r in 行2 if list(r.get("工作权") or {}) != list(场域编程.工作权维)]
判(坏 == [] and 缺 == [], "AS2b 工作权多维并列，无 调制/参与度 标量乘子",
   {"坏": [(r["名称"], sorted(r)) for r in 坏], "缺维": [r["名称"] for r in 缺]})

# AS3 记忆权只从证据过程现展开，不读/不写 state 缓存
d = S.exp.frag_add("代码/表格", "首轮测试件", "首轮 记忆权 测试", "str", "int",
                   "def fd(x):\n    return 4\n")
S.exp.frag_mark(d["id"], 1)
S.exp.证据_add("片段:%s" % d["id"], "情境:代码/表格", 10.0, "知识", "记忆",
               "迁移:题和+", 证据态="FILED")
证d = S._记忆权(d["id"])
判(证d["维"]["证据"] == 1 and "权" not in S.state
   and "调制" not in (S.state.get("快照") or {}),
   "AS3 记忆权现展证据过程，state 无标量权/无调制快照",
   {"证d": 证d["维"], "state有权": "权" in S.state,
    "快照键": sorted((S.state.get("快照") or {}).keys())})

# AS4 分层与排序同源
层 = {f["id"]: f["记忆权"] for f in S._分层片段(阈值=1)}
pool = S.exp.frag(含码=False)
内 = {r["id"]: r["记忆权"] for r in S._内部候选(pool, "数一下这张表有几行", 功能="代码/表格")}
同 = all(层.get(k) == v for k, v in 内.items() if k in 层)
判(同 and 层.get(d["id"]) == S._记忆权(d["id"])["维"],
   "AS4 分层与排序用同一本记忆权证词",
   {"层内不一致项": [k for k, v in 内.items() if k in 层 and 层[k] != v],
    "d 层证": 层.get(d["id"])})

# AS5 异步仍成立：快照轮次单调，只记求值过程，不存调制结果
旧轮 = int((S.state.get("快照") or {}).get("轮", 0))
S._更新快照(0.3)
新轮 = int(S.state["快照"]["轮"])
判(新轮 == 旧轮 + 1 and "调制" not in S.state["快照"]
   and "求值过程" in S.state["快照"] and S.state["快照"]["求值过程"]["维"] == list(场域编程.记忆权维),
   "AS5 快照轮次单调递增，只保留求值过程不写结果", {"旧轮": 旧轮, "新轮": 新轮})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
