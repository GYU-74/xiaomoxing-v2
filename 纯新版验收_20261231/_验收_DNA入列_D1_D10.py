# -*- coding: utf-8 -*-
"""DNA 入列判据对拍（D1–D10）—— **这是夹具，不是产品实现**。

v5.5 §18.7：产品链（DNA／码表／编码器／VM／自编译）只准用家语实现，Python 只能做
独立真值对拍与测试夹具。所以本件只做两件事：
  1. 把已裁定的判据（Special≡多维1、κ＝思考数串）写成可跑的对照；
  2. 把尚未实现的硬门（D3 及 D6–D10）如实标 PLANNED，**绝不冒充通过**。

口径（总司令 2027-01-01）：
  SingleFull(e) ≡ ∃i：q_i=1
  MultiFull(e)  ≡ |D|≥2 ∧ ∀i：q_i=1        （UNKNOWN 不算 1，也不填 0）
  Special(e)    ≡ MultiFull(e)
  Hasκ(e)       ≡ 本条带非空思考数串（思考过程／思考过程段）
  CoreEligible  ≡ MultiFull ∧ Hasκ
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
结果 = []


def 记(名, ok, 实测=None, 状态="已判"):
    结果.append({"项": 名, "过": bool(ok), "状态": 状态})
    头 = "[计划]" if 状态 == "PLANNED" else ("[通过] " if ok else "[未过] ")
    print(头 + 名 + ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


def 入列判定(得数们, 思考数串=None):
    """夹具：纯函数规格，不写任何账、不动 W_core。"""
    维 = list(得数们 or [])
    未知 = [i for i, v in enumerate(维) if v is None]      # None＝UNKNOWN
    SingleFull = any(v == 1 for v in 维 if v is not None)
    MultiFull = (len(维) >= 2 and not 未知 and all(float(v) == 1.0 for v in 维))
    Special = MultiFull
    有κ = isinstance(思考数串, list) and len(思考数串) > 0 and all(
        isinstance(x, (int, float)) and not isinstance(x, bool) for x in 思考数串)
    return {"SingleFull": SingleFull, "MultiFull": MultiFull, "Special": Special,
            "Hasκ": 有κ, "CoreEligible": bool(MultiFull and Special and 有κ),
            "UNKNOWN维": 未知}


# ---------- D1 单维 1 绝不入 DNA ----------
r = 入列判定([1.0, 0.4], 思考数串=[0.3])
记("D1 单维得1不入列（SingleFull 真、MultiFull 假、CoreEligible 假）",
  r["SingleFull"] and not r["MultiFull"] and not r["CoreEligible"], r)

# ---------- D2 多维未满／UNKNOWN／缺 κ 均不入列 ----------
r = 入列判定([1.0, 0.9, 1.0], 思考数串=[0.1])
记("D2a 多维未满不入列", not r["MultiFull"] and not r["CoreEligible"], r)

r = 入列判定([1.0, None], 思考数串=[0.1])
记("D2b UNKNOWN 维不算1也不填0，不入列", (not r["MultiFull"]) and r["UNKNOWN维"] == [1], r)

r = 入列判定([1.0, 1.0], 思考数串=None)
记("D2c 多维全1但缺κ（思考数串空）不入列", r["MultiFull"] and not r["Hasκ"]
  and not r["CoreEligible"], r)

r = 入列判定([1.0, 1.0], 思考数串=[])
记("D2d 思考数串为空串同样算缺κ", not r["Hasκ"] and not r["CoreEligible"], r)

# ---------- D3 入列后位阶与向量有真实差分 ----------
r = 入列判定([1.0, 1.0], 思考数串=[0.25, 0.75])
记("D3 入列后位阶压制与向量差分（未实现）",
  r["CoreEligible"] is True and False,
  {"判定": r, "缺口": "W_core 未接线；位阶压制未实现"}, 状态="PLANNED")

# ---------- D6 旧组合可表达时不增指令 ----------
记("D6 码表分流：旧组合可表达不增指令／不可表达才扩",
  False, {"缺口": "码表 C_v 与 VM 未实现"}, 状态="PLANNED")

# ---------- D7 新指令无 VM／无验收拒激活 ----------
记("D7 新指令无语义/VM/验收一律拒激活", False,
  {"缺口": "无指令注册与激活闸"}, 状态="PLANNED")

# ---------- D8 半版失配整组不激活 ----------
记("D8 码表/编码器/VM 任一失配整组不激活", False,
  {"缺口": "无版本包与原子激活事务"}, 状态="PLANNED")

# ---------- D9 核心入列与自编译可重放、回滚同版 ----------
记("D9 入列与自编译可重放、回滚恢复父版", False,
  {"缺口": "无 CoreTrace／回滚包"}, 状态="PLANNED")

# ---------- D10 Ω／W_mem／W_core／Source／码表版本分账 ----------
记("D10 五账分账，无越权暗写", False,
  {"缺口": "W_core 与码表版本尚不存在，无从分账"}, 状态="PLANNED")

已判 = [x for x in 结果 if x["状态"] == "已判"]
计划 = [x for x in 结果 if x["状态"] == "PLANNED"]
总 = {"状态": "READY_ONLY", "已判": len(已判), "已判通过": sum(1 for x in 已判 if x["过"]),
      "计划未实现": len(计划), "未过": [x["项"] for x in 已判 if not x["过"]],
      "说明": "PLANNED 不计通过；D1–D10 全绿前不得签 DNA 已实现"}
print(json.dumps(总, ensure_ascii=False))
(HERE / "DNA入列判据_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if all(x["过"] for x in 已判) else 1)
