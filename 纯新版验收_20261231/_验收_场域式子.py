# -*- coding: utf-8 -*-
"""场域式子必有输出（判据 FS）。

总司令 2027-01-02：「所以分解输出不就是这样吗？我让你干活。你回我『我在做什么？』，
这不就是输出吗？为什么会没有输出呢？我让写代码＞几+几，你要给我输出啊，
没有输出这个式子怎么完成？」

本件验的不是"记账对不对"，而是**分解完有没有东西出来**：
式子必须当场可读（左 ＞ 项；ΣJ=…；无意识系数串=…），系数取各组刺激 J 的实测量；
缺项写 UNKNOWN，不填 0、不编 10、不冒签无意识系数串；产品路径 chat_query 必须带出来。
"""
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parent
sys.path.insert(0, str(TREE))
spec = importlib.util.spec_from_file_location("mzk_fs", TREE / "记忆账.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

结果 = []


def 记(项, ok, 实测=None):
    结果.append({"项": 项, "过": bool(ok)})
    print(("[通过] " if ok else "[未过] ") + 项 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


账 = M.记忆账(tempfile.mkdtemp(prefix="fs_"))
# 两条真实事件：用户 J=5、实时 J=3（J 由行里的差分得到现算，不是喂系数）
账.入流("写代码", 源="用户", 差分得到=5.0, 维={"词面": 1.0})
账.入流("环境缺件", 源="实时", 差分得到=3.0, 维={"外部": 1.0})
式子 = 账.场域式子("写代码")

记("F1 未结场就当场出式子（不是算完就丢）",
  bool(式子.get("式")) and 式子["状态"] == "READY",
  {"式": 式子.get("式"), "状态": 式子.get("状态")})

记("F2 系数＝各组刺激 J 的实测量（5*{用户} + 3*{实时}），不是我编的数",
  式子.get("项") == ["5*{用户}", "3*{实时}"] and 式子.get("ΣJ") == 8.0,
  {"项": 式子.get("项"), "ΣJ": 式子.get("ΣJ")})

记("F3 式子四件齐：左 ＞ 项、ΣJ、无意识系数串",
  all(k in (式子.get("式") or "") for k in ("＞", "ΣJ=8", "无意识系数串=")),
  {"式": 式子.get("式")})

记("F4 左＝这一次问的题（不是空、「本次事件」占位）",
  式子.get("左") == "写代码", {"左": 式子.get("左")})

记("F5 未裁的两项不编：法院临权项 UNKNOWN、无意识系数串 UNKNOWN，式里不出现 10*{",
  式子.get("法院临权项", "").startswith("UNKNOWN")
  and 式子.get("串") == "UNKNOWN" and "10*{" not in 式子.get("式", ""),
  {"法院临权项": 式子.get("法院临权项"), "串": 式子.get("串")})

# 缺 J 的一场：不许填 0、不许平摊
账2 = M.记忆账(tempfile.mkdtemp(prefix="fs2_"))
账2.入流("没给刺激的一句", 源="用户", 维={"词面": 1.0})
式子2 = 账2.场域式子("没给刺激")
记("F6 缺 J → 该项 UNKNOWN、ΣJ=UNKNOWN，不填 0 不平摊",
  式子2.get("状态") == "UNKNOWN" and "UNKNOWN*{用户}" in (式子2.get("式") or "")
  and "ΣJ=UNKNOWN" in (式子2.get("式") or ""),
  {"式": 式子2.get("式"), "状态": 式子2.get("状态")})

落 = 账.结场("写代码")
空 = 账.场域式子("写代码")
记("F7 结场后是空场：式为空、状态=空场（不拿上一场冒充本轮输出）",
  落.get("条数") == 2 and 空.get("状态") == "空场" and 空.get("式") == "",
  {"结场条数": 落.get("条数"), "空场状态": 空.get("状态")})

# 并列式（同一轮多子式同拍入流）也要进当前场域，否则产品路径的式子永远是空的
账3 = M.记忆账(tempfile.mkdtemp(prefix="fs3_"))
账3.入流并列式("这一轮的问", [{"文": "这一轮的问", "源": "真人", "差分得到": 2.0,
                          "维": {"词面": 1.0}},
                         {"文": "这一轮的答", "源": "助手", "差分得到": 1.0,
                          "维": {"词面": 1.0}}])
式子3 = 账3.场域式子("这一轮的问")
记("F8 并列式入账即入当前场域（产品一轮一条式子，不是永远空）",
  式子3.get("条数") == 2 and 式子3.get("ΣJ") == 3.0,
  {"条数": 式子3.get("条数"), "式": 式子3.get("式")})

try:
    import 接口总线服务 as 总线
    r = 总线.chat_query("写代码")
    r = r[0] if isinstance(r, tuple) else r
    出 = (r or {}).get("分解式") or {}
    记("F9 产品路径 chat_query 真带出分解式（不是只在验收里能算）",
      bool(出.get("式")) and "＞" in 出.get("式", "") and "ΣJ=" in 出.get("式", ""),
      {"式": 出.get("式"), "状态": 出.get("状态")})
except Exception as e:
    import traceback
    记("F9 产品路径 chat_query 真带出分解式", False,
      {"错误": "%s: %s" % (type(e).__name__, e),
       "尾栈": traceback.format_exc().strip().splitlines()[-4:]})

总 = {"状态": "PASS" if all(x["过"] for x in 结果) else "FAIL",
      "过": sum(1 for x in 结果 if x["过"]), "总": len(结果),
      "错误": [x["项"] for x in 结果 if not x["过"]]}
print(json.dumps(总, ensure_ascii=False))
(HERE / "场域式子_实测证据.json").write_text(
    json.dumps({"项": 结果, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
raise SystemExit(0 if 总["状态"] == "PASS" else 1)
