# -*- coding: utf-8 -*-
"""视频输入器官：帧 → 判断材料 + 并列维（判据 CS）。

纪律：
- 只辨认不复现：不把帧/像素写进账，每帧只出一条 {文, 维}；
- 抽帧间隔由调用方/工具给（帧率必传），器官不设采帧常数；
- 维逐维并列：图五维 + 视.动/视.变/视.亮（+ 权重库开时的 图.*），不合成总分。
"""
import glob
import hashlib
import io
import os
import subprocess
import sys
import tempfile

_BASE = os.path.dirname(os.path.abspath(__file__))
if _BASE not in sys.path:
    sys.path.insert(0, _BASE)

_格 = 32          # 比较用降采样边长（测量分辨率，不是阈值/常数律条）


def _宿主():
    try:
        import 膜 as 膜mod
        return 膜mod._宿主()
    except Exception:
        return None


def 抽帧(路径, 帧率, 输出目录=None):
    """工具侧抽帧：按调用方给的帧率用 ffmpeg 解码为 PNG 序列（临时目录，不入账）。

    返回 (帧路径列表|None, 原因)。
    """
    try:
        f = float(帧率)
    except Exception:
        return None, "必须由调用方给帧率（本器官不设采帧常数）"
    if f <= 0:
        return None, "帧率必须为正数"
    目录 = 输出目录 or tempfile.mkdtemp(prefix="xm视频帧_")
    os.makedirs(目录, exist_ok=True)
    模板 = os.path.join(目录, "帧_%05d.png")
    for old in glob.glob(os.path.join(目录, "帧_*.png")):
        try:
            os.remove(old)
        except Exception:
            pass
    try:
        r = subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(路径),
             "-vf", "fps=%s" % f, 模板],
            capture_output=True, text=True, timeout=300)
    except FileNotFoundError:
        return None, "本机没有 ffmpeg，无法抽帧；请由工具解码后直接传帧列表"
    except Exception as e:
        return None, "抽帧失败：" + str(e)[:160]
    if r.returncode != 0:
        return None, "ffmpeg 抽帧失败：" + (r.stderr or "").strip()[:200]
    帧们 = sorted(glob.glob(os.path.join(目录, "帧_*.png")))
    if not 帧们:
        return None, "没有抽到帧"
    return 帧们, ""


def _归一(帧):
    """把 bytes / 路径 / PIL.Image 归一成 (PNG bytes, 32×32 灰度 float 数组)。"""
    from PIL import Image
    import numpy as np
    if isinstance(帧, (bytes, bytearray)):
        im = Image.open(io.BytesIO(bytes(帧)))
    elif isinstance(帧, Image.Image):
        im = 帧
    else:
        im = Image.open(str(帧))
    im = im.convert("RGB")
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    png = buf.getvalue()
    l = im.convert("L").resize((_格, _格), Image.BILINEAR)
    gray = np.asarray(l, dtype=np.float32) / 255.0
    return png, gray


def 判断(帧们, 起号=1, 用权重库=None):
    """帧列表 → [{"文", 维, 帧号}]；每帧一判，维逐维并列。"""
    host = _宿主()
    cfg = None
    try:
        import 权重库
        cfg = 权重库.读配置()
        if 用权重库 is not None:
            cfg["开"] = bool(用权重库)
        if not cfg.get("开") or not cfg.get("图库径"):
            cfg = None
    except Exception:
        cfg = None
    出 = []
    prev = None
    for i, 帧 in enumerate(list(帧们 or [])):
        png, gray = _归一(帧)
        维 = {}
        if host is not None:
            料 = {"data": png, "sha16": hashlib.sha256(png).hexdigest()[:16]}
            图v = host.多维分解(png, "图", 料, 0)
            维.update({k: round(float(v), 3) for k, v in 图v.items()})
        亮 = float(gray.mean())
        维["视.亮"] = round(亮, 3)
        动文 = ""
        if prev is not None:
            d = abs(gray - prev)
            动 = float(d.mean())
            变 = float(d.max())
            维["视.动"] = round(动, 3)
            维["视.变"] = round(变, 3)
            动文 = "｜动 %.3f｜变 %.3f" % (动, 变)
        if cfg is not None:
            try:
                import 权重库
                外, _因 = 权重库.取图维(png, dict(cfg, 库径=cfg["图库径"]))
                for k, v in (外 or {}).items():
                    维[k] = float(v)
            except Exception:
                pass
        色 = 维.get("色", 0.0)
        构 = 维.get("构", 0.0)
        文 = "视频帧#%d：色 %.3f｜构 %.3f｜亮 %.3f%s" % (起号 + i, 色, 构, 亮, 动文)
        出.append({"文": 文, "维": 维, "帧号": 起号 + i})
        prev = gray
    return 出
