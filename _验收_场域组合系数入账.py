#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DK：组合系数 α 写进账，可回读、可重放（不是算完就扔的临时变量）。"""
import importlib.util
import json
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TD = tempfile.mkdtemp(prefix="dk_")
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


def main():
    os.environ["XIAOMOXING_DATA"] = TD
    m = _载("bus_dk", os.path.join(BASE, "接口总线服务.py"))
    问 = "未央姐姐穿蓝衣服站在阳光下"
    r, _码 = m.chat_query(问, 窗口="窗α", 允许全扫=True)
    键 = "组合α：" + 问
    账 = m._记账()
    W = 账.读W(键)
    维表 = W.get("维表") or {}
    α们 = {k: v for k, v in 维表.items() if str(k).startswith("α.")}
    判(bool(α们), "DK1 α 作为维写进账", {"维数": len(α们), "在册": W.get("在册")})
    和 = sum(float(v) for v in α们.values())
    判(α们 and abs(和 - 1.0) < 1e-3, "DK2 Σα=1（软max 归一，不改口径）",
       {"Σα": round(和, 6)})
    cand = r.get("组合", {}).get("候选权") or []
    判(len(α们) == len(cand), "DK3 α 条数与候选数一致",
       {"α": len(α们), "候选": len(cand)})
    径 = os.path.join(TD, "场域编程", "记忆账.jsonl")
    行 = sum(1 for _ in open(径, encoding="utf-8"))
    账2 = _载("mz_dk", os.path.join(BASE, "记忆账.py")).记忆账(TD)
    W2 = 账2.读W(键)
    α2 = {k: v for k, v in (W2.get("维表") or {}).items() if str(k).startswith("α.")}
    判(len(α2) == len(α们), "DK4 只留日志重放，α 仍在",
       {"日志行": 行, "重放后α": len(α2)})
    src = open(os.path.join(BASE, "接口总线服务.py"), encoding="utf-8").read()
    段 = src[src.index("def 组合维"):src.index("# ======== 窗口态")]
    判("softmax" in 段 and "阈值" not in 段.replace("不是新阈值", ""),
       "DK5 组合仍是 softmax、无新阈值", {"段长": len(段)})
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
