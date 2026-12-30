# -*- coding: utf-8 -*-
"""逐维占优序必须随事件落账；互有胜负不得被覆盖。"""
import json
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from 记忆账 import 记忆账


def 行们(账):
    with open(账.日志, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def main():
    td = tempfile.mkdtemp(prefix="eva_dominance_log_")
    结果 = []
    def 记(名, ok, 实测):
        结果.append({"名": 名, "通过": bool(ok), "实测": 实测})
        print(("[通过] " if ok else "[未过] ") + 名 + " " + json.dumps(实测, ensure_ascii=False))
    try:
        账 = 记忆账(td)
        账.入流("旧判断", 题="同一题", 权=1.0, 维={"甲": 1.0, "乙": 0.0})
        账.入流("互有胜负的新判断", 题="同一题", 权=1.0, 维={"甲": 0.0, "乙": 1.0})
        互行 = 行们(账)[-1]
        比较 = 互行.get("占优比较") or []
        序 = next((x.get("序") for x in 比较 if x.get("文") == "旧判断"), None)
        记("D1 互有胜负的逐维序落账且不覆盖旧判断",
           序 == "互有胜负" and 账.读W("旧判断", 边差分尺=None).get("态") == "活"
           and 账.读W("互有胜负的新判断", 边差分尺=None).get("态") == "活",
           {"序": 序, "占优比较": 比较,
            "旧态": 账.读W("旧判断", 边差分尺=None).get("态")})
        账.入流("逐维占优的新判断", 题="同一题", 权=1.0, 维={"甲": 2.0, "乙": 1.0})
        优行 = 行们(账)[-1]
        优比 = 优行.get("占优比较") or []
        记("D2 完全占优的逐维明细与覆盖关系同时落账",
           len(优比) == 2 and all(x.get("序") == "占优" for x in 优比)
           and all(x.get("逐维") for x in 优比)
           and 账.读W("旧判断", 边差分尺=None).get("态") == "覆盖"
           and 账.读W("互有胜负的新判断", 边差分尺=None).get("态") == "覆盖",
           {"占优比较": 优比, "覆盖": 优行.get("覆盖"),
            "旧态": 账.读W("旧判断", 边差分尺=None).get("态"),
            "互有胜负者态": 账.读W("互有胜负的新判断", 边差分尺=None).get("态")})
        return 结果
    finally:
        shutil.rmtree(td, ignore_errors=True)


if __name__ == "__main__":
    try:
        结果 = main()
    except Exception as e:
        结果 = [{"名": "E0 验收异常终止", "通过": False,
                 "实测": {"错误": "%s: %s" % (type(e).__name__, str(e))}}]
        print("[未过] " + json.dumps(结果[0], ensure_ascii=False))
    证据 = {"汇总": {"通过": sum(1 for x in 结果 if x["通过"]),
                       "未过": sum(1 for x in 结果 if not x["通过"]), "总数": len(结果)},
            "检查": 结果}
    名 = os.environ.get("EVA_DOM_EVIDENCE", "门一占优序落账_实测证据.json")
    with open(os.path.join(BASE, 名), "w", encoding="utf-8") as f:
        json.dump(证据, f, ensure_ascii=False, indent=2)
    print("合计 通过 %d / 未过 %d" % (证据["汇总"]["通过"], 证据["汇总"]["未过"]))
    raise SystemExit(1 if 证据["汇总"]["未过"] else 0)
