# -*- coding: utf-8 -*-
"""单字级分解：地址节点降到单字（判据 FP）。

总司令 2027-01-02：「你那个字分解是不是应该达到单字的水平，你是不是卡在这一步了？
因为没有单字分解，你无法输出」

验：整词差一个字也能靠单字节点续解，不再卡在"整串不匹配就只能从头"。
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
spec = importlib.util.spec_from_file_location("mzk_fp", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

账 = M.记忆账(tempfile.mkdtemp(prefix="fp_"))
R = []


def 记(项, ok, 实=None):
    R.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实 is None else " " + json.dumps(实, ensure_ascii=False, default=str)))


径 = 账._址箱档()
os.makedirs(os.path.dirname(径), exist_ok=True)
with open(径, "w", encoding="utf-8") as f:
    f.write(json.dumps({"问": "写代码 权重库", "α": [0.5, 0.5],
                        "维度地址": ["写代码", "权重库"], "拍": 3},
                       ensure_ascii=False) + "\n")

整 = 账.址箱起点("写代码 权重库")
记("V1 整词命中：层=整词，旧段全部算已解（可剪分解）",
  整["层"] == "整词" and 整["已解"] and not 整["待解"],
  {"层": 整["层"], "已解": 整["已解"], "待解": 整["待解"]})

字 = 账.址箱起点("写码")
记("V2 差一个字也能续解：层=单字，命中的字算已到位置",
  字["层"] == "单字" and "写" in 字["字已解"], {"层": 字["层"], "字已解": 字["字已解"]})

记("V3 单字层不剪分解（只作线索，交给调用方的仍是原问）",
  字["待解"] == ["写码"],
  {"待解": 字["待解"], "字待解": 字["字待解"]})

记("V4 有输出：单字层给出起点地址与图因，不是 None、不是空转",
  isinstance(字["起点"], list) and 字["起点"] and "单字" in 字["因"],
  {"起点": 字["起点"], "因": 字["因"]})

无 = 账.址箱起点("量子纠缠")
记("V5 一个字都不重叠才从头（单字也要有重叠）",
  无["从头"] is True and 无["层"] is None, {"从头": 无["从头"], "因": 无["因"]})

总 = {"状态": "PASS" if all(x["过"] for x in R) else "FAIL",
      "过": sum(1 for x in R if x["过"]), "总": len(R),
      "错误": [x["项"] for x in R if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "单字分解_实测证据.json").write_text(
    json.dumps({"项": R, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
