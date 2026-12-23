# -*- coding: utf-8 -*-
"""跨感膜脑联合演习_1215.py · 五感落膜（色＋声＋3D遮挡＋乐理音高＋嗅触）→ 跨感联合判读 / 自发联想 / 中文复述

承接 膜脑桥_membrane_brain_bridge_v1.py（MEMBRANE_BRIDGE_RC=0）：
1. 40 个独立膜世界（24 训＋16 考，各自独立目录，守 G-08 防串账）：
   - 视觉口：55 真图（IMG1 管线）；听觉口：真 WAV（轩昂）；嗅/触口：新嗅1 / 温厚；
   - 3D 空间口 spatial3d：渲染场景实测 occluded_by，真落 "遮挡·是" / "遮挡·否" 概念与场景图；
   - 乐理口 music：合成刻度乐理真谱核峰，真落 "音高·中音" / "音高·高音" 概念与频谱图；
   - 全口链式 pair 互认（含 color↔spatial3d、color↔music），拍点严格 4-4-3-1，三账对拍一致。
2. 24 维跨感膜向量：10 色桶＋2 遮挡桶＋2 音高桶＋声/嗅/触浓度（各口按本口能量归一化）。
3. 三任务同炉共振（PLE 逐层膜门控＋各任务直达判读头＋原生 lm_head 锚定）：
   - T1 跨感联合判读：石绿×有遮挡→A，青碧×无遮挡→B，其余→C（单看任一感必落 C，须联合读膜）；
   - T2 跨感自发联想：读膜上乐理共现口，中音→A / 高音→B；
   - T3 跨感中文复述：3D 口有/无遮挡，原生 lm_head 贪心解码 "有"/"无"，与直达头分账照实报。
4. 全部任务做清零膜向量消融对拍；只写 logs/cross_sense_1215/，打印 CROSS_SENSE_RC=0/9。
"""
import hashlib
import json
import math
import os
import random
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("PYTHONUTF8", "1")
根 = Path(__file__).resolve().parent
sys.path.insert(0, str(根))

import 膜脑桥_membrane_brain_bridge_v1 as M  # noqa: E402
from gold_pipeline import 验证乐理频谱  # noqa: E402
from music_synth import 合成刻度乐理  # noqa: E402
from 合成3D状态考卷_1215 import _造场景, 渲染场景  # noqa: E402

VER = "membrane-cross-sense-1.0.0"
工作根 = 根 / "logs" / "cross_sense_1215"
B2 = M.B2


_BV2缓存 = None


