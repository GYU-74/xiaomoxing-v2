#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BW：家档像件块级增量（对底景脏块）＋ 换代游标 ＋ 冷归档。"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from PIL import Image, ImageChops, ImageDraw
import 场域家档 as J

通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 图(变体=0):
    img = Image.new("RGB", (J.像宽, J.像高), "#f7f9fb")
    d = ImageDraw.Draw(img)
    d.rectangle((30, 30, 970, 95), fill="#0a5a45")
    d.rectangle((50, 60, 450, 80), fill="#ffffff")
    for y in range(140, 880, 34):
        d.line((50, y, 950, y), fill="#dfe8e4", width=1)
    for i in range(12):
        d.rectangle((60, 160 + i * 34, 260 + (i * 37) % 180, 176 + i * 34), fill="#567")
    d.rectangle((600, 310 + 变体 * 10, 900, 360 + 变体 * 10), fill="#b03a2e")
    if 变体:
        d.rectangle((600, 500, 940, 540), fill="#117a5b")
    return img


def 同图(a, b):
    return ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox() is None


td = tempfile.mkdtemp(prefix="bw_")
像目录 = os.path.join(td, "像")
os.makedirs(像目录, exist_ok=True)
active = os.path.join(像目录, "场状态.mzp2")
base_img = 图(0)
new_img = 图(1)

# ---------- BW1 首帧底景 + 动面脏块增量 ----------
i0 = J.叠像(active, base_img)
i1 = J.叠像(active, new_img)
full_len = J._整帧载荷(new_img)[1]
mz_size = os.path.getsize(active)
判(i0["层"] == 0 and i0["帧"] == 0 and i1["层"] == 1 and i1["帧"] == 1
   and i1["矩形"] >= 1 and i1["载荷字节"] < max(1, full_len) * 0.55
   and i1["载荷字节"] < J._整帧载荷(new_img)[0].__len__()
   and os.path.exists(os.path.join(像目录, "最新.json")),
   "BW1 动面帧写相对底景脏块：块数>0、增量载荷显著小于整帧，游标落盘",
   {"矩形": i1["矩形"], "增量字节": i1["载荷字节"], "整帧像素压缩": full_len,
    "文件字节": mz_size})

# ---------- BW2 官方回放器合成 = 新帧；旧帧可按偏移回放 ----------
回放 = os.path.join(BASE, "样例_锚", "MZP2", "官方回放.py")
outdir = os.path.join(td, "play")
cp = subprocess.run([sys.executable, 回放, active, "--outdir", outdir],
                    capture_output=True, text=True, timeout=120)
latest = Image.open(os.path.join(outdir, "latest.png")) if cp.returncode == 0 else None
旧帧 = J.读指定帧(active, i0["偏移"])
新帧 = J.读指定帧(active, i1["偏移"])
判(cp.returncode == 0 and latest is not None and 同图(latest, new_img)
   and 同图(旧帧, base_img) and 同图(新帧, new_img)
   and "层账：{0: 0, 1: 1}" in cp.stdout,
   "BW2 官方回放器读脏块增量：最新合成=新帧；按旧偏移可回放旧帧",
   cp.stdout.splitlines()[0] if cp.stdout else cp.stderr[:100])

# ---------- BW3 换代：帧数过阈 → 新代底景，旧代封存、旧指针仍有效 ----------
td2 = tempfile.mkdtemp(prefix="bw_gen_")
像目录2 = os.path.join(td2, "像")
os.makedirs(像目录2, exist_ok=True)
p1 = os.path.join(像目录2, "场状态.mzp2")
a0 = J.叠像(p1, 图(0), 帧上限=1)
a1 = J.叠像(p1, 图(1), 帧上限=1)
old_size = os.path.getsize(p1)
a2 = J.叠像(p1, 图(2), 帧上限=1)       # 下一帧 seq=2 > 1 → 换代
游 = J._读游标(像目录2)
新路径 = os.path.join(像目录2, a2["文件"])
旧指针正本 = ("像=像/场状态.mzp2｜层=%d（%s）｜帧=%d｜画面=%d×%d｜段钉=%s｜偏移=%d｜说明=x"
              % (a1["层"], "动面", a1["帧"], J.像宽, J.像高, a1["段钉"], a1["偏移"]))
旧读回 = J._像信息自正本(旧指针正本, 像目录2)
判(a2["换代"] is True and a2["代"] == 2 and a2["层"] == 0 and a2["帧"] == 0
   and a2["文件"] == "场状态_g0002.mzp2" and os.path.isfile(新路径)
   and os.path.getsize(p1) == old_size and 游 and 游["当前"] == a2["文件"]
   and 游["代"] == 2 and 旧读回["段钉"] == a1["段钉"]
   and len([n for n in os.listdir(像目录2) if n.endswith(".mzp2")]) == 2,
   "BW3 帧数越阈换代：新代底景层0、旧代原地封存、旧正本指针仍回证",
   {"换代": a2["换代"], "文件": a2["文件"], "游标": 游})

# ---------- BW4 占比越阈换代（大改画面） ----------
td3 = tempfile.mkdtemp(prefix="bw_ratio_")
像目录3 = os.path.join(td3, "像")
os.makedirs(像目录3, exist_ok=True)
p3 = os.path.join(像目录3, "场状态.mzp2")
b0 = J.叠像(p3, 图(0), 占比阈=0.03)
b1 = J.叠像(p3, 图(1), 占比阈=0.03)
判(b1["换代"] is True and b1["代"] == 2 and b1["层"] == 0
   and J._读游标(像目录3)["当前"] == b1["文件"],
   "BW4 增量占比越阈触发换代（新代以当前帧为底景）",
   {"换代": b1["换代"], "文件": b1["文件"], "代": b1["代"]})

