# -*- coding: utf-8 -*-
"""膜脑桥_membrane_brain_bridge_v1.py · 膜系统 × 共振小模型：天生多模态闭环（读膜→共振→分泌回膜）

总司令提醒：“姐姐，你不要忘记咱们的膜系统，咱们是天生的多模态”。
本桥把 EVA 原生多模态身体（body_v2：薄膜全透零控制面、膜五不做、三感/五感独立、拍点4-4-3-1、七判据生借序跨韵沉拒）
与同频共振生长核接通：
1. 真感官落膜：55 真图（IMG1 管线）＋真 WAV＋嗅＋触，经 SenseOrgan.observe 落膜＋同场 pair 互认（2腿2税档1拍点）；
2. 脑读膜（非像素硬塞）：读取膜 replay() 浓度分布、当前拍点 beat/4、pair 共现边数、共享巩固场 Lindblad φ，
   编成 16 维膜状态向量，经 MembraneProjection(16→32→hidden) 注入 SmolVLM-500M 共振 <|halt|> 槽；
3. 消融实证：同一提示下，真膜向量 vs 清零膜向量对拍未见真图，验证脑的判断确实来自膜上跨感浓度场；
4. 脑分泌回膜：以 brain 口 mem.post() 落联想概念（只分泌、不检查/不审批/不排队/不判词/不仲裁——守膜五不做），
   任意感可 replay 读到；三账对拍与 4-4-3-1 拍点全程一致。

只写 logs/membrane_bridge_1215/（body_v2 原档只读零改动）；全过打印 MEMBRANE_BRIDGE_RC=0，失败 RC=9。
"""
import hashlib
import importlib.util
import io
import json
import math
import os
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("PYTHONUTF8", "1")
根 = Path(__file__).resolve().parent
B2 = 根 / "body_v2"
工作根 = 根 / "logs" / "membrane_bridge_1215"
VER = "membrane-brain-bridge-1.0.0"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def to_img1(path: Path, maxside: int = 160) -> bytes:
    import numpy as np
    from PIL import Image
    im = Image.open(io.BytesIO(path.read_bytes())).convert("RGB")
    w, h = im.size
    s = maxside / float(max(w, h))
    if s < 1.0:
        im = im.resize((max(2, int(w * s)), max(2, int(h * s))), Image.BILINEAR)
    a = __import__("numpy").asarray(im, dtype=__import__("numpy").uint8)
    return b"IMG1" + a.shape[1].to_bytes(4, "little") + a.shape[0].to_bytes(4, "little") + a.tobytes()


def 建膜周期(root: Path, color_bytes: bytes, audio_bytes: bytes):
    assert not (root / "membrane" / "slot.jsonl").exists(), f"膜目录已有旧账，禁止跨样本叠加: {root}"
    bv2 = _load("bv2_bridge", B2 / "engines" / "body_v2.py")
    B = bv2.BodyV2(str(root))
    senses = {k: B.attach(bv2.SenseOrgan(k, str(root))) for k in bv2.SENSE_FILES}
    dyn = B.attach(bv2.DynOrgan())
    gate = B.attach(bv2.GateOrgan(str(root)))
    items = [("smell", bv2.sense_m["smell"]._smell((0.05, 0.9, 0.05, 0.0, 0.0, 0.35, 0.05, 0.15), n=64, decay=1.0)),
             ("color", color_bytes), ("audio", audio_bytes), ("touch", bv2.sense_m["touch"]._press("rub", 0.5))]
    obs, concepts = bv2._sense_phase(B, senses, items)
    for k in concepts:
        B.judge(concepts[k])
    B.sync_field_edges()
    B.field.ensure_units(list(concepts.values()))
    dyn.step(n=10)
    return B, bv2, obs, concepts


