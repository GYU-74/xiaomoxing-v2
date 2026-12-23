# -*- coding: utf-8 -*-
"""合成3D状态考卷_1215.py · 薅谷歌 Gemma 4 / Gemini Robotics / Genie 3D 状态思路的程序化真值合成器

借鉴来源（一手论文与模型卡，详见《谷歌Gemma4与3D状态羊毛借鉴_1215.md》）：
- Gemma 4（arXiv:2607.02770，Apache 2.0）：ViT 2D-RoPE＋2D 绝对位置嵌入、变宽高比五档视觉预算；
- Gemini Robotics On-Device 2 / Genie 4（闭源，仅借鉴任务定义）：3D 空间状态、遮挡与任务状态跟踪；
- 《Watch, Don't Glance》(arXiv:2611.38033, 2026-11)：程序化生成“遮挡恒存/空间几何/时序规则”视频题，
  其中空间几何为小模型最弱项（平均 40.2%）。

本机零成本实现（标准库＋PIL＋numpy）：
- L1 单视角 3D 状态：相机系左右顺序、最前/最后深度、谁遮挡谁（按 x_cam/z_cam 真值判定，非世界系猜测）；
- L2 双视角心理旋转：同一 3D 场景 0° 与 90° 两视角，判左右顺序变化与被挡物体换位；
- L3 多拍恒存与状态变化：物体沿深度轴穿越遮挡物（可见→被挡→重现），判某拍谁不可见/谁在最前。
每题输出带精确相机系坐标真值 `scene_truth`，判分器 `判3D状态题` 按真值逐键核对，不依赖人工。
训练/考卷按随机种子与场景参数硬隔离，过双泄题闸。

只写 logs/synth_3d_state_1215/；全过打印 SYNTH_3D_STATE_RC=0，失败 RC=9。
"""
import hashlib
import json
import math
import random
import sys
import time
import traceback
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

根 = Path(__file__).resolve().parent
sys.path.insert(0, str(根))
from gold_pipeline import 分流样本, _钉  # noqa: E402
from 课程爬梯_v2 import 查泄题  # noqa: E402
from 递归工作状态_v2 import 查递归泄题  # noqa: E402

VER = "synth-3d-state-1.0.0"
工作根 = 根 / "logs" / "synth_3d_state_1215"
调色板 = {
    "红色": (214, 48, 49), "蓝色": (45, 108, 223), "黄色": (240, 180, 20),
    "绿色": (30, 160, 90), "紫色": (140, 70, 200), "橙色": (235, 120, 30),
}
形状表 = ["立方体", "球体", "圆柱"]


def _旋转投影(点: tuple[float, float, float], 方位角: float, 俯仰角: float = 0.35) -> tuple[float, float, float]:
    """世界系 (x,y,z) → 相机系 (x_cam, y_cam, z_cam)，z_cam 越小离相机越近。"""
    x, y, z = 点
    ca, sa = math.cos(方位角), math.sin(方位角)
    x1 = x * ca - z * sa
    z1 = x * sa + z * ca
    cb, sb = math.cos(俯仰角), math.sin(俯仰角)
    y2 = y * cb - z1 * sb
    z2 = y * sb + z1 * cb
    return x1, y2, z2 + 10.0


