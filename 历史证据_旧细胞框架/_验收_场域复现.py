#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BJ：复现——文档不是档案，是身体。"""
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程

通过 = 未过 = 0
断言 = [r'regex:"rows"\s*:\s*3', r'regex:"cols"\s*:\s*2']
需求 = "统计表格行列并输出 JSON"


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 新场(td, 输入名="t.csv"):
    expbook.DB = os.path.join(td, "t.db")
    with open(os.path.join(td, 输入名), "w", encoding="utf-8") as f:
        f.write("a,b\n1,2\n3,4\n")
    return 场域编程.场域编程会话(td)


# ---------- BJ1/BJ2:中途落帧、冷启动可见 ----------
td = tempfile.mkdtemp(prefix="bj1_")
S = 新场(td)
csv = os.path.join(td, "t.csv")
r = S.执行(需求, 断言, 输入=csv)
判(r.get("状态") == "已验证" and S.state["进行中"] is None,
   "BJ1 落定后闭帧（进行中清空）", {"状态": r.get("状态"), "帧": S.state["进行中"]})
链 = ((r.get("策略组") or {}).get("问") or {}).get("回路", {}) or {}
S.state["进行中"] = {"时间": 1, "需求": 需求, "断言": 断言, "输入": "t.csv",
                    "功能": "代码/表格", "目标": "str", "起点": "any", "阶段": "四测完成",
                    "链": [f["id"] for f in (链.get("修正链") or [])]}
S.state["进行中"]["阶段"] = "四诊完成"
S._save_state()
S2 = 场域编程.场域编程会话(td)   # 模拟断电后冷启动：旧对象丢弃，同目录重开
恢 = S2.恢复() or {}
判(恢.get("需求") == 需求 and 恢.get("阶段") == "四诊完成" and 恢.get("链"),
   "BJ2 冷启动看得见未完成的一帧", {"恢复": {k: 恢.get(k) for k in ("需求", "阶段", "链")}})

# ---------- BJ3:续跑接着走，用帧里的链 ----------
r2 = S2.执行(需求, 断言, 输入=csv, 续跑=True)
链2 = [f.get("name") for f in (r2.get("片段") or [])]
校 = expbook.判定链_校验()
判(r2.get("状态") == "已验证" and 链2 and 校[0] and r2.get("策略组", {}).get("问", {}).get("回路", {}).get("修正链"),
   "BJ3 续跑用帧里的链直接组合，状态已验证", {"状态": r2.get("状态"), "链": 链2})
判(校[0], "BJ3b 判定链校验未断裂", {"通过": 校[0], "断点": 校[1], "条数": 校[2]})

# ---------- BJ4:异地对齐（同一份文档拷到另一目录） ----------
td2 = tempfile.mkdtemp(prefix="bj4a_")
S3 = 新场(td2)
r3 = S3.执行(需求, 断言, 输入=os.path.join(td2, "t.csv"))
td4 = tempfile.mkdtemp(prefix="bj4b_")
shutil.copytree(td2, td4, dirs_exist_ok=True)
expbook.DB = os.path.join(td4, "t.db")
S4 = 场域编程.场域编程会话(td4)
r4 = S4.执行(需求, 断言, 输入=os.path.join(td4, "t.csv"))
链3 = [f.get("name") for f in (r3.get("片段") or [])]
链4 = [f.get("name") for f in (r4.get("片段") or [])]
话3 = ((r3.get("策略组") or {}).get("切") or {}).get("话术")
话4 = ((r4.get("策略组") or {}).get("切") or {}).get("话术")
判(r3.get("状态") == r4.get("状态") == "已验证" and 链3 == 链4 and 话3 == 话4,
   "BJ4 同一份文档拷到另一目录，链与话术逐字相同",
   {"链": 链3, "异地链": 链4, "话术相同": 话3 == 话4})

# ---------- BJ5:指纹可见，且不覆盖已有帧 ----------
指 = S4.指纹()
S4.state["复现"]["代码"] = {"场域编程.py": "0" * 16, "expbook.py": 指["expbook.py"]}
S4._save_state()
S5 = 场域编程.场域编程会话(td4)
变 = S5.state["复现"].get("指纹变化") or []
判(变 == ["场域编程.py"] and S5.state["复现"]["代码"]["场域编程.py"] == 指["场域编程.py"],
   "BJ5 指纹变化被报出，且不阻断启动",
   {"变化": 变, "现指纹": S5.state["复现"]["代码"].get("场域编程.py")})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
