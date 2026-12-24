# -*- coding: utf-8 -*-
"""权重库（可选项）：离线读取外部权重 → 取 embedding → 自动转维表。

纪律（判据 CL）：
- 独立开关：配置 `外部权重.开` 默认 False；不开则整条通路拒绝，不影响其它入流。
- 过滤通道：维名白名单 / 数量上限 / 非零阈，三层过滤，进来的维先过闸。
- 保留更换方式：换库只改配置 `库径/图库径`，`探测` 自动识别格式，不改代码；
  换库撞前缀时按内容指纹自动改用 `文2_`/`图2_` 等新前缀（`权重库_前缀表.json` 记归属）。
- 前台只读：提供只读列举/查询；开关与换库仍由配置文件决定，不在前台操作。
- 只借反馈（embedding 当维），不借推理（不让它代答）。
"""
import hashlib
import io
import json
import os

默认配置 = {"开": False, "库径": "", "图库径": "", "层": "embed", "维前缀": "ext", "图前缀": "图",
          "白名单": [], "上限": 64, "非零阈": 0.0, "源": "外部"}
配置路径 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "权重库.json")


def 读配置(路径=None):
    """读 `权重库.json`（可选）；没有就用默认（开=False）。配置只影响本模块，不进账。"""
    cfg = dict(默认配置)
    p = 路径 or 配置路径
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as f:
                cfg.update(json.load(f) or {})
        except Exception:
            pass
    for k in ("库径", "图库径"):
        v = str(cfg.get(k) or "")
        if v and not os.path.isabs(v):
            cfg[k] = os.path.normpath(os.path.join(os.path.dirname(配置路径), v))
    return cfg


_前缀表名 = "权重库_前缀表.json"
_前缀表缓存 = {}


def _库指纹(库径, 文件们):
    """内容指纹：文件名+大小+首尾各 1MiB。换库即变，同库挪位置不变。"""
    d = 库径 if os.path.isdir(库径) else os.path.dirname(os.path.abspath(库径))
    h = hashlib.sha1()
    for 名 in 文件们:
        p = os.path.join(d, 名)
        if not os.path.isfile(p):
            return None
        sz = os.path.getsize(p)
        h.update(("%s|%d|" % (名, sz)).encode("utf-8"))
        with open(p, "rb") as f:
            h.update(f.read(1024 * 1024))
            if sz > 2 * 1024 * 1024:
                f.seek(-1024 * 1024, os.SEEK_END)
                h.update(f.read(1024 * 1024))
    return h.hexdigest()[:16]


def _前缀表路径():
    return os.path.join(os.path.dirname(配置路径), _前缀表名)


def _前缀表(路径):
    if 路径 in _前缀表缓存:
        return _前缀表缓存[路径]
    表 = {}
    if os.path.isfile(路径):
        try:
            with open(路径, encoding="utf-8") as f:
                表 = json.load(f) or {}
        except Exception:
            表 = {}
    _前缀表缓存[路径] = 表
    return 表


def _存前缀表(路径, 表):
    try:
        with open(路径, "w", encoding="utf-8") as f:
            json.dump(表, f, ensure_ascii=False, indent=2, sort_keys=True)
    except Exception:
        pass


def _定前缀(类, 基础, 库径, 文件们, 白名单=None):
    """换库自动隔离（判据 CL11）：同指纹保持原前缀；新库撞旧前缀就自动换名。"""
    if 白名单:
        return 基础                              # 显式白名单掌名，不改前缀
    fp = _库指纹(库径, 文件们)
    if not fp:
        return 基础
    路径 = _前缀表路径()
    表 = _前缀表(路径)
    区 = 表.setdefault(类, {})
    if fp in 区:
        return 区[fp]
    已占 = set(区.values())
    if 基础 not in 已占:
        前缀 = 基础
    else:
        n = 2
        while ("%s%d_" % (基础, n)) in 已占:
            n += 1
        前缀 = "%s%d_" % (基础, n)
    区[fp] = 前缀
    _存前缀表(路径, 表)
    return 前缀


