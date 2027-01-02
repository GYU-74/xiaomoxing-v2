# -*- coding: utf-8 -*-
"""动作句必有主语：省略即「你」（判据 FR）。

总司令 2027-01-02：「是谁在写代码？主语可能没有吗？是『你』在写代码。
有可以没有主语的句子吗？」

验：动作句不许留空主语——省略的施事就是「你」；只有不含动作的无主句才记无主。
"""
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))
spec = importlib.util.spec_from_file_location("mzk_fr", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

账 = M.记忆账(tempfile.mkdtemp(prefix="fr_"))
R = []


def 记(项, ok, 实=None):
    R.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实 is None else " " + json.dumps(实, ensure_ascii=False, default=str)))


a = 账.字类("写代码")
记("Y1 省略主语的动作句：主语＝你，且标明是省略补的（不留空）",
  a["主语"] == ["你"] and "省略" in a["主语来源"] and "你" not in a["内容"], a)

b = 账.字类("你写代码")
记("Y2 显式「你」：主语＝你，来源＝显式（不冒充省略）",
  b["主语"] == ["你"] and b["主语来源"] == "显式", b)

c = 账.字类("我写代码")
记("Y3 显式「我」：主语＝我，不被默认的「你」顶掉",
  c["主语"] == ["我"] and "你" not in c["主语"], c)

d = 账.字类("下雨了")
记("Y4 无动作的无主句：记无主，不硬补「你」（中文真有这种句）",
  d["主语"] == [] and "无主" in d["主语来源"], d)

e = 账.字类("改一下")
记("Y5 祈使句「改一下」：主语＝你（施事不会凭空消失）",
  e["主语"] == ["你"] and "省略" in e["主语来源"], e)

f = 账.字类("权重库")
记("Y6 纯名词短语：不算动作句，也不硬塞主语",
  f["主语"] == [] and "无主" in f["主语来源"], f)

总 = {"状态": "PASS" if all(x["过"] for x in R) else "FAIL",
      "过": sum(1 for x in R if x["过"]), "总": len(R),
      "错误": [x["项"] for x in R if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "主语必有_实测证据.json").write_text(
    json.dumps({"项": R, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