# ---------- BW5 旧版整帧文件兼容（无游标也可续写脏块） ----------
td4 = tempfile.mkdtemp(prefix="bw_legacy_")
像目录4 = os.path.join(td4, "像")
os.makedirs(像目录4, exist_ok=True)
p4 = os.path.join(像目录4, "场状态.mzp2")
J.写像(p4, 图(0))
l1 = J.叠像(p4, 图(1))
判(l1["层"] == 1 and l1["帧"] == 1 and l1["载荷字节"] < J._整帧载荷(图(1))[1] * 0.55
   and os.path.isfile(os.path.join(像目录4, "最新.json"))
   and 同图(J._读像帧(p4), 图(1)),
   "BW5 旧整帧 .mzp2 无游标可直接续写脏块增量，兼容读回新帧",
   {"矩形": l1["矩形"], "增量字节": l1["载荷字节"]})

# ---------- BW6 冷归档：旧代像件/旧正本/O 打 tar.gz + 重定向 + 可读回 ----------
根6 = os.path.join(td, "冷归档根")
像6 = os.path.join(根6, "像")
正本6 = os.path.join(根6, "正本")
原质6 = os.path.join(正本6, "O")
os.makedirs(像6, exist_ok=True)
os.makedirs(原质6, exist_ok=True)
# 造 3 代像：g1 legacy → g2 → g3（当前）
pg = os.path.join(像6, "场状态.mzp2")
g1 = J.叠像(pg, 图(0), 帧上限=1)
g1b = J.叠像(pg, 图(1), 帧上限=1)
g2 = J.叠像(pg, 图(2), 帧上限=1)
g2b = J.叠像(os.path.join(像6, g2["文件"]), 图(0), 帧上限=1)
g3 = J.叠像(os.path.join(像6, g2b["文件"]), 图(1), 帧上限=1)
# 造 3 版正本 + O，每版 md 指向对应像帧
infos = [g1b, g2b, g3]
for k, info in enumerate(infos, 1):
    件名 = "场状态_%d.json" % k
    with open(os.path.join(原质6, 件名), "w", encoding="utf-8") as f:
        json.dump({"k": k, "值": "原质%d" % k}, f, ensure_ascii=False)
    md = ("# 口径=KU-MOL/v0.2⊕家档v1.0 档=test%d\n"
          "冷存=正本/O/%s（与源件逐字节一致）\n"
          "像=像/%s｜层=%d（%s）｜帧=%d｜画面=%d×%d｜段钉=%s｜偏移=%d｜说明=像只记屏\n"
          % (k, 件名, info["文件"], info["层"], "底景" if info["层"] == 0 else "动面",
             info["帧"], J.像宽, J.像高, info["段钉"], info["偏移"]))
    with open(os.path.join(正本6, "家档正本_v%04d_test.md" % k), "w", encoding="utf-8") as f:
        f.write(md)
r6 = J.冷归档(根6, 保留正本=1, 保留代=1)
mz_left = sorted(n for n in os.listdir(像6) if n.endswith(".mzp2"))
md_left = sorted(n for n in os.listdir(正本6) if n.startswith("家档正本_v"))
o_left = sorted(os.listdir(原质6))
# 旧代读回：经重定向读取旧指针 + 取归档字节核 sha
info旧 = J._像信息自正本(open(os.path.join(正本6, md_left[0]), encoding="utf-8").read(), 像6)
旧指针 = ("像=像/场状态.mzp2｜层=%d（%s）｜帧=%d｜画面=%d×%d｜段钉=%s｜偏移=%d｜说明=x"
          % (infos[0]["层"], "动面", infos[0]["帧"], J.像宽, J.像高,
             infos[0]["段钉"], infos[0]["偏移"]))
info旧档 = J._像信息自正本(旧指针, 像6)
归档像字节 = J.取归档(根6, "像/场状态.mzp2")
manifest = json.load(open(os.path.join(根6, "归档", "归档清单.json"), encoding="utf-8"))
旧O字节 = J.取归档(根6, "正本/O/场状态_1.json")
判(r6["像包"] and len(r6["像归档"]) == 2 and len(mz_left) == 1
   and mz_left == [g3["文件"]] and r6["正本包"] and len(r6["正本归档"]) == 2
   and len(md_left) == 1 and md_left == ["家档正本_v0003_test.md"]
   and o_left == ["场状态_3.json"]
   and J.钉(归档像字节) == info旧档["文件sha256"]
   and len(归档像字节) == info旧档["字节"]
   and json.loads(旧O字节.decode("utf-8"))["k"] == 1
   and len(manifest["包"]) == 2,
   "BW6 冷归档：旧代像/旧正本/旧O 入 tar.gz、热窗口保留、重定向可读回核 sha",
   {"像剩": mz_left, "正本剩": md_left, "O剩": o_left,
    "归档清单包数": len(manifest["包"])})

# ---------- BW7 归档后按旧正本仍能按偏移回放旧帧 ----------
旧帧图 = J.读指定帧(os.path.join(像6, "场状态.mzp2"), infos[0]["偏移"])
新帧图 = J.读指定帧(os.path.join(像6, "场状态_g0003.mzp2"), info旧["偏移"])
判(同图(旧帧图, 图(1)) and 同图(新帧图, 图(1)),
   "BW7 冷归档后旧正本经重定向仍可回放对应旧帧，热正本正常读",
   {"旧层": infos[0]["层"], "旧帧": infos[0]["帧"]})

print("合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
