# -*- coding: utf-8 -*-
"""码表分流接真词表验收（判据 FE）。

码表不是新造的：就是 `一式引擎/家语正本/词表.txt`（482 词）。本件验的是——
每条真实事件进来，都用这张表判「已知／生词」，并给出三种分流之一：

  旧组合    全部命中已知词        → 不该加词
  语义修正  生的是字、字在表里    → 旧字新组合，仍不该加词
  新指令    出现表里没有的字      → 才需要扩词；扩不扩由照出器决定，不由我改表
"""
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))

spec = importlib.util.spec_from_file_location("mzk7", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


账 = M.记忆账(tempfile.mkdtemp(prefix="fe_"))

r = 账.码表判定("记忆库与缓冲层")
记("L1 全是已知词 → 旧组合，不须扩词",
  r["分流"] == "旧组合" and r["生词数"] == 0 and r["须扩词"] is False, r)

r = 账.码表判定("写代码")
记("L2 生的是表里已有的字 → 语义修正，不须扩词",
  r["分流"] == "语义修正" and "写" in r["生词"] and r["须扩词"] is False, r)

r = 账.码表判定("这个噷字")
记("L3 出现表里没有的字 → 新指令，须扩词", r["分流"] == "新指令" and r["须扩词"] is True
  and "噷" in r["生词"], r)

r = 账.码表判定("记忆库与缓冲层。\n")
记("L4 空白与标点不算词、也不算生词", r["生词数"] == 0 and r["分流"] == "旧组合", r)

d = tempfile.mkdtemp(prefix="fe_流_")
账2 = M.记忆账(d)
行 = 账2.入流("记忆库与缓冲层", 维={"词面": 0.5})
记("L5 真实入流的行里带码表结论", 行.get("码表", {}).get("分流") == "旧组合",
  {"码表": 行.get("码表")})

空 = M.记忆账(tempfile.mkdtemp(prefix="fe_空_"))
空._词表 = []
r = 空.码表判定("任意一句")
记("L6 缺词表 → UNKNOWN，不判成生词、不判成旧组合", r["状态"] == "UNKNOWN", r)

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "码表分流_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
