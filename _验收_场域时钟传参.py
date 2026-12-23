#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BD：联想时钟改传参，多会话不再串号。"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程

通过 = 未过 = 0
断言 = [r'regex:"rows"\s*:\s*5', r'regex:"cols"\s*:\s*3']
需求 = "统计这张销售表有几行几列，输出 JSON"


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 新会话(prefix):
    td = tempfile.mkdtemp(prefix=prefix)
    expbook.DB = os.path.join(td, "t.db")
    open(os.path.join(td, "销售.csv"), "w", encoding="utf-8").write(
        "地区,月份,金额\n华东,1,120\n华南,2,80\n华北,3,95\n西南,4,110\n")
    return 场域编程.场域编程会话(td), td


# BD1 时钟确实影响联想分
池联 = {"f1": [("统计表格行列", "成功", 0)]}
早 = expbook._联想分("统计表格行列", "f1", 池联, 0)
晚 = expbook._联想分("统计表格行列", "f1", 池联, 200)
判(早 > 晚 > 0, "BD1 时钟越远联想分越小（半衰生效）",
   {"时钟0": round(早, 4), "时钟200": round(晚, 4)})

# BD2 传参优先于全局：全局设成天文数字也不影响
expbook.衰减时钟 = 99999
用参 = expbook._联想分("统计表格行列", "f1", 池联, 0)
判(abs(用参 - 早) < 1e-9, "BD2 传了时钟就不看全局", {"传0": round(用参, 4)})
expbook.衰减时钟 = 0

# BD3 两个会话交替，各自时钟独立
SA, _ = 新会话("bd3a_")
SB, _ = 新会话("bd3b_")
SA.state["衰减游标"] = 120
SB.state["衰减游标"] = 0
SA._save_state()
SB._save_state()
链A1 = (SA.执行(需求, 断言, 输入="销售.csv").get("策略组") or {}).get("问") or {}
链B1 = (SB.执行(需求, 断言, 输入="销售.csv").get("策略组") or {}).get("问") or {}
链A2 = (SA.执行(需求, 断言, 输入="销售.csv").get("策略组") or {}).get("问") or {}
判(expbook.衰减时钟 == 0,
   "BD3 场域不再写模块级全局时钟", {"全局": expbook.衰减时钟})
判((链A1.get("回路") or {}).get("预演链") == (链A2.get("回路") or {}).get("预演链"),
   "BD4 中间插入 B 会话后，A 的预演链稳定",
   {"A首": (链A1.get("回路") or {}).get("预演链"),
    "A再": (链A2.get("回路") or {}).get("预演链"),
    "B": (链B1.get("回路") or {}).get("预演链")})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
