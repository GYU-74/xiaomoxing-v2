#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 AT：守卫（不变式清单）。只调已有接口，不新增代码路径。"""
import json
import math
import os
import sqlite3
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程

通过 = 未过 = 跳过 = 0


def 判(ok, 名, 实测="", 跳=None):
    global 通过, 未过, 跳过
    if 跳 is not None:
        跳过 += 1
        print("[跳过] %s %s" % (名, 跳))
    elif ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 新会话():
    td = tempfile.mkdtemp(prefix="at_")
    expbook.DB = os.path.join(td, "t.db")
    return 场域编程.场域编程会话(td), td


S, _td = 新会话()
f = S.exp.frag_add("代码/表格", "守卫样例", "数一下这张表有几行", "str", "int",
                   "def f(x):\n    return 1\n")
S.exp.frag_mark(f["id"], 1)
fid = f["id"]

# AT1 记忆权五维并列（判据 BX）：每维只出 支持/冲突/沉默，不合成标量
坏 = []
S.exp.证据_add("片段:%s" % fid, "情境:代码/表格", 5.0, "知识", "记忆",
               "迁移:题和+", 证据态="FILED")
证1 = S._记忆权(fid)
坏 += [k for k, v in 证1["维"].items() if v not in (-1, 0, 1)]
S.exp.证据_add("片段:%s" % fid, "情境:负情境", -5.0, "知识", "记忆",
               "迁移:题和-", 证据态="FILED")
证2 = S._记忆权(fid)
坏 += [k for k, v in 证2["维"].items() if v not in (-1, 0, 1)]
判(坏 == [] and list(证1["维"]) == list(场域编程.记忆权维)
   and 证1["维"]["证据"] == 1 and 证2["维"]["证据"] == 0
   and not hasattr(S, "_聚合权"),
   "AT1 记忆权五维并列出证（支持/冲突/沉默），无单标量聚合权",
   {"证1": 证1["维"], "证2": 证2["维"]})

# AT2 正边不降支持
S2, _ = 新会话()
g = S2.exp.frag_add("代码/表格", "单调正", "数行", "str", "int", "def g(x):\n    return 1\n")
S2.exp.frag_mark(g["id"], 1)
序 = [S2._记忆权(g["id"])["维"]["证据"]]
for i in range(5):
    S2.exp.证据_add("片段:%s" % g["id"], "情境:k%d" % i, 1.0, "知识", "记忆",
                    "迁移:题和+", 证据态="FILED")
    序.append(S2._记忆权(g["id"])["维"]["证据"])
判(all(序[i + 1] >= 序[i] for i in range(len(序) - 1)) and 序[-1] == 1,
   "AT2 正边不降支持（0→1 不回落）", {"序列": 序})

# AT3 负边不升支持
S2neg, _ = 新会话()
gn = S2neg.exp.frag_add("代码/表格", "单调负", "数行", "str", "int", "def gn(x):\n    return 1\n")
序2 = [S2neg._记忆权(gn["id"])["维"]["证据"]]
for i in range(5):
    S2neg.exp.证据_add("片段:%s" % gn["id"], "情境:k%d" % i, -1.0, "知识", "记忆",
                       "迁移:题和-", 证据态="FILED")
    序2.append(S2neg._记忆权(gn["id"])["维"]["证据"])
判(all(序2[i + 1] <= 序2[i] for i in range(len(序2) - 1)) and 序2[-1] == -1,
   "AT3 负边不升支持（0→-1 不回升）", {"序列": 序2})

# AT4 非题和来源不进权威计数
S3, _ = 新会话()
h = S3.exp.frag_add("代码/表格", "来源隔离", "数行", "str", "int", "def h(x):\n    return 1\n")
S3.exp.frag_mark(h["id"], 1)
前 = S3._记忆权(h["id"])["维"]["证据"]
S3.exp.证据_add("片段:%s" % h["id"], "情境:x", 99.0, "知识", "记忆",
                "测试:任意来源", 证据态="FILED")
