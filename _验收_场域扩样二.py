#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第二批次扩样：三个没跑过的任务（按月份分组 / 取列最大值 / 转 Markdown）。

同时验一件事：「按月份」与「按地区」同槽竞争，靠 need 字面覆盖度选对，不靠权重。
"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程

通过 = 未过 = 0
新片段 = ["按月份汇总金额", "取金额列最大值", "转成 Markdown 表格"]

月份代码 = ("def group_month(rows: list[list[str]]) -> dict:\n    out = {}\n"
            "    for row in rows[1:]:\n        if len(row) >= 3:\n"
            "            out[row[1]] = out.get(row[1], 0) + int(row[2])\n    return out\n")
最大代码 = ("def max_amount(rows: list[list[str]]) -> dict:\n"
            "    vals = [int(r[2]) for r in rows[1:] if len(r) >= 3]\n"
            "    return {\"max\": max(vals) if vals else 0}\n")
表格代码 = ("def to_markdown(rows: list[list[str]]) -> str:\n"
            "    return \"\\n\".join(\"| \" + \" | \".join(r) + \" |\" for r in rows)\n")


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 料(名称, 代码, fin, fout, 内容):
    return [{"名称": 名称, "来源": "人工扩样二", "内容": 内容, "代码": 代码,
             "fin": fin, "fout": fout, "功能": "代码/表格", "权重": 0.8}]


def 新会话(删新=False):
    td = tempfile.mkdtemp(prefix="bk2_")
    expbook.DB = os.path.join(td, "t.db")
    csv = os.path.join(td, "销售.csv")
    with open(csv, "w", encoding="utf-8") as f:
        f.write("地区,月份,金额\n东,1,10\n东,2,20\n南,1,30\n南,2,40\n西,1,50\n")
    S = 场域编程.场域编程会话(td)
    if 删新:
        for fr in S.exp.frag(含码=False):
            if fr["name"] in 新片段:
                S.exp.frag_del(fr["id"])
    return S, csv


月份 = ("按月份汇总金额，输出 JSON", [r'regex:"1"\s*:\s*90', r'regex:"2"\s*:\s*60'],
        "按月份汇总金额", 料("按月份汇总金额", 月份代码, "list[list[str]]", "dict",
                             "按月份汇总金额 按月 分组 汇总"))
最大 = ("取金额列的最大值，输出 JSON", [r'regex:"max"\s*:\s*50'],
        "取金额列最大值", 料("取金额列最大值", 最大代码, "list[list[str]]", "dict",
                             "取金额列最大值 最大值 金额 列"))
表格 = ("把表格转成 Markdown，输出文本", [r'regex:\|\s*地区\s*\|\s*月份\s*\|\s*金额\s*\|'],
        "转成 Markdown 表格", 料("转成 Markdown 表格", 表格代码, "list[list[str]]", "str",
                                 "转成 markdown 表格 文本 输出"))
统计 = ("统计这张销售表有几行几列，输出 JSON",
        [r'regex:"rows"\s*:\s*6', r'regex:"cols"\s*:\s*3'], "统计行列数", None)
新任务 = [月份, 最大, 表格]


def 跑(S, 任务, 输入, 资料=None):
    需求, 断言, _, _ = 任务
    r = S.执行(需求, 断言, 输入=输入, 资料=资料)
    g = r.get("策略组") or {}
    预演 = (g.get("问") or {}).get("回路", {}).get("预演链") or []
    实际 = [f.get("name") or f.get("名称") for f in (r.get("片段") or [])]
    return r, 预演, 实际


# ---------- BK2-1 基线：未登记时三任务不得冒充已验证 ----------
S0, csv0 = 新会话(删新=True)
基线 = []
for t in 新任务:
    r, _, _ = 跑(S0, t, csv0)
    基线.append(r.get("状态"))
判(all(s != "已验证" for s in 基线), "BK2-1 未扩样基线三任务不冒充成功", {"状态": 基线})

# ---------- BK2-2 受控登记后三任务已验证，预演==实际 ----------
S1, csv1 = 新会话(删新=True)
细 = []
for t in 新任务:
    r, 预演, 实际 = 跑(S1, t, csv1, t[3])
    细.append({"任务": t[2], "状态": r.get("状态"), "预演": 预演, "实际": 实际,
               "选中": t[2] in 实际})
判(all(x["状态"] == "已验证" and x["预演"] == x["实际"] and x["选中"] for x in 细),
   "BK2-2 登记后三任务已验证且预演==实际", 细)

# ---------- BK2-3 同槽竞争：按月份 vs 按地区，靠覆盖度不靠权 ----------
地区 = ("按地区汇总金额，输出 JSON", [r'regex:"东"\s*:\s*30', r'regex:"南"\s*:\s*70'],
        "按地区汇总金额", None)
S2, csv2 = 新会话()
_ = 跑(S2, 月份, csv2, 月份[3])          # 先把「按月份」登记进这个库
r3, _, 实际3 = 跑(S2, 月份, csv2)
_, _, 实际4 = 跑(S2, 地区, csv2)
混 = [n for n in 实际3 if n in ("按月份汇总金额", "按地区汇总金额")]
判(混 == ["按月份汇总金额"] and "按地区汇总金额" in 实际4,
   "BK2-3 同槽两候选并存时，两个需求各选其对应片段", {"按月链": 实际3, "按地区链": 实际4})

# ---------- BK2-4 统计任务不因新片段被打歪 ----------
r5, _, 实际5 = 跑(S2, 统计, csv2)
判(r5.get("状态") == "已验证" and "统计行列数" in 实际5,
   "BK2-4 统计任务仍走原长链，未被新片段短路", {"链": 实际5})

# ---------- BK2-5 做不到的仍如实失败 ----------
S3, csv3 = 新会话()
r5 = S3.执行("预测下个月的销售额", [r'regex:预测值'], 输入=csv3)
判(r5.get("状态") != "已验证", "BK2-5 预测任务如实不成交",
   {"状态": r5.get("状态"), "原因": str(r5.get("原因"))[:60]})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
