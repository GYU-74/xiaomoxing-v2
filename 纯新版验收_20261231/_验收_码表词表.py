# -*- coding: utf-8 -*-
"""码表词表验收（判据 FD）。

实物：总司令 2027-01-01 上传的 `build_scan.py` ＋ `词表.txt`（同批）。
口径：词表＝码表本体（汉字直对机器码），**不新造一张表**；与书中 v12 正本的
版本差如实记，不互相冒充。

验：
  K1 词表读得到、无重复、指纹稳定
  K2 已有词／没有词判定正确；表为空时返回 UNKNOWN（不返回 False）
  K3 与书中 v12（465 词／3817B）的差异被显式记下，不冒充
  K4 build_scan 的数据段算法可复算（不依赖 as/gcc 工具链）
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


spec = importlib.util.spec_from_file_location("mzk6", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)
账 = M.记忆账(__import__("tempfile").mkdtemp(prefix="fd_"))

表 = 账._载词表()
指 = 账.词表指纹()
基 = json.load(open(TREE / "一式引擎" / "家语正本" / "词表指纹.json", encoding="utf-8"))

记("K1 词表可读、无重复、指纹与基线一致",
  len(表) == 基["词数"] and len(set(表)) == len(表) and 指["词数"] == 基["词数"]
  and 指["WL字节"] == 基["WL字节"], {"词数": len(表), "WL字节": 指["WL字节"], "sha16": 指["sha256"]})

记("K2a 已有词判 True", 账.在词表("记忆库与缓冲层") is True, {"词": "记忆库与缓冲层"})
记("K2b 没有的词判 False", 账.在词表("这个词一定不在表里") is False, {})

空 = M.记忆账(__import__("tempfile").mkdtemp(prefix="fd_空_"))
空._词表 = []
记("K2c 词表缺件时返回 UNKNOWN，不返回 False",
  空.在词表("任意") == "UNKNOWN" and 空.词表指纹()["状态"] == "UNKNOWN", {})

记("K3 与书中 v12（465 词／3817B）的差异被显式记录，不冒充",
  "465" in 基["对书差异"] and "3817" in 基["对书差异"] and 基["词数"] != 465,
  {"差异": 基["对书差异"]})

# K4 用 build_scan 自己的函数复算数据段（不跑 as/gcc）
bs_spec = importlib.util.spec_from_file_location("bs2", TREE / "一式引擎" / "家语正本" / "build_scan.py")
bs = importlib.util.module_from_spec(bs_spec)
bs_spec.loader.exec_module(bs)
b = bs.wl_bytes(bs.load_words())
记("K4 build_scan 的 WL 段可复算（词表字节+每词\\0+末尾哨兵）",
  len(b) == 基["WL字节"] and b.endswith(b"\x00\x00"), {"WL字节": len(b)})

# K5 数据段本地生成（不需要任何模板件）：WL 段结构自检
wl = (TREE / "一式引擎" / "家语正本" / "WL段.wl").read_text(encoding="utf-8").splitlines()
记("K5 WL 段结构：行数=词数+2、逐行 .byte、末行 end 哨兵",
  len(wl) == 基["词数"] + 2 and wl[0] == "WL:" and all(
      x.startswith("    .byte") for x in wl[1:]) and wl[-1].strip().startswith(".byte 0")
  and "end" in wl[-1], {"行数": len(wl), "首": wl[0], "末": wl[-1][:24]})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "码表词表_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
