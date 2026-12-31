#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BP：维数不锁死——任意整数生效，可持久化，多会话互不影响。"""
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


def 新会话(维=None, 环境=None):
    td = tempfile.mkdtemp(prefix="bp_")
    expbook.DB = os.path.join(td, "t.db")
    os.environ.pop("EXPBOOK_DIM", None)
    if 环境 is not None:
        os.environ["EXPBOOK_DIM"] = str(环境)
    S = 场域编程.场域编程会话(td)
    if 维:
        S.设置维数(维)
    return S, td


csv = None


def 造表(td):
    p = os.path.join(td, "销售.csv")
    with open(p, "w", encoding="utf-8") as f:
        f.write("地区,月份,金额\n东,1,10\n东,2,20\n南,1,30\n南,2,40\n西,1,50\n")
    return p


# ---------- BP1 默认值 ----------
S1, td1 = 新会话()
判(S1.向量维 == 256, "BP1 未设置时用默认 256", S1.向量维)

# ---------- BP2 任意维（非 2 的幂）生效 ----------
S2, td2 = 新会话(4080)
v = 场域编程._向量("统计这张销售表有几行几列", S2.向量维)
判(S2.向量维 == 4080 and len(v) == 4080,
   "BP2 设置 4080 维后向量长度就是 4080（不要求 2 的幂）",
   {"会话维数": S2.向量维, "向量长度": len(v)})

# ---------- BP3 环境变量生效 ----------
S3, td3 = 新会话(环境=3000)
判(S3.向量维 == 3000, "BP3 EXPBOOK_DIM 生效", S3.向量维)

# ---------- BP4 持久化：冷启动仍是设定值 ----------
S4, td4 = 新会话(1024)
S4._save_state()
S4b = 场域编程.场域编程会话(td4)
判(S4b.向量维 == 1024, "BP4 维数写进状态，冷启动后保持", S4b.向量维)

# ---------- BP5 改维数不影响已有数据、检索仍出链 ----------
p5 = 造表(td4)
r5 = S4b.执行("统计这张销售表有几行几列，输出 JSON",
              [r'regex:"rows"\s*:\s*6'], 输入=p5)
判(r5.get("状态") == "已验证"
   and [f.get("name") for f in r5.get("片段", [])][:2] == ["读文本并按行拆分", "按逗号拆列"],
   "BP5 1024 维下检索照常出链并验证通过",
   {"状态": r5.get("状态"), "链": [f.get("name") for f in r5.get("片段", [])]})

# ---------- BP6 多会话互不影响 ----------
S6a, td6a = 新会话(512)
S6b, td6b = 新会话(2048)
判(S6a.向量维 == 512 and S6b.向量维 == 2048,
   "BP6 两个会话各用各的维数，不串",
   {"A": S6a.向量维, "B": S6b.向量维})

# ---------- BP7 极值不崩 ----------
S7, td7 = 新会话(8)
va = 场域编程._向量("测试", S7.向量维)
S7b, td7b = 新会话(16384)
vb = 场域编程._向量("测试", S7b.向量维)
判(len(va) == 8 and len(vb) == 16384,
   "BP7 下界 8 与上界 16384 都不崩",
   {"8维": len(va), "16384维": len(vb)})

# ---------- BP8 同一文本在不同维数下归一化仍成立 ----------
import math
v8 = 场域编程._向量("统计这张销售表有几行几列，输出 JSON", 4080)
范 = math.sqrt(sum(x * x for x in v8))
判(abs(范 - 1.0) < 1e-9, "BP8 4080 维下 L2 归一化仍为 1", round(范, 12))

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