def 探测(库径):
    """自动检测：文件在不在、什么格式、依赖齐不齐。返回 {"可用","类型","原因"}。"""
    if not 库径:
        return {"可用": False, "原因": "未配置库径"}
    if os.path.isdir(库径):
        d = 库径
        文齐 = os.path.isfile(os.path.join(d, "model.onnx")) and os.path.isfile(os.path.join(d, "vocab.txt"))
        图齐 = os.path.isfile(os.path.join(d, "vision.onnx"))
        if not 文齐 and not 图齐:
            return {"可用": False, "原因": "目录缺 model.onnx+vocab.txt 或 vision.onnx", "库径": d}
        try:
            import onnxruntime  # noqa: F401
            import numpy  # noqa: F401
            return {"可用": True, "类型": "onnx-bert" if 文齐 and not 图齐 else "onnx-clip" if 图齐 and not 文齐 else "onnx-bert+clip", "库径": d}
        except ImportError:
            return {"可用": False, "原因": "缺 onnxruntime/numpy 依赖"}
    if not os.path.isfile(库径):
        return {"可用": False, "原因": "文件不存在", "库径": 库径}
    扩 = os.path.splitext(库径)[1].lower()
    if 扩 == ".safetensors":
        try:
            import safetensors  # noqa: F401
            return {"可用": True, "类型": "safetensors"}
        except ImportError:
            return {"可用": False, "类型": "safetensors", "原因": "缺 safetensors 依赖"}
    if 扩 == ".gguf":
        try:
            import gguf  # noqa: F401
            return {"可用": True, "类型": "gguf"}
        except ImportError:
            return {"可用": False, "类型": "gguf", "原因": "缺 gguf 依赖"}
    return {"可用": False, "类型": 扩, "原因": "未支持的格式"}


def 转维(向量, 前缀="ext", 白名单=None, 上限=64, 非零阈=0.0):
    """稠密向量 → 维表，过三层过滤闸：白名单 → 非零阈 → 上限。

    上限按下标取值（旧行为，保验收）；外部库默认用 `取维` 走 `_转维强维` 取强项。
    """
    出 = {}
    for i, x in enumerate(向量):
        名 = "%s%d" % (前缀, i)
        if 白名单 and 名 not in 白名单:
            continue
        v = float(x)
        if abs(v) <= float(非零阈):
            continue                      # 过滤近零维
        出[名] = v
        if len(出) >= int(上限):
            break                          # 过滤超维
    return 出


def _转维强维(向量, 前缀="ext", 白名单=None, 上限=64, 非零阈=0.0):
    """外部库专用：按 |值| 取最强的若干维（维度无先后序，不能只按下标截断）。"""
    候选 = []
    for i, x in enumerate(向量):
        名 = "%s%d" % (前缀, i)
        if 白名单 and 名 not in 白名单:
            continue
        v = float(x)
        if abs(v) <= float(非零阈):
            continue
        候选.append((abs(v), i, 名, v))
    候选.sort(key=lambda t: (-t[0], t[1]))
    出 = {}
    for _, _, 名, v in 候选[:int(上限)]:
        出[名] = v
    return 出


