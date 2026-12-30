# -*- coding: utf-8 -*-
"""WebDAV / 本机网盘目录 ↔ 独立工作目录的安全双向合并，以及 Git 非强制推送。

原则：
- 三方比较：上次同步哈希 + 本机当前哈希 + 云端当前哈希；
- 不按时间戳覆盖，不传播删除；缺失一侧默认恢复，不删除另一侧；
- 双方修改同一文件时保留本机与远端冲突副本，不自动选边；
- 预览与执行分离，执行前再次校验本机内容，避免覆盖预览后的新修改；
- 不执行仓库代码，不 force push、不 reset --hard、不 clean。
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import chat_attachments
import connected_sources as cs
import runtime_paths

STATE_NAME = "同步状态.json"
MAX_SYNC_BYTES = 20 * 1024 * 1024
MAX_FILES = 500
MAX_DIRS = 200
CHUNK = 1024 * 1024
EXCLUDED_NAMES = {
    ".env", ".env.local", "id_rsa", "id_ed25519", "credentials.json",
    "group_chat.json", "群聊配置.json", "连接来源.json", "总线配置.json", "同步状态.json",
    "记忆归档", "记忆归档.sqlite3", "记忆归档.sqlite3-wal", "记忆归档.sqlite3-shm",
    "训练手册工作台", "实战验收", "模型训练", "训练运行", "开发者代码", "应用工坊",
}
EXCLUDED_SUFFIXES = {".key", ".pem", ".p12", ".pfx", ".keystore", ".jks"}
CONFLICT_MARK = ".冲突-"


class SyncError(cs.SourceError):
    pass


def state_path():
    return Path(runtime_paths.data_dir()) / STATE_NAME


def load_state():
    path = state_path()
    if not path.is_file():
        return {"profiles": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise SyncError(f"同步状态无法读取：{exc}") from exc
    if not isinstance(data, dict):
        data = {"profiles": {}}
    data.setdefault("profiles", {})
    return data


def save_state(state):
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _excluded(rel):
    parts = rel.replace("\\", "/").split("/")
    if any(p in chat_attachments.SKIP_DIRS or p in {".git", ".hg", ".svn"}
           for p in parts[:-1]):
        return True
    # 每一级都按敏感名称检查，避免把 .env/、keys/ 等目录当成普通容器上传。
    for name in parts:
        lower = name.lower()
        if name in EXCLUDED_NAMES or lower in EXCLUDED_NAMES:
            return True
        if any(lower.endswith(suffix) for suffix in EXCLUDED_SUFFIXES):
            return True
        if (name.startswith(".env.") or name.startswith("id_rsa.")
                or name.startswith("id_ed25519.")):
            return True
        if CONFLICT_MARK in name or name.endswith((".tmp", ".part", ".lock")):
            return True
    return False


def _safe_rel(rel):
    raw = str(rel or "").replace("\\", "/")
    parts = raw.split("/")
    if (not raw or raw.startswith("/") or raw.endswith("/")
            or any(p in ("", ".", "..") for p in parts)
            or re.match(r"^[A-Za-z]:", parts[0])):
        raise SyncError(f"不安全的同步路径：{rel!r}")
    if _excluded(raw):
        return False
    return True


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def local_root(profile, must_exist=True):
    raw = str(profile.get("sync_local") or "").strip()
    if not raw:
        raise SyncError("请先选择本机双向同步目录 / Git 工作目录")
    root = Path(raw).expanduser()
    if must_exist and not root.is_dir():
        raise SyncError("本机同步目录不存在；请先创建或选择一个空目录")
    return root.resolve()


def scan_local(root):
    result = {}
    dirs = 0
    if not root.is_dir():
        return result
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        kept_dirs = []
        for dirname in sorted(dirnames):
            path = Path(current) / dirname
            rel = path.relative_to(root).as_posix()
            if not _safe_rel(rel + "/占位"):
                continue
            if path.is_symlink():
                raise SyncError(f"同步目录包含目录链接，已停止：{rel}")
            kept_dirs.append(dirname)
        dirnames[:] = kept_dirs
        dirs += len(dirnames)
        if dirs > MAX_DIRS:
            raise SyncError(f"同步目录超过 {MAX_DIRS} 个子目录，请缩小范围")
        for name in sorted(filenames):
            path = Path(current) / name
            rel = path.relative_to(root).as_posix()
            if not _safe_rel(rel):
                continue
            if path.is_symlink():
                raise SyncError(f"同步目录包含文件链接，已停止：{rel}")
            if not path.is_file():
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size > MAX_SYNC_BYTES:
                raise SyncError(f"文件超过 20 MiB，请移出同步目录后重试：{rel}")
            if len(result) >= MAX_FILES:
                raise SyncError(f"单次最多同步 {MAX_FILES} 个文件，请选择更小的目录")
            result[rel] = {"hash": sha256_file(path), "size": size, "path": path}
    return result


def _webdav_start(profile):
    base = profile["url"]
    parsed = urllib.parse.urlsplit(base)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise SyncError("WebDAV 地址需为完整 http(s) URL")
    if parsed.username or parsed.password:
        raise SyncError("请把账号/密码填到对应字段，不要放在 URL 中")
    if not base.endswith("/"):
        base += "/"
    root_path = str(profile.get("path", "")).replace("\\", "/").strip("/")
    if root_path:
        parts = root_path.split("/")
        if any(p in ("", ".", "..") for p in parts):
            raise SyncError("WebDAV 子目录不能包含空段、. 或 ..")
    start = urllib.parse.urljoin(base, urllib.parse.quote(root_path, safe="/") + "/"
                                 if root_path else "")
    base_path = urllib.parse.unquote(urllib.parse.urlsplit(base).path or "/")
    start_path = urllib.parse.unquote(urllib.parse.urlsplit(start).path or "/")
    if start_path.rstrip("/") != base_path.rstrip("/") and not start_path.startswith(
            base_path.rstrip("/") + "/"):
        raise SyncError("WebDAV 子目录超出了所填根 URL")
    return base, start


def _local_target(root, rel, label="本机同步目录"):
    """解析本机路径，并拒绝 ../、绝对路径和指向根目录外的目录链接。"""
    root = Path(root).resolve()
    target = (root / rel).resolve(strict=False)
    if target != root and root not in target.parents:
        raise SyncError(f"{label}存在越界路径或目录链接，已停止该项")
    return target


def _local_remote_base(profile):
    base = Path(profile["url"]).expanduser().resolve()
    if not base.is_dir():
        raise SyncError("本机网盘目录不存在，请先选择已同步到电脑的文件夹")
    return base


def _remote_start(profile):
    """WebDAV 返回 URL；本机云盘目录返回绝对路径（可含所选子目录）。"""
    if profile["kind"] == "local":
        base = _local_remote_base(profile)
        rel = str(profile.get("path") or "").strip("/\\")
        return str(_local_target(base, rel, "网盘同步目录") if rel else base)
    _base, start = _webdav_start(profile)
    return start


def _local_remote_target(start, rel):
    return _local_target(start, rel, "网盘同步目录")


def _check_separate_local_roots(root, remote_start, remote_base=""):
    candidates = [remote_start]
    if remote_base:
        candidates.append(remote_base)
    for raw in candidates:
        other = Path(raw).resolve()
        if root == other or root in other.parents or other in root.parents:
            raise SyncError("工作目录不能与网盘目录（或所选子目录）相同、互相嵌套；请选择完全独立的文件夹")


def _check_profile_local_roots(profile, root, start):
    if profile["kind"] == "local":
        _check_separate_local_roots(root, start, str(_local_remote_base(profile)))


def _profile_state(state, profile_id, root, start):
    """连接改选其他目录后，旧基线/冲突不能继续沿用。"""
    profiles = state["profiles"]
    entry = profiles.get(profile_id)
    if (not isinstance(entry, dict) or entry.get("local_root") != str(root)
            or entry.get("remote_root") != start):
        entry = {"files": {}, "conflicts": {},
                 "local_root": str(root), "remote_root": start}
        profiles[profile_id] = entry
    entry.setdefault("files", {})
    entry.setdefault("conflicts", {})
    return entry


def _remote_read(profile, start, rel):
    if profile["kind"] == "local":
        path = _local_remote_target(start, rel)
        if not path.is_file():
            raise cs.SourceHTTPError(404, "远端文件不存在")
        data = path.read_bytes()
        if len(data) > MAX_SYNC_BYTES:
            raise SyncError("单个同步文件超过 20 MiB")
        return data
    return _http_bytes(_remote_url(profile, start, rel), profile)


def _remote_write(profile, start, rel, data):
    if profile["kind"] == "local":
        if len(data) > MAX_SYNC_BYTES:
            raise SyncError("单个同步文件超过 20 MiB")
        target = _local_remote_target(start, rel)
        _atomic_write(target, data)
        return
    _ensure_remote_dirs(profile, start, rel)
    _http_bytes(_remote_url(profile, start, rel), profile,
                method="PUT", data=data,
                headers={"Content-Type": "application/octet-stream"})


def _http_bytes(url, profile, method="GET", data=None, headers=None, max_bytes=MAX_SYNC_BYTES):
    all_headers = dict(cs._webdav_auth(profile)) if profile["kind"] == "webdav" else {}
    all_headers.update(headers or {})
    body = data
    last = None
    for attempt in range(3):
        cs._check_cancel(profile.get("_cancel"))
        req = urllib.request.Request(url, data=body, headers=all_headers, method=method)
        try:
            with cs._opener(profile).open(req, timeout=int(profile.get("timeout") or 20)) as response:
                raw = response.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    raise SyncError("单个同步文件超过 20 MiB")
                return raw
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise cs.SourceHTTPError(404, "HTTP 404：远端文件或目录不存在") from exc
            if exc.code in (401, 403):
                raise cs.SourceHTTPError(exc.code, f"HTTP {exc.code}：WebDAV 认证或写权限不足") from exc
            if 400 <= exc.code < 500 and exc.code not in (408, 429):
                raise cs.SourceHTTPError(exc.code, f"HTTP {exc.code}：同步请求被拒绝或目录不可用") from exc
            last = SyncError(f"HTTP {exc.code}：同步请求失败")
        except (urllib.error.URLError, OSError, cs.SourceError) as exc:
            if isinstance(exc, cs.SourceHTTPError) and exc.code == 404:
                raise
            last = SyncError("连接失败：" + cs._safe_error_text(exc))
        if attempt < 2:
            time.sleep(0.4 * (attempt + 1))
    raise last or SyncError("同步请求失败")


def scan_remote(profile, start=None):
    """返回 rel -> {hash,size,url}；WebDAV 下载内容，本机目录直接扫描。"""
    if profile["kind"] == "local":
        root = Path(start or _remote_start(profile))
        if not root.is_dir():
            raise SyncError("本机云盘目录不存在，请先选择已同步到电脑的文件夹")
        files = scan_local(root)
        return {rel: {"hash": item["hash"], "size": item["size"],
                      "url": str(item["path"])} for rel, item in files.items()}
    _base, start = _webdav_start(profile)
    queue = [start]
    visited = 0
    result = {}
    while queue:
        directory = queue.pop(0)
        visited += 1
        if visited > MAX_DIRS:
            raise SyncError(f"远端目录超过 {MAX_DIRS} 层/个，请缩小同步范围")
        rows = cs._webdav_propfind(directory, profile, 1)
        for row in rows:
            full = row["url"]
            if full.rstrip("/") == directory.rstrip("/"):
                continue  # PROPFIND 返回的目录自身，不能再次入队。
            rel = cs._webdav_relative(start, full).strip("/")
            if not rel:
                continue
            if not _safe_rel(rel):
                continue
            if row["collection"]:
                queue.append(full)
                continue
            if row["size"] > MAX_SYNC_BYTES:
                raise SyncError(f"远端文件超过 20 MiB，请移出同步目录：{rel}")
            if len(result) >= MAX_FILES:
                raise SyncError(f"单次最多同步 {MAX_FILES} 个文件，请缩小远端目录")
            try:
                raw = _http_bytes(full, profile)
            except cs.SourceHTTPError as exc:
                if exc.code == 404:
                    continue
                raise
            result[rel] = {"hash": sha256_bytes(raw), "size": len(raw), "url": full}
    return result


def _remote_url(profile, start, rel):
    return urllib.parse.urljoin(start, urllib.parse.quote(rel, safe="/"))


def _ensure_remote_dirs(profile, start, rel, include_leaf=False):
    parts = rel.split("/") if include_leaf else rel.split("/")[:-1]
    current = start
    for part in parts:
        current = urllib.parse.urljoin(current, urllib.parse.quote(part) + "/")
        try:
            _http_bytes(current, profile, method="MKCOL")
        except cs.SourceHTTPError as exc:
            if exc.code != 405:  # 405：目录已经存在；其余错误不能忽略。
                raise


def _new_conflict_name(rel, side, stamp):
    p = Path(rel)
    return p.with_name(f"{p.stem}{CONFLICT_MARK}{stamp}-{side}{p.suffix}").as_posix()


def build_plan(profile, cancel=None):
    profile = cs.normalize_profile(profile)
    if profile["kind"] not in ("webdav", "local"):
        raise SyncError("文件级双向同步用于 WebDAV 或本机云盘目录；Git 请使用仓库同步按钮")
    profile["_cancel"] = cancel
    root = local_root(profile, must_exist=False)
    if root.exists() and not root.is_dir():
        raise SyncError("本机同步位置不是目录")
    remote_start = _remote_start(profile)
    if profile["kind"] == "local":
        _check_profile_local_roots(profile, root, remote_start)
        Path(remote_start).mkdir(parents=True, exist_ok=True)
    root.mkdir(parents=True, exist_ok=True)
    local = scan_local(root)
    try:
        remote = scan_remote(profile, remote_start)
    except cs.SourceHTTPError as exc:
        if profile["kind"] != "webdav" or exc.code != 404 or not profile.get("path"):
            raise
        base, start = _webdav_start(profile)
        base_path = urllib.parse.unquote(urllib.parse.urlsplit(base).path or "/")
        start_path = urllib.parse.unquote(urllib.parse.urlsplit(start).path or "/")
        relative_root = start_path[len(base_path):].strip("/") if start_path.startswith(base_path) else ""
        if not relative_root:
            raise
        # 初始化用户填写的远端根目录，包含最后一级。
        _ensure_remote_dirs(profile, base, relative_root, include_leaf=True)
        remote = scan_remote(profile, remote_start)
    state = load_state()
    previous = state["profiles"].get(profile["id"], {})
    if (previous.get("local_root") != str(root)
            or previous.get("remote_root") != remote_start):
        previous = {}
    base = previous.get("files", {})
    old_conflicts = previous.get("conflicts", {})
    rels = sorted(set(local) | set(remote) | set(base))
    actions = []
    conflicts = []
    baseline_seed = {}
    for rel in rels:
        if not _safe_rel(rel):
            continue
        l = local.get(rel)
        r = remote.get(rel)
        lh = l["hash"] if l else None
        rh = r["hash"] if r else None
        bh = base.get(rel)
        prior_conflict = old_conflicts.get(rel)
        if not lh and not rh:
            if bh or prior_conflict:
                actions.append({"path": rel, "action": "forget",
                                "reason": "双方文件均已不存在；清除旧基线/冲突记录，不删除任何文件",
                                "local_hash": None, "remote_hash": None, "base_hash": bh,
                                "local_url": "", "remote_url": "",
                                "local_root": str(root), "remote_root": remote_start,
                                "size": 0})
            continue
        if lh == rh:
            if lh:
                baseline_seed[rel] = lh
            if prior_conflict:
                # 用户已手动把两边合并成同一内容：可以安全解除旧冲突锁。
                actions.append({"path": rel, "action": "resolved",
                                "reason": "双方已手动合并为一致内容，将解除冲突锁定",
                                "local_hash": lh, "remote_hash": rh, "base_hash": bh,
                                "local_url": str(l["path"]) if l else "",
                                "remote_url": r["url"] if r else "",
                                "local_root": str(root), "remote_root": remote_start,
                                "size": (l or r or {}).get("size", 0)})
            continue
        if prior_conflict:
            # 冲突在用户显式解决前持续显示，不能被自动跳过或选边。
            actions.append({"path": rel, "action": "conflict",
                            "reason": "旧冲突尚未处理；请选择保留本机/云端或手动合并",
                            "local_hash": lh, "remote_hash": rh, "base_hash": bh,
                            "local_url": str(l["path"]) if l else "",
                            "remote_url": r["url"] if r else "",
                            "size": (l or r or {}).get("size", 0)})
            conflicts.append({"path": rel, "reason": "旧冲突尚未处理",
                              "local_hash": lh, "remote_hash": rh})
            continue
        action = None
        reason = ""
        if l and r and bh is None and lh != rh:
            action = "conflict"
            reason = "首次同步且双方内容不同；已保留双方版本"
        elif not l and not r:
            continue
        elif l and not r:
            action = "upload"
            reason = ("本机新增，云端缺失" if bh is None
                      else "云端缺失；上传本机文件恢复，不传播删除")
        elif r and not l:
            action = "download"
            reason = ("云端新增，本机缺失" if bh is None
                      else "本机缺失；下载云端文件恢复，不传播删除")
        elif l and r:
            local_changed = bh != lh
            remote_changed = bh != rh
            if not local_changed and remote_changed:
                action = "download"
                reason = "仅云端修改"
            elif local_changed and not remote_changed:
                action = "upload"
                reason = "仅本机修改"
            else:
                action = "conflict"
                reason = "双方都修改了同一文件"
        if action == "conflict":
            conflicts.append({"path": rel, "reason": reason,
                              "local_hash": lh, "remote_hash": rh})
        actions.append({
            "path": rel, "action": action, "reason": reason,
            "local_hash": lh, "remote_hash": rh, "base_hash": bh,
            "local_url": str(l["path"]) if l else "",
            "remote_url": r["url"] if r else "",
            "local_root": str(root), "remote_root": remote_start,
            "size": (l or r or {}).get("size", 0),
        })
    return {
        "source_id": profile["id"], "source_name": profile["name"],
        "kind": profile["kind"], "local_root": str(root),
        "remote_root": remote_start, "remote_base": str(_local_remote_base(profile))
        if profile["kind"] == "local" else "",
        "profile": cs.public_profile(profile),
        "actions": actions, "conflicts": conflicts, "baseline_seed": baseline_seed,
        "counts": {name: sum(a["action"] == name for a in actions)
                   for name in ("upload", "download", "conflict", "resolved", "forget")},
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def _atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".xm-sync-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass


def execute_plan(plan, profile, cancel=None):
    """执行预览计划。profile 必须含 token；plan 可来自序列化后的预览。"""
    profile = cs.normalize_profile(profile)
    if profile["id"] != plan["source_id"]:
        raise SyncError("同步计划与连接 ID 不一致")
    if plan.get("kind") != profile["kind"]:
        raise SyncError("同步计划类型已变化，请重新预览")
    profile["_cancel"] = cancel
    root = local_root(profile)
    start = _remote_start(profile)
    if (plan.get("local_root") != str(root) or plan.get("remote_root") != start
            or plan.get("remote_base", "") != (str(_local_remote_base(profile))
                                               if profile["kind"] == "local" else "")):
        raise SyncError("同步目录在预览后发生变化，请重新预览")
    _check_profile_local_roots(profile, root, start)
    state = load_state()
    entry = _profile_state(state, profile["id"], root, start)
    files = entry["files"]
    conflicts_state = entry["conflicts"]
    done = []
    failed = []
    # 仅“预览时双方一致”的文件可直接建立基线；执行中若又被改动，
    # 保留该预览哈希，下一轮仍能识别为单边/双方修改。
    files.update(plan.get("baseline_seed", {}))
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for action in plan["actions"]:
        rel = action["path"]
        kind = action["action"]
        if kind not in ("upload", "download", "conflict", "resolved", "forget"):
            continue
        try:
            if not _safe_rel(rel):
                raise SyncError("路径被排除或不安全")
            if (action.get("local_root") != str(root)
                    or action.get("remote_root") != start):
                raise SyncError("同步目录在预览后发生变化，请重新预览")
            local_path = _local_target(root, rel, "本机工作目录")
            if kind == "forget":
                if local_path.exists():
                    raise SyncError("本机文件在预览后重新出现，请重新预览")
                if profile["kind"] == "local":
                    if _local_remote_target(start, rel).exists():
                        raise SyncError("网盘文件在预览后重新出现，请重新预览")
                else:
                    try:
                        _remote_read(profile, start, rel)
                    except cs.SourceHTTPError as exc:
                        if exc.code != 404:
                            raise
                    else:
                        raise SyncError("远端文件在预览后重新出现，请重新预览")
                files.pop(rel, None)
                conflicts_state.pop(rel, None)
                done.append({"path": rel, "action": "forget"})
            elif kind == "resolved":
                digest = action.get("local_hash")
                if not digest or digest != action.get("remote_hash"):
                    raise SyncError("双方文件已变化，请重新预览")
                if (sha256_file(local_path) != digest
                        or sha256_bytes(_remote_read(profile, start, rel)) != digest):
                    raise SyncError("手动合并后的文件在预览后发生变化，请重新预览")
                files[rel] = digest
                conflicts_state.pop(rel, None)
                done.append({"path": rel, "action": "resolved"})
            elif kind == "upload":
                if not local_path.is_file():
                    raise SyncError("预览后的本机文件已消失，已中止该项")
                data = local_path.read_bytes()
                if sha256_bytes(data) != action["local_hash"]:
                    raise SyncError("本机文件在预览后又发生变化，请重新预览")
                _remote_write(profile, start, rel, data)
                files[rel] = sha256_bytes(data)
                conflicts_state.pop(rel, None)
                done.append({"path": rel, "action": "upload"})
            elif kind == "download":
                data = _remote_read(profile, start, rel)
                digest = sha256_bytes(data)
                if digest != action["remote_hash"]:
                    raise SyncError("云端文件在预览后发生变化，请重新预览")
                _atomic_write(local_path, data)
                files[rel] = digest
                conflicts_state.pop(rel, None)
                done.append({"path": rel, "action": "download"})
            else:
                # 冲突也必须与预览一致，避免把预览后的新改动误存成副本。
                local_data = local_path.read_bytes() if local_path.is_file() else b""
                actual_local_hash = sha256_bytes(local_data) if local_data else None
                if actual_local_hash != action.get("local_hash"):
                    raise SyncError("本机冲突文件在预览后发生变化，请重新预览")
                remote_data = _remote_read(profile, start, rel)
                if sha256_bytes(remote_data) != action.get("remote_hash"):
                    raise SyncError("云端冲突文件在预览后发生变化，请重新预览")
                # 双端冲突：把对方版本保存为带标记的副本，原文件不覆盖。
                if action.get("local_hash") and action.get("remote_hash"):
                    remote_conflict = _new_conflict_name(rel, "远端", stamp)
                    _atomic_write(_local_target(root, remote_conflict, "本机工作目录"),
                                  remote_data)
                    if local_data:
                        local_conflict = _new_conflict_name(rel, "本机", stamp)
                        _remote_write(profile, start, local_conflict, local_data)
                conflicts_state[rel] = {"local": action.get("local_hash"),
                                        "remote": action.get("remote_hash"),
                                        "time": time.strftime("%Y-%m-%d %H:%M:%S")}
                done.append({"path": rel, "action": "conflict"})
        except Exception as exc:
            failed.append({"path": rel, "action": kind,
                           "error": cs._safe_error_text(exc)[:500]})
    entry["local_root"] = str(root)
    entry["remote_root"] = start
    entry["last_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    entry["last_result"] = {"done": len(done), "failed": len(failed)}
    save_state(state)
    return {"done": done, "failed": failed,
            "uploaded": sum(x["action"] == "upload" for x in done),
            "downloaded": sum(x["action"] == "download" for x in done),
            "resolved": sum(x["action"] == "resolved" for x in done),
            "forgotten": sum(x["action"] == "forget" for x in done),
            "conflicts": sum(x["action"] == "conflict" for x in done)}


# ------------------------------- Git ------------------------------------

_EMPTY_GIT_HOOKS = ""


def _run_git(args, cwd, profile, timeout=180, check=True):
    global _EMPTY_GIT_HOOKS
    if not _EMPTY_GIT_HOOKS:
        _EMPTY_GIT_HOOKS = tempfile.mkdtemp(prefix="xm-empty-git-hooks-")
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C.UTF-8")
    # 不执行仓库内的 commit hooks / fsmonitor；只对本次 Git 进程生效，
    # 不改用户或仓库的 Git 配置。
    safe_config = [f"core.hooksPath={Path(_EMPTY_GIT_HOOKS).as_posix()}",
                   "core.fsmonitor=false"]
    args = [x for item in safe_config for x in ("-c", item)] + list(args)
    # commit 与 merge 都可能产生提交；只在未配置身份时提供本次环境回退值，
    # 不改全局或 .git/config。
    for config_key, env_key, fallback in (
            ("user.name", "GIT_AUTHOR_NAME", "XiaoMoXing"),
            ("user.email", "GIT_AUTHOR_EMAIL", "xiaomoxing@localhost")):
        existing = subprocess.run(["git", "config", config_key], cwd=str(cwd),
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if existing.returncode != 0:
            env.setdefault(env_key, fallback)
            committer_key = "GIT_COMMITTER_NAME" if env_key.endswith("NAME") else "GIT_COMMITTER_EMAIL"
            env.setdefault(committer_key, fallback)
    token = str(profile.get("token") or "")
    if token and profile["kind"] in ("github", "gitee"):
        # 不把 Token 放进命令参数或 remote URL；仅通过本次 git 进程环境传递。
        host = urllib.parse.urlsplit(profile["url"]).hostname or "github.com"
        key = f"http.https://{host}/.extraheader"
        if profile["kind"] == "gitee":
            raw = f"{profile.get('username') or 'oauth2'}:{token}".encode("utf-8")
            authorization = "Basic " + base64.b64encode(raw).decode("ascii")
        else:
            authorization = "Bearer " + token
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = key
        env["GIT_CONFIG_VALUE_0"] = "Authorization: " + authorization
    proc = subprocess.run(["git"] + args, cwd=str(cwd), env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=timeout, check=False)
    if check and proc.returncode:
        err = (proc.stderr or proc.stdout).decode("utf-8", errors="replace")
        err = re.sub(r"(https?://)[^/@\s]+@", r"\1***@", err)
        raise SyncError(f"git {' '.join(args[:3])} 失败：{err[-1600:]}")
    return proc


def git_preview(profile):
    profile = cs.normalize_profile(profile)
    if profile["kind"] not in ("github", "gitee"):
        raise SyncError("Git 同步只用于 GitHub/Gitee 连接")
    target = local_root(profile, must_exist=False)
    if not shutil.which("git"):
        raise SyncError("未找到 git，请先安装 Git 并加入 PATH")
    if not (target / ".git").is_dir():
        return {"kind": "git", "clone": True, "target": str(target),
                "changes": [], "message": "将克隆仓库到所选空目录；不会推送"}
    git_dir = target / ".git"
    if ((git_dir / "MERGE_HEAD").exists() or (git_dir / "rebase-merge").exists()
            or (git_dir / "rebase-apply").exists()):
        raise SyncError("仓库已有未完成的合并或变基；请先在 Git 中处理")
    status = _run_git(["status", "--porcelain=v1", "-z", "--untracked-files=all"],
                      target, profile, check=True).stdout
    changes = [rel for rel in _parse_git_status_z(status) if _safe_rel(rel)]
    branch = _run_git(["branch", "--show-current"], target, profile).stdout.decode().strip()
    wanted_branch = str(profile.get("branch") or "").strip()
    if not branch:
        raise SyncError("当前处于分离 HEAD；请先在 Git 中切回工作分支，程序不会自动切换")
    if wanted_branch and branch != wanted_branch:
        raise SyncError(f"当前分支是 {branch}，连接配置为 {wanted_branch}；"
                        "请先手动切回，程序不会自动切换分支")
    return {"kind": "git", "clone": False, "target": str(target),
            "branch": branch, "changes": changes,
            "message": f"将检查远端、提交所列变更、拉取合并后普通推送；不 force"}


def _parse_git_status_z(raw):
    """解析 porcelain -z：XY\\0path\\0，重命名为 XY\\0new\\0old\\0。"""
    parts = raw.split(b"\0")
    result = []
    i = 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        status = entry[:2].decode("ascii", "replace")
        path = entry[3:].decode("utf-8", "replace")
        result.append(path)
        if "R" in status or "C" in status:
            if i < len(parts):
                old_path = parts[i].decode("utf-8", "replace")
                i += 1
                if old_path and old_path not in result:
                    result.append(old_path)  # 同时暂存旧路径删除，完整记录重命名。
    return result


def _git_clone_url(profile):
    url = profile["url"].strip()
    parts = urllib.parse.urlsplit(url)
    if parts.scheme in ("http", "https") and parts.hostname:
        # Token 不写入 .git/config；公共地址保持原样。
        return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    if url.startswith("file://") or Path(url).exists():
        return url
    raise SyncError("Git 同步需要完整 GitHub/Gitee HTTPS 仓库地址，或测试用本地仓库路径")


def git_sync(profile, message="", push=True, cancel=None):
    """克隆或提交/拉取/普通推送。冲突时 abort 合并，不 force、不 reset。"""
    profile = cs.normalize_profile(profile)
    target = local_root(profile, must_exist=False)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not (target / ".git").is_dir():
        if target.exists() and any(target.iterdir()):
            raise SyncError("克隆目标必须为空目录，或选择已有 Git 工作仓库")
        target.mkdir(parents=True, exist_ok=True)
        clone_args = ["clone"]
        if profile.get("branch"):
            clone_args += ["--branch", profile["branch"]]
        clone_args += ["--", _git_clone_url(profile), str(target)]
        _run_git(clone_args, target.parent, profile, timeout=300)
        return {"cloned": True, "committed": 0, "pulled": 0, "pushed": 0,
                "message": "克隆完成；未做额外提交或推送"}
    if not shutil.which("git"):
        raise SyncError("未找到 git，请先安装 Git 并加入 PATH")
    git_dir = target / ".git"
    if ((git_dir / "MERGE_HEAD").exists() or (git_dir / "rebase-merge").exists()
            or (git_dir / "rebase-apply").exists()):
        raise SyncError("仓库已有未完成的合并或变基；请先在 Git 中处理，程序不会中止或覆盖你的现场")
    branch = _run_git(["branch", "--show-current"], target, profile).stdout.decode().strip()
    wanted_branch = str(profile.get("branch") or "").strip()
    if not branch:
        raise SyncError("当前处于分离 HEAD；请先手动切回工作分支，程序不会自动切换")
    if wanted_branch and branch != wanted_branch:
        raise SyncError(f"当前分支是 {branch}，连接配置为 {wanted_branch}；"
                        "请先手动切回，程序不会自动切换分支")
    status = _run_git(["status", "--porcelain=v1", "-z", "--untracked-files=all"],
                      target, profile).stdout
    paths = []
    excluded = []
    for rel in _parse_git_status_z(status):
        if not _safe_rel(rel):
            excluded.append(rel)
            continue
        paths.append(rel)
    committed = 0
    if paths:
        # 逐个路径 add，避免 git add -A 绕过排除规则；不提交删除之外的敏感文件。
        for rel in paths:
            _run_git(["add", "--", rel], target, profile)
        msg = (message or "").strip()[:200] or ("小模型同步 " + time.strftime("%Y-%m-%d %H:%M:%S"))
        _run_git(["commit", "-m", msg], target, profile)
        committed = 1
    # fetch 只更新远端引用，不改工作文件。
    _run_git(["fetch", "--all", "--prune"], target, profile, timeout=300)
    upstream = _run_git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"],
                        target, profile, check=False)
    pulled = 0
    if upstream.returncode == 0 and upstream.stdout.strip():
        behind = _run_git(["rev-list", "--count", "HEAD..@{u}"], target,
                          profile).stdout.decode().strip()
        if behind and int(behind) > 0:
            merged = _run_git(["pull", "--no-rebase", "--no-edit"], target,
                              profile, check=False)
            if merged.returncode:
                _run_git(["merge", "--abort"], target, profile, check=False)
                raise SyncError("拉取合并有冲突，已中止合并且未推送；请在 Git 中解决冲突后重试。"
                                + (merged.stderr or b"").decode("utf-8", "replace")[-800:])
            pulled = 1
    pushed = 0
    if push:
        branch = _run_git(["branch", "--show-current"], target, profile).stdout.decode().strip()
        has_upstream = upstream.returncode == 0 and upstream.stdout.strip()
        args = ["push"]
        if not has_upstream:
            args += ["-u", "origin", "HEAD:" + (branch or "main")]
        _run_git(args, target, profile, timeout=300)
        pushed = 1
    return {"cloned": False, "committed": committed, "pulled": pulled,
            "pushed": pushed, "files": paths, "excluded": excluded,
            "message": "同步完成；使用普通 push，没有 force"}


def resolve_conflict(profile, rel, keep, expected=None, cancel=None):
    """显式选择保留本机或云端，解决冲突后才清除锁定状态。"""
    profile = cs.normalize_profile(profile)
    if profile["kind"] not in ("webdav", "local"):
        raise SyncError("只有 WebDAV / 本机目录冲突可在这里解决")
    if keep not in ("local", "remote"):
        raise SyncError("保留方必须是 local 或 remote")
    if not _safe_rel(rel):
        raise SyncError("冲突路径不安全")
    profile["_cancel"] = cancel
    root = local_root(profile)
    start = _remote_start(profile)
    _check_profile_local_roots(profile, root, start)
    local_path = _local_target(root, rel, "本机工作目录")
    local_raw = local_path.read_bytes() if local_path.is_file() else None
    local_hash = sha256_bytes(local_raw) if local_raw is not None else None
    try:
        remote_raw = _remote_read(profile, start, rel)
        remote_hash = sha256_bytes(remote_raw)
    except cs.SourceHTTPError as exc:
        if exc.code != 404:
            raise
        remote_raw = None
        remote_hash = None
    if expected:
        if expected.get("local_hash") != local_hash or expected.get("remote_hash") != remote_hash:
            raise SyncError("冲突文件在预览后又发生变化，请重新预览后再选择")
    if keep == "local":
        if local_raw is None:
            raise SyncError("本机文件不存在，不能选择保留本机；请改用保留另一侧")
        _remote_write(profile, start, rel, local_raw)
        chosen_hash = local_hash
    else:
        if remote_raw is None:
            raise SyncError("另一侧文件不存在，不能保留该版本；请改用保留本机")
        _atomic_write(local_path, remote_raw)
        chosen_hash = remote_hash
    state = load_state()
    entry = _profile_state(state, profile["id"], root, start)
    entry["files"][rel] = chosen_hash
    entry["conflicts"].pop(rel, None)
    save_state(state)
    return {"path": rel, "kept": keep, "hash": chosen_hash}
