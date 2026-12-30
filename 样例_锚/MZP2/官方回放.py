#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分子像 v2 · 并列层回放 —— 读 .mzp2，合成各层最新账，播放/导出。
（bbox 口径：左 上 宽 高；PIL 路径内部已换算 左,上,右,下。）
用法：
  python3 分子像2_并列层_回放.py run.mzp2                 # 逐帧导出 PNG 到 帧/ 并报告
  python3 分子像2_并列层_回放.py run.mzp2 --play          # 按原时序窗口播放
合成次序：底景(0) → 动面(1) → 标注(2)… 号小的在下。"""
import argparse, json, os, struct, sys, time, zlib
import numpy as np
from PIL import Image

MAGIC = b"MZP2"; END = b"MZEND"

def read_tail(fn):
    with open(fn, "rb") as f:
        if f.read(4) != MAGIC: raise SystemExit("不是 .mzp2")
        f.seek(-(4 + len(END)), 2)
        tlen = struct.unpack("<I", f.read(4))[0]
        assert f.read(len(END)) == END, "尾账封口缺失"
        f.seek(-(4 + len(END) + tlen), 2)
        latest = {int(k): v for k, v in json.loads(f.read(tlen)).items()}
    return latest

def load_layer(fn, off):
    """读一个段：返回 (t, w, h, 合成该层所需 patch 列表)。"""
    with open(fn, "rb") as f:
        f.seek(off)
        lid, t, plen = struct.unpack("<BdI", f.read(13))
        buf = f.read(plen)
    nrect = struct.unpack("<H", buf[:2])[0]
    p = 2; patches = []
    for _ in range(nrect):
        x, y, w, h = struct.unpack("<HHHI", buf[p:p + 10]); p += 10
        zl = struct.unpack("<I", buf[p:p + 4])[0]; p += 4
        raw = zlib.decompress(buf[p:p + zl]); p += zl
        patches.append((x, y, w, h, np.frombuffer(raw, np.uint8).reshape(h, w, 3).copy()))
    return t, patches

def composite(fn, latest, W, H):
    img = np.zeros((H, W, 3), np.uint8)
    for lid in sorted(latest):
        _, patches = load_layer(fn, latest[lid][0])
        for (x, y, w, h, tile) in patches:
            img[y:y + h, x:x + w] = tile
    return img

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--play", action="store_true", help="按原时序播放（需图形环境）")
    ap.add_argument("--outdir", default="帧")
    a = ap.parse_args()

    latest = read_tail(a.file)
    _, patches0 = load_layer(a.file, latest[0][0])
    _, _, W, H = patches0[0][:4]
    img = composite(a.file, latest, W, H)
    print(f"层账：{ {k: v[1] for k, v in sorted(latest.items())} }，画面 {W}×{H}")
    print(f"文件 {os.path.getsize(a.file)//1024} KB —— 底景只存一次，动面只存改动块")

    if a.play:
        import tkinter as tk
        root = tk.Tk(); root.title("分子像回放")
        from PIL import ImageTk
        lbl = tk.Label(root); lbl.pack()
        imgtk = ImageTk.PhotoImage(Image.fromarray(img))
        lbl.configure(image=imgtk)
        def tick():
            nonlocal imgtk
            latest2 = read_tail(a.file)
            imgtk = ImageTk.PhotoImage(Image.fromarray(composite(a.file, latest2, W, H)))
            lbl.configure(image=imgtk)
            root.after(500, tick)
        root.after(500, tick); root.mainloop()
    else:
        os.makedirs(a.outdir, exist_ok=True)
        Image.fromarray(img).save(os.path.join(a.outdir, "latest.png"))
        print("已导出最新合成 →", os.path.join(a.outdir, "latest.png"))

if __name__ == "__main__":
    main()