def 列举(配置=None):
    """只读列举可用权重库：扫 `模型库/*` + 配置里的库径/图库径，自动识别类型与启用状态。

    不改配置、不加载权重；每次现读 `权重库.json`，新增目录/换库自动进列表（判据 CV）。
    """
    cfg = 读配置()
    if isinstance(配置, dict):
        cfg.update(配置)
    roots = []
    base = os.path.join(os.path.dirname(配置路径), "模型库")
    if os.path.isdir(base):
        for name in sorted(os.listdir(base)):
            d = os.path.join(base, name)
            if os.path.isdir(d):
                roots.append(d)
    for k in ("库径", "图库径"):
        v = str(cfg.get(k) or "")
        if not v:
            continue
        d = v if os.path.isdir(v) else os.path.dirname(v)
        if d:
            roots.append(d)
    seen = set()
    dirs = []
    for d in roots:
        rp = os.path.realpath(d)
        if rp in seen or not os.path.isdir(rp):
            continue
        seen.add(rp)
        dirs.append(rp)
    表 = _前缀表(_前缀表路径())
    项 = []
    for d in dirs:
        try:
            文件们 = sorted(f for f in os.listdir(d)
                         if os.path.isfile(os.path.join(d, f)) and
                         (f.endswith((".onnx", ".safetensors", ".gguf")) or
                          f in ("vocab.txt", "tokenizer.json", "tokenizer_config.json")))
        except OSError:
            continue
        if not any(f.endswith((".onnx", ".safetensors", ".gguf")) for f in 文件们):
            continue
        探 = 探测(d)
        前缀 = {}
        fp文 = _库指纹(d, ("model.onnx", "vocab.txt"))
        if fp文:
            p = (表.get("词") or {}).get(fp文)
            if p:
                前缀["文"] = p
        fp图 = _库指纹(d, ("vision.onnx",))
        if fp图:
            p = (表.get("图") or {}).get(fp图)
            if p:
                前缀["图"] = p
        配置命中 = False
        for k in ("库径", "图库径"):
            v = str(cfg.get(k) or "")
            if not v:
                continue
            vv = v if os.path.isdir(v) else os.path.dirname(v)
            if vv and os.path.realpath(vv) == d:
                配置命中 = True
                break
        try:
            字节 = sum(os.path.getsize(os.path.join(d, f)) for f in os.listdir(d)
                      if os.path.isfile(os.path.join(d, f)))
        except OSError:
            字节 = 0
        项.append({"名": os.path.basename(d), "径": d,
                  "类型": 探.get("类型", ""), "可用": bool(探.get("可用")),
                  "原因": 探.get("原因", ""), "配置": 配置命中,
                  "启用": bool(cfg.get("开")) and 配置命中,
                  "前缀": 前缀, "文件": 文件们, "字节": 字节})
    项.sort(key=lambda x: (not x["启用"], not x["可用"], x["名"]))
    return {"开": bool(cfg.get("开")), "库径": cfg.get("库径", ""),
            "图库径": cfg.get("图库径", ""), "数": len(项), "项": 项}


def 取维(文, 配置):
    """开关 → 探测 → 取向量 → 转维 全链路；任一步不过都返回 ({}，原因)。"""
    cfg = dict(默认配置)
    cfg.update(配置 or {})
    if not cfg["开"]:
        return {}, "开关未开"
    探 = 探测(cfg["库径"])
    if not 探["可用"]:
        return {}, "探测不可用: " + 探.get("原因", "")
    try:
        向量 = _取句向量(文, cfg)
    except Exception as e:
        return {}, "取向量失败: %s" % e
    前缀 = _定前缀("词", cfg["维前缀"], cfg["库径"], ("model.onnx", "vocab.txt"), cfg.get("白名单"))
    return _转维强维(向量, 前缀, cfg["白名单"], cfg["上限"], cfg["非零阈"]), ""


_库缓存 = {}
_上限长 = 256


def _是CJK(cp):
    return (0x4E00 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF or 0xF900 <= cp <= 0xFAFF
            or 0x3040 <= cp <= 0x30FF or 0xAC00 <= cp <= 0xD7AF)


def _基础切(文):
    """BERT uncased 基础切分：去控制符 → 小写 → 去重音 → 标点/汉字逐字拆开。"""
    import unicodedata
    s = "".join(ch for ch in str(文) if not unicodedata.category(ch).startswith("C"))
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    出 = []
    for ch in s:
        if ch.isspace():
            出.append(" ")
            continue
        cat = unicodedata.category(ch)
        if _是CJK(ord(ch)) or cat.startswith("P") or cat.startswith("S"):
            出.append(" " + ch + " ")
        else:
            出.append(ch)
    return "".join(出).split()


def _分词(词, 词表, 上限=64):
    """贪心 WordPiece；切不动就 [UNK]。"""
    if 词 in 词表:
        return [词]
    出, 起 = [], 0
    while 起 < len(词):
        止, 命中 = min(len(词), 起 + 上限), None
        while 起 < 止:
            段 = 词[起:止]
            if 起 > 0:
                段 = "##" + 段
            if 段 in 词表:
                命中 = 段
                break
            止 -= 1
        if 命中 is None:
            return ["[UNK]"]
        出.append(命中)
        起 = 止
    return 出


