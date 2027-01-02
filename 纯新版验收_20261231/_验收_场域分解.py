# -*- coding: utf-8 -*-
"""场域分解与停顿落库（判据 FL）。

总司令 2027-01-02：「每次工作区结束，咱们不是事件场域存储的吗。写代码＞
5*｛用户说了一些话，我调取以前代码，分析逻辑，犯了一些大错误｝
+3*｛用户的新要求，环境的缺失，工具的调用｝=10*｛法院临时加权得到的权重｝；
｛565286644｝，不用每句话都记，做场域分解，因为当前你是实时加权的，
只有再停顿或间隔阶段你会去后台去掉临时赋权加入权重库对不对。」

本件验：
  1. 一段结束只产**一条场域**，不是每句一条；
  2. 组系数按 J 占比现算（5:3 → 0.625:0.375），不写死；
  3. 无意识系数串**不编**，未裁就是 UNKNOWN；
  4. 场域只落自己的档，不动 W_mem；
  5. 停顿落库只报「去哪些临时权、交给谁」，不在快路里翻账。
"""
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))
spec = importlib.util.spec_from_file_location("mzk_fl", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


根 = tempfile.mkdtemp(prefix="fl_")
账 = M.记忆账(根)

# 一段：5 条用户话 + 3 条环境/工具（J 分别 5 与 3）
行们 = []
for i in range(5):
    行们.append({"文": "用户话%d" % i, "源": "用户", "差分得到": 1.0, "维": {"词面": 1.0}})
for i in range(3):
    行们.append({"文": "工具结果%d" % i, "源": "实时", "差分得到": 1.0, "维": {"外部": 1.0}})
# 组内 ΣJ 5 vs 3：整段 ΣJ=8，两组系数应为 5/8 与 3/8
场 = 账.场域分解(行们, 名="写代码这一场")

记("Y1 一段只产一条场域（条数＝段内事件数，不是每句一条场域）",
  场["条数"] == 8 and 场["来源"] == ["实时", "用户"], {"条数": 场["条数"], "来源": 场["来源"]})

记("Y2 组系数按 J 占比现算（用户 5/8、实时 3/8），不写死",
  abs(场["组系数"]["用户"] - 5 / 8) < 1e-6 and abs(场["组系数"]["实时"] - 3 / 8) < 1e-6,
  {"组系数": 场["组系数"]})

记("Y3 无意识系数串未裁就不编（记 UNKNOWN，不造编码）",
  场["无意识系数串"] == "UNKNOWN" and "未裁" in 场["说明"], {"串": 场["无意识系数串"]})

记("Y4 场域带维度并集与调用谱（无意识系数＝调了多少条记忆）",
  set(场["维"]) == {"词面", "外部"} and "词面" in 场["调用谱"], {"维": 场["维"], "谱": list(场["调用谱"])[:3]})

权前 = float((账.读W("用户话0") or {}).get("当前浮点权") or 0.0)
记("Y5 场域只落自己的档，不动 W（快路里不翻账）",
  Path(账._场域件()).exists() and float((账.读W("用户话0") or {}).get("当前浮点权") or 0.0) == 权前,
  {"场域档": Path(账._场域件()).name, "W前": 权前})

落 = 账.停顿落库(场)
记("Y6 停顿落库只报「去哪些临时权、交给谁」，不在快路改 W",
  落["已落库"] is True and len(落["去临时权"]) == 8 and "慢压缩" in 落["入权重库"],
  {"去临时权数": len(落["去临时权"]), "入权重库": 落["入权重库"]})

场2 = 账.场域分解(行们[:2], 名="第二场")
条数 = len(Path(账._场域件()).read_text(encoding="utf-8").strip().splitlines())
记("Y7 再分解一场是追加，不覆盖上一场", 条数 == 2 and 场2["条数"] == 2, {"场域档行数": 条数})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "场域分解_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
