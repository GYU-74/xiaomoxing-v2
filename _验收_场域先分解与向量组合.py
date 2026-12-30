#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DB/DC：先分解后判断 + 高维向量组合（输出仍是向量）。"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TD = tempfile.mkdtemp(prefix="db_")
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
    m = _载("bus_db", os.path.join(BASE, "接口总线服务.py"))
    try:
        # DB1 先出维
        r, code = m.chat_query("红色的衣服在夕阳下变暗了")
        分解 = r.get("分解维") or {}
        前 = {str(k).split(".")[0] for k in 分解}
        判(code == 200 and bool(分解) and ("字" in 前 or "码" in 前 or "色" in 前
                                          or "声" in 前 or "构" in 前),
           "DB1 入口先出维（场外五维在，权重库开时另带文.*）",
           {"分解源": r.get("分解源"), "维数": len(分解), "前缀": sorted(前)[:6]})

        # DB2 分解结果真的带进入流（日志该问那行的 维 与响应一致）
        日志 = m._记账().日志
        行们 = [json.loads(x) for x in open(日志, encoding="utf-8") if x.strip()]
        问行 = [x for x in 行们 if x.get("文") == "红色的衣服在夕阳下变暗了"]
        判(any((x.get("维") or {}) == 分解 for x in 问行),
           "DB2 分解维原样入流（先分解、再入账）",
           {"行数": len(问行),
            "带维行数": sum(1 for x in 问行 if (x.get("维") or {}))})

        # DB3 顺序：_先分解 在 天花板检索 之前
        src = open(os.path.join(BASE, "接口总线服务.py"), encoding="utf-8").read()
        段 = src.split("def chat_query", 1)[1].split("def ", 1)[0]
        判(段.find("_先分解(text)") != -1 and 段.find("_先分解(text)") < 段.find("天花板检索"),
           "DB3 代码顺序：先分解 → 再检索",
           {"先分解": 段.find("_先分解(text)"), "检索": 段.find("天花板检索")})

        # DC1 维不塌
        问 = {"字": 0.5, "色": 0.9}
        组, 权 = m.组合维(问, [{"字": 0.4, "色": 0.2, "构": 0.8},
                              {"字": 0.7, "声": 0.3}])
        键 = set(组)
        判(isinstance(组, dict) and 键 == {"字", "色", "构", "声"} and len(键) > 1,
           "DC1 组合输出是向量，键=候选维并集，不塌标量",
           {"键": sorted(键), "组": 组})

        # DC2 权重归一
        判(abs(sum(x["权重"] for x in 权) - 1.0) < 1e-6,
           "DC2 softmax 权重和为 1", {"权和": round(sum(x["权重"] for x in 权), 6)})

        # DC3 单候选恒等
        单, 单权 = m.组合维(问, [{"字": 0.4, "色": 0.2}])
        判(abs(单.get("字", 0) - 0.4) < 1e-6 and abs(单.get("色", 0) - 0.2) < 1e-6
           and abs(单权[0]["权重"] - 1.0) < 1e-9,
           "DC3 只有一个候选时组合等于该候选（α=1）", {"单": 单})

        # DC4 空候选
        判(m.组合维(问, []) == ({}, []), "DC4 无候选返回空维空权重，不报错")

        # DC5 组合进响应、且不改主序
        判("组合" in r and (r.get("组合") or {}).get("维") is not None
           and "候选权" in (r.get("组合") or {}),
           "DC5 组合随对话响应出证",
           {"组合维数": len((r.get("组合") or {}).get("维") or {}),
            "候选权": len((r.get("组合") or {}).get("候选权") or [])})
        分列 = [int(x.get("分") or 0) for x in r.get("知识命中") or []]
        判(分列 == sorted(分列, reverse=True), "DC5b 主序仍是分子链原分（CE4 不改）",
           {"分": 分列})

        # DB4 降级：膜/权重库不可用时仍能答
        原 = m._先分解
        try:
            m._先分解 = lambda t: ({}, "模拟未出维")
            r2, code2 = m.chat_query("编程是什么")
            判(code2 == 200 and bool(r2.get("答")) and r2.get("分解维") == {},
               "DB4 分解失败时仍能入流并答（回落旧维表）",
               {"code": code2, "答": str(r2.get("答"))[:20]})
        finally:
            m._先分解 = 原
    finally:
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
