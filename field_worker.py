# -*- coding: utf-8 -*-
"""在训练 Python 中执行 LoRA 实战题；由 field_runner 以独立进程启动。

请求/结果均为 JSON。只加载本地底座与 safetensors adapter，trust_remote_code=False。
不联网、不执行任务文本、不调用 shell；generate 使用贪心解码便于复现。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path


def emit(payload):
    print("FIELD " + json.dumps(payload, ensure_ascii=False), flush=True)


def prompt_text(tokenizer, instruction):
    messages = [{"role": "system", "content": "你是小模型实战成员。请准确回答；不知道就说明，不要编造。"},
                {"role": "user", "content": instruction}]
    try:
        if getattr(tokenizer, "chat_template", None):
            return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    except Exception:
        pass
    return "以下是用户问题，请给出准确回答。\n\n" + instruction + "\n\n回答："


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    request = json.loads(Path(args.request).read_text(encoding="utf-8"))
    output_path = Path(args.output)
    results = []
    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        from peft import PeftModel

        base = request["base_model"]
        adapter = request["adapter"]
        if not Path(adapter, "adapter_model.safetensors").is_file():
            raise ValueError("只允许 safetensors adapter，拒绝可能含可执行 pickle 的 .bin")
        emit({"state": "loading", "message": "加载 tokenizer", "progress": 2})
        tokenizer = AutoTokenizer.from_pretrained(base, trust_remote_code=False)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token or tokenizer.unk_token
        tokenizer.padding_side = "left"
        dtype = torch.float16 if torch.cuda.is_available() else torch.float32
        emit({"state": "loading", "message": "加载底座模型", "progress": 8})
        model = AutoModelForCausalLM.from_pretrained(
            base, trust_remote_code=False, torch_dtype=dtype,
            device_map="auto" if torch.cuda.is_available() else None)
        emit({"state": "loading", "message": "加载训练 adapter", "progress": 15})
        model = PeftModel.from_pretrained(model, adapter)
        model.eval()
        if not torch.cuda.is_available():
            model.to("cpu")
        max_new = max(32, min(1024, int(request.get("max_new_tokens") or 512)))
        for index, task in enumerate(request["tasks"]):
            stop_file = request.get("stop_file")
            if stop_file and Path(stop_file).is_file():
                raise InterruptedError("用户停止验收")
            started = time.time()
            emit({"state": "running", "index": index, "task_id": task["id"],
                  "progress": 20 + int(75 * index / max(1, len(request["tasks"])))})
            try:
                text = prompt_text(tokenizer, task["instruction"])
                inputs = tokenizer(text, return_tensors="pt", truncation=True,
                                   max_length=min(4096, int(request.get("max_length") or 1024)))
                device = next(model.parameters()).device
                inputs = {k: v.to(device) for k, v in inputs.items()}
                with torch.inference_mode():
                    generated = model.generate(
                        **inputs, max_new_tokens=max_new, do_sample=False,
                        num_beams=1, pad_token_id=tokenizer.pad_token_id,
                        eos_token_id=tokenizer.eos_token_id)
                new_tokens = generated[0][inputs["input_ids"].shape[1]:]
                answer = tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
                results.append({"task_id": task["id"], "response": answer[:60000],
                                "error": "", "started_at": started, "tool_events": []})
            except Exception as exc:
                results.append({"task_id": task["id"], "response": "",
                                "error": type(exc).__name__ + ": " + str(exc)[:2000],
                                "started_at": started, "tool_events": []})
            output_path.write_text(json.dumps({"results": results}, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
        emit({"state": "completed", "count": len(results), "progress": 100})
        return 0
    except Exception as exc:
        traceback.print_exc()
        if not results:
            results = [{"task_id": t["id"], "response": "",
                        "error": type(exc).__name__ + ": " + str(exc)[:3000],
                        "started_at": time.time(), "tool_events": []}
                       for t in request.get("tasks", [])]
        output_path.write_text(json.dumps({"results": results, "fatal": str(exc)},
                                          ensure_ascii=False, indent=2), encoding="utf-8")
        emit({"state": "failed", "message": str(exc)[:1000]})
        return 2


if __name__ == "__main__":
    sys.exit(main())