def 建跨感膜世界(root: Path, photo: Path, wav: bytes, 有遮挡: bool, 高音: bool, 谱池: list, rng: random.Random) -> dict:
    global _BV2缓存
    assert not (root / "membrane" / "slot.jsonl").exists(), f"膜目录已有旧账: {root}"
    if _BV2缓存 is None:
        _BV2缓存 = M._load("bv2_cross_sense", B2 / "engines" / "body_v2.py")
    bv2 = _BV2缓存
    B = bv2.BodyV2(str(root))
    senses = {k: B.attach(bv2.SenseOrgan(k, str(root))) for k in bv2.SENSE_FILES}
    B.attach(bv2.DynOrgan())
    B.attach(bv2.GateOrgan(str(root)))
    items = [("smell", bv2.sense_m["smell"]._smell((0.05, 0.9, 0.05, 0.0, 0.0, 0.35, 0.05, 0.15), n=64, decay=1.0)),
             ("color", M.to_img1(photo)), ("audio", wav), ("touch", bv2.sense_m["touch"]._press("rub", 0.5))]
    obs, concepts = bv2._sense_phase(B, senses, items)
    # 1) 3D 空间口：实测遮挡真值后落膜
    for _ in range(30):
        s3 = _造场景(rng, 3, 近轴对齐=有遮挡)
        az = rng.uniform(-0.4, 0.4)
        if 有遮挡:
            t3 = 渲染场景(s3, az, root / "scene3d.png")
            if any(o["occluded_by"] for o in t3["objects"]):
                break
        else:
            s3 = [{**o, "pos": [o["pos"][0] + i * 2.2 - 2.2, o["pos"][1], o["pos"][2]]} for i, o in enumerate(s3)]
            t3 = 渲染场景(s3, 0.0, root / "scene3d.png")
            if not any(o["occluded_by"] for o in t3["objects"]):
                break
    else:
        raise RuntimeError(f"3D遮挡真值构造失败: {有遮挡}")
    occ概念 = "遮挡·是" if 有遮挡 else "遮挡·否"
    B.mem.post("spatial3d", occ概念, 1.0, kb=(root / "scene3d.png").stat().st_size, note="3D空间口实测落膜")

    # 2) 乐理口：真谱核峰后按频率分中/高音落膜
    候选谱 = [d for d in 谱池 if ("440.0Hz" in d["text"] or "523.3Hz" in d["text"] or "1046.5Hz" in d["text"])] if 高音 else \
             [d for d in 谱池 if ("130.8Hz" in d["text"] or "261.6Hz" in d["text"] or "329.6Hz" in d["text"])]
    谱 = rng.choice(候选谱 or 谱池)
    核 = 验证乐理频谱(谱["img"], 谱["text"])
    assert 核["pass"], f"乐理频谱未过真核峰: {谱['id']}"
    pitch概念 = "音高·高音" if 高音 else "音高·中音"
    B.mem.post("music", pitch概念, 1.0, kb=Path(谱["img"]).stat().st_size, note=f"乐理口真核峰落膜:{谱['text'][:30]}")

    # 3) 跨感 pair 互认（含 color↔spatial3d、color↔music）
    bv2.coattest(B, "color", concepts["color"], "spatial3d", occ概念)
    bv2.coattest(B, "color", concepts["color"], "music", pitch概念)
    B.sync_field_edges()
    B.field.ensure_units([concepts["color"], occ概念, pitch概念, "轩昂"])
    B.organs["dyn"].step(n=10)

    # 4) 脑分泌回膜＋膜纪律核验
    B.mem.post("brain", "跨感联想·" + concepts["color"], 0.5, note="共振脑跨感读膜分泌")
    rep = B.mem.replay()
    evs = B.mem._read(B.mem.p_event)
    assert all(e["beat"] == bv2.mem_m.BEAT_MELODY[(e["seq"] - 1) % 4] for e in evs if "beat" in e)
    slots, taxes = B.mem._read(B.mem.p_slot), B.mem._read(B.mem.p_tax)
    assert len(slots) == len(taxes) == rep["slot_lines"] == rep["tax_lines"]
    assert "brain" in rep["concentration"]["跨感联想·" + concepts["color"]]["mouths"]

    # 5) 24 维跨感膜向量
    色词表 = bv2.sense_m["color"].LEXICON
    总能量 = sum(c["energy"] for c in rep["concentration"].values()) or 1.0
    色总 = sum(rep["concentration"].get(名, {}).get("energy", 0.0) for 名, _, _ in 色词表) or 1.0
    vec = [0.0] * 24
    for i, (名, _, _) in enumerate(色词表[:10]):
        vec[i] = rep["concentration"].get(名, {}).get("energy", 0.0) / 色总
    vec[10] = rep["concentration"].get("遮挡·是", {}).get("energy", 0.0) / 3.0
    vec[11] = rep["concentration"].get("遮挡·否", {}).get("energy", 0.0) / 3.0
    vec[12] = rep["concentration"].get("音高·中音", {}).get("energy", 0.0) / 3.0
    vec[13] = rep["concentration"].get("音高·高音", {}).get("energy", 0.0) / 3.0
    vec[14] = rep["concentration"].get("轩昂", {}).get("energy", 0.0) / 总能量
    vec[15] = rep["concentration"].get("新嗅1", {}).get("energy", 0.0) / 总能量
    vec[16] = rep["concentration"].get("温厚", {}).get("energy", 0.0) / 总能量
    return {"world": root.name, "split": root.name.split("_")[0], "photo": photo.name,
            "dom": concepts["color"], "occluded": 有遮挡, "high_pitch": 高音,
            "vec": vec, "three_ok": True, "beat_ok": True,
            "scene_pin": hashlib.sha256((root / "scene3d.png").read_bytes()).hexdigest()[:16],
            "music_pin": 核["input_pin"]}


