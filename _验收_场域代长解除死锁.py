#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 CU：代长解除储能天花板与闭锁比例制（零新常数）+ 600拍实测。"""
import copy
import importlib.util
import json
import os
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def _载(名, 路径):
    spec = importlib.util.spec_from_file_location(名, 路径)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    src02 = open(os.path.join(BASE, "02_环境源式主件.txt"), encoding="utf-8").read()
    src05 = open(os.path.join(BASE, "05_宿主解释器.py"), encoding="utf-8").read()

    # CU0 零新常数：只用 供.初始形储 / 代 / 权律.学习率
    判(src02.count("供.初始形储*max(1,代)") == 3
       and '> self.env["权"]["学习率"]' in src05,
       "CU0 零新常数：储能/取储按代派生，闭() 复用学习率比例",
       {"储能取储处": src02.count("供.初始形储*max(1,代)")})

    # CU3 本仓 BZ/CF 既有改动仍在（多维护 + stim 句字段）
    判("场外分解" in src02 and "句=(句文($块)" in src02,
       "CU3 保留 BZ 多维护与 CF 句字段，不覆盖本仓源式")

    host = _载("host_cu", os.path.join(BASE, "05_宿主解释器.py"))
    cells0 = host.load_cell_source()
    env = host.load_env_source()
    manifest = host.load_manifest()
    pump = host.load_pump_source(os.path.join(BASE, "03_事件泵源式.txt"))

    # CU1 老本上限随代：代2 可过 120；代1 仍 120；真转账守恒
    sim = host.Sim(cells0, env, pump, manifest)
    sim.rec = {}
    c = sim.cells[0]
    for x in sim.cells:
        x.alive = False
    c.alive = True
    sim._alive_n = 1
    sim.build_ns()
    c.gen = 2; c.nest = 120.0; c.reserve = 100.0
    sim.exec_rule("储能")
    存后 = (c.nest, c.reserve)
    c.gen = 1; c.nest = 120.0; c.reserve = 100.0
    sim.exec_rule("储能")
    代1 = (c.nest, c.reserve)
    c.gen = 2; c.nest = 50.0; c.reserve = 0.0
    sim.exec_rule("取储")
    取后 = (c.nest, c.reserve)
    判(abs(存后[0] - 125.0) < 1e-9 and abs(存后[1] - 95.0) < 1e-9
       and abs(代1[0] - 120.0) < 1e-9 and abs(代1[1] - 100.0) < 1e-9
       and abs(取后[1] - 12.0) < 1e-9 and abs(取后[0] - 38.0) < 1e-9,
       "CU1 老本上限随代：代2 过 120、代1 仍 120、取储按代上限且转账守恒",
       {"代2存": 存后, "代1存": 代1, "代2取": 取后})

    # CU2 闭() 比例制：30 胞 1 满不闭，2 满（2/30>0.05）闭
    for x in sim.cells:
        x.alive = True; x.reserve = 0.0
    base = sim.cells[0]
    while len(sim.cells) < 30:
        cc = copy.deepcopy(base)
        cc.i = len(sim.cells)
        sim.cells.append(cc)
    for x in sim.cells:
        x.alive = True; x.reserve = 0.0
    sim._alive_n = 30
    sim.build_ns()
    sim.cells[0].reserve = 120.0
    一满 = sim._funcs["闭"]()
    sim.cells[1].reserve = 120.0
    二满 = sim._funcs["闭"]()
    判((not 一满) and bool(二满),
       "CU2 闭() 比例制：少数满不闭，满储占比超学习率才闭",
       {"1/30": 一满, "2/30": 二满})

    # CU4 600 拍实测（本仓现有榜样材料，同种子同料）
    pump["段"][0]["事件"] = 600
    sim2 = host.Sim(cells0, env, pump, manifest)
    闭们 = []
    老本max = 储max = 最大活胞 = 0
    反应 = 0
    t0 = time.time()
    while sim2.ev < 600:
        rec = sim2.step(host.seg_at(pump, sim2.ev + 1))
        if sim2._funcs["闭"]():
            闭们.append(sim2.ev)
        alive = [c for c in sim2.cells if c.alive]
        最大活胞 = max(最大活胞, len(alive))
        if alive:
            老本max = max(老本max, max(c.nest for c in alive))
            储max = max(储max, max(c.reserve for c in alive))
        反应 += len(rec.get("react", []))
    末活 = sum(1 for c in sim2.cells if c.alive)
    摘 = {"拍": sim2.ev, "闭拍": len(闭们), "首闭": 闭们[0] if 闭们 else None,
          "末活胞": 末活, "最大活胞": 最大活胞,
          "老本max": round(老本max, 2), "储max": round(储max, 2),
          "总胞": len(sim2.cells), "反应": 反应, "耗秒": round(time.time() - t0, 1)}
    判(sim2.ev == 600 and 末活 > 0,
       "CU4 600拍实测完成（改前/改后见判据回执）", 摘)

    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
