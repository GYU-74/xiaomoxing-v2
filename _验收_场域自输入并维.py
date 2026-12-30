# -*- coding: utf-8 -*-
"""判据 CG7：自输入事件（混文）也要高维分解——混文的维＝两端维并集（每维取最大）。

反例：混文不带维，于是自输入事件进不了多维比权，"三维的 1 > 二维的 1"算不出来。
实测口径：造同题正反两极（有共同字块），推进睡窗逼出混自，读混文断言的维。
"""
import sys, os, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 引擎门面

通过, 明细 = 0, []
def 判(ok, 名, 实测=None):
    global 通过
    if ok:
        通过 += 1
    else:
        明细.append({"断言": 名, "实测": 实测})
    print(("  [通过] " if ok else "  [未过] ") + 名 + ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False)))

会 = 引擎门面.一式会话(有锚=True, 课程=False)
正维 = {"字": 0.8, "声": 0.2}
负维 = {"字": 0.6, "色": 0.4}
会.外部拍([
    {"文": "水往低处流", "题": "T-自输入", "极": 1, "源": "真", "权": 2.0, "维": dict(正维)},
    {"文": "水往高处爬", "题": "T-自输入", "极": -1, "源": "真", "权": 2.0, "维": dict(负维)},
])

def 取(文):
    for a in 会.eng.缓:
        if getattr(a, "文", None) == 文:
            return a
    return None

正, 负 = 取("水往低处流"), 取("水往高处爬")
判(正 is not None and getattr(正, "维", None) == 正维, "S1 外部正极事件带维落到断言", getattr(正, "维", None))
判(负 is not None and getattr(负, "维", None) == 负维, "S2 外部负极事件带维落到断言", getattr(负, "维", None))

# 逼出睡窗：混自律的筛是 机.睡==1，空批也跑全部律条
会.eng.机.睡 = 1
会.外部拍([])

混 = None
for a in 会.eng.缓:
    if getattr(a, "合自", ""):
        混 = a
        break
判(混 is not None, "S3 睡窗里逼出了混文（自输入事件）", {"缓条数": len(会.eng.缓)})
if 混 is not None:
    维 = dict(getattr(混, "维", None) or {})
    并 = dict(正维)
    for k, v in 负维.items():
        并[k] = max(float(并.get(k, 0) or 0), float(v or 0))
    判(all(abs(float(维.get(k, -9))) - float(v) < 1e-9 for k, v in 并.items()),
       "S4 混文的并集维＝两端每维取最大（CI 之后另有 情/冲）", {"混文维": 维, "并集期望": 并})
    判(len([1 for k, v in 维.items() if k not in ("情", "冲") and float(v or 0) > 0]) == 3,
       "S5 并集维数=3（比任一端 2 都高维）", {"维表": 维})
    判("情" in 维 and "冲" in 维, "S5b 另有新造的 情/冲 两维（判据 CI）", {"情": 维.get("情"), "冲": 维.get("冲")})
    判(getattr(混, "源", "") == "虚", "S6 自输入事件是虚源（参与但不冒充真）", {"源": getattr(混, "源", "")})
    判(getattr(混, "权", 9) < min(float(正.权), float(负.权)), "S7 混文权低于两端（假的就低权）",
       {"混权": round(float(混.权), 4), "两端": [round(float(正.权), 4), round(float(负.权), 4)]})

print("\n合计 通过 %d / 未过 %d" % (通过, len(明细)))
if 明细:
    print(json.dumps(明细, ensure_ascii=False, indent=2))
sys.exit(0 if not 明细 else 1)
