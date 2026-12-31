# -*- coding: utf-8 -*-
"""多模态信号分解工具库。

只提供文本/图像/声音的并列维分解与 OCR 缓存读取，供附件和膜调用。
本文件没有可执行主入口，也不含旧细胞、事件泵、Sim、断点或训练算法。
"""
import hashlib, os, math, re, io, struct, wave

BASE = os.path.dirname(os.path.abspath(__file__))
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