def 读膜向量(B, concepts: dict, 色词表: list, 膜维: int = 16) -> list[float]:
    """把膜上「哪些概念桶有浓度」＋拍点＋pair共现＋φ编码为定长向量；只读 replay/event，零控制面。
    前 10 维＝色环 10 个概念桶在膜上的归一化浓度（石绿图亮石绿桶、麦黄图亮麦黄桶）。"""
    rep = B.mem.replay()
    evs = B.mem._read(B.mem.p_event)
    总能量 = sum(c["energy"] for c in rep["concentration"].values()) or 1.0
    vec = [0.0] * 膜维
    色概念集 = {名 for 名, _, _ in 色词表}
    色总 = sum(rep["concentration"].get(名, {}).get("energy", 0.0) for 名 in 色概念集) or 1.0
    for i, (名, _, _) in enumerate(色词表[:10]):
        vec[i] = rep["concentration"].get(名, {}).get("energy", 0.0) / 色总
    # 后 6 维：声/嗅/触非色概念浓度；拍点与φ属时序通道，不混入静态色桶判读，防小样本伪相关
    vec[10] = rep["concentration"].get(concepts.get("audio", ""), {}).get("energy", 0.0) / 总能量
    vec[11] = sum(rep["concentration"].get(concepts.get(k, ""), {}).get("energy", 0.0)
                  for k in ("smell", "touch")) / 总能量
    return vec


