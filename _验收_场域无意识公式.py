#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BK：无意识公式就是随机投影权重矩阵——冻结、不落地、事件改的是图不是坐标轴。"""
import json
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
    td = tempfile.mkdtemp(prefix="bk_")
    expbook.DB = os.path.join(td, "t.db")
    csv = os.path.join(td, "销售.csv")
    with open(csv, "w", encoding="utf-8") as f:
        f.write("地区,月份,金额\n东,1,10\n东,2,20\n南,1,30\n南,2,40\n西,1,50\n")
    return 场域编程.场域编程会话(td), csv, td


文本 = "统计这张销售表有几行几列"

# ---------- BK1 向量是确定性纯函数 ----------
a = 场域编程._向量(文本)
b = 场域编程._向量(文本)
范 = sum(x * x for x in a) ** 0.5
判(len(a) == 256 and a == b and abs(范 - 1.0) < 1e-9,
   "BK1 同一文本两次向量逐元素相同、维256、L2=1", {"维": len(a), "范": round(范, 9)})

# ---------- BK2/BK3/BK5 一次真实执行前后：P 不变，图在动 ----------
S, csv, td = 新会话()
前向量 = 场域编程._向量(文本)
前frag = len(S.exp.frag(含码=False))
on = [f for f in S.exp.frag(含码=False) if f["name"] == "统计行列数"][0]
前证 = S._记忆权(on["id"])["维"]
前链 = len(S.state.get("工作事件") or [])
r = S.执行("统计这张销售表有几行几列，输出 JSON",
           [r'regex:"rows"\s*:\s*6', r'regex:"cols"\s*:\s*3'], 输入=csv)
后向量 = 场域编程._向量(文本)
差 = max(abs(x - y) for x, y in zip(前向量, 后向量))
判(后向量 == 前向量 and 差 == 0.0, "BK2 执行前后向量逐元素不变（P 冻结）",
   {"最大差": 差, "状态": r.get("状态")})

后frag = len(S.exp.frag(含码=False))
c = S.exp.db()
边n = c.execute("SELECT COUNT(*) FROM edge").fetchone()[0]
c.close()
判(后frag >= 前frag and "向量" not in json.dumps(
    {k: type(v).__name__ for k, v in S.state.items()}, ensure_ascii=False),
   "BK3 执行后片段数只增不减、矩阵未写回库", {"前frag": 前frag, "后frag": 后frag, "edge": 边n})

后证 = S._记忆权(on["id"], "代码/表格")["维"]
链n = len(S.state.get("工作事件") or [])
判(后证["证据"] == 1 and 前证["证据"] == 0 and 链n > 前链
   and r.get("状态") == "已验证",
   "BK5 事件改写的是图：记忆权证据维 0→支持、工作事件增长",
   {"证前": 前证, "证后": 后证, "工作前": 前链, "工作后": 链n, "状态": r.get("状态")})

# ---------- BK4 多维权真的参与门/排序（否则“冻结”无意义） ----------
池 = [{"id": "x1", "name": "甲", "need": "统计 行列",
        "_work": {"词面": 0.0, "外部": 0.0, "激发": 0}},
       {"id": "x2", "name": "乙", "need": "统计 行列",
        "_work": {"词面": 1.0, "外部": 0.0, "激发": 1}}]
s1 = S.exp._frag_score("统计行列", 池[0])
s2 = S.exp._frag_score("统计行列", 池[1])
判(s2 > s1 and s1 == 0.0, "BK4 多维权门：未激发片段被挡、激发片段准入",
   {"未激发分": round(s1, 4), "激发分": round(s2, 4)})

# ---------- BK6 余弦矩阵是中间量，不落库 ----------
state = json.loads(open(S.state_path, encoding="utf-8").read())


def 有长数组(v):
    if isinstance(v, list):
        return len(v) >= 256 or any(有长数组(x) for x in v)
    if isinstance(v, dict):
        return any(有长数组(x) for x in v.values())
    return False


判(not 有长数组(state), "BK6 场状态中无 256 维数组（余弦矩阵未持久化）",
   {"键数": len(state)})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
