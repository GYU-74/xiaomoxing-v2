# -*- coding: utf-8 -*-
"""源码用词对账验收（判据 FF）。

实物：`家语正本/两份家语源码_文本版.md`（总司令 2027-01-01 上传，1747 行／88720B）
        ＋ `家语正本/词表.txt`（482 词）。

要证的一件事：**词表不是指令集**。源码真正在跑的词只有几十个，482 里绝大多数是词典词。
所以我不能用 482 去当"指令集"，也不能拿它判"源码缺词"。

不写死数字：验的是可复算与结构性质；词义归属由他的家语定义，不由我封。
"""
import collections
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))

spec = importlib.util.spec_from_file_location("mzk8", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


源件 = TREE / "一式引擎" / "家语正本" / "两份家语源码_文本版.md"
账 = M.记忆账(tempfile.mkdtemp(prefix="ff_"))
索, 表 = 账._词长索引(), set(账._载词表())
跳 = set(" \t\r\n，。！？；：、（）「」『』《》…—,.!?;:()[]{}<>\"'")
分隔 = {"_"}


def 对账():
    正文 = [l.rstrip("\n") for l in open(源件, encoding="utf-8")
            if l.strip() and not l.lstrip().startswith("#")
            and not l.lstrip().startswith(">")]
    已知, 生 = collections.Counter(), collections.Counter()
    for l in 正文:
        i = 0
        while i < len(l):
            if l[i] in 跳:
                i += 1
                continue
            命中 = None
            for w in 索.get(l[i], ()):
                if l.startswith(w, i):
                    命中 = w
                    break
            if 命中:
                已知[命中] += 1
                i += len(命中)
            else:
                生[l[i]] += 1
                i += 1
    return 正文, 已知, 生


行1, 词1, 生1 = 对账()
行2, 词2, 生2 = 对账()

记("M1 对账可复算：两遍结果逐项相同",
  词1 == 词2 and 生1 == 生2 and len(行1) == len(行2),
  {"正文行": len(行1), "已知词种": len(词1), "生字种": len(生1)})

记("M2 词表远大于源码实际用词——所以它是指令集＋词典，不是指令集",
  len(表) > len(词1) * 5, {"词表": len(表), "源码用词种": len(词1)})

记("M3 生字里最大来源是分隔符 `_`（不是缺词）",
  生1.get("_", 0) > 0 and 生1.most_common(1)[0][0] in 分隔,
  {"_次数": 生1.get("_", 0), "生字TOP": 生1.most_common(5)})

记("M4 高频用词是可识别的家语操作词",
  all(w in 表 for w in [w for w, _ in 词1.most_common(5)]),
  {"高频": 词1.most_common(5)})

空账 = M.记忆账(tempfile.mkdtemp(prefix="ff_空_"))
空账._词表 = []
记("M5 缺词表 → 判定 UNKNOWN，不把整份源码判成生词",
  空账.码表判定("箱 源 4096")["状态"] == "UNKNOWN", {})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "源码用词对账_实测证据.json").write_text(json.dumps(
    {"项": 结果, "汇总": 总,
     "对账": {"正文行": len(行1), "已知词": dict(词1.most_common(40)),
              "生字TOP30": dict(生1.most_common(30))}}, ensure_ascii=False, indent=2),
    encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
