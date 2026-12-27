#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DU：点亮——种子→传→有答案即停；未点亮不硬搜；全扫要显式开且如实标。

用户口径：「每一个事件是一个不等式。他们被点亮是因为有了新的输入。只要组合出了答案就会停止。
绝对没有全量搜索这个选项的。除非我强制要求」
"""
import os, shutil, sys, tempfile
BASE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, BASE)
通过 = 未过 = 0
def 判(ok, 名, 实=""):
    global 通过, 未过
    通过 += ok; 未过 += (not ok)
    print(("[通过] " if ok else "[未过] ") + 名 + " " + str(实))

TD = tempfile.mkdtemp(prefix="du_"); os.environ["XIAOMOXING_DATA"] = TD
try:
    import 接口总线服务 as B
    账 = B._记账()
    维, _ = B._先分解("蓝衣服和阳光")
    账.入流("蓝衣服和阳光。", 源="真人", 维=维)
    账.入流("未央姐姐，蓝衣服和阳光，我都记得。", 源="真人", 维=B._先分解("未央姐姐")[0])
    账.入流("雪山上的风很冷。", 源="真人")
    r = B.chat_query("蓝衣服")[0]
    d = r.get("点亮") or {}
    判(d.get("激活") and d.get("全扫") is False and d.get("层", 9) >= 0,
       "DU1 从输入点亮，不扫全库（full_scan=False）", {"激活": len(d.get("激活") or []), "层": d.get("层"), "停止": d.get("停止")})

    # DU1b 点亮只碰倒排：访问事件数 < 账内事件数，证明没有全表扫
    访 = d.get("访问") or {}
    判(访.get("事件") and 访.get("事件") < 访.get("账内事件", 0),
       "DU1b 只碰含输入的倒排（访问事件数 < 账内事件数）", 访)

    # DU2 有同题答 → 直接记忆接管（不再点亮、不再检索）
    账.入流("红衣服。", 源="助手", 题=账.自动题("红衣服") + "|答", 维=维)
    r2 = B.chat_query("红衣服")[0]
    判(r2.get("答源") == "记忆" and not (r2.get("点亮") or {}).get("激活"),
       "DU2 账里已有同题答 → 记忆接管，点亮集为空", {"答源": r2.get("答源"), "点亮": len((r2.get("点亮") or {}).get("激活") or [])})

    # DU3 灯里没有 + 允许全扫=False → 不硬搜，答空
    r3 = B.chat_query("完全没听过的词xyz", 允许全扫=False)[0]
    判(r3.get("停止") == "无" and not (r3.get("知识命中") or []),
       "DU3 未点亮且不许全扫 → 报未点亮，不硬凑答案", {"答源": r3.get("答源"), "命中": len(r3.get("知识命中") or [])})

    # DU4 同样的问题，总司令当次显式强制 允许全扫=True → 回退库检索，并如实标 full_scan
    r4 = B.chat_query("完全没听过的词xyz", 允许全扫=True)[0]
    d4 = r4.get("点亮") or {}
    判(d4.get("全扫") is True and r4.get("全扫允许") is True,
       "DU4 回退全扫必须显式允许，且返回标 full_scan=True", {"全扫": d4.get("全扫")})

    # DU5 默认调用（不传参）全扫必须是关的——默认值本身不能是回退
    r5 = B.chat_query("另一个没听过的词qqqvvv")[0]
    判(r5.get("全扫允许") is False and (r5.get("点亮") or {}).get("全扫") is not True,
       "DU5 默认不许全扫（只有当次显式强制才开）",
       {"全扫允许": r5.get("全扫允许"), "命中": len(r5.get("知识命中") or []),
        "点亮全扫": (r5.get("点亮") or {}).get("全扫")})
finally:
    shutil.rmtree(TD, ignore_errors=True)
print("\n合计 通过 %d，未过 %d" % (通过, 未过))
sys.exit(1 if 未过 else 0)
