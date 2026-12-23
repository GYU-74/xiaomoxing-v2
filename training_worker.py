# -*- coding: utf-8 -*-
"""由 local_training.py 启动的真实 Transformers/PEFT 训练进程。

只支持文本因果语言模型（AutoModelForCausalLM），不声称训练视觉/音频编码器。
进度写入 status.json；停止请求在 step 边界生效。
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import re
import sys
import time
import traceback
from pathlib import Path


def atomic_json(path, data):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def emit(run, **fields):
    data = {"ts": time.time(), **fields}
    atomic_json(Path(run) / "status.json", data)
    print(json.dumps(data, ensure_ascii=False), flush=True)


def load_jsonl(path):
    rows = []
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def prompt_and_answer(example):
    if isinstance(example.get("messages"), list):
        messages = example["messages"]
        prompt_messages = []
        answer = ""
        for msg in messages:
            if msg["role"] == "assistant" and not answer:
                answer = msg["content"]
                break
            prompt_messages.append(msg)
        return prompt_messages, answer
    prompt = str(example.get("instruction") or "")
    extra = str(example.get("input") or "")
    if extra:
        prompt += "\n\n补充资料：\n" + extra
    return prompt, str(example.get("output") or "")


def encode_example(example, tokenizer, max_length):
    prompt, answer = prompt_and_answer(example)
    if isinstance(prompt, list):
        try:
            prompt_text = tokenizer.apply_chat_template(
                prompt, tokenize=False, add_generation_prompt=True)
        except Exception:
            prompt_text = "\n".join(
                f"{m['role']}: {m['content']}" for m in prompt) + "\nassistant:"
    else:
        prompt_text = "以下是用户问题，请给出准确回答。\n\n" + prompt + "\n\n回答："
    answer_text = answer + (tokenizer.eos_token or "")
    prompt_ids = tokenizer(prompt_text, add_special_tokens=True, truncation=True,
                           max_length=max_length)["input_ids"]
    answer_ids = tokenizer(answer_text, add_special_tokens=False, truncation=True,
                           max_length=max_length)["input_ids"]
    # 至少保留一部分答案，避免长问题把训练目标全部截掉。
    if len(answer_ids) < 2:
        return None
    room = max(2, max_length - min(len(answer_ids), max_length // 2))
    prompt_ids = prompt_ids[-room:]
    answer_ids = answer_ids[:max_length - len(prompt_ids)]
    if len(answer_ids) < 2:
        return None
    input_ids = prompt_ids + answer_ids
    labels = [-100] * len(prompt_ids) + answer_ids
    return {"input_ids": input_ids, "labels": labels,
            "attention_mask": [1] * len(input_ids)}


class CausalLMCollator:
    """按批次动态补齐 input_ids / labels；labels 的 padding 不参与 loss。"""

    def __init__(self, pad_token_id):
        self.pad_token_id = int(pad_token_id or 0)

    def __call__(self, features):
        import torch
        width = max(len(item["input_ids"]) for item in features)
        input_ids, labels, attention = [], [], []
        for item in features:
            ids = list(item["input_ids"])
            target = list(item["labels"])
            pad = width - len(ids)
            input_ids.append(ids + [self.pad_token_id] * pad)
            labels.append(target + [-100] * pad)
            attention.append([1] * len(ids) + [0] * pad)
        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
            "attention_mask": torch.tensor(attention, dtype=torch.long),
        }


def main_train(config_path):
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
    run = Path(config_path).parent
    emit(run, state="loading", progress=1, message="正在导入 PyTorch / Transformers / PEFT")
    try:
        import torch
        from datasets import Dataset
        from peft import LoraConfig, TaskType, get_peft_model, prepare_model_for_kbit_training
        from transformers import (AutoModelForCausalLM, AutoTokenizer,
                                  Trainer, TrainingArguments, TrainerCallback)
    except Exception as exc:
        emit(run, state="failed", progress=0,
             message="训练依赖不可用：" + type(exc).__name__ + ": " + str(exc),
             missing_dependency=True)
        return 2

    emit(run, state="loading", progress=3,
         message=f"PyTorch {getattr(torch, '__version__', '')}；正在加载 tokenizer")
    model_id = str(cfg["base_model"])
    tokenizer = AutoTokenizer.from_pretrained(model_id, trust_remote_code=False)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token or tokenizer.unk_token
    if tokenizer.padding_side != "right":
        tokenizer.padding_side = "right"

    train_rows = load_jsonl(Path(cfg["dataset"]) / "train.jsonl")
    valid_path = Path(cfg["dataset"]) / "valid.jsonl"
    valid_rows = load_jsonl(valid_path) if valid_path.is_file() else []
    encoded_train = [x for x in (encode_example(row, tokenizer, int(cfg["max_length"]))
                                 for row in train_rows) if x]
    encoded_valid = [x for x in (encode_example(row, tokenizer, int(cfg["max_length"]))
                                 for row in valid_rows) if x]
    if not encoded_train:
        emit(run, state="failed", message="没有可编码的训练样本；请检查 max_length 和问答内容")
        return 2
    train_ds = Dataset.from_list(encoded_train)
    valid_ds = Dataset.from_list(encoded_valid) if encoded_valid else None

    emit(run, state="loading", progress=6, message="正在加载底座模型（首次可能需要下载）")
    model_kwargs = {"trust_remote_code": False}
    use_cuda = torch.cuda.is_available()
    if use_cuda:
        try:
            model_kwargs["torch_dtype"] = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        except Exception:
            model_kwargs["torch_dtype"] = torch.float16
    else:
        model_kwargs["torch_dtype"] = torch.float32
    if cfg.get("use_4bit"):
        if not use_cuda:
            emit(run, state="failed", message="4bit QLoRA 需要 CUDA GPU 和 bitsandbytes；纯 CPU 请关闭 4bit")
            return 2
        from transformers import BitsAndBytesConfig
        model_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=model_kwargs["torch_dtype"],
            bnb_4bit_use_double_quant=True)
        model_kwargs["device_map"] = "auto"
    model = AutoModelForCausalLM.from_pretrained(model_id, **model_kwargs)
    model.config.use_cache = False
    if cfg.get("use_4bit"):
        model = prepare_model_for_kbit_training(model)
    try:
        model.gradient_checkpointing_enable()
    except Exception:
        pass
    lora = LoraConfig(
        task_type=TaskType.CAUSAL_LM, r=int(cfg["lora_r"]),
        lora_alpha=int(cfg["lora_alpha"]), lora_dropout=float(cfg["lora_dropout"]),
        target_modules="all-linear", bias="none")
    model = get_peft_model(model, lora)
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    emit(run, state="ready", progress=8,
         message=f"可训练参数 {trainable:,} / {total:,}；开始训练",
         trainable_parameters=trainable, total_parameters=total,
         train_samples=len(train_ds), valid_samples=len(valid_ds or []),
         device="cuda" if use_cuda else "cpu")

    args_kwargs = dict(
        output_dir=str(run / "checkpoints"), overwrite_output_dir=True,
        num_train_epochs=float(cfg["epochs"]), max_steps=int(cfg.get("max_steps", -1)),
        per_device_train_batch_size=int(cfg["batch_size"]),
        gradient_accumulation_steps=int(cfg["gradient_accumulation"]),
        learning_rate=float(cfg["learning_rate"]), warmup_ratio=0.03,
        logging_steps=1, save_strategy="no", report_to=[],
        remove_unused_columns=False, seed=int(cfg.get("seed", 42)),
        fp16=bool(use_cuda and model_kwargs.get("torch_dtype") == torch.float16),
        bf16=bool(use_cuda and model_kwargs.get("torch_dtype") == torch.bfloat16),
        dataloader_num_workers=0, disable_tqdm=True,
        gradient_checkpointing=True, optim="adamw_torch",
    )
    # 不同 Transformers 版本的评估参数名不同；只在支持时传入。
    import inspect
    signature = inspect.signature(TrainingArguments.__init__).parameters
    eval_key = "eval_strategy" if "eval_strategy" in signature else "evaluation_strategy"
    if valid_ds is not None:
        args_kwargs[eval_key] = "epoch"
    else:
        args_kwargs[eval_key] = "no"
    args = TrainingArguments(**args_kwargs)

    class ProgressCallback(TrainerCallback):
        def __init__(self):
            self.last_step = -1
            self.stop_requested = False

        def on_train_begin(self, _args, state, control, **_kwargs):
            total_steps = int(state.max_steps or 0)
            emit(run, state="training", progress=10, step=0, total_steps=total_steps,
                 message=f"训练中：0/{total_steps or '?'} step")
            if (run / "stop.requested").exists():
                self.stop_requested = True
                control.should_training_stop = True
            return control

        def on_log(self, _args, state, _control, logs=None, **_kwargs):
            logs = logs or {}
            step = int(state.global_step or 0)
            total_steps = max(1, int(state.max_steps or 1))
            progress = min(94, 10 + int(84 * step / total_steps))
            loss = logs.get("loss")
            eval_loss = logs.get("eval_loss")
            emit(run, state="training", progress=progress, step=step,
                 total_steps=int(state.max_steps or 0), loss=loss, eval_loss=eval_loss,
                 epoch=state.epoch,
                 message=(f"训练中：{step}/{state.max_steps or '?'} step"
                          + (f" · loss {float(loss):.4f}" if isinstance(loss, (int, float)) else "")
                          + (f" · eval_loss {float(eval_loss):.4f}" if isinstance(eval_loss, (int, float)) else "")))

        def on_step_end(self, _args, state, control, **_kwargs):
            if (run / "stop.requested").exists():
                self.stop_requested = True
                emit(run, state="stopping", progress=50,
                     step=int(state.global_step or 0), message="收到停止请求，在当前 step 后保存")
                control.should_training_stop = True
            return control

    progress_callback = ProgressCallback()
    trainer = Trainer(model=model, args=args, train_dataset=train_ds,
                      eval_dataset=valid_ds, callbacks=[progress_callback],
                      data_collator=CausalLMCollator(tokenizer.pad_token_id))
    result = trainer.train()
    stopped = progress_callback.stop_requested
    adapter = run / "adapter"
    adapter.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(adapter), safe_serialization=True)
    tokenizer.save_pretrained(str(adapter))
    metrics = {}
    try:
        metrics = result.metrics or {}
        trainer.save_metrics("train", metrics)
    except Exception:
        pass
    emit(run, state="stopped" if stopped else "trained", progress=100,
         message=("已停止并保存当前 adapter；可执行加载测试" if stopped
                  else "训练完成，adapter 已保存；请执行加载测试"),
         adapter=str(adapter), metrics=metrics,
         loss=metrics.get("train_loss"), step=int(trainer.state.global_step or 0),
         total_steps=int(trainer.state.max_steps or 0))
    return 0


def load_test(run, prompt="用一句话说明你已经完成一次本地训练加载测试。"):
    run = Path(run)
    cfg = json.loads((run / "run_config.json").read_text(encoding="utf-8"))
    adapter = run / "adapter"
    if not adapter.is_dir():
        emit(run, state="load_failed", message="adapter 目录不存在")
        return 2
    emit(run, state="loading_test", progress=2, message="重新加载底座与 adapter")
    try:
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(str(adapter), trust_remote_code=False)
        base = AutoModelForCausalLM.from_pretrained(
            cfg["base_model"], trust_remote_code=False,
            torch_dtype=torch.float32 if not torch.cuda.is_available() else "auto")
        model = PeftModel.from_pretrained(base, str(adapter))
        model.eval()
        messages = [{"role": "user", "content": prompt[:6000]}]
        try:
            text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        except Exception:
            text = "用户：" + prompt + "\n回答："
        model_config = getattr(model, "config", None)
        max_positions = int(
            getattr(model_config, "max_position_embeddings", 0)
            or getattr(model_config, "n_positions", 0)
            or 2048)
        # 同时给输入和即将生成的 token 留位置；不能只按训练 max_length 截断。
        input_budget = max(1, min(1024, max_positions - 8,
                                  int(cfg.get("max_length", 512))))
        old_truncation_side = getattr(tokenizer, "truncation_side", "right")
        tokenizer.truncation_side = "left"
        inputs = tokenizer(text, return_tensors="pt", truncation=True,
                           max_length=input_budget)
        tokenizer.truncation_side = old_truncation_side
        new_token_budget = max(1, min(48, max_positions - inputs["input_ids"].shape[1] - 1))
        if torch.cuda.is_available():
            model = model.cuda()
            inputs = {k: v.cuda() for k, v in inputs.items()}
        with torch.no_grad():
            output = model.generate(**inputs, max_new_tokens=new_token_budget, do_sample=False,
                                    pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id)
        new_ids = output[0][inputs["input_ids"].shape[1]:]
        answer = tokenizer.decode(new_ids, skip_special_tokens=True).strip()
        result = {"ok": True, "prompt": prompt, "answer": answer,
                  "base_model": cfg["base_model"], "adapter": str(adapter),
                  "time": time.strftime("%Y-%m-%d %H:%M:%S")}
        (run / "load_test.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
        emit(run, state="load_ok", progress=100, message="底座 + adapter 重新加载并生成成功",
             test_answer=answer[:1000])
        return 0
    except Exception as exc:
        result = {"ok": False, "error": type(exc).__name__ + ": " + str(exc),
                  "traceback": traceback.format_exc()[-6000:]}
        (run / "load_test.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
        emit(run, state="load_failed", message=result["error"][:1500])
        return 2


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    parser.add_argument("--load-test")
    parser.add_argument("--prompt", default="用一句话说明你已经完成一次本地训练加载测试。")
    args = parser.parse_args()
    try:
        if args.load_test:
            return load_test(args.load_test, args.prompt)
        if not args.config:
            parser.error("需要 --config 或 --load-test")
        return main_train(args.config)
    except Exception as exc:
        run = Path(args.load_test or args.config).parent if (args.load_test or args.config) else Path.cwd()
        detail = traceback.format_exc()[-8000:]
        print(detail, file=sys.stderr, flush=True)
        try:
            emit(run, state="failed", progress=0,
                 message=type(exc).__name__ + ": " + str(exc)[:1800],
                 traceback=detail)
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
