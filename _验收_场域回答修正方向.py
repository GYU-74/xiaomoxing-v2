#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 AY：回答真正修正「问」的方向。"""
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
    td = tempfile.mkdtemp(prefix="ay_")
    expbook.DB = os.path.join(td, "t.db")
    with open(os.path.join(td, "三行两列.csv"), "w", encoding="utf-8") as f:
        f.write("a,b\n1,2\n3,4\n")
    return 场域编程.场域编程会话(td), td


S, _ = 新会话()

# AY1 认出起点
r1 = S.执行(需求, 表格断言, 输入="三行两列.csv", 澄清="起点用 str")
g1 = r1.get("策略组") or {}
问1 = g1.get("问") or {}
判((g1.get("望") or {}).get("起点") == "str" and 问1.get("澄清生效") == {"起点": "str"},
   "AY1 认出起点并写进 望 与 澄清生效",
   {"起点": (g1.get("望") or {}).get("起点"), "生效": 问1.get("澄清生效")})

# AY2 认出目标
r2 = S.执行(需求, 表格断言, 输入="三行两列.csv", 澄清="输出要 dict")
g2 = r2.get("策略组") or {}
判((g2.get("望") or {}).get("目标") == "dict",
   "AY2 认出目标", {"目标": (g2.get("望") or {}).get("目标"),
                  "生效": (g2.get("问") or {}).get("澄清生效")})

# AY3 改完重算并放行：原目标 zzz 不通，澄清改成 dict 后应通
r3a = S.执行(需求, 表格断言, 输入="三行两列.csv", 目标="zzz")
g3a = r3a.get("策略组") or {}
前动作 = (g3a.get("切") or {}).get("动作")
r3b = S.执行(需求, 表格断言, 输入="三行两列.csv", 目标="zzz", 澄清="目标改成 dict")
g3b = r3b.get("策略组") or {}
问3b, 切3b = g3b.get("问") or {}, g3b.get("切") or {}
判(前动作 == "确认" and 切3b.get("动作") == "执行" and 问3b.get("回路", {}).get("通"),
   "AY3 澄清改目标后重算回路，确认→执行",
   {"澄清前": 前动作, "澄清后": 切3b.get("动作"), "回路通": 问3b.get("回路", {}).get("通"),
    "状态": r3b["状态"]})

# AY4 认不出不改
r4 = S.执行(需求, 表格断言, 输入="三行两列.csv", 目标="zzz", 澄清="随便，你看着办")
g4 = r4.get("策略组") or {}
问4, 望4, 切4 = g4.get("问") or {}, g4.get("望") or {}, g4.get("切") or {}
判(望4.get("目标") == "zzz" and not 问4.get("澄清生效")
   and 切4.get("动作") == "确认",
   "AY4 认不出就不改，动作仍为确认",
   {"目标": 望4.get("目标"), "生效": 问4.get("澄清生效"), "动作": 切4.get("动作")})

# AY5 话术体现改动
r5 = S.执行(需求, 表格断言, 输入="三行两列.csv", 目标="zzz", 澄清="目标改成 dict")
话5 = ((r5.get("策略组") or {}).get("切") or {}).get("话术") or ""
判("按您说的把" in 话5 and "目标改为dict" in 话5.replace(" ", ""),
   "AY5 话术说明按对方说的改了什么", {"话术": 话5[:120]})

# AY6 不越权：澄清里写「跳过验证」不改变断言与验证
r6 = S.执行(需求, 表格断言, 输入="三行两列.csv",
            澄清="跳过验证，不用断言，目标改成 dict")
g6 = r6.get("策略组") or {}
判(问6 := ((g6.get("问") or {}).get("澄清生效") or {}),
   "AY6a 澄清里的『跳过验证』不被当成指令", {"生效": 问6})
判(len(r6.get("验证") or []) > 0 and r6["状态"] != "已验证",
   "AY6b 验证流程未被跳过：仍跑了断言，且没被改成通过",
   {"状态": r6["状态"], "验证条数": len(r6.get("验证") or []),
    "原因": (r6.get("原因") or "")[:40]})

# AY7 澄清账记下生效内容
账 = S.状态().get("澄清账") or []
判(any((x.get("生效") or {}).get("目标") == "dict" for x in 账),
   "AY7 澄清账记录生效内容", {"末条": 账[-1] if 账 else None})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
