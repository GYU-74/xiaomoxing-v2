# -*- coding: utf-8 -*-
"""实时场域（判据 FM）。

总司令 2027-01-02：「当前的是实时加权，小事件，录入记忆库，要做事件场域。」

即：场域不是段末批处理，是**小事件一入账就进场域**、边来边长；
换题／停顿才 `结场` 定稿落档。本件验生长与结场，不验权重高低。
"""
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))
spec = importlib.util.spec_from_file_location("mzk_fm2", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

账 = M.记忆账(tempfile.mkdtemp(prefix="fm2_"))
R = []


def 记(项, ok, 实=None):
    R.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实 is None else " " + json.dumps(实, ensure_ascii=False, default=str)))


账.入流("用户话甲", 源="用户", 维={"词面": 1.0}, 差分得到=5.0)
c1 = 账.当前场域系()
记("Z1 小事件一入账就进当前场域（不用等段末）", c1["条数"] == 1, {"条数": c1["条数"]})

账.入流("工具结果乙", 源="实时", 维={"外部": 1.0}, 差分得到=3.0)
账.入流("用户话丙", 源="用户", 维={"词面": 1.0}, 差分得到=1.0)
c2 = 账.当前场域系()
记("Z2 场域实时生长（条数 3、维并集、组条）",
  c2["条数"] == 3 and c2["维"] == ["外部", "词面"] and c2["组条"] == {"用户": 2, "实时": 1},
  {"组条": c2["组条"]})

记("Z3 组系数实时算：用户 (5+1)/9、实时 3/9（不写死）",
  abs(c2["组系数"]["用户"] - 6 / 9) < 1e-6 and abs(c2["组系数"]["实时"] - 3 / 9) < 1e-6,
  c2["组系数"])

权前 = float((账.读W("用户话甲") or {}).get("当前浮点权") or 0.0)
场 = 账.结场("这一场")
记("Z4 结场落档一场并开新场（旧小事件不重算）",
  场["条数"] == 3 and 账.当前场域系()["条数"] == 0,
  {"落档条数": 场["条数"], "新场条数": 账.当前场域系()["条数"]})

记("Z5 场域不替快路改 W（W 前后一致）",
  float((账.读W("用户话甲") or {}).get("当前浮点权") or 0.0) == 权前, {"W前": 权前})

账.入流("没有刺激的一句", 源="用户", 维={"词面": 1.0})
c3 = 账.当前场域系()
记("Z6 有项缺 J → 组系数全 UNKNOWN（不填 0、不平摊）",
  all(v == "UNKNOWN" for v in c3["组系数"].values()), c3["组系数"])

记("Z7 场域是录入缓存（热），与址箱读取缓存分账",
  c3["缓存"]["层"] == "热·录入" and c3["缓存"]["在内存"] == c3["条数"]
  and "址箱" in c3["缓存"]["不是"], c3["缓存"])

记("Z8 结场产物是一个场域压缩包（有 包名 与 压缩ID，ID 由内容复算）",
  场.get("包") == "场域压缩包" and str(场.get("压缩ID") or "").startswith("FLD-")
  and 场.get("已落库") is True, {"压缩ID": 场.get("压缩ID"), "包": 场.get("包")})

账.结场("清场")
空 = 账.结场("空场")
账.入流("第二场的一句", 源="用户", 维={"词面": 1.0}, 差分得到=2.0)
场2 = 账.结场("第二场")
记("Z9 空场不产包；另一场是另一个压缩包（ID 不同）",
  空.get("空场") is True and 空.get("压缩ID") is None
  and 场2.get("压缩ID") != 场.get("压缩ID"), {"空场": 空, "第二场ID": 场2.get("压缩ID")})

总 = {"状态": "PASS" if all(x["过"] for x in R) else "FAIL",
      "过": sum(1 for x in R if x["过"]), "总": len(R),
      "错误": [x["项"] for x in R if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "实时场域_实测证据.json").write_text(
    json.dumps({"项": R, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
