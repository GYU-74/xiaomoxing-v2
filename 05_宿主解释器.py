# -*- coding: utf-8 -*-
"""宿主解释器·只有榜样 v2.1-fix（2026-11-27 隔离副本）
修复：assign 的 -=/*=//= 此前被当成直接赋值（储=10 -=2 得2而非8），现按运算符忠实结算；其余未动。
行为本体=02 环境源式之律条（微指令序列）；本件只提供通用机：遍/筛/定/改/增/生/账/痕/清 + 表达式求值 + 落盘/断点恢复。
无实验数字、无实验行为、无细胞语义。律条开机预编译,执行零字符串活。
"""
import json, hashlib, random, os, math, re, sys, io, struct, wave

BASE = os.path.dirname(os.path.abspath(__file__))
# 细胞/环境等随包源式仍在 BASE；榜样清单及其相对材料路径可指向可写数据目录。
DATA_BASE = os.environ.get("XIAOMOXING_DATA", "").strip() or BASE
def sha16(b): return hashlib.sha256(b if isinstance(b, bytes) else str(b).encode()).hexdigest()[:16]
def _料盘(d): return d._d if isinstance(d, Dot) else d
class SrcError(Exception): pass
def split_top(s, sep=","):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch in "([{": depth += 1
        elif ch in ")]}": depth -= 1
        if ch == sep and depth == 0: out.append(cur); cur = ""
        else: cur += ch
    out.append(cur); return out
def _kv(s):
    k, _, v = s.partition("="); return k.strip(), v.strip()
def _slotfix(s):
    """把 $槽 译成槽名：$ 只作槽位记号，求值时以无$名进入命名空间。不改任何语义。"""
    return re.sub(r"\$([A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff]*)", r"\1", s)
def _ce(v):
    return compile(_slotfix(v), "<律>", "eval")
class Dot:
    def __init__(self, d): self._d = d
    def __getattr__(self, k):
        v = self._d[k]
        return Dot(v) if isinstance(v, dict) else v

