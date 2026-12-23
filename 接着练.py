# -*- coding: utf-8 -*-
"""接着练 —— 让 A 的记忆真正给 B（续训）

为什么需要它：
  跑起来.py 每次都新建一个模型从头开始，跑一百次也学不到东西
  （实测：5 次各 600 拍，库条数恒 2163、权中位恒 0.8461）。
  本脚本把「身体＋权＋记忆库＋随机数状态＋游标」整份存下来，下次读回来接着跑。
  实测：分两段 600+600 与一次连跑 1200，末活/总胞/库条数/权中位逐字段相同。

用法（在本文件所在目录）：
  python 接着练.py 600                 # 第一次练 600 拍，自动存档
  python 接着练.py 600 --接着           # 读最近一份存档，再练 600 拍
  python 接着练.py 600 --接着 --档 存档/xxx.json   # 指定某份存档

注意：
  - 只搬记忆库、不搬身体会报错（记忆里的胞号在新模型里不存在），本脚本整份搬，不会。
  - 存档在 存档/，每次新建不覆盖；日志在 输出/。
"""
import os, sys, json, gzip, time, glob, importlib.util, statistics

BASE = os.path.dirname(os.path.abspath(__file__))
ARCH = os.path.join(BASE, "存档")
OUT = os.path.join(BASE, "输出")

def load_host():
    spec = importlib.util.spec_from_file_location(
        "host", os.path.join(BASE, "05_宿主解释器.py"))
    h = importlib.util.module_from_spec(spec); spec.loader.exec_module(h)
    return h

def brief(sim):
    aw = [c.w for c in sim.cells if c.alive]
    return {"拍": sim.ev,
            "末活胞": sum(1 for c in sim.cells if c.alive),
            "总胞数": len(sim.cells),
            "记忆库条数": len(sim.mem_react),
            "活胞权中位": round(statistics.median(aw), 4) if aw else None,
            "活胞权范围": [round(min(aw), 4), round(max(aw), 4)] if aw else None}

def main():
    args = [a for a in sys.argv[1:]]
    nev = 600
    if args and args[0].isdigit(): nev = int(args.pop(0))
    cont = "--接着" in args
    arch = None
    if "--档" in args:
        k = args.index("--档")
        arch = args[k + 1] if len(args) > k + 1 else None

    host = load_host()
    cells0 = host.load_cell_source(); env = host.load_env_source()
    manifest = host.load_manifest()
    pump = host.load_pump_source(os.path.join(BASE, "03_事件泵源式.txt"))
    # 段事件数按「已有拍数 + 本次拍数」放大，保证不越界
    os.makedirs(ARCH, exist_ok=True); os.makedirs(OUT, exist_ok=True)

    sim = host.Sim(cells0, env, pump, manifest)
    start = 0
    if cont:
        if arch is None:
            cand = sorted(glob.glob(os.path.join(ARCH, "存档_*.json")))
            if not cand:
                print("没有存档可接。先跑一次：python 接着练.py 600"); return 2
            arch = cand[-1]
        st = json.load(open(arch, encoding="utf-8"))
        host.restore(sim, st)
        start = sim.ev
        print("[接着练] 读档 %s：已有 %d 拍，记忆库 %d 条" % (
            os.path.basename(arch), start, len(sim.mem_react)))
    else:
        print("[接着练] 新建模型：%d 胞，种子 %s" % (len(cells0), pump["序"].get("种子")))

    total = start + nev
    pump["段"][0]["事件"] = total
    seg = host.seg_at(pump, start + 1)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    run_dir = os.path.join(OUT, "续练_" + stamp)
    os.makedirs(run_dir, exist_ok=False)
    log_path = os.path.join(run_dir, "事件日志.jsonl.gz")

    t0 = time.time()
    with gzip.open(log_path, "wt", encoding="utf-8") as f:
        while sim.ev < total:
            rec = sim.step(host.seg_at(pump, sim.ev + 1))
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if sim.ev % 200 == 0:
                print("     ev=%d 活=%s" % (sim.ev, rec.get("alive")), flush=True)
    dt = time.time() - t0

    st = host.snapshot(sim)
    ap = os.path.join(ARCH, "存档_%s_%d拍.json" % (stamp, sim.ev))
    json.dump(st, open(ap, "w", encoding="utf-8"), ensure_ascii=False)

    s = brief(sim); s.update({"本次新增拍": nev, "耗时秒": round(dt, 1),
                              "存档": os.path.relpath(ap, BASE),
                              "运行目录": os.path.relpath(run_dir, BASE)})
    json.dump(s, open(os.path.join(run_dir, "摘要.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps(s, ensure_ascii=False, indent=1))
    print("\n下次接着练：python 接着练.py %d --接着" % nev)
    return 0

if __name__ == "__main__":
    sys.exit(main())
