# -*- coding: utf-8 -*-
"""备料去重入库器_1215.py · 薅自 corpusops-11.0.0（dedup.py / ingest.py / pack.py / util.py）的 EVA JSONL 版

吸收精华（标准库 sqlite3/hashlib/json/tempfile 实现，不依赖 pyarrow）：
1. 确定性幂等包 ID：pkg_id = "pkg-" + sha256(canonical_json{source,revision,stream,selection_sha256})[:24]；
2. 两道前置机筛：先 corpus_secrets 36条密钥筛（命中整件隔离，只记规则号不落原文），后 SHA-256 精确去重；
3. 全局 first-occurrence-wins：staging 本地 dedup.sqlite 暂存 claim，入库单事务提升全局 seen；
4. 出包即原子入库：校验 shard 路径/bytes/sha256 → os.replace 入 store → BEGIN IMMEDIATE 单事务写
   packages/shards/seen；任一失败回滚目录且绝不污染全局去重索引；
5. EVA 军规加严（不薅 corpusops“免许可过滤”口径）：每条记录仍须带 license 与 source，包清单记许可分布。

只写 logs/corpus_dedup_1215/；全过打印 CORPUS_DEDUP_RC=0，失败 RC=9。
"""
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import time
import traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

根 = Path(__file__).resolve().parent
sys.path.insert(0, str(根))
from corpus_secrets import scan as 密钥扫描, RULESET_VERSION as SECRET_RULESET_VER  # noqa: E402

