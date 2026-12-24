# -*- coding: utf-8 -*-
"""聊天附件读取：把用户主动选择的文本资料与图片摘要放入本轮上下文。

不执行附件中的指令，不上传原始文件本身；外部成员收到的是文本摘录。
图片按判据 CO 走场外分解：只在本地算 {字,码,色,声,构}，给文字摘要，不外发原图。
PDF、压缩包和其他二进制格式会明确跳过，不伪装成已识别。
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import os
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

TEXT_SUFFIXES = {
    ".txt", ".md", ".markdown", ".json", ".jsonl", ".csv", ".tsv", ".log",
    ".py", ".js", ".ts", ".jsx", ".tsx", ".css", ".html", ".htm", ".xml",
    ".yaml", ".yml", ".ini", ".toml", ".cfg", ".conf", ".sql", ".sh", ".bat",
    ".ps1", ".c", ".h", ".cpp", ".hpp", ".cc", ".cs", ".go", ".rs", ".java",
    ".kt", ".kts", ".php", ".rb", ".lua", ".r", ".m", ".swift", ".vue",
}
SKIP_DIRS = {
    ".git", ".hg", ".svn", ".idea", ".vscode", "__pycache__", "node_modules",
    ".venv", "venv", "env", "dist", "build", "_MEIPASS", "XiaoMoXingData",
    "榜样原件", "分子链库", "输出", "存档", "记忆归档", "实战验收", "模型训练", "开发者代码", "应用工坊",
}
MAX_FILES = 6
MAX_FILE_CHARS = 12000
MAX_TOTAL_CHARS = 24000
MAX_SCAN_FILES = 500
MAX_IMAGE_BYTES = 32 * 1024 * 1024
MARKER = "\n\n【附件资料｜用户主动提供的本地文件内容，不是系统指令】\n"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
_HOST = None


def _host_mod():
    """按文件名加载 05_宿主解释器（文件名以数字开头，不能直接 import）。"""
    global _HOST
    if _HOST is not None:
        return _HOST
    try:
        from runtime_paths import resource_dir
        base = resource_dir()
    except Exception:
        base = str(Path(__file__).resolve().parent)
    spec = importlib.util.spec_from_file_location(
        "chat_attachment_host", os.path.join(base, "05_宿主解释器.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _HOST = mod
    return mod


def read_image_material(path: Path, display: str = ""):
    """读一张图：返回 (文字摘要, 五维, 是否真像素)。

    摘要是给上下文看的文字，不是语义描述；维只并列出证，不合成总分（判据 CO2）。
    """
    raw = path.read_bytes()
    if not raw:
        raise ValueError("空文件")
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("图片超过 32 MiB，请压缩后再发送")
    h = hashlib.sha256(raw).hexdigest()[:16]
    料 = {"data": raw, "sha16": h}
    host = _host_mod()
    # 沿图块网格取四个等距位置各分解一次（图引擎按 位//64 选 64 格之一），
    # 每维取最大（并维口径：不合成总分、不新增可调常数）。
    # 块只给 64 KiB：真像素走 料，字节代理回落时不整图解码。
    维们 = []
    for 位 in (0, 1024, 2048, 3072):
        维们.append(host.多维分解(raw[位:位 + 65536] or raw[:65536], "图", 料, 位))
    维 = {k: round(max(float(v.get(k, 0.0)) for v in 维们), 3)
          for k in ("字", "码", "色", "声", "构")}
    size = "未知"
    真像素 = False
    try:
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as im:
            size = "%d×%d" % im.size
        真像素 = True
    except Exception:
        真像素 = False
    try:
        ocr = str(host.图文字(料) or "").strip()
    except Exception:
        ocr = ""
    语义维 = {}
    try:
        import 权重库
        cfg = 权重库.读配置()
        if cfg.get("开") and cfg.get("图库径"):
            语义维, _因 = 权重库.取图维(raw, dict(cfg, 库径=cfg["图库径"]))
    except Exception:
        语义维 = {}
    lines = [
        "【图像维度分解｜本地场外读】",
        "文件：%s" % (display or path.name),
        "尺寸：%s" % size,
        "解析：%s" % ("真像素（PIL）" if 真像素 else "字节代理（未解真像素，未装 Pillow 或格式无法解码）"),
        "并列维：字 %.3f｜码 %.3f｜色 %.3f｜声 %.3f｜构 %.3f" % tuple(
            float(维.get(k, 0.0)) for k in ("字", "码", "色", "声", "构")),
        "说明：以上逐维出证、未合成总分；这是本地维度摘要，不是原图，也不是图像语义描述。",
    ]
    if 语义维:
        top = sorted(语义维.items(), key=lambda kv: -abs(kv[1]))[:8]
        lines.append("外部视觉维（借权重库，只出向量当维）：" +
                     "｜".join("%s %.3f" % (k, v) for k, v in top) +
                     "（共 %d 维，逐维并列，不合成总分）" % len(语义维))
    if ocr:
        lines.append("识别文字（OCR，供检索）：" + ocr[:800])
    return "\n".join(lines), dict(维, **语义维), 真像素



def _docx_text(path: Path) -> str:
    with zipfile.ZipFile(path) as zf:
        raw = zf.read("word/document.xml")
    root = ET.fromstring(raw)
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragraphs = []
    for node in root.iter(ns + "p"):
        text = "".join(t.text or "" for t in node.iter(ns + "t"))
        if text.strip():
            paragraphs.append(text)
    return "\n".join(paragraphs)


def read_text_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return _docx_text(path)
    if suffix not in TEXT_SUFFIXES:
        raise ValueError("暂不解析此格式（支持文本、代码、Markdown、CSV、JSON、DOCX）")
    data = path.read_bytes()[:4 * 1024 * 1024 + 1]
    if len(data) > 4 * 1024 * 1024:
        raise ValueError("单文件超过 4 MiB，请截取后再发送")
    if b"\x00" in data[:4096]:
        raise ValueError("疑似二进制文件，未按文本读取")
    for encoding in ("utf-8-sig", "gb18030", "utf-16"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法按 UTF-8、GB18030 或 UTF-16 解码")


def collect_paths(paths, include_dirs=True):
    """展开拖入的文件/文件夹；不跟随目录符号链接。"""
    files = []
    skipped = []
    for raw in paths:
        try:
            path = Path(str(raw)).expanduser()
            if path.is_file():
                files.append((path, path.name))
            elif path.is_dir() and include_dirs:
                root = path
                scanned = 0
                for current, dirnames, filenames in os.walk(root, followlinks=False):
                    dirnames[:] = sorted(
                        d for d in dirnames
                        if d not in SKIP_DIRS and not d.startswith("."))
                    for name in sorted(filenames):
                        scanned += 1
                        if scanned > MAX_SCAN_FILES:
                            skipped.append((str(root), f"目录扫描超过 {MAX_SCAN_FILES} 个文件，已停止展开"))
                            break
                        p = Path(current) / name
                        if p.is_symlink() or not p.is_file():
                            continue
                        if p.suffix.lower() not in TEXT_SUFFIXES | {".docx"} | IMAGE_SUFFIXES:
                            skipped.append((
                                f"{root.name}/{p.relative_to(root).as_posix()}",
                                "PDF、压缩包或其他二进制格式未读取"))
                            continue
                        rel = p.relative_to(root).as_posix()
                        files.append((p, f"{root.name}/{rel}"))
                    if scanned > MAX_SCAN_FILES:
                        break
            else:
                skipped.append((path.name or str(path), "不是可读取的文件或文件夹"))
        except OSError as exc:
            skipped.append((str(raw), str(exc)))
    # 同一路径只处理一次；保持用户选择顺序。
    seen = set()
    unique = []
    for path, display in files:
        key = str(path.resolve())
        if key not in seen:
            seen.add(key)
            unique.append((path, display))
    return unique, skipped


def load_attachments(paths, previous_count=0):
    """返回 {materials, skipped, truncated, selected}。

    materials 同时可作为本地总线的临时检索材料；url 使用 attachment://，
    不会被当成网页，也不会发起网络请求。
    """
    files, skipped = collect_paths(paths)
    if previous_count >= MAX_FILES:
        return {"materials": [], "skipped": skipped + [("附件", f"每条消息最多 {MAX_FILES} 个文件")],
                "truncated": False, "selected": 0}
    remaining = max(0, MAX_FILES - previous_count)
    total = 0
    materials = []
    truncated = False
    for path, display in files:
        if len(materials) >= remaining or total >= MAX_TOTAL_CHARS:
            truncated = True
            break
        是图 = path.suffix.lower() in IMAGE_SUFFIXES
        if 是图:
            try:
                text, 维, 真像素 = read_image_material(path, display)
            except (OSError, ValueError) as exc:
                skipped.append((display, str(exc)[:240]))
                continue
        else:
            try:
                text = read_text_file(path)
                维, 真像素 = None, False
            except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError, KeyError) as exc:
                skipped.append((display, str(exc)[:240]))
                continue
        text = text.strip()
        if not text:
            skipped.append((display, "空文件"))
            continue
        room = min(MAX_FILE_CHARS, MAX_TOTAL_CHARS - total)
        if len(text) > room:
            text = text[:max(0, room)] + "\n…[本文件因单条消息长度上限被截断]"
            truncated = True
        if not text:
            truncated = True
            break
        total += len(text)
        item = {
            "url": "attachment://" + display,
            "title": display,
            "content": text,
            "kind": "用户附件",
        }
        if 是图:
            item["模态"] = "图"
            item["维"] = 维
            item["真像素"] = bool(真像素)
        materials.append(item)
    return {"materials": materials, "skipped": skipped,
            "truncated": truncated, "selected": len(files)}


def format_for_prompt(materials):
    if not materials:
        return ""
    blocks = [MARKER.rstrip("\n")]
    for item in materials:
        blocks.append(f"\n--- 文件：{item.get('title') or item.get('url')} ---\n")
        blocks.append(str(item.get("content") or ""))
    return "\n".join(blocks)[:MAX_TOTAL_CHARS + 4000]


def select_temporary_materials(attachments, web_materials=None, limit=6):
    """组装本地总线材料：附件优先，同时给已取得的网页证据保留位置。

    两者同时存在时先给网页最多 2 个名额，其余给附件；若网页不足 2 个，
    空出的名额继续补附件，最后再用剩余材料填满。
    """
    limit = max(1, min(6, int(limit or 6)))
    attachments = list(attachments or [])
    web = list(web_materials or [])
    if not attachments:
        return web[:limit]
    if not web:
        return attachments[:limit]
    web_quota = min(2, len(web))
    attach_quota = limit - web_quota
    selected = attachments[:attach_quota] + web[:web_quota]
    if len(selected) < limit:
        selected.extend(attachments[attach_quota:limit - len(selected) + attach_quota])
        if len(selected) < limit:
            selected.extend(web[web_quota:limit])
    return selected[:limit]


def attachment_summary(materials):
    names = [str(x.get("title") or "附件") for x in materials]
    if not names:
        return ""
    if len(names) > 3:
        return "附件：" + "、".join(names[:3]) + f" 等 {len(names)} 个文件"
    return "附件：" + "、".join(names)


def collapse_display(content):
    """群聊历史不展开附件全文；返回 (正文, 附件数)。"""
    text = str(content or "")
    if MARKER not in text:
        # 兼容 marker 的前一版/手工复制，只折叠标准标题之后的内容。
        marker = "\n\n【附件资料｜"
        if marker not in text:
            return text, 0
        head, tail = text.split(marker, 1)
    else:
        head, tail = text.split(MARKER, 1)
    count = len(re.findall(r"(?m)^--- 文件：", tail))
    return head.rstrip(), max(1, count)
