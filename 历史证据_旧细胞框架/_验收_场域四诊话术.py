#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 AW：四诊的话术——先复述、再给框架、再问行不行。"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程

通过 = 未过 = 0
表格断言 = [r'regex:"rows"\s*:\s*3', r'regex:"cols"\s*:\s*2']


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 新会话():
    td = tempfile.mkdtemp(prefix="aw_")
    expbook.DB = os.path.join(td, "t.db")
    with open(os.path.join(td, "三行两列.csv"), "w", encoding="utf-8") as f:
        f.write("a,b\n1,2\n3,4\n")
    return 场域编程.场域编程会话(td), td


S, _ = 新会话()

# 通的情况
r = S.执行("统计表格行列并输出 JSON", 表格断言, 输入="三行两列.csv")
g = r.get("策略组") or {}
问, 切 = g.get("问") or {}, g.get("切") or {}
判(切.get("话术") and "类型链能接" in 切["话术"] and "我这就试" in 切["话术"]
   and "行不行" not in 切["话术"] and 切.get("动作") == "执行",
   "AW4 通时是执行式话术", {"话术": 切.get("话术"), "动作": 切.get("动作")})

# 不通的情况：目标不可达
r2 = S.执行("统计表格行列并输出 JSON", 表格断言, 输入="三行两列.csv", 目标="zzz")
g2 = r2.get("策略组") or {}
问2, 切2 = g2.get("问") or {}, g2.get("切") or {}
复, 框 = 问2.get("复述") or {}, 问2.get("框架") or {}

四个都在 = all(k in 复 for k in ("类别", "起点", "目标", "断言数"))
判(四个都在 and all(str(复[k]) in 复.get("您是说", "") for k in ("类别", "起点", "目标")),
   "AW1 复述含类别/起点/目标/断言数且串里都在",
   {"复述": 复.get("您是说"), "断言数": 复.get("断言数")})

判((框.get("已定") or []) and (框.get("缺口") or {}).get("类型"),
   "AW2 不通时仍给方案框架：已定前缀 + 缺口类型",
   {"已定": 框.get("已定"), "缺口": 框.get("缺口")})

话 = 切2.get("话术") or ""
判(all(k in 话 for k in ("您是说", "这样办", "行不行")),
   "AW3 话术三段式：您是说 / 这样办 / 行不行", {"话术": 话})

判(切2.get("动作") == "确认" and 切2.get("执行") is False,
   "AW5 不通时动作=确认、不执行",
   {"动作": 切2.get("动作"), "执行": 切2.get("执行")})

# AW6 措辞不推诿（不含「分叉太多」，且点明所有候选都指向目标）
p = [{"id": "s", "name": "起 转接", "need": "开头 转接", "fin": "str", "fout": "t0",
      "source": "x", "probed": 1}]
for i in range(6):
    for j in range(6):
        p.append({"id": "f%d_%d" % (i, j), "name": "岔%d_%d 转接" % (i, j),
                  "need": "转接 步骤", "fin": "t%d" % i, "fout": "t%d" % (i + 1),
                  "source": "", "probed": 1})
_, why = expbook._chain(p, "开头 转接 步骤", "str", "no_such_end", None, {}, 预算=50)
判("没走完" in (why or "") and "所有候选都指向目标" in (why or "")
   and "分叉太多" not in (why or ""),
   "AW6 预算耗尽措辞不推诿", {"原因": why})

# AW6b 最长前缀可独立调用
前缀, 断点 = expbook._最长前缀(p, "开头 转接 步骤", "str", "no_such_end", None)
判(len(前缀) >= 1 and 断点 and 断点 != "no_such_end",
   "AW6b _最长前缀 走到断点就停并报类型",
   {"段数": len(前缀), "断点": 断点, "首段": 前缀[0]["name"] if 前缀 else None})

# 确认不动权
权前 = {f["id"]: S._记忆权(f["id"])["维"] for f in S.exp.frag(含码=False)}
S.执行("统计表格行列并输出 JSON", 表格断言, 输入="三行两列.csv", 目标="zzz")
权后 = {f["id"]: S._记忆权(f["id"])["维"] for f in S.exp.frag(含码=False)}
判(权前 == 权后, "AW5b 确认不动任何片段记忆权证词",
   {"变动": [k for k in 权前 if 权前[k] != 权后.get(k)]})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
