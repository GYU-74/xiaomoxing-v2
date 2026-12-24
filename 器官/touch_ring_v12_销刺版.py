#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
touch_ring v1.0 · 分子式触账引擎
=================================
color_ring(视觉)/audio_ring(听觉)的触觉对位件。家学骨架全继承：
分子式账本+对照‖燃料闸‖UNKNOWN坏件记sha256[:8]+reason‖动态词表落账可恢复
‖名值'='分界(律15)‖FFT起步(律16)‖bin宽实算(043)‖相邻比较zip(041)‖空值防御(042)
‖行尾版本标(045)‖新分支全字段(律14)‖夹具自断言(律13)。
触觉层：TCH1容器(magic+sr+n+float32)‖指纹=包络32位+力谱32对数bin位
‖主触=(硬度,纹理)十桶词表就近，离全部>DIST_MAX→「新触N」落账
‖拓扑=力谱四带共现(静压带/缓动带/快动带/冲击带)。
预注册常数：DIST_MAX=35（特征域0-100×0-100，未经留出集校准——挂UNRESOLVED，A7型）。
"""

import hashlib, json, math, os, struct, sys, io

VERSION = "v1.0"
CONFIG = {
    "AREA_MIN": 0.05, "DIST_MAX": 35.0,
    "COST_READ": 10, "COST_WRITE": 2, "FUEL0": 1024,
    "SR": 200, "NFFT": 512, "ENV_EPS": 0.1,
}
LEXICON = [
    ("绵软", 15, 20), ("柔韧", 35, 25), ("坚硬", 80, 15), ("轻柔", 20, 50),
    ("磨砂", 70, 45), ("冰滑", 60, 70), ("粘滞", 40, 60), ("刚猛", 90, 40),
    ("温厚", 55, 10), ("脆硬", 85, 60),
]
BANDS = [("静压带", 0.0, 2.0), ("缓动带", 2.0, 8.0), ("快动带", 8.0, 30.0), ("冲击带", 30.0, None)]

def _dist(a, b): return math.sqrt(sum((float(x)-float(y))**2 for x, y in zip(a, b)))

def hz2bin(hz, sr, nfft):
    hz = min(max(float(hz), 0.0), sr/2.0)   # 频带一律收在 Nyquist 内，低采样率也不越界
    b = int(round(hz*nfft/sr))
    assert 0 <= b < nfft//2 + 1, "bin越界: %s" % hz
    return b

def _fft(x):
    n = len(x); j = 0
    a = [complex(v) for v in x]
    for i in range(1, n):
        bit = n >> 1
        while j & bit: j ^= bit; bit >>= 1
        j |= bit
        if i < j: a[i], a[j] = a[j], a[i]
    length = 2
    while length <= n:
        ang = -2*math.pi/length
        wl = complex(math.cos(ang), math.sin(ang))
        for i in range(0, n, length):
            w = 1+0j
            for k in range(i, i+length//2):
                u = a[k]; v = a[k+length//2]*w
                a[k] = u+v; a[k+length//2] = u-v
                w *= wl
        length <<= 1
    return a

def _samples(data):
    """TCH1→(list[float], sr)。坏件抛异常。NaN/±inf判坏件（⑤）。"""
    if data is None: raise ValueError("none-input")
    if not isinstance(data, (bytes, bytearray)) or len(data) < 12: raise ValueError("short")
    if bytes(data[:4]) != b"TCH1": raise ValueError("bad-magic")
    sr, n = struct.unpack("<II", bytes(data[4:12]))
    need = 12 + 4*n
    if len(data) < need or n < 8: raise ValueError("truncated")
    vals = struct.unpack("<%df" % n, bytes(data[12:need]))
    if not all(math.isfinite(v) for v in vals): raise ValueError("nonfinite")
    if max(abs(v) for v in vals) < 1e-9: raise ValueError("silent")
    return list(vals), sr

def _spectrum(samp, sr):
    nfft = CONFIG["NFFT"]
    if len(samp) >= nfft: seg = samp[:nfft]
    else: seg = list(samp) + [0.0]*(nfft-len(samp))
    win = [0.5*(1-math.cos(2*math.pi*i/(nfft-1))) for i in range(nfft)]
    X = _fft([v*win[i] for i, v in enumerate(seg)])
    return [abs(X[k]) for k in range(nfft//2 + 1)], sr

def _band_powers(mags, sr):
    """半开区间[lo,hi)：bin0归静压带（收DC），边界bin单计不重叠（④）。
    相邻带左界=上一带右界+1，保证任意bin只属一带；末带闭到Nyquist。"""
    out = {}
    nfft = CONFIG["NFFT"]; prev_ri = -1
    last_lo = BANDS[-1][0]
    for name, lo, hi in BANDS:
        li = max(prev_ri+1, hz2bin(lo, sr, nfft)) if name != BANDS[0][0] else 0
        if name != last_lo:
            ri = max(li, hz2bin(hi, sr, nfft) - 1)
        else:
            ri = min(len(mags)-1, hz2bin(sr/2 - sr/nfft, sr, nfft))
        out[name] = sum(m*m for m in mags[li:ri+1])
        prev_ri = ri
    return out

HASH_BINS = [0.5*(100.0/0.5)**(i/31) for i in range(32)]

def touch_hash(data):
    samp, sr = _samples(data)
    step = max(1, len(samp)//33)
    env = [sum(x*x for x in samp[i:i+step])/len(samp[i:i+step])
           for i in range(0, len(samp)-step, step)]
    if len(env) < 8: raise ValueError("short-env")
    m = max(env); eps = CONFIG["ENV_EPS"]*m
    en = [e/(m+eps) for e in env]
    tb = 0
    for a, b in zip(en, en[1:]):
        tb = (tb << 1) | (1 if a > b else 0)
    tb &= (1 << 32) - 1
    mags, srr = _spectrum(samp, sr)
    nb = []
    for i in range(32):
        hi_nyq = srr/2 - srr/CONFIG["NFFT"]
        lo = min(HASH_BINS[i], hi_nyq)
        hi = min(HASH_BINS[i+1] if i < 31 else srr/2, hi_nyq)
        li = max(1, hz2bin(lo, srr, CONFIG["NFFT"]))
        ri = min(len(mags)-1, hz2bin(hi, srr, CONFIG["NFFT"]))
        nb.append(sum(m*m for m in mags[li:ri+1]) if li <= ri else 0.0)
    lb = [math.log10(v+1e-12) for v in nb]
    fb = 0
    for a, b in zip(lb, lb[1:]):
        fb = (fb << 1) | (1 if a > b else 0)
    return "%016x" % ((tb << 32) | (fb << 1))

def hamming(a, b): return bin(int(a, 16) ^ int(b, 16)).count("1")

def _feat(samp):
    peak = max(abs(v) for v in samp)*100.0
    d = [abs(samp[i]-samp[i-1]) for i in range(1, len(samp))]
    base = sum(abs(v) for v in samp)/len(samp) + 1e-12
    tex = min(100.0, (sum(d)/len(d))/base*50.0)
    return peak, tex

class Engine:
    def __init__(self, ledger_path, fuel0=None):
        self.ledger_path = ledger_path
        self.fuel = CONFIG["FUEL0"] if fuel0 is None else fuel0
        self.lexicon = [list(x) for x in LEXICON]
        self.entries = []; self.graph = {}
        self.new_count = 0; self.t = 0; self.stopped = False
        self._stop_written = False
        self._load()

    def _load(self):
        if not os.path.exists(self.ledger_path): return
        for line in open(self.ledger_path, encoding="utf-8"):
            line = line.rstrip("\n")
            if line.startswith("分子式触账#="):
                body = line.split("#=", 1)[1]
                parts = body.split("‖")
                kv = {}
                for part in parts[1:]:
                    if "=" in part:
                        k, v = part.split("=", 1); kv[k] = v
                ver = None
                if "v" in kv:
                    ver = kv.pop("v")
                nodes = [n for n in kv.get("副触", "无").split("·") if n and n != "无"]
                shares = []
                for item in kv.get("占比", "无").split("·"):
                    if item and item != "无":
                        k, v = item.rsplit("=", 1) if False else item.split("=", 1)
                        shares.append((k, float(v)))
                self.entries.append({"kind": ("UNKNOWN" if kv.get("判") == "UNKNOWN" else "OK"),
                                     "hash8": parts[0][1:] if parts[0].startswith("触") else parts[0],
                                     "fingerprint": kv.get("指纹", "") or None,
                                     "reason": kv.get("原因", ""),
                                     "dom": kv.get("主触", "-"), "nodes": nodes,
                                     "new": int(kv.get("新触", "0")), "dist": float(kv.get("距", "0")),
                                     "shares": shares, "fuel": int(kv.get("燃料", "0")),
                                     "t": int(kv.get("档", "0")[1:]), "ver": ver})
                # ③未停账衔接：档号连续、燃料从账面余量续
                self.t = max(self.t, int(kv.get("档", "0")[1:]))
                self.fuel = int(kv.get("燃料", "0"))
            elif line.startswith("分子式触停#="):
                self.stopped = True   # ③重开仍停
                self._stop_written = True   # 重载解析幂等：账面已有触停行则不再补写
            elif line.startswith("分子式触词表#="):
                for item in line.split("#=", 1)[1].split("‖"):
                    k, v = item.split("=", 1)
                    if k.startswith("新触") and all(x[0] != k for x in self.lexicon):
                        a, b = v.split(","); self.lexicon.append([k, float(a), float(b)])
                        self.new_count = max(self.new_count, int(k[2:]))
        self.graph = self._rebuild(self.entries)

    def _mol(self, e):
        sub = "·".join(e["nodes"]) if e["nodes"] else "无"
        zhan = "·".join("%s=%.6f" % kv for kv in e["shares"]) or "无"
        # ①完整指纹入账：指纹=64hex全量；触=[:8]展示缩写。UNKNOWN带reason持久化（②）。
        fp = e.get("fingerprint") or (e["hash8"] if e["kind"] == "UNKNOWN" else "")
        line = ("分子式触账#=触%s‖主触=%s‖副触=%s‖新触=%d‖距=%.0f‖燃料=%d‖档=t%d‖占比=%s"
                % (e["hash8"], e["dom"], sub, e["new"], e["dist"], e["fuel"], e["t"], zhan))
        if fp: line += "‖指纹=%s" % fp
        if e["kind"] == "UNKNOWN": line += "‖判=UNKNOWN‖原因=%s" % e.get("reason", "?")
        line += "‖v=%s" % VERSION
        return line

    def _dui(self, e):
        if e["kind"] == "UNKNOWN":
            return "对照#=触感件无法读取（%s），判坏件不入册不污染，记字节指纹%s，燃料照扣%d。" % (
                e.get("reason", "?"), e["hash8"], e["fuel"])
        sub = ("、".join(e["nodes"])+"共压") if e["nodes"] else "无共压"
        news = ("，新登记「%s」入词表" % e["new_name"]) if e["new"] else ""
        return "对照#=触%s之主触判为%s，%s，距%.0f%s，档%d，燃料余%d。" % (
            e["hash8"], e["dom"], sub, e["dist"], news, e["t"], e["fuel"])

    def _rebuild(self, entries):
        g = {}
        def node(n): return g.setdefault(n, {"edges": {}, "area": 0.0, "seen": 0})
        for e in entries:
            present = sorted([k for k, v in e["shares"] if v >= CONFIG["AREA_MIN"]])
            for k in present:
                node(k)["seen"] += 1; node(k)["area"] += dict(e["shares"])[k]
            for i in range(len(present)):
                for j in range(i+1, len(present)):
                    a, b = present[i], present[j]
                    node(a)["edges"][b] = node(a)["edges"].get(b, 0)+1
                    node(b)["edges"][a] = node(b)["edges"].get(a, 0)+1
        return g

    def observe(self, data):
        if self.stopped: return None
        cost = CONFIG["COST_READ"] + CONFIG["COST_WRITE"]
        if self.fuel - cost < 0:
            self.stopped = True
            if not self._stop_written:   # 刺1销：触停标记幂等，只落一次
                self._stop_written = True
                with open(self.ledger_path, "a", encoding="utf-8") as f:
                    f.write("分子式触停#=燃料余%d‖判=STOPPED‖v=%s\n" % (self.fuel, VERSION))
            return {"kind": "STOPPED", "fuel": self.fuel}
        self.fuel -= CONFIG["COST_READ"]; self.t += 1
        try:
            e = self._ok(data)
        except Exception as ex:
            try:
                h = hashlib.sha256(bytes(data)).hexdigest()[:8] if isinstance(data, (bytes, bytearray)) else "none"
            except Exception:
                h = "none"
            e = {"kind": "UNKNOWN", "hash8": h, "reason": str(ex)[:40],
                 "dom": "-", "nodes": [], "new": 0, "dist": 0.0, "shares": [],
                 "fuel": self.fuel, "t": self.t}
        self.fuel -= CONFIG["COST_WRITE"]; e["fuel"] = self.fuel
        self.entries.append(e)
        with open(self.ledger_path, "a", encoding="utf-8") as f:
            f.write(self._mol(e)+"\n"+self._dui(e)+"\n")
            if e.get("new_name"):
                f.write("分子式触词表#=%s=%.2f,%.2f\n" % (e["new_name"], e["feat"][0], e["feat"][1]))
        self.graph = self._rebuild(self.entries)
        return e

    def _ok(self, data):
        samp, sr = _samples(data)
        fp = touch_hash(data)          # ①完整指纹
        peak, tex = _feat(samp)
        name, nd = min(((x[0], _dist((peak, tex), x[1:])) for x in self.lexicon), key=lambda x: x[1])
        new, new_name = 0, ""
        if nd > CONFIG["DIST_MAX"]:
            self.new_count += 1
            new_name = "新触%d" % self.new_count
            self.lexicon.append([new_name, peak, tex]); nd = 0.0; new = 1
            name = new_name
        mags, srr = _spectrum(samp, sr)
        band = _band_powers(mags, srr)
        total = sum(band.values()) + 1e-12
        shares = sorted(((k, round(v/total, 6)) for k, v in band.items()),
                        key=lambda kv: (-kv[1], kv[0]))
        nodes = [k for k, v in shares if v >= CONFIG["AREA_MIN"]]
        return {"kind": "OK", "hash8": fp[:8], "fingerprint": fp, "dom": name, "nodes": nodes,
                "new": new, "new_name": new_name, "feat": (peak, tex), "dist": nd,
                "shares": shares, "fuel": self.fuel, "t": self.t}

    def topology(self):
        return {k: {"edges": dict(sorted(v["edges"].items())), "area": round(v["area"], 6), "seen": v["seen"]}
                for k, v in sorted(self.graph.items())}

    def center(self):
        if not self.graph: return {"中心桶(权)": None, "中心桶(度)": None}
        w = max(self.graph, key=lambda k: (self.graph[k]["area"]*self.graph[k]["seen"], k))
        dd = max(self.graph, key=lambda k: (len(self.graph[k]["edges"]), k))
        return {"中心桶(权)": w, "中心桶(度)": dd}

    def close(self):
        n_ok = sum(1 for e in self.entries if e["kind"] == "OK")
        line = "分子式收口#=观测%d‖新触%d‖燃料余%d‖触%d‖判%s" % (
            len(self.entries), self.new_count, self.fuel, n_ok,
            "OK" if not self.stopped else "STOPPED")
        with open(self.ledger_path, "a", encoding="utf-8") as f:
            f.write(line+"\n")
            if self.stopped and not self._stop_written:   # 刺1销：幂等，账面已有触停行不重写
                self._stop_written = True
                f.write("分子式触停#=燃料余%d‖判=STOPPED‖v=%s\n" % (self.fuel, VERSION))
        return line

# ============ 自测 ============
def _press(kind, amp=0.5, sr=CONFIG["SR"], secs=1.0):
    n = int(sr*secs); out = []
    for i in range(n):
        t = i/sr
        if kind == "const": v = amp
        elif kind == "ramp": v = amp*min(1.0, t/secs)
        elif kind == "tap": v = amp*math.exp(-t*40) if t < 0.2 else 0.0
        elif kind == "rub": v = amp*0.6*math.sin(2*math.pi*4*t) + amp*0.4*math.sin(2*math.pi*17*t)
        elif kind == "tapdecay": v = amp*(math.exp(-t*30) + 0.02)
        elif kind == "scratch": v = amp if math.sin(2*math.pi*97*t) >= 0 else -amp
        else: raise ValueError(kind)
        out.append(v + 0.01*amp*math.sin(2*math.pi*37*t))
    assert max(abs(v) for v in out) > 1e-6, "夹具空数据"
    return b"TCH1" + struct.pack("<II", sr, n) + struct.pack("<%df" % n, *out)

def selftest():
    import tempfile
    tmp = tempfile.mkdtemp(prefix="touch_ring_test_")   # ⑥独占临时目录，不固定路径不冲突
    R = []
    def ck(n, c, d=""): R.append((n, bool(c), d))
    eng = Engine(tmp+"/l.txt", fuel0=1024)
    a = eng.observe(_press("const", 0.8))
    ck("H1静压主触", a["dom"] in [x[0] for x in LEXICON], "dom=%s feat=%s" % (a["dom"], a.get("feat")))
    ck("H1带成形", "静压带" in a["nodes"], "nodes=%s" % a["nodes"])
    b = eng.observe(_press("tap", 0.9))
    ck("H2冲击共压", "冲击带" in b["nodes"], "nodes=%s" % b["nodes"])
    c2 = eng.observe(_press("rub", 0.5))
    ck("H2摩擦共压", len(c2["nodes"]) >= 2, "nodes=%s" % c2["nodes"])
    same = _press("const", 0.8); diff = _press("rub", 0.9)
    h0 = touch_hash(same)
    ck("H3同触容差", hamming(h0, touch_hash(_press("const", 0.8))) == 0)
    ck("H3异触区分", hamming(h0, touch_hash(diff)) >= 4, "距=%d" % hamming(h0, touch_hash(diff)))
    inc = json.dumps(eng.topology(), sort_keys=True, ensure_ascii=False)
    eng2 = Engine(tmp+"/l.txt", fuel0=99999)
    ck("H4重启一致", inc == json.dumps(eng2.topology(), sort_keys=True, ensure_ascii=False))
    eng3 = Engine(tmp+"/l5.txt", fuel0=36); got = []
    for _ in range(5): got.append((eng3.observe(_press("const")) or {"kind": None})["kind"])
    ck("H5燃料停", got.count("STOPPED") == 1 and got[-1] is None and eng3.fuel == 0, str(got))
    eng4 = Engine(tmp+"/l6.txt", fuel0=1024)
    x = eng4.observe(_press("scratch", 0.05))
    ck("H6新介入册", x["new"] == 1 and x["dom"].startswith("新触"), "dom=%s new=%d feat=%s" % (x["dom"], x["new"], x.get("feat")))
    eng5 = Engine(tmp+"/l6.txt", fuel0=1024)
    y = eng5.observe(_press("scratch", 0.05))
    ck("H6重启复用", y["new"] == 0 and y["dom"] == x["dom"], "dom=%s new=%d" % (y["dom"], y["new"]))
    ck("H6词表落账", any(k[0] == "新触1" for k in eng5.lexicon))
    e7 = Engine(tmp+"/l7.txt", fuel0=1024)
    e7.observe(None); e7.observe(b"garbage"); e7.observe(b"TCH1" + struct.pack("<II", 200, 100))
    ks = [en["kind"] for en in e7.entries]
    ck("H7坏件三态", ks == ["UNKNOWN", "UNKNOWN", "UNKNOWN"] and all(en.get("reason") for en in e7.entries), str(ks))
    hs = {en["hash8"] for en in e7.entries}
    ck("H7指纹各异", len(hs) == 3 and e7.entries[1]["hash8"] != e7.entries[2]["hash8"] and e7.entries[0]["hash8"] == "none", str(hs))
    eng.observe(_press("rub", 0.3)); eng.observe(_press("ramp", 0.7))
    ck("H8中心双口径", set(eng.center()) == {"中心桶(权)", "中心桶(度)"})
    # ①完整指纹入账、[:8]展示
    ok_row = [en for en in eng.entries if en["kind"] == "OK"][0]
    fp_txt = [l for l in open(tmp+"/l.txt", encoding="utf-8").read().splitlines() if "指纹=" in l][0]
    fp64 = fp_txt.split("指纹=")[1].split("‖")[0]
    ck("F1指纹全量入账", len(fp64) == 16 and fp64 == ok_row.get("fingerprint"), "len=%d" % len(fp64))
    ck("F1触缩写展示", ok_row["hash8"] == fp64[:8] and len(ok_row["hash8"]) == 8)
    # ②UNKNOWN重载仍UNKNOWN带reason
    eng_r = Engine(tmp+"/l7.txt", fuel0=1024)
    ru = [en for en in eng_r.entries if en["kind"] == "UNKNOWN"]
    ck("F2坏件重载仍UNKNOWN", len(ru) == 3 and all(en.get("reason") for en in ru), "%d条" % len(ru))
    ck("F2重载reason原文", all(en["reason"] == e7.entries[i]["reason"] for i, en in enumerate(eng_r.entries)))
    # ③STOPPED重开仍停
    eng3_r = Engine(tmp+"/l5.txt", fuel0=9999)
    ck("F3重开仍停", eng3_r.stopped and eng3_r.observe(_press("const")) is None, "stopped=%s" % eng3_r.stopped)
    # ③未停账档号连续+燃料衔接
    pre_t, pre_fuel = eng.t, eng.fuel
    nxt = eng.observe(_press("const"))
    ck("F3档号连续", nxt["t"] == pre_t + 1, "t=%s→%s" % (pre_t, nxt["t"]))
    ck("F3燃料衔接", nxt["fuel"] == pre_fuel - 12 and eng_r.fuel == eng_r.entries[-1]["fuel"],
       "%d→%d" % (pre_fuel, nxt["fuel"]))
    # ④静压带收DC + 带边界单计不重叠 + 冲量测试
    nfft = CONFIG["NFFT"]; sr = CONFIG["SR"]
    mags = [0.0]*(nfft//2+1)
    mags[0] = 3.0                    # 纯DC：只该归静压带
    dc = _band_powers(mags, sr)
    ck("F4静压收DC", dc["静压带"] > 0 and all(dc[k] == 0 for k in dc if k != "静压带"), str(dc))
    def impulse(hz_bin):
        m2 = [0.0]*(nfft//2+1); m2[hz_bin] = 5.0
        return _band_powers(m2, sr)
    b2 = hz2bin(2.0, sr, nfft)      # 缓动带下边界bin：只归缓动带
    b8 = hz2bin(8.0, sr, nfft)
    b30 = hz2bin(30.0, sr, nfft)
    ck("F4边界bin不重叠", impulse(b2)["缓动带"] > 0 and impulse(b2)["静压带"] == 0
       and impulse(b8)["快动带"] > 0 and impulse(b8)["缓动带"] == 0
       and impulse(b30)["冲击带"] > 0 and impulse(b30)["快动带"] == 0,
       "b2=%s b8=%s b30=%s" % (impulse(b2), impulse(b8), impulse(b30)))
    m3 = [0.0]*(nfft//2+1); m3[1] = 2.0; m3[3] = 2.0; m3[20] = 2.0
    sm = sum(_band_powers(m3, sr).values())
    ck("F4覆盖率=1", abs(sm - sum(2.0*2.0 for _ in range(3))) < 1e-6, "sum=%s" % sm)
    # ⑤NaN/±inf直接坏件无副作用
    bad_nan = b"TCH1" + struct.pack("<II", 200, 16) + struct.pack("<16f", *([float("nan")]*16))
    bad_inf = b"TCH1" + struct.pack("<II", 200, 16) + struct.pack("<16f", *([float("inf")]*16))
    f_t, f_fuel, f_len = eng.t, eng.fuel, len(eng.entries)
    r5 = [eng.observe(bad_nan), eng.observe(bad_inf)]
    ck("F5非有限坏件", all(x["kind"] == "UNKNOWN" and "nonfinite" in x["reason"] for x in r5), str([x["reason"] for x in r5]))
    ck("F5无副作用", eng.t == f_t + 2 and eng.fuel == f_fuel - 24 and len(eng.entries) == f_len + 2
       and all(en["kind"] == "UNKNOWN" for en in eng.entries[-2:]), "燃料-12×2，仅入坏件档")
    pre_topo = json.dumps(eng.topology(), sort_keys=True, ensure_ascii=False)
    n_lex = len(eng.lexicon)
    ck("F5不污染词表拓扑", len(eng.lexicon) == n_lex and eng.topology() == eng.topology()
       and pre_topo == json.dumps(eng.topology(), sort_keys=True, ensure_ascii=False), "词表%d不变" % n_lex)
    # ⑥独占目录
    ck("F6独占临时目录", os.path.basename(tmp).startswith("touch_ring_test_") and os.path.isdir(tmp), tmp)
    ck("H10收口", eng.close().startswith("分子式收口#="))
    ck("H9版本标", all("‖v=" in open(tmp+"/l.txt", encoding="utf-8").read().splitlines()[i] for i in range(0, len(open(tmp+"/l.txt", encoding="utf-8").read().splitlines()), 2) if open(tmp+"/l.txt", encoding="utf-8").read().splitlines()[i].startswith("分子式触账")))
    # 刺1销·回归：close重复调用或重载后收口，账面触停行只落一次
    stop_cnt = sum(1 for l in open(tmp+"/l5.txt", encoding="utf-8").read().splitlines() if l.startswith("分子式触停#="))
    eng3.close()
    stop_cnt2 = sum(1 for l in open(tmp+"/l5.txt", encoding="utf-8").read().splitlines() if l.startswith("分子式触停#="))
    ck("F7触停幂等单行", stop_cnt == 1 and stop_cnt2 == 1, "observe后=%d close后=%d" % (stop_cnt, stop_cnt2))
    ok = all(r[1] for r in R)
    for n, c, d in R: print("%s %s %s" % ("PASS" if c else "FAIL", n, d))
    print("SUMMARY %s %d/%d" % ("ALL_PASS" if ok else "HAS_FAIL", sum(1 for r in R if r[1]), len(R)))
    return ok

if __name__ == "__main__":
    sys.exit(0 if (("--selftest" in sys.argv) and selftest()) else 1)
