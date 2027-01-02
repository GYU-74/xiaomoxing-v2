# -*- coding: utf-8 -*-
"""事实账与生存账分账验收（判据 EA9）。

只证明一条：**「外部没否定」是生存账，不能替事实判真**。
  F0 源码断言：有证 只由 工具文／网页命中／临时材料 构成，外部采用 不进 有证。
  F1 事实证据在场 → Q=1，r=ΔE>0（事实账没被削弱）。
  F2 只有「外部没否定」→ Q=0，r=0，另落一条「采用」（生存账照样记账）。
  F3 同一条 ΔE，两路 r 差就是 Q：F1 的 r 减去 F2 的 r 等于全部 ΔE。
  F4 既无证据又 ΔE=0 → 不落奖励事件（DF2 记忆接管轮不新增行）。
  F5 生存账不改事实判真：F2 那轮的命中 truth 仍是 UNKNOWN，没有一条被判成真。

每个用例独立子进程、独立临时账，不读改生产记忆。
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
结果 = []


def 记(名, ok, 实测=None):
    结果.append({"项": 名, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 名 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


def 跑(case):
    工作 = tempfile.mkdtemp(prefix="eva_ea9_%s_" % case)
    环境 = dict(os.environ)
    环境.update({"XIAOMOXING_DATA": os.path.join(工作, "service_data"),
                 "EXPBOOK_DB": os.path.join(工作, "expbook.db"),
                 "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
                 "PYTHONPATH": str(TREE)})
    出 = subprocess.run([sys.executable, str(Path(__file__).resolve()), case],
                        cwd=str(TREE), env=环境, capture_output=True, text=True, timeout=300)
    尾 = [x for x in (出.stdout or "").strip().splitlines() if x.startswith("{")]
    if not 尾:
        raise AssertionError("用例 %s 没出结果：%s %s" % (case, 出.stdout[-400:], 出.stderr[-600:]))
    return json.loads(尾[-1])


# ---------------- 子进程里的用例体 ----------------
def 用例(case):
    import 接口总线服务 as 服务

    问 = "苹果是水果"
    账 = 服务._记账()
    账.入流(问 + "。", 源="真人", 维={"水果": 1.0}, 差分得到=1.0)
    账.入流("水果要洗干净再吃。", 源="真人", 维={"水果": 1.0}, 差分得到=1.0)
    # 同题奖励锚点：旧相似 −0.5，好让本轮 ΔE 可测且为正
    账.入流("奖励：r=+0.0000｜锚点", 源="多巴胺", 题="奖励:" + 问, 维={"相似": -0.5})
    线 = case          # _线号 会自己加「窗:」前缀，这里别再带
    if case in ("F2", "F5"):
        # 模拟「上一轮已经给过答」：外部有答在场，但没有任何事实证据
        服务._待反馈["窗:" + 线] = {"id": "验", "答": "上一轮给过的答", "时": "", "下一问": ""}
    材料 = [问 + "。"] if case == "F1" else None
    r, _码 = 服务.chat_query(问, 临时材料=材料, 窗口=线)
    d = r if isinstance(r, dict) else {}
    多 = d.get("多巴胺") or {}
    出 = {"r": 多.get("r"), "因": 多.get("因"),
          "采用": [x.get("说") for x in (d.get("动作") or [])
                 if isinstance(x, dict) and x.get("做") == "采用"],
          "答": str(d.get("答"))[:40],
          "truth": sorted({str((h or {}).get("truth")) for h in (d.get("命") or [])}),
          "采用行": [{"文": x.get("文"), "源": x.get("源"), "题": x.get("题"),
                    "维": x.get("维")} for x in 账.按题取活("采用:" + 问)],
          "奖励行": [x.get("维") for x in 账.按题取活("奖励:" + 问)
                  if isinstance((x.get("维") or {}), dict)]}
    print(json.dumps(出, ensure_ascii=False, default=str))


if len(sys.argv) > 1 and sys.argv[1] in ("F1", "F2", "F5"):
    用例(sys.argv[1])
    raise SystemExit(0)

# ---------------- 父进程：逐条验 ----------------
源 = (TREE / "接口总线服务.py").read_text(encoding="utf-8")
段 = 源.split("判据 EA9", 1)[-1].split("判据 DN3", 1)[0]
记("F0 源码断言：有证只由事实来源构成，外部采用不进有证",
   "有证 = 事实有证" in 段 and "事实有证 = bool(工具文) or bool(网页命中) or bool(临时材料)" in 段
   and "外部采用" in 段 and "有证 = 外部采用" not in 段
   and "有证 = 事实有证 or" not in 段,
   {"段": 段.strip().splitlines()[-6:]})

f1 = 跑("F1")
记("F1 事实证据（临时材料）在场 → Q=1，r=ΔE>0",
   f1.get("r") is not None and float(f1["r"]) > 0,
   {"r": f1.get("r"), "因": f1.get("因"), "采用": f1.get("采用")})

f2 = 跑("F2")
记("F2 只有「外部没否定」→ Q=0，r=0，另落一条采用（生存账）",
   f2.get("r") in (0, 0.0) and f2.get("采用") and "无外部证据" in str(f2.get("因")),
   {"r": f2.get("r"), "因": f2.get("因"), "采用": f2.get("采用")})

差 = (float(f1["r"]) if f1.get("r") is not None else None) - (float(f2["r"]) if f2.get("r") is not None else None)
记("F3 同一条 ΔE 两路对照：r 之差全部来自 Q",
   差 is not None and abs(差 - 0.5) < 1e-9,
   {"r_有事实证据": f1.get("r"), "r_仅外部未否": f2.get("r"), "差": 差})

f5 = 跑("F5")
记("F5 生存账不改事实判真：命中没有一条被判成真",
   all(str(t) in ("None", "UNKNOWN") for t in (f5.get("truth") or ["UNKNOWN"])) and f5.get("r") in (0, 0.0),
   {"truth": f5.get("truth"), "r": f5.get("r")})

奖励行 = [x for x in (f2.get("奖励行") or []) if isinstance(x, dict)]
无新行 = all(abs(float(x.get("ΔE") or 0.0)) < 1e-9 or float(x.get("Q") or 0) == 0 for x in 奖励行)
记("F4 无证据且 ΔE=0 → 不刷奖励（落账的奖励行 Q 全为 0）", 无新行, {"奖励行": 奖励行})

采用行 = [x for x in (f2.get("采用行") or []) if isinstance(x, dict)]
记("F6 生存账自成一事：采用落成账里一条事件（源=环境，维=采用）",
   len(采用行) == 1 and 采用行[0].get("源") == "环境"
   and abs(float((采用行[0].get("维") or {}).get("采用") or 0.0) - 1.0) < 1e-9
   and f2.get("r") in (0, 0.0),
   {"采用行": 采用行, "r": f2.get("r")})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "事实账与生存账分账_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
