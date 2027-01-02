# -*- coding: utf-8 -*-
"""外置可选项验收（判据 FH）。

口径（总司令 2027-01-02）：「带上外置可选项，比如外部权重库工具选择接口，
提供两个可选项。让第三方检查：是否模型可以自由的选择不同的权重库或者联网
以取得不同的答案。」

本件只验「能不能自由选、选得准不准、选了会不会偷偷改权」：
不是证明答案变好，是证明路可换。
"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))
import 外置选择 as W

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


根 = tempfile.mkdtemp(prefix="fh_")
选 = W.外置选择(根)

# R1 权重库：真模块能列；列不出就是 UNKNOWN，不许当空表
可 = 选.可选权重库()
记("R1 外部权重库可列举（缺件/无条目＝UNKNOWN，不当空表）",
  可["状态"] in ("READY", "UNKNOWN") and isinstance(可["候选"], list),
  {"状态": 可["状态"], "候选数": len(可["候选"]), "因": 可.get("因")})

# R2 假列举器：选与拒都要准
假 = lambda: [{"名": "库甲", "可用": True}, {"名": "库乙", "可用": True}]
选.选权重库("库乙", 列举=假)
记("R2 选定外置权重库并落盘", 选.当前()["权重库"]["名"] == "库乙",
  {"当前": 选.当前()["权重库"]})

拒 = None
try:
    选.选权重库("库丙", 列举=假)
except ValueError as e:
    拒 = str(e)
记("R3 不存在的库直接拒，不降级不猜", isinstance(拒, str) and "库丙" in 拒, {"拒因": 拒})

# R4 不自动选第一个：新实例未选即空
选2 = W.外置选择(tempfile.mkdtemp(prefix="fh2_"))
记("R4 未选时为空（不替使用者挑第一个）",
  选2.当前()["未选即空"] is True and 选2.当前()["权重库"]["名"] is None,
  {"当前": 选2.当前()})

# R5 作答源：三选一 + 非法拒
选.选作答源("联网取回")
拒2 = None
try:
    选.选作答源("随便")
except ValueError as e:
    拒2 = str(e)
记("R5 作答源可选本地资料/联网取回/混合，非法即拒",
  选.当前()["作答源"]["名"] == "联网取回" and isinstance(拒2, str),
  {"当前": 选.当前()["作答源"], "候选": 选.可选作答源()["候选"], "拒因": 拒2})

# R6 选择不入 W：只写自己那个文件
import os
写了 = sorted(os.listdir(os.path.join(根, "输出")))
记("R6 选择只落自己的账（不写记忆账、不改 W）",
  写了 == ["外置选择.json"], {"输出目录": 写了})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "外置选择_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
