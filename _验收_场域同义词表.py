#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BF：同义词表——没有嵌入模型，也不能让「合计」和「汇总」互不认识。"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程

通过 = 未过 = 0
真表 = os.path.join(BASE, "同义词表.txt")
空表 = os.path.join(tempfile.mkdtemp(prefix="bf_none_"), "不存在.txt")  # 路径不存在 → 空表


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 用表(path):
    # 缓存键含路径，换路径即重读，不需要清缓存
    expbook.同义词路径 = path


S = 场域编程.场域编程会话(tempfile.mkdtemp(prefix="bf_"))

# ---------- BF1 变体折成主词 ----------
用表(真表)
归 = expbook.归一词("按地区合计金额")
判("汇总" in 归 and "合计" not in 归, "BF1 变体折成主词", {"原文": "按地区合计金额", "归一后": 归})

# ---------- BF2 同义查询不再归零 ----------
# 查询与片段刻意只留同义词本身：「合计」vs「汇总」字面零重合，词元与余弦都该是 0
pool = [{"id": "bf1", "name": "汇总", "need": "汇总"}]
用表(空表)
前 = S._内部候选(pool, "合计")[0]["相关度"]
用表(真表)
后 = S._内部候选(pool, "合计")[0]["相关度"]
判(前 == 0.0 and 后 > 0.0, "BF2 同义查询相关度 0 → 正", {"无表": 前, "挂表": 后})

# ---------- BF3 表外词逐位不变 ----------
池外 = [{"id": "a", "name": "统计行列数", "need": "统计 行列 数目"},
        {"id": "b", "name": "输出 JSON", "need": "输出 json 字符串"}]
用表(空表)
无外 = [(r["id"], r["相关度"]) for r in S._内部候选(池外, "统计行列输出")]
用表(真表)
有外 = [(r["id"], r["相关度"]) for r in S._内部候选(池外, "统计行列输出")]
判(无外 == 有外, "BF3 不含变体的查询挂表前后逐位相同", {"无表": 无外, "挂表": 有外})

# ---------- BF4 人工可编辑：只改文件，不改代码 ----------
表2 = os.path.join(tempfile.mkdtemp(prefix="bf_edit_"), "同义词表.txt")
with open(真表, encoding="utf-8") as f:
    原文 = f.read()
with open(表2, "w", encoding="utf-8") as f:
    f.write(原文)
用表(表2)
expbook.归一词("归并")   # 先读一次建立缓存
with open(表2, "a", encoding="utf-8") as f:
    f.write("合并 归并\n")
判(expbook.归一词("归并") == "合并", "BF4 追加一行即生效，不用改代码",
   {"追加": "合并 归并", "归一词('归并')": expbook.归一词("归并")})

用表(真表)   # 收尾还原，别污染同进程的其他检查
print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
