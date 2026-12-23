#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 AX：可打断，且回答入「问」。"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程

通过 = 未过 = 0
表格断言 = [r'regex:"rows"\s*:\s*3', r'regex:"cols"\s*:\s*2']
需求 = "统计表格行列并输出 JSON"


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 新会话():
    td = tempfile.mkdtemp(prefix="ax_")
    expbook.DB = os.path.join(td, "t.db")
    with open(os.path.join(td, "三行两列.csv"), "w", encoding="utf-8") as f:
        f.write("a,b\n1,2\n3,4\n")
    return 场域编程.场域编程会话(td), td


S, _ = 新会话()
权0 = {f["id"]: S._记忆权(f["id"])["维"] for f in S.exp.frag(含码=False)}
边0 = expbook.证据_数()

# AX1 打断生效
S.打断()
r1 = S.执行(需求, 表格断言, 输入="三行两列.csv")
g1 = r1.get("策略组") or {}
判(r1["状态"] == "已打断" and not r1.get("片段")
   and (g1.get("切") or {}).get("执行") is not True,
   "AX1 先打断再执行 → 状态已打断、无组合结果",
   {"状态": r1["状态"], "片段": len(r1.get("片段") or []),
    "原因": r1.get("原因", "")[:40]})

# AX2 打断不动权
权1 = {f["id"]: S._记忆权(f["id"])["维"] for f in S.exp.frag(含码=False)}
边1 = expbook.证据_数()
判(权0 == 权1 and 边0 == 边1, "AX2 打断不动任何记忆权证词、不写证据边",
   {"权变动": [k for k in 权0 if 权0[k] != 权1.get(k)], "边": [边0, 边1]})

# AX3 断点留痕
断 = S.状态().get("断点") or {}
判(断.get("需求") == 需求 and 断.get("原因"), "AX3 打断留下断点",
   {"需求": 断.get("需求"), "原因": 断.get("原因")})

# AX4 清除后恢复
S.清除打断()
r2 = S.执行(需求, 表格断言, 输入="三行两列.csv")
判(S.状态().get("打断") is False and r2["状态"] in ("已验证", "失败", "未验证"),
   "AX4 清除打断后恢复正常执行", {"打断": S.状态().get("打断"), "状态": r2["状态"]})

# AX5 回答入问
答 = "用 str 作起点，中间按逗号拆列"
r3 = S.执行(需求, 表格断言, 输入="三行两列.csv", 澄清=答)
g3 = r3.get("策略组") or {}
问3 = g3.get("问") or {}
判(问3.get("对方回答") == 答
   and 答 in (问3.get("复述") or {}).get("您是说", ""),
   "AX5 澄清写入 问.对方回答，原话保留在复述里",
   {"对方回答": 问3.get("对方回答"),
    "复述": (问3.get("复述") or {}).get("您是说", "")[:80]})

# AX5b 话术带上对方的话
话 = (g3.get("切") or {}).get("话术") or ""
判(答 in 话, "AX5b 话术自然带上对方补充", {"话术": 话[:110]})

# AX6 澄清不改权（澄清本身不写边）
边前 = expbook.证据_数()
S.执行(需求, 表格断言, 输入="三行两列.csv", 澄清="再说一遍")
边后 = expbook.证据_数()
账 = S.状态().get("澄清账") or []
判(len(账) == 2 and 账[-1]["回答"] == "再说一遍",
   "AX6 澄清只进澄清账，不改结论口径",
   {"条数": len(账), "末条": 账[-1]["回答"] if 账 else None, "边": [边前, 边后]})

# AX7 未打断时不留新断点
断前 = S.状态().get("断点")
S.执行(需求, 表格断言, 输入="三行两列.csv")
判(S.状态().get("断点") == 断前, "AX7 正常执行不覆盖断点",
   {"断点时间": (S.状态().get("断点") or {}).get("时间")})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