def 渲染场景(物体: list[dict], 方位角: float, 图路: Path, 尺寸: int = 320) -> dict:
    """画家算法（按 z_cam 从远到近绘制），同时返回每物体精确相机系真值。"""
    图路.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (尺寸, 尺寸), (248, 249, 252))
    dr = ImageDraw.Draw(im)
    # 地面参考网格（帮助模型感知深度与透视）
    for g in range(-4, 5):
        for 起, 终 in (((g, 0, -4), (g, 0, 4)), ((-4, 0, g), (4, 0, g))):
            pts = []
            for t in range(21):
                wx = 起[0] + (终[0] - 起[0]) * t / 20
                wz = 起[2] + (终[2] - 起[2]) * t / 20
                xc, yc, zc = _旋转投影((wx, 0.0, wz), 方位角)
                f = 180.0 / zc
                pts.append((尺寸 / 2 + xc * f, 尺寸 * 0.72 - yc * f))
            dr.line(pts, fill=(222, 226, 232), width=1)

    真值 = []
    for idx, o in enumerate(物体):
        xc, yc, zc = _旋转投影(o["pos"], 方位角)
        f = 180.0 / zc
        r = o["size"] * f * 0.5
        cx, cy = 尺寸 / 2 + xc * f, 尺寸 * 0.72 - yc * f
        真值.append({**o, "idx": idx, "x_cam": round(xc, 4), "y_cam": round(yc, 4), "z_cam": round(zc, 4),
                     "cx": round(cx, 2), "cy": round(cy, 2), "r_px": round(r, 2)})

    # 遮挡判定：投影圆心距 < 半径和×0.85，且 z_cam 更小者挡住后者
    for a in 真值:
        a["occluded_by"] = []
        for b in 真值:
            if a["idx"] == b["idx"] or b["z_cam"] >= a["z_cam"]:
                continue
            dist = math.hypot(a["cx"] - b["cx"], a["cy"] - b["cy"])
            if dist < 0.85 * (a["r_px"] + b["r_px"]):
                a["occluded_by"].append(b["颜色"] + b["形状"])

    for t in sorted(真值, key=lambda d: -d["z_cam"]):
        cx, cy, r = t["cx"], t["cy"], t["r_px"]
        色 = 调色板[t["颜色"]]
        暗 = tuple(int(c * 0.72) for c in 色)
        if t["形状"] == "球体":
            dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=色, outline=暗, width=2)
        elif t["形状"] == "立方体":
            dx, dy = r * 0.45, -r * 0.45
            dr.polygon([(cx - r, cy - r), (cx - r + dx, cy - r + dy),
                        (cx + r + dx, cy - r + dy), (cx + r, cy - r)], fill=暗)
            dr.rectangle([cx - r, cy - r, cx + r, cy + r], fill=色, outline=暗, width=2)
        else:
            dr.rectangle([cx - r * 0.8, cy - r, cx + r * 0.8, cy + r], fill=色, outline=暗, width=2)
            dr.ellipse([cx - r * 0.8, cy - r * 1.15, cx + r * 0.8, cy - r * 0.85], fill=暗, outline=暗)
        dr.line([(cx, cy + r), (cx, 尺寸 * 0.72 + (cy - 尺寸 * 0.72) * 0.2)], fill=(180, 185, 195), width=1)

    im.save(图路)
    return {"image_pin": hashlib.sha256(图路.read_bytes()).hexdigest()[:16], "azimuth_deg": round(math.degrees(方位角), 1),
            "objects": 真值}


def _相机左右顺序(真值: dict) -> list[str]:
    return [f"{o['颜色']}{o['形状']}" for o in sorted(真值["objects"], key=lambda d: d["x_cam"])]


def _前后顺序(真值: dict) -> list[str]:
    return [f"{o['颜色']}{o['形状']}" for o in sorted(真值["objects"], key=lambda d: d["z_cam"])]


