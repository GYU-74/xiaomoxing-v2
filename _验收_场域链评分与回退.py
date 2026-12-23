#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BU：链评分结构贡献（不刷分）＋ 同分结构排序 ＋ 回退全参与/轮转/快筛/插自环。"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程 as F

通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 造池(片段):
    td = tempfile.mkdtemp(prefix="bu_")
    expbook.DB = os.path.join(td, "t.db")
    S = F.场域编程会话(td)
    for name, need, fin, fout, code in 片段:
        S.exp.frag_add("测试", name, need, fin, fout, code, source="s", probe="")
    pool = [f for f in S.exp.frag(含码=False) if f.get("feature") == "测试"]
    return S, pool


def 链名(链):
    return [f.get("name") for f in (链 or [])]


# ---------- BU1 自环刷分不再让长链赢 ----------
片段1 = [
    ("读", "读取 文本 汇总 金额", "str", "list[str]", "def r(s: str):\n    return [s]"),
    ("统计", "统计 汇总 金额 行列", "list[str]", "dict", "def c(x):\n    return {'n': len(x)}"),
    ("输出", "输出 汇总 金额 文本", "dict", "str", "def o(d):\n    return str(d)"),
]
for i in range(4):
    片段1.append(("加合计%d" % i, "加 合计 汇总 金额", "dict", "dict",
                "def a%d(d):\n    return dict(d)" % i))
S1, 池1 = 造池(片段1)
链1, _ = expbook._chain(池1, "汇总金额统计输出", "str", "str")
判(链1 and 链名(链1) == ["读", "统计", "输出"],
   "BU1 自环挂片不再刷分（4 个 加合计 全不选，链长 3）", 链名(链1))

# ---------- BU2 类型环被剪 ----------
片段2 = [
    ("读", "读取 文本 拆分 行列", "str", "list[str]", "def r(s):\n    return [s]"),
    ("拆", "拆分 行列 表格", "list[str]", "rows", "def sp(x):\n    return [list(x)]"),
    ("拼", "拼接 行列 表格", "rows", "list[str]", "def jn(x):\n    return [str(x)]"),
    ("输出", "输出 行列 文本", "rows", "str", "def o(x):\n    return str(x)"),
]
S2, 池2 = 造池(片段2)
链2, _ = expbook._chain(池2, "拆分行列表格拼接输出文本", "str", "str")
判(链2 and 链名(链2) == ["读", "拆", "输出"],
   "BU2 类型环不叠加（拆→拼 绕回 list[str] 被剪，链长 3）", 链名(链2))

# ---------- BU3 同分按离目标类型距离排，不靠库序 ----------
片段3 = [
    ("读", "读取 文本 转换 数据", "str", "list[str]", "def r(s):\n    return [s]"),
    ("乙", "转换 处理 数据 输出", "list[str]", "a", "def yuan(x):\n    return x"),
    ("甲", "转换 处理 数据 输出", "list[str]", "dict", "def jin(x):\n    return {'x': x}"),
    ("甲出", "输出 文本", "dict", "str", "def o1(d):\n    return str(d)"),
    ("a到b", "转 a b", "a", "b", "def ab(x):\n    return x"),
    ("b出", "输出 文本", "b", "str", "def bo(x):\n    return str(x)"),
]
S3, 池3 = 造池(片段3)
链3, _ = expbook._chain(池3, "转换处理数据输出文本", "str", "str")
判(链3 and 链名(链3) == ["读", "甲", "甲出"],
   "BU3 同分同长优先离目标类型近者（dict 比 a→b 近，不按库序）", 链名(链3))

# ---------- BU4 回退用全池参与 + 快筛（多候选中命中且正式试跑只一次） ----------
S4, _ = 造池([("读", "读取 文本", "str", "list[str]", "def r(s):\n    return [s]"),
             ("出", "输出 文本", "dict", "str", "def o(d):\n    return str(d)")])
