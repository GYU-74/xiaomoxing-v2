#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BE：步级校验——每段跑完就验，断在哪段说哪段。"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程

通过 = 未过 = 0
表格断言 = [r'regex:"rows"\s*:\s*6', r'regex:"cols"\s*:\s*3']


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 新会话():
    td = tempfile.mkdtemp(prefix="be_")
    expbook.DB = os.path.join(td, "t.db")
    with open(os.path.join(td, "销售.csv"), "w", encoding="utf-8") as f:
        f.write("地区,月份,金额\n东,1,10\n东,2,20\n南,1,30\n南,2,40\n西,1,50\n")
    return 场域编程.场域编程会话(td), td


# ---------- BE1 真实任务：四段逐段通过 ----------
S, td = 新会话()
r = S.执行("统计这张销售表有几行几列，输出 JSON", 表格断言,
           输入=os.path.join(td, "销售.csv"))
g = r.get("策略组") or {}
问 = g.get("问") or {}
步 = 问.get("步级") or []
判(len(步) == 4 and [x.get("段") for x in 步] == [1, 2, 3, 4]
   and all(x.get("通过") is True for x in 步)
   and [x.get("输出类型") for x in 步] == ["list", "list", "dict", "str"]
   and r.get("状态") == "已验证",
   "BE1 四段逐段通过，段号连续，且整链真断言也过",
   {"状态": r.get("状态"),
    "段": [(x.get("段"), x.get("名称"), x.get("通过"), x.get("输出类型")) for x in 步]})

# ---------- BE2 注入故障：定位到第 3 段并停住 ----------
def 段(名, fin, fout, code, source=""):
    return {"id": 名, "name": 名, "fin": fin, "fout": fout, "source": source, "code": code}


def 链(炸):
    return [
        段("读文件", "str", "str",
           "import sys\n\n\ndef 读文件(v):\n    return v\n",
           source="open(sys.argv[1], encoding='utf-8').read()"),
        段("拆行", "str", "list", "def 拆行(v):\n    return v.splitlines()\n"),
        (段("炸", "list", "list", "def 炸(v):\n    raise ValueError('注入故障')\n") if 炸
         else 段("拆列", "list", "list", "def 拆列(v):\n    return [x.split(',') for x in v]\n")),
        段("收", "list", "str", "def 收(v):\n    return str(v)\n"),
    ]


好 = expbook.步级校验(链(False), os.path.join(td, "销售.csv"))
坏 = expbook.步级校验(链(True), os.path.join(td, "销售.csv"))
判(all(x.get("通过") is True for x in 好) and len(好) == 4,
   "BE2a 同构链全通作对照", {"段数": len(好), "类型": [x.get("输出类型") for x in 好]})
判(len(坏) == 3 and 坏[-1].get("段") == 3 and 坏[-1].get("通过") is False
   and "注入故障" in str(坏[-1].get("错误")),
   "BE2b 断在第 3 段、第 4 段不再出现",
   {"段数": len(坏), "段": 坏[-1].get("段"), "错误": 坏[-1].get("错误")})

# ---------- BE3 无函数体的片段记「跳过」，不算失败 ----------
顶 = expbook.步级校验([段("顶层语句", "str", "str", "x = 1\n")], "")
判(len(顶) == 1 and 顶[0].get("通过") is None and 顶[0].get("跳过"),
   "BE3 无可调用函数记跳过而非失败", {"记录": 顶[0]})

# ---------- BE4 步级失败只披露，不否决 ----------
假问 = {"复述": {"您是说": "数据统计场景，把 any 变成 str，并满足 2 条断言"},
        "回路": {"通": True, "预演链": ["读文件", "拆行", "炸", "收"]},
        "框架": {"已定": ["读文件", "拆行", "炸", "收"], "缺口": None},
        "步级": 坏, "待问": []}
切 = S._切({"类别": "数据统计"}, {"首选": None}, 假问)
话 = 切.get("话术") or ""
判(切.get("动作") == "执行" and 切.get("执行") is True
   and "第 3 段" in 话 and "炸" in 话 and "注入故障" in 话,
   "BE4 步级失败不改动作，只在话术里点名第 3 段",
   {"动作": 切.get("动作"), "话术": 话})

权前 = {f["id"]: S._记忆权(f["id"])["维"] for f in S.exp.frag(含码=False)}
S._切({"类别": "数据统计"}, {"首选": None}, 假问)
权后 = {f["id"]: S._记忆权(f["id"])["维"] for f in S.exp.frag(含码=False)}
判(权前 == 权后, "BE4b 步级失败不动任何片段记忆权证词",
   {"变动": [k for k in 权前 if 权前[k] != 权后.get(k)]})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
