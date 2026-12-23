# -*- coding: utf-8 -*-
"""音符生成器：把一次运行的事件日志，逐拍总结成音符。

口径（用户 2026-11-29）：
  「音符就是你们每次运行的状态总结出来的」

即：音符不是预设的乐谱，也不是事后人工配的 BGM，
    而是**这一跑自己的状态**逐拍映射出来的东西。
    换一个种子、换一次运行 → 音符必然不同；同一日志重跑 → 音符逐音相同。

映射只读日志已有字段，不引入任何框架外常数、不改模型、不碰源式：
  声部        ← 该拍被吃下的刺激模态（图/声/文）。三种模态=三个声部，并列，不合成总分。
  音高        ← 该声部本拍反应次数在本段内的相对位阶（0..1 → 音阶级数）
  力度        ← stim.强（0..1，原值，不缩放）
  装饰        ← react.符：'1'=上邻音，'0'=下邻音（这是式身自己判出来的符，不是人给的）
  音长        ← 一拍固定（时钟恒一格）
  不协和度    ← 该拍 solve_neg/solve_n（负解值占比）→ 音程张力
  休止        ← 该拍该声部无反应

用法：
  python3 yinfu.py <log.jsonl.gz> <out_prefix>
产物：
  <prefix>.notes.json   逐音结构化记录（可复查、可对账）
  <prefix>.mid          General MIDI，三声部，可直接播
  <prefix>.score.txt    人读的五线谱式摘要（每 40 拍一行）
"""
import sys, os, json, gzip, collections

# --- 音阶：五声音阶，无半音，避免人为的"好听/难听"判断 ---
SCALE = [0, 2, 4, 7, 9]            # 宫商角徵羽
BASE_PITCH = {"图": 72, "声": 60, "文": 48}   # 三声部各自基音，C5 / C4 / C3
DEFAULT_MOD = "文"

def pitch_of(mod, level, octave_up=0):
    """level: 0..1 → 五声音阶级数（跨两个八度）"""
    base = BASE_PITCH.get(mod, 48)
    steps = int(round(level * 9))          # 0..9 级
    oct_, idx = divmod(steps, 5)
    return base + 12 * (oct_ + octave_up) + SCALE[idx]

def load(path):
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                rows.append(json.loads(ln))
    return rows

def summarize(rows):
    """逐拍总结：每拍每个声部一条音，声部=本拍被吃下的模态。"""
    # 先统计每声部全段反应次数，用来定相对位阶（段内归一，非固定阈值）
    per_mod_counts = []
    for r in rows:
        c = collections.Counter()
        for x in r.get("react", []):
            c[x.get("模", "") or DEFAULT_MOD] += 1
        per_mod_counts.append(c)
    maxima = collections.Counter()
    for c in per_mod_counts:
        for k, v in c.items():
            maxima[k] = max(maxima[k], v)

    notes = []
    for r, c in zip(rows, per_mod_counts):
        ev = r.get("ev")
        stim = r.get("stim") or {}
        strength = float(stim.get("强", 0.0))
        mod_stim = stim.get("模态", "") or DEFAULT_MOD
        n = r.get("solve_n") or 0
        neg = r.get("solve_neg") or 0
        tension = round(neg / n, 4) if n else 0.0
        alive = r.get("alive")
        # 无反应 → 该拍休止（有事件但没被吃下，就是沉默，沉默不作反对）
        if not c:
            notes.append({"ev": ev, "声部": mod_stim, "休": True,
                          "力度": round(strength, 4), "活": alive, "张力": tension})
            continue
        for mod, cnt in sorted(c.items()):
            mx = maxima[mod] or 1
            lvl = cnt / mx                      # 段内相对位阶 0..1
            flags = [x.get("符") for x in r.get("react", [])
                     if (x.get("模", "") or DEFAULT_MOD) == mod]
            up = sum(1 for f in flags if f == "1") - sum(1 for f in flags if f == "0")
            notes.append({
                "ev": ev, "声部": mod, "休": False,
                "音高": pitch_of(mod, lvl, 1 if up > 0 else 0),
                "位阶": round(lvl, 4), "次": cnt,
                "符上": sum(1 for f in flags if f == "1"),
                "符下": sum(1 for f in flags if f == "0"),
                "力度": round(strength, 4), "活": alive, "张力": tension,
            })
    return notes

