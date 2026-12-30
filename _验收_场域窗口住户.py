#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DG：窗口临时权重固定下来 + 落账成住户（重启重放仍在）。"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TD = tempfile.mkdtemp(prefix="dg_")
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
    m = _载("bus_dg", os.path.join(BASE, "接口总线服务.py"))
    问 = "红色的衣服在夕阳下变暗了"
    计数 = {"检索": 0}
    try:
        mr = m._load_mr()
        原 = mr.天花板检索

        def _数着(*a, **k):
            计数["检索"] += 1
            return 原(*a, **k)

        mr.天花板检索 = _数着

        # DG1 第一轮：全文检索一次，候选句并进窗口态
        r1, _ = m.chat_query(问, None, "窗A", 允许全扫=True, 差分尺=None)
        窗 = m.窗口句("窗A")
        判(r1.get("答源") == "检索" and len(窗) > 0 and 计数["检索"] == 1,
           "DG1 第一轮检索一次，候选句进窗口态",
           {"答源": r1.get("答源"), "窗句数": len(窗), "检索": 计数["检索"]})

        # DG2 第二轮：同一窗口不再全文检索，在窗口态上算（判据 DV：同一句复问进审核，也算不检索）
        计数["检索"] = 0
        r2, _ = m.chat_query(问, None, "窗A", 允许全扫=True, 差分尺=None)
        判(计数["检索"] == 0 and r2.get("答源") in ("记忆", "窗口", "审核"),
           "DG2 第二轮不再全文检索（临时权重固定住了）",
           {"检索": 计数["检索"], "答源": r2.get("答源")})

        # DG3 住户：窗口句子带维入账，账里能查到
        句 = 窗[0]["文"]
        账 = m._记账()
        W = 账.读W(句, 边差分尺=None)
        判(bool(W.get("维表")) and int(W.get("在册") or 0) >= 1,
           "DG3 命中的句子进了账（带维、在册）",
           {"句": 句[:18], "维数": len(W.get("维表") or {}), "在册": W.get("在册")})

        # DG4 重启重放后仍在——这才是住户，不是内存幻影
        快照 = os.path.join(TD, "场域编程", "记忆账快照.json")
        if os.path.isfile(快照):
            os.remove(快照)
        m2 = _载("bus_dg2", os.path.join(BASE, "接口总线服务.py"))
        账2 = m2._记账()
        W2 = 账2.读W(句, 边差分尺=None)
        判(bool(W2.get("维表")), "DG4 只留日志重放后，住户仍在（可重建而非内存）",
           {"维数": len(W2.get("维表") or {}), "重放行数": 账2.重放行数})

        # DG5 另一窗口不受影响（窗口态互不串）：换个账里没有的题，窗B 仍要检索一次
        计数["检索"] = 0
        前A = len(m.窗口句("窗A"))
        r5, _ = m.chat_query("编程是什么", None, "窗B", 允许全扫=True, 差分尺=None)
        判(计数["检索"] == 1 and len(m.窗口句("窗A")) == 前A,
           "DG5 窗口态互不串：新窗口仍要检索一次",
           {"检索": 计数["检索"], "窗B句数": len(m.窗口句("窗B")), "窗A句数": 前A})

        # DG6 零新常数：窗口不设条数上限，也不设相似阈值
        src = open(os.path.join(BASE, "接口总线服务.py"), encoding="utf-8").read()
        段 = src.split("def 窗口并", 1)[1].split("\ndef ", 1)[0]
        判("上限" not in 段 and ">" not in 段.replace("->", ""),
           "DG6 窗口不设上限/阈值（零新常数）", {"段长": len(段)})
    finally:
        try:
            m._load_mr().天花板检索 = 原
        except Exception:
            pass
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
