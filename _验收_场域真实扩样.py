#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BG：真实任务扩样——三个没跑过的任务，以及扩样抓出来的短路 bug。"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程

通过 = 未过 = 0
新片段 = ["按地区汇总金额", "金额列求和", "清洗空行与重复行", "输出列表 JSON"]

分组代码 = ("def group_sum(rows: list[list[str]]) -> dict:\n    out = {}\n"
            "    for row in rows[1:]:\n        if len(row) >= 3:\n"
            "            out[row[0]] = out.get(row[0], 0) + int(row[2])\n    return out\n")
求和代码 = ('def sum_amount(rows: list[list[str]]) -> dict:\n'
            '    return {"total": sum(int(r[2]) for r in rows[1:] if len(r) >= 3)}\n')
清洗代码 = ("def clean_lines(lines: list[str]) -> list[str]:\n    seen, out = set(), []\n"
            "    for line in lines:\n        s = line.strip()\n"
            "        if s and s not in seen:\n            seen.add(s)\n            out.append(s)\n    return out\n")
列表输出代码 = ('import json\n\n\ndef emit_list(obj: list[str]) -> str:\n'
                '    return json.dumps(obj, ensure_ascii=False)\n')


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 料(名称, 代码, fin, fout, 内容):
    return [{"名称": 名称, "来源": "人工扩样", "内容": 内容, "代码": 代码,
             "fin": fin, "fout": fout, "功能": "代码/表格", "权重": 0.8}]


def 新会话(删新=False):
    td = tempfile.mkdtemp(prefix="bg_")
    expbook.DB = os.path.join(td, "t.db")
    csv = os.path.join(td, "销售.csv")
    with open(csv, "w", encoding="utf-8") as f:
        f.write("地区,月份,金额\n东,1,10\n东,2,20\n南,1,30\n南,2,40\n西,1,50\n")
    txt = os.path.join(td, "日志.txt")
    with open(txt, "w", encoding="utf-8") as f:
        f.write("启动\n\n自检通过\n启动\n结束\n\n")
    S = 场域编程.场域编程会话(td)
    if 删新:   # 模拟「未扩样」：只删新增的 4 片，旧片段一个字不动
        for fr in S.exp.frag(含码=False):
            if fr["name"] in 新片段:
                S.exp.frag_del(fr["id"])
    return S, csv, txt


统计 = ("统计这张销售表有几行几列，输出 JSON",
        [r'regex:"rows"\s*:\s*6', r'regex:"cols"\s*:\s*3'], "统计行列数", None)
分组 = ("按地区汇总金额，输出 JSON", [r'regex:"东"\s*:\s*30', r'regex:"南"\s*:\s*70'],
        "按地区汇总金额", 料("按地区汇总金额", 分组代码, "list[list[str]]", "dict", "按地区汇总金额 分组"))
求和 = ("把金额列加起来，输出 JSON", [r'regex:"total"\s*:\s*150'],
        "金额列求和", 料("金额列求和", 求和代码, "list[list[str]]", "dict", "金额列求和 汇总"))
清洗 = ("清洗文本里的空行和重复行，输出 JSON", [r'regex:\["启动", "自检通过", "结束"\]'],
        "清洗空行与重复行",
        料("清洗空行与重复行", 清洗代码, "list[str]", "list[str]", "清洗空行与重复行 去重")
        + 料("输出列表 JSON", 列表输出代码, "list[str]", "str", "输出列表 JSON 文本"))
新任务 = [分组, 求和, 清洗]


def 跑(S, 任务, 输入, 资料=None):
    需求, 断言, _, _ = 任务
    r = S.执行(需求, 断言, 输入=输入, 资料=资料)
    g = r.get("策略组") or {}
    预演 = (g.get("问") or {}).get("回路", {}).get("预演链") or []
    实际 = [f.get("name") or f.get("名称") for f in (r.get("片段") or [])]
    return r, 预演, 实际


# ---------- BG1 基线：未扩样时三个新任务如实失败 ----------
S0, csv0, txt0 = 新会话(删新=True)
基线 = []
for t in 新任务:
    r, _, _ = 跑(S0, t, txt0 if t is 清洗 else csv0)
    基线.append(r.get("状态"))
判(all(s == "失败" for s in 基线), "BG1 未扩样基线三任务全失败", {"状态": 基线})

# ---------- BG2 受控登记后三任务已验证，预演==实际（或断言回退留痕后实际=预演+回退） ----------
S1, csv1, txt1 = 新会话(删新=True)
细 = []
for t in 新任务:
    r, 预演, 实际 = 跑(S1, t, txt1 if t is 清洗 else csv1, t[3])
    m = S1.state.get("最近备忘") or {}
    回退原 = m.get("回退原链") or 预演
    一致 = (实际 == 预演) or (回退原 == 预演 and bool(m.get("槽位回退")))
    细.append({"状态": r.get("状态"), "预演": 预演, "实际": 实际,
               "含新片段": t[2] in 实际, "一致": 一致})
判(all(x["状态"] == "已验证" and x["一致"] and x["含新片段"] for x in 细),
   "BG2 登记后三任务已验证且预演==实际（或经断言回退有据）", 细)

# ---------- BG3/BG4 入库后无资料开箱可做，且统计任务不短路 ----------
S2, csv2, txt2 = 新会话()
开 = []
for t in [统计] + 新任务:
    r, 预演, 实际 = 跑(S2, t, txt2 if t is 清洗 else csv2)
    开.append({"需求": t[0], "状态": r.get("状态"), "链": 实际})
判(all(x["状态"] == "已验证" for x in 开), "BG3 新种子无资料四任务全已验证", 开)
统计链 = 开[0]["链"]
判("统计行列数" in 统计链 and 统计链 != ["读文本并按行拆分", "输出列表 JSON"],
   "BG4 统计任务走长链，短路不再赢", {"链": 统计链})

# ---------- BG5 做不到的任务不得冒充已验证（独立会话，避开睡窗拒工） ----------
S3, csv3, _ = 新会话()
r5, _, _ = 跑(S3, ("预测下个月的销售额", [r'regex:预测值'], "", None), csv3)
判(r5.get("状态") != "已验证", "BG5 预测任务如实不成交",
   {"状态": r5.get("状态"), "原因": str(r5.get("原因"))[:60]})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
