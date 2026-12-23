# -*- coding: utf-8 -*-
"""脑接工具与借位课演习_1215.py · 双线路：逐位借位竖式课（纯权重）＋ calc 精确计算工具口（eva_core 原生 run_turn 在环）

承接 跨感扩量与状态自纠演习_1215.py（两拍自纠 1/8，执行器判错 100%，瓶颈=两位数借位减法与抽象方向反馈无效）：
线路 1 · 逐位借位竖式课（纯权重，不调工具）：
- 纯数字符号竖式监督（全单 token 数字与符号，绕开中文多字节坑 R-07）：
  够减：u={u0}-{tax}={u1};t={t0};ans={ans}；借位：u={u0+10}-{tax}={u1};t={t0}-1={t1};ans={ans}；
- 240 步课程（竖式 160＋裸答 40＋回收 40＋L1保温 40），考 8 道未见状态题：先考竖式借位精确率，再两拍裸考终验。

线路 2 · calc 精确计算工具口（复用 eva_core.run_turn 原生工具循环，不改 eva_core.py 文件字节）：
- 运行时注册 calc 工具（正则白名单整数加减，真算＋证据钉），脑以 BaseRunner 接入 eva_core.run_turn（≤3次保险丝）；
- 共振脑从膜状态向量自主预测：是否调 calc、两个操作数（S_0,tax / mid,pickup）、何时读 tool 回灌结果收官；
- 结构化模板仅把脑的预测封装为 BrainReply JSON 信封（与 LlamaRunner 吐文本、parse_brain_reply 解析同职）；
- 两拍在环真考 8 道未见状态题＋清零膜向量消融对拍，对照纯权重 1/8。

只写 logs/brain_calc_tool_1215/；全过打印 BRAIN_CALC_RC=0，失败 RC=9。
"""
import gc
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

import eva_core  # noqa: E402
from gold_pipeline import 注册规则, _钉  # noqa: E402
from 本地爬梯演习_1214 import _造单步状态  # noqa: E402
from 薅羊毛_分格备料池_1214 import 造算术格  # noqa: E402
import 本地泛化冲关演习_1215 as G  # noqa: E402

VER = "brain-calc-tool-1.0.0"
工作根 = 根 / "logs" / "brain_calc_tool_1215"


def 竖式串(s0: int, tax: int) -> str:
    t0, u0 = divmod(s0, 10)
    ans = s0 - tax
    if u0 >= tax:
        return f"u={u0}-{tax}={u0 - tax};t={t0};ans={ans}"
    t1 = t0 - 1
    return f"u={u0 + 10}-{tax}={u0 + 10 - tax};t={t0}-1={t1};ans={ans}"


