# -*- coding: utf-8 -*-
"""演示二版（我的尺，演示值，TA 一句话就改）：「烦」挂在扣上（扣每回多 −1、一路不回头），不挂在得数上。
  自轻 = max(0, 1 − |扣| × 0.1)；伙轻 = max(0, 1 − |扣| × 0.05)；出箱线：自轻 < 0.3（即扣到 −7）
账还是 Kimi 的 记忆账（591a1ac6），得数它算；轻的规则在我这个外挂层。"""
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from 记忆账 import 记忆账
root = tempfile.mkdtemp(prefix="eva_演示少端二_")
try:
    a = 记忆账(root)
    a.入流("去公园散步", 源="真人", 权=1.0, 差分得到=3.0)
    a.入流("吃面条", 源="真人", 权=1.0, 差分得到=2.0)
    a.入流("吃馒头", 源="真人", 权=1.0, 差分得到=2.0)
    表 = []
    for 回 in range(1, 11):
        a.入流("吃大米饭", 源="真人", 权=1.0, 维={"回": 回}, 差分得到=6.0, 差分得到来源="演示:TA 吃饭数 6")
        末 = a.事件差分读数("吃大米饭", 源="真人")["明细"][-1]
        扣 = float(末["扣"])
        自轻 = max(0.0, 1 - abs(扣) * 0.1); 伙轻 = max(0.0, 1 - abs(扣) * 0.05)
        出箱 = 自轻 < 0.3
        份 = {"米饭": 0.0 if 出箱 else 6.0 * 自轻, "面条": 2.0 * 伙轻, "馒头": 2.0 * 伙轻, "公园": 3.0}
        总 = sum(份.values())
        表.append({"回": 回, "扣": 扣, "得数": 末["暂时得数"], "米饭轻到": round(自轻, 2), "一伙轻到": round(伙轻, 2), "出箱": "是" if 出箱 else "否",
                   **{k + "占比": round(v / 总, 2) for k, v in 份.items()}})
    print("回   扣  得数  米饭轻到  一伙轻到  出箱   米饭   面条   馒头   公园")
    for x in 表:
        print("%-2d %4s %5s %8s %8s %4s %6.2f %6.2f %6.2f %6.2f" % (x["回"], int(x["扣"]), int(x["得数"]), x["米饭轻到"], x["一伙轻到"], x["出箱"], x["米饭占比"], x["面条占比"], x["馒头占比"], x["公园占比"]))
    with open(os.path.join(HERE, "演示_烦了就少端_挂扣上_纯新版复跑证据_2026-12-31.json"), "w", encoding="utf-8") as f:
        json.dump({"尺": "罗吉克的读法二版（烦跟扣走），演示值：每回轻 0.1、一伙减半、出箱线自轻<0.3；得数由 Kimi 的 记忆账（591a1ac6）算", "逐回": 表}, f, ensure_ascii=False, indent=2)
finally:
    shutil.rmtree(root, ignore_errors=True)
