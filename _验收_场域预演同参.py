#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BA：预演与 compose 三处必须同参（自检排除 / 放宽条件 / 调制）。"""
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


# BA1 自检失败片段必须排除：把唯一中间件打成 probed=2
S1, _ = 新会话("ba1_")
池, _全 = S1.exp._选池("代码/表格", False, None, 含码=False)
中 = [f for f in 池 if f["id"] not in
      {x["id"] for x in 池 if (x.get("source") or "").strip()}]
代价 = 中[0]
S1.exp.frag_mark(代价["id"], 2)
池2, _ = S1.exp._选池("代码/表格", False, None, 含码=False)
r1 = S1.执行(需求, 断言, 输入="销售.csv")
预1 = ((r1.get("策略组") or {}).get("问") or {}).get("回路") or {}
实1 = [f["name"] for f in (r1.get("片段") or [])]
判(代价["id"] not in {f["id"] for f in 池2} and 代价["name"] not in 预1.get("预演链", [])
   and 代价["name"] not in 实1,
   "BA1 probed=2 不进池、不进预演、不进实际",
   {"排除": 代价["name"], "同池": 预1.get("同池"), "实链": 实1})

# BA2 联想=False 时不放大：feature 内不通，预演不通、实际也拒绝
S2, _ = 新会话("ba2_")
r2 = S2.执行(需求, 断言, 输入="销售.csv", 功能="代码/不存在的领域", 联想=False)
g2 = r2.get("策略组") or {}
回2 = (g2.get("问") or {}).get("回路") or {}
判(回2.get("通") is False and 回2.get("放宽") is False
   and r2["状态"] in ("已拒绝", "待问", "失败"),
   "BA2 联想=False：预演不放宽、实际也不放行",
   {"通": 回2.get("通"), "放宽": 回2.get("放宽"), "状态": r2["状态"]})

# BA3 调制进预演：同槽位造两个候选，只压其中一个，看链是否改走另一个
S3, _ = 新会话("ba3_")
甲 = S3.exp.frag_add("代码/表格", "按分号拆列", 需求, "list[str]", "list[list[str]]",
                    "def 按分号拆列(x):\n    return [r.split(';') for r in x]\n")
池3, _ = S3.exp._选池("代码/表格", False, None, 含码=False)
同槽 = [f["name"] for f in 池3 if f["fin"] == "list[str]"]
链不压, _ = S3.exp._chain(池3, 需求, "any", "str", None, None)
名不压 = [f["name"] for f in (链不压 or [])]
调 = {f["id"]: {"词面": 1.0, "外部": 0.0, "激发": 1} for f in 池3}
调[甲["id"]] = {"词面": 0.0, "外部": 0.0, "激发": 0}
池压, _ = S3.exp._选池("代码/表格", False, 调, 含码=False)
链压, _ = S3.exp._chain(池压, 需求, "any", "str", None, None)
名压 = [f["name"] for f in (链压 or [])]
判("按分号拆列" in 同槽 and "按逗号拆列" in 同槽 and "按分号拆列" in 名不压 and "按分号拆列" not in 名压
   and 名不压 != 名压,
   "BA3a 同槽双候选：归零其一即改走另一条（权重真进了预演）",
   {"同槽": 同槽, "不压": 名不压, "压后": 名压})

r3 = S3.执行(需求, 断言, 输入="销售.csv")
g3 = r3.get("策略组") or {}
预3 = (g3.get("问") or {}).get("回路") or {}
实3 = [f["name"] for f in (r3.get("片段") or [])]
备3 = S3.state.get("最近备忘") or {}
# 判据 BR 之后补一条例外：回退发生了，实际链本就不等于预演链；
# 但必须留下证据——回退原链要逐段等于预演链，且换掉的那段有记录，不是偷换。
回退3 = 备3.get("槽位回退") or []
判(预3.get("预演链") == 实3
   or (bool(回退3) and 备3.get("回退原链") == 预3.get("预演链")),
   "BA3b 用真实调制时预演链 == 实际链（回退生效时：回退原链 == 预演链）",
   {"预演": 预3.get("预演链"), "实际": 实3,
    "回退原链": 备3.get("回退原链"), "回退": 回退3})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
