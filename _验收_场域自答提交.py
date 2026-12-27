#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DE：对话即训练样本——答必带维、同轮并列、同题新答可覆盖旧答。"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TD = tempfile.mkdtemp(prefix="de_")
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
    m = _载("bus_de", os.path.join(BASE, "接口总线服务.py"))
    问 = "红色的衣服在夕阳下变暗了"
    try:
        账 = m._记账()
        日志 = 账.日志
        r, code = m.chat_query(问, 允许全扫=True)
        答 = str(r.get("答") or "")
        行们 = [json.loads(x) for x in open(日志, encoding="utf-8") if x.strip()]
        问行 = [x for x in 行们 if x.get("文") == 问 and x.get("源") == "助手"]
        答行 = [x for x in 行们 if x.get("文") == 答 and x.get("源") == "助手"]

        # DE1 答必带维
        判(code == 200 and bool(答行) and all((x.get("维") or {}) for x in 答行),
           "DE1 真答入账必带维（不再是无维影子）",
           {"答行数": len(答行),
            "带维行数": sum(1 for x in 答行 if (x.get("维") or {})),
            "维数": len((答行[-1].get("维") or {}) if 答行 else {})})

        # DE2a 同拍：问与答是同一条并列式训练样本（CJ1 不破）
        判(bool(答行) and bool(问行) and 答行[-1]["拍"] == 问行[-1]["拍"],
           "DE2a 问与答同拍（一轮＝一条训练样本）",
           {"问问拍": [x["拍"] for x in 问行], "答拍": [x["拍"] for x in 答行]})

        # DE2b 答侧题 = 问的题 + |答（答不覆盖问，但同一问的多个答可互相覆盖）
        判(bool(答行) and bool(问行) and 答行[-1]["题"] == 问行[-1]["题"] + "|答",
           "DE2b 答侧题 = 问题 + |答",
           {"问题": 问行[-1]["题"] if 问行 else None,
            "答题": 答行[-1]["题"] if 答行 else None})

        # DE3 答只作证据：并列式不参与覆盖，问与答都保持"活"
        r1 = 账.入流并列式("演示问A", [
            {"文": "演示问A", "权": 1.0, "极": 1, "题": "T1", "维": {"字": 0.5}},
            {"文": "旧答A", "权": 1.0, "极": 1, "题": "T1|答", "维": {"字": 0.3}}], 源="助手")
        r2 = 账.入流并列式("演示问A", [
            {"文": "演示问A", "权": 1.0, "极": 1, "题": "T1", "维": {"字": 0.5}},
            {"文": "新答A", "权": 1.0, "极": 1, "题": "T1|答", "维": {"字": 0.9}}], 源="助手")
        态 = {w: 账.读W(w).get("态") for w in ("演示问A", "旧答A", "新答A")}
        判(all(v == "活" for v in 态.values()) and "覆盖" not in (r2 or {}),
           "DE3 答只作证据：问答并列不互相覆盖（守 CJ7/CZ7）", 态)

        # DE3b 答真的进了权态：读W(答).维表 非空，下一轮能维比/进组合
        答W = 账.读W("新答A")
        判(bool(答W.get("维表")), "DE3b 答的维进了 W（写进去＝有权，不只是有字）",
           {"维数": len(答W.get("维表") or {}), "权": 答W.get("权")})

        # DE4 没答时不写答事件（不白烧编码器）
        原 = m.天花板检索 if hasattr(m, "天花板检索") else None
        原检索 = m._load_mr().天花板检索
        try:
            m._load_mr().天花板检索 = lambda *a, **k: {"命中": [], "层": []}
            r3, _c = m.chat_query("QQQZZZ")
            行2 = [json.loads(x) for x in open(日志, encoding="utf-8") if x.strip()]
            空答行 = [x for x in 行2 if x.get("文") == "没学到相关的…"]
            判(r3.get("答") == "没学到相关的…" and not 空答行,
               "DE4 无答不写答事件（没学到就不伪造训练样本）",
               {"答": r3.get("答"), "空答行数": len(空答行)})
        finally:
            m._load_mr().天花板检索 = 原检索

        # DE5 不新增源名（零新常数：仍只有 真人/助手/实时/榜样/外部…）
        src = open(os.path.join(BASE, "接口总线服务.py"), encoding="utf-8").read()
        段 = src.split("def chat_query", 1)[1].split("\ndef ", 1)[0]
        判('源="自答"' not in 段 and '源="助手"' in 段,
           "DE5 不新造源名：自答仍记 源=助手",
           {"有自答源": '源="自答"' in 段})
    finally:
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
