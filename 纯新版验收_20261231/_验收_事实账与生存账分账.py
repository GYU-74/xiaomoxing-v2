# -*- coding: utf-8 -*-
"""判据 EA9：事实账／生存账分账，当前纯局部主树独立隔离验收。"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = Path(tempfile.mkdtemp(prefix="EA9三本账_"))
os.environ["XIAOMOXING_DATA"] = str(DATA)
os.environ["EVA_SLOW_INTERVAL"] = "0"
import sys
sys.path.insert(0, str(ROOT))
import 接口总线服务 as bus
from 记忆账 import 自动题

RESULTS = []
REPORT = HERE / "事实账与生存账分账_实测证据.json"


def record(name, ok, evidence):
    row = {"项": name, "过": bool(ok), "证据": evidence}
    RESULTS.append(row)
    print(("[过] " if ok else "[不过] ") + name + " · " +
          json.dumps(evidence, ensure_ascii=False, default=str)[:1800], flush=True)
    if not ok:
        raise AssertionError(name + "：" + str(evidence)[:2000])


def close(a, b):
    return math.isclose(float(a), float(b), rel_tol=0.0, abs_tol=1e-9)


def reward(evidence, old=-0.5, new=0.0):
    pending = []
    r, why = bus._多巴胺奖励(None, "EA9同题", old, new, evidence, 待写=pending)
    q = next((x.get("维", {}).get("Q") for x in reversed(pending)
              if isinstance(x.get("维"), dict) and "Q" in x.get("维", {})), None)
    return r, q, pending, why


def freeze_worker():
    ws = bus._压缩器()
    ws._停止.set()
    ws.唤醒()
    if ws._线程:
        ws._线程.join(timeout=3)
    bus.启动慢压缩 = lambda: None
    return ws


def drain(ws, ids):
    for _ in range(40):
        state = {x["id"]: x for x in ws.读(ids)}
        if all(x.get("状态") in ("已压入", "失败") for x in state.values()):
            return list(state.values())
        if ws.压入一条() is None:
            break
    raise TimeoutError("EA9慢压队列未完成：" + json.dumps(ws.读(ids), ensure_ascii=False)[:2000])


def main():
    factual = bus._多巴胺证据分账(
        临时材料=[{"content": "独立材料"}], 前轮={"答": "旧答"}, 旧似=-0.5, 新似=0.0)
    adoption = bus._多巴胺证据分账(前轮={"答": "旧答"}, 旧似=-0.5, 新似=0.0)
    record("F0 事实材料与生存采用并列且判卷空槽不暗接",
           factual["事实账"]["有证"] is True
           and factual["生存账"]["采用"] is True
           and adoption["事实账"]["有证"] is False
           and adoption["生存账"]["采用"] is True
           and adoption["正当账"]["状态"] == "UNKNOWN"
           and all(adoption["判卷权"][k] == "UNKNOWN" for k in ("gE", "gR", "σ", "阈值"))
           and adoption["新增法院"] is False,
           {"事实材料": factual, "只有采用": adoption})

    r_fact, q_fact, pending_fact, _ = reward(True)
    record("F1 有事实材料时保留既有误差奖励",
           close(r_fact, 0.5) and close(q_fact, 1)
           and any("r=+0.5000" in x.get("文", "") for x in pending_fact),
           {"r": r_fact, "Q": q_fact, "事件": pending_fact})

    r_adopt, q_adopt, pending_adopt, why_adopt = reward(False)
    record("F2 只有外部采用时Q为0且没有事实判真",
           close(r_adopt, 0.0) and close(q_adopt, 0)
           and adoption["事实账"]["truth"] == "UNKNOWN"
           and adoption["生存账"]["采用"] is True
           and all(x.get("场域", {}).get("truth") in (None, "UNKNOWN") for x in pending_adopt),
           {"r": r_adopt, "Q": q_adopt, "说明": why_adopt, "事件": pending_adopt})

    record("F3 同一ΔE下两路差异全部来自事实Q而非采用",
           close(float(r_fact) - float(r_adopt), 0.5)
           and close(q_fact - q_adopt, 1),
           {"ΔE": 0.5, "事实路r": r_fact, "采用路r": r_adopt, "差": r_fact - r_adopt})

    r_zero, q_zero, pending_zero, why_zero = reward(False, old=0.0, new=0.0)
    record("F4 无证据且ΔE为0仍不刷奖励事件",
           close(r_zero, 0.0) and q_zero is None and pending_zero == []
           and "不落奖励事件" in why_zero,
           {"r": r_zero, "Q": q_zero, "事件": pending_zero, "说明": why_zero})

    q = "EA9采用不能代替事实。"
    a = "EA9已有回答仍只是待证回答。"
    bus.训练文本([a], 源="EA9种子", 题=自动题(q) + "|答", 差分得到=2, 等待压入=True)
    bus.训练文本(["EA9旧相似锚。"], 源="EA9种子", 题="奖励:" + q,
                 维={"相似": -0.5}, 差分得到=1, 等待压入=True)
    # 固定的是测试编码夹具，不进入产品链；让问维非空、既有答维缺项，从而新相似为0。
    original_decode = bus._先分解
    bus._先分解 = lambda _text: ({"EA9测试维": 1.0}, "EA9独立测试夹具")
    ws = freeze_worker()
    window = "EA9采用隔离窗"
    bus._待反馈[bus._线号(window, q)] = {"答": "旧答仍在", "问": q, "r": None}
    out, code = bus.chat_query(q, 窗口=window, 根差分得到=2)
    bus._先分解 = original_decode
    ids = list(out.get("慢路", {}).get("工作区事件") or [])
    queued = ws.读(ids)
    adopted = [x for x in queued if str(x.get("文") or (x.get("载荷") or {}).get("文") or "").startswith("采用：")]
    roots = [x for x in queued if (x.get("载荷") or {}).get("根") is True]
    accounts = out.get("三本账") or {}
    record("F5 真实对话只采用时r为0且采用与根事件同链待慢压",
           code == 200 and out.get("奖励", {}).get("r") == 0
           and accounts.get("Q") == 0
           and accounts.get("事实账", {}).get("有证") is False
           and accounts.get("生存账", {}).get("采用") is True
           and len(adopted) == 1 and len(roots) == 1
           and adopted[0]["载荷"].get("链") == roots[0]["载荷"].get("链")
           and adopted[0]["载荷"].get("关系") == "生存采用"
           and adopted[0]["载荷"].get("场域", {}).get("truth") == "UNKNOWN",
           {"答": out.get("答"), "奖励": out.get("奖励"), "采用载荷": adopted,
            "根链": [x["载荷"].get("链") for x in roots]})

    done = drain(ws, ids)
    log_path = DATA / "场域编程" / "记忆账.jsonl"
    rows = [json.loads(x) for x in log_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    adopted_rows = [x for x in rows if str(x.get("文") or "").startswith("采用：")
                    and x.get("关系") == "生存采用"]
    chain = adopted[0]["载荷"].get("链")
    record("F6 采用慢压进唯一记忆账且不改事实、不增法院或第二份账",
           all(x.get("状态") == "已压入" for x in done)
           and len(adopted_rows) == 1
           and adopted_rows[0].get("源") == "环境"
           and adopted_rows[0].get("链") == chain
           and adopted_rows[0].get("场域", {}).get("truth") == "UNKNOWN"
           and not any(x.get("类") == "权变" and x.get("事件实例") == adopted_rows[0].get("事件实例")
                       for x in rows)
           and not list((DATA / "场域编程").glob("*生存*账*"))
           and not list((DATA / "场域编程").glob("*事实*账*")),
           {"慢压": [{"状态": x.get("状态"), "错误": x.get("错误")} for x in done],
            "采用账行": adopted_rows, "唯一日志": str(log_path.relative_to(DATA))})

    passed = sum(1 for x in RESULTS if x["过"])
    report = {"状态": "PASS" if passed == len(RESULTS) else "FAIL",
              "过": passed, "总": len(RESULTS), "项": RESULTS,
              "边界": "外部7/7未计入；σ/阈值/gE/gR/正当账仍UNKNOWN；未新增生存庭"}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("状态", "过", "总")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
