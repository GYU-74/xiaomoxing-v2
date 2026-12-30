#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DY：多巴胺 r 反馈进候选的「结果」工作维（只进工作序，不进存在序）。

用户口径：
- 「他是临时得数」——事件不刻数字，得数每一次现算。
- 「两个库同时分解，相互融合答案」——奖励是记忆库那一路的读数，要落在排序用的地方才起作用。

落法：`_多巴胺奖励` 在 r≠0 时按候选各记一条 `奖励句:<题>|<句签>`（句签＝sha16(句)[:8]），
`记忆账.奖励归属(题)` 只读这些活断言；chat_query 把 r 填进该候选的「结果」工作维。
零新常数：r 就是 Q×ΔE，没有另设阈值；排序仍只用工作序，账权/位序（存在序）一点不动。

隔离：XIAOMOXING_DATA 指向临时目录，账/日志/快照只写临时目录。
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


def main():
    TD = tempfile.mkdtemp(prefix="dy_")
    os.environ["XIAOMOXING_DATA"] = TD
    try:
        import 接口总线服务 as B
        账 = B._记账()
        问 = "蓝衣服和阳光"
        维, _ = B._先分解(问)
        # 先把问自己入一次流：这一轮起就进「复问」路，不会写同题答，
        # 也就不会被记忆接管挡住候选（要看的是候选排序，不是接管）。
        账.入流(问, 源="真人", 维=维)
        句们 = ["蓝衣服和阳光，我记得。", "蓝衣服和阳光，我忘了。", "蓝衣服和阳光，再说一遍。"]
        for s in 句们:
            账.入流(s, 源="真人", 维=维)

        r0 = B.chat_query(问)[0]
        命0 = r0.get("知识命中") or []
        序0 = [str(h.get("句")) for h in 命0]
        判(len(序0) >= 2 and all(float((h.get("并列权") or {}).get("工作权", {}).get("结果", 0)) == 0
                              for h in 命0),
           "DY1 无奖励时「结果」维全 0（不刻数字，读数从账来）",
           {"候选": len(序0), "结果": [float((h.get("并列权") or {}).get("工作权", {}).get("结果", 0))
                                     for h in 命0]})

        if len(序0) < 2:
            print("[跳过] DY2-DY6 需要至少两条候选")
        else:
            后位 = 序0[-1]
            签 = 账.sha16(后位)[:8]
            账.入流("奖励句：r=+0.9000｜" + 后位, 源="多巴胺", 维={"r": 0.9, "Q": 1.0},
                    题="奖励句:%s|%s" % (问, 签))
            归 = 账.奖励归属(问)
            判(归.get(签) == 0.9, "DY2 奖励归属只读现算：r 落在该候选的句签上",
               {"归属": 归, "签": 签})

            r1 = B.chat_query(问)[0]
            命1 = r1.get("知识命中") or []
            序1 = [str(h.get("句")) for h in 命1]
            顶端 = 命1[0] if 命1 else {}
            判(bool(序1) and 序1[0] == 后位 and 序1 != 序0,
               "DY3 r≠0 的候选被顶到工作序最前（顺序变了）",
               {"前": 序0, "后": 序1})
            判(abs(float((顶端.get("并列权") or {}).get("工作权", {}).get("结果", 0)) - 0.9) < 1e-9,
               "DY4 「结果」工作维就是这个 r（不另设系数）",
               {"结果": (顶端.get("并列权") or {}).get("工作权", {}).get("结果")})
            判(str((r1.get("权值") or [{}])[0].get("句") or "") == 后位,
               "DY5 权值（摆出来的工作序）第一条就是被顶上去的那条",
               {"权值首条": (r1.get("权值") or [{}])[0].get("句")})

            # 可重放：丢掉内存账实例，只留日志重放，同样的顺序还得出来
            B._账 = None
            r2 = B.chat_query(问)[0]
            序2 = [str(h.get("句")) for h in (r2.get("知识命中") or [])]
            判(序2 == 序1, "DY6 重放后顺序一致（账是根，不是内存）", {"前": 序1, "后": 序2})

        源 = open(os.path.join(BASE, "接口总线服务.py"), encoding="utf-8").read()
        键段 = 源[源.index("def _排名键"):源.index("def _先分解")]
        奖段 = 源[源.index("def _多巴胺奖励"):源.index("def chat_query")]
        判("奖励句:%s|%s" in 源 and '["结果"] = float' in 源,
           "DY7 r 落点在已有的「结果」工作维（不是新加一列）", {"段长": len(奖段)})
        判('h.get("账")' not in 键段 and 'h.get("位")' not in 键段
           and 'w.get("结果"' in 键段,
           "DY8 排名键只取工作序（不读账权/位序），结果维在里面", {"段长": len(键段)})
    finally:
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d，未过 %d" % (通过, 未过))
    return 1 if 未过 else 0


if __name__ == "__main__":
    sys.exit(main())
