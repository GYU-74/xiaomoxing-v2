#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DF：记忆接管——账里已有同题答案就直接用，不再每次从静态库检索。"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TD = tempfile.mkdtemp(prefix="df_")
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


def _行数(日志):
    if not os.path.isfile(日志):
        return 0
    return sum(1 for x in open(日志, encoding="utf-8") if x.strip())


def main():
    os.environ["XIAOMOXING_DATA"] = TD
    m = _载("bus_df", os.path.join(BASE, "接口总线服务.py"))
    问 = "红色的衣服在夕阳下变暗了"
    计数 = {"检索": 0}
    try:
        账 = m._记账()
        日志 = 账.日志
        mr = m._load_mr()
        原检索 = mr.天花板检索

        def _数着(*a, **k):
            计数["检索"] += 1
            return 原检索(*a, **k)

        mr.天花板检索 = _数着

        # DF1 第一次靠检索，并且答带维入账
        n0 = _行数(日志)
        r1, c1 = m.chat_query(问, 允许全扫=True)
        n1 = _行数(日志)
        行们 = [json.loads(x) for x in open(日志, encoding="utf-8") if x.strip()]
        答行 = [x for x in 行们 if x.get("文") == r1.get("答") and x.get("源") == "助手"]
        判(c1 == 200 and r1.get("答源") == "检索" and 计数["检索"] > 0
           and bool(答行) and bool(答行[-1].get("维")) and n1 > n0,
           "DF1 第一次：走检索，答带维入账",
           {"答源": r1.get("答源"), "检索次数": 计数["检索"],
            "新增行": n1 - n0, "答维数": len((答行[-1].get("维") or {}) if 答行 else {})})

        # DF2 第二次同一问：直接想起，不再检索；判据 DV 后来要求「第二遍起不许原样重复」，
        # 所以这一轮答源可以是「记忆」也可以是「审核」——但必须仍带着账里现行的同题答、且 0 次检索。
        计数["检索"] = 0
        n2 = _行数(日志)
        r2, c2 = m.chat_query(问, 允许全扫=True)
        n3 = _行数(日志)
        答1 = str(r1.get("答") or "")
        答2 = str(r2.get("答") or "")
        判(c2 == 200 and r2.get("答源") in ("记忆", "审核") and 计数["检索"] == 0
           and (答2 == 答1 or (答1[:20] and 答1[:20] in 答2)),
           "DF2 第二次：记忆接管（0 次检索，答仍出自账，不复原样重复）",
           {"答源": r2.get("答源"), "检索次数": 计数["检索"], "新增行": n3 - n2,
            "答相同": 答2 == 答1})

        # DF3 记忆不是死的：更强的同题证据进来后，旧答被覆盖，下次自动换新
        题答 = 答行[-1]["题"]
        旧维 = dict(答行[-1].get("维") or {})
        新维 = dict(旧维)
        首键 = sorted(新维)[0]
        新维[首键] = float(新维[首键]) + 0.05          # 逐维占优：仅一维更高
        账.入流("更强的答：这是新证据", 源="实时", 权=1.0, 维=新维, 题=题答)
        # 判据 CZ 的覆盖是逐条断言的：同一句可能另有一条不同题的活断言，
        # 所以这里看「被覆盖了几条」，不拿「读W 最后一条的态」当整句的态。
        旧覆 = int(账.读W(r1.get("答")).get("被覆盖") or 0)
        计数["检索"] = 0
        r3, c3 = m.chat_query(问, 允许全扫=True)
        判(旧覆 >= 1 and r3.get("答源") in ("记忆", "审核") and 计数["检索"] == 0
           and "更强的答：这是新证据" in str(r3.get("答") or ""),
           "DF3 同题更强证据 → 旧答覆盖，下次换成新的（记忆会更新）",
           {"被覆盖": 旧覆, "答": str(r3.get("答"))[:30], "答源": r3.get("答源")})

        # DF4 没有同题记忆时不假装：新问仍走检索
        计数["检索"] = 0
        r4, _c = m.chat_query("一个从来没问过的问题在雪山上", 允许全扫=True)
        判(r4.get("答源") in ("检索", "空") and r4.get("记忆接管") is False
           and 计数["检索"] == 1,
           "DF4 无记忆不假装：新问照旧检索一次",
           {"答源": r4.get("答源"), "检索次数": 计数["检索"]})

        # DF5 零新常数：接管只看"有没有同题活断言"，不比权值阈值
        src = open(os.path.join(BASE, "接口总线服务.py"), encoding="utf-8").read()
        段 = src.split("def chat_query", 1)[1].split("\ndef ", 1)[0]
        判("按题取活" in 段 and "记答[0]" in 段,
           "DF5 接管只看有没有同题活断言，不比阈值",
           {"有按题取活": "按题取活" in 段})
    finally:
        try:
            m._load_mr().天花板检索 = 原检索
        except Exception:
            pass
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