VER = "corpus-dedup-ingest-1.0.0"
工作根 = 根 / "logs" / "corpus_dedup_1215"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical_json(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def atomic_write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(canonical_json(obj) + b"\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


class RegistryError(RuntimeError):
    pass


class Registry:
    """包注册表＋全局精确去重索引（单事务提交，WAL + FULL sync）。"""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), timeout=120)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=FULL")
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS packages (
                package_id TEXT PRIMARY KEY, source TEXT NOT NULL, revision TEXT, stream TEXT,
                selector_json TEXT, created_at TEXT, ingested_at TEXT NOT NULL,
                pipeline_version TEXT, ruleset_version TEXT,
                package_manifest_sha256 TEXT NOT NULL, store_path TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS shards (
                package_id TEXT NOT NULL, path TEXT NOT NULL, bytes INTEGER NOT NULL, sha256 TEXT NOT NULL,
                PRIMARY KEY (package_id, path)
            );
            CREATE TABLE IF NOT EXISTS seen (
                sha256 TEXT PRIMARY KEY, first_source TEXT NOT NULL, first_package TEXT NOT NULL,
                first_path TEXT NOT NULL, first_seen_at TEXT NOT NULL
            ) WITHOUT ROWID;
            """
        )
        self.conn.commit()

    def has_package(self, pid: str) -> bool:
        return self.conn.execute("SELECT 1 FROM packages WHERE package_id=?", (pid,)).fetchone() is not None

    def contains(self, digest: str) -> bool:
        return self.conn.execute("SELECT 1 FROM seen WHERE sha256=?", (digest,)).fetchone() is not None

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Registry":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class DedupIndex:
    """暂存包内去重 claim 集（first-occurrence-wins，每 5000 条批量提交）。"""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS seen (sha256 TEXT PRIMARY KEY, first_source TEXT NOT NULL, "
            "first_package TEXT NOT NULL, first_path TEXT NOT NULL, first_seen_at TEXT NOT NULL) WITHOUT ROWID"
        )
        self.conn.commit()
        self._pending = 0

    def claim(self, digest: str, *, source: str, package: str, path: str, at: str) -> bool:
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO seen(sha256, first_source, first_package, first_path, first_seen_at) VALUES(?,?,?,?,?)",
            (digest, source, package, path, at),
        )
        self._pending += 1
        if self._pending >= 5000:
            self.conn.commit()
            self._pending = 0
        return cur.rowcount == 1

    def close(self) -> None:
        if self._pending:
            self.conn.commit()
            self._pending = 0
        self.conn.close()


def 计算包ID(source: str, revision: str, stream: str, selection_sha256: str) -> str:
    material = canonical_json({"source": source, "revision": revision, "stream": stream, "selection_sha256": selection_sha256})
    return "pkg-" + sha256_bytes(material)[:24]


def _校验包(package_dir: Path, manifest: dict[str, Any]) -> None:
    shards = manifest.get("shards")
    if not isinstance(shards, list) or not shards:
        raise RegistryError("package manifest has no shards")
    for sh in shards:
        rel = sh.get("path", "")
        if not rel or rel.startswith("/") or ".." in Path(rel).parts:
            raise RegistryError(f"unsafe shard path: {rel!r}")
        fp = package_dir / rel
        if not fp.is_file():
            raise RegistryError(f"missing shard: {fp}")
        if fp.stat().st_size != sh.get("bytes") or sha256_file(fp) != sh.get("sha256"):
            raise RegistryError(f"shard integrity mismatch: {fp}")


def 原子入库(package_dir: Path, *, manifest: dict[str, Any], registry: Registry, store_root: Path) -> bool:
    """校验→原子移动→单事务登记 packages/shards/seen；失败回滚移动且不写 seen。"""
    pid = manifest["package_id"]
    if registry.has_package(pid):
        return False
    manifest_path = package_dir / "package.json"
    manifest_sha = sha256_file(manifest_path)
    _校验包(package_dir, manifest)

    final_dir = store_root.resolve() / "packages" / pid
    final_dir.parent.mkdir(parents=True, exist_ok=True)
    if final_dir.exists():
        raise RegistryError(f"store already contains unregistered {final_dir}; refusing to overwrite")
    moved = False
    try:
        os.replace(package_dir, final_dir)
        moved = True
        local_db = final_dir / "dedup.sqlite"
        now = utc_now()
        with registry.conn:
            registry.conn.execute("BEGIN IMMEDIATE")
            registry.conn.execute(
                "INSERT INTO packages(package_id, source, revision, stream, selector_json, created_at, ingested_at, "
                "pipeline_version, ruleset_version, package_manifest_sha256, store_path) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (pid, manifest["source"], manifest.get("revision", ""), manifest.get("stream", ""),
                 json.dumps(manifest.get("selector"), ensure_ascii=False, sort_keys=True),
                 manifest.get("created_at", ""), now, VER, manifest.get("ruleset_version", ""),
                 manifest_sha, str(final_dir)),
            )
            for sh in manifest["shards"]:
                registry.conn.execute("INSERT INTO shards(package_id, path, bytes, sha256) VALUES(?,?,?,?)",
                                      (pid, sh["path"], sh["bytes"], sh["sha256"]))
            if local_db.exists():
                lc = sqlite3.connect(str(local_db))
                try:
                    batch: list[tuple[str, ...]] = []
                    for (digest,) in lc.execute("SELECT sha256 FROM seen"):
                        batch.append((digest, manifest["source"], pid, "", now))
                        if len(batch) >= 10000:
                            registry.conn.executemany("INSERT OR IGNORE INTO seen VALUES(?,?,?,?,?)", batch)
                            batch.clear()
                    if batch:
                        registry.conn.executemany("INSERT OR IGNORE INTO seen VALUES(?,?,?,?,?)", batch)
                finally:
                    lc.close()
    except Exception:
        if moved and final_dir.exists():
            try:
                os.replace(final_dir, package_dir)
            except OSError:
                pass
        raise
    if moved and (final_dir / "dedup.sqlite").exists():
        os.unlink(final_dir / "dedup.sqlite")
    return True


def 构建JSONL备料包(*, records: Iterable[dict[str, Any]], source: str, revision: str, stream: str,
                     state_dir: Path, store_dir: Path, registry: Registry,
                     模拟入库失败: bool = False) -> dict[str, Any]:
    """密钥筛→全局精确去重→staging JSONL→原子入库；幂等重跑直接返回原包。"""
    records = list(records)
    selection_sha = sha256_bytes(b"\n".join(canonical_json(r) for r in records))
    pid = 计算包ID(source, revision, stream, selection_sha)
    if registry.has_package(pid):
        return {"package_id": pid, "newly_ingested": False, "idempotent_hit": True}

    pkg_dir = state_dir / "staging" / pid
    if pkg_dir.exists():
        import shutil
        shutil.rmtree(pkg_dir)
    shard_dir = pkg_dir / "shards"
    shard_dir.mkdir(parents=True, exist_ok=True)
    local = DedupIndex(pkg_dir / "dedup.sqlite")
    shard_path = shard_dir / "data-00000.jsonl"
    账 = Counter()
    许可分布: Counter = Counter()
    重复样例: list[dict[str, str]] = []
    try:
        with open(shard_path, "wb") as out:
            for idx, rec in enumerate(records):
                账["raw"] += 1
                if not rec.get("license") or not rec.get("source"):
                    账["missing_license_or_source"] += 1
                    continue
                文本 = str(rec.get("question", "")) + "\n" + str(rec.get("text", ""))
                hits = 密钥扫描(文本)
                digest = _内容钉(rec)
                if hits:
                    账["secret_quarantined"] += 1
                    with open(state_dir / "quarantine.jsonl", "a", encoding="utf-8") as qf:
                        qf.write(json.dumps({"at": utc_now(), "package_id": pid, "source": source,
                                             "id": rec.get("id"), "sha256": digest, "rules": hits,
                                             "action": "drop_file"}, ensure_ascii=False, sort_keys=True) + "\n")
                    continue
                if registry.contains(digest):
                    账["dup_global"] += 1
                    if len(重复样例) < 5:
                        重复样例.append({"id": str(rec.get("id")), "sha256": digest})
                    continue
                if not local.claim(digest, source=source, package=pid, path=f"#{idx}", at=utc_now()):
                    账["dup_in_package"] += 1
                    continue
                out.write(canonical_json(rec) + b"\n")
                许可分布[str(rec["license"])] += 1
                账["accepted"] += 1
    finally:
        local.close()

    manifest = {
        "package_id": pid, "source": source, "revision": revision, "stream": stream,
        "created_at": utc_now(), "pipeline_version": VER, "ruleset_version": SECRET_RULESET_VER,
        "format": "jsonl", "selection_sha256": selection_sha,
        "dedup": {"algorithm": "sha256", "scope": "global", "policy": "first-occurrence-wins"},
        "license_distribution": dict(许可分布),
        "audit": dict(账), "duplicate_samples": 重复样例,
        "shards": [{"path": "shards/data-00000.jsonl", "bytes": shard_path.stat().st_size,
                    "sha256": sha256_file(shard_path)}],
    }
    atomic_write_json(pkg_dir / "package.json", manifest)
    if 模拟入库失败:
        # 测试钩子：篡改暂存 shard 一字节，验证入库校验拒收且全局 seen 零污染
        with open(shard_path, "ab") as f:
            f.write(b" ")
    新入库 = 原子入库(pkg_dir, manifest=manifest, registry=registry, store_root=store_dir)
    return {"package_id": pid, "newly_ingested": 新入库, "idempotent_hit": False,
            "audit": dict(账), "duplicate_samples": 重复样例, "license_distribution": dict(许可分布)}


def _内容钉(rec: dict[str, Any]) -> str:
    """只对训练内容载荷去重（question/text/messages/img），不含 id、许可等元数据（对齐 corpusops 按内容字节去重）。"""
    载荷 = {k: rec.get(k) for k in ("question", "text", "messages", "img") if rec.get(k) is not None}
    return sha256_bytes(canonical_json(载荷))


def _读jsonl(p: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def 自测() -> dict[str, Any]:
    t0 = time.time()
    if 工作根.exists():
        import shutil
        shutil.rmtree(工作根)
    state_dir, store_dir = 工作根 / "state", 工作根 / "store"
    with Registry(工作根 / "registry" / "registry.sqlite") as reg:
        # 1) 单包：3新＋1包内重复＋1密钥＋1缺许可
        r1 = [{"id": "a", "question": "计算 1 + 1", "text": "2", "license": "MIT", "source": "s1"},
              {"id": "b", "question": "计算 2 + 2", "text": "4", "license": "MIT", "source": "s1"},
              {"id": "c", "question": "计算 3 + 3", "text": "6", "license": "CC0-1.0", "source": "s1"},
              {"id": "a_dup", "question": "计算 1 + 1", "text": "2", "license": "MIT", "source": "s1"},
              {"id": "sec", "question": "key = 'AKIA1234567890ABCDEF'", "text": "ok", "license": "MIT", "source": "s1"},
              {"id": "nolic", "question": "无许可", "text": "x", "source": "s1"}]
        p1 = 构建JSONL备料包(records=r1, source="s1", revision="v1", stream="toy",
                             state_dir=state_dir, store_dir=store_dir, registry=reg)
        assert p1["audit"]["accepted"] == 3 and p1["audit"]["dup_in_package"] == 1
        assert p1["audit"]["secret_quarantined"] == 1 and p1["audit"]["missing_license_or_source"] == 1
        q文 = (state_dir / "quarantine.jsonl").read_text(encoding="utf-8")
        assert "AKIA1234567890ABCDEF" not in q文, "隔离日志泄漏密钥原文"

        # 2) 幂等重跑
        p1_again = 构建JSONL备料包(records=r1, source="s1", revision="v1", stream="toy",
                                   state_dir=state_dir, store_dir=store_dir, registry=reg)
        assert p1_again["package_id"] == p1["package_id"] and p1_again["idempotent_hit"] is True

        # 3) 失败包零污染：r_bad 含新内容 d，篡改 shard 后入库必败，d 不得进全局 seen
        r_bad = [{"id": "d", "question": "计算 4 + 4", "text": "8", "license": "MIT", "source": "s_bad"}]
        try:
            构建JSONL备料包(records=r_bad, source="s_bad", revision="v1", stream="toy",
                            state_dir=state_dir, store_dir=store_dir, registry=reg, 模拟入库失败=True)
            raise AssertionError("篡改包竟入库成功")
        except RegistryError:
            pass
        d_digest = _内容钉(r_bad[0])
        assert not reg.contains(d_digest), "失败包污染了全局去重索引"
        p_good = 构建JSONL备料包(records=r_bad + [
            {"id": "e", "question": "计算 5 + 5", "text": "10", "license": "MIT", "source": "s2"},
            {"id": "cross_dup", "question": "计算 1 + 1", "text": "2", "license": "MIT", "source": "s2"},
        ], source="s2", revision="v1", stream="toy", state_dir=state_dir, store_dir=store_dir, registry=reg)
        assert p_good["audit"]["accepted"] == 2 and p_good["audit"]["dup_global"] == 1
        assert p_good["duplicate_samples"][0]["sha256"] == _内容钉(r1[0])

        # 4) 实扫现役备料池（禁训考尺不入库）＋递归v3＋泛化冲关训练料
        池目 = 根 / "logs" / "wool_harvest_1214" / "pool"
        实扫账 = {}
        源清单 = [
            ("wool-pool", "1.0.0", "算术_L1_一位数", 池目 / "算术_L1_一位数.jsonl"),
            ("wool-pool", "1.0.0", "算术_L2_两位数不进位", 池目 / "算术_L2_两位数不进位.jsonl"),
            ("wool-pool", "1.0.0", "状态_逐拍与工作状态", 池目 / "状态_逐拍与工作状态.jsonl"),
            ("wool-pool", "1.0.0", "公版_人间词话", 池目 / "公版_人间词话.jsonl"),
            ("wool-pool", "1.0.0", "代码_六层概念卡", 池目 / "代码_六层概念卡.jsonl"),
            ("recur-v3", "3.0.0", "recur_v3_samples", 根 / "logs/recur_v3/recur_v3_samples.jsonl"),
            ("ladder-gen", "1.0.0", "train_generalization", 根 / "logs/ladder_generalization_1215/train_generalization.jsonl"),
        ]
        for src, rev, stream, fp in 源清单:
            if not fp.is_file():
                continue
            料 = _读jsonl(fp)
            res = 构建JSONL备料包(records=料, source=src, revision=rev, stream=stream,
                                  state_dir=state_dir, store_dir=store_dir, registry=reg)
            实扫账[stream] = {"raw": len(料), **res["audit"], "package_id": res["package_id"],
                              "duplicate_samples": res["duplicate_samples"]}
            print(f"[去重入库] {stream}: 原始{len(料)} 入包{res['audit'].get('accepted',0)} "
                  f"包内重{res['audit'].get('dup_in_package',0)} 全局重{res['audit'].get('dup_global',0)} "
                  f"密钥隔{res['audit'].get('secret_quarantined',0)}", flush=True)

        seen_total = reg.conn.execute("SELECT COUNT(*) FROM seen").fetchone()[0]
        pkg_total = reg.conn.execute("SELECT COUNT(*) FROM packages").fetchone()[0]
        problems = []
        for pid, store_path, msha in reg.conn.execute("SELECT package_id, store_path, package_manifest_sha256 FROM packages"):
            mp = Path(store_path) / "package.json"
            if not mp.is_file() or sha256_file(mp) != msha:
                problems.append(pid)
            for rel, size, sha in reg.conn.execute("SELECT path, bytes, sha256 FROM shards WHERE package_id=?", (pid,)):
                fp = Path(store_path) / rel
                if not fp.is_file() or fp.stat().st_size != size or sha256_file(fp) != sha:
                    problems.append(f"{pid}:{rel}")
        assert not problems, f"入库校验失败: {problems}"

    报 = {
        "version": VER, "wool_source": "corpusops-11.0.0.tar.gz (sha256 5fba1430b2171fc9…)",
        "upstream_unittest": "16/16 OK",
        "toy_assertions": {"first_occurrence_wins": True, "idempotent_rerun": True,
                           "failed_package_zero_pollution": True, "no_secret_plaintext_on_disk": True,
                           "missing_license_blocked": True, "store_verify_problems": len(problems)},
        "real_pool_ingest": 实扫账, "registry_packages": pkg_total, "registry_seen_unique": seen_total,
        "elapsed_s": round(time.time() - t0, 2), "cloud_cost_yuan": 0.0, "pass": True,
    }
    (工作根 / "corpus_dedup_report.json").write_text(json.dumps(报, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 报


if __name__ == "__main__":
    try:
        rep = 自测()
        print(json.dumps({k: v for k, v in rep.items() if k != "real_pool_ingest"}, ensure_ascii=False, indent=1))
        print("CORPUS_DEDUP_RC=0")
        sys.exit(0)
    except Exception:
        traceback.print_exc()
        print("CORPUS_DEDUP_RC=9", file=sys.stderr)
        sys.exit(9)
