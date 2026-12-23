# -*- coding: utf-8 -*-
"""小模型 本地版 v1 —— 一键跑

用法（在本文件所在目录）：
    python3 跑起来.py              # 跑 1200 拍，默认
    python3 跑起来.py 3000         # 跑 3000 拍

会做三件事：
 1. 跑主模型（v88 骨架：缓冲层 WeightBuffer + 记忆库 mem_react）
 2. 把这次运行的状态逐拍总结成音符（MIDI，可直接播）
 3. 打印一份对账摘要

只需要 Python 3.6+，不装任何第三方库。
产物全部落在 输出/ 目录，不覆盖旧跑。
"""
import os, sys, json, gzip, time, importlib.util, subprocess

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "输出")

def load_host():
    spec = importlib.util.spec_from_file_location(
        "host", os.path.join(BASE, "05_宿主解释器.py"))
    host = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(host)
    return host

def main():
    nev = int(sys.argv[1]) if len(sys.argv) > 1 else 1200
    os.makedirs(OUT, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    run_dir = os.path.join(OUT, "运行_" + stamp)
    os.makedirs(run_dir, exist_ok=False)

    host = load_host()
    cells0 = host.load_cell_source()
    env = host.load_env_source()
    manifest = host.load_manifest()
    pump = host.load_pump_source(os.path.join(BASE, "03_事件泵源式.txt"))
    pump["段"][0]["事件"] = nev

    print("[1/3] 加载完成：胞 %d 个，榜样 %d 件，种子 %s" % (
        len(cells0), len(manifest), pump["序"].get("种子")))
    sim = host.Sim(cells0, env, pump, manifest)
    total = sum(s["事件"] for s in pump["段"])

    log_path = os.path.join(run_dir, "事件日志.jsonl.gz")
    n_react = n_fuse = n_pick = n_gui = n_dec = 0
    t0 = time.time()
    with gzip.open(log_path, "wt", encoding="utf-8") as f:
        while sim.ev < total:
            rec = sim.step(host.seg_at(pump, sim.ev + 1))
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n_react += len(rec.get("react", []))
            n_fuse += len(rec.get("fuse", []))
            n_pick += sum(1 for p in rec.get("pick", []) if p.get("量", 0) > 0)
            n_gui += len(rec.get("归I", []))
            n_dec += len(rec.get("分解", []))
            if sim.ev % 200 == 0:
                print("     ev=%d  活=%s" % (sim.ev, rec.get("alive")), flush=True)
    dt = time.time() - t0

    print("[2/3] 生成音符…")
    midi_prefix = os.path.join(run_dir, "音符")
    r = subprocess.run([sys.executable, os.path.join(BASE, "yinfu.py"),
                        log_path, midi_prefix], capture_output=True, text=True)
    note_summary = {}
    if r.returncode == 0:
        try:
            note_summary = json.loads(r.stdout)
        except Exception:
            note_summary = {"原始输出": r.stdout[-500:]}
    else:
        note_summary = {"失败": r.stderr[-800:]}

    alive_w = [c.w for c in sim.cells if c.alive]
    summary = {
        "运行目录": os.path.relpath(run_dir, BASE),
        "事件数": sim.ev,
        "耗时秒": round(dt, 1),
        "末活胞": sum(1 for c in sim.cells if c.alive),
        "总胞数": len(sim.cells),
        "反应次数": n_react,
        "相接次数": n_fuse,
        "拾碎次数": n_pick,
        "分解次数": n_dec,
        "归I次数": n_gui,
        "活胞权中位": round(sorted(alive_w)[len(alive_w)//2], 4) if alive_w else None,
        "活胞权范围": [round(min(alive_w), 4), round(max(alive_w), 4)] if alive_w else None,
        "音符": note_summary,
    }
    json.dump(summary, open(os.path.join(run_dir, "摘要.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    print("[3/3] 完成。")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("\n产物在：" + run_dir)
    print("  事件日志.jsonl.gz  —— 逐拍全部状态（记忆库实物）")
    print("  音符.mid           —— 这次运行的状态总结，双击可播")
    print("  音符.notes.json    —— 逐音结构化记录（可对账）")
    print("  音符.score.txt     —— 人读谱面")
    print("  摘要.json          —— 上面这些数字")

if __name__ == "__main__":
    main()
