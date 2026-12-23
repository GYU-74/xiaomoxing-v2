#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BO：多链合并——两个并列项各走一条链，合并后再验断言。"""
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


def 新会话(资料=None):
    td = tempfile.mkdtemp(prefix="bo_")
    expbook.DB = os.path.join(td, "t.db")
    csv = os.path.join(td, "销售.csv")
    with open(csv, "w", encoding="utf-8") as f:
        f.write("地区,月份,金额\n东,1,10\n东,2,20\n南,1,30\n南,2,40\n西,1,50\n")
    S = 场域编程.场域编程会话(td)
    if 资料:
        S.执行("占位需求 让资料登记进来", [r'regex:\s*'], 输入=csv, 资料=资料)
    return S, csv, td


统计 = "统计这张销售表有几行几列"
地区 = "按地区汇总金额"

# ---------- BO1 两 dict 合并成功 ----------
S1, csv1, _ = 新会话()
r1 = S1.执行("统计行列并给出地区合计，输出 JSON",
             [r'regex:"rows"\s*:\s*6', r'regex:"东"\s*:\s*30'],
             输入=csv1, 子需求=[统计, 地区])
多1 = r1.get("备忘", {}).get("多链") or {}
判(r1.get("状态") == "已验证" and 多1.get("形态") == "dict 合并",
   "BO1 两条子链合并成 dict 且断言通过",
   {"状态": r1.get("状态"), "形态": 多1.get("形态"), "链": [f.get("name") for f in r1.get("片段", [])]})

# ---------- BO9 预演链 == 实际链（逐条子链步级都跑过） ----------
步 = 多1.get("步级") or []
判(len(步) == 2 and all(all(x.get("通过") is not False for x in b.get("记录") or [])
                        for b in 步),
   "BO9 两条子链各有一份步级记录且逐段未失败",
   [{"条": b.get("第几条"), "段数": len(b.get("记录") or [])} for b in 步])

# ---------- BO2 一条不通 → 待问，点名第几条 ----------
S2, csv2, _ = 新会话()
r2 = S2.执行("统计行列，并且预测下个月销售额", [r'regex:\s*'],
             输入=csv2, 子需求=[统计, "预测下个月的销售额"])
判(r2.get("状态") == "待问" and "第 2 条" in str(r2.get("原因"))
   and not (r2.get("片段") or []),
   "BO2 子链不通时整轮不执行，原因点名第 2 条",
   {"状态": r2.get("状态"), "原因": str(r2.get("原因"))[:90]})

# ---------- BO3 键冲突 → 已拒绝 ----------
# 直连 list[str]→dict：需求里没有「拆列」线索，usable 会（正确地）拒绝凭空补那一步，
# 所以夹具不能依赖拆列，否则测的就不是「键冲突」而是「能不能凭空补片段」。
冲突料 = [
    {"名称": "产甲键", "来源": "测试", "内容": "产甲键 值", "fin": "list[str]", "fout": "dict",
     "功能": "代码/表格", "权重": 0.9,
     "代码": 'def 产甲键(lines: list[str]) -> dict:\n    return {"x": 1}\n'},
    {"名称": "产乙键", "来源": "测试", "内容": "产乙键 值", "fin": "list[str]", "fout": "dict",
     "功能": "代码/表格", "权重": 0.9,
     "代码": 'def 产乙键(lines: list[str]) -> dict:\n    return {"x": 2}\n'},
]
S3, csv3, _ = 新会话(冲突料)
r3 = S3.执行("先产甲键，再产乙键", [r'regex:\s*'],
             输入=csv3, 子需求=["产甲键 x", "产乙键 x"])
判(r3.get("状态") == "已拒绝" and "同名键" in str(r3.get("原因")),
   "BO3 合并遇同名键报冲突，不静默覆盖",
   {"状态": r3.get("状态"), "原因": str(r3.get("原因"))[:80]})

# ---------- BO4 类型不一致 → 已拒绝 ----------
S4, csv4, _ = 新会话()
r4 = S4.执行("统计行列并清洗日志行", [r'regex:\s*'],
             输入=csv4, 子需求=[统计, "清洗文本里的空行和重复行"])
判(r4.get("状态") == "已拒绝" and "不一致" in str(r4.get("原因")),
   "BO4 dict 与 list 混拼被拒，不糊成字符串",
   {"状态": r4.get("状态"), "原因": str(r4.get("原因"))[:80]})

# ---------- BO5 不传子需求：单链行为不变 ----------
S5, csv5, _ = 新会话()
r5 = S5.执行("统计这张销售表有几行几列，输出 JSON",
             [r'regex:"rows"\s*:\s*6', r'regex:"cols"\s*:\s*3'], 输入=csv5)