后 = S3._记忆权(h["id"])["维"]["证据"]
判(前 == 后 == 0, "AT4 非题和来源不进权威计数", {"前": 前, "后": 后})

# AT5 / AT6 / AT7 边界与多维并列结构
pool = S3.exp.frag(含码=False)
坏5, 坏6, 坏7 = [], [], []
for q in ("", "数一下这张表有几行", "数" * 3000, "\x00\ufffd乱码!!", "a" * 500):
    行 = S3._内部候选(pool, q, 功能="代码/表格")
    for r in 行:
        if not (0.0 <= r["相关度"] <= 1.0):
            坏5.append((q[:12], r["名称"], r["相关度"]))
        if any(k in r for k in ("调制", "参与度", "片段权")):
            坏6.append((q[:12], r["名称"], "旧标量键仍在"))
        w = r.get("工作权") or {}
        if list(w) != list(场域编程.工作权维) or any(
                k not in r for k in ("记忆权", "记忆态", "并列层")):
            坏7.append((q[:12], r["名称"], sorted(w)))
判(坏5 == [], "AT5 相关度恒在 [0,1]", {"越界": 坏5})
判(坏6 == [], "AT6 无调制/参与度/片段权标量总分", {"越界": 坏6})
判(坏7 == [], "AT7 工作权八维并列 + 记忆权/态/并列层齐全", {"例外": 坏7})

# AT8 检索两次逐项相同
甲 = S3._内部候选(pool, "数一下这张表有几行", 功能="代码/表格")
乙 = S3._内部候选(pool, "数一下这张表有几行", 功能="代码/表格")
判(json.dumps(甲, ensure_ascii=False, sort_keys=True)
   == json.dumps(乙, ensure_ascii=False, sort_keys=True),
   "AT8 同输入两次检索逐项相同", {"条数": len(甲), "首项": 甲[0]["名称"] if 甲 else None})

# AT9 向量 L2 归一
坏9 = []
for t in ("数一下这张表有几行", "abc def", "混排 mixed 123"):
    v = 场域编程._向量(t)
    n = math.sqrt(sum(x * x for x in v))
    if abs(n - 1.0) > 1e-9:
        坏9.append((t, round(n, 9)))
空 = 场域编程._向量("")
判(坏9 == [] and all(x == 0.0 for x in 空), "AT9 向量 L2 归一，空文本全 0",
   {"非归一": 坏9, "空向量和": round(sum(空), 9)})

# AT10 向量跨进程一致
码 = ("import sys,json,hashlib;sys.path.insert(0,%r);import 场域编程 as m;"
      "v=m._向量('数一下这张表有几行');"
      "print(hashlib.sha256(json.dumps(v).encode()).hexdigest())" % BASE)
try:
    r = subprocess.run([sys.executable, "-c", 码], capture_output=True, text=True, timeout=60)
    子 = r.stdout.strip()
    本 = __import__("hashlib").sha256(
        json.dumps(场域编程._向量("数一下这张表有几行")).encode()).hexdigest()
    if r.returncode != 0:
        判(False, "AT10 向量跨进程一致", {"子进程退出码": r.returncode, "err": r.stderr[-200:]})
    else:
        判(子 == 本, "AT10 向量跨进程一致", {"子进程": 子[:16], "本进程": 本[:16]})
except Exception as e:
    判(False, "AT10 向量跨进程一致", "", 跳=str(e)[:120])

# AT11 向量同进程可重复
判(场域编程._向量("数一下这张表有几行") == 场域编程._向量("数一下这张表有几行"),
   "AT11 同文本向量逐元素相等")

# AT12 证据边键唯一
c = sqlite3.connect(S3.exp.DB)
重 = c.execute("SELECT 结论,碎片,COUNT(*) FROM 证据边 GROUP BY 结论,碎片 "
               "HAVING COUNT(*)>1").fetchall()
