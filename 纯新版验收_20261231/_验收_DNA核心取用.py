# -*- coding: utf-8 -*-
"""DNA 核心取用与核重放的验收（判据 EZ3／EZ4）。

要证两件事：
  EZ3 核心越新越强——检索排序里核内先出、位阶 0 先出，且只做同分末位；
  EZ4 核账能从唯一日志重建——删掉 核账.json 后重新起账，版本与位阶一模一样。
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

spec = importlib.util.spec_from_file_location("mzk2", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


d = tempfile.mkdtemp(prefix="ez3_")
账 = M.记忆账(d)
账.入流("普通甲", 维={"a": 0.3, "b": 0.9})
账.入流("核心甲", 维={"a": 1.0, "b": 1.0}, 场域={"思考数串": [0.1, 0.9]})
账.入流("普通乙", 维={"a": 0.2, "b": 0.5})
账.入流("核心乙", 维={"a": 1.0, "b": 1.0}, 场域={"思考数串": [0.4, 0.6]})

记("F1 核内两条、位阶 0＝最新入列", 账.核位阶("核心乙") == 0
  and 账.核位阶("核心甲") == 1 and 账.核位阶("普通甲") is None,
  {"核心乙": 账.核位阶("核心乙"), "核心甲": 账.核位阶("核心甲"),
   "普通甲": 账.核位阶("普通甲")})

序 = 账.核心序(["普通甲", "核心甲", "普通乙", "核心乙"])
记("F2 核心序：核内按位阶先出，核外保原序在后",
  序 == ["核心乙", "核心甲", "普通甲", "普通乙"], {"序": 序})

# 总线排序：同分末位看核阶
try:
    import 接口总线服务 as 总线
    总线._账 = 账
    基 = {"分": 0, "并列权": {"工作权": {}}, "当前浮点权": 0.0, "向量": 0}
    甲 = dict(基, 文="普通甲")
    乙 = dict(基, 文="核心甲")
    丙 = dict(基, 文="核心乙")
    排 = sorted([甲, 乙, 丙], key=总线._排名键)
    记("F3 总线排序同分时核内先出、位阶 0 最前",
      [x["文"] for x in 排] == ["核心乙", "核心甲", "普通甲"],
      {"序": [x["文"] for x in 排]})
    # 工作维有差时不抢位：核外的事件词面更高就该在前
    高 = dict(基, 文="普通甲", 并列权={"工作权": {"词面": 9.0}})
    排2 = sorted([乙, 高], key=总线._排名键)
    记("F4 核阶只做末位，词面高的核外事件仍在前",
      [x["文"] for x in 排2] == ["普通甲", "核心甲"], {"序": [x["文"] for x in 排2]})
except Exception as e:
    记("F3/F4 总线排序接入", False, {"错误": "%s: %s" % (type(e).__name__, e)})

# EZ4：删掉核账，重新起账应自动重放重建
核径 = os.path.join(d, "场域编程", "核账.json")
原 = json.load(open(核径, encoding="utf-8"))
os.remove(核径)
账2 = M.记忆账(d)
新 = json.load(open(核径, encoding="utf-8")) if os.path.isfile(核径) else {}
记("F5 删掉核账后起机自动从日志重建（版本+位阶+刻度一致）",
  新.get("版本") == 原.get("版本") and 新.get("位阶") == 原.get("位阶")
  and len(新.get("刻度") or []) == len(原.get("刻度") or []),
  {"原": 原.get("版本"), "重建": 新.get("版本"), "位阶": 新.get("位阶")})

# 校验模式：逐行比 DNA.可入列
校 = 账2.核重放(校验=True)
记("F6 核重放逐行校验无分歧", 校["不一致"] == [] and 校["入列"] == 2, 校)

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "DNA核心取用_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
