# -*- coding: utf-8 -*-
"""EVA 训练手册只读资源与本机检查单。

本模块不实现云端主炉，也不把检查单勾选当成三演通过。教材原文位于
resource_dir()/EVA训练手册；用户记录只写 data_dir()/训练手册工作台。
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import time
from pathlib import Path

import runtime_paths

MANUAL = "EVA模型训练正规手册_v2.6.md"
PLAN = "大水漫灌模型训练总计划_v1.6.md"
REPAIR = "故障自查与维修手册_41条.md"
GUIDE = "阅读指引.txt"
CHECKLIST_KEYS = [
    "manifest", "pins", "pool", "secrets_contamination", "lineage",
    "rehearsal1", "rehearsal2", "rehearsal3", "reports", "watchdog", "errorbook",
]
CHECKLIST_LABELS = [
    "run_manifest 已填，预算与余额保留线已预注册",
    "底座/父 adapter/训练料/held-out/考卷双钉一致",
    "备料池已编译；未审自产标=0；禁训格未混入",
    "36 条密钥筛通过；教考精确+3gram 近重复交集=0",
    "held-out 与祖先训练集三重零交集证明已出",
    "一演·干跑：十二项全勾有据，--validate-only RC=0",
    "二演·小样真跑：同料 3 遍 loss/grad/ids/权重钉一致",
    "三演·中止演：真杀、快照、恢复、废件入册均通过",
    "三演报告 pass=true，trainer/runner/gold pin 匹配",
    "看门狗已配置；自动关机只按批准平台与显式参数启用",
    "本炉错题本已建，并对照历史病历排查",
]
# 这些是教材脚本中常见的本地内部依赖；标准库与第三方包不计入。
KNOWN_LOCAL_MODULES = {
    "judge_protocol", "safe_exec", "corpus_secrets", "课程爬梯_v2", "递归工作状态_v2",
    "本地爬梯演习_1214", "薅羊毛_分格备料池_1214", "本地泛化冲关演习_1215",
    "music_synth", "mock_brain", "session_state_store", "连续主炉_v2",
    "eva_lora_train_v25", "递归工作状态_v3", "同频共振生长核_v1",
}
THIRD_PARTY_ROOTS = {
    "torch", "transformers", "peft", "numpy", "PIL", "yaml", "requests",
    "scipy", "soundfile", "librosa", "matplotlib", "cv2", "sentencepiece",
    "accelerate", "datasets", "huggingface_hub", "seccomp",
}


class HandbookError(RuntimeError):
    pass


def resource_root():
    return Path(runtime_paths.resource_dir()) / "EVA训练手册"


def workspace():
    path = Path(runtime_paths.data_dir()) / "训练手册工作台"
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_text(rel):
    root = resource_root().resolve()
    path = (root / rel).resolve()
    if path.parent != root or not path.is_file():
        raise HandbookError("手册文件不存在或路径无效：" + str(rel))
    return path.read_text(encoding="utf-8-sig")


def documents():
    return [
        {"id": "manual", "title": "EVA 模型训练正规手册 v2.6", "file": MANUAL,
         "description": "34 章正文＋附录 A–H；零基础、数据、考卷、三演、主炉、验收与维修。"},
        {"id": "plan", "title": "大水漫灌模型训练总计划 v1.6", "file": PLAN,
         "description": "当下硬功夫 × 未来成长空间双轨总纲；现行计划，不替代具体执行器版本。"},
        {"id": "repair", "title": "附录 H · 故障自查与维修手册", "file": REPAIR,
         "description": "41 条真实病历、症状分诊、五步自查和维修禁条。"},
        {"id": "guide", "title": "教材阅读指引", "file": GUIDE,
         "description": "教材包目录与版本说明。"},
    ]


def headings(rel):
    text = read_text(rel)
    result = []
    for line_no, line in enumerate(text.splitlines(), 1):
        match = re.match(r"^(#{1,3})\s+(.+?)\s*$", line)
        if match:
            title = re.sub(r"[*`]", "", match.group(2)).strip()
            result.append({"level": len(match.group(1)), "title": title, "line": line_no})
    return result


def search(query, limit=80):
    terms = [x.lower() for x in str(query or "").split() if x]
    if not terms:
        return []
    hits = []
    for doc in documents():
        text = read_text(doc["file"])
        lines = text.splitlines()
        for index, line in enumerate(lines):
            lower = line.lower()
            if not all(term in lower for term in terms):
                continue
            start = max(0, index - 1)
            end = min(len(lines), index + 2)
            snippet = "\n".join(lines[start:end]).strip()
            chapter = ""
            for back in range(index, -1, -1):
                if lines[back].startswith("#"):
                    chapter = lines[back].lstrip("# ").strip()
                    break
            hits.append({"doc": doc["id"], "doc_title": doc["title"],
                         "line": index + 1, "chapter": chapter,
                         "snippet": snippet[:1400]})
            if len(hits) >= max(1, min(int(limit), 300)):
                return hits
    return hits


def source_audit():
    """只做静态依赖体检，不执行任何配套源码。"""
    root = resource_root()
    source_dir = root / "配套源码"
    rows = []
    if not source_dir.is_dir():
        return rows
    available = {p.stem for p in source_dir.glob("*.py")}
    for path in sorted(source_dir.glob("*.py")):
        missing_local = set()
        imports = []
        syntax_ok = True
        try:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=path.name)
        except (OSError, SyntaxError):
            syntax_ok = False
            tree = None
        if tree is not None:
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    names = [node.module]
                for name in names:
                    top = name.split(".")[0]
                    if top in KNOWN_LOCAL_MODULES and top not in available:
                        missing_local.add(top)
                    if top not in THIRD_PARTY_ROOTS and top not in KNOWN_LOCAL_MODULES:
                        imports.append(top)
        rows.append({
            "name": path.name, "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "syntax_ok": syntax_ok,
            "missing_local": sorted(missing_local),
            "note": ("缺少本地依赖，当前只能阅读/留存，不能由平台直接运行"
                     if missing_local else "本地内部依赖均在配套目录；仍需核对第三方库、模型与原始运行参数"),
        })
    return rows


def integrity_report():
    path = resource_root() / "来源与校验.json"
    if not path.is_file():
        return {"ok": False, "error": "缺少来源与校验.json"}
    manifest = json.loads(path.read_text(encoding="utf-8"))
    bad = []
    for rel, expected in manifest.get("files", {}).items():
        target = resource_root() / rel
        actual = hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else ""
        if actual != expected:
            bad.append(rel)
    return {"ok": not bad, "bad": bad, "package": manifest.get("package", ""),
            "file_count": len(manifest.get("files", {}))}


def checklist_path(run_id):
    raw = str(run_id or "").strip()
    if (not raw or len(raw) > 100 or raw in (".", "..")
            or "/" in raw or "\\" in raw or ".." in raw
            or not re.fullmatch(r"[0-9A-Za-z_.-]+", raw)):
        raise HandbookError("请填写 RUN_ID：1–100 位字母、数字、点、横线或下划线，且不能包含路径分隔符或连续两点")
    safe = raw
    return workspace() / f"炉前检查单_{safe}.json"


def load_checklist(run_id):
    path = checklist_path(run_id)
    if not path.is_file():
        return {"run_id": run_id, "checks": {}, "conclusion": "draft",
                "coach": "", "reviewer": "", "note": ""}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise HandbookError("检查单格式无效")
    data.setdefault("checks", {})
    return data


def save_checklist(run_id, checks, conclusion, coach="", reviewer="", note=""):
    if conclusion not in ("draft", "approve", "reject"):
        raise HandbookError("放行结论只能是 draft/approve/reject")
    clean = {key: bool(checks.get(key)) for key in CHECKLIST_KEYS}
    if conclusion == "approve" and not all(clean.values()):
        missing = [f"{i}. {CHECKLIST_LABELS[i - 1]}"
                   for i, key in enumerate(CHECKLIST_KEYS, 1) if not clean[key]]
        raise HandbookError("附录 D 尚有未勾项，不能由本工作台判为准开炉：\n- " + "\n- ".join(missing))
    if conclusion == "approve" and not (str(coach).strip() and str(reviewer).strip()):
        raise HandbookError("准开炉必须填写教练与评审；本工具不代替人工签字或三演报告。")
    old = {}
    path = checklist_path(run_id)
    if path.is_file():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
    data = {"run_id": run_id, "checks": clean, "conclusion": conclusion,
            "coach": str(coach)[:120], "reviewer": str(reviewer)[:120],
            "note": str(note)[:12000], "updated_at": time.time(),
            "approved_by_platform": False,
            "warning": "人工记录，不是三演执行结果，也不是云端开炉授权。"}
    if old.get("created_at"):
        data["created_at"] = old["created_at"]
    else:
        data["created_at"] = time.time()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(path)
    return data


def export_checklist(run_id):
    data = load_checklist(run_id)
    lines = [f"# 附录 D · 每炉上机前准备检查单 — {run_id}", "",
             f"结论：{data.get('conclusion')}（仅人工记录，非平台放行）",
             f"教练：{data.get('coach', '')}  评审：{data.get('reviewer', '')}", ""]
    for i, (key, label) in enumerate(zip(CHECKLIST_KEYS, CHECKLIST_LABELS), 1):
        lines.append(f"[{'x' if data.get('checks', {}).get(key) else ' '}] {i}. {label}")
    if data.get("note"):
        lines += ["", "## 备注 / 证据位置", "", data["note"]]
    path = workspace() / f"炉前检查单_{run_id}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
