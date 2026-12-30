# -*- coding: utf-8 -*-
"""E7：联想边固定折旧与差分比较对照；只认真实 SQLite 状态与公开选链变化。"""
import copy
import json
import math
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook as E

结果 = []
明细 = {}


def 记(名, fn):
    try:
        ok, data = fn()
    except Exception as exc:
        ok, data = False, {"异常": "%s: %s" % (type(exc).__name__, exc)}
    结果.append({"项": 名, "过": bool(ok), "实测": data})
    明细[名] = data
    print(("[通过] " if ok else "[未过] ") + 名 + " " + json.dumps(data, ensure_ascii=False), flush=True)


def 尺():
    return {"α": 0.5, "初始期待": 0.0, "初始期待来源": "独立显式演示值", "扣形": "线性实验"}


def 新库():
    E.DB = os.path.join(tempfile.mkdtemp(prefix="eva_e7_test_"), "e.db")
    E.db()


def 读态(aid):
    return E.assoc_diff_state(aid)


def T1():
    新库()
    try:
        E.assoc_note("甲", "f", "事件成功", tick=0, 差分尺={"初始期待": 0.0})
    except ValueError:
        pass
    else:
        return False, {"应拒绝": "缺α"}
    return E.assoc_count() == 0, {"缺α不写边": E.assoc_count() == 0}


def T2():
    新库(); rows = []
    for t in (0, 1, 2):
        E.assoc_note("甲", "f", "事件成功", tick=t, 差分尺=尺())
        rows.append(读态(E.assoc_id("甲", "f", "事件成功")))
    vals = [(r["差"], r["扣"], r["暂时得数"], r["新期待"], r["次数"]) for r in rows]
    return vals == [(4.0, 0.0, 4.0, 2.0, 1), (2.0, -1.0, 1.0, 3.0, 2),
                    (1.0, -2.0, -1.0, 3.5, 3)], {"三回": vals}


def T3():
    新库(); E.assoc_note("变差", "f", "事件失败", tick=0, 差分尺=尺())
    r = 读态(E.assoc_id("变差", "f", "事件失败"))
    return (r["得到"], r["差"], r["扣"], r["暂时得数"], r["新期待"]) == (-3.0, -3.0, 0.0, -3.0, -1.5), r


def T4():
    新库(); E.assoc_note("甲", "f", "事件成功", tick=7, 差分尺=尺())
    a = copy.deepcopy(读态(E.assoc_id("甲", "f", "事件成功")))
    E.assoc_note("甲", "f", "事件成功", tick=7, 差分尺=尺())
    b = 读态(E.assoc_id("甲", "f", "事件成功"))
    return a == b and a["次数"] == 1, {"前": a, "后": b}


def T5():
    新库(); E.assoc_note("甲", "f", "事件成功", tick=0, 差分尺=尺())
    pool = E._联想池(); aid = E.assoc_id("甲", "f", "事件成功")
    前 = 读态(aid)
    早 = E._联想分("甲", "f", pool, 时钟=0, 差分尺=尺())
    晚 = E._联想分("甲", "f", pool, 时钟=50, 差分尺=尺())
    后 = 读态(aid)
    return 早 == 4.0 and 晚 == 2.0 and 前 == 后, {"0": 早, "50": 晚, "读不改状态": 前 == 后}


def T6():
    新库(); E.assoc_note("甲", "f", "事件成功", tick=0)
    pool = E._联想池()
    a = E._联想分("甲", "f", pool, 时钟=0)
    b = E._联想分("甲", "f", pool, 时钟=50)
    return a == 4.0 and b == 2.0, {"旧0": a, "旧50": b}


def T7():
    新库(); E.assoc_note("甲", "f", "事件成功", tick=0)
    pool = E._联想池()
    try:
        E._联想分("甲", "f", pool, 时钟=0, 差分尺=尺())
    except ValueError as exc:
        return "缺少差分状态" in str(exc), {"拒绝回退": str(exc)}
    return False, {"应拒绝": "旧固定折旧不能冒充差分"}


def T8():
    新库()
    E.assoc_note("重复", "hit", "事件成功", tick=0)
    E.assoc_note("未踩", "idle", "事件成功", tick=0)
    旧池 = E._联想池()
    E.assoc_note("未踩", "idle", "事件成功", tick=0, 差分尺=尺())
    点 = {}
    for t in range(1, 101):
        E.assoc_note("重复", "hit", "事件成功", tick=t, 差分尺=尺())
        if t in (10, 50, 100):
            新池 = E._联想池()
            旧重复 = E._联想分("重复", "hit", 旧池, 时钟=t)
            旧未踩 = E._联想分("未踩", "idle", 旧池, 时钟=t)
            新重复 = E._联想分("重复", "hit", 新池, 时钟=t, 差分尺=尺())
            新未踩 = E._联想分("未踩", "idle", 新池, 时钟=t, 差分尺=尺())
            点[str(t)] = {"旧": {"重复": 旧重复, "未踩": 旧未踩, "正存活数": int(旧重复 > 0) + int(旧未踩 > 0)},
                           "新": {"重复": 新重复, "未踩": 新未踩, "正存活数": int(新重复 > 0) + int(新未踩 > 0)}}
    return (点["10"]["旧"]["正存活数"] == 2 and 点["10"]["新"]["正存活数"] == 1
            and 点["50"]["新"]["重复"] < 0 and 点["100"]["新"]["未踩"] > 0), 点