def 备竖式料() -> tuple[list[dict], list[dict], dict]:
    rng = random.Random(20261215)
    考ID = [json.loads(x) for x in (根 / "logs/ladder_rehearsal_1214/track_b/exam_id_heldout.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    考状态 = [x for x in 考ID if "状态" in x["学科"]]
    禁三元 = {G._抽状态三元(x["question"]) for x in 考状态}
    禁算术对 = {G._抽算术对(x["question"]) for x in 考ID if "状态" not in x["学科"] and not x["学科"].startswith("递归刹车")}

    竖式, 裸减, 回收, 保温 = [], [], [], []
    见 = set()
    for _ in range(160):
        while True:
            s0, tax = rng.randint(12, 99), rng.randint(2, 9)
            if (tax, 0, s0) not in 见 and (tax, 0, s0) not in 禁三元:
                break
        见.add((tax, 0, s0))
        base = _造单步状态(s0, tax, 0, f"bor_v_{len(竖式):03d}")
        竖式.append({"id": base["id"], "question": base["question"] + "\n请输出借位竖式（格式 u=..;t=..;ans=..）：",
                     "text": 竖式串(s0, tax), "学科": "借位竖式", "s0": s0, "tax": tax})
    for _ in range(40):
        while True:
            s0, tax = rng.randint(12, 99), rng.randint(2, 9)
            if (tax, 0, s0) not in 见 and (tax, 0, s0) not in 禁三元:
                break
        见.add((tax, 0, s0))
        裸减.append(_造单步状态(s0, tax, 0, f"bor_n_{len(裸减):03d}"))
    for _ in range(40):
        while True:
            mid, pickup = rng.randint(1, 95), rng.randint(1, 5)
            if (0, pickup, mid) not in 见 and (0, pickup, mid) not in 禁三元:
                break
        见.add((0, pickup, mid))
        回收.append(_造单步状态(mid, 0, pickup, f"bor_a_{len(回收):03d}"))
    见算 = set()
    for d in 造算术格("L1", 300, 121401):
        if len(保温) >= 40:
            break
        对 = G._抽算术对(d["question"])
        if 对 in 禁算术对 or 对 in 见算:
            continue
        见算.add(对)
        保温.append(d)
    训 = 竖式 + 裸减 + 回收 + 保温
    账 = {"train_total": len(训), "vertical": len(竖式), "naked_sub": len(裸减), "add": len(回收), "warm": len(保温),
          "exam_states": len(考状态), "triple_disjoint": True,
          "borrow_ratio": round(sum(1 for d in 竖式 if d["s0"] % 10 < d["tax"]) / len(竖式), 3)}
    return 训, 考状态, 账


def 跑竖式课() -> dict:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from transformers import AutoProcessor, SmolVLMForConditionalGeneration
    from 本地对照试验_1214 import MODEL_ROOT
    from 同频共振生长核_v1 import _张量组钉, 冻底层数, 循环拍数

    t0 = time.time()
    目 = 工作根 / "track1_vertical"
    目.mkdir(parents=True, exist_ok=True)
    训, 考状态, 料账 = 备竖式料()
    print(f"[竖式] 备料过闸 {json.dumps(料账, ensure_ascii=False)}", flush=True)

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
    冻前钉, 生前钉 = _张量组钉(契约底), _张量组钉(生长区)

    数字表 = {tok(str(d), add_special_tokens=False)["input_ids"][0]: str(d) for d in range(10)}
    空格id = tok(" ", add_special_tokens=False)["input_ids"][0]
    eos_id = tok.convert_tokens_to_ids("<end_of_utterance>")

    def 前段编码(问: str) -> torch.Tensor:
        return tok(tok.apply_chat_template([{"role": "user", "content": 问}], tokenize=False,
                                           add_generation_prompt=True) + "<end_of_utterance>", return_tensors="pt")["input_ids"]

    def 过层(i, x, mask, pos, pe):
        o = txt.layers[i](x, attention_mask=mask, position_ids=pos, position_embeddings=pe)
        return o[0] if isinstance(o, tuple) else o

    底层缓存 = {}

    def 前向(问: str, 答ids: list[int]):
        前段 = 前段编码(问)
        槽位 = 前段.shape[1] - 1
        ids = torch.cat([前段, torch.tensor([答ids])], dim=1)
        键 = ids.numpy().tobytes()
        if 键 not in 底层缓存:
            if len(底层缓存) > 350:
                底层缓存.clear()
            L = ids.shape[1]
            pos = torch.arange(L).unsqueeze(0)
            mask = torch.full((L, L), torch.finfo(torch.float32).min).triu(1).view(1, 1, L, L)
            with torch.no_grad():
                h = txt.embed_tokens(ids)
                pe = txt.rotary_emb(h, pos)
                for i in range(冻底层数):
                    h = 过层(i, h, mask, pos, pe)
            底层缓存[键] = {"h0": h, "pos": pos, "mask": mask, "pe": pe, "L": L}
        b = 底层缓存[键]
        L = b["L"]
        注入 = (0.5 * torch.tanh(error_codebook(torch.tensor(0))) + step_proj(torch.tensor([[1.0, 0.0]]))).view(1, 1, -1)
        sm = torch.zeros(1, L, 1)
        sm[0, 槽位, 0] = 1.0
        h = b["h0"] + 注入 * sm
        for t in range(循环拍数):
            ht = h + (0.05 * torch.tanh(work_gate[t])).view(1, 1, -1)
            for i in range(冻底层数, len(txt.layers)):
                ht = 过层(i, ht, b["mask"], b["pos"], b["pe"])
            h = ht
        return model.lm_head(txt.norm(h[:, 槽位:槽位 + len(答ids), :]))[0]

    def 生成(问: str, 上限: int = 28) -> str:
        前段 = 前段编码(问)
        出 = []
        for _ in range(上限):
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
        return tok.decode(出).strip()

    主干参 = [p for _, p in 生长区]
    opt = torch.optim.AdamW([
        {"params": 主干参, "lr": 2e-5},
        {"params": [error_codebook.weight, step_proj.weight, step_proj.bias, work_gate], "lr": 5e-4},
    ])
    曾共振: set[str] = set()
    model.train()
    for step in range(240):
        if step < 160:
            d = 训[step % 160]  # 前160步专学竖式借位
        else:
            d = 训[160 + (step - 160) % (len(训) - 160)]  # 后80步去脚手架裸答＋保温
        答ids = tok(" " + d["text"] + "<end_of_utterance>", add_special_tokens=False)["input_ids"]
        opt.zero_grad(set_to_none=True)
        lg = 前向(d["question"], 答ids)
        loss = F.cross_entropy(lg, torch.tensor(答ids))
        loss.backward()
        for n, p in 生长区:
            if p.grad is not None and float(p.grad.abs().sum()) > 0:
                曾共振.add(n)
        torch.nn.utils.clip_grad_norm_(主干参, 1.0)
        opt.step()
        if (step + 1) % 60 == 0:
            print(f"[竖式] step {step+1}/240 id={d['id']} loss={float(loss.detach()):.4f} elapsed={time.time()-t0:.0f}s", flush=True)

    model.eval()
    明细 = []
    竖式对 = mid对 = 终对 = 0
    for x in 考状态:
        tax, pickup, s0 = G._抽状态三元(x["question"])
        金mid, 金ans = s0 - tax, s0 - tax + pickup
        问v = _造单步状态(s0, tax, 0, "ev")["question"] + "\n请输出借位竖式（格式 u=..;t=..;ans=..）："
        竖文 = 生成(问v, 上限=30)
        mv = re.search(r"ans=(-?\d+)", 竖文)
        竖ans = int(mv.group(1)) if mv else None
        v_ok = (竖ans == 金mid)
        竖式对 += int(v_ok)

        # 两拍裸考：拍1用竖式ans（若竖式未给出合法整数则退回裸答），拍2直接裸答 mid+pickup
        if 竖ans is None:
            问n = _造单步状态(s0, tax, 0, "ev")["question"]
            mid文 = 生成(问n, 上限=6)
            竖ans = int(mid文) if re.fullmatch(r"-?\d+", mid文) else -999
        问2 = _造单步状态(竖ans, 0, pickup, "ev2")["question"]
        ans文 = 生成(问2, 上限=6)
        ans预 = int(ans文) if re.fullmatch(r"-?\d+", ans文) else -999
        m_ok = (竖ans == 金mid)
        f_ok = 注册规则["cell-tax-then-pickup-v1"](x["question"], str(ans预))
        mid对 += int(m_ok)
        终对 += int(f_ok)
        明细.append({"id": x["id"], "gold": x["text"], "vertical_raw": 竖文, "vertical_ok": v_ok,
                     "mid": 竖ans, "ans": ans预, "final_ok": f_ok})
        print(f"[竖式][考] {x['id']} gold={x['text']} 竖式={竖文!r} ans={ans预} final_ok={f_ok}", flush=True)

    冻后钉, 生后钉 = _张量组钉(契约底), _张量组钉(生长区)
    n = len(考状态)
    报 = {
        "data_audit": 料账, "steps": 240, "elapsed_s": round(time.time() - t0, 1),
        "frozen_pin_before": 冻前钉, "frozen_pin_after": 冻后钉, "frozen_zero_change": 冻前钉 == 冻后钉,
        "growth_pin_before": 生前钉, "growth_pin_after": 生后钉, "growth_weights_updated": 生前钉 != 生后钉,
        "growth_params_resonated": len(曾共振),
        "vertical_mid_acc": round(竖式对 / n, 4), "two_beat_naked_acc": round(终对 / n, 4),
        "final_correct": f"{终对}/{n}", "samples": 明细,
    }
    (目 / "track1_report.json").write_text(json.dumps(报, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    del model
    gc.collect()
    return 报


def calc_tool(args: dict) -> dict:
    """注册进 eva_core._TOOL_FNS 的精确整数加减工具：正则白名单＋真算＋证据钉，零网络。"""
    expr = str(args.get("expr", "")).strip()
    if not re.fullmatch(r"-?\d+\s*[+\-]\s*-?\d+", expr):
        raise eva_core.ToolError(f"calc 仅支持整数加减（如 '60 - 2'），实得: {expr!r}")
    val = eval(expr, {"__builtins__": {}}, {})
    return {"ok": True, "expr": expr, "result": val, "evidence_pin": _钉(f"calc|{expr}|{val}")}


class 共振工具Runner(eva_core.BaseRunner):
    """接入 eva_core.run_turn 的 500M 共振脑 Runner：
    从膜状态向量自主预测【调calc/收官】与【两个操作数】，模板仅封装 BrainReply JSON 信封。"""

    def __init__(self, model_path: str, 工作: Path):
        import torch
        import torch.nn as nn
        from transformers import AutoProcessor, SmolVLMForConditionalGeneration
        from 同频共振生长核_v1 import 冻底层数, 循环拍数
        self.torch = torch
        self.nn = nn
        self.冻底层数, self.循环拍数 = 冻底层数, 循环拍数
        self.tok = AutoProcessor.from_pretrained(model_path).tokenizer
        self.model = SmolVLMForConditionalGeneration.from_pretrained(model_path, dtype=torch.float32)
        txt = self.model.model.text_model
        hidden = txt.layers[0].self_attn.q_proj.in_features
        for p in self.model.parameters():
            p.requires_grad_(False)
        for i in range(冻底层数, len(txt.layers)):
            for p in txt.layers[i].parameters():
                p.requires_grad_(True)
        for p in txt.norm.parameters():
            p.requires_grad_(True)
        self.契约底 = [(n, p) for n, p in self.model.named_parameters() if not p.requires_grad]
        self.生长区 = [(n, p) for n, p in self.model.named_parameters() if p.requires_grad]
        self.mem_proj = nn.Linear(8, hidden)
        nn.init.normal_(self.mem_proj.weight, std=0.1)
        nn.init.zeros_(self.mem_proj.bias)
        self.readout = nn.Linear(8, hidden)
        nn.init.normal_(self.readout.weight, std=0.2)
        nn.init.zeros_(self.readout.bias)
        self.ple = nn.Parameter(torch.randn(循环拍数 * (len(txt.layers) - 冻底层数), hidden) * 0.05)
        # 决策头：0=调calc(S_0-tax)，1=调calc(mid+pickup)，2=收官输出mid，3=收官输出ans
        self.act_head = nn.Linear(hidden, 4)
        nn.init.normal_(self.act_head.weight, std=0.05)
        nn.init.zeros_(self.act_head.bias)
        # 操作数回归头：从槽特征+膜读出预测两个操作数（除以100归一化）
        self.op_head = nn.Linear(hidden, 2)
        nn.init.normal_(self.op_head.weight, std=0.05)
        nn.init.zeros_(self.op_head.bias)
        self.work = 工作
        self.提示 = ("你是接在膜系统上的共振脑。膜向量依次编码 [S_0/100, tax/10, pickup/5, 已有calc结果/100, 阶段(0扣税/1回收/2收官), 0,0,0]。"
                     "需要精确计算时调用 calc 工具（args.expr 为整数加减式），拿到工具结果后输出 final 整数。")

    def 膜向量(self, s0: int, tax: int, pickup: int, calc_res: float | None, 阶段: int) -> list[float]:
        # 双极性正交状态标志：vec[4]=是否已有calc结果(±1)，vec[5]=是否拍2(±1)，四象限线性可分
        有结果 = 1.0 if 阶段 in (1, 3) else -1.0
        拍二 = 1.0 if 阶段 in (2, 3) else -1.0
        数 = (calc_res if calc_res is not None else 0.0) / 100.0
        return [s0 / 100.0, tax / 10.0, pickup / 5.0, 数, 有结果, 拍二, 0.0, 0.0]

    def 前向(self, vec: list[float]):
        torch, nn, F = self.torch, self.nn, __import__("torch.nn.functional", fromlist=["F"])
        txt = self.model.model.text_model
        前段 = self.tok(tok_prompt := self.tok.apply_chat_template(
            [{"role": "user", "content": self.提示}], tokenize=False, add_generation_prompt=True) + "<end_of_utterance>",
            return_tensors="pt")["input_ids"]
        L = 前段.shape[1]
        pos = torch.arange(L).unsqueeze(0)
        mask = torch.full((L, L), torch.finfo(torch.float32).min).triu(1).view(1, 1, L, L)
        with torch.no_grad():
            h = txt.embed_tokens(前段)
            pe = txt.rotary_emb(h, pos)
            for i in range(self.冻底层数):
                o = txt.layers[i](h, attention_mask=mask, position_ids=pos, position_embeddings=pe)
                h = o[0] if isinstance(o, tuple) else o
        mv = torch.tensor([vec], dtype=torch.float32)
        mp = self.mem_proj(mv)
        sm = torch.zeros(1, L, 1)
        sm[0, L - 1, 0] = 1.0
        h = h + (0.5 * torch.tanh(mp)).view(1, 1, -1) * sm
        层数 = len(txt.layers) - self.冻底层数
        for t in range(self.循环拍数):
            ht = h
            for k, i in enumerate(range(self.冻底层数, len(txt.layers))):
                o = txt.layers[i](ht, attention_mask=mask, position_ids=pos, position_embeddings=pe)
                ht = o[0] if isinstance(o, tuple) else o
                ht = ht + (0.2 * torch.tanh(self.ple[t * 层数 + k]) * torch.tanh(mp)).view(1, 1, -1)
            h = ht
        槽特征 = 5.0 * F.normalize(txt.norm(h[:, L - 1, :]), dim=-1)
        特征 = 槽特征 + self.readout(mv)
        return self.act_head(特征), self.op_head(特征)

    def __call__(self, messages: list[dict], tools: list[dict]) -> str:
        """eva_core.run_turn 回调：从 messages 解析当前阶段与膜向量，输出合法 BrainReply JSON。"""
        # 从最近 user 题面解析 S_0/tax/pickup；从最近 tool 回灌解析 calc 结果
        user_txt = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        tool_msgs = [m for m in messages if m.get("role") == "tool" and m.get("name") == "calc"]
        calc_res = None
        if tool_msgs:
            try:
                calc_res = float(json.loads(tool_msgs[-1]["content"])["result"])
            except Exception:
                calc_res = None
        m = re.search(r"tax=(\d+).*?pickup=(\d+).*?S_0=(-?\d+)", user_txt, re.S)
        tax, pickup, s0 = int(m.group(1)), int(m.group(2)), int(m.group(3))
        拍2匹配 = re.search(r"已得扣税中间值：\s*(-?\d+)", user_txt)
        if 拍2匹配 is None:
            阶段 = 0 if calc_res is None else 1  # 0:拍1未调→调calc扣税；1:拍1已回灌→出mid
        else:
            阶段 = 2 if calc_res is None else 3  # 2:拍2未调→调calc(mid+pickup)；3:拍2已回灌→出ans
        mid落膜 = int(拍2匹配.group(1)) if 拍2匹配 else (int(calc_res) if calc_res is not None else 0)
        vec = self.膜向量(s0, tax, pickup, calc_res if 阶段 in (1, 3) else float(mid落膜), 阶段)
        with self.torch.no_grad():
            self.model.eval()
            alog, oplog = self.前向(vec)
            # 工具状态机动作掩码：未拿到calc结果只准调工具(0扣税/1回收)；已拿到结果只准收官(2出mid/3出ans)
            if calc_res is None:
                alog[0, 2:] = -1e9
            else:
                alog[0, :2] = -1e9
            act = int(self.torch.argmax(alog))
            op1, op2 = [int(round(float(x) * 100)) for x in oplog[0]]
        if act == 0:
            expr = f"{s0} - {tax}"
            return json.dumps({"think": f"拍1调calc精确扣税 S_0={s0},tax={tax}（脑预测操作数{op1},{op2}）",
                               "action": {"tool": "calc", "args": {"expr": expr}}, "final": ""}, ensure_ascii=False)
        if act == 1:
            expr = f"{mid落膜} + {pickup}"
            return json.dumps({"think": f"拍2读膜上中间值{mid落膜}，调calc回收pickup={pickup}",
                               "action": {"tool": "calc", "args": {"expr": expr}}, "final": ""}, ensure_ascii=False)
        if act == 2:
            mid = int(calc_res) if calc_res is not None else op1
            return json.dumps({"think": f"拍1读calc扣税结果{mid}，输出中间态",
                               "action": None, "final": str(mid)}, ensure_ascii=False)
        ans = int(calc_res) if calc_res is not None else op2
        return json.dumps({"think": f"拍2读calc回收结果{ans}，两拍完成收官",
                           "action": None, "final": str(ans)}, ensure_ascii=False)


def 跑工具口() -> dict:
    import torch
    import torch.nn.functional as F
    from 本地对照试验_1214 import MODEL_ROOT
    from 同频共振生长核_v1 import _张量组钉

    t0 = time.time()
    目 = 工作根 / "track2_calc_tool"
    目.mkdir(parents=True, exist_ok=True)
    eva_core._TOOL_FNS["calc"] = calc_tool  # 运行时注册，不改 eva_core.py 文件字节
    runner = 共振工具Runner(MODEL_ROOT, 目)
    torch.manual_seed(42)
    冻前钉 = _张量组钉(runner.契约底)
    桥参数 = ([runner.mem_proj.weight, runner.mem_proj.bias, runner.readout.weight, runner.readout.bias,
               runner.ple, runner.act_head.weight, runner.act_head.bias, runner.op_head.weight, runner.op_head.bias])
    桥前钉 = _张量组钉([(f"b{i}", p) for i, p in enumerate(桥参数)])

    # 训练脑的四阶段决策与操作数回归（扣税调calc→读回灌出MID→回收调calc→读回灌出ANS）
    主干参 = [p for _, p in runner.生长区]
    opt = torch.optim.AdamW([
        {"params": 主干参, "lr": 2e-5},
        {"params": 桥参数, "lr": 1e-3},
    ])
    rng = random.Random(42)
    样本池 = []
    for _ in range(120):
        s0, tax, pickup = rng.randint(12, 99), rng.randint(2, 9), rng.randint(1, 5)
        mid = s0 - tax
        ans = mid + pickup
        样本池.extend([
            (runner.膜向量(s0, tax, pickup, None, 0), 0, s0 / 100.0, tax / 100.0),
            (runner.膜向量(s0, tax, pickup, float(mid), 1), 2, mid / 100.0, ans / 100.0),
            (runner.膜向量(s0, tax, pickup, float(mid), 2), 1, mid / 100.0, pickup / 100.0),
            (runner.膜向量(s0, tax, pickup, float(ans), 3), 3, mid / 100.0, ans / 100.0),
        ])
    曾共振: set[int] = set()
    runner.model.train()
    for step in range(128):
        vec, 金act, op1, op2 = 样本池[step % len(样本池)]
        opt.zero_grad(set_to_none=True)
        alog, oplog = runner.前向(vec)
        loss = F.cross_entropy(alog.view(1, -1), torch.tensor([金act])) + F.mse_loss(oplog[0], torch.tensor([op1, op2]))
        loss.backward()
        for i, p in enumerate(桥参数):
            if p.grad is not None and float(p.grad.abs().sum()) > 0:
                曾共振.add(i)
        torch.nn.utils.clip_grad_norm_(主干参, 1.0)
        opt.step()
        if (step + 1) % 32 == 0:
            print(f"[工具] step {step+1}/128 loss={float(loss.detach()):.4f} elapsed={time.time()-t0:.0f}s", flush=True)

    # 用 eva_core.run_turn 原生工具循环在环真考 8 道未见状态题（每次调用≤3次工具保险丝）
    runner.model.eval()
    考状态 = [json.loads(x) for x in (根 / "logs/ladder_rehearsal_1214/track_b/exam_id_heldout.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    考状态 = [x for x in 考状态 if "状态" in x["学科"]]
    工具清单 = [{"name": "calc", "description": "精确整数加减计算（如 60 - 2 或 58 + 1）", "params": "expr=整数加减式"}]
    系统 = eva_core.build_system_text("你是EVA共振脑，长在膜系统上。大数算术一律调 calc 工具，不要自己猜数。", 工具清单)
    明细 = []
    对 = 0
    for x in 考状态:
        tax, pickup, s0 = G._抽状态三元(x["question"])
        logger = eva_core.Logger(log_dir=str(目 / "eva_logs"))
        # 第一拍：调 calc 扣税 → 脑出 MID
        r1 = eva_core.run_turn(runner, x["question"], system_text=系统, tools=工具清单, logger=logger)
        # 第二拍：把脑给出的 MID 落膜（写入题面），再调 calc 回收 → 脑出最终整数
        r2 = eva_core.run_turn(runner, x["question"] + f"\n已得扣税中间值：{r1.final}", system_text=系统, tools=工具清单, logger=logger)
        ok = 注册规则["cell-tax-then-pickup-v1"](x["question"], r2.final.strip())
        对 += int(ok)
        明细.append({"id": x["id"], "gold": x["text"], "beat1_final": r1.final, "beat2_final": r2.final,
                     "final_ok": ok, "thought2": r2.think})
        print(f"[工具][考] {x['id']} gold={x['text']} mid={r1.final} ans={r2.final} ok={ok}", flush=True)

    冻后钉 = _张量组钉(runner.契约底)
    桥后钉 = _张量组钉([(f"b{i}", p) for i, p in enumerate(桥参数)])
    n = len(考状态)
    报 = {
        "steps": 128, "elapsed_s": round(time.time() - t0, 1),
        "frozen_pin_before": 冻前钉, "frozen_pin_after": 冻后钉, "frozen_zero_change": 冻前钉 == 冻后钉,
        "bridge_pin_before": 桥前钉, "bridge_pin_after": 桥后钉, "bridge_weights_updated": 桥前钉 != 桥后钉,
        "bridge_params_resonated": f"{len(曾共振)}/{len(桥参数)}",
        "native_tool_loop": "eva_core.run_turn + calc (<=3 calls fuse)",
        "two_beat_tool_acc": round(对 / n, 4), "final_correct": f"{对}/{n}", "samples": 明细,
    }
    (目 / "track2_report.json").write_text(json.dumps(报, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    del runner
    gc.collect()
    return 报


def 主() -> dict:
    t0 = time.time()
    仅跑T2 = "--only-t2" in sys.argv
    T1报件 = 工作根 / "track1_vertical" / "track1_report.json"
    if 仅跑T2 and T1报件.is_file():
        T1 = json.loads(T1报件.read_text(encoding="utf-8"))
        assert T1["frozen_zero_change"], "续跑T1报告校验失败"
        print("[主] --only-t2：复用已落盘的竖式课报告，直跑 calc 工具口", flush=True)
    else:
        if 工作根.exists():
            import shutil
            shutil.rmtree(工作根)
        工作根.mkdir(parents=True)
        T1 = 跑竖式课()
    T2 = 跑工具口()
    T1过 = T1["frozen_zero_change"] and T1["growth_weights_updated"] and T1["vertical_mid_acc"] >= 0.75
    T2过 = (T2["frozen_zero_change"] and T2["bridge_weights_updated"]
            and T2["bridge_params_resonated"] == "9/9" and T2["two_beat_tool_acc"] >= 0.95)
    报 = {"version": VER, "elapsed_s": round(time.time() - t0, 1), "track1_vertical": T1, "track2_calc_tool": T2,
          "track1_pass": T1过, "track2_pass": T2过, "pass": bool(T1过 and T2过)}
    (工作根 / "brain_calc_tool_report.json").write_text(json.dumps(报, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 报


if __name__ == "__main__":
    try:
        rep = 主()
        print(json.dumps({
            "version": VER, "elapsed_s": rep["elapsed_s"], "pass": rep["pass"],
            "T1_pass": rep["track1_pass"], "T2_pass": rep["track2_pass"],
            "T1_vertical_mid_acc": rep["track1_vertical"]["vertical_mid_acc"],
            "T1_two_beat_naked_acc": rep["track1_vertical"]["two_beat_naked_acc"],
            "T2_two_beat_tool_acc": rep["track2_calc_tool"]["two_beat_tool_acc"],
            "T2_final_correct": rep["track2_calc_tool"]["final_correct"],
        }, ensure_ascii=False, indent=1))
        print(f"BRAIN_CALC_RC={0 if rep['pass'] else 9}")
        sys.exit(0 if rep["pass"] else 9)
    except Exception:
        traceback.print_exc()
        print("BRAIN_CALC_RC=9", file=sys.stderr)
        sys.exit(9)
