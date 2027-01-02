# -*- coding: utf-8 -*-
"""字的结构身份：主语／虚词／内容（判据 FQ）。

总司令 2027-01-02：「你不知道什么叫主语吗？主谓宾语？我，你，他，和，的得地能一样吗？」

验：字仍没有权，但**身份不同**——「我」标出谁，「的得地」不承载内容，
只有内容字才算续解线索。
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
spec = importlib.util.spec_from_file_location("mzk_fq", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

账 = M.记忆账(tempfile.mkdtemp(prefix="fq_"))
R = []


def 记(项, ok, 实=None):
    R.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实 is None else " " + json.dumps(实, ensure_ascii=False, default=str)))


a = 账.字类("我 写 代码")
记("X1 「我」是主语，不是内容字",
  "我" in a["主语"] and "我" not in a["内容"] and "写" in a["内容"], a)

b = 账.字类("他的代码")
记("X2 「的」是虚词，不进内容；「他」是主语",
  "的" in b["虚词"] and "的" not in b["内容"] and "他" in b["主语"], b)

c = 账.字类("我和你写代码")
记("X3 「和」是虚词、两个主语都在，但都不算内容",
  "和" in c["虚词"] and all(x in c["主语"] for x in ("我", "你"))
  and not any(x in c["内容"] for x in ("和", "我", "你")), c)

径 = 账._址箱档()
os.makedirs(os.path.dirname(径), exist_ok=True)
with open(径, "w", encoding="utf-8") as f:
    f.write(json.dumps({"问": "写代码", "α": [1.0], "维度地址": ["写代码"], "拍": 2},
                       ensure_ascii=False) + "\n")

起 = 账.址箱起点("我写码")
记("X4 续解只按内容字命中：主语「我」不冒充地址节点",
  "写" in 起["字已解"] and "我" not in 起["字已解"]
  and 起["结构"]["主语"] == ["我"], {"层": 起["层"], "字已解": 起["字已解"],
                                    "结构": 起["结构"]})

纯虚 = 账.址箱起点("的得地")
记("X5 只有虚词不算续解：从头，不靠「的」乱套地址",
  纯虚["从头"] is True and not 纯虚["字已解"],
  {"从头": 纯虚["从头"], "因": 纯虚["因"], "结构": 纯虚["结构"]})

总 = {"状态": "PASS" if all(x["过"] for x in R) else "FAIL",
      "过": sum(1 for x in R if x["过"]), "总": len(R),
      "错误": [x["项"] for x in R if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "字类结构_实测证据.json").write_text(
    json.dumps({"项": R, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
