# -*- coding: utf-8 -*-
"""维库与调用谱验收（判据 EY）。

口径：**字词没权**。有权的是记忆形成的分层向量矩阵库；一次检索＝一次对记忆的调用，
事件的「无意识系数」就是这次调用量，不是事件自己的分。
所以本件只验三件事：
  G1 每条真实事件的维都记进库（条数、深／浅／核分层）
  G2 `调用谱` 只报各层被调用的条数，不合成相似度总分
  G3 库落盘、重开账可读回（丢库也能由日志重建，另见 核重放）
"""
import importlib.util
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))

spec = importlib.util.spec_from_file_location("mzk3", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


d = tempfile.mkdtemp(prefix="ey_")
账 = M.记忆账(d)
账.入流("深的一条", 维={"词面": 1.0, "情绪": 0.4})
账.入流("浅的一条", 维={"词面": 0.6, "情绪": 0.3})
账.入流("入核的一条", 维={"词面": 1.0, "情绪": 1.0}, 场域={"思考数串": [0.5, 0.5]})

库径 = os.path.join(d, "场域编程", "维库.json")
库 = json.load(open(库径, encoding="utf-8")) if os.path.isfile(库径) else {}

记("G1a 每条事件的维都进库（词面 3、情绪 3）",
  库.get("条", {}).get("词面") == 3 and 库.get("条", {}).get("情绪") == 3, {"条": 库.get("条")})
记("G1b 分层：深 2（含入核那条）、浅 1、核 1",
  库.get("深", {}).get("词面") == 2 and 库.get("浅", {}).get("词面") == 1
  and 库.get("核", {}).get("词面") == 1, {"深": 库.get("深"), "浅": 库.get("浅"), "核": 库.get("核")})

谱 = 账.调用谱({"词面": 1})
记("G2 调用谱只报分层条数，不含任何合成总分键",
  谱["词面"]["条"] == 3 and 谱["词面"]["深"] == 2 and 谱["词面"]["核"] == 1
  and not any(k in 谱["词面"] for k in ("相似", "总分", "得分")), {"谱": 谱})

记("G2b 未给系数时不造加权分", "加权" not in 谱["词面"], {"谱": 谱["词面"]})
谱2 = 账.调用谱({"词面": 1}, 系数=0.5)
记("G2c 给了系数才乘，且仍不压成单一分", 谱2["词面"].get("加权") == 1.5,
  {"加权": 谱2["词面"].get("加权")})

账2 = M.记忆账(d)
记("G3 库落盘、重开账读回同一分层", 账2._载维库()["条"] == 库["条"], {"条": 账2._载维库()["条"]})

# 代价：每条入流现在多一次维库写盘
账3 = M.记忆账(tempfile.mkdtemp(prefix="ey_速度_"))
t0 = time.time()
for i in range(200):
    账3.入流("压测第%d条" % i, 维={"a": 0.3, "b": 0.7})
ms = (time.time() - t0) / 200 * 1000
记("G4 单条入流（DNA 评定＋维库记账＋落盘）< 30ms", ms < 30.0, {"单条ms": round(ms, 2)})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "维库调用谱_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