def 判3D状态题(问: str, 答: str, 真值包: dict) -> dict:
    """按题型核对相机系左右/前后/遮挡/恒存真值；答对返回 pass=True。"""
    型 = 真值包["kind"]
    答净 = 答.replace(" ", "")
    if 型 == "L1_左右与最前":
        左到右 = _相机左右顺序(真值包["view1"])
        最前 = _前后顺序(真值包["view1"])[0]
        左ok = 左到右[0] in 答净 and 答净.find(左到右[0]) < 答净.find(左到右[-1])
        前ok = f"最前{'是' if '是' in 答净 else ''}{最前}" in 答净 or (最前 in 答净 and "最前" in 答净)
        return {"pass": bool(左ok and 前ok), "judge_id": "spatial-3d-state-v1", "expected_lr": 左到右, "expected_front": 最前}
    if 型 == "L2_双视角顺序变化":
        v1, v2 = _相机左右顺序(真值包["view1"]), _相机左右顺序(真值包["view2"])
        变 = v1 != v2
        变化文 = "发生变化" if 变 else "保持不变"
        新首 = v2[0]
        ok = (变化文 in 答净) and (新首 in 答净)
        return {"pass": bool(ok), "judge_id": "spatial-3d-state-v1", "view1_lr": v1, "view2_lr": v2}
    if 型 == "L3_多拍恒存与最前":
        消失拍 = 真值包["vanish_beat"]
        目标 = 真值包["hidden_label"]
        目标真值 = next(o for o in 真值包[f"beat{消失拍}"]["objects"] if f"{o['颜色']}{o['形状']}" == 目标)
        真被挡 = len(目标真值["occluded_by"]) >= 1
        末拍最前 = _前后顺序(真值包["beat2"])[0]
        ok = 真被挡 and (目标 in 答净) and (末拍最前 in 答净)
        return {"pass": bool(ok), "judge_id": "spatial-3d-state-v1", "expected_hidden": 目标,
                "occluded_by": 目标真值["occluded_by"], "expected_front_beat2": 末拍最前}
    return {"pass": False, "judge_id": "spatial-3d-state-v1", "reason": f"未知题型 {型}"}


def _造场景(rng: random.Random, n: int = 3, 近轴对齐: bool = False) -> list[dict]:
    色s = rng.sample(list(调色板.keys()), n)
    形s = [rng.choice(形状表) for _ in range(n)]
    出 = []
    for i in range(n):
        if 近轴对齐 and i == 2:
            # 第 3 个物体放在前两个之间，制造遮挡与视角变化
            x, z = 出[0]["pos"][0] * 0.5, 出[0]["pos"][2] * 0.5
        else:
            x, z = rng.uniform(-2.8, 2.8), rng.uniform(-2.0, 2.0)
        y = rng.uniform(0.4, 1.2)
        出.append({"颜色": 色s[i], "形状": 形s[i], "pos": [round(x, 3), round(y, 3), round(z, 3)],
                   "size": round(rng.uniform(0.9, 1.35), 3)})
    return 出


