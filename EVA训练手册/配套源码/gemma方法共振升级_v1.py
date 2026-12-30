# -*- coding: utf-8 -*-
"""gemma方法共振升级_v1.py · 只取 Gemma 4 方法、不取权重：逐层状态门控（PLE思想）＋局部/全局混合掩码＋3D坐标嵌入

总司令令：“咱们不用他权重，只要他方法”。
本模块把 Gemma 4 Technical Report（arXiv:2607.02770，Apache 2.0）的三项可插拔方法移植到 EVA 共振核：
1. PLE 逐层嵌入思想 → PerLayerResonance：共享状态 s = error_codebook[err] + step_proj(步数态) + coord_proj(3D坐标/视角)，
   上部 8 个生长层各持独立低秩门控 layer_gates[i]，每层注入 0.1·tanh(layer_gates[i]) * ple_proj(s)，层层按状态分化；
2. 局部:全局 4:1 与末层全局 → build_hybrid_mask：上部循环前 6 层用滑窗因果掩码（窗 W=24），末 2 层用全局因果掩码；
3. 2D/3D 坐标位置嵌入 → coord_proj 接收 [x_norm, y_norm, z_norm, view_id_norm]（4 维，兼容 2D 频谱图置 z=view=0）。

诚实边界（不蛮干）：Gemma 4 的全局层 K=V 共享与 p-RoPE 属预训练期权重结构，直接替换 SmolVLM 的 V/K 会破坏预训练分布，
故仅在 7B 续训规范中启用，本模块在 500M 指令底座上实测前两项＋坐标嵌入的前向/反传与契约底零漂移。

只写 logs/gemma_methods_1215/；全过打印 GEMMA_METHODS_RC=0，失败 RC=9。
"""
import hashlib
import json
import os
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("PYTHONUTF8", "1")
根 = Path(__file__).resolve().parent
sys.path.insert(0, str(根))

VER = "gemma-methods-resonance-1.0.0"
工作根 = 根 / "logs" / "gemma_methods_1215"


def build_hybrid_mask(L: int, 滑窗: int = 24, 局部层数: int = 6):
    """构造 (局部掩码, 全局掩码)：局部层仅见最近 滑窗 个历史 token，全局层见全部历史（含末层全局）。"""
    import torch
    全 = torch.full((L, L), torch.finfo(torch.float32).min).triu(1).view(1, 1, L, L)
    局 = 全.clone()
    if 滑窗 < L:
        越窗 = torch.ones(L, L, dtype=torch.bool).tril(-滑窗)
        局[0, 0][越窗] = torch.finfo(torch.float32).min
    return 局, 全


class PerLayerResonance:
    """PLE 思想移植：共享状态 → 逐层独立门控注入（零注意力额外开销）。"""

    def __init__(self, hidden: int, 层数: int = 8, 错误类数: int = 8, 秩: int = 32):
        import torch.nn as nn
        self.error_codebook = nn.Embedding(错误类数, hidden)
        nn.init.normal_(self.error_codebook.weight, mean=0.0, std=0.05)
        self.step_proj = nn.Linear(2, hidden)
        nn.init.normal_(self.step_proj.weight, mean=0.0, std=0.05)
        nn.init.zeros_(self.step_proj.bias)
        # 3D/2D 坐标与视角嵌入：(x, y, z, view_id)
        self.coord_proj = nn.Linear(4, hidden)
        nn.init.normal_(self.coord_proj.weight, mean=0.0, std=0.05)
        nn.init.zeros_(self.coord_proj.bias)
        # 低秩共享状态投影＋逐层独立门控（Gemma 4 per-layer embeddings 的轻量化对应）
        self.ple_down = nn.Linear(hidden, 秩, bias=False)
        self.ple_up = nn.Linear(秩, hidden, bias=False)
        nn.init.normal_(self.ple_down.weight, mean=0.0, std=0.02)
        nn.init.normal_(self.ple_up.weight, mean=0.0, std=0.02)
        self.layer_gates = nn.Parameter(__import__("torch").randn(层数, hidden) * 0.02)

    def parameters(self):
        import torch.nn as nn
        return [self.error_codebook.weight, self.step_proj.weight, self.step_proj.bias,
                self.coord_proj.weight, self.coord_proj.bias,
                self.ple_down.weight, self.ple_up.weight, self.layer_gates]

    def 共享状态(self, 事件id: int, 步数态, 坐标态):
        import torch
        return (self.error_codebook(torch.tensor(事件id)) + self.step_proj(步数态)
                + self.coord_proj(torch.tensor([坐标态], dtype=torch.float32))).view(1, 1, -1)

    def 逐层注入(self, h, 层序: int, s):
        import torch
        assert 0 <= 层序 < self.layer_gates.shape[0]
        低秩态 = self.ple_up(torch.tanh(self.ple_down(s)))
        return h + (0.1 * torch.tanh(self.layer_gates[层序]) * 低秩态).view(1, 1, -1)


