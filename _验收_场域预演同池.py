#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 AZ：预演与执行必须看同一批片段。"""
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


S, _ = 新会话("az1_")
r = S.执行(需求, 断言, 输入="销售.csv")
g = r.get("策略组") or {}
预演 = ((g.get("问") or {}).get("回路") or {}).get("预演链") or []
实际 = [f["name"] for f in (r.get("片段") or [])]
判(预演 == 实际 and 预演,
   "AZ1 真实任务首轮：预演链 == 实际链", {"预演": 预演, "实际": 实际})

# AZ2 对照实验：同一新库上，全库链与按功能池链确实不同；预演必须等于后者
S2, td2 = 新会话("az2_")
全量 = S2.exp.frag(含码=False)
池2 = [f for f in 全量 if "代码/表格" in (f.get("feature") or "")]
全库链, _ = S2.exp._chain(全量, 需求, "any", "str", None, None)
池链, _ = S2.exp._chain(池2, 需求, "any", "str", None, None)
全名 = [f["name"] for f in (全库链 or [])]
池名 = [f["name"] for f in (池链 or [])]
r2 = S2.执行(需求, 断言, 输入="销售.csv")
g2 = r2.get("策略组") or {}
预2 = ((g2.get("问") or {}).get("回路") or {}).get("预演链") or []
实2 = [f["name"] for f in (r2.get("片段") or [])]
判(全名 != 池名 and 预2 == 池名 and 预2 == 实2,
   "AZ2 对照：全库链≠池链，预演取池链且与实际一致",
   {"全库链": 全名, "池链": 池名, "预演": 预2, "实际": 实2})

# AZ3 跨域放宽：只留一个别的 feature 的片段，feature 内不通、全库通
S3, td3 = 新会话("az3_")
r3 = S3.执行(需求, 断言, 输入="销售.csv", 功能="代码/不存在的领域", 澄清="目标改成 nope")
g3 = r3.get("策略组") or {}
回3 = (g3.get("问") or {}).get("回路") or {}
判(回3.get("原因") and ("跨域" in 回3["原因"] or not 回3.get("通")),
   "AZ3 放宽路径有据可查：原因说清是按功能不通还是跨域接通",
   {"通": 回3.get("通"), "原因": 回3.get("原因"), "同池": 回3.get("同池")})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
