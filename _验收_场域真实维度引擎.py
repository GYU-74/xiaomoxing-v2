#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 CA 验收：场外读真实维度引擎（图 PIL/OCR、声 wave、文真实解析 + 回落）。"""
import importlib.util
import io
import math
import os
import struct
import sys
import wave

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

通过 = 未过 = 0


def load_host():
    spec = importlib.util.spec_from_file_location("host", os.path.join(BASE, "05_宿主解释器.py"))
    h = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h)
    return h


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
    # 文：真实文本/代码/结构，图声维沉默
    t = h.多维分解("这是一段中文文本，用来测试字面维度。".encode("utf-8"), "文")
    c = h.多维分解(b"def add(a, b):\n    return a + b\n", "文")
    判(t["色"] == 0.0 and t["声"] == 0.0 and t["字"] >= 0.5,
       "CA1 文块色声沉默、字面维高", t)
    判(c["色"] == 0.0 and c["声"] == 0.0 and c["码"] >= 0.4 and c["字"] >= 0.3 and c["构"] >= 0.2,
       "CA1b 代码块码高且字/构并存", c)

    have_pil = True
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        have_pil = False
    if have_pil:
        # 代码文字图
        im = Image.new("RGB", (1200, 400), "white")
        d = ImageDraw.Draw(im)
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 44)
        except Exception:
            font = None
        d.text((30, 30), "def add(a, b):\n    return a + b", fill="black", font=font, spacing=16)
        buf = io.BytesIO(); im.save(buf, "PNG"); raw = buf.getvalue()
        料图 = {"data": raw, "sha16": "tcode"}
        v_code = h.多维分解(raw[:64], "图", 料图, 0)
        v_code2 = h.多维分解(raw[:64], "图", 料图, 0)
        判(v_code["码"] >= 0.4 and v_code["字"] >= 0.2 and v_code["声"] == 0.0,
           "CA2 真实代码图 OCR 出字/码、声沉默", v_code)
        判(v_code == v_code2, "CA2b 同块真实解析缓存确定性", {"a": v_code["字"], "b": v_code2["字"]})

        # 彩色图（真实像素瓦片，色高）
        im2 = Image.new("RGB", (640, 480))
        px = im2.load()
        for y in range(480):
            for x in range(640):
                px[x, y] = (255 if x < 213 else 0,
                            200 if 213 <= x < 426 else 20,
                            255 if x >= 426 else 40)
        buf2 = io.BytesIO(); im2.save(buf2, "PNG"); raw2 = buf2.getvalue()
        料色 = {"data": raw2, "sha16": "tcolor"}
        v_col = h.多维分解(raw2[1000:1064], "图", 料色, 1000)
        v_col0 = h.多维分解(raw2[:64], "图", 料色, 0)
        判(v_col["色"] >= 0.4 and v_col["声"] == 0.0 and
           (v_col["色"] != v_col0["色"] or v_col["构"] != v_col0["构"]),
           "CA3 彩色图真实像素色维高且块间不同", {"块1000": v_col, "块0": v_col0})
        判(all(v_col[k] == h.多维分解(raw2[1000:1064], "图", 料色, 1000)[k]
               for k in ("字", "码", "色", "声", "构")),
           "CA3b 同块重复调用一致", v_col)
    else:
        print("[跳过] CA2/CA3 当前环境无 PIL，走回落路径")

    # 声：真实 WAV 波形段 vs 静音
    fr = b"".join(struct.pack("<h", int(30000 * math.sin(2 * math.pi * 440 * i / 8000)))
                  for i in range(4000))
    buf3 = io.BytesIO()
    with wave.open(buf3, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(fr)
    料声 = {"data": buf3.getvalue(), "sha16": "taudio"}
    v_snd = h.多维分解(b"\0" * 64, "声", 料声, 1000)
    判(v_snd["声"] >= 0.45 and v_snd["字"] == 0.0 and v_snd["码"] == 0.0
       and v_snd["色"] == 0.0 and v_snd["构"] == 0.0,
       "CA4 真实 WAV 波形声维高、其他维沉默", v_snd)
    fr0 = b"\0" * 8000
    buf4 = io.BytesIO()
    with wave.open(buf4, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(fr0)
    v_sil = h.多维分解(b"\0" * 64, "声", {"data": buf4.getvalue(), "sha16": "tsilence"}, 1000)
    判(v_sil["声"] <= 0.1, "CA4b 静音 WAV 声维低", v_sil)

    # 回落：无完整料仍走多维代理
    raw图 = bytes((i * 37 + 11) % 256 for i in range(64))
    v_fb = h.多维分解(raw图, "图")
    判(set(v_fb) == {"字", "码", "色", "声", "构"} and v_fb["色"] >= 0.5,
       "CA5 无料回落字节代理仍五维", v_fb)
    src02 = open(os.path.join(BASE, "02_环境源式主件.txt"), encoding="utf-8").read()
    law = next((ln for ln in src02.splitlines() if ln.startswith("律 场外读 ")), "")
    判("场外分解($块,模名($料),$料,$位)" in law,
       "CA6 场外读传料与位给真实分解", {"law_ok": True})

    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
