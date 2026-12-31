# -*- coding: utf-8 -*-
"""判据 AN：官方回放交叉验证与判定链复算。

运行：python3 _验收_场域官方交叉验证.py
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook as E

样例 = os.path.join(BASE, "样例_锚", "MZP2")
参考PNG = "be21aef17f0baf04b1bf148f8a23bda4e879b346a64637fdd711bea012e646a8"
PASS, FAIL, SKIP = [], [], []


def check(tid, name, cond, detail=""):
    (PASS if cond else FAIL).append((tid, name, bool(cond), detail))
    print("[%s] %s %s  %s" % ("通过" if cond else "未过", tid, name, detail))


def skip(tid, name, detail=""):
    SKIP.append(tid)
    print("[跳过] %s %s  %s" % (tid, name, detail))


def sha256(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def 重建mzp2(td):
    """只拿源+工具重跑全链，返回 mzp2 路径。"""
    for 名 in ("MZP2双层样例.家语", "编码器_b2135.elf"):
        with open(os.path.join(样例, 名), "rb") as f:
            data = f.read()
        with open(os.path.join(td, 名), "wb") as f:
            f.write(data)
    工具 = os.path.join(td, "编码器_b2135.elf")
    os.chmod(工具, 0o755)
    subprocess.run([工具, "MZP2双层样例.家语"], cwd=td, check=True,
                   capture_output=True, timeout=120)
    中 = os.path.join(td, "产物.elf")
    os.chmod(中, 0o755)
    r = subprocess.run([中], cwd=td, capture_output=True, timeout=120)
    out = os.path.join(td, "双层样例.mzp2")
    with open(out, "wb") as f:
        f.write(r.stdout)
    return out


def main():
    with tempfile.TemporaryDirectory() as td:
        mzp2 = 重建mzp2(td)
        with open(mzp2, "rb") as f:
            b = f.read()

        # AN1：字段宽度与官方 <BdI / <HHHI 一致（载荷前 2 字节是块数 nrect）
        lid, t, plen = struct.unpack("<BdI", b[4:17])
        nrect = struct.unpack("<H", b[17:19])[0]
        x, y, w, h = struct.unpack("<HHHI", b[19:29])
        zl = struct.unpack("<I", b[29:33])[0]
        check("AN1", "段头 <BdI、块数 <H、块头 <HHHI 解出全对",
              lid == 0 and t == 0.0 and plen == 39 and nrect == 1 and
              (x, y, w, h) == (0, 0, 2, 2) and zl == 23,
              {"lid": lid, "t": t, "plen": plen, "nrect": nrect,
               "x": x, "y": y, "w": w, "h": h, "zl": zl})

        # AN2/AN3：官方回放器交叉验证
        try:
            import numpy  # noqa: F401
            from PIL import Image  # noqa: F401
            有依赖 = True
        except Exception as exc:
            有依赖 = False
            skip("AN2", "官方回放读通（缺 numpy/PIL）", str(exc))
            skip("AN3", "导出 PNG 哈希一致（缺 numpy/PIL）", str(exc))
        if 有依赖:
            outdir = os.path.join(td, "帧")
            r = subprocess.run([sys.executable, os.path.join(样例, "官方回放.py"),
                                mzp2, "--outdir", outdir],
                               capture_output=True, text=True, timeout=120)
            check("AN2", "官方回放器读通（退出码 0，报「画面 2×2」）",
                  r.returncode == 0 and "画面 2×2" in (r.stdout or ""),
                  {"退出码": r.returncode, "输出": (r.stdout or "").strip().splitlines()[-2:]})
            png = os.path.join(outdir, "latest.png")
            h = sha256(png) if os.path.isfile(png) else ""
            check("AN3", "官方导出 PNG 与参考哈希逐字节一致",
                  h == 参考PNG, {"实算": h, "参考": 参考PNG})

    # AN4：判定链 19 环复算
    链 = [json.loads(l) for l in
          open(os.path.join(BASE, "样例_锚", "判定链_19环.jsonl"), encoding="utf-8")
          if l.strip()]
    前, 坏 = "GENESIS", []
    for r in 链:
        if r["prev_hash"] != 前:
            坏.append((r["seq"], "prev_hash 断链"))
        obj = {k: v for k, v in r.items() if k != "rec_hash"}
        算 = hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()
        if 算 != r["rec_hash"]:
            坏.append((r["seq"], "rec_hash 不符"))
        前 = r["rec_hash"]
    check("AN4", "判定链 19 环：prev_hash 不断链、rec_hash 全对、seq 连续",
          not 坏 and [r["seq"] for r in 链] == list(range(1, 20)),
          {"环数": len(链), "问题": 坏, "末环": 前[:16]})

    print("\n合计 通过 %d / 未过 %d / 跳过 %d" % (len(PASS), len(FAIL), len(SKIP)))
    for row in FAIL:
        print("未过：", row)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
