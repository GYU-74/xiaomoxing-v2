# -*- coding: utf-8 -*-
"""判据 AQ：检索主路径切框架层。

运行：python3 _验收_场域检索切框架层.py
"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook as E
import 场域编程 as F

PASS, FAIL = [], []
断言 = [r'regex:"rows"\s*:\s*3', r'regex:"cols"\s*:\s*2']
需求 = "统计表格行列并输出 JSON"


def check(tid, name, cond, detail=""):
    (PASS if cond else FAIL).append((tid, name, bool(cond), detail))
    print("[%s] %s %s  %s" % ("通过" if cond else "未过", tid, name, detail))


def 会话(tag):
    d = tempfile.mkdtemp(prefix="aq_" + tag + "_")
    with open(os.path.join(d, "t.csv"), "w", encoding="utf-8") as f:
        f.write("3,7\n5,2\n9,4\n")
    return d, F.场域编程会话(d)


def 探针():
    """包住 E.frag，记录每次调用的 含码 参数。"""
    记 = []
    原 = E.frag

    def 包(*a, **kw):
        含码 = kw.get("含码", a[0] if a else True)
        记.append(bool(含码))
        return 原(*a, **kw)

    E.frag = 包
    return 记, 原


def main():
    d, s = 会话("main")
    记, 原 = 探针()
    try:
        r1 = s.执行(需求, 断言, 输入="t.csv")
    finally:
        E.frag = 原
    check("AQ1", "检索主路径读框架层（首次 pool 调用 含码=False）；compose/结晶仍带码",
          记 and 记[0] is False and any(记[1:]),
          {"调用序列": 记, "说明": "第 1 次=执行 pool；其余=compose 内部/结晶"})

    # AQ2：结果与独立全量 _chain 一致
    链全, _ = E._chain(E.frag(), 需求, "str", "str", 4)
    check("AQ2", "结果不变：执行链名与全量 pool 组出的链一致，且已验证",
          r1["状态"] == "已验证" and
          [f.get("name") for f in r1.get("片段") or []] == [f["name"] for f in (链全 or [])],
          {"执行链": [f.get("name") for f in r1.get("片段") or []],
           "全量链": [f["name"] for f in (链全 or [])], "状态": r1["状态"]})

    # AQ3：状态计数与全量一致
    全 = E.frag()
    状 = s.状态()
    check("AQ3", "状态() 计数与全量 frag() 算出的一致",
          (状["片段数"], 状["候选片段"], 状["自检通过"]) ==
          (len(全), sum(1 for f in 全 if int(f.get("probed", 0)) == 0),
           sum(1 for f in 全 if int(f.get("probed", 0)) == 1)),
          {"状态": (状["片段数"], 状["候选片段"], 状["自检通过"]),
           "全量": (len(全), sum(1 for f in 全 if int(f.get("probed", 0)) == 0),
                    sum(1 for f in 全 if int(f.get("probed", 0)) == 1))})

    # AQ4：结晶路径必须仍拿得到 code
    d2, s2 = 会话("cry")
    for _ in range(3):
        r = s2.执行(需求, 断言, 输入="t.csv")
    晶 = r.get("结晶") or {}
    check("AQ4", "成功 3 次触发结晶且成功（_结晶 的带码读取未被误切）",
          晶.get("结果") in ("已结晶",) or any(
              v.get("结果") == "已结晶" for v in (s2.state.get("结晶") or {}).values()),
          {"结晶": 晶, "账": {k: v.get("结果") for k, v in (s2.state.get("结晶") or {}).items()}})

    print("\n合计 通过 %d / 未过 %d" % (len(PASS), len(FAIL)))
    for row in FAIL:
        print("未过：", row)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
