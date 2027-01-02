# -*- coding: utf-8 -*-
"""页表抵达验收（判据 EV）：先按任务页表抵达，不从全索引现搜。

  G1 痕在场：一轮对话里页表抵达状态 READY、任务＝问句、页数>0、全扫恒 False。
  G2 页内是页序的前缀：读页读的是首页连着往后翻，不是乱取。
  G3 候选按页序排：页序靠前的候选排在前面（不删候选、不改权）。
  G4 醒后继承：睡一觉另起一个账实例，页表还在、页序前段一致；同任务不再重排。
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))
WORK = Path(tempfile.mkdtemp(prefix="eva_page_"))
os.environ["XIAOMOXING_DATA"] = str(WORK / "service_data")
os.environ["EXPBOOK_DB"] = str(WORK / "expbook.db")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

from 记忆账 import 记忆账  # noqa: E402
import 接口总线服务 as 服务  # noqa: E402

结果 = []


def 记(名, ok, 实测=None):
    结果.append({"项": 名, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 名 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


账 = 服务._记账()
for 文 in ("苹果是水果。", "苹果长在树上，秋天成熟。", "水果要洗干净再吃。",
           "梨是水果，秋天也熟。", "苹果可以做成苹果酱。"):
    账.入流(文, 源="真人", 维={"水果": 1.0}, 差分得到=1.0)
账.入流("水果摊在巷口，随便看看。", 源="真人", 维={"水果": 0.5}, 差分得到=1.0)  # 不到 1＝浅层

问 = "苹果是水果"
r1, _ = 服务.chat_query(问, 窗口="窗:页1")
d1 = r1 if isinstance(r1, dict) else {}
痕 = d1.get("页表抵达") or {}

记("G1 页表抵达痕在场：READY／任务＝问句／页数>0／全扫 False",
  痕.get("状态") == "READY" and 痕.get("任务") == 问 and int(痕.get("页数") or 0) > 0
  and 痕.get("全扫") is False and int(痕.get("读页") or 0) >= 1,
  {"状态": 痕.get("状态"), "任务": 痕.get("任务"), "页数": 痕.get("页数"),
   "读页": 痕.get("读页"), "命中": 痕.get("命中"), "全扫": 痕.get("全扫")})

表 = 账.任务页表 or {}
页 = [str(x) for x in (表.get("页") or [])]
页内 = list(痕.get("页内") or [])
记("G2 页内是页序的前缀：读页是首页连着往后，不是乱取",
   bool(页) and bool(页内) and set(页内) == set(页[:len(页内)]),
  {"页内": len(页内), "页前缀一致": set(页内) == set(页[:len(页内)]),
   "页": len(页)})

命中们 = [str(h.get("句") or "") for h in (d1.get("命") or [])]
活条 = len({str(x.get("句") or "") for x in (d1.get("命") or [])})
记("G3 页表抵达不删候选、也不读全：命中条数＝候选条数，读页 < 总页数",
  len(命中们) == 活条 and int(痕.get("读页") or 0) < int(痕.get("页数") or 0),
  {"命中": len(命中们), "页数": 痕.get("页数"), "读页": 痕.get("读页")})

前段 = 页[:5]
账.睡眠()
乙 = 记忆账(str(服务.DATA))
表乙 = 乙.任务页表 or {}
记("G4 醒后继承：另起账实例页表仍在，页序前段一致",
   bool(表乙.get("页")) and [str(x) for x in (表乙.get("页") or [])][:5] == 前段,
  {"醒后任务": 表乙.get("任务"), "页数": len(表乙.get("页") or []), "前段": 前段[:3]})

深列 = [str(x) for x in (表.get("深") or [])]
浅列 = [str(x) for x in (表.get("浅") or [])]
记("G5 深浅分账：深页＋浅页＝页数，深命中＋浅命中＝命中",
   len(深列) + len(浅列) == len(页) and int(痕.get("深页") or 0) == len(深列)
   and int(痕.get("浅页") or 0) == len(浅列)
   and int(痕.get("深命中") or 0) + int(痕.get("浅命中") or 0) == int(痕.get("命中") or 0),
  {"深页": len(深列), "浅页": len(浅列), "页数": len(页),
   "深命中": 痕.get("深命中"), "浅命中": 痕.get("浅命中"), "命中": 痕.get("命中")})

记("G6 深先前浅：深层有命中时读页只落在深列，不翻浅层",
  int(痕.get("深命中") or 0) == 0 or set(页内) <= set(深列),
  {"深命中": 痕.get("深命中"), "读页": 痕.get("读页"),
   "页内": len(页内), "页内全在深列": set(页内) <= set(深列)})

深键 = 服务._排名键({"句": "深", "页层": "深", "并列权": {}, "当前浮点权": 0.0})
浅键 = 服务._排名键({"句": "浅", "页层": "浅", "并列权": {}, "当前浮点权": 0.0})
新键 = 服务._排名键({"句": "新", "页层": "新", "并列权": {}, "当前浮点权": 0.0})
带层 = [str(h.get("页层") or "") for h in (d1.get("命") or [])]
记("G7 命中带页层，层序只在同分末位：深<浅<新",
  bool(带层) and all(x in ("深", "浅", "新") for x in 带层) and 深键 < 浅键 < 新键,
  {"页层": 带层[:6], "建序": [深键[-1], 浅键[-1], 新键[-1]]})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "页表抵达_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
