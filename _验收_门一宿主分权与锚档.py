# -*- coding: utf-8 -*-
"""宿主 w／wb 分权、备忘精度与锚档不可覆盖的本地反例。"""
import json
import os
import shutil
import sys
import tempfile
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import importlib.util


def 载(名, 文件):
    spec = importlib.util.spec_from_file_location(名, os.path.join(BASE, 文件))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


检查 = []


def 记(名, ok, 实测=None):
    检查.append({"名": 名, "通过": bool(ok), "实测": 实测})
    print(("[通过] " if ok else "[未过] ") + 名 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False)), flush=True)


def main():
    host = 载("gate_host_rank", "05_宿主解释器.py")
    env = host.load_env_source()
    sim = host.Sim([], env, {"序": {"种子": 7}}, [])
    # A 与 B 各胜一维，不应由 w+wb 合出唯一赢家；D 与 A 完全同权，C 被支配。
    for i, (w, wb) in enumerate([(2.0, 0.0), (1.0, 2.0), (0.0, 0.0), (2.0, 0.0)]):
        c = host.Cell(i, sim.rng, env)
        c.w, c.wb = w, wb
        sim.cells.append(c)
    ranks = sim._rank()
    记("H1 w与wb不合成标量；互有胜负者同处非支配层",
       ranks.get(0) == ranks.get(1) == 1 and ranks.get(3) == 1,
       {"排位": ranks, "输入": [(c.w, c.wb) for c in sim.cells]})
    记("H2 同值同序；被逐维支配者进入后一层",
       ranks.get(0) == ranks.get(3) and ranks.get(2) == 2,
       {"排位": ranks})

    sim._rank_cache = None
    sim.assign("备忘", "+=", 0.0000004, {"i": 0})
    一 = sim.cells[0].wb
    sim.assign("备忘", "+=", 0.0000004, {"i": 0})
    二 = sim.cells[0].wb
    记("H3 工作备忘不做六位取整，微小Δw连续保留",
       一 == 0.0000004 and 二 == 0.0000008,
       {"第一次": 一, "第二次": 二})

    ex = 载("gate_anchor_no_replace", "expbook.py")
    td = tempfile.mkdtemp(prefix="eva_anchor_gate_")
    原复算 = ex.锚_复算
    try:
        ex.DB = os.path.join(td, "expbook.db")
        锚 = "v1|源=源:abc|工具=具:def|产物=出:ghi|行为=类:值"
        ex.锚_复算 = lambda *a: ("FILED", {"版": 1})
        一登 = ex.锚_登记(锚, td)
        c = ex.db(); ex._锚档表(c)
        c.execute("UPDATE 锚档 SET 时间=1 WHERE 锚=?", (锚,))
        c.commit(); c.close()
        二登 = ex.锚_登记(锚, td)
        c = ex.db(); row1 = c.execute("SELECT 证据态,明细,时间 FROM 锚档 WHERE 锚=?", (锚,)).fetchone(); c.close()
        记("A1 同锚同复算幂等返回，不重写原档时间",
           一登 == 二登 and row1 == ("FILED", json.dumps({"版": 1}, ensure_ascii=False), 1),
           {"第一次": 一登, "第二次": 二登, "原档": row1})

        ex.锚_复算 = lambda *a: ("UNRESOLVED", {"版": 2})
        try:
            ex.锚_登记(锚, td)
            错误 = "未拒绝"
        except ValueError as e:
            错误 = str(e)
        c = ex.db(); row2 = c.execute("SELECT 证据态,明细,时间 FROM 锚档 WHERE 锚=?", (锚,)).fetchone(); c.close()
        记("A2 同锚复算冲突拒绝覆盖，原证据档不变",
           "拒绝覆盖" in 错误 and row2 == row1 and ex.锚_定档(锚) == "FILED",
           {"错误": 错误, "原档": row1, "冲突后": row2, "定档": ex.锚_定档(锚)})
        return 检查
    finally:
        ex.锚_复算 = 原复算
        shutil.rmtree(td, ignore_errors=True)


if __name__ == "__main__":
    try:
        结果 = main()
    except Exception as e:
        记("E0 验收异常终止", False, {"错误": "%s: %s" % (type(e).__name__, str(e)),
                                      "栈": traceback.format_exc()})
        结果 = 检查
    证据 = {"汇总": {"通过": sum(1 for x in 结果 if x["通过"]),
                       "未过": sum(1 for x in 结果 if not x["通过"]), "总数": len(结果)},
            "检查": 结果, "边界": "仅测宿主分权、备忘精度与锚档；不宣称其余老毛病已修复。"}
    名 = os.environ.get("EVA_HOST_EVIDENCE", "门一宿主分权与锚档_实测证据.json")
    with open(os.path.join(BASE, 名), "w", encoding="utf-8") as f:
        json.dump(证据, f, ensure_ascii=False, indent=2)
    print("合计 通过 %d / 未过 %d" % (证据["汇总"]["通过"], 证据["汇总"]["未过"]), flush=True)
    raise SystemExit(1 if 证据["汇总"]["未过"] else 0)
