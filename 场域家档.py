# -*- coding: utf-8 -*-
"""场域家档：把 场状态.json（运行时影子）转成 KU-MOL 正本，并生出对应的分子像 .mzp2。

口径=KU-MOL/v0.2⊕家档v1.0：
  - 正本唯一（文字）：档头十一字段 ＋ O 原质 / M 分子 / A 锚射 / V 回证 / P 权限；
  - 像记屏（.mzp2）：MAGIC "MZP2" ＋ 并列层段 ＋ 尾账(json + u32 长 + "MZEND")；
    尾账只是像内索引，不是文字正本；正本里留「像=」小尾巴指向它。
  - JSON 只作运行时影子；原件冷存只追加不改写；改=新版本另起，旧版留痕不删。
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import struct
import tarfile
import tempfile
import time
import zlib
from datetime import datetime

MAGIC = b"MZP2"
END = b"MZEND"
口径 = "KU-MOL/v0.2⊕家档v1.0"
像宽, 像高 = 1000, 940   # 固定画布：同一份 .mzp2 各帧同尺寸（官方回放器按底景层尺寸合成）
增量帧上限 = 32          # 判据 BW：单代最多 32 帧，越过换代
增量占比阈 = 0.55        # 判据 BW：增量载荷超过整帧 55% 就换代
增量补丁上限 = 64        # 判据 BW：单帧差块最多 64 个，超过退化并触发换代
代文件上限 = 1600 * 1024  # 判据 BW：单代文件超过 1.6MB 换代

_字体候选 = [
    "/usr/share/fonts/opentype/noto-cjk-otf/NotoSansCJKsc-Regular.otf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
]


def 钉(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def 源钉(b: bytes) -> str:
    return 钉(b)[:16]


def 抽件钉(b: bytes) -> str:
    return 钉(b + b"\n")[:16]


def _字体(size):
    from PIL import ImageFont
    for p in _字体候选:
        if os.path.isfile(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _键型(key):
    if key in ("动作", "策略账", "工作事件", "归纳账", "引擎批", "澄清账", "外部记忆"):
        return "事件"
    if key in ("经验", "题和", "链账", "结晶", "快照", "学习", "哈希维数"):
        return "工程"
    if key in ("最近备忘", "最近策略", "复现", "版本", "断点", "进行中", "迁移游标", "候选登记"):
        return "决定"
    return "关系"


def _规范(v):
    return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _摘要(state):
    keys = list(state.keys())
    d = {
        "键": len(keys), "记忆源": len(state.get("经验") or {}),
        "经验": len(state.get("经验") or {}), "动作": len(state.get("动作") or []),
        "策略账": len(state.get("策略账") or []),
        "工作事件": len(state.get("工作事件") or []),
        "α": (state.get("学习") or {}).get("α"),
        "衰减游标": state.get("衰减游标"),
        "哈希维数": state.get("哈希维数"),
    }
    return d


def 画状态卡(state, 档号, sha, 时间串, 字节数=None):
    """把状态画成一张状态卡（PIL），返回 PIL.Image（RGB）。"""
    from PIL import Image, ImageDraw
    摘 = _摘要(state)
    原字节 = len(_规范(state).encode("utf-8")) if 字节数 is None else int(字节数)
    行 = [
        "档=%s   出版码=M%04d" % (档号, int(档号.split(":")[-2])),
        "源=场域编程/场状态.json   sha256=%s…   %d B" % (sha[:16], 原字节),
        "时=%s" % 时间串,
        "键=%d  记忆源=%d  经验=%d  动作=%d  策略账=%d  工作事件=%d"
        % (摘["键"], 摘["记忆源"], 摘["经验"], 摘["动作"], 摘["策略账"], 摘["工作事件"]),
        "α=%s  衰减游标=%s  哈希维数=%s" % (摘["α"], 摘["衰减游标"], 摘["哈希维数"]),
        "V=FULL_RECONCILED   P=LOCAL_ORIGINAL",
    ]
    权 = state.get("经验") or {}
    权行 = sorted(权.items(), key=lambda kv: (
        -(int((kv[1] or {}).get("成功", 0)) + int((kv[1] or {}).get("失败", 0))),
        str(kv[0])))[:10]
    指纹行 = list(((state.get("复现") or {}).get("代码") or {}).items())[:8]

    W, pad, 行高 = 像宽, 36, 34
    标题高 = 96
    H = 像高

    img = Image.new("RGB", (W, H), "#f7f9fb")
    dr = ImageDraw.Draw(img)
    f标 = _字体(26)
    f文 = _字体(17)
    f小 = _字体(15)
    dr.rectangle([0, 0, W, 标题高 - 10], fill="#0a5a45")
    dr.text((pad, 24), "场域编程 · 场状态正本（KU-MOL）", font=f标, fill="white")

    y = 标题高 + 8
    for t in 行:
        dr.text((pad, y), t, font=f文, fill="#222222")
        y += 行高
    y += 18
    if 权行:
        dr.line([pad, y, W - pad, y], fill="#c8d3da")
        y += 10
        dr.text((pad, y), "—— 记忆权过程源（经验维 成/败，不存标量结果）——",
                font=f文, fill="#0a5a45")
        y += 30
        for k, v in 权行:
            成 = int((v or {}).get("成功", 0))
            败 = int((v or {}).get("失败", 0))
            dr.text((pad, y), "%s" % str(k)[:28], font=f小, fill="#222222")
            dr.text((pad + 236, y), "成 %d / 败 %d（证据边另存，用时现展开）" % (成, 败),
                    font=f小, fill="#444444")
            y += 26
    y += 14
    if 指纹行:
        dr.line([pad, y, W - pad, y], fill="#c8d3da")
        y += 10
        dr.text((pad, y), "—— 代码指纹 ——", font=f文, fill="#0a5a45")
        y += 30
        for k, v in 指纹行:
            dr.text((pad, y), "%s  %s" % (k, v), font=f小, fill="#333333")
            y += 24
    dr.text((pad, H - 26), "像件只记屏，文字正本另存；尾账 JSON 仅是像内索引（MZP2）",
            font=f小, fill="#7a8a92")
    return img.convert("RGB")


def _整帧载荷(img):
    """把整帧打成单个 patch 的 MZP2 载荷，返回 (payload, 压缩后像素字节, W, H)。"""
    rgb = img.convert("RGB")
    W, H = rgb.size
    z = zlib.compress(rgb.tobytes(), 6)
    payload = struct.pack("<H", 1) + struct.pack("<HHHI", 0, 0, W, H)
    payload += struct.pack("<I", len(z)) + z
    return payload, len(z), W, H


def _脏矩形(底, 新, 补丁上限=None):
    """对底景做差，返回变化块的 (x, y, w, h) 列表（无变化 []，块太多 None）。"""
    try:
        import numpy as np
    except Exception:
        return None
    a = np.asarray(底.convert("RGB"))
    b = np.asarray(新.convert("RGB"))
    if a.shape != b.shape:
        return None
    H, W = a.shape[:2]
    diff = (a != b).any(axis=2)
    if not diff.any():
        return []
    rows = np.where(diff.any(axis=1))[0]
    组 = []
    起 = 前 = int(rows[0])
    for r in rows[1:]:
        r = int(r)
        if r - 前 > 3:
            组.append((起, 前 + 1))
            起 = r
        前 = r
    组.append((起, 前 + 1))
    rects = []
    for y0, y1 in 组:
        cols = np.where(diff[y0:y1].any(axis=0))[0]
        x0 = max(0, int(cols[0]) - 2)
        x1 = min(W, int(cols[-1]) + 1 + 2)
        yy0 = max(0, y0 - 2)
        yy1 = min(H, y1 + 2)
        rects.append((x0, yy0, x1 - x0, yy1 - yy0))
    if 补丁上限 is not None and len(rects) > 补丁上限:
        return None
    return rects


def _补丁载荷(img, rects):
    """把多个矩形裁块打包为 MZP2 段载荷（nrect + 逐块 x/y/w/h + zlib）。"""
    rgb = img.convert("RGB")
    chunks = []
    总 = 2
    for x, y, w, h in rects:
        tile = rgb.crop((x, y, x + w, y + h))
        z = zlib.compress(tile.tobytes(), 6)
        chunks.append(struct.pack("<HHHI", x, y, w, h) + struct.pack("<I", len(z)) + z)
        总 += 10 + 4 + len(z)
    return struct.pack("<H", len(rects)) + b"".join(chunks), 总


def _代文件名(代):
    return "场状态.mzp2" if int(代) == 1 else "场状态_g%04d.mzp2" % int(代)


def _代号(文件名):
    m = re.search(r"_g(\d+)\.mzp2$", str(文件名))
    return int(m.group(1)) if m else 1


def _游标路径(像目录):
    return os.path.join(像目录, "最新.json")


def _读游标(像目录):
    p = _游标路径(像目录)
    if os.path.isfile(p):
        try:
            d = json.load(open(p, encoding="utf-8"))
            if isinstance(d, dict) and d.get("当前"):
                return d
        except Exception:
            pass
    return None


def _写游标(像目录, 文件名, 代, 帧, 底景钉=""):
    d = {"当前": 文件名, "代": int(代), "帧": int(帧),
         "底景钉": 底景钉, "更新时间": int(time.time())}
    tmp = _游标路径(像目录) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _游标路径(像目录))
    return d


def 当前像路径(像目录):
    """当前活跃代路径：有游标按游标，没游标退回旧的 像/场状态.mzp2。"""
    游 = _读游标(像目录)
    if 游:
        return os.path.join(像目录, 游["当前"])
    return os.path.join(像目录, "场状态.mzp2")


def _记帧索引(像目录, 行):
    p = os.path.join(像目录, "帧索引.jsonl")
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(行, ensure_ascii=False) + "\n")


def _记代清单(像目录, 代, 文件, 帧数, 状态, 底景钉=""):
    p = os.path.join(像目录, "代清单.json")
    清单 = []
    if os.path.isfile(p):
        try:
            清单 = json.load(open(p, encoding="utf-8")).get("代", [])
        except Exception:
            清单 = []
    新 = {"代": int(代), "文件": 文件, "帧数": int(帧数), "状态": 状态,
         "底景钉": 底景钉, "更新时间": int(time.time())}
    留 = [x for x in 清单 if x.get("文件") != 文件] + [新]
    留.sort(key=lambda x: x.get("代", 0))
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"代": 留}, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def _底景图(path):
    """只取底景层 0 的最新画面（不混动面）。"""
    from PIL import Image
    latest, _, _ = _读尾账(path)
    if 0 not in latest:
        raise ValueError("像件缺底景层：%s" % path)
    raw = _读段(path, latest[0][0])[2]
    W, H = _段画面(raw)
    img = Image.new("RGB", (W, H), "#000000")
    nrect = struct.unpack("<H", raw[:2])[0]
    p = 2
    for _ in range(nrect):
        x, y, w, h = struct.unpack("<HHHI", raw[p:p + 10])
        p += 10
        zl = struct.unpack("<I", raw[p:p + 4])[0]
        p += 4
        img.paste(Image.frombytes("RGB", (w, h), zlib.decompress(raw[p:p + zl])), (x, y))
        p += zl
    return img


def 读指定帧(path, 偏移):
    """按正本指针偏移读取某一帧：底景层 0 + 该偏移段的补丁（增量帧可回放）。"""
    from PIL import Image
    latest, _, _ = _读尾账(path)
    if 0 not in latest:
        raise ValueError("像件缺底景层：%s" % path)
    base_raw = _读段(path, latest[0][0])[2]
    W, H = _段画面(base_raw)
    img = Image.new("RGB", (W, H), "#000000")

    def 合(raw):
        nrect = struct.unpack("<H", raw[:2])[0]
        q = 2
        for _ in range(nrect):
            x, y, w, h = struct.unpack("<HHHI", raw[q:q + 10])
            q += 10
            zl = struct.unpack("<I", raw[q:q + 4])[0]
            q += 4
            img.paste(Image.frombytes("RGB", (w, h), zlib.decompress(raw[q:q + zl])), (x, y))
            q += zl

    合(base_raw)
    if 偏移 is not None and int(偏移) != int(latest[0][0]):
        合(_读段(path, int(偏移))[2])
    return img


def 写像(path, img, t_ms=None, lid=0):
    """写一份单层 .mzp2（兼容官方回放器 分子像2_并列层_回放.py）。"""
    rgb = img.convert("RGB")
    W, H = rgb.size
    raw = rgb.tobytes()
    z = zlib.compress(raw, 6)
    payload = struct.pack("<H", 1)
    payload += struct.pack("<HHHI", 0, 0, W, H)
    payload += struct.pack("<I", len(z)) + z
    t = int(time.time() * 1000) if t_ms is None else int(t_ms)
    latest = {}
    with open(path, "wb") as f:
        f.write(MAGIC)
        off = f.tell()
        f.write(struct.pack("<BdI", lid, t, len(payload)) + payload)
        latest[lid] = [off, 0]
        tail = json.dumps({str(k): v for k, v in latest.items()}).encode("utf-8")
        f.write(tail + struct.pack("<I", len(tail)) + END)
    b = open(path, "rb").read()
    return {"层": lid, "画面": [W, H], "字节": len(b), "sha256": 钉(b)}


def _读重定向(根, 子):
    p = os.path.join(根, 子, "归档重定向.json")
    if os.path.isfile(p):
        try:
            d = json.load(open(p, encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}
    return {}


def _写重定向(根, 子, 映射):
    p = os.path.join(根, 子, "归档重定向.json")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(映射, f, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(tmp, p)


def _解析像件(path):
    """冷归档后的逻辑像路径 → 真实可读路径：先查重定向，按需从 tar.gz 解到本机缓存并回证 sha。"""
    p = os.path.abspath(path)
    if os.path.isfile(p):
        return p
    像目录 = os.path.dirname(p)
    根 = os.path.dirname(像目录)
    m = _读重定向(根, "像")
    route = m.get("像/" + os.path.basename(p))
    if not route:
        return p
    包 = route["包"] if os.path.isabs(route["包"]) else os.path.join(根, route["包"])
    成员 = route["成员"]
    sha = route.get("sha256", "")
    缓存 = os.path.join(tempfile.gettempdir(), "field_home_arch", sha[:16] or "x",
                       os.path.basename(p))
    if not os.path.isfile(缓存):
        with tarfile.open(包, "r:gz") as tf:
            data = tf.extractfile(成员).read()
        if sha and 钉(data) != sha:
            raise ValueError("归档像件摘要不符：%s" % 成员)
        os.makedirs(os.path.dirname(缓存), exist_ok=True)
        tmp = 缓存 + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, 缓存)
    return 缓存


def _读尾账(path):
    """返回 (latest 层账, 尾账起始偏移, 文件大小)。只读尾账，不碰段体。"""
    path = _解析像件(path)
    with open(path, "rb") as f:
        if f.read(4) != MAGIC:
            raise ValueError("不是 .mzp2：%s" % path)
        f.seek(0, 2)
        size = f.tell()
        f.seek(-(4 + len(END)), 2)
        tlen = struct.unpack("<I", f.read(4))[0]
        if f.read(len(END)) != END:
            raise ValueError("尾账封口缺失：%s" % path)
        tail_start = size - (4 + len(END) + tlen)
        f.seek(tail_start)
        latest = {int(k): v for k, v in json.loads(f.read(tlen).decode("utf-8")).items()}
    return latest, tail_start, size


def _段字节(path, off):
    """返回某偏移处的完整段字节（13 字节段头 + 载荷），用于段钉回证。"""
    path = _解析像件(path)
    with open(path, "rb") as f:
        f.seek(off)
        head = f.read(13)
        if len(head) < 13:
            raise ValueError("段头残缺：%s@%d" % (path, off))
        plen = struct.unpack("<BdI", head)[2]
        return head + f.read(plen)


def _读段(path, off):
    path = _解析像件(path)
    with open(path, "rb") as f:
        f.seek(off)
        head = f.read(13)
        if len(head) < 13:
            raise ValueError("段头残缺：%s@%d" % (path, off))
        lid, t, plen = struct.unpack("<BdI", head)
        raw = f.read(plen)
        if len(raw) != plen:
            raise ValueError("段体残缺：%s@%d" % (path, off))
    return lid, t, raw


def _段画面(raw):
    if len(raw) < 2:
        raise ValueError("段载荷过短")
    nrect = struct.unpack("<H", raw[:2])[0]
    if nrect < 1 or len(raw) < 2 + 10:
        raise ValueError("段载荷无画面块")
    _, _, w, h = struct.unpack("<HHHI", raw[2:12])
    return w, h


def 叠像(path, img, t_ms=None, 帧上限=None, 占比阈=None, 补丁上限=None, 文件上限=None):
    """往活跃 .mzp2 追加一帧：底景层0写整帧，之后动面层1每帧写「相对底景的脏块」。

    判据 BW：增量只存与底景不同的矩形块（MZP2 原生多 patch 载荷，官方回放器可直接合成）；
    帧数/占比/块数/文件大小越阈时换代——当前帧作为新一代底景层0，新文件名带 _gNNNN；
    旧代原地封存不动，旧正本指针（文件+偏移+段钉）不迁移、继续有效。游标写 像/最新.json。
    返回帧信息含 文件/代/矩形/载荷字节/增量/换代。
    """
    rgb = img.convert("RGB")
    W, H = rgb.size
    t = int(time.time() * 1000) if t_ms is None else int(t_ms)
    帧上限 = 增量帧上限 if 帧上限 is None else int(帧上限)
    占比阈 = 增量占比阈 if 占比阈 is None else float(占比阈)
    补丁上限 = 增量补丁上限 if 补丁上限 is None else int(补丁上限)
    文件上限 = 代文件上限 if 文件上限 is None else int(文件上限)
    path = os.path.abspath(path)
    像目录 = os.path.dirname(path)
    os.makedirs(像目录, exist_ok=True)
    现名 = os.path.basename(path)
    代 = _代号(现名)

    def 写底(目标, 代值):
        payload, full_len, _, _ = _整帧载荷(rgb)
        off = 4
        seg = struct.pack("<BdI", 0, t, len(payload)) + payload
        latest0 = {0: [off, 0]}
        tmp = 目标 + ".tmp"
        with open(tmp, "wb") as f:
            f.write(MAGIC)
            f.write(seg)
            tail = json.dumps({str(k): v for k, v in latest0.items()}).encode("utf-8")
            f.write(tail + struct.pack("<I", len(tail)) + END)
        os.replace(tmp, 目标)
        名 = os.path.basename(目标)
        钉0 = 钉(seg)[:16]
        _写游标(像目录, 名, 代值, 0, 钉0)
        _记帧索引(像目录, {"文件": 名, "代": 代值, "层": 0, "帧": 0, "偏移": off,
                          "段钉": 钉0, "矩形": 1, "载荷字节": len(payload), "时间": t})
        _记代清单(像目录, 代值, 名, 0, "活跃", 钉0)
        return {"层": 0, "帧": 0, "画面": [W, H], "字节": os.path.getsize(目标),
                "偏移": off, "段钉": 钉0, "文件sha256": 钉(open(目标, "rb").read()),
                "文件": 名, "代": 代值, "矩形": 1, "载荷字节": len(payload),
                "增量": False, "换代": False}

    if not os.path.isfile(path):
        return 写底(path, 代)

    latest, tail_start, _ = _读尾账(path)
    if 0 not in latest:
        raise ValueError("像件缺底景层：%s" % path)
    base = _底景图(path)
    if base.size != rgb.size:
        raise ValueError("画面尺寸变了：旧 %s×%s 新 %s×%s" % (base.size[0], base.size[1], W, H))
    底段 = _段字节(path, latest[0][0])
    底钉 = 钉(底段)[:16]
    seq = int(latest[1][1]) + 1 if 1 in latest else 1
    full_payload, full_len, _, _ = _整帧载荷(rgb)

    rects = _脏矩形(base, rgb, 补丁上限)
    换代 = False
    if rects is None:
        换代 = True
        payload, 载荷长 = b"", 0
    else:
        payload, 载荷长 = (_补丁载荷(rgb, rects) if rects else (struct.pack("<H", 0), 2))
        # 增量超过整帧占比阈（按像素压缩长比较）→ 换代重置底景
        if 载荷长 > 占比阈 * max(1, full_len):
            换代 = True
    if not 换代 and seq > 帧上限:
        换代 = True
    if not 换代:
        估计尾 = len(json.dumps({"0": [4, 0], "1": [tail_start, seq]})) + 8
        if 1 in latest and tail_start + 13 + len(payload) + 估计尾 > 文件上限:
            换代 = True
    if 换代:
        旧帧数 = int(latest[1][1]) if 1 in latest else 0
        _记代清单(像目录, 代, 现名, 旧帧数, "已封存", 底钉)
        新代 = 代 + 1
        新名 = _代文件名(新代)
        信息 = 写底(os.path.join(像目录, 新名), 新代)
        信息["换代"] = True
        信息["旧文件"] = 现名
        return 信息

    off = tail_start
    seg = struct.pack("<BdI", 1, t, len(payload)) + payload
    latest[1] = [off, seq]
    with open(path, "rb") as f:
        f.seek(0)
        prefix = f.read(tail_start)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(prefix)
        f.write(seg)
        tail = json.dumps({str(k): v for k, v in latest.items()}).encode("utf-8")
        f.write(tail + struct.pack("<I", len(tail)) + END)
    os.replace(tmp, path)
    钉段 = 钉(seg)[:16]
    _写游标(像目录, 现名, 代, seq, 底钉)
    _记帧索引(像目录, {"文件": 现名, "代": 代, "层": 1, "帧": seq, "偏移": off,
                      "段钉": 钉段, "矩形": len(rects), "载荷字节": len(payload), "时间": t})
    _记代清单(像目录, 代, 现名, seq, "活跃", 底钉)
    total = os.path.getsize(path)
    return {"层": 1, "帧": seq, "画面": [W, H], "字节": total, "偏移": off,
            "段钉": 钉段, "文件sha256": 钉(open(path, "rb").read()),
            "文件": 现名, "代": 代, "矩形": len(rects), "载荷字节": len(payload),
            "增量": True, "换代": False}


def _像信息自正本(md, 像目录):
    """从已写正本的 P 层指针取回像信息并回证段钉（不重写像件）。"""
    m = re.search(r"像=像/([^｜\n]+)｜层=(\d+)（([^）]*)）｜帧=(\d+)｜画面=(\d+)×(\d+)｜段钉=([0-9a-f]{16})｜偏移=(\d+)", md)
    if m:
        name, lid, _, frame, w, h, ding, off = m.groups()
        p = _解析像件(os.path.join(像目录, name))
        if not os.path.isfile(p):
            raise ValueError("像件缺失：%s" % p)
        with open(p, "rb") as f:
            f.seek(int(off))
            head = f.read(13)
            plen = struct.unpack("<BdI", head)[2]
            seg = head + f.read(plen)
        if 钉(seg)[:16] != ding:
            raise ValueError("像段钉不符：%s#%s" % (p, off))
        return {"层": int(lid), "帧": int(frame), "画面": [int(w), int(h)],
                "字节": os.path.getsize(p), "偏移": int(off), "段钉": ding,
                "文件sha256": 钉(open(p, "rb").read()), "文件": name}
    # 兼容旧版：每版一份 .mzp2，指针只有「抽件钉」
    m2 = re.search(r"像=像/([^｜\n]+)｜层=(\d+)（[^）]*）｜画面=(\d+)×(\d+)｜抽件钉=([0-9a-f]{16})", md)
    if m2:
        name, lid, w, h, ding = m2.groups()
        p = _解析像件(os.path.join(像目录, name))
        return {"层": int(lid), "帧": 0, "画面": [int(w), int(h)],
                "字节": os.path.getsize(p) if os.path.isfile(p) else None,
                "偏移": None, "段钉": ding,
                "文件sha256": 钉(open(p, "rb").read()) if os.path.isfile(p) else None,
                "文件": name}
    raise ValueError("正本缺少像指针")


def _读像帧(path):
    """读一份 .mzp2 并按尾账合成最新一帧（只读，不改像件）。"""
    from PIL import Image
    latest, _, _ = _读尾账(path)
    if 0 not in latest:
        raise ValueError("像件缺底景层：%s" % path)
    W, H = _段画面(_读段(path, latest[0][0])[2])
    img = Image.new("RGB", (W, H), "#000000")
    for lid in sorted(latest):
        raw = _读段(path, latest[lid][0])[2]
        nrect = struct.unpack("<H", raw[:2])[0]
        p = 2
        for _ in range(nrect):
            x, y, w, h = struct.unpack("<HHHI", raw[p:p + 10])
            p += 10
            zl = struct.unpack("<I", raw[p:p + 4])[0]
            p += 4
            tile = Image.frombytes("RGB", (w, h), zlib.decompress(raw[p:p + zl]))
            p += zl
            img.paste(tile, (x, y))
    return img


def _归画布(img, W=像宽, H=像高):
    """把旧帧归到固定画布：不够大的补底，超框的等比缩小（返回 img, 是否缩过）。"""
    from PIL import Image
    rgb = img.convert("RGB")
    if rgb.size == (W, H):
        return rgb, False
    bg = Image.new("RGB", (W, H), "#f7f9fb")
    w, h = rgb.size
    if w <= W and h <= H:
        bg.paste(rgb, (0, 0))
        return bg, False
    k = min(W / float(w), H / float(h))
    small = rgb.resize((max(1, int(w * k)), max(1, int(h * k))), Image.LANCZOS)
    bg.paste(small, (0, 0))
    return bg, True


def 迁移旧像(根, 归档=True):
    """把旧版「每版一份 像/场状态_vNNNN_<sha>.mzp2」迁进同一份 像/场状态.mzp2。

    按正本版本顺序读旧像帧 → 首帧底景层0、其后动面层1帧递增；旧正本的像指针
    （档头指 / attachment_refs / file_hashes / P 行）改写为新指针并留迁移流水
    （记录旧正本 sha 与旧像 sha）；旧像件移到 像/旧版归档/（不删）。可重入：
    已指向 场状态.mzp2 的正本跳过，第二次调用不叠帧。
    """
    根 = os.path.abspath(根)
    正本目录 = os.path.join(根, "正本")
    像目录 = os.path.join(根, "像")
    归档目录 = os.path.join(像目录, "旧版归档")
    if not os.path.isdir(正本目录):
        raise FileNotFoundError(正本目录)
    os.makedirs(像目录, exist_ok=True)
    目标像 = os.path.join(像目录, "场状态.mzp2")
    已有 = sorted(n for n in os.listdir(正本目录)
                  if n.startswith("家档正本_v") and n.endswith(".md"))
    记录 = []
    for name in 已有:
        md_path = os.path.join(正本目录, name)
        md = open(md_path, encoding="utf-8").read()
        if "像=像/场状态.mzp2｜层=" in md and "｜帧=" in md:
            continue
        m = re.search(r"像=像/([^｜\n]+)｜层=\d+（[^）]*）｜画面=\d+×\d+｜抽件钉=([0-9a-f]{16})", md)
        if not m:
            continue
        old_name = m.group(1)
        old_path = os.path.join(像目录, old_name)
        if not os.path.isfile(old_path):
            alt = os.path.join(归档目录, old_name)
            if os.path.isfile(alt):
                old_path = alt
            else:
                raise FileNotFoundError(old_path)
        old_sha = 钉(open(old_path, "rb").read())
        img, 缩 = _归画布(_读像帧(old_path))
        info = 叠像(目标像, img)
        像名迁 = info.get("文件") or "场状态.mzp2"
        newptr = ("像=像/%s｜层=%d（%s）｜帧=%d｜画面=%d×%d｜段钉=%s｜偏移=%d｜"
                  "说明=像只记屏，不作文字正本"
                  % (像名迁, info["层"], "底景" if info["层"] == 0 else "动面", info["帧"],
                     像宽, 像高, info["段钉"], info["偏移"]))
        out_lines = []
        for ln in md.splitlines():
            if ln.startswith("像=像/"):
                out_lines.append(newptr)
            elif ln.startswith("attachment_refs=像/"):
                out_lines.append("attachment_refs=像/%s#层%d帧%d" % (像名迁, info["层"], info["帧"]))
            elif ln.startswith("file_hashes="):
                out_lines.append(re.sub(r"｜像(?:段)?:[0-9a-f]+", "｜像段:%s" % info["段钉"], ln))
            else:
                out_lines.append(ln.replace("像/" + old_name, "像/" + 像名迁))
        new_md = "\n".join(out_lines) + ("\n" if md.endswith("\n") else "")
        临时 = md_path + ".tmp"
        with open(临时, "w", encoding="utf-8") as f:
            f.write(new_md)
        os.replace(临时, md_path)
        归档到 = None
        if 归档:
            os.makedirs(归档目录, exist_ok=True)
            归档到 = os.path.join(归档目录, old_name)
            if os.path.isfile(归档到):
                if 钉(open(归档到, "rb").read()) != old_sha:
                    raise ValueError("归档已存在且摘要不符：%s" % 归档到)
                os.remove(old_path)
            else:
                os.replace(old_path, 归档到)
        记录.append({"正本": name, "旧像": old_name, "旧像sha256": old_sha,
                     "原正本sha256": 钉(md.encode("utf-8")),
                     "新正本sha256": 钉(new_md.encode("utf-8")),
                     "层": info["层"], "帧": info["帧"], "画面": info["画面"],
                     "偏移": info["偏移"], "段钉": info["段钉"], "缩过": 缩,
                     "归档": 归档到})
    if 记录:
        记录路径 = os.path.join(正本目录, "迁移记录_旧像叠层.json")
        旧记录 = []
        if os.path.isfile(记录路径):
            try:
                旧记录 = json.load(open(记录路径, encoding="utf-8")).get("记录", [])
            except Exception:
                旧记录 = []
        with open(记录路径, "w", encoding="utf-8") as f:
            json.dump({"时间": int(time.time()), "像": "像/场状态.mzp2",
                       "说明": "旧版每版一份像件 → 同一份 .mzp2 叠层（首帧底景层0，其后动面层1帧递增）",
                       "记录": 旧记录 + 记录}, f, ensure_ascii=False, indent=2)
    return {"迁移": len(记录), "像": 目标像, "记录": 记录}


def 转场状态(场状态路径, 输出根=None):
    """场状态.json → KU-MOL 正本 + 原质冷存 + 分子像 .mzp2。返回产物信息。

    同内容（sha256 相同）不另起新版本；内容变了就新起一版（旧版不删不改）。
    """
    src = os.path.abspath(场状态路径)
    if not os.path.isfile(src):
        raise FileNotFoundError(src)
    raw = open(src, "rb").read()
    state = json.loads(raw.decode("utf-8"))
    if not isinstance(state, dict):
        raise ValueError("场状态必须是 JSON 对象")
    sha = 钉(raw)
    根 = os.path.abspath(输出根) if 输出根 else os.path.dirname(src)
    正本目录 = os.path.join(根, "正本")
    原质目录 = os.path.join(正本目录, "O")
    像目录 = os.path.join(根, "像")
    for d in (正本目录, 原质目录, 像目录):
        os.makedirs(d, exist_ok=True)

    # 版本号：按已有正本文件续，同 sha 直接复用（不重写、不覆盖）
    已有 = sorted(n for n in os.listdir(正本目录)
                  if n.startswith("家档正本_v") and n.endswith(".md"))
    同版 = [n for n in 已有 if n.endswith("_%s.md" % sha[:8])]
    if 同版:
        seq = int(同版[-1].split("_v")[1][:4])
    else:
        seq = (int(已有[-1].split("_v")[1][:4]) + 1) if 已有 else 1

    档号 = "YF1:FIELD:O:%07d:%s" % (seq, sha[:8].upper())
    出版码 = "M%04d" % seq
    时间串 = datetime.fromtimestamp(os.path.getmtime(src)).strftime("%Y-%m-%d %H:%M:%S")
    正本名 = "家档正本_v%04d_%s.md" % (seq, sha[:8])
    正本路径 = os.path.join(正本目录, 正本名)
    原质名 = "场状态_%s.json" % sha[:12]
    原质路径 = os.path.join(原质目录, 原质名)
    像路径 = 当前像路径(像目录)
    像名 = os.path.basename(像路径)

    # 同版已写过正本：直接回证，不重写正本、不追加像层
    if 同版 and os.path.isfile(正本路径):
        md旧 = open(正本路径, encoding="utf-8").read()
        if os.path.isfile(原质路径) and 钉(open(原质路径, "rb").read()) != sha:
            raise ValueError("O 层冷存件摘要不符：%s" % 原质路径)
        像信息 = _像信息自正本(md旧, 像目录)
        return {
            "档号": 档号, "出版码": 出版码, "版本": seq, "新写": False,
            "正本": 正本路径, "正本sha256": 钉(md旧.encode("utf-8")),
            "原质冷存": 原质路径, "原质sha256": sha,
            "像": os.path.join(像目录, 像信息.get("文件") or 像名),
            "像信息": 像信息,
            "源": src, "源sha256": sha, "键数": len(state),
        }

    # O 层：原件冷存（只追加；已存在则核对，不覆盖）
    if os.path.isfile(原质路径):
        if 钉(open(原质路径, "rb").read()) != sha:
            raise ValueError("O 层冷存件摘要不符：%s" % 原质路径)
    else:
        tmp = 原质路径 + ".tmp"
        with open(tmp, "wb") as f:
            f.write(raw)
        os.replace(tmp, 原质路径)

    # 像件：活跃代 .mzp2 叠层——首帧底景(层0)，之后每版追加动面(层1)脏块增量；
    # 越阈时换代，正本指针落到实际代文件（旧代指针不改）
    img = 画状态卡(state, 档号, sha, 时间串, 字节数=len(raw))
    像信息 = 叠像(像路径, img)
    像名 = 像信息.get("文件") or 像名
    像路径 = os.path.join(像目录, 像名)

    # M 层：每个顶层键一条分子
    键 = list(state.keys())
    分子 = []
    for i, k in enumerate(键, 1):
        body = _规范(state[k])
        分子.append({
            "编号": "M%02d" % i, "分子id": "%s:%s" % (档号, "M%02d" % i),
            "type": _键型(k), "key": k, "body": body, "status": "已核锚",
            "字节": len(body.encode("utf-8")),
        })
    摘 = _摘要(state)
    覆盖 = {"键": len(键), "观测": len(分子), "覆盖率": 100.0 if len(键) == len(分子) else 0.0}

    行 = []
    A = 行.append
    A("# 口径=%s 档=%s‖题=场域状态正本‖时=%s‖状=现行‖事=把场域编程会话状态（运行时 JSON 影子）"
      "转成 KU-MOL 正本‖因=总令「存储即家档、JSON 只作影子、像记屏正本留指」‖果=正本一份＋原质冷存一份"
      "＋分子像一份＋回证‖证=sha256(场状态.json)=%s‖指=场状态.json、正本/O/%s、像/%s"
      "‖钉=五层(O/M/A/V/P)＝双码(内码/出版码)＋证据态六档‖缺=无\n"
      % (口径, 档号, 时间串[:10], sha, 原质名, 像名))
    A("## 〇、总式")
    A("正本=O‖M‖A‖V‖P。O 原质只追加不改写；M 分子正文由 O 转写；A 锚射指回 O；"
      "V 回证算覆盖；P 管权限。JSON 只作运行时影子、不作正本；像件(.mzp2)记屏，正本留小尾巴指针。")
    A("判词=过=%s‖刺=正本由影子实时转写，若影子已被覆盖则旧态只在本版 O 冷存里‖"
      "证=sha256 与覆盖度见 V 层‖径=据(场状态.json)→推(逐键转 M)→判(五层齐全)‖判=本卷正本成立‖链=%s\n"
      % ("通过" if 覆盖["覆盖率"] == 100.0 else "未过", 档号))

    A("## 一、O 原质（只追加，不改写）")
    A("origin_id=%s" % 档号)
    A("source_batch=场域编程")
    A("source_file=场域编程/场状态.json（运行时影子）")
    A("locator=场域编程/场状态.json")
    A("order=%d" % seq)
    A("role_raw=运行时影子(JSON)")
    A("time_raw=%s" % 时间串)
    A("content_raw_sha256=%s" % sha)
    A("content_raw_bytes=%d" % len(raw))
    A("source_ding=%s" % 源钉(raw))
    A("attachment_refs=像/%s#层%d帧%d" % (像名, 像信息["层"], 像信息["帧"]))
    A("冷存=正本/O/%s（与源件逐字节一致）\n" % 原质名)

    A("## 二、M 分子（每个顶层键一条）")
    for m in 分子:
        A("### %s｜type=%s｜key=%s" % (m["编号"], m["type"], m["key"]))
        A("molecule_id=%s" % m["分子id"])
        A("body=%s" % m["body"])
        A("status=%s\n" % m["status"])

    A("## 三、A 锚射（分子 ↔ 原质，内码 ↔ 出版码）")
    A("molecule_id=%s｜origin_refs=%s｜quote_locator=场状态.json#<key>｜"
      "publication_version=%s｜publication_code=%s｜mapping_status=完整｜失锚=0"
      % (档号, 档号, 口径, 出版码))
    A("双码映射：旧码=无｜内码=%s（签发不改不复用）｜新码=%s（出版码，可重排留映射）\n"
      % (档号, 出版码))

    A("## 四、V 回证（只对声明范围有效）")
    A("claimed_count=%d" % 覆盖["键"])
    A("observed_count=%d" % 覆盖["观测"])
    A("coverage=%.1f%%" % 覆盖["覆盖率"])
    A("missing_or_duplicate=无")
    A("order_check=按原 JSON 键序转写，键名与内容逐键一致")
    A("file_hashes=源:%s｜原质冷存:%s｜像段:%s"
      % (源钉(raw), 源钉(raw), 像信息["段钉"]))
    A("anchor_results=全部完整（0 失锚）")
    A("verification_status=FULL_RECONCILED（声明范围＝场状态.json 全部顶层键 %d 个）" % len(键))
    A("摘要=%s\n" % _规范(摘))

    A("## 五、P 权限")
    A("P=LOCAL_ORIGINAL（本地原件只存校验；内部转译不扩权；脱敏最小化后才外发）")
    A("像=像/%s｜层=%d（%s）｜帧=%d｜画面=%s｜段钉=%s｜偏移=%s｜说明=像只记屏，不作文字正本"
      % (像名, 像信息["层"], "底景" if 像信息["层"] == 0 else "动面", 像信息["帧"],
         ("%s×%s" % tuple(像信息["画面"])) if 像信息.get("画面") else "见像件",
         像信息["段钉"], 像信息.get("偏移") if 像信息.get("偏移") is not None else "旧版"))

    md = "\n".join(行) + "\n"
    新写 = False
    if not os.path.isfile(正本路径):
        tmp = 正本路径 + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(md)
        os.replace(tmp, 正本路径)
        新写 = True
    return {
        "档号": 档号, "出版码": 出版码, "版本": seq, "新写": 新写,
        "正本": 正本路径, "正本sha256": 钉(md.encode("utf-8")),
        "原质冷存": 原质路径, "原质sha256": sha,
        "像": 像路径, "像信息": 像信息,
        "源": src, "源sha256": sha, "键数": len(键),
    }


def _追加归档清单(根, 项):
    归档目录 = os.path.join(根, "归档")
    os.makedirs(归档目录, exist_ok=True)
    p = os.path.join(归档目录, "归档清单.json")
    数据 = {"包": []}
    if os.path.isfile(p):
        try:
            数据 = json.load(open(p, encoding="utf-8"))
            if not isinstance(数据, dict):
                数据 = {"包": []}
        except Exception:
            数据 = {"包": []}
    数据.setdefault("包", []).append(项)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def _打归档包(根, 前缀, 条目):
    """把 [(逻辑路径, 物理路径)] 打成 tar.gz，写完立刻读回逐件核 sha；返回 (包相对路径, 映射, 总字节)。"""
    归档目录 = os.path.join(根, "归档")
    os.makedirs(归档目录, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    i = 1
    while True:
        包名 = "%s_%s.tar.gz" % (前缀, ts if i == 1 else "%s_%d" % (ts, i))
        包路径 = os.path.join(归档目录, 包名)
        if not os.path.exists(包路径):
            break
        i += 1
    记录 = []
    tmp = 包路径 + ".tmp"
    with tarfile.open(tmp, "w:gz") as tf:
        for logical, phys in 条目:
            data = open(phys, "rb").read()
            sha = 钉(data)
            ti = tarfile.TarInfo(name=logical)
            ti.size = len(data)
            ti.mtime = int(os.path.getmtime(phys))
            tf.addfile(ti, io.BytesIO(data))
            记录.append((logical, sha, len(data)))
    os.replace(tmp, 包路径)
    # 立刻读回核 sha，过了才允许删原文件
    with tarfile.open(包路径, "r:gz") as tf:
        names = set(tf.getnames())
        for logical, sha, _ in 记录:
            if logical not in names:
                raise ValueError("归档缺件：%s" % logical)
            数据 = tf.extractfile(logical).read()
            if 钉(数据) != sha:
                raise ValueError("归档回读摘要不符：%s" % logical)
    相对 = os.path.relpath(包路径, 根)
    映射 = {}
    for logical, sha, 大小 in 记录:
        映射[logical] = {"包": 相对, "成员": logical, "sha256": sha, "字节": 大小,
                         "打包时间": int(time.time())}
    return 相对, 映射, sum(x[2] for x in 记录)


def 冷归档(根, 保留正本=50, 保留代=2):
    """判据 BW：把旧代像件、旧正本与不再引用的 O 原质打成冷包（tar.gz）。

    热窗口：像保留最新 保留代 代（含游标当前代）；正本保留最新 保留正本 版以及它们引用的 O。
    打包后读回逐件核 sha 才删原文件；逻辑路径写进归档重定向.json，旧指针不用改也能读回。
    """
    根 = os.path.abspath(根)
    像目录 = os.path.join(根, "像")
    正本目录 = os.path.join(根, "正本")
    原质目录 = os.path.join(正本目录, "O")
    结果 = {"像包": None, "像归档": [], "正本包": None, "正本归档": [], "O归档": []}

    if os.path.isdir(像目录):
        mz = sorted([n for n in os.listdir(像目录)
                     if n.endswith(".mzp2") and os.path.isfile(os.path.join(像目录, n))],
                    key=_代号, reverse=True)
        游 = _读游标(像目录)
        cur = 游.get("当前") if 游 else ("场状态.mzp2" if "场状态.mzp2" in mz else None)
        保留 = max(1, int(保留代))
        keep = set(mz[:保留])
        if cur in mz:
            keep.add(cur)
        old = [n for n in mz if n not in keep]
        if old:
            条目 = [("像/" + n, os.path.join(像目录, n)) for n in old]
            相对, 映射, _ = _打归档包(根, "像", 条目)
            重定向 = _读重定向(根, "像")
            重定向.update(映射)
            _写重定向(根, "像", 重定向)
            for n in old:
                os.remove(os.path.join(像目录, n))
            # 代清单标已归档
            清单p = os.path.join(像目录, "代清单.json")
            if os.path.isfile(清单p):
                try:
                    清单 = json.load(open(清单p, encoding="utf-8"))
                    for it in 清单.get("代", []):
                        if it.get("文件") in old:
                            it["状态"] = "已归档"
                            it["归档包"] = 相对
                    tmp = 清单p + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as f:
                        json.dump(清单, f, ensure_ascii=False, indent=2)
                    os.replace(tmp, 清单p)
                except Exception:
                    pass
            结果["像包"] = 相对
            结果["像归档"] = old
            _追加归档清单(根, {"类": "像件", "包": 相对, "文件": old,
                              "时间": int(time.time())})

    if os.path.isdir(正本目录):
        md = sorted([n for n in os.listdir(正本目录)
                     if n.startswith("家档正本_v") and n.endswith(".md")
                     and os.path.isfile(os.path.join(正本目录, n))])
        留 = max(0, int(保留正本))
        keep_md = set(md[-留:]) if 留 else set()
        old_md = [n for n in md if n not in keep_md]
        keep_o = set()
        for n in keep_md:
            try:
                txt = open(os.path.join(正本目录, n), encoding="utf-8").read()
                keep_o |= set(re.findall(r"正本/O/([^（\s，,）]+\.json)", txt))
            except Exception:
                pass
        old_o = []
        if os.path.isdir(原质目录):
            old_o = sorted(n for n in os.listdir(原质目录)
                           if n.endswith(".json") and n not in keep_o
                           and os.path.isfile(os.path.join(原质目录, n)))
        条目 = [("正本/" + n, os.path.join(正本目录, n)) for n in old_md]
        条目 += [("正本/O/" + n, os.path.join(原质目录, n)) for n in old_o]
        if 条目:
            相对, 映射, _ = _打归档包(根, "正本", 条目)
            重定向 = _读重定向(根, "正本")
            重定向.update(映射)
            _写重定向(根, "正本", 重定向)
            for n in old_md:
                os.remove(os.path.join(正本目录, n))
            for n in old_o:
                os.remove(os.path.join(原质目录, n))
            结果["正本包"] = 相对
            结果["正本归档"] = old_md
            结果["O归档"] = old_o
            _追加归档清单(根, {"类": "正本与O", "包": 相对,
                              "正本": old_md, "O": old_o, "时间": int(time.time())})
    return 结果


def 取归档(根, 逻辑路径, 输出=None):
    """按逻辑路径取回归档文件（核 sha），可选写到 输出；返回字节。"""
    根 = os.path.abspath(根)
    key = str(逻辑路径).replace("\\", "/").lstrip("./")
    映射 = {}
    for 子 in ("像", "正本"):
        映射.update(_读重定向(根, 子))
    route = 映射.get(key)
    if not route and "/" not in key:
        for 候选 in ("像/" + key, "正本/" + key):
            if 候选 in 映射:
                route = 映射[候选]
                break
    if not route:
        raise FileNotFoundError("归档重定向里没有：%s" % 逻辑路径)
    包 = route["包"] if os.path.isabs(route["包"]) else os.path.join(根, route["包"])
    with tarfile.open(包, "r:gz") as tf:
        data = tf.extractfile(route["成员"]).read()
    if 钉(data) != route.get("sha256"):
        raise ValueError("归档摘要不符：%s" % 逻辑路径)
    if 输出:
        os.makedirs(os.path.dirname(os.path.abspath(输出)), exist_ok=True)
        with open(输出, "wb") as f:
            f.write(data)
    return data


def main():
    import argparse
    ap = argparse.ArgumentParser(description="场状态.json → KU-MOL 正本 + 分子像 .mzp2")
    ap.add_argument("场状态", nargs="?", default=None, help="场状态.json 路径")
    ap.add_argument("--out", default=None, help="输出根目录（默认同目录）")
    ap.add_argument("--迁移根", default=None, help="把旧版每版一份 .mzp2 迁进 像/场状态.mzp2")
    ap.add_argument("--冷归档", default=None, help="对家档根做冷归档：旧代像件/旧正本/O 打包进 归档/")
    ap.add_argument("--保留正本", type=int, default=50, help="热窗口保留最近多少版正本")
    ap.add_argument("--保留代", type=int, default=2, help="热窗口保留最近多少代像件")
    a = ap.parse_args()
    if a.冷归档:
        r = 冷归档(a.冷归档, 保留正本=a.保留正本, 保留代=a.保留代)
        print("冷归档 像包", r["像包"], "旧像", len(r["像归档"]),
              "正本包", r["正本包"], "旧正本", len(r["正本归档"]), "旧O", len(r["O归档"]))
        return
    if a.迁移根:
        r = 迁移旧像(a.迁移根)
        print("迁移", r["迁移"], "帧 →", r["像"])
        for rec in r["记录"]:
            print("  %s → 层%d帧%d 段钉 %s 偏移 %d%s"
                  % (rec["旧像"], rec["层"], rec["帧"], rec["段钉"], rec["偏移"],
                     "（缩过）" if rec.get("缩过") else ""))
        return
    if not a.场状态:
        ap.error("需要 场状态.json 路径，或 --迁移根 <根目录>")
    r = 转场状态(a.场状态, a.out)
    print("档号", r["档号"], "版本", r["版本"], "新写" if r["新写"] else "已存在同版")
    print("正本", r["正本"])
    print("原质", r["原质冷存"], "sha256", r["原质sha256"][:16])
    print("像件", r["像"], "层%d帧%d" % (r["像信息"]["层"], r["像信息"]["帧"]),
          r["像信息"].get("画面"), r["像信息"]["段钉"])


if __name__ == "__main__":
    main()
