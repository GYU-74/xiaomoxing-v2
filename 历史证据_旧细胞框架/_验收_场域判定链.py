#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 AR：判定链只追加（审计账与权重账分表）。"""
import os
import sqlite3
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook

通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 新库():
    td = tempfile.mkdtemp(prefix="ar_")
    expbook.DB = os.path.join(td, "t.db")
    return expbook.DB


# AR1 只追加且首环 GENESIS
新库()
for i in range(3):
    expbook.证据_add("片段:a%d" % i, "情境:x", 1.0 + i, 来源="测试:AR1", 证据态="FILED")
链 = expbook.判定链_列表(上限=100)
判(len(链) == 3 and [r["seq"] for r in 链] == [1, 2, 3]
   and 链[0]["prev_hash"] == "GENESIS"
   and 链[1]["prev_hash"] == 链[0]["rec_hash"]
   and 链[2]["prev_hash"] == 链[1]["rec_hash"],
   "AR1 只追加且首环 GENESIS",
   {"环数": len(链), "首环": 链[0]["prev_hash"] if 链 else None,
    "链接": all(链[i]["prev_hash"] == 链[i - 1]["rec_hash"] for i in range(1, len(链)))})

# AR2 覆盖也留痕
新库()
expbook.证据_add("片段:k", "情境:y", 1.0, 来源="测试:AR2", 证据态="FILED")
expbook.证据_add("片段:k", "情境:y", 5.0, 来源="测试:AR2", 证据态="FILED")
边 = expbook.证据_列表(结论="片段:k", 上限=10)
链 = expbook.判定链_列表(上限=100)
末 = 链[-1]
判(len(边) == 1 and abs(float(边[0]["权重"]) - 5.0) < 1e-9
   and len(链) == 2 and abs(末["权重前"] - 1.0) < 1e-9
   and abs(末["权重后"] - 5.0) < 1e-9 and 末["动作"] == "覆盖",
   "AR2 覆盖也留痕：边仍 1 条、链 2 环",
   {"边数": len(边), "边权": 边[0]["权重"] if 边 else None, "链数": len(链),
    "权重前": 末["权重前"], "权重后": 末["权重后"], "动作": 末["动作"]})

# AR2b 权重未变不污染审计账
expbook.证据_add("片段:k", "情境:y", 5.0, 来源="测试:AR2", 证据态="FILED")
判(len(expbook.判定链_列表(上限=100)) == 2, "AR2b 值未变不再追加",
   {"链数": expbook.判定链_列表(上限=100).__len__()})

# AR3 全链可复算
ok, 问题, 环数 = expbook.判定链_校验()
判(ok and 环数 == 2, "AR3 全链可复算", {"ok": ok, "问题": 问题, "环数": 环数})

# AR4 篡改可检出
dbp = expbook.DB
c = sqlite3.connect(dbp)
c.execute("UPDATE 判定链 SET 权重后=9.9 WHERE seq=2")
c.commit()
c.close()
ok, 问题, _ = expbook.判定链_校验()
判((not ok) and any(q[0] == 2 for q in 问题), "AR4 篡改可检出并定位到环",
   {"ok": ok, "问题": 问题})

# AR5 无回写接口
可写 = [n for n in dir(expbook)
        if n.startswith("判定链_") and any(k in n for k in ("改", "删", "set", "del", "update"))]
判(可写 == [] and callable(getattr(expbook, "判定链_列表", None))
   and callable(getattr(expbook, "判定链_校验", None)),
   "AR5 只有读接口，无回写入口", {"可写接口": 可写})

# AR6 批量写也留痕，且与 证据_add 口径一致
新库()
expbook.证据_批量([("片段:b1", "情境:z", 2.0, "知识", "工作"), ("片段:b2", "情境:z", 3.0)])
expbook.证据_批量([("片段:b1", "情境:z", 4.0, "知识", "工作")])
链 = expbook.判定链_列表(上限=100)
ok, 问题, 环数 = expbook.判定链_校验()
判(len(链) == 3 and ok and 链[-1]["动作"] == "覆盖" and abs(链[-1]["权重前"] - 2.0) < 1e-9,
   "AR6 批量写留痕且可复算",
   {"链数": len(链), "校验": ok, "末动作": 链[-1]["动作"], "权重前": 链[-1]["权重前"]})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
