#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BH：失败重规划——断了先换同槽候选，再断才问人。"""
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


def 段(名, fin, fout, code, source=""):
    return {"id": 名, "name": 名, "fin": fin, "fout": fout, "source": source, "code": code}


td = tempfile.mkdtemp(prefix="bh_")
数据 = os.path.join(td, "三行两列.csv")
with open(数据, "w", encoding="utf-8") as f:
    f.write("a,b\n1,2\n3,4\n")

首 = 段("读文件", "str", "str", "import sys\n\n\ndef 读文件(v):\n    return v\n",
        source="open(sys.argv[1], encoding='utf-8').read()")
拆行 = 段("拆行", "str", "list", "def 拆行(v):\n    return v.splitlines()\n")
炸 = 段("炸列", "list", "list", "def 炸列(v):\n    raise ValueError('注入故障')\n")
收 = 段("收", "list", "str", "def 收(v):\n    return str(v)\n")
好列 = 段("好列", "list", "list", "def 好列(v):\n    return [x.split(',') for x in v]\n")
坏列2 = 段("坏列2", "list", "list", "def 坏列2(v):\n    raise ValueError('又坏')\n")

# ---------- BH1 单段故障能换 ----------
链 = [首, 拆行, 炸, 收]
新链, 记 = expbook.重规划(链, [首, 拆行, 炸, 好列, 收], "拆列", 数据, 3)
步 = expbook.步级校验(新链, 数据)
判([f["name"] for f in 新链] == ["读文件", "拆行", "好列", "收"]
   and all(x.get("通过") is True for x in 步) and len(记) == 1
   and 记[0]["段"] == 3 and 记[0]["换成"] == "好列",
   "BH1 第 3 段换成同槽候选后步级全过",
   {"链": [f["name"] for f in 新链], "尝试": 记,
    "步级": [(x["段"], x.get("通过")) for x in 步]})

# ---------- BH2 无候选不死循环 ----------
新2, 记2 = expbook.重规划([首, 拆行, 炸, 收], [首, 拆行, 炸, 收], "拆列", 数据, 3)
判(len(记2) == 1 and 记2[0]["候选数"] == 0 and [f["name"] for f in 新2] == ["读文件", "拆行", "炸列", "收"],
   "BH2 同槽为空时一轮即停、链原样返回", {"尝试": 记2, "链": [f["name"] for f in 新2]})

# ---------- BH3 上限生效 ----------
多坏 = [坏列2, 段("坏列3", "list", "list", "def 坏列3(v):\n    raise ValueError('3')\n"),
        段("坏列4", "list", "list", "def 坏列4(v):\n    raise ValueError('4')\n"),
        段("坏列5", "list", "list", "def 坏列5(v):\n    raise ValueError('5')\n"),
        段("坏列6", "list", "list", "def 坏列6(v):\n    raise ValueError('6')\n")]
_, 记3 = expbook.重规划([首, 拆行, 炸, 收], [首, 拆行, 炸, 收] + 多坏, "拆列", 数据, 2)
判(len(记3) == 2, "BH3 上限 2 时只换 2 轮", {"尝试条数": len(记3),
                                          "换成": [x["换成"] for x in 记3]})

# ---------- BH4/BH5 真实任务：预演==实际，且不动权 ----------
expbook.DB = os.path.join(td, "t.db")
S = 场域编程.场域编程会话(td)
断言 = [r'regex:"rows"\s*:\s*3', r'regex:"cols"\s*:\s*2']
权前 = {f["id"]: S._记忆权(f["id"])["维"] for f in S.exp.frag(含码=False)}
r = S.执行("统计表格行列并输出 JSON", 断言, 输入=数据)
g = r.get("策略组") or {}
预演 = ((g.get("问") or {}).get("回路") or {}).get("预演链") or []
实际 = [f.get("name") or f.get("名称") for f in (r.get("片段") or [])]
判(预演 and 预演 == 实际 and not ((g.get("问") or {}).get("回路") or {}).get("重规划"),
   "BH4 预演链与实际链逐段相等（本轮无需替换）",
   {"预演": 预演, "实际": 实际})

权后 = {f["id"]: S._记忆权(f["id"])["维"] for f in S.exp.frag(含码=False)}
# 重规划是纯预跑：单独再跑一次，权不得因此变动
_, _ = expbook.重规划([首, 拆行, 炸, 收], [首, 拆行, 炸, 好列, 收], "拆列", 数据, 3)
权再 = {f["id"]: S._记忆权(f["id"])["维"] for f in S.exp.frag(含码=False)}
判(权后 == 权再, "BH5 重规划不动任何片段记忆权证词",
   {"变动": [k for k in 权后 if 权后[k] != 权再.get(k)]})

# ---------- BH4b 端到端：排序选到坏片段，自动换掉并真跑成功 ----------
td2 = tempfile.mkdtemp(prefix="bh_e2e_")
数据2 = os.path.join(td2, "三行两列.csv")
with open(数据2, "w", encoding="utf-8") as f:
    f.write("a,b\n1,2\n3,4\n")
expbook.DB = os.path.join(td2, "t.db")
S2 = 场域编程.场域编程会话(td2)
for fr in S2.exp.frag(含码=False):
    if fr["name"] == "按逗号拆列":   # 挪走好片段，只留我们自己造的一好一坏
        S2.exp.frag_del(fr["id"])
# 坏：need 与需求更接近，排序必选它；好：同槽但 need 更远
S2.exp.frag_add("代码/表格", "坏拆列", "统计表格 行列 拆分 列 表格",
                "list[str]", "list[list[str]]",
                "def 坏拆列(x):\n    raise ValueError('坏拆列故意失败')\n")
S2.exp.frag_add("代码/表格", "好拆列", "拆列",
                "list[str]", "list[list[str]]",
                "def 好拆列(x):\n    return [r.split(',') for r in x]\n")
r2 = S2.执行("统计表格行列并输出 JSON", 断言, 输入=数据2)
g2 = r2.get("策略组") or {}
回2 = (g2.get("问") or {}).get("回路") or {}
预2 = 回2.get("预演链") or []
实2 = [f.get("name") or f.get("名称") for f in (r2.get("片段") or [])]
记2 = 回2.get("重规划") or []
话2 = (g2.get("切") or {}).get("话术") or ""
判(r2.get("状态") == "已验证" and "好拆列" in 预2 and "坏拆列" not in 预2
   and 记2 and 记2[0].get("失败片段") == "坏拆列" and 记2[0].get("换成") == "好拆列"
   and 预2 == 实2 and "已换同槽" in 话2,
   "BH4b 选到坏片段→自动换好→真跑已验证，预演==实际",
   {"状态": r2.get("状态"), "预演": 预2, "实际": 实2, "尝试": 记2, "话术": 话2})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
