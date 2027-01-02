# -*- coding: utf-8 -*-
"""外部刺激系数验收（判据 FA）。

口径（总司令 2027-01-01）：「他的系数是靠外部刺激 J 来判断大小的，你让我怎么给你数值？」
所以本件不验任何手填常数，只验：
  H1 系数是由 J 现算的占比，不是人给的数
  H2 J 缺项／ΣJ≤0 → UNKNOWN，不填 0、不默认 1、不平摊
  H3 真实入流把 J 记进行里；没有刺激就写 UNKNOWN，不写 0
  H4 同一指令第二回刺激变小 → 系数跟着降（不回涨）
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

spec = importlib.util.spec_from_file_location("mzk4", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


账 = M.记忆账(tempfile.mkdtemp(prefix="fa_"))

r = 账.系数占比([7, 3])
记("H1 7 与 3 的系数由 J 现算为 0.7／0.3（不是人填的常数）",
  r["状态"] == "READY" and r["系数"] == [0.7, 0.3] and r["ΣJ"] == 10.0, r)

r = 账.系数占比([7, None])
记("H2a 有一项缺 J → 全项 UNKNOWN，不填 0", r["状态"] == "UNKNOWN"
  and r["系数"] == ["UNKNOWN", "UNKNOWN"], r)

r = 账.系数占比([0, 0])
记("H2b ΣJ=0 → UNKNOWN，不平摊成 0.5／0.5", r["状态"] == "UNKNOWN"
  and r["系数"] == ["UNKNOWN", "UNKNOWN"], r)

r = 账.系数占比([])
记("H2c 空项 → UNKNOWN", r["状态"] == "UNKNOWN" and r["系数"] == [], r)

d = tempfile.mkdtemp(prefix="fa_流_")
账2 = M.记忆账(d)
甲 = 账2.入流("有外部刺激的一句", 维={"外部": 6.0}, 差分得到=6.0)
乙 = 账2.入流("没有外部刺激的一句", 维={"词面": 0.3})
记("H3a 有刺激的行把 J 记进来", 甲.get("刺激J") == 6.0, {"刺激J": 甲.get("刺激J")})
记("H3b 无刺激的行写 UNKNOWN，不写 0", 乙.get("刺激J") == "UNKNOWN", {"刺激J": 乙.get("刺激J")})

# H4 同一指令第二回：刺激从 7 降到 2，新要求 3 不变 → 系数从 0.7 降到 0.4
一 = 账2.系数占比([7, 3])
二 = 账2.系数占比([2, 3])
记("H4 第二回刺激变小 → 该项系数下降（0.7→0.4），不回涨",
  一["系数"][0] == 0.7 and 二["系数"][0] == 0.4, {"第一回": 一["系数"], "第二回": 二["系数"]})

# H5 J 可从维表取（没有差分得到时）
J = 账2.事件J({"维": {"激发": 2.5}})
记("H5 无差分得到时，J 从外部／激发维取", J == 2.5, {"J": J})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "外部刺激系数_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