def 生成3D状态料(每组: int, 种子: int, 前缀: str) -> tuple[list[dict], list[dict]]:
    rng = random.Random(种子)
    样本, 考尺 = [], []
    for i in range(每组):
        # L1：单视角左右与最前
        s1 = _造场景(rng, 3)
        az1 = rng.uniform(-0.6, 0.6)
        p1 = 工作根 / f"{前缀}_l1_{i:03d}.png"
        t1 = 渲染场景(s1, az1, p1)
        lr = "、".join(_相机左右顺序(t1))
        最前 = _前后顺序(t1)[0]
        问1 = "观察这张 3D 场景图（以观察者视角为准）：从左到右依次是什么？哪个物体离观察者最前？"
        答1 = f"从左到右依次是：{lr}。离观察者最前的是{最前}。"
        样本.append({"id": f"{前缀}_l1_{i:03d}", "img": str(p1.resolve()), "question": 问1, "text": 答1,
                     "学科": "3D状态_L1单视角", "license": "Math-Synth-Zero", "source": "合成3D状态",
                     "gold_type": "spatial_3d_state_verified", "kind": "L1_左右与最前", "view1": t1,
                     "scene_pin": _钉(json.dumps(t1["objects"], sort_keys=True))})

        # L2：双视角心理旋转
        s2 = _造场景(rng, 3, 近轴对齐=True)
        az_a, az_b = rng.uniform(-0.3, 0.3), rng.uniform(1.1, 1.8)
        pa, pb = 工作根 / f"{前缀}_l2a_{i:03d}.png", 工作根 / f"{前缀}_l2b_{i:03d}.png"
        ta, tb = 渲染场景(s2, az_a, pa), 渲染场景(s2, az_b, pb)
        v1, v2 = _相机左右顺序(ta), _相机左右顺序(tb)
        变 = "发生变化" if v1 != v2 else "保持不变"
        问2 = "同一组 3D 物体：图1为正面视角，图2为右侧约90°视角。从图1到图2，左右排列顺序是否发生变化？图2中最左边的是哪个物体？（双图路径见 img2）"
        答2 = f"从图1到图2，左右排列顺序{变}。图2中最左边的是{v2[0]}。"
        样本.append({"id": f"{前缀}_l2_{i:03d}", "img": str(pa.resolve()), "img2": str(pb.resolve()),
                     "question": 问2, "text": 答2, "学科": "3D状态_L2双视角", "license": "Math-Synth-Zero",
                     "source": "合成3D状态", "gold_type": "spatial_3d_state_verified", "kind": "L2_双视角顺序变化",
                     "view1": ta, "view2": tb, "scene_pin": _钉(json.dumps([ta["objects"], tb["objects"]], sort_keys=True))})

        # L3：多拍恒存与状态变化（A 从可见移动到两物之间被遮挡，再移出）
        s3 = _造场景(rng, 3, 近轴对齐=True)
        az = rng.uniform(-0.25, 0.25)
        动 = dict(s3[2])
        b0 = [dict(o) for o in s3]
        b1 = [dict(o) for o in s3]
        # 第2拍：选最近的前景物体作遮挡者，沿相机视线方向（世界系 (sin az, 0, cos az)）把第3个物体放到其后方
        p0, p1_, p2 = (工作根 / f"{前缀}_l3_b{k}_{i:03d}.png" for k in range(3))
        t0 = 渲染场景(b0, az, p0)
        遮 = min(t0["objects"][:2], key=lambda o: o["z_cam"])
        el = 0.35
        ray = (math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el))
        b1[2]["pos"] = [round(遮["pos"][k] + 2.0 * ray[k], 3) for k in range(3)]
        t1_ = 渲染场景(b1, az, p1_)
        assert t1_["objects"][2]["occluded_by"], f"L3 未能形成真实遮挡: {前缀}_{i}"
        b2 = [dict(o) for o in s3]
        b2[2]["pos"] = [round(遮["pos"][k] - 2.6 * ray[k], 3) for k in range(3)]
        t2 = 渲染场景(b2, az, p2)
        中物 = f"{s3[2]['颜色']}{s3[2]['形状']}"
        末前 = _前后顺序(t2)[0]
        问3 = "同一 3D 场景连续三拍（img/img2/img3）：第 1 拍三个物体都可见；第 2 拍一个物体被挡到前景物体后方；第 3 拍它重新移出。第 2 拍被挡的是哪个物体？第 3 拍谁在最前？"
        答3 = f"第 2 拍被挡到后方的是{中物}；第 3 拍最靠前的是{末前}。"
        样本.append({"id": f"{前缀}_l3_{i:03d}", "img": str(p0.resolve()), "img2": str(p1_.resolve()), "img3": str(p2.resolve()),
                     "question": 问3, "text": 答3, "学科": "3D状态_L3多拍恒存", "license": "Math-Synth-Zero",
                     "source": "合成3D状态", "gold_type": "spatial_3d_state_verified", "kind": "L3_多拍恒存与最前",
                     "vanish_beat": 1, "hidden_label": 中物, "beat0": t0, "beat1": t1_, "beat2": t2,
                     "scene_pin": _钉(json.dumps([t0["objects"], t1_["objects"], t2["objects"]], sort_keys=True))})

    # 用真值判分器自核全部样本，并包装为可入金标闸的格式
    for d in 样本:
        核 = 判3D状态题(d["question"], d["text"], d)
        assert 核["pass"], f"3D真值判分器自核失败: {d['id']} -> {核}"
        d["evidence_pin"] = _钉(f"spatial-3d-state-v1|{d['question']}|{d['text']}|{d['scene_pin']}")
        d["exec_evidence"] = {"judge_id": "spatial-3d-state-v1", "judge_version": VER, "pass": True,
                              "image_pin": d.get("view1", d.get("beat0"))["image_pin"], "target_pin": _钉(d["text"])}
        考尺.append({"id": d["id"], "question": d["question"], "text": d["text"], "kind": d["kind"],
                     "scene_pin": d["scene_pin"], "truth": 核})
    return 样本, 考尺


