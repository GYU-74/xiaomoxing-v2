#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 EC：凝练——触发式，不是定时器。

用户口径：「等超过一段时间凝练出事件寄回记忆库」——但不能靠「超过 N 秒/N 轮」这种阈值：
零新常数。所以触发只用账里现成的事实：
  ① 本轮挣到非零 r（有意外，值得记一笔）；
  ② 本轮没有新输入（复问轮：同一句又问一遍）。
触发后把这一轮的问/答凝成一条 `题=凝练:<拍>` 的事件，走同一个入流口寄回账（不是另建表）。
记忆接管轮不凝练：那一轮连一行都不新增（判据 DF2）。

隔离：XIAOMOXING_DATA 指向临时目录。
"""
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    ok = bool(ok)
    通过 += ok
    未过 += (not ok)
    print(("[通过] " if ok else "[未过] ") + 名 + " " + str(实测))


def _凝练们(账):
    return [a for a in 账.宿主.缓
            if str(getattr(a, "源", "")) == "凝练"
            and str(getattr(a, "题", "")).startswith("凝练:")]


def main():
    TD = tempfile.mkdtemp(prefix="ec_")
    os.environ["XIAOMOXING_DATA"] = TD
    try:
        import 接口总线服务 as B
        账 = B._记账()
        问 = "蓝衣服和阳光"
        维, _ = B._先分解(问)
        账.入流(问, 源="真人", 维=维)
        账.入流("蓝衣服和阳光，我记得。", 源="真人", 维=维)

        首轮 = B.chat_query("一个从没问过的句子在雪山上")[0]
        首轮凝 = len(_凝练们(账))
        判(首轮凝 == 0 and not (首轮.get("凝练")),
           "EC1 无意外、无复问的一轮不凝练（不按时间/轮数乱记）",
           {"凝练事件": 首轮凝, "返回": 首轮.get("凝练")})

        r1 = B.chat_query(问)[0]
        r2 = B.chat_query(问)[0]
        凝 = _凝练们(账)
        条 = r2.get("凝练") or {}
        判(bool(凝) and 条 and r2.get("答源") == "审核",
           "EC2 复问轮（无新输入）触发凝练，写进同一份账",
           {"凝练事件": len(凝), "返回": 条.get("题"), "答源": r2.get("答源")})
        判(any(str(问) in str(a.文) for a in 凝) and any("→" in str(a.文) for a in 凝),
           "EC3 凝练的内容是这一轮的问与答（不是空壳）",
           {"样例": (凝[0].文 if 凝 else "")[:50]})
        题们 = [str(getattr(a, "题", "")) for a in 凝]
        判(题们 and all(t.startswith("凝练:") and t[3:].isdigit() for t in 题们)
           and len(set(题们)) == len(题们),
           "EC4 题＝凝练:<拍>：一轮一条、互不重合，重放可还原",
           {"题": 题们[:3], "拍": [a.生 for a in 凝][:3]})

        # 重放：丢掉内存账实例，只留日志 → 凝练事件还在（记忆是根）
        B._账 = None
        账2 = B._记账()
        凝2 = _凝练们(账2)
        判(len(凝2) == len(凝) and all(any(a.文 == b.文 for b in 凝2) for a in 凝),
           "EC5 换进程同理：凝练从日志重放出来，不丢",
           {"前": len(凝), "后": len(凝2)})

        源 = open(os.path.join(BASE, "接口总线服务.py"), encoding="utf-8").read()
        段 = 源[源.index("def _凝练"):源.index("def knowledge_query")]
        用段 = 源[源.index("凝练是触发式"):源.index("首轮") if "首轮" in 源 else len(源)]
        判("触发式" in 段 and "不是定时器" in 段 and "Timer" not in 段
           and "sleep" not in 段,
           "EC6 零定时器：凝练段里没有 Timer/sleep，只有触发条件",
           {"段长": len(段), "调用段长": len(用段)})
    finally:
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d，未过 %d" % (通过, 未过))
    return 1 if 未过 else 0


if __name__ == "__main__":
    sys.exit(main())
