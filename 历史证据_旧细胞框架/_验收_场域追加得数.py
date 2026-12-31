#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DR：得数是临时数，不是固权——同一件事每次追加要求都往上加。

用户口径：做模型 ＞ 第一次提出 ＋ 新要求。
第一次若把“做模型”固成一个数，后来的要求就加不上去了；所以
  ① 得数＝此刻活着的那几条事件逐维相加的绝对值和（读一次现算一次）；
  ② 同文同题再进来，若带新维 → 是新事件（追加），不是重复调用；
  ③ 维没变才是调用：只记次数，不加权、不推拍、不落行。

隔离：XIAOMOXING_DATA 指向临时目录，账/日志/快照只写临时目录。
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def _载(名, 路径):
    spec = importlib.util.spec_from_file_location(名, 路径)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _行数(路径):
    return sum(1 for x in open(路径, encoding="utf-8") if x.strip())


def main():
    TD = tempfile.mkdtemp(prefix="dr_")
    os.environ["XIAOMOXING_DATA"] = TD
    try:
        jx = _载("记忆账dr", os.path.join(BASE, "记忆账.py"))
        账 = jx.记忆账(os.path.join(TD, "账DR"))
        文 = "做模型"
        题 = "任务:做模型"

        # DR1 第一次提出：得数只等于这一次展开的那几维
        账.入流(文, 维={"字": 0.6, "文11": -0.21}, 题=题)
        w1 = 账.读W(文)
        判(abs(w1["得数"] - 0.81) < 1e-9 and w1["展开维"] == 2,
           "DR1 第一次提出：得数＝这几次展开维之和（0.6+0.21）",
           {"得数": w1["得数"], "展开维": w1["展开维"]})

        # DR2 追加新要求：同文同题、带新维 → 新事件，得数变大
        n0 = _行数(账.日志)
        r2 = 账.入流(文, 维={"色": 0.4, "文410": 0.22}, 题=题)
        w2 = 账.读W(文)
        判((not r2.get("调用")) and _行数(账.日志) == n0 + 1
           and w2["得数"] > w1["得数"] and w2["展开维"] > w1["展开维"],
           "DR2 追加要求：带新维＝新事件，得数往上加（不被第一次固权）",
           {"得数": [w1["得数"], w2["得数"]], "展开维": [w1["展开维"], w2["展开维"]],
            "新增行": _行数(账.日志) - n0})

        # DR3 原样再说一次：维没变＝调用，不加权、不落行
        n1 = _行数(账.日志)
        r3 = 账.入流(文, 维={"色": 0.4, "文410": 0.22}, 题=题)
        w3 = 账.读W(文)
        判(bool(r3.get("调用")) and _行数(账.日志) == n1 and w3["得数"] == w2["得数"],
           "DR3 同维重复：只记调用，得数不涨、账不生行",
           {"调用": r3.get("调用"), "得数": w3["得数"]})

        # DR4 只留日志重开：得数/展开维逐字重算出来，不靠快照里的固定数
        账2 = jx.记忆账(os.path.join(TD, "账DR"))
        w4 = 账2.读W(文)
        判(w4["得数"] == w2["得数"] and w4["展开维"] == w2["展开维"],
           "DR4 重开重放：得数从日志现算，与关账前逐字相同",
           {"得数": w4["得数"], "展开维": w4["展开维"]})

        # DR5 落盘的权只是当次观测，不是事件属性：快照里不存“得数”
        snap = os.path.join(TD, "账DR", "场域编程", "记忆账快照.json")
        obj = json.load(open(snap, encoding="utf-8")) if os.path.isfile(snap) else {}
        判(not any("得数" in (row or {}) for row in (obj.get("缓") or [])),
           "DR5 快照不存得数（得数现算，不钉死进账）",
           {"快照缓条数": len(obj.get("缓") or [])})

        # DR6 分账：两路读数各占一个字段，主口径未裁时明确 UNKNOWN，不合成一个总分
        w6 = 账.读W(文)
        判(w6.get("dim_abs_sum") == w6.get("得数")
           and w6.get("dim_union_count") == w6.get("展开维")
           and w6.get("dr_primary") == "UNKNOWN",
           "DR6 分账：dim_abs_sum／dim_union_count 并列，dr_primary=UNKNOWN（主口径未裁）",
           {"dim_abs_sum": w6.get("dim_abs_sum"), "dim_union_count": w6.get("dim_union_count"),
            "dr_primary": w6.get("dr_primary")})
    finally:
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