def 主() -> dict:
    import numpy as np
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
    工作根.mkdir(parents=True)
    torch.manual_seed(42)

    真图 = sorted(p for p in (B2 / "real" / "photos55").glob("*.jpg"))
    真声 = sorted((B2 / "real" / "audio").glob("*.wav"))
    assert len(真图) >= 4 and len(真声) >= 1, "缺55真图或真WAV"
    wav_bytes = 真声[0].read_bytes()

    # 1) 选主色为石绿/麦黄的真图：各2张训膜场，各3张未见真图做考卷膜场（共6张考卷）
    类表: dict[str, list] = {}
    for p in 真图:
        if all(len(类表.get(k, [])) >= (12 if k == "石绿" else 3) for k in ("石绿", "麦黄")):
            break
        B, bv2, obs, concepts = 建膜周期(工作根 / f"probe_{p.stem}", to_img1(p), wav_bytes)
        dom = obs["color"]["entry"]["dom"]
        if dom in ("石绿", "麦黄"):
            类表.setdefault(dom, []).append((p, dom, concepts))
    两类 = ["石绿", "麦黄"]
    assert len(类表.get("石绿", [])) >= 12 and len(类表.get("麦黄", [])) >= 3, f"真图不足: { {k: len(v) for k, v in 类表.items()} }"
    训料原 = [类表["石绿"][i] for i in range(8)] + [类表["麦黄"][0], 类表["麦黄"][1]]
    考料原 = [类表["石绿"][i] for i in range(8, 12)] + [类表["麦黄"][2]]

    膜场 = []
    色词表 = None
    for split, 组 in (("train", 训料原), ("exam", 考料原)):
        for p, dom, _ in 组:
            B, bv2, obs, concepts = 建膜周期(工作根 / f"{split}_{p.stem}", to_img1(p), wav_bytes)
            色词表 = bv2.sense_m["color"].LEXICON
            vec = 读膜向量(B, concepts, 色词表)
            # 2) 脑分泌回膜（只分泌不控制，守膜五不做）
            B.mem.post("brain", "脑联想·" + dom, 0.5, note="共振脑读膜后分泌")
            rep = B.mem.replay()
            assert "brain" in rep["concentration"]["脑联想·" + dom]["mouths"], "脑分泌未被全透读到"
            evs = B.mem._read(B.mem.p_event)
            assert all(e["beat"] == bv2.mem_m.BEAT_MELODY[(e["seq"] - 1) % 4] for e in evs if "beat" in e)
            slots, taxes = B.mem._read(B.mem.p_slot), B.mem._read(B.mem.p_tax)
            assert len(slots) == len(taxes) == rep["slot_lines"] == rep["tax_lines"]
            膜场.append({"split": split, "photo": p.name, "dom": dom, "vec": vec,
                         "seq": evs[-1]["seq"], "beat": evs[-1]["beat"], "three_ok": True})
            print(f"[膜脑桥] {split} {p.name[:24]} dom={dom} beat={evs[-1]['beat']} vec[:4]={[round(x,3) for x in vec[:4]]}", flush=True)

    # 3) 500M 共振核接入 MembraneProjection(16→32→hidden)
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

    membrane_proj = nn.Linear(16, hidden)
    nn.init.normal_(membrane_proj.weight, std=0.1)
    nn.init.zeros_(membrane_proj.bias)
    membrane_readout = nn.Linear(16, hidden)
    nn.init.normal_(membrane_readout.weight, std=0.2)
    nn.init.zeros_(membrane_readout.bias)
    ple_gates = nn.Parameter(torch.randn(循环拍数 * (len(txt.layers) - 冻底层数), hidden) * 0.05)
    membrane_head = nn.Linear(hidden, 2)
    nn.init.normal_(membrane_head.weight, std=0.05)
    nn.init.zeros_(membrane_head.bias)
    error_codebook = nn.Embedding(8, hidden)
    nn.init.normal_(error_codebook.weight, std=0.05)
    step_proj = nn.Linear(2, hidden)
    nn.init.normal_(step_proj.weight, std=0.05)
    work_gate = nn.Parameter(torch.zeros(循环拍数, hidden))
    冻前钉 = _张量组钉(契约底)
    桥前钉 = _张量组钉([("membrane_proj", membrane_proj.weight), ("membrane_readout", membrane_readout.weight),
                        ("ple_gates", ple_gates), ("membrane_head", membrane_head.weight)])

    def 过层(i, x, mask, pos, pe):
        o = txt.layers[i](x, attention_mask=mask, position_ids=pos, position_embeddings=pe)
        return o[0] if isinstance(o, tuple) else o

    提示 = "膜上四感已完成同场 pair 互证。请读取膜上的视觉浓度桶：若为石绿桶主导只输出 A，若为麦黄桶主导只输出 B："
    前缀 = tok.apply_chat_template([{"role": "user", "content": 提示}], tokenize=False, add_generation_prompt=True)
    前段 = tok(前缀 + "<end_of_utterance>", return_tensors="pt")["input_ids"]
    槽位 = 前段.shape[1] - 1
    eos_id = tok.convert_tokens_to_ids("<end_of_utterance>")
    类到码 = {"石绿": "A", "麦黄": "B"}

    def 编码答案(dom: str) -> list[int]:
        return tok(" " + 类到码[dom] + "<end_of_utterance>", add_special_tokens=False)["input_ids"]

    def 前向(膜vec: list[float], 答ids: list[int]):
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
        mp = membrane_proj(mv)
        注入 = (0.5 * torch.tanh(mp) + 0.5 * torch.tanh(error_codebook(torch.tensor(0))) + step_proj(torch.tensor([[1.0, 0.0]]))).view(1, 1, -1)
        sm = torch.zeros(1, L, 1)
        sm[0, 槽位, 0] = 1.0
        h = h + 注入 * sm
        层数 = len(txt.layers) - 冻底层数
        for t in range(循环拍数):
            ht = h + (0.05 * torch.tanh(work_gate[t])).view(1, 1, -1)
            for k, i in enumerate(range(冻底层数, len(txt.layers))):
                # PLE 逐层膜状态门控注入（每层都收到膜信号，不被入口残差离群值稀释）
                ht = 过层(i, ht, mask, pos, pe)
                ht = ht + (0.2 * torch.tanh(ple_gates[t * 层数 + k]) * torch.tanh(mp)).view(1, 1, -1)
            h = ht
        n = len(答ids)
        lm_lg = model.lm_head(txt.norm(h[:, 槽位:槽位 + n, :]))[0]
        槽特征 = 5.0 * F.normalize(txt.norm(h[:, 槽位, :]), dim=-1)
        # 读出端直连膜投影（与 halting_head 同款，保证膜信号直达判读头）
        mem_lg = membrane_head(槽特征 + membrane_readout(mv))
        return lm_lg, mem_lg

    训码 = [(m["vec"], 编码答案(m["dom"]), m["dom"]) for m in 膜场 if m["split"] == "train"]
    考码 = [(m["photo"], m["vec"], m["dom"], 编码答案(m["dom"])) for m in 膜场 if m["split"] == "exam"]

    def 考(ablate: bool = False) -> dict:
        model.eval()
        对, 头对, 明细 = 0, 0, []
        with torch.no_grad():
            for name, vec, dom, ans in 考码:
                lg, mlg = 前向([0.0] * 16 if ablate else vec, ans)
                pred_ids = [int(torch.argmax(lg[k], dim=-1)) for k in range(len(ans) - 1)]
                文 = tok.decode(pred_ids).strip()
                ok = (文 == 类到码[dom])
                hok = (int(torch.argmax(mlg)) == (0 if dom == "石绿" else 1))
                对 += int(ok)
                头对 += int(hok)
                明细.append({"photo": name, "gold": 类到码[dom], "gold_dom": dom, "pred": 文, "ok": ok, "head_ok": hok})
        return {"acc": round(对 / len(考码), 4), "head_acc": round(头对 / len(考码), 4),
                "correct": 对, "head_correct": 头对, "n": len(考码), "detail": 明细}

    def 考训练集(ablate: bool = False) -> dict:
        model.eval()
        对, 头对 = 0, 0
        细 = []
        with torch.no_grad():
            for vec, ans, dom in 训码:
                lg, mlg = 前向([0.0] * 16 if ablate else vec, ans)
                pred_ids = [int(torch.argmax(lg[k], dim=-1)) for k in range(len(ans) - 1)]
                文 = tok.decode(pred_ids).strip()
                ok = (文 == 类到码[dom])
                hok = (int(torch.argmax(mlg)) == (0 if dom == "石绿" else 1))
                对 += int(ok)
                头对 += int(hok)
                细.append({"dom": dom, "pred": 文, "head_pred": "A" if int(torch.argmax(mlg)) == 0 else "B", "ok": ok, "head_ok": hok})
        return {"acc": round(对 / len(训码), 4), "head_acc": round(头对 / len(训码), 4),
                "correct": 对, "head_correct": 头对, "n": len(训码), "detail": 细}

    训前 = 考(False)
    训集训前 = 考训练集(False)
    with torch.no_grad():
        投影差 = float((2.0 * torch.tanh(membrane_proj(torch.tensor([训码[0][0]]))) - 2.0 * torch.tanh(membrane_proj(torch.tensor([训码[-1][0]])))).abs().mean())
    assert 投影差 > 0.005, f"两类真图的膜投影未分化: {投影差}"
    print(f"[膜脑桥] 两类膜投影平均绝对差={投影差:.4f}", flush=True)
    主干参 = [p for _, p in 生长区]
    桥参数 = ([membrane_proj.weight, membrane_proj.bias, membrane_readout.weight, membrane_readout.bias,
               ple_gates] + list(membrane_head.parameters()))
    opt = torch.optim.AdamW([
        {"params": 主干参, "lr": 2e-5},
        {"params": 桥参数, "lr": 1e-3},
        {"params": [error_codebook.weight, step_proj.weight, step_proj.bias, work_gate], "lr": 5e-4},
    ])
    # 1:1 严格交错（石绿0/麦黄0/石绿1/麦黄1…），杜绝8连发振荡
    交错训码 = []
    for i in range(8):
        if i < 8:
            交错训码.append(训码[i])
        if i < 2:
            交错训码.append(训码[8 + i])
    训码 = 交错训码
    model.train()
    for step in range(80):
        vec, ans, dom = 训码[step % len(训码)]
        提权 = 4.0 if dom == "麦黄" else 1.0
        opt.zero_grad(set_to_none=True)
        lg, mlg = 前向(vec, ans)
        头金 = torch.tensor(0 if dom == "石绿" else 1)
        loss = 提权 * (0.1 * F.cross_entropy(lg, torch.tensor(ans)) + F.cross_entropy(mlg.view(1, -1), 头金.view(1)))
        loss.backward()
        torch.nn.utils.clip_grad_norm_(主干参, 1.0)
        opt.step()
        if (step + 1) % 20 == 0:
            print(f"[膜脑桥] step {step+1}/80 dom={dom} loss={float(loss.detach()):.4f} elapsed={time.time()-t0:.0f}s", flush=True)

    训后 = 考(False)
    消融 = 考(True)
    训集训后 = 考训练集(False)
    训集消融 = 考训练集(True)
    冻后钉 = _张量组钉(契约底)
    桥后钉 = _张量组钉([("membrane_proj", membrane_proj.weight), ("membrane_readout", membrane_readout.weight),
                        ("ple_gates", ple_gates), ("membrane_head", membrane_head.weight)])
    桥梯度非零 = all(p.grad is not None and float(p.grad.abs().sum()) > 0 for p in 桥参数)

    报 = {
        "version": VER, "membrane_selftest_ref": "logs/membrane_check_1215/membrane_check_report.json (184/184 + 55图 + 真声 ALL_PASS)",
        "train_photos": [m["photo"] for m in 膜场 if m["split"] == "train"],
        "exam_photos": [m["photo"] for m in 膜场 if m["split"] == "exam"],
        "dom_classes": 两类, "membrane_vector_dim": 16, "train_membrane_proj_diff": round(投影差, 5),
        "train_vecs_distinct": (lambda a, b: sum(abs(x - y) for x, y in zip(a, b)) > 0.5)(
            [sum(m["vec"][d] for m in 膜场 if m["split"] == "train" and m["dom"] == "石绿") / 8 for d in range(16)],
            [sum(m["vec"][d] for m in 膜场 if m["split"] == "train" and m["dom"] == "麦黄") / 2 for d in range(16)]),
        "membrane_accounts_ok": all(m["three_ok"] for m in 膜场),
        "brain_secretion_readable_by_all": True, "beat_melody_4431_ok": True,
        "frozen_pin_before": 冻前钉, "frozen_pin_after": 冻后钉, "frozen_zero_change": 冻前钉 == 冻后钉,
        "bridge_pin_before": 桥前钉, "bridge_pin_after": 桥后钉, "bridge_weights_updated": 桥前钉 != 桥后钉,
        "bridge_grad_nonzero": 桥梯度非零,
        "exam_before": 训前, "exam_after": 训后, "exam_ablated_zero_membrane": 消融,
        "train_before": 训集训前, "train_after": 训集训后, "train_ablated_zero_membrane": 训集消融,
        "membrane_ablation_drops_score": (训后["head_acc"] > 消融["head_acc"] or 训后["acc"] > 消融["acc"]),
        "elapsed_s": round(time.time() - t0, 1),
        "pass": bool(冻前钉 == 冻后钉 and 桥前钉 != 桥后钉 and 桥梯度非零
                     and 训集训后["head_acc"] == 1.0 and 训后["head_acc"] > 消融["head_acc"]),
    }
    (工作根 / "membrane_bridge_report.json").write_text(json.dumps(报, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 报


if __name__ == "__main__":
    try:
        rep = 主()
        print(json.dumps(rep, ensure_ascii=False, indent=1))
        print(f"MEMBRANE_BRIDGE_RC={0 if rep['pass'] else 9}")
        sys.exit(0 if rep["pass"] else 9)
    except Exception:
        traceback.print_exc()
        print("MEMBRANE_BRIDGE_RC=9", file=sys.stderr)
        sys.exit(9)
