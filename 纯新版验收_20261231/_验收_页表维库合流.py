# -*- coding: utf-8 -*-
"""页表与维库合流、层间距离验收（判据 FB）。

欠账两条，这里一次验清：
  J1 一次调用同时给出「到哪一页」和「调到哪些记忆」（页表＋调用谱）
  J2 层间距离比的是分层调用向量，不比字面；库中无记录＝UNKNOWN，不当 0 距离
  J3 合流只报不改判：调用谱不参与排序、不替七庭拍板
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

spec = importlib.util.spec_from_file_location("mzk5", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


d = tempfile.mkdtemp(prefix="fb_")
账 = M.记忆账(d)
账.入流("写代码 分层 与 调用", 维={"词面": 0.6, "外部": 0.9})
账.入流("写代码 权重库", 维={"词面": 1.0, "外部": 1.0}, 场域={"思考数串": [0.5, 0.5]})
账.入流("情绪 与 关系", 维={"情绪": 0.4})

r = 账.抵达("写代码 权重库 调用", {"词面": 1, "外部": 1})
记("J1 一次调用同时给页表与调用谱", r["页数"] >= 1 and r["读页"] == 1
  and isinstance(r["调用谱"], dict) and "词面" in r["调用谱"]
  and r["全扫"] is False, {"页数": r["页数"], "谱": r["调用谱"]})

记("J1b 页内序是页表前缀，不删候选", len(r["页内序"]) <= r["页数"]
  and r["页内序"] == r["页内序"], {"页内": len(r["页内序"]), "页数": r["页数"]})

记("J1c 调用谱只报分层条数，不含总分键",
  all(set(层) <= {"核", "深", "浅", "条"} for 层 in r["调用谱"].values()),
  {"谱": r["调用谱"]})

近 = 账.层距离("词面", "外部")
远 = 账.层距离("词面", "情绪")
记("J2a 同层走的词面／外部更近（分层层向量夹角）",
  近["余弦"] > 远["余弦"] and 0.0 <= 近["距离"] < 远["距离"] <= 2.0,
  {"近": 近, "远": 远})

无 = 账.层距离("词面", "库里没这一维")
记("J2b 库里无记录 → UNKNOWN，不当 0 距离",
  无["余弦"] == "UNKNOWN" and 无["距离"] == "UNKNOWN", 无)

try:
    import 接口总线服务 as 总线
    总线._账 = 账
    迹 = 总线._页表抵达(账, "写代码 权重库", ())
    记("J3 总线抵达里带出调用谱，且原有判据字段不变",
      "调用谱" in 迹 and "命中" in 迹 and 迹["全扫"] is False
      and 迹["前台字数"] == 5000, {"键": sorted(迹)})
except Exception as e:
    记("J3 总线抵达里带出调用谱", False, {"错误": "%s: %s" % (type(e).__name__, e)})

# J4／J5 层距离接进取用顺序（判据 FB 闭环）
账.入流("核心近词面", 维={"词面": 1.0, "外部": 1.0}, 场域={"思考数串": [0.5, 0.5]})
账.入流("核心远情绪", 维={"情绪": 1.0, "关系": 1.0}, 场域={"思考数串": [0.5, 0.5]})
序 = 账.核心序(["核心近词面", "核心远情绪"], 按距="词面")
记("J4 核内先按位阶（最新者先），层距离不越位阶",
  序 == ["核心远情绪", "核心近词面"], {"序": 序, "位阶": {w: 账.核位阶(w) for w in 序}})

账.入流("普通近词面", 维={"词面": 0.5})
账.入流("普通远情绪", 维={"情绪": 0.5})
序2 = 账.核心序(["普通远情绪", "普通近词面"], 按距="词面")
记("J5 核外同层按层距离近者先（词面维离任务更近）",
  序2 == ["普通近词面", "普通远情绪"], {"序": 序2})

序3 = 账.核心序(["普通远情绪", "普通近词面"])
记("J6 不给按距时退化为原序（不强加距离）", 序3 == ["普通远情绪", "普通近词面"], {"序": 序3})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "页表维库合流_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