def _载库(库径):
    """加载 onnx 会话与词表（按目录缓存，只读）。"""
    d = 库径 if os.path.isdir(库径) else os.path.dirname(os.path.abspath(库径))
    if d in _库缓存:
        return _库缓存[d]
    import onnxruntime as ort
    sess = ort.InferenceSession(os.path.join(d, "model.onnx"), providers=["CPUExecutionProvider"])
    with open(os.path.join(d, "vocab.txt"), encoding="utf-8") as f:
        词表 = {w: i for i, w in enumerate(f.read().splitlines())}
    _库缓存[d] = (sess, 词表)
    return sess, 词表


def _取句向量(文, cfg):
    """借外部权重库的编码器取句向量（只出向量当维，不借它代答）。

    入：文本；出：512 维浮点列表（CLS 池化 + L2 归一，bge 官方口径）。
    """
    import numpy as np
    sess, 词表 = _载库(cfg["库径"])
    词 = ["[CLS]"]
    for w in _基础切(文):
        词 += _分词(w, 词表)
    词 = 词[:_上限长 - 1] + ["[SEP]"]
    未知 = 词表.get("[UNK]", 100)
    ids = [词表.get(t, 未知) for t in 词]
    inp = {"input_ids": np.array([ids], dtype=np.int64),
           "attention_mask": np.ones((1, len(ids)), dtype=np.int64),
           "token_type_ids": np.zeros((1, len(ids)), dtype=np.int64)}
    名 = [i.name for i in sess.get_inputs()]
    入 = {k: v for k, v in inp.items() if k in 名}
    出 = sess.run(None, 入)[0][0]
    向量 = 出[0]                                   # CLS
    范 = float(np.linalg.norm(向量)) or 1.0
    return [float(x) / 范 for x in 向量]


_图库缓存 = {}
# CLIP 官方预处理统计（属于该权重库自带配置，不是模型参数）
_CLIP均值 = (0.48145466, 0.4578275, 0.40821073)
_CLIP标准差 = (0.26862954, 0.26130258, 0.27577711)


def _载图库(库径):
    d = 库径 if os.path.isdir(库径) else os.path.dirname(os.path.abspath(库径))
    if d in _图库缓存:
        return _图库缓存[d]
    import onnxruntime as ort
    sess = ort.InferenceSession(os.path.join(d, "vision.onnx"), providers=["CPUExecutionProvider"])
    _图库缓存[d] = sess
    return sess


def _取图向量(图, cfg):
    """借外部权重库的视觉编码器取图向量：短边缩放 224 → 中心裁 224 → 归一。"""
    import numpy as np
    from PIL import Image
    if isinstance(图, (bytes, bytearray)):
        im = Image.open(io.BytesIO(bytes(图)))
    else:
        im = Image.open(图)
    im = im.convert("RGB")
    w, h = im.size
    s = 224.0 / min(w, h)
    im = im.resize((max(224, int(round(w * s))), max(224, int(round(h * s)))), Image.BILINEAR)
    w, h = im.size
    l, t = (w - 224) // 2, (h - 224) // 2
    im = im.crop((l, t, l + 224, t + 224))
    a = np.asarray(im, dtype=np.float32) / 255.0
    a = (a - np.array(_CLIP均值, dtype=np.float32)) / np.array(_CLIP标准差, dtype=np.float32)
    x = np.transpose(a, (2, 0, 1))[None, ...]
    sess = _载图库(cfg["库径"])
    向量 = sess.run(None, {"pixel_values": x})[0][0]
    范 = float(np.linalg.norm(向量)) or 1.0
    return [float(v) / 范 for v in 向量]


def 取图维(图, 配置):
    """图片 → 外部视觉编码器 → 维表；开关/探测/过滤与 `取维` 同一套。"""
    cfg = dict(默认配置)
    cfg.update(配置 or {})
    if not cfg["开"]:
        return {}, "开关未开"
    探 = 探测(cfg["库径"])
    if not 探["可用"]:
        return {}, "探测不可用: " + 探.get("原因", "")
    if "clip" not in 探.get("类型", ""):
        return {}, "库不含视觉编码器(vision.onnx)"
    try:
        向量 = _取图向量(图, cfg)
    except Exception as e:
        return {}, "取向量失败: %s" % e
    前缀 = _定前缀("图", cfg.get("图前缀", "图"), cfg["库径"], ("vision.onnx",), cfg.get("白名单"))
    return _转维强维(向量, 前缀, cfg["白名单"], cfg["上限"], cfg["非零阈"]), ""