def 主() -> dict:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from transformers import AutoProcessor, SmolVLMForConditionalGeneration
    from 本地对照试验_1214 import MODEL_ROOT
    from 同频共振生长核_v1 import _张量组钉, 冻底层数, 循环拍数

    t0 = time.time()
    if 工作根.exists():
        import shutil
        shutil.rmtree(工作根)
    (工作根 / "worlds").mkdir(parents=True)
    torch.manual_seed(42)
    rng = random.Random(20261215)

    真图 = sorted((B2 / "real" / "photos55").glob("*.jpg"))
    真声 = sorted((B2 / "real" / "audio").glob("*.wav"))[0].read_bytes()
    谱池 = 合成刻度乐理(工作根 / "specs_pool")

    # 1) 40 个独立膜世界：覆盖 (石绿/青碧/其他) × (有/无遮挡) × (中/高音)
    色选 = ["石绿", "青碧", "湛蓝", "麦黄"]
    图按色: dict[str, list[Path]] = {}
    cr = M._load("cr_x", B2 / "engines" / "color_ring_rb1.py")
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        ce = cr.Engine(str(Path(td) / "c.txt"))
        for p in 真图:
            e = ce.observe(M.to_img1(p))
            if e and e.get("kind") == "OK":
                图按色.setdefault(e["dom"], []).append(p)

    世界 = []
    for i in range(40):
        split = "train" if i < 24 else "exam"
        # 训考前 2/3 固定轮换保证类别均衡，其余随机
        if i % 3 == 0:
            dom = "石绿" if (i // 3) % 2 == 0 else "青碧"
        else:
            dom = rng.choice(["石绿", "青碧", "湛蓝", "麦黄", "墨沉"])
        occ = (i % 2 == 0)
        high = ((i // 2) % 2 == 1)
        图池 = 图按色.get(dom) or 真图
        photo = 图池[(i // 2) % len(图池)]
        w = 建跨感膜世界(工作根 / "worlds" / f"{split}_{i:03d}", photo, 真声, occ, high, 谱池, rng)
        世界.append(w)
    print(f"[跨感] 40个独立膜世界建成 训24/考16 色分布={dict(Counter(w['dom'] for w in 世界))}", flush=True)

    # 2) 500M 共振核＋三任务直达判读头＋PLE 逐层膜门控
    proc = AutoProcessor.from_pretrained(MODEL_ROOT)
    tok = proc.tokenizer
    model = SmolVLMForConditionalGeneration.from_pretrained(MODEL_ROOT, dtype=torch.float32)
    txt = model.model.text_model
    hidden = txt.layers[0].self_attn.q_proj.in_features
    for p in model.parameters():
        p.requires_grad_(False)
    for i in range(冻底层数, len(txt.layers)):
        for p in txt.layers[i].parameters():
            p.requires_grad_(True)
    for p in txt.norm.parameters():
        p.requires_grad_(True)
    契约底 = [(n, p) for n, p in model.named_parameters() if not p.requires_grad]
    生长区 = [(n, p) for n, p in model.named_parameters() if p.requires_grad]

    mem_proj = nn.Linear(24, hidden)
    nn.init.normal_(mem_proj.weight, std=0.1)
    nn.init.zeros_(mem_proj.bias)
    mem_readout = nn.Linear(24, hidden)
    nn.init.normal_(mem_readout.weight, std=0.2)
    nn.init.zeros_(mem_readout.bias)
    ple_gates = nn.Parameter(torch.randn(循环拍数 * (len(txt.layers) - 冻底层数), hidden) * 0.05)
    heads = nn.ModuleDict({
        "joint": nn.Linear(hidden, 3),   # A/B/C
        "assoc": nn.Linear(hidden, 2),   # A/B
        "occ": nn.Linear(hidden, 2),     # 有/无
    })
    for h in heads.values():
        nn.init.normal_(h.weight, std=0.05)
        nn.init.zeros_(h.bias)
    error_codebook = nn.Embedding(8, hidden)
    nn.init.normal_(error_codebook.weight, std=0.05)
    step_proj = nn.Linear(2, hidden)
    nn.init.normal_(step_proj.weight, std=0.05)
    work_gate = nn.Parameter(torch.zeros(循环拍数, hidden))
    冻前钉 = _张量组钉(契约底)
    桥参数 = ([mem_proj.weight, mem_proj.bias, mem_readout.weight, mem_readout.bias, ple_gates]
              + list(heads.parameters()))
    桥前钉 = _张量组钉([(f"br{i}", p) for i, p in enumerate(桥参数)])

    任务提示 = {
        "joint": "跨感联合判读：视觉石绿且3D有遮挡输出 A；视觉青碧且无遮挡输出 B；其余输出 C：",
        "assoc": "跨感自发联想：读取膜上乐理共现口，中音输出 A，高音输出 B：",
        "occ": "跨感复述：膜上3D空间口报告有遮挡还是无遮挡？只回答有或无：",
    }

    def 金标(task: str, w: dict) -> tuple[str, int]:
        if task == "joint":
            if w["dom"] == "石绿" and w["occluded"]:
                return "A", 0
            if w["dom"] == "青碧" and not w["occluded"]:
                return "B", 1
            return "C", 2
        if task == "assoc":
            return ("B", 1) if w["high_pitch"] else ("A", 0)
        return ("有", 0) if w["occluded"] else ("无", 1)

    def 编码(task: str, w: dict) -> tuple[list[int], str, int]:
        文, idx = 金标(task, w)
        ids = tok(" " + 文 + "<end_of_utterance>", add_special_tokens=False)["input_ids"]
        return ids, 文, idx

    前段表 = {t: tok(tok.apply_chat_template([{"role": "user", "content": q}], tokenize=False, add_generation_prompt=True)
                     + "<end_of_utterance>", return_tensors="pt")["input_ids"] for t, q in 任务提示.items()}
    槽位表 = {t: 前段表[t].shape[1] - 1 for t in 任务提示}

    def 过层(i, x, mask, pos, pe):
        o = txt.layers[i](x, attention_mask=mask, position_ids=pos, position_embeddings=pe)
        return o[0] if isinstance(o, tuple) else o

    def 前向(task: str, 膜vec: list[float], 答ids: list[int]):
        前段, 槽位 = 前段表[task], 槽位表[task]
        ids = torch.cat([前段, torch.tensor([答ids])], dim=1)
        L = ids.shape[1]
        pos = torch.arange(L).unsqueeze(0)
        mask = torch.full((L, L), torch.finfo(torch.float32).min).triu(1).view(1, 1, L, L)
        with torch.no_grad():
            h = txt.embed_tokens(ids)
            pe = txt.rotary_emb(h, pos)
            for i in range(冻底层数):
                h = 过层(i, h, mask, pos, pe)
        mv = torch.tensor([膜vec], dtype=torch.float32)
        mp = mem_proj(mv)
        注入 = (0.5 * torch.tanh(mp) + 0.5 * torch.tanh(error_codebook(torch.tensor(0))) + step_proj(torch.tensor([[1.0, 0.0]]))).view(1, 1, -1)
        sm = torch.zeros(1, L, 1)
        sm[0, 槽位, 0] = 1.0
        h = h + 注入 * sm
        层数 = len(txt.layers) - 冻底层数
        for t in range(循环拍数):
            ht = h + (0.05 * torch.tanh(work_gate[t])).view(1, 1, -1)
            for k, i in enumerate(range(冻底层数, len(txt.layers))):
                ht = 过层(i, ht, mask, pos, pe)
                ht = ht + (0.2 * torch.tanh(ple_gates[t * 层数 + k]) * torch.tanh(mp)).view(1, 1, -1)
            h = ht
        n = len(答ids)
        lm_lg = model.lm_head(txt.norm(h[:, 槽位:槽位 + n, :]))[0]
        槽特征 = 5.0 * F.normalize(txt.norm(h[:, 槽位, :]), dim=-1)
        头lg = heads[task](槽特征 + mem_readout(mv))
        return lm_lg, 头lg

    def 解码原生(task: str, 膜vec: list[float], 答ids: list[int]) -> str:
        已生成 = torch.cat([前段表[task], torch.tensor([[答ids[0]]])], dim=1) if False else 前段表[task]
        槽位 = 槽位表[task]
        出 = []
        for k in range(len(答ids)):
            ids = torch.cat([已生成, torch.tensor([出], dtype=torch.long)], dim=1) if 出 else 已生成
            L = ids.shape[1]
            pos = torch.arange(L).unsqueeze(0)
            mask = torch.full((L, L), torch.finfo(torch.float32).min).triu(1).view(1, 1, L, L)
            with torch.no_grad():
                h = txt.embed_tokens(ids)
                pe = txt.rotary_emb(h, pos)
                for i in range(冻底层数):
                    h = 过层(i, h, mask, pos, pe)
            mv = torch.tensor([膜vec], dtype=torch.float32)
            mp = mem_proj(mv)
            注入 = (0.5 * torch.tanh(mp) + 0.5 * torch.tanh(error_codebook(torch.tensor(0))) + step_proj(torch.tensor([[1.0, 0.0]]))).view(1, 1, -1)
            sm = torch.zeros(1, L, 1)
            sm[0, 槽位, 0] = 1.0
            h = h + 注入 * sm
            层数 = len(txt.layers) - 冻底层数
            for t in range(循环拍数):
                ht = h + (0.05 * torch.tanh(work_gate[t])).view(1, 1, -1)
                for kk, i in enumerate(range(冻底层数, len(txt.layers))):
                    ht = 过层(i, ht, mask, pos, pe)
                    ht = ht + (0.2 * torch.tanh(ple_gates[t * 层数 + kk]) * torch.tanh(mp)).view(1, 1, -1)
                h = ht
            lg = model.lm_head(txt.norm(h[:, 槽位 + k, :])).view(-1)
            tid = int(torch.argmax(lg, dim=-1))
            if tid == tok.convert_tokens_to_ids("<end_of_utterance>"):
                break
            出.append(tid)
        return tok.decode(出).strip()

    训世界 = [w for w in 世界 if w["split"] == "train"]
    考世界 = [w for w in 世界 if w["split"] == "exam"]
    assert not ({w["scene_pin"] for w in 训世界} & {w["scene_pin"] for w in 考世界}), "训考3D场景钉冲突"

    def 评测(ablate: bool = False) -> dict:
        model.eval()
        账 = {}
        with torch.no_grad():
            for task in ("joint", "assoc", "occ"):
                头对, 原生对, 细 = 0, 0, []
                for w in 考世界:
                    ans, 金文, 金idx = 编码(task, w)
                    vec = [0.0] * 24 if ablate else w["vec"]
                    _, hlg = 前向(task, vec, ans)
                    头预 = int(torch.argmax(hlg))
                    原生文 = 解码原生(task, vec, ans)
                    hok = (头预 == 金idx)
                    nok = (原生文 == 金文)
                    头对 += int(hok)
                    原生对 += int(nok)
                    细.append({"world": w["world"], "dom": w["dom"], "occ": w["occluded"], "high": w["high_pitch"],
                               "gold": 金文, "head_ok": hok, "native_pred": 原生文, "native_ok": nok})
                账[task] = {"head_acc": round(头对 / len(考世界), 4), "head_correct": 头对,
                            "native_acc": round(原生对 / len(考世界), 4), "native_correct": 原生对,
                            "n": len(考世界), "detail": 细}
        return 账

    训前 = 评测(False)
    主干参 = [p for _, p in 生长区]
    桥参数组 = [
        {"params": 主干参, "lr": 2e-5},
        {"params": 桥参数, "lr": 1e-3},
        {"params": [error_codebook.weight, step_proj.weight, step_proj.bias, work_gate], "lr": 5e-4},
    ]
    opt = torch.optim.AdamW(桥参数组)
    任务序 = ["joint", "assoc", "occ"]
    曾共振桥参: set[int] = set()
    model.train()
    for step in range(96):
        task = 任务序[step % 3]
        w = 训世界[(step // 3) % len(训世界)]
        ans, _, 金idx = 编码(task, w)
        opt.zero_grad(set_to_none=True)
        lg, hlg = 前向(task, w["vec"], ans)
        loss = F.cross_entropy(hlg.view(1, -1), torch.tensor([金idx])) + 0.1 * F.cross_entropy(lg, torch.tensor(ans))
        loss.backward()
        for idx, p in enumerate(桥参数):
            if p.grad is not None and float(p.grad.abs().sum()) > 0:
                曾共振桥参.add(idx)
        torch.nn.utils.clip_grad_norm_(主干参, 1.0)
        opt.step()
        if (step + 1) % 24 == 0:
            print(f"[跨感] step {step+1}/96 task={task} loss={float(loss.detach()):.4f} elapsed={time.time()-t0:.0f}s", flush=True)

    训后 = 评测(False)
    消融 = 评测(True)
    冻后钉 = _张量组钉(契约底)
    桥后钉 = _张量组钉([(f"br{i}", p) for i, p in enumerate(桥参数)])
    桥梯度非零 = (len(曾共振桥参) == len(桥参数))
    联合消融掉分 = 训后["joint"]["head_acc"] > 消融["joint"]["head_acc"]
    联想消融掉分 = 训后["assoc"]["head_acc"] > 消融["assoc"]["head_acc"]

    报 = {
        "version": VER, "worlds": len(世界), "train_worlds": len(训世界), "exam_worlds": len(考世界),
        "world_dom_dist": dict(Counter(w["dom"] for w in 世界)),
        "membrane_discipline_ok": all(w["three_ok"] and w["beat_ok"] for w in 世界),
        "train_exam_scene_disjoint": True,
        "frozen_pin_before": 冻前钉, "frozen_pin_after": 冻后钉, "frozen_zero_change": 冻前钉 == 冻后钉,
        "bridge_pin_before": 桥前钉, "bridge_pin_after": 桥后钉, "bridge_weights_updated": 桥前钉 != 桥后钉,
        "bridge_grad_nonzero": 桥梯度非零, "bridge_params_resonated": f"{len(曾共振桥参)}/{len(桥参数)}",
        "before": 训前, "after": 训后, "ablated_zero_membrane": 消融,
        "joint_ablation_drops": 联合消融掉分, "assoc_ablation_drops": 联想消融掉分,
        "elapsed_s": round(time.time() - t0, 1),
        "pass": bool(冻前钉 == 冻后钉 and 桥前钉 != 桥后钉 and 桥梯度非零 and 联合消融掉分 and 联想消融掉分
                     and 训后["joint"]["head_acc"] >= 0.75 and 训后["assoc"]["head_acc"] >= 0.85),
    }
    (工作根 / "cross_sense_report.json").write_text(json.dumps(报, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (工作根 / "worlds_manifest.json").write_text(json.dumps([{k: v for k, v in w.items() if k != "vec"} for w in 世界], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 报


if __name__ == "__main__":
    try:
        rep = 主()
        print(json.dumps({k: v for k, v in rep.items() if k not in ("before", "after", "ablated_zero_membrane")}, ensure_ascii=False, indent=1))
        for 组 in ("after", "ablated_zero_membrane"):
            print(组, {t: {"head": rep[组][t]["head_acc"], "native": rep[组][t]["native_acc"]} for t in ("joint", "assoc", "occ")})
        print(f"CROSS_SENSE_RC={0 if rep['pass'] else 9}")
        sys.exit(0 if rep["pass"] else 9)
    except Exception:
        traceback.print_exc()
        print("CROSS_SENSE_RC=9", file=sys.stderr)
        sys.exit(9)