def 自测() -> dict:
    import torch
    import torch.nn.functional as F
    from transformers import AutoProcessor, SmolVLMForConditionalGeneration
    from 本地对照试验_1214 import MODEL_ROOT
    from 同频共振生长核_v1 import _张量组钉, 冻底层数, 循环拍数

    t0 = time.time()
    工作根.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(42)
    # 1) 掩码单元核验：局部层第 L-1 行只放行最近 24 个位置，全局层放行全部历史
    局测, 全测 = build_hybrid_mask(40, 滑窗=24)
    局放行 = int((局测[0, 0, 39] == 0).sum())
    全放行 = int((全测[0, 0, 39] == 0).sum())
    assert 局放行 == 24 and 全放行 == 40, f"混合掩码错误: local={局放行} global={全放行}"

    # 2) 真模型 500M 前向＋反传：契约底零变化，PLE 逐层门控与坐标嵌入真收梯度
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
    ple = PerLayerResonance(hidden, 层数=len(txt.layers) - 冻底层数)
    冻前钉, 生长前钉 = _张量组钉(契约底), _张量组钉(生长区)
    ple前钉 = _张量组钉([(f"ple.{i}", p) for i, p in enumerate(ple.parameters())])

    def 过层(i, x, mask, pos, pe):
        o = txt.layers[i](x, attention_mask=mask, position_ids=pos, position_embeddings=pe)
        return o[0] if isinstance(o, tuple) else o

    问 = "同一 3D 场景：红色立方体在蓝色球体正后方被遮挡。请判定遮挡状态并只输出 stop 或 continue："
    前段 = tok(tok.apply_chat_template([{"role": "user", "content": 问}], tokenize=False, add_generation_prompt=True)
               + "<end_of_utterance>", return_tensors="pt")["input_ids"]
    ids = torch.cat([前段, torch.tensor([[2853]])], dim=1)  # " stop"
    槽位 = 前段.shape[1] - 1
    L = ids.shape[1]
    局, 全 = build_hybrid_mask(L, 滑窗=24)
    pos = torch.arange(L).unsqueeze(0)
    with torch.no_grad():
        h = txt.embed_tokens(ids)
        pe = txt.rotary_emb(h, pos)
        for i in range(冻底层数):
            h = 过层(i, h, 全, pos, pe)

    def 前向(坐标态):
        s = ple.共享状态(1, torch.tensor([[0.5, 0.0]]), 坐标态)
        hh = ple.逐层注入(h, 0, s)
        for t in range(循环拍数):
            for k, i in enumerate(range(冻底层数, len(txt.layers))):
                掩 = 局 if k < 6 else 全  # 前6层局部滑窗，末2层全局（含末层全局）
                hh = 过层(i, hh, 掩, pos, pe)
                hh = ple.逐层注入(hh, k, s)
            h_next = hh
        logits = model.lm_head(txt.norm(h_next[:, 槽位, :]))
        return logits, s

    logits_a, s_a = 前向([0.2, 0.5, -0.8, 0.0])
    loss = F.cross_entropy(logits_a.view(1, -1), torch.tensor([2853]))
    loss.backward()
    ple_grads_ok = all(p.grad is not None and float(p.grad.abs().sum()) > 0 for p in ple.parameters())
    opt = torch.optim.AdamW(ple.parameters(), lr=1e-3)
    opt.step()
    ple后钉 = _张量组钉([(f"ple.{i}", p) for i, p in enumerate(ple.parameters())])
    with torch.no_grad():
        _, s_b = 前向([-0.6, 0.1, 0.9, 1.0])
        坐标区分度 = float((s_a - s_b).abs().mean())

    冻后钉, 生长后钉 = _张量组钉(契约底), _张量组钉(生长区)
    报 = {
        "version": VER, "source_method": "Gemma 4 TR (arXiv:2607.02770, Apache-2.0) PLE + hybrid local/global + coord emb",
        "local_window_visible_tokens": 局放行, "global_visible_tokens": 全放行,
        "hybrid_mask_pass": 局放行 == 24 and 全放行 == 40,
        "ple_and_coord_grad_nonzero": ple_grads_ok, "coord_state_mean_abs_diff": round(坐标区分度, 6),
        "ple_param_count": sum(p.numel() for p in ple.parameters()),
        "frozen_pin_before": 冻前钉, "frozen_pin_after": 冻后钉, "frozen_zero_change": 冻前钉 == 冻后钉,
        "ple_pin_before": ple前钉, "ple_pin_after": ple后钉, "ple_weights_updated": ple前钉 != ple后钉,
        "growth_pin_changed": 生长前钉 != 生长后钉,
        "pretrain_only_methods_deferred": ["global K=V weight tying", "p-RoPE(p=0.25)（须7B续训期启用，不硬改指令底座）"],
        "elapsed_s": round(time.time() - t0, 1),
        "pass": bool(冻前钉 == 冻后钉 and ple_grads_ok and 坐标区分度 > 1e-4),
    }
    (工作根 / "gemma_methods_report.json").write_text(json.dumps(报, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 报


if __name__ == "__main__":
    try:
        rep = 自测()
        print(json.dumps(rep, ensure_ascii=False, indent=1))
        print(f"GEMMA_METHODS_RC={0 if rep['pass'] else 9}")
        sys.exit(0 if rep["pass"] else 9)
    except Exception:
        traceback.print_exc()
        print("GEMMA_METHODS_RC=9", file=sys.stderr)
        sys.exit(9)