def T9():
    新库(); db = E.DB
    E.assoc_note("甲", "f", "事件成功", tick=3, 差分尺=尺())
    a = 读态(E.assoc_id("甲", "f", "事件成功"))
    E.DB = db
    b = 读态(E.assoc_id("甲", "f", "事件成功"))
    return a == b and b["tick"] == 3, {"重开": b}


def T10():
    新库()
    for name in ("frags.example.json", "frags.assoc.json"):
        E.frag_import(os.path.join(BASE, name))
    E.frag_add("代码/表格", "求行最大值", "逐行取最大值", "list[str]", "dict",
               'def 求行最大值(rows):\n    return {"最大值": [1]}\n')
    E.frag_add("代码/表格", "求行平均值", "逐行取平均值", "list[str]", "dict",
               'def 求行平均值(rows):\n    return {"平均值": [1]}\n')
    名 = {f["name"]: f["id"] for f in E.frag()}
    need = "求行数值 最大"
    for t in range(3):
        E.assoc_note(need, 名["求行平均值"], "事件成功", tick=t, 差分尺=尺())
    pool = [{**f, "_weight": 1.0} for f in E.frag()]
    旧, _ = E._chain(pool, need, "any", "dict", 2, 时钟=2)
    新, _ = E._chain(pool, need, "any", "dict", 2, 时钟=2, 联想差分尺=尺())
    旧名 = [f["name"] for f in 旧] if 旧 else None
    新名 = [f["name"] for f in 新] if 新 else None
    return 旧名 != 新名 and 旧名[-1] == "求行平均值" and 新名[-1] == "求行最大值", {"旧": 旧名, "新": 新名}


def T11():
    import 场域编程 as F
    td = tempfile.mkdtemp(prefix="eva_e7_field_")
    with open(os.path.join(td, "销售.csv"), "w", encoding="utf-8") as f:
        f.write("地区,月份,金额\n华东,1,120\n华南,2,80\n华北,3,95\n")
    会话 = F.场域编程会话(td)
    会话.state["联想差分尺"] = 尺()
    需求 = "统计这张销售表有几行几列，输出 JSON"
    断言 = [r'regex:"rows"\s*:\s*4', r'regex:"cols"\s*:\s*3']
    r1 = 会话.执行(需求, 断言, 输入="销售.csv")
    c = E.db(); n1 = c.execute("SELECT COUNT(*) FROM assoc_diff_log").fetchone()[0]; c.close()
    r2 = 会话.执行(需求, 断言, 输入="销售.csv")
    c = E.db(); n2 = c.execute("SELECT COUNT(*) FROM assoc_diff_log").fetchone()[0]; c.close()
    return (r1["状态"] == "已验证" and r2["状态"] == "已验证" and n1 > 0 and n2 == 2 * n1), {
        "首轮": r1["状态"], "次轮": r2["状态"], "差分日志": [n1, n2]}


def T12():
    新库(); 首个非正 = None
    for t in range(10):
        E.assoc_note("重复", "f", "事件成功", tick=t, 差分尺=尺())
        分 = E._联想分("重复", "f", E._联想池(), 时钟=t, 差分尺=尺())
        if 分 <= 0 and 首个非正 is None:
            首个非正 = t + 1
            break
    aid = E.assoc_id("重复", "f", "事件成功")
    c = E.db(); 日志数 = c.execute("SELECT COUNT(*) FROM assoc_diff_log WHERE id=?", (aid,)).fetchone()[0]; c.close()
    try:
        E.assoc_note("重复", "f", "事件成功", tick=t - 1, 差分尺=尺())
    except ValueError as exc:
        倒退拒绝 = "时钟倒退" in str(exc)
    else:
        倒退拒绝 = False
    return 首个非正 == 3 and 日志数 == 3 and 倒退拒绝, {
        "重复成功边首个非正回": 首个非正, "历史日志数": 日志数, "时钟倒退拒绝": 倒退拒绝}


for i in range(1, 13):
    记("E7-%d" % i, globals()["T%d" % i])

过 = sum(r["过"] for r in 结果)
summary = {"通过": 过, "未过": len(结果) - 过, "结果": 结果}
with open(os.path.join(BASE, "差分比较器E7联想边_实测证据.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)
print("\n合计 通过 %d / 未过 %d" % (过, len(结果) - 过))
sys.exit(0 if 过 == len(结果) else 1)
