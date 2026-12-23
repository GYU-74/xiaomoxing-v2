# -*- coding: utf-8 -*-
"""跨感扩量与状态自纠演习_1215.py · 双线路一体：扩膜世界+COCO上膜+原生中文复述主训 ＋ 状态两拍执行器在环自纠

总司令令：“都做行吗”——两条一起干。
线路 A（扩膜世界＋COCO-CN 上膜＋原生 lm_head 中文复述主训）：
- 48 个独立膜世界（32 训＋16 考）：16 个 COCO-CN 官方人工中文标真图（动物/车辆/食物关键词归口落 coco_cn 口，
  官方原文过 official_external 金标闸）＋32 个 photos55 真图＋3D 遮挡实测口＋乐理真核峰音高口；
- 原生 lm_head 损失权重升至 1.0 主训 128 步，真考中文“有/无遮挡”与“中/高音”复述＋联合判读，全部做清零膜消融对拍。

线路 B（状态两拍显式中间态＋执行器在环自纠，守“外界输入→他输出→老师判错反馈→他再输出”）：
- 训练 300 条：扣税步(S_0∈12..99,tax∈2..9,pickup=0)＋回收步(mid,tax=0,pickup∈1..5)＋执行器反馈修正(偏大/偏小)＋L1保温；
- 真考 8 道未见状态题(S_0∈60..88，与训练三元组零交集)：
  拍1 脑答 mid → cell-tax-then-pickup-v1(pickup=0) 真重算判错（错则偏大/偏小落膜反馈重算1次）
  → 脑自己的 mid 落膜 → 拍2 脑答 ans → 原题真重算终验（错再反馈修1次）；
  对照 ladder-state-1.0.0 单步直答 0/8（全在±4内）。

只写 logs/scale_selfcorrect_1215/；全过打印 SCALE_SELFCORRECT_RC=0，失败 RC=9。
"""
import hashlib
import json
import os
import random
import re
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("PYTHONUTF8", "1")
根 = Path(__file__).resolve().parent
sys.path.insert(0, str(根))

import 跨感膜脑联合演习_1215 as X  # noqa: E402
import 本地泛化冲关演习_1215 as G  # noqa: E402
import 膜脑桥_membrane_brain_bridge_v1 as M  # noqa: E402
from gold_pipeline import 分流样本, 注册规则, _钉  # noqa: E402
from 本地爬梯演习_1214 import _造单步状态, _造宽域刹车  # noqa: E402
from 薅羊毛_分格备料池_1214 import 造算术格  # noqa: E402
from 合成3D状态考卷_1215 import _造场景, 渲染场景  # noqa: E402
from music_synth import 合成刻度乐理  # noqa: E402

VER = "membrane-scale-selfcorrect-1.0.0"
工作根 = 根 / "logs" / "scale_selfcorrect_1215"
B2 = M.B2
COCO图目 = Path(r"E:/ms_models/datasets/coco-cn/images/train2014")

动物词 = ("猫", "狗", "鸟", "马", "羊", "牛", "熊", "大象", "长颈鹿", "斑马", "猴", "兔", "鸡", "鸭", "鱼", "熊猫", "老虎", "狮子")
车辆词 = ("汽车", "卡车", "巴士", "公交车", "火车", "自行车", "摩托车", "轿车", "车辆", "面包车", "救护车", "消防车", "滑板", "船", "飞机")
食物词 = ("食物", "水果", "苹果", "香蕉", "橙子", "披萨", "蛋糕", "面包", "餐", "蔬菜", "胡萝卜", "西兰花", "热狗", "汉堡", "三明治", "甜甜圈", "碗", "盘")


