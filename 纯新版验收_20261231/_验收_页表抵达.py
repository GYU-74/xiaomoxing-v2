# -*- coding: utf-8 -*-
"""判据 EV：任务页表抵达、深浅分层，当前纯局部主树独立隔离验收。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = Path(tempfile.mkdtemp(prefix="EV页表抵达_"))
os.environ["XIAOMOXING_DATA"] = str(DATA)
os.environ["EVA_SLOW_INTERVAL"] = "0"
sys.path.insert(0, str(ROOT))
import 接口总线服务 as bus
from 记忆账 import 记忆账

RESULTS = []
REPORT = HERE / "页表抵达_实测证据.json"


def record(name, ok, evidence):
    row = {"项": name, "过": bool(ok), "证据": evidence}
    RESULTS.append(row)
    print(("[过] " if ok else "[不过] ") + name + " · " +
          json.dumps(evidence, ensure_ascii=False, default=str)[:1800], flush=True)
    if not ok:
        raise AssertionError(name + "：" + str(evidence)[:2000])


def trace_view(t):
    keys = ("状态", "任务", "页数", "读页", "命中", "回退", "前台字数", "全扫",
            "深页", "浅页", "新页", "深命中", "浅命中", "新命中", "候选数", "来源")
    return {k: t.get(k) for k in keys}


def freeze_worker():
    ws = bus._压缩器()
    ws._停止.set()
    ws.唤醒()
    if ws._线程:
        ws._线程.join(timeout=3)
    bus.启动慢压缩 = lambda: None
    return ws


def main():
    q = "页表验收太阳是什么？"
    deep = ["页表太阳确定%d。" % i + "深" * 1300 for i in range(5)]
    shallow = ["页表太阳模糊。" + "浅" * 1300]
    candidates = deep + shallow
    bus.训练文本([q], 源="EV页表种子", 维={"任务": 1.0}, 差分得到=2, 等待压入=True)
    for text in deep:
        bus.训练文本([text], 源="EV页表种子", 维={"确定": 1.0}, 差分得到=2, 等待压入=True)
    for text in shallow:
        bus.训练文本([text], 源="EV页表种子", 维={"确定": 0.2}, 差分得到=2, 等待压入=True)
    freeze_worker()
    out, code = bus.chat_query(q, 根差分得到=2)
    live = out.get("页表抵达") or {}
    record("G1 真实chat_query已接页表且未借页表放行全扫",
           code == 200 and live.get("状态") == "READY" and live.get("任务") == q
           and int(live.get("页数") or 0) > 0 and int(live.get("读页") or 0) >= 1
           and live.get("全扫") is False and live.get("未全扫") is True
           and any(x.get("做") == "页表抵达" for x in out.get("动作") or []),
           {"答源": out.get("答源"), "页表": trace_view(live),
            "动作": [x for x in out.get("动作") or [] if x.get("做") == "页表抵达"]})

    account = bus._记账()
    account.任务页表 = {}
    first = bus._页表抵达(account, q, list(reversed(candidates)))
    trace = first["痕"]
    prefix = [text for page in first["页"][:trace["读页"]] for text in page["文"]]
    record("G2 读页是页序前缀、首页命中即停且候选一个不少",
           trace["读页文"] == prefix and trace["读页"] == 1
           and len(first["候选序"]) == len(candidates)
           and set(first["候选序"]) == set(candidates)
           and trace["候选数"] == len(candidates)
           and trace["读页"] < trace["页数"] and trace["全扫"] is False,
           {"页表": trace_view(trace), "候选返回": len(first["候选序"]),
            "页层": first["页层"], "读页序": trace["读页序"]})

    table1 = account.排页表(q, candidates)
    table1_again = account.排页表(q, candidates)
    table2 = account.排页表("完全不同的另一任务", candidates)
    record("G3 同任务同分打散可复现而跨任务页序不同",
           table1["页"] == table1_again["页"] and table1["页"] != table2["页"]
           and table1["行数"] == table2["行数"] == len(candidates),
           {"同任务一致": table1["页"] == table1_again["页"],
            "跨任务不同": table1["页"] != table2["页"],
            "首序长度": len(table1["页"]), "次序指纹": [hash(x) % 100003 for x in table1["页"]]})
    account.排页表(q, candidates)

    before = list(account.任务页表["页"])
    new_text = "页表睡后新行。" + "新" * 1300
    account.入流(new_text, 源="EV页表新行", 维={"确定": 1.0}, 差分得到=2)
    revived = 记忆账(str(DATA))
    inherited = list((revived.任务页表 or {}).get("页") or [])
    after = bus._页表抵达(revived, q, candidates + [new_text])
    record("G4 另一账实例继承旧页序且睡后新行只接页尾",
           bool(inherited) and inherited == before
           and after["页层"].get(new_text) == "新"
           and after["候选序"][-1] == new_text
           and after["痕"]["新页"] >= 1
           and after["痕"]["来源"] == "醒后／同任务继承页表",
           {"继承一致": inherited == before, "旧页数": len(before),
            "新行层": after["页层"].get(new_text), "页表": trace_view(after["痕"])})

    t = after["痕"]
    record("G5 深浅新页数与命中数分别对总账",
           t["深页"] + t["浅页"] + t["新页"] == t["页数"]
           and t["深命中"] + t["浅命中"] + t["新命中"] == t["命中"]
           and len(t["页内"]) == t["命中"],
           trace_view(t))

    read_layers = [x["层"] for x in after["页"][:t["读页"]]]
    record("G6 深层命中即停且不继续翻浅层或新行",
           bool(read_layers) and set(read_layers) == {"深"}
           and t["深命中"] > 0 and t["浅命中"] == 0 and t["新命中"] == 0
           and all(x["页层"] == "深" for x in t["页内"]),
           {"读页层": read_layers, "页内": [{k: v for k, v in x.items() if k != "文"}
                                          for x in t["页内"]], "计数": trace_view(t)})

    base = {"分": 1, "并列权": {"工作权": {"词面": 1, "外部": 1, "激发": 1, "结果": 1}},
            "当前浮点权": 1, "向量": 1, "维比": {"测试维": 1}}
    kd = bus._排名键(dict(base, 页层="深"))
    ks = bus._排名键(dict(base, 页层="浅"))
    kn = bus._排名键(dict(base, 页层="新"))
    weak_deep = bus._排名键(dict(base, 当前浮点权=0, 页层="深"))
    strong_shallow = bus._排名键(dict(base, 当前浮点权=2, 页层="浅"))
    revived.任务页表 = {"任务": q, "页": []}
    fallback = bus._页表抵达(revived, q, candidates)
    record("G7 命中带页层、层序只居同分末位且坏表回退自报",
           after["页层"].get(deep[0]) == "深"
           and after["页层"].get(shallow[0]) == "浅"
           and after["页层"].get(new_text) == "新"
           and kd[:-1] == ks[:-1] == kn[:-1]
           and (kd[-1], ks[-1], kn[-1]) == (0, 1, 2)
           and strong_shallow < weak_deep
           and fallback["痕"]["回退"] is True and fallback["痕"]["全扫"] is False
           and len(fallback["候选序"]) == len(candidates),
           {"层键": [kd[-1], ks[-1], kn[-1]], "浅层高当前权优先": strong_shallow < weak_deep,
            "回退": trace_view(fallback["痕"])})

    passed = sum(1 for x in RESULTS if x["过"])
    report = {"状态": "PASS" if passed == len(RESULTS) else "FAIL",
              "过": passed, "总": len(RESULTS), "项": RESULTS,
              "边界": "外部7/7未计入；页表只是可丢顺序视图；未做址箱中心化或思考倒排进睡件"}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("状态", "过", "总")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
