#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BC：类型名归一，不让一个空格断掉整条链。"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook

通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 片(fid, name, need, fin, fout, source=""):
    return {"id": fid, "name": name, "need": need, "fin": fin, "fout": fout,
            "source": source, "probed": 1}


def 组(foutA, finB):
    pool = [片("a", "起 转接", "转接 开始", "str", foutA, "x"),
            片("b", "末 转接", "转接 结束", finB, "done")]
    chain, why = expbook._chain(pool, "转接 开始 结束", "any", "done", None, {})
    return [f["name"] for f in (chain or [])], why


BC1, _ = 组("str ", "str")
判(BC1 == ["起 转接", "末 转接"], "BC1 尾空格可接", {"链": BC1})

BC2, _ = 组("str", "  str")
判(BC2 == ["起 转接", "末 转接"], "BC2 首空格可接", {"链": BC2})

BC3, _ = 组("list[str]  ", "list[str]")
判(BC3 == ["起 转接", "末 转接"], "BC3 多空格可接", {"链": BC3})

BC4, why4 = 组("str", "Str")
判(not BC4 and "缺中间片段" in (why4 or ""), "BC4 大小写不混：Str ≠ str", {"原因": why4})

# BC5 归一不改存储：_最长前缀 同样认空格
pool5 = [片("a", "起 转接", "转接 开始", "str", "mid ", "x"),
         片("b", "末 转接", "转接 结束", " mid", "done")]
前缀, 断点 = expbook._最长前缀(pool5, "转接 开始 结束", "any", "done", None)
判([f["name"] for f in 前缀] == ["起 转接", "末 转接"] and 断点 == "done",
   "BC5 _最长前缀 同样按归一比较", {"段数": len(前缀), "断点": 断点})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
