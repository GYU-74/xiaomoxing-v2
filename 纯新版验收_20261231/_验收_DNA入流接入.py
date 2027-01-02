# -*- coding: utf-8 -*-
"""DNA 位阶评定接入真实入流的验收（判据 EZ）。

要证的只有一件事：**每一条真实事件进账时都过 DNA 评定**，不是另起一套夹具跑给自己看。
判定与位阶由家语源式 `03a_DNA入列源式_v1.txt` 执行；本件只读结果、只断言。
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
spec = importlib.util.spec_from_file_location("mzk", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


d = tempfile.mkdtemp(prefix="ez_")
账 = M.记忆账(d)
根 = os.path.join(d, "场域编程")
核径 = os.path.join(根, "核账.json")

# E1 普通事件也带 DNA 结论（不是只有特殊事件才评）
r1 = 账.入流("今天下雨了", 维={"a": 0.4, "b": 1.0})
记("E1 普通事件入账即带 DNA 判定", r1.get("DNA", {}).get("因") == "多维未满",
  {"DNA": r1["DNA"]})

# E2 双维打满但没思考数串 → 缺 κ
r2 = 账.入流("双维打满", 维={"a": 1.0, "b": 1.0})
记("E2 多维全1但缺κ不入列", r2["DNA"]["多维全1"] and not r2["DNA"]["可入列"]
  and r2["DNA"]["因"] == "缺κ", {"DNA": r2["DNA"]})

# E3 双维打满且带思考数串 → 入列，核心落盘
r3 = 账.入流("双维打满带思考", 维={"a": 1.0, "b": 1.0}, 场域={"思考数串": [0.2, 0.8]})
核 = json.load(open(核径, encoding="utf-8")) if os.path.isfile(核径) else {}
记("E3 特殊事件入列：核版本+1、核账落盘带κ",
  r3["DNA"]["可入列"] and 核.get("版本") == 1 and len(核.get("刻度") or []) == 1
  and 核["刻度"][0]["κ"] == [0.2, 0.8], {"DNA": r3["DNA"], "版本": 核.get("版本")})

# E4 第二条入列 → 位阶压制：旧条 1、新条 0，两条都在刻度里
r4 = 账.入流("再来一条", 维={"x": 1.0, "y": 1.0}, 场域={"思考数串": [0.5]})
核 = json.load(open(核径, encoding="utf-8"))
记("E4 第二条入列后位阶:旧1新0、刻度2条",
  核["版本"] == 2 and 核["位阶"].get("双维打满带思考") == 1
  and 核["位阶"].get("再来一条") == 0 and len(核["刻度"]) == 2,
  {"位阶": 核["位阶"], "版本": 核["版本"]})

# E5 未入列事件不推进核心
前 = json.load(open(核径, encoding="utf-8"))["版本"]
账.入流("单维打满", 维={"a": 1.0, "b": 0.3}, 场域={"思考数串": [0.9]})
后 = json.load(open(核径, encoding="utf-8"))["版本"]
记("E5 未入列事件不推进核心版本（只留Ω）", 前 == 后, {"前": 前, "后": 后})

# E6 新账实例读回核账，不靠内存
账2 = M.记忆账(d)
记("E6 新实例载回核账（版本与刻度在盘上）",
  账2._载核().版本 == 后 and len(账2._载核().刻度) == 2,
  {"版本": 账2._载核().版本, "刻度": len(账2._载核().刻度)})

# E7 日志每行都带 DNA 字段（不是抽样）
日志 = os.path.join(根, "记忆账.jsonl")
行们 = [json.loads(x) for x in open(日志, encoding="utf-8") if x.strip()]
记("E7 日志每一行都有 DNA 字段", all("DNA" in x for x in 行们),
  {"行数": len(行们), "缺": [i for i, x in enumerate(行们) if "DNA" not in x][:5]})

# E8 代价：每条事件多一次家语律，量一下（200 条）
账3 = M.记忆账(tempfile.mkdtemp(prefix="ez_速度_"))
t0 = time.time()
for i in range(200):
    账3.入流("压测第%d条" % i, 维={"a": 0.3, "b": 0.7})
ms = (time.time() - t0) / 200 * 1000
记("E8 单条入流含 DNA 评定的代价 < 25ms", ms < 25.0, {"单条ms": round(ms, 2)})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "DNA入流接入_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