# ---------------- 手写 MIDI（不依赖任何库） ----------------
def vlq(n):
    out = [n & 0x7F]; n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80); n >>= 7
    return bytes(reversed(out))

def write_midi(notes, path, tpq=96, tempo=600000):
    CH = {"图": 0, "声": 1, "文": 2}
    evs = collections.defaultdict(list)   # tick -> [(order, bytes)]
    order = 0
    # 拍号：每事件 = 1/4 拍（4 事件 = 1 拍），时钟恒一格
    step = tpq // 4
    for nt in notes:
        if nt["休"]:
            continue
        ch = CH.get(nt["声部"], 2)
        t0 = nt["ev"] * step
        dur = max(step // 2, 8)
        vel = max(1, min(127, int(round(nt["力度"] * 127))))
        evs[t0].append((order, bytes([0x90 | ch, nt["音高"], vel]))); order += 1
        evs[t0 + dur].append((order, bytes([0x80 | ch, nt["音高"], 0]))); order += 1
    track = bytearray()
    for t in sorted(evs):
        track += vlq(t - (getattr(write_midi, "_last", 0)))
        write_midi._last = t
        for _, b in sorted(evs[t]):
            track += b
    write_midi._last = 0

    def chunk(tag, data):
        return tag + len(data).to_bytes(4, "big") + data

    head = chunk(b"MThd", (0).to_bytes(2, "big") + (1).to_bytes(2, "big")
                 + tpq.to_bytes(2, "big"))
    tdata = bytearray()
    tdata += b"\x00\xff\x51\x03" + (tempo & 0xFFFFFF).to_bytes(3, "big")
    tdata += b"\x00\xff\x58\x04\x04\x02\x18\x08"
    tdata += bytes(track) + b"\x00\xff\x2f\x00"
    open(path, "wb").write(head + chunk(b"MTrk", bytes(tdata)))

def write_score(notes, path, rows, per=40):
    by_ev = collections.defaultdict(list)
    for nt in notes:
        by_ev[nt["ev"]].append(nt)
    idx = {i + 1: r for i, r in enumerate(rows)}
    L = []
    L.append("音符谱（每次运行的状态总结）")
    L.append("声部：图=C5 / 声=C4 / 文=C3；音高=段内相对位阶；力度=刺激强；↑↓=式身自判符净向")
    L.append("")
    for start in range(1, len(rows) + 1, per):
        end = min(start + per, len(rows) + 1)
        r0, r1 = idx.get(start, {}), idx.get(end - 1, {})
        L.append("ev %4d-%4d  活 %s→%s  张力 %s→%s" % (
            start, end - 1, r0.get("alive"), r1.get("alive"),
            round((r0.get("solve_neg") or 0) / max(1, r0.get("solve_n") or 1), 2),
            round((r1.get("solve_neg") or 0) / max(1, r1.get("solve_n") or 1), 2)))
        line = {"图": [], "声": [], "文": []}
        for ev in range(start, end):
            for nt in by_ev.get(ev, []):
                if nt["休"]:
                    line[nt["声部"]].append("·")
                else:
                    line[nt["声部"]].append("↑" if nt["符上"] > nt["符下"] else
                                            ("↓" if nt["符下"] > nt["符上"] else "="))
        for m in ("图", "声", "文"):
            L.append("  %s %s" % (m, "".join(line[m]) if line[m] else "(无)"))
        L.append("")
    open(path, "w", encoding="utf-8").write("\n".join(L))

def main():
    log, prefix = sys.argv[1], sys.argv[2]
    rows = load(log)
    notes = summarize(rows)
    json.dump(notes, open(prefix + ".notes.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    write_midi(notes, prefix + ".mid")
    write_score(notes, prefix + ".score.txt", rows)
    # 对账数字
    sung = [n for n in notes if not n["休"]]
    bym = collections.Counter(n["声部"] for n in sung)
    print(json.dumps({
        "拍数": len(rows), "音符数": len(sung), "休止数": len(notes) - len(sung),
        "各声部音符": dict(bym),
        "音高范围": [min(n["音高"] for n in sung), max(n["音高"] for n in sung)] if sung else None,
        "力度范围": [min(n["力度"] for n in sung), max(n["力度"] for n in sung)] if sung else None,
    }, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
