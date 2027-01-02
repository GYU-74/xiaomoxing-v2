# -*- coding: utf-8 -*-
"""址箱作维度节点：从地址开始分解（判据 FO）。

总司令 2027-01-02：「我让你把址箱作为维度节点，你分解用户输入词条是用稠密向量分解
每次重头开始，而地址作为节点让你从到达指定位置开始分解。你没有输出吗？
只把他作为点亮信号，玩呢？」

本件验：有重叠地址 → 已解段不重分解（从头=False、待解只剩新词）；无重叠 → 老实从头。
"""
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))
spec = importlib.util.spec_from_file_location("mzk_fo", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

账 = M.记忆账(tempfile.mkdtemp(prefix="fo_"))
R = []


def 记(项, ok, 实=None):
    R.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实 is None else " " + json.dumps(实, ensure_ascii=False, default=str)))


记("W1 址箱空时老实从头（不硬套地址）",
  账.址箱起点("写代码 权重库")["从头"] is True,
  {"起点": 账.址箱起点("写代码 权重库")})

径 = 账._址箱档()
os.makedirs(os.path.dirname(径), exist_ok=True)
with open(径, "w", encoding="utf-8") as f:
    f.write(json.dumps({"问": "写代码 权重库", "α": [0.5, 0.5],
                        "维度地址": ["写代码", "权重库"], "拍": 7},
                       ensure_ascii=False) + "\n")

起1 = 账.址箱起点("写代码 权重库")
记("W2 同一问：命中地址节点，已解＝全部、待解为空（不重头分解）",
  起1["从头"] is False and 起1["已解"] and not 起1["待解"],
  {"已解": 起1["已解"], "待解": 起1["待解"], "拍": 起1.get("拍")})

起2 = 账.址箱起点("写代码 码表")
记("W3 新问带旧地址：只解新词（待解＝码表），旧段不复算",
  起2["从头"] is False and "写代码" in 起2["已解"] and 起2["待解"] == ["码表"],
  {"已解": 起2["已解"], "待解": 起2["待解"]})

记("W4 起点是地址节点本身（不是点亮集、不是相似度分）",
  isinstance(起2["起点"], list) and "写代码" in 起2["起点"],
  {"起点": 起2["起点"], "因": 起2.get("因")})

起3 = 账.址箱起点("量子纠缠 光合作用")
记("W5 与址箱无重叠：从头，不拿不相干地址当前缀",
  起3["从头"] is True and not 起3["已解"], {"起点": 起3})

总 = {"状态": "PASS" if all(x["过"] for x in R) else "FAIL",
      "过": sum(1 for x in R if x["过"]), "总": len(R),
      "错误": [x["项"] for x in R if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "址箱起点_实测证据.json").write_text(
    json.dumps({"项": R, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