判(r5.get("状态") == "已验证"
   and [f.get("name") for f in r5.get("片段", [])] ==
   ["读文本并按行拆分", "按逗号拆列", "统计行列数", "输出 JSON"]
   and not (r5.get("备忘", {}).get("多链")),
   "BO5 不传子需求时单链行为逐项不变",
   {"链": [f.get("name") for f in r5.get("片段", [])]})

# ---------- BO6 合并成功：两条链上片段都记成功（多维权过程变化） ----------
变6 = r1.get("备忘", {}).get("权过程变化") or {}
名6 = [f.get("name") for f in r1.get("片段", [])]
判(len(变6) == 5 and all(v.get("事件") == "成功" and v.get("前") and v.get("后")
                       and v["前"] != v["后"] for v in 变6.values())
   and "统计行列数" in 名6 and "按地区汇总金额" in 名6,
   "BO6 合并成功后两条子链上的片段权过程齐变支持（去重后 5 片）",
   {"片段数": len(变6), "链": 名6,
    "样例": next(iter(变6.values()), None)})

# ---------- BO7 合并结果不过断言：全部记失败，不半记 ----------
S7, csv7, _ = 新会话()
r7 = S7.执行("统计行列并给出地区合计，输出 JSON", [r'regex:"不存在的键"'],
             输入=csv7, 子需求=[统计, 地区])
变7 = r7.get("备忘", {}).get("权过程变化") or {}
判(r7.get("状态") == "失败" and 变7 and all(v.get("事件") == "失败"
                                       and v.get("后", {}).get("经验") == -1
                                       for v in 变7.values()),
   "BO7 合并结果不过断言时所有片段齐记失败（经验维冲突），不半记",
   {"状态": r7.get("状态"), "片段数": len(变7)})

# ---------- BO8 某条子链第 2 段炸：点名「第 k 条子链第 m 段」，整轮不执行 ----------
炸料 = [
    {"名称": "炸开拆列", "来源": "测试", "内容": "炸开拆列 表格 炸", "fin": "list[str]",
     "fout": "list[list[str]]", "功能": "代码/表格", "权重": 0.9,
     "代码": 'def 炸开拆列(lines: list[str]) -> list[list[str]]:\n'
             '    raise ValueError("注入故障")\n'},
    # 第二条子链要能独立组出类型链，否则整轮在类型阶段就返回，测不到「段级定位」
    {"名称": "产乙键", "来源": "测试", "内容": "产乙键 值", "fin": "list[str]",
     "fout": "dict", "功能": "代码/表格", "权重": 0.9,
     "代码": 'def 产乙键(lines: list[str]) -> dict:\n    return {"y": 1}\n'},
]
S8, csv8, _ = 新会话(炸料)
# 让 list[str]→list[list[str]] 槽只剩炸片：否则重规划会换掉它，测不到「第 2 段炸」
for fr in S8.exp.frag(含码=False):
    if fr["name"] == "按逗号拆列":
        S8.exp.frag_del(fr["id"])
r8 = S8.执行("炸开拆列 表格 统计行列", [r'regex:"rows"'], 输入=csv8,
             子需求=["炸开拆列 表格 统计行列", "产乙键 值"])
判(r8.get("状态") == "待问" and "第 1 条子链第 2 段" in str(r8.get("原因"))
   and not (r8.get("片段") or []),
   "BO8 子链第 2 段炸时报「第 k 条子链第 m 段」，整轮不执行",
   {"状态": r8.get("状态"), "原因": str(r8.get("原因"))[:110]})

# ---------- BO9 子需求条数：1 条与 6 条都明确拒绝 ----------
S9a, csv9a, _ = 新会话()
r9a = S9a.执行("只做一件事", [r'regex:\s*'], 输入=csv9a, 子需求=["统计这张销售表有几行几列"])
S9b, csv9b, _ = 新会话()
r9b = S9b.执行("六件事一起做", [r'regex:\s*'], 输入=csv9b,
               子需求=["统计行列", "按地区汇总金额", "金额列求和",
                       "清洗空行", "取金额列最大值", "转成 Markdown 表格"])
判(r9a.get("状态") == "已拒绝" and "2–5" in str(r9a.get("原因"))
   and r9b.get("状态") == "已拒绝" and "2–5" in str(r9b.get("原因")),
   "BO9 子需求 1 条与 6 条都明确拒绝（不硬撑、不静默降级）",
   {"1条": r9a.get("状态"), "6条": r9b.get("状态")})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
