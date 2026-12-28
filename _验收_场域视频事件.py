#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 CS 验收：视频输入模块参与权重事件（逐帧并列入流，同一份 W）。

隔离：XIAOMOXING_DATA 指向临时目录，账/日志只写临时目录。
"""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TD = tempfile.mkdtemp(prefix="cs_data_")
os.environ["XIAOMOXING_DATA"] = TD
通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def _载(名, 路径):
    spec = importlib.util.spec_from_file_location(名, 路径)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _帧(色):
    from PIL import Image
    im = Image.new("RGB", (64, 48), 色)
    b = io.BytesIO()
    im.save(b, format="PNG")
    return b.getvalue()


def main():
    账mod = _载("记忆账", os.path.join(BASE, "记忆账.py"))
    膜mod = _载("膜", os.path.join(BASE, "膜.py"))
    器官 = _载("器官_视频", os.path.join(BASE, "器官_视频.py"))
    账 = 账mod.记忆账(os.path.join(TD, "账"))
    膜 = 膜mod.膜(账, TD)

    黑, 黑2, 白 = _帧((0, 0, 0)), _帧((0, 0, 0)), _帧((255, 255, 255))

    # CS4 采帧不设常数
    帧们, 因 = 器官.抽帧("不存在.mp4", None)
    判(帧们 is None and "帧率" in str(因), "CS4 抽帧必须由调用方给帧率", 因)

    # CS2 逐帧并列事件入同一份 W
    r, 因 = 膜.入视频([黑, 黑2, 白], 源="视频")
    判(not 因 and r and r["帧数"] == 3, "CS2 三帧 → 三条事件", (r or {}).get("帧数"))
    事们 = r["事件们"]
    判(all(e["源"] == "视频" and e["题"] == "视频" for e in 事们),
       "CS2b 源=视频、题=视频", [e["源"] for e in 事们])
    w = [账.读W(e["文"]) for e in 事们]
    # CS2c 判「在册」只看：认得出这句、态还活着、进过一次。
    # 不看维数——全黑帧的量出来就是 0，0 是合法测量值，不是没入册（审核 12-28 指出）。
    判(all((x.get("文") or "") == e["文"] and str(getattr(x.get("断言"), "态", "活")) == "活"
           for x, e in zip(w, 事们)), "CS2c 三帧都在同一份 W 在册（在册·活）",
       [x.get("文") for x in w])
    判(all(x.get("调用", 0) == 0 for x in w), "CS2c2 三帧都是新事件不是调用",
       [x.get("调用") for x in w])

    # CS3 并列维：图五维 + 视.*（首帧无动/变），无总分
    首, 三 = 事们[0]["维"], 事们[2]["维"]
    判(all(k in 首 for k in ("字", "码", "色", "声", "构")) and "视.亮" in 首,
       "CS3 单帧带图五维+视.亮", sorted(k for k in 首 if k in ("字", "码", "色", "声", "构", "视.亮")))
    判("视.动" not in 首 and "视.变" not in 首 and "视.动" in 三 and "视.变" in 三,
       "CS3b 首帧没有上一帧故无动/变，后续帧有", {k: 三[k] for k in ("视.动", "视.变")})
    禁 = [k for v in 事们 for k in (v.get("维") or {}) if k in ("总分", "调制", "参与度")]
    判(not 禁, "CS3c 没有任何总分/调制/参与度维", 禁)

    # CS7 差值可判：白 vs 黑 的 动/变 大于 黑 vs 黑
    动2 = 事们[1]["维"].get("视.动", 0)
    动3 = 事们[2]["维"].get("视.动", 0)
    变3 = 事们[2]["维"].get("视.变", 0)
    判(动3 > 动2 + 0.1 and 变3 > 0.5,
       "CS7 差异越大 视.动/视.变 越大", {"帧2动": 动2, "帧3动": 动3, "帧3变": 变3})
    判(事们[0]["维"]["视.亮"] < 事们[2]["维"]["视.亮"],
       "CS7b 亮度可判", {"黑": 事们[0]["维"]["视.亮"], "白": 事们[2]["维"]["视.亮"]})

    # CS5 只辨认不复现：账行没有像素、没有图路径字段
    rows = []
    if os.path.isfile(账.日志):
        for ln in open(账.日志, encoding="utf-8"):
            if ln.strip():
                rows.append(json.loads(ln))
    判(len(rows) >= 3 and all(not any(k in row["文"] for k in ("PNG", "帧_"))
                             for row in rows), "CS5 账里没有像素/帧路径，只有判断文", len(rows))
    维键 = set()
    for row in rows:
        维键 |= set((row.get("维") or {}).keys())
    判(not (维键 & {"总分", "调制", "参与度"}), "CS5b 账的维键无总分", len(维键))

    # CS6 同帧同序号重复 = 调用，不涨权
    权前 = {e["文"]: 账.读W(e["文"]).get("权") for e in 事们}
    r2, 因2 = 膜.入视频([黑, 黑2, 白], 源="视频")
    调用们 = [e.get("调用") for e in r2["事件们"]]
    权后 = {e["文"]: 账.读W(e["文"]).get("权") for e in 事们}
    判(all(调用们) and 权前 == 权后, "CS6 重复投喂=调用不涨权",
       {"调用": 调用们, "权前": list(权前.values())[:1]})

    # CS1 膜闭拒入
    闭膜 = 膜mod.膜(账, TD, 闭=lambda: True)
    r3, 因3 = 闭膜.入视频([黑])
    判(r3 is None and "膜闭" in str(因3), "CS1 膜闭时拒入", 因3)

    # CS8 ffmpeg 抽帧（无 ffmpeg 如实降级）
    if shutil.which("ffmpeg"):
        mp4 = os.path.join(TD, "样片.mp4")
        rr = subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
             "-i", "color=c=red:s=64x48:d=1:r=2", "-pix_fmt", "yuv420p", mp4],
            capture_output=True, text=True, timeout=120)
        if rr.returncode == 0 and os.path.isfile(mp4):
            帧s, 因4 = 膜.入视频文件(mp4, 2, 源="视频", 起号=10)
            判(not 因4 and 帧s and 帧s["帧数"] >= 1,
               "CS8 ffmpeg 按给定帧率抽帧并入流", (帧s or {}).get("帧数"))
        else:
            判(False, "CS8 ffmpeg 合成样片失败", (rr.stderr or "")[:120])
    else:
        print("[跳过] CS8 本机无 ffmpeg（如实降级路径已由 CS4 覆盖）")

    # CS3d 权重库开时带 图.* 并列维（不可用则跳过）
    try:
        import 权重库
        cfg = 权重库.读配置()
        if cfg.get("开") and 权重库.探测(cfg.get("图库径") or "")["可用"]:
            图维 = [k for k in 首 if k.startswith("图")]
            判(len(图维) > 0, "CS3d 权重库开：图.* 外部视觉维并列", len(图维))
        else:
            print("[跳过] CS3d 权重库未开或视觉库不可用")
    except Exception as e:
        print("[跳过] CS3d", str(e)[:100])

    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