总 = c.execute("SELECT COUNT(*) FROM 证据边").fetchone()[0]
键 = c.execute("SELECT COUNT(*) FROM (SELECT DISTINCT 结论,碎片 FROM 证据边)").fetchone()[0]
c.close()
判(重 == [] and 总 == 键, "AT12 证据边 (结论,碎片) 唯一",
   {"重复组": 重, "总行": 总, "唯一键": 键})

# AT13 判定链只增不减
长 = [len(expbook.判定链_列表(上限=10000))]
for i in range(3):
    S3.exp.证据_add("片段:%s" % h["id"], "情境:x", 2.0 + i, "知识", "记忆",
                    "迁移:题和+", 证据态="FILED")
    长.append(len(expbook.判定链_列表(上限=10000)))
判(all(长[i + 1] > 长[i] for i in range(len(长) - 1)), "AT13 判定链只增不减", {"链长序列": 长})

# AT14 判定链恒可复算
ok, 问, 环 = expbook.判定链_校验()
判(ok, "AT14 判定链恒可复算", {"ok": ok, "问题": 问, "环数": 环})

# AT15 迁移跑三遍等价跑一遍
边1 = expbook.证据_数()
链1 = len(expbook.判定链_列表(上限=100000))
for i in range(2):
    S3._迁移证据()
边2 = expbook.证据_数()
链2 = len(expbook.判定链_列表(上限=100000))
判(边1 == 边2 and 链1 == 链2, "AT15 迁移三遍等价一遍",
   {"边": [边1, 边2], "链": [链1, 链2]})

# AT16 多会话不串库 + 同目录重开一致（干净写法：不手动归位 DB）
S5, _d5 = 新会话()
n5 = S5.状态()["片段数"]
S6, _d6 = 新会话()
S6.状态()   # 先走一次会话入口归位 DB，否则直接调 frag_add 用的是上一个会话的库
S6.exp.frag_add("代码/表格", "只属于S6", "S6 独有片段", "str", "int", "def s6(x):\n    return 6\n")
n6 = S6.状态()["片段数"]
交替 = [(S5.状态()["片段数"], S6.状态()["片段数"]) for _ in range(3)]
S7 = 场域编程.场域编程会话(S5.data_dir)   # 同目录重开
n7 = S7.状态()["片段数"]
判(n5 != n6 and all(x == (n5, n6) for x in 交替) and n7 == n5,
   "AT16 多会话交替不串库，同目录重开一致",
   {"A": n5, "B": n6, "交替": 交替, "重开A": n7})

# AT16b 直接调 会话.exp.* 也不串库（代理必须在取属性时归位）
S8 = 新会话()[0]
S8.状态()
n8 = S8.状态()["片段数"]
S9 = 新会话()[0]
S9.状态()
S8.exp.证据_add("片段:x", "情境:y", 3.0, "知识", "记忆",
                "迁移:题和+", 证据态="FILED")   # 应落进 S8 的库
边8 = expbook.证据_数()
S9.状态()                                      # 归位 S9
边9 = expbook.证据_数()
判(边8 == 1 and 边9 == 0, "AT16b 直接调 会话.exp.* 不串库",
   {"S8 边数": 边8, "S9 边数": 边9, "S8 片段": n8})

# AT17 框架层不带 code
架 = S5.exp.frag(含码=False)
判(all(x["code"] == "" for x in 架) and len(架) == len(S5.exp.frag()),
   "AT17 frag(含码=False) 每条 code 均为空", {"条数": len(架)})

# AT18 状态计数与全量一致（不手动归位，靠入口自动归位）
st = S5.状态()
全 = len(S5.exp.frag())
判(st["片段数"] == 全 and st["证据边"] == expbook.证据_数(),
   "AT18 状态计数 == 全量 frag 计数",
   {"状态": st["片段数"], "全量": 全, "状态证据边": st["证据边"],
    "库证据边": expbook.证据_数()})

print("\n合计 通过 %d / 未过 %d / 跳过 %d" % (通过, 未过, 跳过))
sys.exit(0 if 未过 == 0 else 1)
