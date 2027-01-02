# -*- coding: utf-8 -*-
"""先干后序验收（判据 FG）。

口径（总司令 2027-01-01）：「有的东西不需要逻辑，要运行……先做任务后排序，
同时做不行吗？敌人到眼前了，你在考虑哪个事重要？先干，干的过程给他降序。」

所以本件验的不是排序对不对，而是：**顺序由执行产生，不是执行的前提**。
"""
import importlib.util, json, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))
spec = importlib.util.spec_from_file_location("mzk9", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)

结果 = []
def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 + ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))

账 = M.记忆账(tempfile.mkdtemp(prefix="fg_"))
慢 = {"甲": 0.30, "乙": 0.15, "丙": 0.05}

def 干(w):
    time.sleep(慢[w]); return w

r = 账.先干(["甲", "乙", "丙"], 干, 并发=3)
记("P1 谁先干完谁在前（输入把最慢的放第一也照样降序）",
  r["序"] == ["丙", "乙", "甲"], {"序": r["序"], "耗时": r["耗时"]})

r2 = 账.先干(["甲", "乙", "丙"], 干, 并发=3)
记("P2 并发真并发：总耗时明显短于串行和（0.5s）", r2["耗时"] < 0.45,
  {"并发耗时": r2["耗时"], "串行和": 0.5})

def 有的坏(w):
    time.sleep(0.01)
    if w == "乙": raise RuntimeError("炸了")
    return w

r3 = 账.先干(["甲", "乙", "丙"], 有的坏, 并发=3)
记("P3 一处失败不拖整轮：失败入账、其余照出、条目不丢",
  r3["失败"] == ["乙"] and len(r3["序"]) == 3, {"序": r3["序"], "失败": r3["失败"]})

记("P4 空候选 → 空序，不报错", 账.先干([])["序"] == [], {})

r5 = 账.先干(["丙"], 干, 并发=1)
记("P5 单条也走同一条路（不特殊处理）", r5["序"] == ["丙"] and r5["失败"] == [], r5)

# P6／P7 产品路径已换：chat_query 候选循环用先干，排序只在失败时兜底
源 = (TREE / "接口总线服务.py").read_text(encoding="utf-8")
记("P6 chat_query 候选循环已用账.先干（不再先排再干）",
  "账.先干(命中, _富一条" in 源, {"含先干": "账.先干(命中, _富一条" in 源})

记("P7 排序键只在富化失败分支兜底，正常路径不排序",
  源.count("命中.sort(key=_排名键)") == 1
  and 'if 干痕.get("失败"):' in 源, {"sort次数": 源.count("命中.sort(key=_排名键)")})

try:
    import 接口总线服务 as 总线
    r = 总线.chat_query("写代码")
    形 = type(r).__name__
    有料 = bool(r) and (isinstance(r, dict) or (isinstance(r, (tuple, list)) and any(isinstance(x, dict) for x in r)))
    记("P8 真实查询走通（不抛异常、返回整包或整包+码）", 有料, {"返回形态": 形})
except Exception as e:
    import traceback
    记("P8 真实查询走通", False, {"错误": "%s: %s" % (type(e).__name__, e),
                              "尾栈": traceback.format_exc().strip().splitlines()[-4:]})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "先干后序_实测证据.json").write_text(json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
