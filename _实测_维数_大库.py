# -*- coding: utf-8 -*-
"""大库维数实测：几百片入池后，五档维数各跑一遍。

先建一个 318 片的模板库（11 种子 + 307 扩样，扩样全部带 probe 自检），
每档维数各拷一份库、各自开会话，跑同一批任务，记录：
  1) 目标片段在 318 片里的余弦名次
  2) 端到端状态 / 实际链 / 是否走了 BR 槽位回退
"""
import os
import shutil
import sys
import tempfile
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程 as F
import _扩样_表格库

CSV = "地区,月份,金额\n东,1,10\n东,2,20\n南,1,30\n南,2,40\n西,1,50\n"
维数表 = [64, 256, 1024, 4096, 16384]
模板 = "/tmp/大库_template.db"

# 每个任务：(需求, 断言, 目标片段名)
任务 = [
    ("统计这张销售表有几行几列，输出 JSON",
     [r'regex:"rows"\s*:\s*6', r'regex:"cols"\s*:\s*3'], "统计行列数"),
    ("按地区汇总金额，输出 JSON",
     [r'regex:"东"\s*:\s*30', r'regex:"南"\s*:\s*70'], "按地区汇总金额"),
    ("按月份汇总金额，输出 JSON",
     [r'regex:"1"\s*:\s*90', r'regex:"2"\s*:\s*60'], "按月份汇总金额"),
    ("取金额列的最大值，输出 JSON",
     [r'regex:"max"\s*:\s*50'], "取金额列最大值"),
    ("把表格转成 Markdown，输出文本",
     [r'regex:\|\s*地区\s*\|'], "转成 Markdown 表格"),
    ("统计这张表有多少行数据",
     [r'regex:"rows"\s*:\s*5'], "统计行数"),
    ("金额列求和，输出 JSON",
     [r'regex:"total"\s*:\s*150'], "金额列求和"),
    ("按部门汇总利润，输出 JSON",
     [r'regex:"东"\s*:\s*30'], "按部门汇总利润"),
    ("把每一行用逗号拼接，输出文本",
     [r'regex:东,1,10'], "列表拼接逗号"),
]


def 建模板():
    if os.path.isfile(模板):
        return
    td = tempfile.mkdtemp(prefix="tmpl_")
    expbook.DB = os.path.join(td, "经验册.db")
    fs = _扩样_表格库.生成()
    t0 = time.time()
    for f in fs:
        expbook.frag_add(f["feature"], f["name"], f["need"], f["fin"], f["fout"],
                         f["code"], f.get("source", ""), f.get("probe", ""))
    n = len(expbook.frag(含码=False))
    print("[模板] 片段 %d（扩样 %d，用时 %.1fs）→ %s" % (n, len(fs), time.time() - t0, 模板))
    shutil.copy2(expbook.DB, 模板)


def 开库(维):
    td = tempfile.mkdtemp(prefix="big_")
    root = os.path.join(td, "场域编程")
    os.makedirs(root, exist_ok=True)
    shutil.copy2(模板, os.path.join(root, "经验册.db"))
    with open(os.path.join(td, "销售.csv"), "w", encoding="utf-8") as f:
        f.write(CSV)
    S = F.场域编程会话(td)
    S.设置维数(维)
    return S, td


def 余弦名次(S, 需求, 断言, 目标名):
    pool = S.exp.frag(含码=False)
    文 = ["%s %s" % (f["name"], f["need"]) for f in pool]
    q = 需求 + " " + " ".join(断言)
    余 = F._余弦矩阵([q], 文, S.向量维)[0]
    排 = sorted(zip(余, [f["name"] for f in pool]), key=lambda x: -x[0])
    名 = [i for i, (_, n) in enumerate(排, 1) if n == 目标名]
    return (名[0] if 名 else -1), round(排[0][0], 4), len(pool)


def 主():
    建模板()
    log = []
    for 维 in 维数表:
        t0 = time.time()
        行 = []
        for 需求, 断言, 目标 in 任务:
            S, td = 开库(维)
            try:
                名次, 峰, 池 = 余弦名次(S, 需求, 断言, 目标)
                状态 = "?"
                链 = []
                try:
                    r = S.执行(需求, 断言, 输入=os.path.join(td, "销售.csv"))
                    状态 = r.get("状态")
                    链 = [f.get("name") for f in (r.get("片段") or [])]
                except Exception as exc:
                    状态 = "异常:%s" % str(exc)[:60]
                回退 = len((S.state.get("最近备忘") or {}).get("槽位回退") or [])
                行.append({"目标": 目标, "名次": 名次, "池": 池, "峰值": 峰,
                          "状态": 状态, "链": 链, "回退": 回退})
            finally:
                shutil.rmtree(td, ignore_errors=True)
        log.append((维, time.time() - t0, 行))
        print("\n== %d 维（%.1fs）" % (维, time.time() - t0))
        for x in 行:
            print("  %-16s 名次%3d/%-3d 峰%.3f  %-6s 回退%d  %s"
                  % (x["目标"], x["名次"], x["池"], x["峰值"], x["状态"], x["回退"],
                     "→".join(x["链"])))
    return log


if __name__ == "__main__":
    主()
