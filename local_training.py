# -*- coding: utf-8 -*-
"""本地 LoRA/SFT 数据、环境与进程管理（不依赖 torch 即可导入）。

训练在独立 Python 环境中运行 training_worker.py；Qt 只负责选择、展示和停止。
这里的“训练”是真实的外部 transformers + peft 反向传播，不是纯局部 EVA 主链，也不写回唯一记忆账。
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import runtime_paths

DATA_DIR_NAME = "模型训练"
DATASET_DIR_NAME = "数据集"
RUNS_DIR_NAME = "训练运行"
DEFAULT_SETTINGS = {
    "python": "", "base_model": "", "output_name": "",
    "epochs": 1.0, "learning_rate": 0.0002, "batch_size": 1,
    "gradient_accumulation": 8, "max_length": 512, "lora_r": 8,
    "lora_alpha": 16, "lora_dropout": 0.05, "seed": 42, "hf_endpoint": "",
    "use_4bit": False,
}


def training_dir() -> Path:
    path = Path(runtime_paths.data_dir()) / DATA_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def datasets_dir() -> Path:
    path = training_dir() / DATASET_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def runs_dir() -> Path:
    path = training_dir() / RUNS_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def worker_path() -> Path:
    return runtime_paths.helper_path("training_worker.py")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _clean_text(value, limit=120000) -> str:
    if value is None:
        return ""
    if not isinstance(value, (str, int, float)):
        raise ValueError("字段必须是文本")
    return str(value).strip()[:limit]


def normalize_example(item, line_no=0):
    """返回 {instruction,input,output,messages?}；不静默接受空答案。"""
    if not isinstance(item, dict):
        raise ValueError(f"第 {line_no} 行不是 JSON 对象")
    if isinstance(item.get("messages"), list):
        messages = []
        for msg in item["messages"]:
            if not isinstance(msg, dict) or msg.get("role") not in ("system", "user", "assistant"):
                raise ValueError(f"第 {line_no} 行 messages 含无效角色")
            content = _clean_text(msg.get("content"))
            if not content:
                raise ValueError(f"第 {line_no} 行消息内容为空")
            messages.append({"role": msg["role"], "content": content})
        if not any(m["role"] == "user" for m in messages) or not any(
                m["role"] == "assistant" for m in messages):
            raise ValueError(f"第 {line_no} 行 messages 至少需要 user 和 assistant")
        return {"messages": messages}
    instruction = _clean_text(item.get("instruction") or item.get("prompt") or item.get("问题"))
    extra = _clean_text(item.get("input") or item.get("context") or item.get("资料"))
    output = _clean_text(item.get("output") or item.get("response") or item.get("answer")
                         or item.get("回答") or item.get("target"))
    if not output:
        raise ValueError(f"第 {line_no} 行缺少 output/answer/回答")
    if not instruction and not extra:
        raise ValueError(f"第 {line_no} 行缺少 instruction/input 问题")
    return {"instruction": instruction or "根据补充资料回答", "input": extra, "output": output}


def read_dataset(path):
    """读取 JSONL/JSON 数组/CSV/TXT；TXT 用空行或“问：/答：”分段。"""
    path = Path(path)
    raw = path.read_bytes()
    if len(raw) > 128 * 1024 * 1024:
        raise ValueError("单个训练文件超过 128 MiB，请先拆分")
    if path.suffix.lower() == ".docx":
        from chat_attachments import read_text_file
        text = read_text_file(path)
        return _text_examples(text)
    for encoding in ("utf-8-sig", "gb18030", "utf-16"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("无法按 UTF-8、GB18030 或 UTF-16 解码")
    suffix = path.suffix.lower()
    if suffix in (".jsonl", ".ndjson"):
        rows = []
        for i, line in enumerate(text.splitlines(), 1):
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"第 {i} 行 JSON 无效：{exc.msg}") from exc
        return rows
    if suffix == ".json":
        value = json.loads(text)
        if isinstance(value, dict):
            value = value.get("examples") or value.get("data") or value.get("samples")
        if not isinstance(value, list):
            raise ValueError("JSON 根必须是数组，或包含 examples/data 数组")
        return value
    if suffix == ".csv":
        return list(csv.DictReader(text.splitlines()))
    return _text_examples(text)


def _text_examples(text):
    """纯文本：优先“问：…答：…”，否则空行分隔的问答对。"""
    pattern = re.compile(r"(?:^|\n)\s*(?:问|问题|Q|User)\s*[:：]\s*", re.I)
    matches = list(pattern.finditer(text))
    rows = []
    if matches:
        answer_re = re.compile(r"(?:^|\n)\s*(?:答|回答|A|Assistant)\s*[:：]\s*", re.I)
        for i, match in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            block = text[match.end():end].strip()
            answer = answer_re.search(block)
            if answer:
                question = block[:answer.start()].strip()
                output = block[answer.end():].strip()
                if question and output:
                    rows.append({"instruction": question, "output": output})
    if rows:
        return rows
    chunks = [c.strip() for c in re.split(r"\n\s*\n", text) if c.strip()]
    for i in range(0, len(chunks) - 1, 2):
        rows.append({"instruction": chunks[i], "output": chunks[i + 1]})
    if not rows:
        raise ValueError("TXT 未能识别问答；请使用“问：… 答：…”或空行分隔的成对段落")
    return rows


def import_dataset(path, name=None, eval_ratio=0.05, seed=42):
    """校验、去重并保存 train.jsonl/valid.jsonl/manifest.json。"""
    source = Path(path)
    raw_rows = read_dataset(source)
    if not raw_rows:
        raise ValueError("数据文件为空")
    clean = []
    errors = []
    seen = set()
    duplicates = 0
    for i, row in enumerate(raw_rows, 1):
        try:
            item = normalize_example(row, i)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        key = _sha256_bytes(json.dumps(item, ensure_ascii=False, sort_keys=True).encode())
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        item["_sha16"] = key[:16]
        clean.append(item)
    if not clean:
        raise ValueError("没有有效样本：" + "；".join(errors[:5]))
    # 固定种子的确定性洗牌，避免每次导入训练/验证集漂移。
    import random
    random.Random(int(seed)).shuffle(clean)
    valid_count = int(len(clean) * max(0.0, min(float(eval_ratio), 0.3)))
    if len(clean) >= 20:
        valid_count = max(1, valid_count)
    valid = clean[:valid_count]
    train = clean[valid_count:]
    if not train:
        train, valid = clean, []
    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", name or source.stem).strip("_")[:60]
    target = datasets_dir() / f"{safe}_{stamp}_{secrets.token_hex(2)}"
    target.mkdir(parents=True, exist_ok=False)
    for filename, rows in (("train.jsonl", train), ("valid.jsonl", valid)):
        with (target / filename).open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    manifest = {
        "name": safe, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source_name": source.name, "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "total": len(clean), "train": len(train), "valid": len(valid),
        "duplicates": duplicates, "invalid": len(errors), "errors": errors[:50],
        "format": "alpaca/messages", "seed": int(seed),
        "train_sha256": _sha256_bytes((target / "train.jsonl").read_bytes()),
        "valid_sha256": _sha256_bytes((target / "valid.jsonl").read_bytes()),
        "note": "仅保存用户导入样本；不含 API Key。训练不会自动修改分子链库。",
    }
    (target / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"path": str(target), **manifest}


def list_datasets():
    result = []
    for path in sorted(datasets_dir().iterdir(), reverse=True):
        manifest = path / "manifest.json"
        if not manifest.is_file():
            continue
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["path"] = str(path)
            result.append(data)
        except (OSError, ValueError):
            continue
    return result


def list_runs():
    result = []
    for path in sorted(runs_dir().iterdir(), reverse=True):
        if not path.is_dir():
            continue
        run = {"path": str(path), "name": path.name}
        config = path / "run_config.json"
        if config.is_file():
            try:
                run.update(json.loads(config.read_text(encoding="utf-8")))
            except ValueError:
                pass
        status = path / "status.json"
        if status.is_file():
            try:
                run.update(json.loads(status.read_text(encoding="utf-8")))
            except ValueError:
                pass
        run["adapter"] = str(path / "adapter") if (path / "adapter").is_dir() else ""
        result.append(run)
    return result


def resolve_python(explicit=""):
    explicit = str(explicit or "").strip()
    if explicit:
        path = Path(explicit).expanduser()
        if path.is_dir():
            path = path / ("python.exe" if os.name == "nt" else "bin/python")
        if not path.is_file():
            raise ValueError(f"训练 Python 不存在：{path}")
        if path.name.lower() == "pythonw.exe":
            console = path.with_name("python.exe")
            if console.is_file():
                path = console
        # 不能 resolve 符号链接：venv/bin/python 指向系统解释器，
        # 解析后会丢失 pyvenv.cfg，从而错误地使用系统 site-packages。
        return str(path.absolute())
    # 优先当前解释器；冻结 GUI 的 sys.executable 不是 Python，不能用于训练。
    if not getattr(sys, "frozen", False) and Path(sys.executable).name.lower().startswith("python"):
        current = Path(sys.executable)
        if current.name.lower() == "pythonw.exe":
            console = current.with_name("python.exe")
            if console.is_file():
                current = console
        return str(current)
    candidates = []
    if os.name == "nt":
        candidates.append(Path(runtime_paths.resource_dir()) / "python" / "python.exe")
    for name in ("python", "python3", "python3.12", "python3.11", "python3.10"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    for path in candidates:
        if path and path.is_file():
            return str(path)
    raise ValueError("未找到训练 Python；请选择已安装 PyTorch/Transformers 的 python.exe")


def environment(python_path=""):
    """在目标解释器中检查依赖，绝不导入 GUI 自带运行时的假阳性。"""
    try:
        executable = resolve_python(python_path)
    except ValueError as exc:
        return {"ok": False, "python": "", "error": str(exc), "packages": {}}
    code = (
        "import json,importlib.util,sys,platform;"
        "mods=['torch','transformers','peft','datasets','accelerate','safetensors'];"
        "out={};\n"
        "for m in mods:\n"
        " s=importlib.util.find_spec(m);v='';\n"
        " if s:\n"
        "  try:\n"
        "   mod=__import__(m);v=getattr(mod,'__version__','')\n"
        "  except Exception as e:v='IMPORT_ERROR:'+type(e).__name__\n"
        " out[m]=v or bool(s);\n"
        "print(json.dumps({'python':sys.executable,'version':platform.python_version(),"
        "'packages':out},ensure_ascii=False))"
    )
    try:
        proc = subprocess.run([executable, "-c", code], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=45)
        lines = [x for x in proc.stdout.splitlines() if x.strip().startswith("{")]
        data = json.loads(lines[-1]) if lines else {}
        if proc.returncode:
            data["error"] = (proc.stderr or proc.stdout)[-1800:]
        packages = data.get("packages", {})
        missing = [name for name in ("torch", "transformers", "peft", "datasets", "accelerate")
                   if not packages.get(name) or str(packages.get(name)).startswith("IMPORT_ERROR")]
        data.update(ok=proc.returncode == 0 and not missing, missing=missing)
        if missing:
            data["error"] = "缺少或无法导入：" + "、".join(missing)
        data["install_hint"] = (
            "CPU 测试：先安装 PyTorch CPU 版，再 pip install transformers peft accelerate safetensors。"
            "NVIDIA 显卡请按 PyTorch 官网选择匹配 CUDA 的版本；不要把训练依赖装进聊天精简包后直接认为可用。")
        return data
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        return {"ok": False, "python": executable, "error": str(exc), "packages": {}}


def validate_options(options):
    cfg = dict(DEFAULT_SETTINGS)
    cfg.update({k: options.get(k, v) for k, v in cfg.items()})
    if not str(cfg["base_model"]).strip():
        raise ValueError("请填写本地底座模型目录，或 Hugging Face 模型 ID（需首次联网下载）")
    for key, minimum, maximum in (
            ("epochs", 0.01, 100), ("learning_rate", 1e-7, 0.1),
            ("batch_size", 1, 64), ("gradient_accumulation", 1, 256),
            ("max_length", 64, 8192), ("lora_r", 1, 256),
            ("lora_alpha", 1, 512), ("lora_dropout", 0, 0.8)):
        try:
            cfg[key] = float(cfg[key]) if key in ("epochs", "learning_rate", "lora_dropout") else int(cfg[key])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key} 参数无效") from exc
        if not minimum <= cfg[key] <= maximum:
            raise ValueError(f"{key} 必须在 {minimum}–{maximum} 之间")
    return cfg


def create_run(dataset_path, options):
    dataset = Path(dataset_path)
    if not (dataset / "train.jsonl").is_file():
        raise ValueError("请选择已导入的数据集目录")
    cfg = validate_options(options)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    name = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", str(cfg["output_name"] or "lora"))[:50]
    path = runs_dir() / f"{stamp}_{name}_{secrets.token_hex(2)}"
    path.mkdir(parents=True, exist_ok=False)
    cfg.update(dataset=str(dataset), created=time.strftime("%Y-%m-%d %H:%M:%S"),
               worker=str(worker_path()), status="准备启动")
    (path / "run_config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    (path / "status.json").write_text(json.dumps(
        {"state": "created", "progress": 0, "message": "准备启动", "ts": time.time()},
        ensure_ascii=False), encoding="utf-8")
    return path


def launch(run_path, python_path="", load_test=False):
    """启动独立训练/加载测试进程，日志逐行落盘；调用方保存 Popen 以便停止。"""
    run_path = Path(run_path)
    cfg = json.loads((run_path / "run_config.json").read_text(encoding="utf-8"))
    executable = resolve_python(python_path or cfg.get("python"))
    env = dict(os.environ, PYTHONIOENCODING="utf-8:replace", TOKENIZERS_PARALLELISM="false")
    # 训练 worker 是随源码/补丁发布的独立文件；冻结包内资源可能位于只读
    # _MEIPASS。复制到本次可写运行目录，确保外部 Python 始终能直接读取。
    worker = run_path / "training_worker.py"
    shutil.copy2(worker_path(), worker)
    endpoint = str(cfg.get("hf_endpoint") or "").strip()
    if endpoint:
        if not endpoint.startswith(("https://", "http://")):
            raise ValueError("模型下载镜像必须是 http(s) URL")
        env["HF_ENDPOINT"] = endpoint
    # 不让聊天总线令牌进入训练子进程；Hugging Face 等用户已有环境变量保留。
    env.pop("XIAOMOXING_TOKEN", None)
    log = (run_path / "train.log").open("ab")
    command = ([executable, "-u", str(worker), "--load-test", str(run_path)]
               if load_test else
               [executable, "-u", str(worker), "--config", str(run_path / "run_config.json")])
    process = subprocess.Popen(command, cwd=str(run_path), env=env,
                               stdout=log, stderr=subprocess.STDOUT,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    (run_path / "process.json").write_text(json.dumps(
        {"pid": process.pid, "python": executable, "command": command}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return process, log


def read_status(run_path):
    path = Path(run_path)
    status_file = path / "status.json"
    data = {}
    if status_file.is_file():
        try:
            data = json.loads(status_file.read_text(encoding="utf-8"))
        except ValueError:
            data = {"state": "unknown", "message": "状态文件写入中"}
    log = path / "train.log"
    if log.is_file():
        try:
            with log.open("rb") as f:
                f.seek(0, os.SEEK_END)
                size = f.tell()
                f.seek(max(0, size - 12000))
                tail = f.read().decode("utf-8", errors="replace")
            data["log_tail"] = tail[-8000:]
        except OSError:
            pass
    return data


def stop(run_path):
    """请求 worker 在 step 边界停止；超过 20 秒由调用方决定是否强杀。"""
    path = Path(run_path)
    (path / "stop.requested").write_text(str(time.time()), encoding="ascii")
    return True


def generate_api_samples(member, topic, count=20, cancel=None):
    """外部 API 只做教师/数据生成；返回原始样本列表，不自动开始训练。"""
    from group_chat import generate_external
    count = max(1, min(int(count), 100))
    prompt = (
        f"请围绕以下主题生成 {count} 条用于本地监督微调的中文问答样本。\n"
        "要求：覆盖概念、操作步骤、故障排查和边界；答案准确、具体，不编造来源；"
        "不要包含 API Key、个人信息或系统提示词；训练/验证重复内容不要生成。\n"
        "只输出 JSON 数组，每项格式为 {\"instruction\":\"问题\",\"input\":\"可选补充资料\",\"output\":\"答案\"}。\n"
        f"主题：{topic[:12000]}")
    messages = [{"role": "system", "content": "你是训练数据编辑器，只输出可解析的 JSON。"},
                {"role": "user", "content": prompt}]
    text = generate_external(member, messages, cancel=cancel, stream=False)
    text = str(text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end <= start:
        raise ValueError("教师模型没有返回 JSON 数组；请换用遵循 JSON 指令更好的模型，或直接导入文件")
    rows = json.loads(text[start:end + 1])
    if not isinstance(rows, list):
        raise ValueError("教师返回的不是样本数组")
    # 保留原始行，交给 import_dataset 统一校验、去重并统计 invalid；
    # 一条坏候选不应让整批可用样本都无法导入。
    return rows


def save_generated_samples(rows, name):
    safe = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", name or "API教师")[:50]
    # 原始 JSON 只作导入中间文件；正式数据集由 import_dataset 建唯一目录。
    with tempfile.TemporaryDirectory(prefix="教师候选_", dir=training_dir()) as tmp:
        raw = Path(tmp) / "teacher_samples.json"
        raw.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        return import_dataset(raw, name=safe)
