# -*- coding: utf-8 -*-
"""DNA 家语接口验收：跑 `一式引擎/03a_DNA入列源式_v1.txt` 的七条律。

边界：本件只是**宿主侧夹具**（计划书 v5.5 §18.7：Python 只做对拍与夹具）。
行为本体在源式里；这里只提供 入/核 两个点域与断言，不实现任何业务判据。
"""
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
spec = importlib.util.spec_from_file_location("host5", TREE / "一式引擎" / "05_宿主解释器_v5.2.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

源 = (TREE / "一式引擎" / "03a_DNA入列源式_v1.txt").read_text(encoding="utf-8")
律 = {}
for 行 in 源.splitlines():
    行 = 行.strip()
    if not 行.startswith("律 "):
        continue
    段 = 行[2:].split("‖")
    律[段[0].strip()] = [s.strip() for s in 段[1:] if s.strip()]

H = M.宿主({"律": 律})
核 = M.Dot({"版本": 0, "刻度": [], "位阶": {}, "已压版": 0, "存续": []})
结果 = []


def 跑(名, 入, 库=None):
    ns = {"入": 入, "核": 核, "供": M.Dot({}), "机": H.机,
          "库": 库 or {"条": {}, "核": {}, "深": {}, "浅": {}}}
    H.跑律(名, H._rules and dict(H._rules)[名], ns)
    return 入


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


def 事件(文, 得数, κ, **kw):
    d = {"文": 文, "得数": 得数, "思考数串": κ, "来源": "真人", "判词": ""}
    d.update(kw)
    return M.Dot(d)


记("源式十三条律全部装载（原七条签名接口＋第二批六条）", len(律) == 13, {"律": list(律)})

# S1 单维打满
e = 跑("DNA入列判定", 事件("A", [1.0, 0.4], [0.3]))
记("S1 单维1不入列（单维1真、多维全1假、可入列假）",
  e.单维1 and not e.多维全1 and not e.可入列, {"因": e.入列因})

# S2 未满与 UNKNOWN
e = 跑("DNA入列判定", 事件("B", [1.0, 0.9, 1.0], [0.1]))
记("S2a 多维未满不入列", not e.可入列 and e.入列因 == "多维未满", {"因": e.入列因})
e = 跑("DNA入列判定", 事件("C", [1.0, None], [0.1]))
记("S2b UNKNOWN 维不入列且不填0/1", not e.可入列 and e.入列因 == "UNKNOWN维"
  and e.得数[1] is None, {"因": e.入列因, "得数": e.得数})

# S3 多维全1但缺 κ
e = 跑("DNA入列判定", 事件("D", [1.0, 1.0], None))
记("S3 多维全1但缺κ不入列", e.多维全1 and not e.有κ and not e.可入列, {"因": e.入列因})
e = 跑("DNA入列判定", 事件("D2", [1.0, 1.0], []))
记("S3b 思考数串空串同算缺κ", not e.有κ and not e.可入列, {"因": e.入列因})

# S4 入列 + 核心刻度
e = 跑("DNA入列判定", 事件("F", [1.0, 1.0], [0.25, 0.75]))
跑("DNA核心入列", e)
记("S4 特殊事件入列：核版本+1、刻度带κ与父版本",
  核.版本 == 1 and len(核.刻度) == 1 and 核.刻度[0]["κ"] == [0.25, 0.75]
  and 核.刻度[0]["父"] == 0, {"版本": 核.版本, "刻度": 核.刻度})

# S5 位阶压制：第二条入列后旧刻度位阶+1，新入为0
e = 跑("DNA入列判定", 事件("G", [1.0, 1.0], [0.5]))
跑("DNA核心入列", e)
跑("核心位阶压制", e)
记("S5 入列后位阶压制：旧条+1、新条0，原件仍在刻度里",
  核.位阶.get("F") == 1 and 核.位阶.get("G") == 0 and len(核.刻度) == 2,
  {"位阶": 核.位阶, "版本": 核.版本})

# S6 码表分流
e = 跑("码表分流", M.Dot({"旧组合可表达": True, "同指令": False,
                        "有语义": True, "有vm": True, "有验收": True}))
记("S6a 旧组合可表达 → 不增指令", e.分流 == "旧组合" and not e.增指令, {"分流": e.分流})
e = 跑("码表分流", M.Dot({"旧组合可表达": False, "同指令": False,
                        "有语义": False, "有vm": True, "有验收": True}))
记("S6b 旧组合不可表达 → 新指令，缺语义须拒", e.分流 == "新指令" and e.增指令
  and e.须语义, {"分流": e.分流, "须语义": e.须语义})
e = 跑("码表分流", M.Dot({"旧组合可表达": False, "同指令": True,
                        "有语义": True, "有vm": True, "有验收": True}))
记("S6c 同指令语义修正 → 不增指令", e.分流 == "语义修正" and not e.增指令, {"分流": e.分流})

# S7 半版失配：不激活
前版 = 核.版本
e = 跑("自编译候选", M.Dot({"版本": 2, "组件": {"码表": "v2", "编码器": "v2", "VM": "v1"}}))
跑("同版激活", e)
记("S7 半版失配整组不激活（核版本不变）",
   e.候选包["同版"] is False and 核.版本 == 前版 and getattr(e, "激活", None) is None,
  {"同版": e.候选包["同版"], "核版本": 核.版本, "前版": 前版})

# S8 回滚
e = 跑("核心重放与回滚", M.Dot({"回滚到": 0}))
记("S8 回滚恢复父版，刻度原件保留", 核.版本 == 0 and len(核.刻度) == 2,
  {"版本": 核.版本, "刻度数": len(核.刻度)})

# S9 未入列只留 Ω，核心权为 0（不得从核挪权）
e = 跑("DNA入列判定", 事件("H", [1.0, 0.4], [0.3]))
跑("DNA未入列降权", e)
记("S9 未入列事件核心权=0，核刻度不增", e.核心权 == 0.0 and len(核.刻度) == 2,
  {"核心权": e.核心权, "刻度数": len(核.刻度)})

# S10 核心步进：一拍走完判定→入列→位阶
e = 跑("DNA核心步进", 事件("I", [1.0, 1.0], [0.2, 0.8]))
记("S10 步进一拍：版本+1、位阶最新为0、旧条顺次下移",
  e.可入列 and 核.版本 == 1 and 核.位阶.get("I") == 0
  and 核.位阶.get("G") == 1 and 核.位阶.get("F") == 2,
  {"版本": 核.版本, "位阶": 核.位阶})

# S11 越新越强：位阶 0 最先取用
e = 跑("DNA核心取用序", M.Dot({}))
记("S11 取用序首取＝最新入列者", e.首取 == "I" and 核.取用序[0] == "I", {"序": 核.取用序})

# S12 向量检索：K 给定才扫
e = 跑("DNA核心向量检索", M.Dot({"维": [1.0, 1.0], "K": 1}))
记("S12 K=1 时只取一条且首条同维全匹配", len(e.TopK) == 1 and e.拒扫 is False,
  {"TopK": e.TopK})

# S13 K 未裁拒扫，不暗定系数
e = 跑("DNA核心向量检索拒扫", M.Dot({"维": [1.0, 1.0], "K": None}))
记("S13 K=UNKNOWN 拒扫且 TopK 为空", e.拒扫 is True and e.TopK == []
  and "UNKNOWN" in e.拒扫因, {"拒扫因": e.拒扫因})

# S14 分账校验
e = 跑("DNA分账校验", M.Dot({"本拍写了": ["核"], "本拍账": "核"}))
e2 = 跑("DNA分账校验", M.Dot({"本拍写了": ["核", "W_mem"], "本拍账": "核"}))
记("S14 只写本拍账=OK；越写 W_mem 判越权",
  e.分账OK and not e2.分账OK and e2.越权 == ["W_mem"],
  {"合规": e.分账OK, "越权": e2.越权})

# S15 检索比的是调用量，不是字面相等（判据 EY）
核.刻度.append({"文": "Z", "维": ["热门维", "稀有维"], "κ": [0.1],
               "来源": "夹具", "判词": "", "父": 0})
e = 跑("DNA核心向量检索", M.Dot({"维": ["热门维", "稀有维"], "K": 1}),
       库={"条": {"热门维": 50, "稀有维": 1}, "核": {}, "深": {}, "浅": {}})
记("S15 检索按被调用记忆条数排序（Z 51 条压倒只含数字维的旧刻度）",
  e.TopK == ["Z"] and not e.拒扫, {"TopK": e.TopK})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "DNA家语接口_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