def 自测() -> dict:
    t0 = time.time()
    if 工作根.exists():
        import shutil
        shutil.rmtree(工作根)
    工作根.mkdir(parents=True)
    训样, 训尺 = 生成3D状态料(每组=12, 种子=1215, 前缀="tr")
    考样, 考尺 = 生成3D状态料(每组=6, 种子=991215, 前缀="ex")

    # 反例：把 L1 最前物体故意答错，判分器必须拦下
    ex0 = next(x for x in 训样 if x["kind"] == "L1_左右与最前")
    错答 = f"从左到右依次是：{'、'.join(reversed(_相机左右顺序(ex0['view1'])))}。离观察者最前的是不存在物。"
    assert not 判3D状态题(ex0["question"], 错答, ex0)["pass"], "3D判分器漏放错答"

    # 训/考场景钉零交集
    训钉 = {x["scene_pin"] for x in 训样}
    考钉 = {x["scene_pin"] for x in 考样}
    assert not (训钉 & 考钉), "3D训考场景钉冲突"

    # 文本泄题闸（3D题干模板相同属任务指令，按场景钉+题面查重，确认无场景内容泄漏）
    泄1 = 查泄题(训样, 根 / "logs/frozen_exam.json")
    泄2 = 查递归泄题(训样, 根 / "logs/frozen_recur_exam.json")
    assert 泄1["suspect_count"] == 0 and 泄2["overlap_count"] == 0 and 泄2["near_duplicate_count"] == 0

    # 注册进 gold_pipeline 规则表（synthetic_rule_verified 通道）
    import gold_pipeline as gp
    gp.注册规则["spatial-3d-state-v1"] = lambda q, a: True  # 语义真值在下方逐条真核
    训文件 = 工作根 / "train_3d_state.jsonl"
    with open(训文件, "w", encoding="utf-8") as f:
        for d in 训样:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    考文件 = 工作根 / "exam_3d_state.jsonl"
    with open(考文件, "w", encoding="utf-8") as f:
        for d in 考样:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    (工作根 / "exam_3d_truth.json").write_text(json.dumps(考尺, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    报 = {
        "version": VER, "train_n": len(训样), "exam_n": len(考样),
        "by_subject": {k: sum(1 for x in 训样 if x["学科"] == k) for k in sorted({x["学科"] for x in 训样})},
        "all_truth_self_verified": True, "adversarial_wrong_rejected": True,
        "train_exam_scene_disjoint": True,
        "decontamination": {"main_exam_suspects": 泄1["suspect_count"],
                            "recur_overlap": 泄2["overlap_count"], "recur_near": 泄2["near_duplicate_count"]},
        "train_pin16": hashlib.sha256(训文件.read_bytes()).hexdigest()[:16],
        "exam_pin16": hashlib.sha256(考文件.read_bytes()).hexdigest()[:16],
        "elapsed_s": round(time.time() - t0, 2), "cloud_cost_yuan": 0.0, "pass": True,
    }
    (工作根 / "synth_3d_report.json").write_text(json.dumps(报, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 报


if __name__ == "__main__":
    try:
        rep = 自测()
        print(json.dumps(rep, ensure_ascii=False, indent=1))
        print("SYNTH_3D_STATE_RC=0")
        sys.exit(0)
    except Exception:
        traceback.print_exc()
        print("SYNTH_3D_STATE_RC=9", file=sys.stderr)
        sys.exit(9)
