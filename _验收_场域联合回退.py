#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BV：多段联合替换的通用笛卡尔回退（迭代加深 + 同槽候选 + 断言快筛）。"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程 as F

通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 会话():
    td = tempfile.mkdtemp(prefix="bv_")
    expbook.DB = os.path.join(td, "t.db")
    return F.场域编程会话(td)


def 片(fid, name, fin, fout, need):
    return {"id": fid, "name": name, "fin": fin, "fout": fout, "need": need}


链 = [
    片("r", "读", "str", "list[str]", "读取 文本 拆分 汇总 输出"),
    片("s0", "拆错", "list[str]", "rows", "拆列 表格"),
    片("h0", "汇错", "rows", "dict", "汇总 金额"),
    片("o", "输出", "dict", "str", "输出 文本"),
]
池 = list(链)
for i in (1, 2, 3):
    池.append(片("s%d" % i, "拆%d" % i, "list[str]", "rows", "拆列 表格"))
    池.append(片("h%d" % i, "汇%d" % i, "rows", "dict", "汇总 金额"))

# 只认「拆2 + 汇2」同时改；任何单槽改都过不了
def 好链(x):
    names = [f["name"] for f in x]
    return "拆2" in names and "汇2" in names


S = 会话()
正式 = []


def 试跑(新链):
    正式.append([f["name"] for f in 新链])
    return {"verdict": "verified" if 好链(新链) else "failed"}


r = S._槽位回退(链, {f["id"]: 0.0 for f in 链}, 池, "拆列汇总金额输出", 试跑,
              上限=8, 预筛=好链)
名 = [f["name"] for f in (r["链"] or [])]
成功记录 = [a for a in r["尝试"] if a.get("裁决") == "verified"]
判(r["链"] is not None and "拆2" in 名 and "汇2" in 名 and 名[0] == "读"
   and 名[-1] == "输出",
   "BV1 单槽全过不了时，联合笛卡尔搜索找到「拆2+汇2」并 verified",
   {"链": 名, "正式次数": len(正式)})

判(len(成功记录) == 1 and len(成功记录[0].get("改动") or []) == 2
   and {x["换成"] for x in 成功记录[0]["改动"]} == {"拆2", "汇2"}
   and 成功记录[0]["段"] == 成功记录[0]["改动"][0]["段"]
   and 成功记录[0]["原"] == 成功记录[0]["改动"][0]["原"]
   and 成功记录[0]["换成"] == 成功记录[0]["改动"][0]["换成"],
   "BV2 联合尝试记录含「改动」两项，且保留 段/原/换成/裁决 兼容字段",
   成功记录[0] if 成功记录 else None)

判(len(正式) <= 8 and len(正式) >= 2,
   "BV3 正式 compose 仍只对快筛通过者调用，总次数 ≤ 上限 8",
   {"正式": 正式, "预筛淘汰": r["预筛淘汰"]})


# 不可能任务：预筛全 False，联合快筛按上限截断并如实失败，不冒充
调用 = []


def 永不(新链):
    调用.append(1)
    return False


r2 = S._槽位回退(链, {f["id"]: 0.0 for f in 链}, 池, "拆列汇总金额输出",
                 lambda x: {"verdict": "failed"}, 上限=8, 预筛=永不, 快筛上限=10)
槽候选数 = sum(1 for f in 池
             if f["id"] not in {x["id"] for x in 链}
             and f["fin"] in ("list[str]", "rows"))
# 单槽阶段先试完全部同槽候选，再联合快筛最多 10 次
判(r2["链"] is None and len(r2["尝试"]) == 1 and r2["尝试"][0]["裁决"] == "failed"
   and len(调用) <= 槽候选数 + 10,
   "BV4 全做不到时快筛截断、如实 failed，并保留 1 条正式失败尝试",
   {"链": r2["链"], "尝试": r2["尝试"], "预筛调用": len(调用),
    "槽候选数": 槽候选数, "预筛淘汰": r2["预筛淘汰"]})

print("合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