def load_cell_source():
    bodies = []
    for ln in open(os.path.join(BASE, "01_细胞源式主件.txt"), encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("#"): continue
        op, _, rest = ln.partition(" ")
        if op != "胞": raise SrcError("细胞源式非胞行: " + ln)
        body, _, tail = rest.partition("‖")
        if body != "I(": raise SrcError("细胞式身非 I(: " + ln)
        w = 1.0
        if tail.strip():
            k, v = _kv(tail.strip())
            if k != "权": raise SrcError("胞行只认权字段: " + ln)
            w = float(v)
        bodies.append((body, w))
    return bodies

def load_env_source():
    env = {"场": {}, "供": {}, "痕": {}, "权": {}, "殖": {}, "解": {}, "律": {}}
    for ln in open(os.path.join(BASE, "02_环境源式主件.txt"), encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("#"): continue
        op, _, rest = ln.partition(" ")
        if op == "律":
            name, _, clauses = rest.partition(" ")
            env["律"][name.strip()] = [c.strip() for c in clauses.split("‖") if c.strip()]
            continue
        if op not in env: raise SrcError("未知场符: " + ln)
        for item in rest.split("‖"):
            if "≥" in item:
                k2, _, v2 = item.partition("≥"); env[op][k2.strip()] = int(v2.strip()); continue
            if "=" not in item:
                env[op][item.strip()] = True; continue
            k, v = _kv(item)
            if v == "是": env[op][k] = True
            elif v == "空": env[op][k] = None
            else:
                try: env[op][k] = int(v)
                except ValueError: env[op][k] = float(v)
    return env

def load_pump_source(path):
    pump = {"序": {}, "段": [], "环": [], "步": {}, "拍": []}
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("#"): continue
        op, _, rest = ln.partition(" ")
        if op == "序":
            for item in rest.split("‖"):
                k, v = _kv(item); pump["序"][k] = int(v)
        elif op == "段":
            d = {}
            for item in rest.split("‖"):
                if "=" not in item: d["seg"] = item.strip(); continue
                k, v = _kv(item); d[k] = int(v) if k == "事件" else v
            pump["段"].append(d)
        elif op == "环":
            _, _, steps = rest.partition("=")
            pump["环"] = [s.strip() for s in steps.split("‖")]
        elif op == "步":
            name, _, seq = rest.partition("=")
            pump["步"][name.strip()] = [s.strip() for s in seq.split("‖")]
        elif op == "拍":
            cond, _, over = rest.partition("‖")
            mm = re.match(r"^ev%(\d+)=(\d+)$", cond.replace(" ", ""))
            if not mm: raise SrcError("拍条件只认 ev%N=M: " + ln)
            k, v = _kv(over)
            pump["拍"].append({"mod": int(mm.group(1)), "eq": int(mm.group(2)), "key": k, "val": v})
        else: raise SrcError("泵谱未知行: " + ln)
    return pump

def 切句(b, 上限=480):
    """文类材料解析律：按句切（。！？；!?;\\n），超长按字切块。
    返回 [(偏, 块bytes)]，偏=该块在原文件中的字节偏移。图/声不走此路。"""
    try:
        s = b.decode("utf-8")
    except Exception:
        s = b.decode("latin-1")
    out, buf, off, 偏 = [], "", 0, 0
    for ch in s:
        if not buf:
            偏 = off
        buf += ch
        off += len(ch.encode("utf-8"))
        if ch in "。！？!?；;\n" or len(buf.encode("utf-8")) >= 上限:
            t = buf.strip()
            if t:
                out.append((偏, t.encode("utf-8")))
            buf = ""
    t = buf.strip()
    if t:
        out.append((偏, t.encode("utf-8")))
    return out


_码式 = re.compile(
    r"\b(?:def|class|import|from|return|if|else|elif|for|while|function|const|let|var|"
    r"new|async|await|SELECT|INSERT|UPDATE|CREATE|TABLE|public|private|void|int|str|float)\b|"
    r"=>|::|</?\w+")
_构符 = set(" \t\n,;:()[]{}<>/\\|\"'，。！？；：“”‘’（）【】《》、")


_实维缓存 = {}
_维标 = {"字": 0.60, "码": 1.00, "色": 0.60, "声": 0.60, "构": 0.75}


def _维归一(raw):
    """五维恒在（沉默=0），未知维照原值保留——3D/视频/音乐的 形/动/律 不被丢掉（判据 CP6）。"""
    raw = raw or {}
    out = {k: round(min(1.0, max(0.0, float(raw.get(k, 0.0))) * _维标[k]), 3)
           for k in ("字", "码", "色", "声", "构")}
    for k, v in raw.items():
        if k in out:
            continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        out[str(k)] = round(min(1.0, max(0.0, f)), 3)
    return out


def _文维(块):
    """文类型引擎：字面/代码/结构三系，图声维沉默。"""
    b = bytes(块 or b"")
    try:
        s = b.decode("utf-8")
        可读 = True
    except Exception:
        s = b.decode("latin-1")
        可读 = False
    L = max(1, len(s))
    printable = sum(1 for ch in s if ch.isprintable())
    alnum = sum(1 for ch in s if ch.isalnum() or "\u4e00" <= ch <= "\u9fff")
    字 = min(1.0, (alnum / L) * 1.1) * (1.0 if 可读 else 0.55)
    hits = len(_码式.findall(s))
    sym = sum(1 for ch in s if ch in "{}()[];=<>") / L
    码 = min(1.0, hits * 0.14 + sym * 2.2) if (printable / L) > 0.6 and 可读 else 0.0
    delim = sum(1 for ch in s if ch in _构符) / L
    line = min(1.0, s.count("\n") / 8.0)
    构 = min(1.0, delim * 1.2 + line * 0.35) if (printable / L) > 0.5 else 0.0
    return _维归一({"字": 字, "码": 码, "构": 构})


def _字节维(块, 模=""):
    """无真实引擎/未知模态时的字节场代理解析（仍是多维并列，不合成总分）。"""
    b = bytes(块 or b"")
    n = max(1, len(b))
    try:
        s = b.decode("utf-8")
        可读 = True
    except Exception:
        s = b.decode("latin-1")
        可读 = False
    L = max(1, len(s))
    printable = sum(1 for ch in s if ch.isprintable())
    alnum = sum(1 for ch in s if ch.isalnum() or "\u4e00" <= ch <= "\u9fff")
    字 = min(1.0, (alnum / L) * 1.1) * (1.0 if 可读 else 0.55)
    hits = len(_码式.findall(s))
    sym = sum(1 for ch in s if ch in "{}()[];=<>") / L
    码 = min(1.0, hits * 0.14 + sym * 2.2) if (printable / L) > 0.6 and 可读 else 0.0
    distinct = len(set(b)) / n
    spread = (max(b) - min(b)) / 255.0 if b else 0.0
    cv = 0.0
    if n >= 3:
        means = [sum(b[i::3]) / max(1, len(b[i::3])) for i in range(3)]
        cv = (max(means) - min(means)) / 255.0
    色 = min(1.0, 0.50 * distinct + 0.30 * spread + 0.35 * cv)
    if n > 1:
        trans = sum(1 for i in range(1, n) if (b[i] ^ b[i - 1]) & 0x80) / (n - 1)
        diff = sum(abs(b[i] - b[i - 1]) for i in range(1, n)) / (255.0 * (n - 1))
    else:
        trans = diff = 0.0
    声 = min(1.0, trans * 1.6 + diff * 1.0)
    delim = sum(1 for ch in s if ch in _构符) / L
    line = min(1.0, s.count("\n") / 8.0)
    构 = min(1.0, delim * 1.2 + line * 0.35) if (printable / L) > 0.5 else 0.0
    if 模 == "图":
        色 = min(1.0, 色 * 1.15); 声 *= 0.35
    elif 模 == "声":
        声 = min(1.0, 声 * 1.1); 色 *= 0.35
    elif 模 == "文":
        色 *= 0.45; 声 *= 0.40
    return _维归一({"字": 字, "码": 码, "色": 色, "声": 声, "构": 构})


def _图维(块, 料d, 位):
    """图类型真实引擎：PIL 解真像素（色/构） + 可选 OCR（字/码）。不可用则返回 None 走代理。"""
    if not isinstance(料d, dict):
        return None
    raw = 料d.get("data")
    if not raw:
        return None
    key = ("图", 料d.get("sha16") or sha16(raw), len(raw))
    if key in _实维缓存:
        c = _实维缓存[key]
        if c is None:
            return None
    else:
        try:
            from PIL import Image
        except Exception:
            _实维缓存[key] = None
            return None
        try:
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            small = im.resize((64, 64))
            px = small.load()
            tiles = []
            for ty in range(8):
                for tx in range(8):
                    ps = [px[tx * 8 + x, ty * 8 + y] for y in range(8) for x in range(8)]
                    sat = sum((max(p) - min(p)) / 255.0 for p in ps) / 64.0
                    lum = [(0.299 * r + 0.587 * g + 0.114 * b) / 255.0 for r, g, b in ps]
                    con = max(lum) - min(lum)
                    ed = 0.0; cnt = 0
                    for y in range(8):
                        for x in range(8):
                            v = lum[y * 8 + x]
                            if x < 7: ed += abs(v - lum[y * 8 + x + 1]); cnt += 1
                            if y < 7: ed += abs(v - lum[(y + 1) * 8 + x]); cnt += 1
                    ed /= max(1, cnt)
                    色 = min(1.0, 0.90 * sat + 0.85 * con + 0.55 * ed)
                    构 = min(1.0, 3.50 * ed + 0.35 * con)
                    tiles.append((round(色, 3), round(构, 3)))
            txt = ""
            try:
                import pytesseract
                txt = pytesseract.image_to_string(im, lang="chi_sim+eng", timeout=8) or ""
            except Exception:
                txt = ""
            txt = " ".join(txt.split())
            if txt:
                nchar = sum(1 for ch in txt if ch.isalnum() or "\u4e00" <= ch <= "\u9fff")
                字 = min(1.0, (nchar / 30.0) ** 0.5)
                hits = len(_码式.findall(txt))
                sym = sum(1 for ch in txt if ch in "{}()[];=<>") / max(1, len(txt))
                码 = min(1.0, hits * 0.30 + sym * 2.0)
                构txt = min(1.0, sum(1 for ch in txt if ch in _构符) / max(1, len(txt)) * 1.2)
            else:
                字 = 码 = 构txt = 0.0
            c = {"tiles": tiles, "字": round(字, 3), "码": round(码, 3),
                 "构txt": round(构txt, 3), "txt": txt}
            _实维缓存[key] = c
        except Exception:
            _实维缓存[key] = None
            return None
    if not c or not c.get("tiles"):
        return None
    k = (int(位) // 64) % len(c["tiles"])
    色, 构 = c["tiles"][k]
    构 = min(1.0, max(构, c["构txt"] * 0.8))
    return _维归一({"字": c["字"], "码": c["码"], "色": 色, "构": 构})


def _声维(块, 料d, 位):
    """声类型真实引擎：wave 解 PCM 波形，按当前块偏移算真实 RMS/过零活动；失败返回 None。"""
    if not isinstance(料d, dict):
        return None
    raw = 料d.get("data")
    if not raw or raw[:4] != b"RIFF" or b"WAVE" not in raw[:16]:
        return None
    key = ("声", 料d.get("sha16") or sha16(raw), len(raw))
    if key in _实维缓存:
        c = _实维缓存[key]
        if c is None:
            return None
    else:
        try:
            import wave
            import struct
            with wave.open(io.BytesIO(raw), "rb") as w:
                ch = w.getnchannels(); sw = w.getsampwidth()
                sr = w.getframerate(); nf = w.getnframes(); fr = w.readframes(nf)
            if sw == 1:
                xs = [(x - 128) / 128.0 for x in fr]
            elif sw == 2:
                xs = [x / 32768.0 for x in struct.unpack("<%dh" % (len(fr) // 2),
                                                         fr[:len(fr) // 2 * 2])]
            elif sw == 3:
                xs = [int.from_bytes(fr[i:i + 3], "little", signed=True) / 8388608.0
                      for i in range(0, len(fr) - 2, 3)]
            elif sw == 4:
                xs = [x / 2147483648.0 for x in struct.unpack("<%di" % (len(fr) // 4),
                                                              fr[:len(fr) // 4 * 4])]
            else:
                raise ValueError("unsupported sample width")
            if ch > 1:
                xs = xs[::ch]
            off = raw.find(b"data")
            data_off = off + 8 if off >= 0 else 44
            bpf = max(1, ch * sw)
            win = 200
            rmsl = []
            for i in range(0, len(xs), win):
                seg = xs[i:i + win]
                if seg:
                    rmsl.append(math.sqrt(sum(x * x for x in seg) / len(seg)))
            rmsl.sort()
            p90 = rmsl[int(len(rmsl) * 0.9)] if rmsl else 0.0
            c = {"xs": xs, "data_off": data_off, "bpf": bpf, "p90": p90}
            _实维缓存[key] = c
        except Exception:
            _实维缓存[key] = None
            return None
    xs = c["xs"]; n = len(xs)
    if n == 0:
        return _维归一({"声": 0.0})
    fidx = max(0, (int(位) - c["data_off"]) // c["bpf"]) if int(位) >= c["data_off"] else 0
    fidx %= n
    win = xs[fidx:fidx + 256]
    if len(win) < 8:
        win = xs[:256] if len(xs) >= 256 else xs
    rms = math.sqrt(sum(x * x for x in win) / max(1, len(win)))
    zc = sum(1 for i in range(1, len(win)) if (win[i] >= 0) != (win[i - 1] >= 0)) / max(1, len(win) - 1)
    rel = min(1.0, rms / c["p90"]) if c["p90"] > 0 else 0.0
    loud = rel ** 0.5
    zcn = min(1.0, zc / 0.25)
    声 = min(1.0, 0.55 * loud + 0.25 * rel + 0.20 * zcn)
    return _维归一({"声": 声})


def 多维分解(块, 模="", 料=None, 位=0):
    """场外读多维分解：返回并列维度 {字,码,色,声,构}（0..1，0=沉默）。

    有真实引擎时按模态走真实解析：文→字/码/构；图→PIL 真像素色/构 + 可选 OCR 字/码；
    声→wave 真 PCM 波形 RMS/过零。引擎不可用/无料时回落字节场代理。
    每维只在自身维度内计算，不跨维加权、不合成总分。
    """
    d = _料盘(料) if 料 is not None else {}
    if 模 == "文":
        return _文维(块)
    if 模 == "图":
        v = _图维(块, d, 位)
        if v is not None:
            return v
        return _字节维(块, 模)
    if 模 == "声":
        v = _声维(块, d, 位)
        if v is not None:
            return v
        return _字节维(块, 模)
    return _字节维(块, 模)


def 图文字(料d):
    """只读图引擎已缓存的 OCR 文字；不新建打分、不二次调用引擎。

    没跑过场外分解、没装 OCR 或解码失败时返回空串。
    """
    if not isinstance(料d, dict):
        return ""
    raw = 料d.get("data")
    if not raw:
        return ""
    c = _实维缓存.get(("图", 料d.get("sha16") or sha16(raw), len(raw)))
    return str(c.get("txt") or "") if isinstance(c, dict) else ""


def 维强(维):
    """兼容/闸门视图：取各维中最强的单维值（max），不是总和、不是加权平均。"""
    if not isinstance(维, dict) or not 维:
        return 0.0
    vals = []
    for v in 维.values():
        try:
            vals.append(float(v))
        except (TypeError, ValueError):
            continue
    return round(max(vals), 3) if vals else 0.0


def load_manifest():
    ms = json.load(open(os.path.join(DATA_BASE, "04_榜样输入清单.json"), encoding="utf-8"))
    out = []
    for i, m in enumerate(ms):
        b = open(os.path.join(DATA_BASE, m["path"]), "rb").read()
        if hashlib.sha256(b).hexdigest() != m["sha256"]:
            raise SrcError("榜样哈希不符(真读取校验失败): " + m["path"])
        out.append({"序": i, "path": m["path"], "字节": len(b), "sha16": m["sha16"],
                    "modality": m["modality"], "data": b,
                    "句": 切句(b) if m["modality"] == "文" else []})
    return out

class Cell:
    # r71 声明：新增 nest(老本)字段。老本是真实转账存量,非凭空补能;储出多少老本进多少。
    # snapshot/restore 走 __slots__ 通用循环,老本自动入档随断点携带。
    __slots__ = ("i", "body", "x", "y", "reserve", "alive", "traces", "srcset",
                 "born", "died", "parent", "gen", "w", "nest", "wb", "fingerprint")
    def __init__(self, i, rng, env):
        self.i = i; self.body = "I("
        self.x = rng.uniform(0, env["场"]["边界"]); self.y = rng.uniform(0, env["场"]["边界"])
        self.reserve = float(env["供"]["初始形储"]); self.alive = True
        self.nest = 0.0   # r71 老本:出生为0,只有真实存入才有
        self.traces = []; self.srcset = set()
        self.born = 0; self.died = None; self.parent = None; self.gen = 0; self.w = 1.0
        self.wb = 0.0   # 工作备忘 Δw：逐事件挂/退，退场即淡出，永不写回基础权 w
        self.fingerprint = sha16(self.body)   # CG3 代际指纹：出生时定，此后身体变不改它
    def head(self): return self.traces[-1]["head"] if self.traces else sha16(self.body)

def _dot_src(s, manifest):
    d = dict(s)
    if "料" in d and isinstance(d["料"], int):
        d["料"] = {"序": d["料"], "data": manifest[d["料"]]["data"],
                   "sha16": manifest[d["料"]]["sha16"], "字节": manifest[d["料"]]["字节"]}
    return Dot(d)

class Sim:
    def __init__(self, cells0, env, pump, manifest):
        self.env, self.pump, self.manifest = env, pump, manifest
        self.rng = random.Random(pump["序"]["种子"])
        self.cells = []
        for i, cw in enumerate(cells0):
            c = Cell(i, self.rng, env)
            c.w = cw[1] if isinstance(cw, tuple) else 1.0
            self.cells.append(c)
        self.manifest_d = [Dot(m) for m in manifest]
        self.sources = []; self.frags = []; self.stims = []
        self.cursor = 0; self.ev = 0; self.prev_hash = "GENESIS"
        self.fissions = []; self.deaths = []
        self.feed_mode = "空白"
        self.cnt = {"contacts": 0, "absorptions": 0, "bites": 0, "fissions": 0, "deaths": 0, "frags_picked": 0}
        self.mem_react = []   # r79 身体记忆:终身 react 痕(胞,符),断点须入档
        self.borrow = []      # v2 借阅证:{借者,原主,ev}。记忆不搬家,条目归属永不动;断点须入档
        self._funcs = {"min": min, "max": max, "len": len, "int": int, "float": float, "str": str,
                "模": lambda a, b: a % b, "夹": lambda v, lo, hi: min(max(v, lo), hi),
                "正态": lambda sig: self.rng.gauss(0, sig),
                "随机位": lambda: [self.rng.uniform(0, self.env["场"]["边界"]),
                                   self.rng.uniform(0, self.env["场"]["边界"])],
                "解码": lambda b: b.decode("latin-1"), "块长": lambda b: len(b),
                "sha16": sha16, "号": lambda t, n: "%s%d" % (t, n), "头": lambda c: c.head(),
                "和字": lambda b: sum(b), "随机": lambda: self.rng.random(),
                "身场": lambda: None,
                "近激": lambda _unused: self._near_stim_count(),
                # === 解析律(v1.1 文按句)：料侧解析出的句片，供 02 场外读使用 ===
                "句数": lambda d: len(_料盘(d).get("句") or []),
                "句片": lambda d, k: _料盘(d)["句"][int(k)][1],
                "句偏": lambda d, k: _料盘(d)["句"][int(k)][0],
                # CF：句片是 bytes，账里要记可读原文（刺激账「句」用），解码只在表现层
                "句文": lambda b: (b.decode("utf-8", "replace")
                                   if isinstance(b, (bytes, bytearray)) else str(b)),
                # === 场外读多维分解：各维并列，强只作兼容闸门（取最强单维 max）===
                "场外分解": lambda b, m="", 料=None, 位=0: 多维分解(b, m, 料, 位),
                "场外强": lambda v: 维强(v),
                "近激强": lambda: self._stim_强(self._near_stim()[0]) if self._near_stim() else 0.0,
                "近激维": lambda: (self._near_stim()[0].get("维") or {}) if self._near_stim() else {},
                "近激号": lambda: self._near_stim()[0]["id"] if self._near_stim() else "",
                "本应": lambda i: sum(1 for r in self.rec.get("react", []) if r["胞"] == i),
                "本应强": lambda i: max((r["强"] for r in self.rec.get("react", []) if r["胞"] == i), default=0.0),
                # r77a 内应读函数:镜像本应/本应强,读同拍 reduce 账;并=1/消=0,零新常数
                "内应": lambda i: sum(1 for r in self.rec.get("reduce", []) if r["胞"] == i),
                "内应强": lambda i: max((1.0 if r["类"] == "并" else 0.0 for r in self.rec.get("reduce", []) if r["胞"] == i), default=0.0),
                # r79 身体记忆:自身终身 react 痕中同符占比(0..1);无历史=0。零新常数。
                "本忆": lambda i, f: (lambda h: (sum(1 for x in h if x["符"] == f) / len(h)) if h else 0.0)(
                    [x for x in self.mem_react if x["胞"] == i]),
                # 库证(条,符): 一维证词——支持=1/冲突=-1/沉默=0。沉默不算反对。
                "库证": lambda i, f: self._ns["维证"]([dict(x) for x in self.mem_react if x["胞"] == i], f),
                # 库模(i,模,符): 只取同一模态那一维的证词(分维并列,不合成总分)。
                "库模": lambda i, m, f: self._ns["维证"](
                    [dict(x) for x in self.mem_react if x["胞"] == i and x.get("模", "") == m], f),
                # 多维忆2(i,符,模): 五维并列出证 —— 自身全库／同代他人库／本拍现场／式身末两符确定项／同模态库。
                # 任一维支持且无维冲突 → 1；任一维冲突且无维支持 → 0（沉默不折算成反对）；全沉默 → 回落自身库占比。
                # r84 多维记忆:各维并列证词(支持/冲突/沉默),逻辑接口辨认,不合成加权总分,沉默不算反对。零新常数。
                "维证": lambda h, f: (1 if sum(1 for x in h if x["符"] == f) > sum(1 for x in h if x["符"] != f) else (-1 if sum(1 for x in h if x["符"] != f) > sum(1 for x in h if x["符"] == f) else 0)),
                "多维忆": lambda i, f: (lambda vs: (1 if (1 in vs and -1 not in vs) else (0 if (-1 in vs and 1 not in vs) else (lambda h: (sum(1 for x in h if x["符"] == f) / len(h)) if h else 0.0)([x for x in self.mem_react if x["胞"] == i]))))([
                    self._ns["维证"]([x for x in self.mem_react if x["胞"] == i], f),
                    self._ns["维证"]([x for x in self.mem_react if x["胞"] != i and self.cell_by(x["胞"]).gen == self.cell_by(i).gen], f),
                    self._ns["维证"]([{"符": r["符"]} for r in self.rec.get("react", []) if r["胞"] == i], f),
                    (1 if (self.cell_by(i).body and f == ("1" if len(self.cell_by(i).body) >= 2 and self.cell_by(i).body[-1] == self.cell_by(i).body[-2] else "0")) else -1)]),
                "多维忆2": lambda i, f, m: self._multi2(i, f, m),
                "尾符": lambda i: self.cell_by(i).body[-1] if self.cell_by(i).body else "",
                "解值": lambda b, w: self.solve_value(b, w),
                "abs": abs,
                "权": lambda i: self.cell_by(i).w,
                # === 缓冲层(工作备忘) + 记忆库 读函数 · 零新常数 ===
                # 备忘(i): 本胞工作备忘 Δw。w_work = 权 + 备忘，逐事件挂/退，基础权不动。
                "备忘": lambda i: self.cell_by(i).wb,
                # 阶(i): 位阶只从事件里长——该胞在记忆库中参与过的不同事件数(0起)。
                "阶": lambda i: len({r["ev"] for r in self.mem_react if r["胞"] == i and "ev" in r}),
                # 库数(i): 记忆库中该胞留痕条数。
                "库数": lambda i: sum(1 for r in self.mem_react if r["胞"] == i),
                # 排位(i): w／wb 逐维非支配分层；不合成标量，同值同层。每事件现算一次。
                "排位": lambda i: self._rank().get(i, 0),
                # 近激模(): 当前最近激的模态，供记忆库分维检索。
                # 模名(料): 场外读拿到的榜样件自带 modality（图/声/文），供布激把模态带给激。
                # 只读展示，不参与任何算式；缺字段回 ""（沉默，不算反对）。
                "模名": lambda d: str((d._d if isinstance(d, Dot) else d).get("modality", "") if isinstance(d._d if isinstance(d, Dot) else d, dict) else ""),
                "近激模": lambda: (self._near_stim()[0].get("模", "") if self._near_stim() else ""),
                "代": lambda i: self.cell_by(i).gen,
                "储": lambda i: self.cell_by(i).reserve,
                "老本": lambda i: self.cell_by(i).nest,   # r71 老本读函数(成对域用)
                "位x": lambda i: self.cell_by(i).x,
                "位y": lambda i: self.cell_by(i).y,
                "身": lambda i: self.cell_by(i).body,
                # --- r69 重建增量（按 r60/r63/r64 语义重写,非原件逐字节恢复）---
                # 活否:成对域里母胞可能已在本步退场,配对前必须查活,防止死胞被重复使用(r63)
                "活否": lambda i: 1 if self.cell_by(i).alive else 0,
                # 生拍:出生事件号,融合子代出生当拍不参与再融合(r60)
                "生拍": lambda i: self.cell_by(i).born,
                # 流速:1>0:1=0 全空间时间流速=加减权速度。外部输入稀(活数低于初始胞数)→慢流保命;
                # 输入旺→快流快耗。只用已有量(活数/初始胞数),零新常数。具体公式历史未存,此为重新派生。
                "流速": lambda: self._alive_n / max(1, self._n0),
                # r81 肺泡闭:活力超基准且存储消化不了→闭,拒输入高频输出;储落回阈值下→开。1=0逐步调节。
                "闭": lambda: (self._alive_n / max(1, self._n0)) > 1 and (sum(1 for c in self.cells if c.alive and c.reserve >= self.env["供"]["初始形储"]) / max(1, self._alive_n)) > self.env["权"]["学习率"]}
        self._n0 = len(self.cells)   # 初始胞数,作流速基准,不随裂殖改变
        self._E = {k: Dot(v) for k, v in self.env.items()
                   if k not in ("律", "权") and isinstance(v, dict)}
        self._E["权律"] = Dot(self.env.get("权", {}))   # 权重域参数,避免与胞私域变量"权"同名
        self._base = {"榜": self.manifest_d, "榜数": len(self.manifest)}
        self._rules = {n: self.compile_rule(cs) for n, cs in self.env["律"].items()}
    def compile_rule(self, clauses):
        dom_idx = next((i for i, c in enumerate(clauses) if c.startswith("遍=")), None)
        dom_cl = clauses[dom_idx] if dom_idx is not None else "遍=单"
        body = []
        for cl in [c for i, c in enumerate(clauses) if i != dom_idx]:
            body.append(self.compile_clause(cl))
        return (dom_cl, body)
    def compile_clause(self, cl):
        head = cl.split(" ", 1)
        if len(head) == 2 and head[0] in ("筛", "定", "改", "增", "生", "账", "痕", "清"):
            key, rest = head[0], head[1]
        else:
            key, _, rest = cl.partition("=")
        rest = rest.strip()
        if key in ("筛", "清"): return (key, _ce(rest))
        if key == "定":
            return (key, [(k.strip(), _ce(v))
                          for k, v in (_kv(i) for i in split_top(rest, ";"))])
        if key in ("改", "增"):
            out = []
            for item in split_top(rest, ";"):
                m = re.match(r"^([\w.]+(?:\([甲乙]\))?)\s*(\+?=|-=|\*=|/=|=)(.*)$", item.strip())
                if not m: raise SrcError("改/增语法: " + item)
                out.append((m.group(1).strip(), m.group(2), _ce(m.group(3).strip())))
            return (key, out)
        if key == "生":
            m = re.match(r"^(源|胞|碎|激)\((.*)\)$", rest.strip())
            kv = [(k, _ce(v)) for k, v in (_kv(i) for i in split_top(m.group(2).strip(), ","))]
            return (key, (m.group(1), kv))
        if key in ("账", "痕"):
            m = re.match(r"^(\w+)(?:\{(.*)\})?$", rest.strip())
            kv = []
            if m.group(2):
                kv = [(k, _ce(v)) for k, v in (_kv(i) for i in split_top(m.group(2).strip(), ","))]
            return (key, (m.group(1), kv))
        raise SrcError("未知微指令: " + cl)
    # --- 求值：步级骨架缓存,槽位($)直注,零字符串/零扫描 ---
    def build_ns(self):
        ns = dict(self._base)
        ns.update(self._funcs); ns.update(self._E)
        ns["游标"] = self.cursor; ns["投料"] = self.feed_mode; ns["ev"] = self.ev
        ns["活数"] = self._alive_n
        self._slots = {}
        self._rank_cache = None   # 缓冲层:排位每事件重算一次
        self._ns = ns
    _CELLF = {"i": "i", "身": "body", "身长": None, "储": "reserve", "x": "x", "y": "y",
              "代": "gen", "活": "alive", "权": "w", "老本": "nest"}
    def live_ctx(self, ctx):
        """ctx 是进入域时的快照；本条律内若已改过该实体,求值须读活值,否则账/痕会记旧数。"""
        if "i" not in ctx: return ctx
        c = ctx.get("_cell")
        if c is None:
            try: c = self.cell_by(ctx["i"])
            except SrcError: return ctx
        out = dict(ctx); out["i"] = c.i
        for k, attr in self._CELLF.items():
            if k not in ctx: continue
            out[k] = len(c.body) if k == "身长" else (1 if c.alive else 0) if k == "活" else getattr(c, attr)
        return out
    def evalcode(self, code, ctx):
        ns = self._ns
        ctx = self.live_ctx(ctx)
        if ctx: ns = dict(ns)
        if self._slots: ns.update(self._slots)
        if ctx: ns.update(ctx)
        try:
            return eval(code, {"__builtins__": {}}, ns)
        except Exception as ex:
            raise SrcError("律条求值失败: %s | 槽位=%s | ctx键=%s | %r" %
                           (getattr(code, "co_filename", "") + ":" + str(getattr(code, "co_firstlineno", "")),
                            list(self._slots), list(ctx), ex))
    # --- 事件步 ---
    def step(self, seg_def):
        self.ev += 1
        self.feed_mode = seg_def["投料"]
        for p in self.pump["拍"]:
            if self.ev % p["mod"] == p["eq"] and p["key"] == "投料": self.feed_mode = p["val"]
        self._alive_n = sum(1 for x in self.cells if x.alive)
        self.build_ns()
        self._slots = {}; self._cur_cell = None   # 槽位按事件清空,不跨事件泄漏
        for k in list(vars(self)):               # 上事件遗留槽位属性一并清,防止遮蔽同名函数
            if k in self._funcs: delattr(self, k)
        self.rec = {"ev": self.ev, "seg": seg_def["seg"], "feed": None, "absorb": [], "decay": [],
                    "dead": [], "contacts": [], "repro": [], "frags_new": 0, "frag_spawn": [],
                    "dead_bodies": {}}
        for stname in self.pump["环"]:
            for token in self.pump["步"][stname]:
                if token == "记场": self.do_record(); continue
                self.exec_rule(token)
        return self.rec
    def exec_rule(self, name):
        dom_cl, body = self._rules[name]
        for entity in self.domain(dom_cl):
            ctx = dict(entity)
            for k, d in body:
                if not self.clause(k, d, ctx): break
    # --- 微指令 ---
    def clause(self, key, d, ctx):
        if key == "筛": return bool(self.evalcode(d, ctx))
        if key == "清":
            if self.evalcode(d, ctx): self.remove_ctx_entity(ctx)
            return True
        if key == "定":
            for k, code in d:
                v = self.evalcode(code, ctx)
                if k.startswith("$"):
                    if k[1:] in self._funcs or k[1:] in self._E:
                        raise SrcError("槽位名遮蔽通用机名,拒绝执行: " + k)
                    setattr(self, k[1:], v); self._slots[k[1:]] = v
                else: ctx[k] = v
            return True
        if key == "改":
            for path, op, code in d: self.assign(path, op, self.evalcode(code, ctx), ctx)
            return True
        if key == "增":
            for path, op, code in d: self.assign(path, op, self.evalcode(code, ctx), ctx)
            return True
        if key == "生":
            kind, kv = d
            self.spawn(kind, [(k, self.evalcode(c, ctx)) for k, c in kv], ctx); return True
        if key == "账":
            name, kv = d
            dd = {k: self.evalcode(c, ctx) for k, c in kv}
            if name == "stim": self.rec["stim"] = dd
            elif name == "react":
                self.rec.setdefault("react", []).append(dd); self.cnt["reactions"] = self.cnt.get("reactions", 0) + 1
                self.mem_react.append({"胞": dd["胞"], "符": dd["符"], "ev": self.ev,
                                       "模": dd.get("模", ""), "强": dd.get("强"),
                                       "维": dict(dd.get("维") or {}),
                                       "激": dd.get("激"), "sha": sha16(str(dd.get("激")) + str(dd.get("符")) + str(self.ev))})   # r79 身体记忆 → 记忆库(事件级,可回查)
            elif name == "wupd": self.rec.setdefault("wupd", []).append(dd)
            elif name == "reduce":
                self.rec.setdefault("reduce", []).append(dd)
                if dd["符"]: self.cnt["reduces"] = self.cnt.get("reduces", 0) + 1
            elif name == "fuse": self.rec.setdefault("fuse", []).append(dd); self.cnt["fuses"] = self.cnt.get("fuses", 0) + 1
            elif name == "solve": self.rec.setdefault("solve", []).append(dd)
            elif name == "pick":
                self.rec.setdefault("pick", []).append(dd)
                if dd["量"] > 0: self.cnt["frags_picked"] += 1
                # v2 借阅制:吃碎只领借阅证,不改任何记忆归属。碎 id 实名 F{ev}_{死者胞}_{off}
                parts = str(dd.get("碎", "")).split("_")
                if len(parts) == 3 and parts[0].startswith("F"):
                    try: dead = int(parts[1])
                    except ValueError: dead = None
                    if dead is not None and dead != dd["胞"] and not any(
                            b["借者"] == dd["胞"] and b["原主"] == dead for b in self.borrow):
                        self.borrow.append({"借者": dd["胞"], "原主": dead, "ev": self.ev})
                        self.rec.setdefault("borrow", []).append({"借者": dd["胞"], "原主": dead})
            elif name == "feed": self.rec["feed"] = dd
            elif name == "尸": self.rec["dead_bodies"][dd["胞"]] = dd["身"]
            elif name == "contacts": self.rec["contacts"].append(dd["对"]); self.cnt["contacts"] += 1
            elif name == "dead":
                cc = self.cell_by(dd["胞"]); cc.died = self.ev
                dd = dict(dd); dd["死储"] = cc.reserve      # 衰后真实储量,死因凭据
                self.rec["dead"].append(dd["胞"]); self.rec.setdefault("dead_detail", []).append(dd)
                self.cnt["deaths"] += 1
            elif name == "absorb":
                self.rec["absorb"].append(dd)
                if dd["份"] > 0: self.cnt["absorptions"] += 1
                self.cnt["bites"] += dd["字节"]
                if str(dd["源"]).startswith("F"): self.cnt["frags_picked"] += 1
            elif name == "repro":
                dd["母纹"] = sha16(self.cells[dd["母"]].body)
                dd["女纹"] = sha16(self.cells[dd["女"]].body)
                self.rec.setdefault(name, []).append(dd); self.cnt["fissions"] += 1
            else: self.rec.setdefault(name, []).append(dd)
            return True
        if key == "痕":
            kind, kv = d
            dd = {k: self.evalcode(c, ctx) for k, c in kv}
            ci = ctx["胞"].i if "胞" in ctx else ctx.get("i")
            c = self.cell_by(ci)
            t = {"t": self.ev, "src": dd["源"], "kind": kind, "偏0": dd.get("偏0"), "偏1": dd.get("偏1"),
                 "块": dd.get("块"), "head": sha16(c.head() + str(dd["源"]) + str(self.ev))}
            c.traces.append(t); c.srcset.add(str(dd["源"]))
            return True
        raise SrcError("未知微指令: " + key)
    # --- 域 ---
    def _rank(self):
        """w／wb 逐维非支配分层：不把两维加成标量，同值同层。

        支配必须满足两维均不劣且至少一维严格更强；互有胜负者同处第一层。
        支配者必在当前排序的前段，层号沿真实支配关系递推；只读，不改任何胞。
        """
        if getattr(self, "_rank_cache", None) is not None: return self._rank_cache
        alive = sorted([c for c in self.cells if c.alive],
                       key=lambda c: (-float(c.w), -float(c.wb), c.i))
        名次 = {}
        已排 = []
        for c in alive:
            前层 = []
            for d in 已排:
                不劣 = float(d.w) >= float(c.w) and float(d.wb) >= float(c.wb)
                严格 = float(d.w) > float(c.w) or float(d.wb) > float(c.wb)
                if 不劣 and 严格:
                    前层.append(名次[d.i])
            名次[c.i] = 1 + max(前层, default=0)
            已排.append(c)
        self._rank_cache = 名次
        return self._rank_cache
    def _multi2(self, i, f, m):
        """六维并列证词 → 逻辑接口辨认。维与维之间不合成加权总分。
        v2:第6维=借阅库(吃碎领证,原主条目只读);支持与冲突并存时回落「自身库+借阅库」并列占比。"""
        c = self.cell_by(i)
        vs = []
        vs.append(self._ns["维证"]([dict(x) for x in self.mem_react if x["胞"] == i], f))          # 1 自身全库
        vs.append(self._ns["维证"]([dict(x) for x in self.mem_react
                                    if x["胞"] != i and self.cell_by(x["胞"]).gen == c.gen], f))   # 2 同代他人库
        vs.append(self._ns["维证"]([{"符": r["符"]} for r in self.rec.get("react", []) if r["胞"] == i], f))  # 3 本拍现场
        vs.append(1 if (c.body and f == ("1" if len(c.body) >= 2 and c.body[-1] == c.body[-2] else "0")) else -1)  # 4 式身确定项
        vs.append(self._ns["维证"]([dict(x) for x in self.mem_react
                                    if x["胞"] == i and x.get("模", "") == m], f))               # 5 同模态库
        owners = {b["原主"] for b in self.borrow if b["借者"] == i}
        vs.append(self._ns["维证"]([dict(x) for x in self.mem_react if x["胞"] in owners], f))     # 6 借阅库
        if 1 in vs and -1 not in vs: return 1
        if -1 in vs and 1 not in vs: return 0
        h = [x for x in self.mem_react if x["胞"] == i]
        if owners: h = h + [x for x in self.mem_react if x["胞"] in owners]
        return round(sum(1 for x in h if x["符"] == f) / len(h), 6) if h else 0.0
    def domain(self, first):
        _, _, dom = first.partition("="); dom = dom.strip()
        alive = [c for c in self.cells if c.alive]
        e = self.env
        if dom == "单": yield {}; return
        if dom == "活式":
            for c in alive:
                self._cur_cell = c
                yield self.cellvars(c)
            return
        if dom == "激":
            for st in list(self.stims): yield {"源": Dot(st), "_src": st, "_srclist": self.stims}
            return
        if dom == "碎近":
            self._gone = set()      # 本步已被吃掉的碎片不再重复上账（一物不得两吃）
            live_now = [c for c in self.cells if c.alive]   # 活式表随本步裂殖/死亡实时更新
            for f in list(self.frags):
                if id(f) in self._gone: continue
                r2p = e["解"]["拾半径"] ** 2
                nears = [c for c in live_now if (c.x - f["位"][0]) ** 2 + (c.y - f["位"][1]) ** 2 <= r2p]
                if not nears: continue
                # 不代选最近胞：域把全部够得着的活式都摆出来,由律条自己筛,筛不上就没人吃
                for c in nears:
                    if not c.alive or id(f) in self._gone: continue
                    d = {k: getattr(c, k) for k in Cell.__slots__}; d["身长"] = len(c.body)
                    self._cur_cell = c
                    # _cell 持活对象引用：域是生成器,上一轮 yield 之后本步可能已裂殖,
                    # 快照会过期；求值/赋值一律以活对象为准,账才不会记到易主后的胞号上。
                    yield {"源": Dot(f), "胞": Dot(d), "_src": f, "_srclist": self.frags, "_cell": c,
                           "i": c.i, "身": c.body, "储": c.reserve, "身长": len(c.body), "权": c.w}
            return
        if dom == "成对":
            r2 = e["场"]["接触半径"] ** 2
            for A, C in self.near_pairs(alive, r2):
                yield {"甲": A.i, "乙": C.i, "距": math.sqrt((A.x - C.x) ** 2 + (A.y - C.y) ** 2)}
            return
        m = re.match(r"^源近\[(榜|碎)\]$", dom)
        if m:
            lst = self.sources if m.group(1) == "榜" else self.frags
            for s in list(lst):
                r2a = e["供"]["吸纳半径"] ** 2
                nears = [c for c in alive if (c.x - s["位"][0]) ** 2 + (c.y - s["位"][1]) ** 2 <= r2a]
                for c in nears:
                    d = {k: getattr(c, k) for k in Cell.__slots__}; d["身长"] = len(c.body)
                    yield {"源": _dot_src(s, self.manifest), "胞": Dot(d), "_src": s, "_srclist": lst,
                           "距": math.hypot(c.x - s["位"][0], c.y - s["位"][1]),
                           "近数": len(nears), "活数": len(alive)}
            return
        if dom == "源榜":
            for s in list(self.sources): yield {"源": _dot_src(s, self.manifest), "_src": s, "_srclist": self.sources}
            return
        if dom == "碎片":
            for f in list(self.frags): yield {"源": Dot(f), "_src": f, "_srclist": self.frags}
            return
        raise SrcError("未知域: " + dom)
    def near_pairs(self, alive, r2):
        # 空间网格：格边长＝接触半径本身（sqrt(r2)），每胞只扫 3×3 邻格。
        # 复杂度 O(n·k)（k=邻格内胞数），不是 O(n²)；距离仍逐对校验，结果与暴力全扫等价。
        # 不硬编码格边长：接触半径改了网格跟着走，否则会漏对（半径>格边长时邻格不够）。
        side = math.sqrt(r2) if r2 > 0 else 1.0
        if side <= 0:
            side = 1.0
        g = {}
        for c in alive: g.setdefault((int(c.x // side), int(c.y // side)), []).append(c)
        seen = set()
        for c in alive:
            kx, ky = int(c.x // side), int(c.y // side)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for o in g.get((kx + dx, ky + dy), ()):
                        if o.i <= c.i: continue
                        key = (c.i, o.i)
                        if key in seen: continue
                        seen.add(key)
                        if (c.x - o.x) ** 2 + (c.y - o.y) ** 2 <= r2: yield (c, o)
    def solve_value(self, body, w):
        """通用求值器：把式身当分子链逐符结转,返回未解尽的余值(带符号)。
        不认括号配对、不认任何具体式形、不查表。每个符只按自己的结转规则往下走：
          I  = 一个未解的自身,携带私域权重 w 作为待解量
          (  = 开口,把当前待解量取反后继续(开口即欠,故翻转)
          1  = 已解出的实,冲抵待解量
          0  = 已解出的虚,追加待解量
        余值≠0 = 还在求解中(式子活着就是在求)；两式余值互为相反才可相接成复态。
        宿主不判等、不代配、不补解。"""
        # r70 分号归一：; 是底层并列(共生 甲;乙)。底层读得出分号：
        # 各支独立结转(支内规则与原版逐字一致),总支=各支余值之和。
        # 并列不揉总分：各支余值可分辨(solve_parts),冲抵只在求值总和层面,不改式身。
        # 全角 ；（） 在入身时已归一为 ;()（assign/spawn 归一钩子）。
        if ";" in body:
            return round(sum(self.solve_value(p, w) for p in body.split(";")), 6)
        v = 0.0
        for ch in body:
            if ch == "I": v += w
            elif ch == "(": v = -v
            elif ch == "1": v -= 1.0
            elif ch == "0": v += 1.0
        return round(v, 6)
    def solve_parts(self, body, w):
        """分号并列各支独立余值。支间不互相冲抵判定,供账/痕分辨用。"""
        return [self.solve_value(p, w) for p in body.split(";")]
    def _near_stim(self):
        c = getattr(self, "_cur_cell", None)
        if c is None: return []
        r2 = self.env["场"]["刺激半径"] ** 2
        return [st for st in self.stims
                if (c.x - st["位"][0]) ** 2 + (c.y - st["位"][1]) ** 2 <= r2]
    def _stim_强(self, st):
        """新激取多维里最强单维（不是总分）；旧档无维时回落旧强。"""
        if isinstance(st, dict):
            维 = st.get("维")
            if isinstance(维, dict) and 维:
                return 维强(维)
            return float(st.get("强", 0.0))
        return 0.0
    def _near_stim_count(self):
        return len(self._near_stim())
    def cellvars(self, c):
        return {"i": c.i, "储": c.reserve, "身": c.body, "身长": len(c.body), "x": c.x, "y": c.y,
                "代": c.gen, "活": 1 if c.alive else 0, "权": c.w, "老本": c.nest, "备忘": c.wb,
                "新": Dot({"i": len(self.cells)}), "料": None}
    def _obj(self, path, ctx):
        if path.startswith("胞."): return self.cell_by(ctx["胞"].i), path[2:]
        if ctx.get("_cell") is not None and path in ("身", "储", "x", "y", "代", "活", "权", "老本"):
            f = {"身": "body", "储": "reserve", "权": "w", "活": "alive", "老本": "nest"}.get(path, path)
            return ctx["_cell"], f
        if path.startswith("源."): return ctx["_src"], path[2:]
        if path in ("身", "储", "x", "y", "代", "活"): return self.cell_by(ctx["i"]), path
        if path == "权": return self.cell_by(ctx["i"]), "w"
        if path == "备忘": return self.cell_by(ctx["i"]), "wb"
        if path == "老本": return self.cell_by(ctx["i"]), "nest"
        m = re.match(r"^(身|储|权|活|x|y|代)\((甲|乙)\)$", path)
        if m:
            f = {"身": "body", "储": "reserve", "权": "w", "活": "alive",
                 "x": "x", "y": "y", "代": "gen"}[m.group(1)]
            return self.cell_by(ctx[m.group(2)]), f
        if path == "游标": return self, "cursor"
        raise SrcError("不可赋值: " + path)
    def assign(self, path, op, val, ctx):
        obj, attr = self._obj(path, ctx)
        def _comb(cur, op, val):
            if op == "+=": return cur + val
            if op == "-=": return cur - val
            if op == "*=": return cur * val
            if op == "/=": return cur / val
            return val
        if attr in ("储", "reserve"):
            obj.reserve = round(_comb(obj.reserve, op, val), 6)
        elif attr == "nest":
            obj.nest = round(_comb(obj.nest, op, val), 6)
        elif attr in ("身", "body"):
            nv = _comb(obj.body, op, val)
            # r70 行首归一：全角分号/括号入身即归一为半角,底层永远读得出并列与吞噬
            obj.body = nv.replace("；", ";").replace("（", "(").replace("）", ")") if isinstance(nv, str) else nv
        elif attr == "w":
            obj.w = round(_comb(obj.w, op, val), 6)
        elif attr == "wb":
            obj.wb = _comb(obj.wb, op, val)   # 工作备忘保留完整浮点增量；基础权 w 一字不改
        elif attr in ("活", "alive"):
            was = obj.alive; obj.alive = bool(val)
            if was and not obj.alive and obj.i not in self.rec.get("dead", []):
                # 相接退场：并入复态,非饿死,不拆碎片
                self.rec.setdefault("merged_out", []).append(obj.i)
                self.cnt["merged_out"] = self.cnt.get("merged_out", 0) + 1
        elif isinstance(obj, dict): obj[attr] = _comb(obj.get(attr), op, val)   # 源实体(激/碎)字段
        else: setattr(obj, attr, _comb(getattr(obj, attr), op, val))
    def cell_by(self, i):
        for c in self.cells:
            if c.i == i: return c
        raise SrcError("无此胞: %s" % i)
    def remove_ctx_entity(self, ctx):
        if "_src" in ctx and "_srclist" in ctx:
            lst, tgt = ctx["_srclist"], ctx["_src"]
            if hasattr(self, "_gone"): self._gone.add(id(tgt))
            for k, it in enumerate(lst):     # 按身份删,不用 dict.__eq__(不可哈希,remove 会静默失败)
                if it is tgt: del lst[k]; return
    def spawn(self, kind, kv, ctx):
        kv = dict(kv)
        if kind == "激":
            维 = kv.get("维") if isinstance(kv.get("维"), dict) else {}
            强 = 维强(维) if 维 else float(kv.get("强", 0.0))
            st = {"id": kv["id"], "强": 强, "sha": kv["sha"],
                  "位": kv["位"], "寿": int(kv["寿"]),
                  "模": str(kv.get("模", ""))}
            if 维:
                st["维"] = {str(k): float(x) for k, x in 维.items()}
            self.stims.append(st)
            return
        if kind == "源":
            料 = kv.get("料") or getattr(self, "料", None)
            料 = 料._d if isinstance(料, Dot) else 料
            self.sources.append({"id": kv["id"], "料": 料["序"], "mat": 料["sha16"], "位": kv["位"],
                                 "寿": kv["寿"], "每": kv["每"], "余": kv["余"], "偏": kv["偏"]})
        elif kind == "胞":
            d = Cell(len(self.cells), self.rng, self.env)
            _b = kv["身"]
            d.body = _b.replace("；", ";").replace("（", "(").replace("）", ")") if isinstance(_b, str) else _b
            d.reserve = float(kv["储"]); d.x = float(kv["x"]); d.y = float(kv["y"])
            d.nest = float(kv.get("老本", 0.0))   # r71 融合/裂殖老本随母转账,不凭空生
            d.gen = int(kv["代"]); d.parent = kv.get("母"); d.born = self.ev
            d.w = float(kv.get("权", 1.0))
            d.fingerprint = sha16(d.body)   # CG3 代际指纹：逻辑全量继承后可逐代比对
            self.cells.append(d); ctx["新"] = Dot({"i": d.i, "纹": d.fingerprint}); ctx["_newcell"] = d
        elif kind == "碎":
            body = kv.get("身", ctx.get("身", ""))
            kou = int(kv.get("口", 64)); bsha = sha16(body)
            ci = ctx.get("i", -1); n_new = 0
            for off in range(0, len(body), kou):
                ch = body[off:off + kou]; fid = "F%d_%d_%d" % (self.ev, ci, off)
                self.frags.append({"id": fid, "容": ch, "余": 1.0,
                                   "寿": int(self.env["解"].get("碎寿", 4)),
                                   "位": [ctx.get("x", 0), ctx.get("y", 0)],
                                   "源": "body:%s:%d" % (bsha, off)})
                self.rec["frag_spawn"].append({"id": fid, "off0": off, "off1": off + len(ch), "sha": sha16(ch)})
                n_new += 1
            self.rec["frags_new"] = self.rec.get("frags_new", 0) + n_new
    def do_record(self):
        self.merged_set = getattr(self, "merged_set", set()) | set(self.rec.get("merged_out", []))
        _mo = self.merged_set      # 并入退场是终身状态,不是本事件状态
        self.rec["bodies_sha"] = [sha16(c.body) + ("" if c.alive else (":并" if c.i in _mo else ":死"))
                                  for c in self.cells]
        sv = self.rec.get("solve", [])
        self.rec["solve_n"] = len(sv)
        self.rec["solve_nz"] = sum(1 for s in sv if abs(s["解"]) > 1e-9)
        self.rec["solve_neg"] = sum(1 for s in sv if s["解"] < -1e-9)
        self.rec["solve_absmax"] = max((abs(s["解"]) for s in sv), default=0.0)
        self.rec["unsolved_n"] = sum(1 for s in self.rec.get("solve", []) if abs(s["解"]) > 1e-9)
        self.rec["bodies_len"] = [len(c.body) for c in self.cells]
        self.rec["weights"] = [c.w for c in self.cells]          # 权重必须进落盘,否则断点/探针看不见权重
        self.rec["stims_left"] = len(self.stims)
        self.rec["stims_sha"] = sha16(repr([(s["id"], s.get("维") or s.get("强"), s["寿"], s["位"]) for s in self.stims]))
        self.rec["frags"] = [sha16(f["id"] + f["容"]) for f in self.frags]
        self.rec["alive"] = sum(1 for c in self.cells if c.alive)
        self.rec["frags_left"] = len(self.frags)
        self.rec["rng"] = sha16(repr(self.rng.getstate()))
        payload = json.dumps(self.rec, sort_keys=True, ensure_ascii=False)
        self.rec["prev_hash"] = self.prev_hash; self.rec["hash"] = sha16(self.prev_hash + payload)
        self.prev_hash = self.rec["hash"]

# ---------- 断点与恢复（新进程读档）----------
def snapshot(sim):
    return {"ev": sim.ev, "cursor": sim.cursor, "prev_hash": sim.prev_hash,
            "rng": list(sim.rng.getstate()), "sources": [dict(x) for x in sim.sources], "frags": [dict(x) for x in sim.frags],
            "stims": [dict(x) for x in sim.stims],
            # r70 修复：并入退场是终身状态,必须入档,否则恢复后"并"误标"死"(r70 exp104 实测反例)
            "merged_set": sorted(getattr(sim, "merged_set", set())),
            "mem_react": list(getattr(sim, "mem_react", [])),
            "borrow": list(getattr(sim, "borrow", [])),
            "cells": [{k: (sorted(v) if k == "srcset" else v) for k, v in
                       ((k, getattr(c, k)) for k in Cell.__slots__)} for c in sim.cells]}
def restore(sim, st):
    sim.ev = st["ev"]; sim.cursor = st["cursor"]; sim.prev_hash = st["prev_hash"]
    rng = st["rng"]
    sim.rng.setstate((rng[0], tuple(int(x) for x in rng[1]), None if len(rng) < 3 else rng[2]))
    sim.sources = st["sources"]; sim.frags = st["frags"]; sim.stims = st.get("stims", [])
    sim.merged_set = set(st.get("merged_set", []))
    sim.mem_react = st.get("mem_react", [])
    sim.borrow = st.get("borrow", [])
    sim.cells = []
    for d in st["cells"]:
        c = object.__new__(Cell)
        for k in Cell.__slots__:
            if k == "fingerprint" and k not in d:
                c.fingerprint = sha16(c.body)   # 旧断点无指纹：按当时身体补
            else:
                setattr(c, k, d[k])
        c.srcset = set(d["srcset"])
        sim.cells.append(c)
    return sim
def run_pump_cont(sim, pump, out_path):
    total = sum(s["事件"] for s in pump["段"])
    f = open(out_path, "w", encoding="utf-8")
    while sim.ev < total:
        rec = sim.step(seg_at(pump, sim.ev + 1))
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if sim.ev % 2000 == 0: print("PROGRESS ev=%d" % sim.ev, file=sys.stderr, flush=True)
    f.close()
def seg_at(pump, ev):
    acc = 0
    for s in pump["段"]:
        acc += s["事件"]
        if ev <= acc: return s
    raise SrcError("事件号越界")
def run_pump(cells0, env, pump, manifest, checkpoints=None, out_path=None):
    sim = Sim(cells0, env, pump, manifest)
    hashes = []; ckpts = {}
    total = sum(s["事件"] for s in pump["段"])
    f = open(out_path, "w", encoding="utf-8") if out_path else None
    while sim.ev < total:
        rec = sim.step(seg_at(pump, sim.ev + 1))
        hashes.append(rec["hash"])
        if f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if sim.ev % 2000 == 0: print("PROGRESS ev=%d" % sim.ev, file=sys.stderr, flush=True)
        if checkpoints and sim.ev in checkpoints: ckpts[sim.ev] = snapshot(sim)
    if f: f.close()
    return sim, hashes, ckpts
def stats(sim):
    d = {"events": sim.ev, "alive_end": sum(1 for c in sim.cells if c.alive),
         "total_cells": len(sim.cells)}
    d.update(sim.cnt)
    return d
def dump(path, logs):
    with open(path, "w", encoding="utf-8") as f:
        for r in logs: f.write(json.dumps(r, ensure_ascii=False) + "\n")
def read_hashes(path):
    return [json.loads(x)["hash"] for x in open(path, encoding="utf-8")]
def subprocess_run_resume(bp, tail_path):
    import subprocess
    r = subprocess.run([sys.executable, os.path.abspath(__file__), "resume",
                        os.path.join(BASE, "断点恢复件", "checkpoint-%d.json" % bp),
                        os.path.join(BASE, "03_事件泵源式.txt"), tail_path],
                       capture_output=True, text=True)
    open(os.path.join(BASE, "断点恢复件", "resume-%d.stderr" % bp), "w").write(r.stderr)
    return r.returncode
def main():
    cells0, env = load_cell_source(), load_env_source()
    manifest = load_manifest()
    pump = load_pump_source(os.path.join(BASE, "03_事件泵源式.txt"))
    pump_ctl = load_pump_source(os.path.join(BASE, "03_事件泵源式_冻结对照.txt"))
    bps = sorted({pump["序"].get("断点", 0), pump["序"].get("断点二", 0)} - {0})
    exp_path = os.path.join(BASE, "06_事件日志_Wlive.jsonl")
    sim_f, hashes_f, ckpts = run_pump(cells0, env, pump, manifest, checkpoints=set(bps), out_path=exp_path)
    resume = {}
    for b in bps:
        json.dump(ckpts[b], open(os.path.join(BASE, "断点恢复件", "checkpoint-%d.json" % b), "w"), ensure_ascii=False)
        tail_path = os.path.join(BASE, "断点恢复件", "tail-%d.jsonl" % b)
        rc = subprocess_run_resume(b, tail_path)
        resume[str(b)] = {"new_process_rc": rc,
                          "hash_match": read_hashes(tail_path) == hashes_f[b:]}
    ctl_path = os.path.join(BASE, "07_事件日志_Wfrozen.jsonl")
    sim_c, _, _ = run_pump(cells0, env, pump_ctl, manifest, out_path=ctl_path)
    summary = {"W_live": stats(sim_f), "W_frozen": stats(sim_c),
               "断点恢复_新进程": resume,
               "源式封存": {n: sha16(open(os.path.join(BASE, n), "rb").read())
                         for n in ["01_细胞源式主件.txt", "02_环境源式主件.txt", "03_事件泵源式.txt",
                                   "03_事件泵源式_冻结对照.txt", "04_榜样输入清单.json"]},
               "种子": pump["序"]["种子"]}
    json.dump(summary, open(os.path.join(BASE, "summary.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False))
if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "resume":
        cells0, env = load_cell_source(), load_env_source()
        manifest = load_manifest()
        st = json.load(open(sys.argv[2], encoding="utf-8"))
        pump = load_pump_source(sys.argv[3])
        sim = restore(Sim(cells0, env, pump, manifest), st)
        total = sum(s["事件"] for s in pump["段"])
        run_pump_cont(sim, pump, sys.argv[4])
    elif len(sys.argv) > 1 and sys.argv[1] == "run":
        cells0, env = load_cell_source(), load_env_source()
        manifest = load_manifest()
        pump = load_pump_source(sys.argv[2])
        sim = Sim(cells0, env, pump, manifest)
        run_pump_cont(sim, pump, sys.argv[3])
    else:
        main()
