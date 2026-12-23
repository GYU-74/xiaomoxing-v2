#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BZ 验收：场外读多维分解（并列维度，不合成总分）。"""
import importlib.util
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)


def load_host():
    spec = importlib.util.spec_from_file_location("host", os.path.join(BASE, "05_宿主解释器.py"))
    h = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h)
    return h


通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def main():
    h = load_host()
    dims = ("字", "码", "色", "声", "构")
    src02 = open(os.path.join(BASE, "02_环境源式主件.txt"), encoding="utf-8").read()
    law = next((ln for ln in src02.splitlines() if ln.startswith("律 场外读 ")), "")
    判("和字" not in law and "%97" not in law and "场外分解" in law and "场外强" in law,
       "BZ1 场外读改为场外分解/场外强，不再字节求和取模", {"law": law[:90]})

    text块 = "这是一段中文文本，用来测试字面维度分解。".encode("utf-8")
    code块 = b"def sort_rows(rows):\n    return sorted(rows, key=lambda r: r[0])\n"
    # 图块：确定性高离散字节场（非文本）
    图块 = bytes((i * 37 + 11) % 256 for i in range(64))
    # 声块：确定性高低跃变波形
    声块 = bytes(([0, 255] * 32))
    vt = h.多维分解(text块, "文")
    vc = h.多维分解(code块, "文")
    vi = h.多维分解(图块, "图")
    vs = h.多维分解(声块, "声")
    allv = [vt, vc, vi, vs]
    判(all(set(v) == set(dims) and all(0.0 <= x <= 1.0 for x in v.values()) for v in allv),
       "BZ2 五维并列、值域 0..1、无总分键",
       {"text": vt, "code": vc, "img": vi, "snd": vs})
    判(vt["字"] >= 0.5 and vc["码"] >= 0.45 and vi["色"] >= 0.5 and vs["声"] >= 0.5,
       "BZ4 文本字高/代码码高/图色高/声声高",
       {"字": vt["字"], "码": vc["码"], "色": vi["色"], "声": vs["声"]})
    判(sum(1 for k in dims if vc[k] >= 0.05) >= 2 and sum(1 for k in dims if vt[k] >= 0.05) >= 2,
       "BZ4b 同一块可并存多维（不压成单维）",
       {"code活跃": [k for k in dims if vc[k] >= 0.05], "text活跃": [k for k in dims if vt[k] >= 0.05]})
    判(h.维强(vi) == max(vi.values()) and h.维强({}) == 0.0,
       "BZ3 场外强取最强单维 max（非 sum/平均）", {"图强": h.维强(vi), "max": max(vi.values())})

    # 真跑模型：stim / react / mem_react 带维；解析律保持
    cells0 = h.load_cell_source()
    env = h.load_env_source()
    pump = h.load_pump_source(os.path.join(BASE, "03_事件泵源式.txt"))
    manifest = h.load_manifest()
    sim = h.Sim(cells0, env, pump, manifest)
    recs = []
    for _ in range(60):
        recs.append(sim.step(h.seg_at(pump, sim.ev + 1)))
    stim_ok = all(isinstance((r.get("stim") or {}).get("维"), dict)
                  and set((r["stim"]["维"]).keys()) == set(dims)
                  and (r["stim"]["强"] == h.维强(r["stim"]["维"]))
                  for r in recs)
    react_ok = all(isinstance(r.get("维"), dict) and set(r["维"].keys()) == set(dims)
                   for r in recs for r in (r.get("react") or []))
    mem_ok = all(isinstance(x.get("维"), dict) and set(x["维"].keys()) == set(dims)
                 for x in sim.mem_react)
    parse_kinds = {(r.get("stim") or {}).get("解析") for r in recs}
    判(stim_ok and (recs[-1].get("stims_left", 0) >= 0),
       "BZ3b 每拍 stim 带五维维且强=max(维)", {"拍数": len(recs)})
    判(react_ok and mem_ok and len(sim.mem_react) > 0,
       "BZ5 react 账与 mem_react 带维", {"react账": len(sim.mem_react)})
    判(parse_kinds <= {"句", "窗"} and parse_kinds,
       "BZ6a 解析律保持（文按句/图声按窗）", {"解析种类": sorted(x for x in parse_kinds if x)})

    # 旧快照无维回落旧强
    旧强 = sim._stim_强({"强": 0.73})
    sim._stim_强({"维": {"字": 0.2, "码": 0.8}})
    判(旧强 == 0.73 and sim._stim_强({"维": {"字": 0.2, "码": 0.8}}) == 0.8,
       "BZ5b 旧档无维回落旧强，新档取 max(维)",
       {"旧": 旧强, "新": sim._stim_强({"维": {"字": 0.2, "码": 0.8}})})

    # 快照/恢复续跑哈希一致
    snap = h.snapshot(sim)
    sim2 = h.Sim(cells0, env, pump, manifest)
    h.restore(sim2, snap)
    h1, h2 = [], []
    for _ in range(20):
        h1.append(sim.step(h.seg_at(pump, sim.ev + 1))["hash"])
        h2.append(sim2.step(h.seg_at(pump, sim2.ev + 1))["hash"])
    判(h1 == h2, "BZ6b 快照/恢复续跑逐拍哈希一致", {"末哈希": h1[-1][:12] if h1 else ""})

    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
