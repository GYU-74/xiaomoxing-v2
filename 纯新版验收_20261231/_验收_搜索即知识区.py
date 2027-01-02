# -*- coding: utf-8 -*-
"""搜索即知识区（判据 FI）。

总司令 2027-01-02：「那些不同的答案不也是稠密向量分解的一部分吗？你把他视为一个
搜索分析的结果加以记录不就行了？我让你搜索网络的结果，你下次上下文调用就不会
使用了吗？它就是知识区文件呀。」

所以本件验的不是"要不要再接线"，而是：**搜回来的句子入流之后，下次调用就能调到**。
不另立"知识区文件"——账＋维库就是知识区，不许开第二份。

用假抓取（不触网），只验"入流→可调"这条链。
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

spec = importlib.util.spec_from_file_location("mzk_fi", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


根 = tempfile.mkdtemp(prefix="fi_")
账 = M.记忆账(根)

import 接口总线服务 as 总线

材料 = [{"title": "外部文档甲",
         "content": "量子纠缠是两粒子之间的关联。这个关联在测量后仍然存在。"}]


def 假抓取(ps):
    return {"materials": 材料, "events": [{"来源": "假", "条": 1}]}


def _装假源():
    """总线可能从资源目录加载同名模块，两个都换，并注册到 sys.modules。"""
    import connected_sources as cs
    cs.fetch_sources = 假抓取
    sys.modules["connected_sources"] = cs
    资源 = getattr(总线, "RES", None)
    if 资源:
        径 = os.path.join(资源, "connected_sources.py")
        if os.path.isfile(径):
            sp = importlib.util.spec_from_file_location("connected_sources", 径)
            m2 = importlib.util.module_from_spec(sp)
            sp.loader.exec_module(m2)
            m2.fetch_sources = 假抓取
            sys.modules["connected_sources"] = m2
    return sys.modules["connected_sources"]

原cs = _装假源()
原 = getattr(原cs, "fetch_sources")
try:
    r1 = 总线.抓取一轮([{"enabled": True, "名": "假源"}], 账=账)
finally:
    pass

记("S1 搜回来的句子按句入流（源=实时）", r1["新入流"] >= 2 and r1["句"] >= 2,
  {"新入流": r1["新入流"], "句": r1["句"], "材料": r1["材料"]})

句 = "量子纠缠是两粒子之间的关联"
读 = 账.局部读(句)
记("S2 下次能读到同一句（不需要另开知识区文件）",
  bool(读) and bool(读.get("维表") or 读.get("源") == "实时"),
  {"键": sorted(map(str, 读))[:6], "源": 读.get("源")})

谱 = 账.调用谱(list((读.get("维表") or {}).keys()) or ["词面"])
记("S3 该句的维已进维库（分层调用谱非零）",
  谱 and any(v.get("条", 0) > 0 for v in 谱.values()),
  {"谱": {k: {"条": v.get("条")} for k, v in list(谱.items())[:3]}})

迹 = 账.抵达("量子纠缠", list((读.get("维表") or {}).keys()) or ["词面"])
记("S4 同一任务再抵达时能调到它（页表＋调用谱同时给）",
  "页数" in 迹 and "调用谱" in 迹 and 迹.get("全扫") is False,
  {"页数": 迹.get("页数"), "读页": 迹.get("读页"), "全扫": 迹.get("全扫"), "谱": {k: v.get("条") for k, v in (迹.get("调用谱") or {}).items()}})

权1 = float((账.读W(句) or {}).get("当前浮点权") or 0.0)
谱1 = 账.调用谱(["词面"])["词面"]["条"]
n1 = 账.已写行数
r2 = 总线.抓取一轮([{"enabled": True, "名": "假源"}], 账=账)
权2 = float((账.读W(句) or {}).get("当前浮点权") or 0.0)
谱2 = 账.调用谱(["词面"])["词面"]["条"]
记("S5 同样材料再抓：每次都记一次调用（新事件），权不因重复而翻倍",
  谱2 == 谱1 * 2 and 权2 <= 权1 + 1e-9,
  {"谱前": 谱1, "谱后": 谱2, "权前": round(权1, 4), "权后": round(权2, 4),
   "行数前": n1, "行数后": 账.已写行数, "统计位": {"新入流": r2.get("新入流"), "调用": r2.get("调用")}})

记("S6 不另立知识区文件：输出目录里没有第二份语料",
  not any(n for n in os.listdir(根) if "知识区" in n), {"根目录": sorted(os.listdir(根))[:6]})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "搜索即知识区_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