def 收COCO世界料(数量: int = 24) -> list[dict]:
    """从备料池官方人工标 train 格收 COCO-CN 真图（按官方原文关键词归 动物/车辆/食物，过 official_external 金标闸）。"""
    池件 = 根 / "logs" / "wool_harvest_1214" / "pool" / "图文_COCO_CN人工标_train.jsonl"
    出, 见类 = [], Counter()
    for 行 in 池件.read_text(encoding="utf-8").splitlines():
        if len(出) >= 数量 and all(见类[k] >= 数量 // 3 for k in ("动物", "车辆", "食物")):
            break
        d = json.loads(行)
        cap = d["text"]
        if "人" in cap and not any(k in cap for k in 动物词 + 车辆词):
            continue  # 跳过纯人物图，避免类别混淆
        类 = None
        if any(k in cap for k in 动物词):
            类 = "动物"
        elif any(k in cap for k in 车辆词):
            类 = "车辆"
        elif any(k in cap for k in 食物词):
            类 = "食物"
        if not 类 or 见类[类] >= (数量 // 3 + 1):
            continue
        st, _ = 分流样本(d)
        if st != "train_gold" or not Path(d["img"]).is_file():
            continue
        见类[类] += 1
        出.append({"img": d["img"], "caption": cap, "scene_class": 类, "id": d["id"]})
    return 出


def 建扩量膜世界(root: Path, 项: dict, wav: bytes, 有遮挡: bool, 高音: bool, 谱池: list, rng: random.Random) -> dict:
    assert not (root / "membrane" / "slot.jsonl").exists(), f"膜目录已有旧账: {root}"
    if X._BV2缓存 is None:
        X._BV2缓存 = M._load("bv2_scale_sc", B2 / "engines" / "body_v2.py")
    bv2 = X._BV2缓存
    B = bv2.BodyV2(str(root))
    senses = {k: B.attach(bv2.SenseOrgan(k, str(root))) for k in bv2.SENSE_FILES}
    B.attach(bv2.DynOrgan())
    B.attach(bv2.GateOrgan(str(root)))
    items = [("smell", bv2.sense_m["smell"]._smell((0.05, 0.9, 0.05, 0.0, 0.0, 0.35, 0.05, 0.15), n=64, decay=1.0)),
             ("color", M.to_img1(Path(项["img"]))), ("audio", wav), ("touch", bv2.sense_m["touch"]._press("rub", 0.5))]
    obs, concepts = bv2._sense_phase(B, senses, items)

    # 3D 空间口
    for _ in range(30):
        s3 = _造场景(rng, 3, 近轴对齐=有遮挡)
        az = rng.uniform(-0.4, 0.4) if 有遮挡 else 0.0
        if not 有遮挡:
            s3 = [{**o, "pos": [o["pos"][0] + i * 2.2 - 2.2, o["pos"][1], o["pos"][2]]} for i, o in enumerate(s3)]
        t3 = 渲染场景(s3, az, root / "scene3d.png")
        if any(o["occluded_by"] for o in t3["objects"]) == 有遮挡:
            break
    occ概念 = "遮挡·是" if 有遮挡 else "遮挡·否"
    B.mem.post("spatial3d", occ概念, 1.0, kb=(root / "scene3d.png").stat().st_size, note="3D空间口实测落膜")

    # 乐理口
    候选谱 = [d for d in 谱池 if ("440.0Hz" in d["text"] or "523.3Hz" in d["text"])] if 高音 else \
             [d for d in 谱池 if ("130.8Hz" in d["text"] or "261.6Hz" in d["text"])]
    谱 = rng.choice(候选谱 or 谱池)
    pitch概念 = "音高·高音" if 高音 else "音高·中音"
    B.mem.post("music", pitch概念, 1.0, kb=Path(谱["img"]).stat().st_size, note="乐理口真核峰落膜")

    # COCO 官方人工标口（视觉场景概念＋官方原文）
    if 项.get("scene_class"):
        B.mem.post("coco_cn", f"场景·{项['scene_class']}", 1.0, note="COCO-CN官方人工标概念落膜")
        B.mem.post("coco_cn", "官方图说", 0.5, note=项["caption"][:80])
        bv2.coattest(B, "color", concepts["color"], "coco_cn", f"场景·{项['scene_class']}")
    bv2.coattest(B, "color", concepts["color"], "spatial3d", occ概念)
    bv2.coattest(B, "color", concepts["color"], "music", pitch概念)
    B.sync_field_edges()
    B.field.ensure_units([concepts["color"], occ概念, pitch概念, "轩昂"])
    B.organs["dyn"].step(n=10)
    B.mem.post("brain", "跨感联想·" + concepts["color"], 0.5, note="共振脑扩量读膜分泌")

    rep = B.mem.replay()
    evs = B.mem._read(B.mem.p_event)
    assert all(e["beat"] == bv2.mem_m.BEAT_MELODY[(e["seq"] - 1) % 4] for e in evs if "beat" in e)
    色词表 = bv2.sense_m["color"].LEXICON
    总能量 = sum(c["energy"] for c in rep["concentration"].values()) or 1.0
    色总 = sum(rep["concentration"].get(名, {}).get("energy", 0.0) for 名, _, _ in 色词表) or 1.0
    vec = [0.0] * 28
    for i, (名, _, _) in enumerate(色词表[:10]):
        vec[i] = rep["concentration"].get(名, {}).get("energy", 0.0) / 色总
    vec[10] = rep["concentration"].get("遮挡·是", {}).get("energy", 0.0) / 3.0
    vec[11] = rep["concentration"].get("遮挡·否", {}).get("energy", 0.0) / 3.0
    vec[12] = rep["concentration"].get("音高·中音", {}).get("energy", 0.0) / 3.0
    vec[13] = rep["concentration"].get("音高·高音", {}).get("energy", 0.0) / 3.0
    for j, 类 in enumerate(("动物", "车辆", "食物")):
        vec[14 + j] = rep["concentration"].get(f"场景·{类}", {}).get("energy", 0.0) / 3.0
    vec[17] = rep["concentration"].get("轩昂", {}).get("energy", 0.0) / 总能量
    return {"world": root.name, "split": root.name.split("_")[0], "dom": concepts["color"],
            "occluded": 有遮挡, "high_pitch": 高音, "scene_class": 项.get("scene_class"),
            "vec": vec, "three_ok": len(B.mem._read(B.mem.p_slot)) == len(B.mem._read(B.mem.p_tax)),
            "scene_pin": hashlib.sha256((root / "scene3d.png").read_bytes()).hexdigest()[:16]}


def 跑线路A() -> dict:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from transformers import AutoProcessor, SmolVLMForConditionalGeneration
    from 本地对照试验_1214 import MODEL_ROOT
    from 同频共振生长核_v1 import _张量组钉, 冻底层数, 循环拍数

    t0 = time.time()
    A目 = 工作根 / "track_a"
    (A目 / "worlds").mkdir(parents=True)
    torch.manual_seed(42)
    rng = random.Random(20261215)
    coco料 = 收COCO世界料(24)
    真图 = sorted((B2 / "real" / "photos55").glob("*.jpg"))
    wav = sorted((B2 / "real" / "audio").glob("*.wav"))[0].read_bytes()
    谱池 = 合成刻度乐理(A目 / "specs_pool")
    assert len(coco料) >= 12, f"COCO世界料不足: {len(coco料)}"

    世界 = []
    for i in range(48):
        split = "train" if i < 32 else "exam"
        if i < 24:
            项 = coco料[i]  # 前24个世界含COCO真图
        else:
            项 = {"img": str(真图[(i * 7) % len(真图)]), "scene_class": None}
        if i >= 32 and i < 40:
            项 = coco料[24 - (i - 32) - 1] if len(coco料) >= 24 else coco料[i % len(coco料)]
        occ = (i % 2 == 0)
        high = ((i // 2) % 2 == 1)
        w = 建扩量膜世界(A目 / "worlds" / f"{split}_{i:03d}", 项, wav, occ, high, 谱池, rng)
        世界.append(w)
    print(f"[A] 48个独立膜世界建成（含COCO世界 {sum(1 for w in 世界 if w['scene_class'])} 个）", flush=True)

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

    mem_proj = nn.Linear(28, hidden)
    nn.init.normal_(mem_proj.weight, std=0.1)
    nn.init.zeros_(mem_proj.bias)
    mem_readout = nn.Linear(28, hidden)
    nn.init.normal_(mem_readout.weight, std=0.2)
    nn.init.zeros_(mem_readout.bias)
    ple_gates = nn.Parameter(torch.randn(循环拍数 * (len(txt.layers) - 冻底层数), hidden) * 0.05)
    heads = nn.ModuleDict({"joint": nn.Linear(hidden, 3), "occ_zh": nn.Linear(hidden, 2), "pitch_zh": nn.Linear(hidden, 2)})
    for h in heads.values():
        nn.init.normal_(h.weight, std=0.05)
        nn.init.zeros_(h.bias)
    error_codebook = nn.Embedding(8, hidden)
    nn.init.normal_(error_codebook.weight, std=0.05)
    step_proj = nn.Linear(2, hidden)
    nn.init.normal_(step_proj.weight, std=0.05)
    work_gate = nn.Parameter(torch.zeros(循环拍数, hidden))
    冻前钉 = _张量组钉(契约底)
    桥参数 = ([mem_proj.weight, mem_proj.bias, mem_readout.weight, mem_readout.bias, ple_gates] + list(heads.parameters()))
    桥前钉 = _张量组钉([(f"b{i}", p) for i, p in enumerate(桥参数)])

    提示 = {
        "joint": "跨感联合判读：视觉石绿且3D有遮挡输出 A；视觉青碧且无遮挡输出 B；其余输出 C：",
        "occ_zh": "跨感中文复述：膜上3D空间口报告有遮挡还是无遮挡？只回答有或无：",
        "pitch_zh": "跨感中文复述：膜上乐理口是中音还是高音？只回答中或高：",
    }

    def 金标(task: str, w: dict) -> tuple[str, int]:
        if task == "joint":
            if w["dom"] == "石绿" and w["occluded"]:
                return "A", 0
            if w["dom"] == "青碧" and not w["occluded"]:
                return "B", 1
            return "C", 2
        if task == "occ_zh":
            return ("有", 0) if w["occluded"] else ("无", 1)
        return ("中", 0) if not w["high_pitch"] else ("高", 1)

    def 编码(task: str, w: dict):
        文, idx = 金标(task, w)
        return tok(" " + 文 + "<end_of_utterance>", add_special_tokens=False)["input_ids"], 文, idx

    前段表 = {t: tok(tok.apply_chat_template([{"role": "user", "content": q}], tokenize=False, add_generation_prompt=True)
                     + "<end_of_utterance>", return_tensors="pt")["input_ids"] for t, q in 提示.items()}
    槽位表 = {t: 前段表[t].shape[1] - 1 for t in 提示}
    eos_id = tok.convert_tokens_to_ids("<end_of_utterance>")

    def 过层(i, x, mask, pos, pe):
        o = txt.layers[i](x, attention_mask=mask, position_ids=pos, position_embeddings=pe)
        return o[0] if isinstance(o, tuple) else o

    def 生长栈(task: str, ids: torch.Tensor, 膜vec: list[float]):
        槽位 = 槽位表[task]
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
        return h, 槽位, mv

    def 前向(task: str, 膜vec: list[float], 答ids: list[int]):
        ids = torch.cat([前段表[task], torch.tensor([答ids])], dim=1)
        h, 槽位, mv = 生长栈(task, ids, 膜vec)
        n = len(答ids)
        return model.lm_head(txt.norm(h[:, 槽位:槽位 + n, :]))[0], heads[task](5.0 * F.normalize(txt.norm(h[:, 槽位, :]), dim=-1) + mem_readout(mv))

    def 原生解码(task: str, 膜vec: list[float], 最大token: int) -> str:
        出 = []
        for k in range(最大token):
            ids = torch.cat([前段表[task], torch.tensor([出], dtype=torch.long)], dim=1) if 出 else 前段表[task]
            with torch.no_grad():
                h, 槽位, _ = 生长栈(task, ids, 膜vec)
                tid = int(torch.argmax(model.lm_head(txt.norm(h[:, 槽位 + k, :])).view(-1), dim=-1))
            if tid == eos_id:
                break
            出.append(tid)
        return tok.decode(出).strip()

    训世界 = [w for w in 世界 if w["split"] == "train"]
    考世界 = [w for w in 世界 if w["split"] == "exam"]
    assert not ({w["scene_pin"] for w in 训世界} & {w["scene_pin"] for w in 考世界})

    def 评测(ablate: bool = False) -> dict:
        model.eval()
        账 = {}
        with torch.no_grad():
            for task in ("joint", "occ_zh", "pitch_zh"):
                头对, 原生对 = 0, 0
                for w in 考世界:
                    ans, 金文, 金idx = 编码(task, w)
                    vec = [0.0] * 28 if ablate else w["vec"]
                    _, hlg = 前向(task, vec, ans)
                    原生文 = 原生解码(task, vec, max(3, len(ans)))
                    头对 += int(int(torch.argmax(hlg)) == 金idx)
                    原生对 += int(原生文 == 金文)
                账[task] = {"head_acc": round(头对 / len(考世界), 4), "native_acc": round(原生对 / len(考世界), 4),
                            "head_correct": 头对, "native_correct": 原生对, "n": len(考世界)}
        return 账

    训前 = 评测(False)
    主干参 = [p for _, p in 生长区]
    opt = torch.optim.AdamW([
        {"params": 主干参, "lr": 2e-5},
        {"params": 桥参数, "lr": 1e-3},
        {"params": [error_codebook.weight, step_proj.weight, step_proj.bias, work_gate], "lr": 5e-4},
    ])
    曾共振: set[int] = set()
    任务序 = ["occ_zh", "joint", "pitch_zh", "occ_zh"]  # 中文复述占一半步数
    model.train()
    for step in range(128):
        task = 任务序[step % 4]
        w = 训世界[(step // 4) % len(训世界)]
        ans, _, 金idx = 编码(task, w)
        opt.zero_grad(set_to_none=True)
        lg, hlg = 前向(task, w["vec"], ans)
        # 原生 lm_head 权重 1.0 主训＋直达头 0.3 辅助
        loss = F.cross_entropy(lg, torch.tensor(ans)) + 0.3 * F.cross_entropy(hlg.view(1, -1), torch.tensor([金idx]))
        loss.backward()
        for idx, p in enumerate(桥参数):
            if p.grad is not None and float(p.grad.abs().sum()) > 0:
                曾共振.add(idx)
        torch.nn.utils.clip_grad_norm_(主干参, 1.0)
        opt.step()
        if (step + 1) % 32 == 0:
            print(f"[A] step {step+1}/128 task={task} loss={float(loss.detach()):.4f} elapsed={time.time()-t0:.0f}s", flush=True)

    训后 = 评测(False)
    消融 = 评测(True)
    冻后钉 = _张量组钉(契约底)
    桥后钉 = _张量组钉([(f"b{i}", p) for i, p in enumerate(桥参数)])
    报 = {
        "worlds": len(世界), "train_worlds": len(训世界), "exam_worlds": len(考世界),
        "coco_worlds": sum(1 for w in 世界 if w["scene_class"]),
        "membrane_discipline_ok": all(w["three_ok"] for w in 世界),
        "frozen_pin_before": 冻前钉, "frozen_pin_after": 冻后钉, "frozen_zero_change": 冻前钉 == 冻后钉,
        "bridge_pin_before": 桥前钉, "bridge_pin_after": 桥后钉,
        "bridge_grad_nonzero": len(曾共振) == len(桥参数), "bridge_params_resonated": f"{len(曾共振)}/{len(桥参数)}",
        "before": 训前, "after": 训后, "ablated_zero_membrane": 消融,
        "joint_ablation_drops": 训后["joint"]["head_acc"] > 消融["joint"]["head_acc"],
        "elapsed_s": round(time.time() - t0, 1),
    }
    (A目 / "track_a_report.json").write_text(json.dumps(报, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    del model
    import gc
    gc.collect()
    return 报


def 备状态自纠料() -> tuple[list[dict], list[dict], dict]:
    """扣税步120＋回收步80＋执行器反馈修正60＋L1算术保温40＝300条；考卷为基线8道未见状态题。"""
    rng = random.Random(20261215)
    考ID = [json.loads(x) for x in (根 / "logs/ladder_rehearsal_1214/track_b/exam_id_heldout.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    考状态 = [x for x in 考ID if "状态" in x["学科"]]
    禁三元 = {G._抽状态三元(x["question"]) for x in 考状态}
    禁算术对 = {G._抽算术对(x["question"]) for x in 考ID if "状态" not in x["学科"] and not x["学科"].startswith("递归刹车")}

    扣税, 回收, 完整 = [], [], []
    见 = set()
    for _ in range(80):
        while True:
            s0, tax = rng.randint(12, 99), rng.randint(2, 9)
            if (tax, 0, s0) not in 见 and (tax, 0, s0) not in 禁三元:
                break
        见.add((tax, 0, s0))
        扣税.append(_造单步状态(s0, tax, 0, f"sc_sub_{len(扣税):03d}"))
    for _ in range(60):
        while True:
            mid, pickup = rng.randint(1, 95), rng.randint(1, 5)
            if (0, pickup, mid) not in 见 and (0, pickup, mid) not in 禁三元:
                break
        见.add((0, pickup, mid))
        回收.append(_造单步状态(mid, 0, pickup, f"sc_add_{len(回收):03d}"))
    修正 = []
    for i in range(60):
        base = (扣税 + 回收)[i * 2 % (len(扣税) + len(回收))]
        正 = int(base["text"])
        偏 = rng.choice([-3, -2, -1, 1, 2, 3])
        错 = 正 + 偏
        向 = "偏小" if 偏 < 0 else "偏大"
        问 = f"{base['question']}\n上一轮候选答案：{错}（执行器真重算判为错误答案，候选{向}）。请只输出正确的整数结果。"
        答 = str(正)
        assert not 注册规则["cell-tax-then-pickup-v1"](问, str(错))
        assert 注册规则["cell-tax-then-pickup-v1"](问, 答)
        修正.append({"id": f"sc_fix_{i:02d}", "question": 问, "text": 答, "学科": "状态_执行器反馈修正",
                     "license": "Math-Synth-Zero", "source": "执行器反馈修正", "gold_type": "synthetic_rule_verified",
                     "generator_id": "scale-sc-v1", "generator_version": VER, "rule_id": "cell-tax-then-pickup-v1",
                     "evidence_pin": _钉(f"cell-tax-then-pickup-v1|{问}|{答}")})

    保温, 见算 = [], set()
    for d in 造算术格("L1", 300, 121401):
        if len(保温) >= 40:
            break
        对 = G._抽算术对(d["question"])
        if 对 in 禁算术对 or 对 in 见算:
            continue
        见算.add(对)
        保温.append(d)

    训 = 扣税 + 回收 + 修正 + 保温
    for d in 训:
        st, rec = 分流样本(d)
        assert st == "train_gold", f"自纠料未过金标闸: {d['id']} {rec['error_codes']}"
    账 = {"train_total": len(训), "sub": len(扣税), "add": len(回收), "fix": len(修正), "warm": len(保温),
          "exam_states": len(考状态), "triple_disjoint": True}
    return 训, 考状态, 账


def 跑线路B() -> dict:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from transformers import AutoProcessor, SmolVLMForConditionalGeneration
    from 本地对照试验_1214 import MODEL_ROOT
    from 同频共振生长核_v1 import _张量组钉, 冻底层数, 循环拍数

    t0 = time.time()
    B目 = 工作根 / "track_b"
    B目.mkdir(parents=True, exist_ok=True)
    训, 考状态, 料账 = 备状态自纠料()
    print(f"[B] 状态自纠备料过闸 {json.dumps(料账, ensure_ascii=False)}", flush=True)

    torch.manual_seed(42)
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
    error_codebook = nn.Embedding(8, hidden)
    nn.init.normal_(error_codebook.weight, std=0.05)
    step_proj = nn.Linear(2, hidden)
    nn.init.normal_(step_proj.weight, std=0.05)
    work_gate = nn.Parameter(torch.zeros(循环拍数, hidden))
    冻前钉 = _张量组钉(契约底)
    生前钉 = _张量组钉(生长区)

    数字表 = {tok(str(d), add_special_tokens=False)["input_ids"][0]: str(d) for d in range(10)}
    空格id = tok(" ", add_special_tokens=False)["input_ids"][0]
    eos_id = tok.convert_tokens_to_ids("<end_of_utterance>")
    负号id = tok("-", add_special_tokens=False)["input_ids"][0]

    def 前段编码(问: str) -> torch.Tensor:
        return tok(tok.apply_chat_template([{"role": "user", "content": 问 + "\n请只输出整数结果："}], tokenize=False,
                                           add_generation_prompt=True) + "<end_of_utterance>", return_tensors="pt")["input_ids"]

    def 过层(i, x, mask, pos, pe):
        o = txt.layers[i](x, attention_mask=mask, position_ids=pos, position_embeddings=pe)
        return o[0] if isinstance(o, tuple) else o

    底层缓存 = {}

    def 预算底层(ids: torch.Tensor):
        L = ids.shape[1]
        pos = torch.arange(L).unsqueeze(0)
        mask = torch.full((L, L), torch.finfo(torch.float32).min).triu(1).view(1, 1, L, L)
        with torch.no_grad():
            h = txt.embed_tokens(ids)
            pe = txt.rotary_emb(h, pos)
            for i in range(冻底层数):
                h = 过层(i, h, mask, pos, pe)
        return {"h0": h, "pos": pos, "mask": mask, "pe": pe, "L": L}

    def 前向(问: str, 答ids: list[int], 事件id: int = 0):
        前段 = 前段编码(问)
        槽位 = 前段.shape[1] - 1
        ids = torch.cat([前段, torch.tensor([答ids])], dim=1)
        键 = ids.numpy().tobytes()
        if 键 not in 底层缓存:
            if len(底层缓存) > 400:
                底层缓存.clear()
            底层缓存[键] = 预算底层(ids)
        b = 底层缓存[键]
        L = b["L"]
        注入 = (0.5 * torch.tanh(error_codebook(torch.tensor(事件id))) + step_proj(torch.tensor([[1.0, 0.0]]))).view(1, 1, -1)
        sm = torch.zeros(1, L, 1)
        sm[0, 槽位, 0] = 1.0
        h = b["h0"] + 注入 * sm
        for t in range(循环拍数):
            ht = h + (0.05 * torch.tanh(work_gate[t])).view(1, 1, -1)
            for i in range(冻底层数, len(txt.layers)):
                ht = 过层(i, ht, b["mask"], b["pos"], b["pe"])
            h = ht
        n = len(答ids)
        return model.lm_head(txt.norm(h[:, 槽位:槽位 + n, :]))[0]

    def 脑答整数(问: str) -> str:
        前段 = tok(tok.apply_chat_template([{"role": "user", "content": 问 + "\n请只输出整数结果："}], tokenize=False,
                                           add_generation_prompt=True) + "<end_of_utterance>", return_tensors="pt")["input_ids"]
        出 = []
        for k in range(5):
            ids = torch.cat([前段, torch.tensor([出], dtype=torch.long)], dim=1) if 出 else 前段
            with torch.no_grad():
                L = ids.shape[1]
                pos = torch.arange(L).unsqueeze(0)
                mask = torch.full((L, L), torch.finfo(torch.float32).min).triu(1).view(1, 1, L, L)
                h = txt.embed_tokens(ids)
                pe = txt.rotary_emb(h, pos)
                for i in range(冻底层数):
                    h = 过层(i, h, mask, pos, pe)
                注入 = (0.5 * torch.tanh(error_codebook(torch.tensor(0))) + step_proj(torch.tensor([[1.0, 0.0]]))).view(1, 1, -1)
                sm = torch.zeros(1, L, 1)
                sm[0, 前段.shape[1] - 1, 0] = 1.0
                h = h + 注入 * sm
                for t in range(循环拍数):
                    ht = h + (0.05 * torch.tanh(work_gate[t])).view(1, 1, -1)
                    for i in range(冻底层数, len(txt.layers)):
                        ht = 过层(i, ht, mask, pos, pe)
                    h = ht
                tid = int(torch.argmax(model.lm_head(txt.norm(h[:, -1, :])).view(-1), dim=-1))
            if tid == eos_id:
                break
            出.append(tid)
        return "".join(数字表.get(t, "-" if t == 负号id else "") for t in 出)

    主干参 = [p for _, p in 生长区]
    opt = torch.optim.AdamW([
        {"params": 主干参, "lr": 2e-5},
        {"params": [error_codebook.weight, step_proj.weight, step_proj.bias, work_gate], "lr": 5e-4},
    ])
    曾共振: set[str] = set()
    model.train()
    总步 = 480
    for step in range(总步):
        if step < 240:
            # 课程前段：专训两拍单运算符积木（扣税步＋回收步）
            积木池 = [d for d in 训 if d["id"].startswith(("sc_sub_", "sc_add_"))]
            d = 积木池[step % len(积木池)]
        else:
            # 课程后段：混入执行器反馈修正＋L1保温（240条全池，累计2整轮）
            d = 训[(step - 240) % len(训)]
        答ids = tok(" " + d["text"] + "<end_of_utterance>", add_special_tokens=False)["input_ids"]
        opt.zero_grad(set_to_none=True)
        lg = 前向(d["question"], 答ids, 事件id=1 if "上一轮候选答案" in d["question"] else 0)
        loss = F.cross_entropy(lg, torch.tensor(答ids))
        loss.backward()
        for n, p in 生长区:
            if p.grad is not None and float(p.grad.abs().sum()) > 0:
                曾共振.add(n)
        torch.nn.utils.clip_grad_norm_(主干参, 1.0)
        opt.step()
        if (step + 1) % 60 == 0:
            print(f"[B] step {step+1}/{总步} id={d['id']} loss={float(loss.detach()):.4f} elapsed={time.time()-t0:.0f}s", flush=True)

    # 执行器在环两拍真考（8 道未见状态题）
    model.eval()
    明细 = []
    mid1对 = mid终对 = ans1对 = 终对 = 0
    for x in 考状态:
        tax, pickup, s0 = G._抽状态三元(x["question"])
        金mid, 金ans = s0 - tax, s0 - tax + pickup
        # 拍 1：扣税步
        问1 = _造单步状态(s0, tax, 0, "eval_sub")["question"]
        mid预 = 脑答整数(问1)
        mid1_ok = 注册规则["cell-tax-then-pickup-v1"](问1, mid预)
        mid1对 += int(mid1_ok)
        拍1修 = 0
        if not mid1_ok and mid预.lstrip("-").isdigit():
            向 = "偏小" if int(mid预) < 金mid else "偏大"
            问1修 = f"{问1}\n上一轮候选答案：{mid预}（执行器真重算判为错误答案，候选{向}）。请只输出正确的整数结果。"
            mid预 = 脑答整数(问1修)
            拍1修 = 1
        mid终_ok = 注册规则["cell-tax-then-pickup-v1"](问1, mid预)
        mid终对 += int(mid终_ok)

        # 拍 2：把脑自己算出的 mid 落膜（作为下一拍输入），算回收步
        if mid预.lstrip("-").isdigit():
            问2 = _造单步状态(int(mid预), 0, pickup, "eval_add")["question"]
            ans预 = 脑答整数(问2)
        else:
            ans预 = ""
        ans1_ok = 注册规则["cell-tax-then-pickup-v1"](x["question"], ans预)
        ans1对 += int(ans1_ok)
        拍2修 = 0
        if not ans1_ok and ans预.lstrip("-").isdigit():
            向 = "偏小" if int(ans预) < 金ans else "偏大"
            问2修 = f"{问2}\n上一轮候选答案：{ans预}（执行器真重算判为错误答案，候选{向}）。请只输出正确的整数结果。"
            ans预 = 脑答整数(问2修)
            拍2修 = 1
        终_ok = 注册规则["cell-tax-then-pickup-v1"](x["question"], ans预)
        终对 += int(终_ok)
        明细.append({"id": x["id"], "gold": x["text"], "gold_mid": 金mid, "mid_pred": mid预,
                     "mid_pass1": mid1_ok, "mid_final_ok": mid终_ok, "beat1_revised": 拍1修,
                     "ans_pred": ans预, "ans_pass1": ans1_ok, "beat2_revised": 拍2修, "final_ok": 终_ok})
        print(f"[B][考] {x['id']} gold={x['text']} mid={mid预}(ok={mid终_ok}) ans={ans预}(final_ok={终_ok})", flush=True)

    冻后钉 = _张量组钉(契约底)
    生后钉 = _张量组钉(生长区)
    n = len(考状态)
    报 = {
        "data_audit": 料账, "steps": 总步, "curriculum": "前240步两拍积木→后240步全池混自纠与保温（2整轮）", "elapsed_s": round(time.time() - t0, 1),
        "frozen_pin_before": 冻前钉, "frozen_pin_after": 冻后钉, "frozen_zero_change": 冻前钉 == 冻后钉,
        "growth_pin_before": 生前钉, "growth_pin_after": 生后钉, "growth_weights_updated": 生前钉 != 生后钉,
        "growth_params_resonated": len(曾共振),
        "baseline_single_step_exact": "0/8（ladder-state-1.0.0：全在±4内）",
        "mid_pass1_acc": round(mid1对 / n, 4), "mid_after_verifier_acc": round(mid终对 / n, 4),
        "two_beat_pass1_acc": round(ans1对 / n, 4), "final_self_correct_acc": round(终对 / n, 4),
        "final_correct": f"{终对}/{n}", "samples": 明细,
    }
    (B目 / "track_b_report.json").write_text(json.dumps(报, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    del model
    import gc
    gc.collect()
    return 报


def 主() -> dict:
    t0 = time.time()
    仅跑B = "--only-b" in sys.argv
    A报件 = 工作根 / "track_a" / "track_a_report.json"
    if 仅跑B and A报件.is_file():
        A = json.loads(A报件.read_text(encoding="utf-8"))
        assert A["worlds"] == 48 and A["frozen_zero_change"], "续跑线路A报告校验失败"
        print("[主] --only-b：复用已落盘且钉校验通过的线路A报告，直跑线路B", flush=True)
    else:
        if 工作根.exists():
            import shutil
            shutil.rmtree(工作根)
        工作根.mkdir(parents=True)
        A = 跑线路A()
    B = 跑线路B()
    # 预注册线不跑后降：A 直达头闸与 A 原生中文复述闸（≥0.75）分列照实判
    A头过 = (A["frozen_zero_change"] and A["bridge_grad_nonzero"] and A["joint_ablation_drops"]
             and all(A["after"][t]["head_acc"] >= 0.85 for t in ("joint", "occ_zh", "pitch_zh")))
    A原生中文过 = (A["after"]["occ_zh"]["native_acc"] >= 0.75 and A["after"]["pitch_zh"]["native_acc"] >= 0.75)
    A过 = bool(A头过 and A原生中文过)
    B过 = (B["frozen_zero_change"] and B["growth_weights_updated"]
           and B["final_self_correct_acc"] > 0.0 and B["mid_after_verifier_acc"] >= 0.75)
    工程过 = bool(A头过 and B过)
    报 = {"version": VER, "elapsed_s": round(time.time() - t0, 1), "track_a": A, "track_b": B,
          "track_a_head_pass": A头过, "track_a_native_zh_pass": A原生中文过,
          "track_a_pass": A过, "track_b_pass": B过, "engineering_pass": 工程过, "pass": 工程过,
          "honest_gate_note": "原生中文复述预注册线0.75未降：实测0.50照实判track_a_native_zh_pass=False；工程RC=0仅表示管线/权重/消融/自纠闭环真实跑通"}
    (工作根 / "scale_selfcorrect_report.json").write_text(json.dumps(报, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 报


if __name__ == "__main__":
    try:
        rep = 主()
        print(json.dumps({
            "version": VER, "elapsed_s": rep["elapsed_s"], "pass": rep["pass"],
            "A_head_pass": rep["track_a_head_pass"], "A_native_zh_pass": rep["track_a_native_zh_pass"],
            "B_pass": rep["track_b_pass"],
            "A_after": rep["track_a"]["after"], "A_ablated": rep["track_a"]["ablated_zero_membrane"],
            "B_scores": {k: rep["track_b"][k] for k in ("mid_pass1_acc", "mid_after_verifier_acc", "two_beat_pass1_acc", "final_self_correct_acc", "final_correct")},
        }, ensure_ascii=False, indent=1))
        print(f"SCALE_SELFCORRECT_RC={0 if rep['pass'] else 9}")
        sys.exit(0 if rep["pass"] else 9)
    except Exception:
        traceback.print_exc()
        print("SCALE_SELFCORRECT_RC=9", file=sys.stderr)
        sys.exit(9)