链基 = [
    {"id": "f_read", "name": "读", "fin": "str", "fout": "list[str]", "need": "读取 文本"},
    {"id": "f_bad", "name": "原错", "fin": "list[str]", "fout": "dict", "need": "统计 数据"},
    {"id": "f_out", "name": "出", "fin": "dict", "fout": "str", "need": "输出 文本"},
]
池4 = list(链基)
for i in range(7):
    池4.append({"id": "w%d" % i, "name": "候%d" % i, "fin": "list[str]", "fout": "dict",
                "need": "统计 数据"})
池4.append({"id": "f_good", "name": "目标", "fin": "list[str]", "fout": "dict",
            "need": "统计 数据"})
正式 = []


def 预筛4(新链):
    return any(f.get("name") == "目标" for f in 新链)


def 试跑4(新链):
    正式.append(链名(新链))
    return {"verdict": "verified" if 预筛4(新链) else "failed"}


r4 = S4._槽位回退(链基, {f["id"]: 0.0 for f in 链基}, 池4, "统计数据输出", 试跑4,
                 上限=2, 预筛=预筛4)
判(r4["链"] is not None and "目标" in 链名(r4["链"]) and len(正式) == 1
   and len(r4["尝试"]) == 1,
   "BU4 全参与/轮转/快筛：第 9 个候选也能筛到，正式试跑只 1 次",
   {"链": 链名(r4["链"]), "正式": 正式, "预筛淘汰": r4["预筛淘汰"]})

# ---------- BU5 需要清洗时插入自环（结构不变、断言快筛定） ----------
链5 = [
    {"id": "f_read", "name": "读", "fin": "str", "fout": "list[str]", "need": "读取 文本"},
    {"id": "f_out", "name": "输出", "fin": "list[str]", "fout": "str", "need": "输出 文本"},
]
池5 = list(链5) + [
    {"id": "f_clean", "name": "清洗", "fin": "list[str]", "fout": "list[str]",
     "need": "清洗 空行 文本"},
]


def 预筛5(新链):
    return any(f.get("name") == "清洗" for f in 新链)


def 试跑5(新链):
    return {"verdict": "verified" if 预筛5(新链) else "failed"}


r5 = S4._槽位回退(链5, {f["id"]: 0.0 for f in 链5}, 池5, "清洗空行输出", 试跑5,
                 上限=2, 预筛=预筛5)
判(r5["链"] is not None and 链名(r5["链"]) == ["读", "清洗", "输出"]
   and any(a.get("原") == "(插入自环)" and a.get("换成") == "清洗" for a in r5["尝试"]),
   "BU5 断言需要清洗时插入同类型自环片，留尝试记录",
   {"链": 链名(r5["链"]), "尝试": r5["尝试"]})

# ---------- BU6 全快筛挡掉也留一条正式失败尝试（不冒充、不空口） ----------
链6 = [
    {"id": "f_r", "name": "读", "fin": "str", "fout": "list[str]", "need": "读"},
    {"id": "f_o", "name": "出", "fin": "list[str]", "fout": "str", "need": "出"},
]
池6 = list(链6) + [
    {"id": "f_x", "name": "错", "fin": "list[str]", "fout": "str", "need": "出"},
]


def 试跑6(新链):
    return {"verdict": "failed"}


r6 = S4._槽位回退(链6, {f["id"]: 0.0 for f in 链6}, 池6, "读输出", 试跑6,
                 上限=2, 预筛=lambda 新: False)
判(r6["链"] is None and len(r6["尝试"]) == 1 and r6["尝试"][0]["裁决"] == "failed"
   and r6["预筛淘汰"] >= 1,
   "BU6 候选全被快筛挡掉仍留 1 条正式失败尝试（上限内可审计）",
   {"尝试": r6["尝试"], "预筛淘汰": r6["预筛淘汰"]})

print("合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
