# -*- coding: utf-8 -*-
"""本机语言记忆归档：SQLite 长期保存单聊/群聊，不参与知识库索引。

设计边界：
- 当前群聊 JSON 只保留最近 500 条；归档库不随“清空当前群聊”删除。
- 消息 ID 去重；删除时同时留下墓碑，防止旧配置迁移把已删消息重新导入。
- 暂停后不接收新消息，也不在恢复后补录暂停期间的消息。
- 不保存成员 API Key、总线令牌或附件全文；调用方只传入应显示的消息正文。
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import runtime_paths

ARCHIVE_DIRNAME = "记忆归档"
DB_NAME = "记忆归档.sqlite3"
SCHEMA_VERSION = 1
MAX_EXPORT = 50000


class ArchiveError(RuntimeError):
    pass


def archive_dir():
    return Path(runtime_paths.data_dir()) / ARCHIVE_DIRNAME


def new_message_id():
    return uuid.uuid4().hex


def _as_float(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class MemoryArchive:
    def __init__(self, db_path=None):
        self.path = Path(db_path).expanduser() if db_path else archive_dir() / DB_NAME
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.path.parent, 0o700)
        except OSError:
            pass
        self._initialize()

    @contextmanager
    def _db(self):
        conn = sqlite3.connect(str(self.path), timeout=8.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=8000")
        try:
            conn.execute("PRAGMA synchronous=FULL")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _initialize(self):
        with self._lock, self._db() as conn:
            conn.execute("PRAGMA journal_mode=DELETE")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    session_title TEXT NOT NULL DEFAULT '',
                    role TEXT NOT NULL,
                    name TEXT NOT NULL,
                    content TEXT NOT NULL,
                    ts REAL NOT NULL,
                    archived_at REAL NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS deleted_ids (
                    id TEXT PRIMARY KEY,
                    deleted_at REAL NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_ts ON messages(ts DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, ts)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_source ON messages(source, ts DESC)")
            conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES('schema_version', ?)",
                         (str(SCHEMA_VERSION),))
            conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES('enabled', '1')")
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def get_meta(self, key, default=""):
        with self._lock, self._db() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key=?", (str(key),)).fetchone()
        return row["value"] if row else default

    def set_meta(self, key, value):
        with self._lock, self._db() as conn:
            conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)",
                         (str(key), str(value)))

    def enabled(self):
        return self.get_meta("enabled", "1") == "1"

    def set_enabled(self, enabled):
        with self._lock, self._db() as conn:
            conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('enabled', ?)",
                         ("1" if enabled else "0",))
        return bool(enabled)

    def add_message(self, message, source, session_id, session_title=""):
        """归档一条消息。重复 ID、已删除 ID 或暂停期间均返回 False。"""
        if not isinstance(message, dict):
            raise ArchiveError("归档消息必须是对象")
        source = str(source or "").strip()
        if source not in ("group", "chat"):
            raise ArchiveError("归档来源只能是 group/chat")
        content = str(message.get("content") or "")
        if not content.strip():
            return False
        message_id = str(message.get("id") or "").strip() or new_message_id()
        session_id = str(session_id or "default").strip()[:160]
        role = str(message.get("role") or "assistant")[:30]
        name = str(message.get("name") or "成员")[:120]
        ts = _as_float(message.get("ts"), time.time()) or time.time()
        with self._lock, self._db() as conn:
            enabled = conn.execute("SELECT value FROM meta WHERE key='enabled'").fetchone()
            if not enabled or enabled["value"] != "1":
                return False
            if conn.execute("SELECT 1 FROM deleted_ids WHERE id=?", (message_id,)).fetchone():
                return False
            cur = conn.execute("""
                INSERT OR IGNORE INTO messages(
                    id, source, session_id, session_title, role, name,
                    content, ts, archived_at)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (message_id, source, session_id, str(session_title or "")[:240],
                  role, name, content, ts, time.time()))
            return cur.rowcount == 1

    def add_messages(self, messages, source, session_id, session_title=""):
        count = 0
        for message in messages:
            count += int(self.add_message(message, source, session_id, session_title))
        return count

    @staticmethod
    def _filters(query):
        where = []
        params = []
        text = str(query.get("text") or "").strip()
        if text:
            terms = [x for x in text.split() if x]
            for term in terms:
                needle = term.lower()
                where.append("(instr(lower(content), ?) > 0 OR instr(lower(name), ?) > 0 "
                             "OR instr(lower(session_title), ?) > 0)")
                params.extend([needle, needle, needle])
        source = str(query.get("source") or "").strip()
        if source:
            if source not in ("group", "chat"):
                raise ArchiveError("未知归档来源")
            where.append("source=?")
            params.append(source)
        member = str(query.get("member") or "").strip()
        if member:
            where.append("name=?")
            params.append(member)
        session_id = str(query.get("session_id") or "").strip()
        if session_id:
            where.append("session_id=?")
            params.append(session_id)
        date_from = str(query.get("date_from") or "").strip()
        date_to = str(query.get("date_to") or "").strip()
        if date_from:
            try:
                start = datetime.strptime(date_from, "%Y-%m-%d").timestamp()
            except ValueError as exc:
                raise ArchiveError("开始日期格式应为 YYYY-MM-DD") from exc
            where.append("ts>=?")
            params.append(start)
        if date_to:
            try:
                end = datetime.strptime(date_to, "%Y-%m-%d").timestamp() + 86400
            except ValueError as exc:
                raise ArchiveError("结束日期格式应为 YYYY-MM-DD") from exc
            where.append("ts<?")
            params.append(end)
        if date_from and date_to and date_from > date_to:
            raise ArchiveError("开始日期不能晚于结束日期")
        return (" WHERE " + " AND ".join(where) if where else ""), params

    @staticmethod
    def _row(row):
        return {
            "id": row["id"], "source": row["source"],
            "session_id": row["session_id"], "session_title": row["session_title"],
            "role": row["role"], "name": row["name"], "content": row["content"],
            "ts": row["ts"], "archived_at": row["archived_at"],
        }

    def query(self, limit=1000, offset=0, **filters):
        try:
            limit = max(1, min(int(limit), MAX_EXPORT))
            offset = max(0, int(offset))
        except (TypeError, ValueError) as exc:
            raise ArchiveError("归档分页参数无效") from exc
        clause, params = self._filters(filters)
        with self._lock, self._db() as conn:
            total = conn.execute("SELECT COUNT(*) AS n FROM messages" + clause, params).fetchone()["n"]
            rows = conn.execute(
                "SELECT * FROM messages" + clause + " ORDER BY ts DESC, rowid DESC LIMIT ? OFFSET ?",
                params + [limit, offset]).fetchall()
        return {"total": total, "rows": [self._row(r) for r in rows],
                "limit": limit, "offset": offset}

    def sessions(self, limit=500):
        with self._lock, self._db() as conn:
            rows = conn.execute("""
                SELECT session_id, source, MAX(session_title) AS session_title,
                       MIN(ts) AS started_at, MAX(ts) AS last_ts, COUNT(*) AS count
                FROM messages GROUP BY session_id, source
                ORDER BY last_ts DESC LIMIT ?
            """, (max(1, min(int(limit), 2000)),)).fetchall()
        return [dict(r) for r in rows]

    def members(self):
        with self._lock, self._db() as conn:
            rows = conn.execute("SELECT DISTINCT name FROM messages ORDER BY name").fetchall()
        return [r["name"] for r in rows]

    def session_messages(self, session_id):
        session_id = str(session_id or "").strip()
        if not session_id:
            raise ArchiveError("未选择归档会话")
        with self._lock, self._db() as conn:
            rows = conn.execute(
                "SELECT * FROM messages WHERE session_id=? ORDER BY ts, rowid",
                (session_id,)).fetchall()
        return [self._row(r) for r in rows]

    def stats(self):
        with self._lock, self._db() as conn:
            row = conn.execute("""
                SELECT COUNT(*) AS messages, COUNT(DISTINCT session_id) AS sessions,
                       MIN(ts) AS first_ts, MAX(ts) AS last_ts
                FROM messages
            """).fetchone()
            enabled = conn.execute("SELECT value FROM meta WHERE key='enabled'").fetchone()["value"]
        return {"messages": row["messages"], "sessions": row["sessions"],
                "first_ts": row["first_ts"], "last_ts": row["last_ts"],
                "enabled": enabled == "1", "path": str(self.path)}

    def _tombstone(self, conn, ids):
        now = time.time()
        conn.executemany("INSERT OR REPLACE INTO deleted_ids(id, deleted_at) VALUES(?, ?)",
                         [(str(mid), now) for mid in ids if mid])

    def delete_messages(self, message_ids):
        ids = [str(x) for x in message_ids if str(x or "").strip()]
        if not ids:
            return 0
        with self._lock, self._db() as conn:
            self._tombstone(conn, ids)
            cur = conn.executemany("DELETE FROM messages WHERE id=?", [(mid,) for mid in ids])
            return max(0, cur.rowcount)

    def delete_session(self, session_id):
        rows = self.session_messages(session_id)
        ids = [r["id"] for r in rows]
        with self._lock, self._db() as conn:
            self._tombstone(conn, ids)
            cur = conn.execute("DELETE FROM messages WHERE session_id=?", (str(session_id),))
            return cur.rowcount

    def wipe_all(self):
        """删除全部正文，同时保留现有消息墓碑，避免旧群聊再次导入。"""
        with self._lock, self._db() as conn:
            ids = [r["id"] for r in conn.execute("SELECT id FROM messages").fetchall()]
            self._tombstone(conn, ids)
            count = conn.execute("DELETE FROM messages").rowcount
            return count

    def export(self, destination, fmt="markdown", **filters):
        fmt = "json" if str(fmt).lower() == "json" else "markdown"
        result = self.query(limit=MAX_EXPORT, **filters)
        rows = list(reversed(result["rows"]))  # 导出按时间正序，阅读/恢复更自然。
        destination = Path(destination).expanduser()
        destination.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "json":
            payload = {
                "format": "XiaoMoXing-MemoryArchive",
                "version": SCHEMA_VERSION,
                "exported_at": time.time(),
                "count": len(rows),
                "total_matched": result["total"],
                "messages": rows,
            }
            text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        else:
            lines = [
                "# 小模型 · 本地记忆归档", "",
                f"导出时间：{time.strftime('%Y-%m-%d %H:%M:%S')}",
                f"本文件消息数：{len(rows)}；筛选命中总数：{result['total']}", "",
                "> 仅含已归档的对话正文与来源标记，不含 API Key、总线令牌或附件全文。", "",
            ]
            current_session = None
            for msg in rows:
                if msg["session_id"] != current_session:
                    current_session = msg["session_id"]
                    lines += ["---", "", f"## {msg['session_title'] or current_session}", ""]
                stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(msg["ts"]))
                source = "群聊" if msg["source"] == "group" else "单聊"
                lines += [f"### {stamp} · {msg['name']} · {source}", "",
                          str(msg["content"]), "",
                          f"<!-- message_id: {msg['id']} -->", ""]
            if not rows:
                lines += ["（当前筛选条件下没有归档消息。）", ""]
            text = "\n".join(lines)
        tmp = destination.with_name(destination.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, destination)
        return {"path": str(destination), "count": len(rows),
                "total": result["total"], "truncated": result["total"] > len(rows)}
