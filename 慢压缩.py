# -*- coding: utf-8 -*-
"""同一个 EVA 的工作区与后台低速压缩队列。

工作区暂存不是长期记忆；显式提交压入的真实事件才进入队列。队列只负责调度，
实际权写仍由接口总线的 chat_ingest 与唯一记忆账完成，不加载外部模型。
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid


class 慢压缩工作区:
    def __init__(self, 路径, 压入回调, 间隔秒=1.0, 批压入回调=None):
        self.路径 = os.path.abspath(路径)
        self.压入回调 = 压入回调
        self.批压入回调 = 批压入回调
        self.间隔秒 = max(0.0, float(间隔秒))
        self._线程 = None
        self._停止 = threading.Event()
        self._唤醒 = threading.Condition()
        self._线程锁 = threading.Lock()
        os.makedirs(os.path.dirname(self.路径), exist_ok=True)
        self._建库()

    def _连接(self):
        c = sqlite3.connect(self.路径, timeout=30.0)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA busy_timeout=30000")
        return c

    def _建库(self):
        with self._连接() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS 工作区(
                序 INTEGER PRIMARY KEY AUTOINCREMENT,
                id TEXT NOT NULL UNIQUE,
                批ID TEXT NOT NULL DEFAULT '',
                类 TEXT NOT NULL,
                文 TEXT NOT NULL,
                源 TEXT NOT NULL,
                载荷 TEXT NOT NULL,
                状态 TEXT NOT NULL,
                创建 REAL NOT NULL,
                更新 REAL NOT NULL,
                工人 TEXT NOT NULL DEFAULT '',
                租约 REAL NOT NULL DEFAULT 0,
                尝试 INTEGER NOT NULL DEFAULT 0,
                错误 TEXT NOT NULL DEFAULT '',
                结果 TEXT NOT NULL DEFAULT '' )""")
            c.execute("CREATE INDEX IF NOT EXISTS 工作区状态序 ON 工作区(状态,序)")
            c.execute("CREATE INDEX IF NOT EXISTS 工作区类序 ON 工作区(类,序)")
            列 = {str(r["name"]) for r in c.execute("PRAGMA table_info(工作区)").fetchall()}
            if "批ID" not in 列:
                c.execute("ALTER TABLE 工作区 ADD COLUMN 批ID TEXT NOT NULL DEFAULT ''")
            c.execute("CREATE INDEX IF NOT EXISTS 工作区批序 ON 工作区(批ID,序)")

    @staticmethod
    def _文行(row, 含载荷=False):
        if row is None:
            return None
        出 = {"序": int(row["序"]), "id": str(row["id"]), "批ID": str(row["批ID"] or ""),
              "类": str(row["类"]), "文": str(row["文"]), "源": str(row["源"]), "状态": str(row["状态"]),
              "创建": float(row["创建"]), "更新": float(row["更新"]),
              "尝试": int(row["尝试"]), "错误": str(row["错误"] or "")}
        if row["结果"]:
            try:
                出["结果"] = json.loads(row["结果"])
            except Exception:
                出["结果"] = {"状态": "ERROR", "错误": "队列回执损坏"}
        if 含载荷:
            出["载荷"] = json.loads(row["载荷"] or "{}")
        return 出

    def _写入(self, 文, 源, 载荷, 类):
        文 = str(文 or "").strip()
        if not 文:
            raise ValueError("工作区文本不能为空")
        if not isinstance(载荷, dict):
            raise ValueError("工作区载荷必须是字典")
        事件 = "WS-" + uuid.uuid4().hex
        now = time.time()
        状态 = "待压入" if 类 == "待压入事件" else "仅工作区"
        with self._连接() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("INSERT INTO 工作区(id,批ID,类,文,源,载荷,状态,创建,更新) VALUES(?,?,?,?,?,?,?,?,?)",
                      (事件, str(载荷.get("_慢压批ID") or ""), 类, 文, str(源 or "工作区"),
                       json.dumps(载荷, ensure_ascii=False, sort_keys=True), 状态, now, now))
            序 = int(c.execute("SELECT last_insert_rowid()").fetchone()[0])
            c.commit()
        if 类 == "待压入事件":
            self.唤醒()
        return {"工作区事件": 事件, "序": 序, "文": 文, "状态": 状态,
                "类": 类, "原件保留": True}

    def 暂存(self, 文, 源="工作区", 载荷=None):
        """只堆叠当前工作，不进入长期记忆压缩队列。"""
        return self._写入(文, 源, dict(载荷 or {}), "工作区暂存")

    def 提交(self, 文, 源="真人", 载荷=None):
        """显式真实事件进入慢压缩队列；不按正负或好坏筛掉。"""
        return self._写入(文, 源, dict(载荷 or {}), "待压入事件")

    def 提交批(self, 件们):
        """同一现实轮的独立事件共享批号；每件各有WS-ID，worker整批领取。"""
        件 = list(件们 or [])
        if not 件:
            return {"批ID": "", "提交": []}
        批ID = "WB-" + uuid.uuid4().hex
        now = time.time()
        提交 = []
        with self._连接() as c:
            c.execute("BEGIN IMMEDIATE")
            for 原 in 件:
                文 = str((原 or {}).get("文") or "").strip()
                if not 文:
                    raise ValueError("工作区文本不能为空")
                载荷 = dict((原 or {}).get("载荷") or {})
                载荷["_慢压批ID"] = 批ID
                事件 = "WS-" + uuid.uuid4().hex
                c.execute("INSERT INTO 工作区(id,批ID,类,文,源,载荷,状态,创建,更新) VALUES(?,?,?,?,?,?,?,?,?)",
                          (事件, 批ID, "待压入事件", 文, str(原.get("源") or "真人"),
                           json.dumps(载荷, ensure_ascii=False, sort_keys=True), "待压入", now, now))
                序 = int(c.execute("SELECT last_insert_rowid()").fetchone()[0])
                提交.append({"工作区事件": 事件, "序": 序, "文": 文, "状态": "待压入",
                            "类": "待压入事件", "批ID": 批ID, "原件保留": True})
            c.commit()
        self.唤醒()
        return {"批ID": 批ID, "提交": 提交}

    def 状态(self):
        with self._连接() as c:
            rows = c.execute("SELECT 状态,COUNT(*) AS n FROM 工作区 GROUP BY 状态").fetchall()
            数 = {str(r["状态"]): int(r["n"]) for r in rows}
            最近 = c.execute("SELECT * FROM 工作区 ORDER BY 序 DESC LIMIT 1").fetchone()
        alive = bool(self._线程 and self._线程.is_alive())
        return {"待压入": 数.get("待压入", 0), "压入中": 数.get("压入中", 0),
                "已压入": 数.get("已压入", 0), "失败": 数.get("失败", 0),
                "仅工作区": 数.get("仅工作区", 0), "后台运行": alive,
                "间隔秒": self.间隔秒, "数据库": os.path.basename(self.路径),
                "最近": self._文行(最近), "外部模型": False,
                "重要性口径": "显式提交压入即入队；未设置自动重要性阈值，不按正负筛选"}

    def 最近(self, 上限=50):
        上限 = max(1, min(int(上限), 200))
        with self._连接() as c:
            rows = c.execute("SELECT * FROM 工作区 ORDER BY 序 DESC LIMIT ?", (上限,)).fetchall()
        return [self._文行(r) for r in rows]

    def 读(self, 事件们):
        ids = [str(x) for x in (事件们 or [])]
        if not ids:
            return []
        marks = ",".join("?" for _ in ids)
        with self._连接() as c:
            rows = c.execute("SELECT * FROM 工作区 WHERE id IN (%s)" % marks, ids).fetchall()
        表 = {str(r["id"]): self._文行(r, 含载荷=True) for r in rows}
        return [表.get(x) or {"id": x, "状态": "缺失"} for x in ids]

    def 领取(self):
        """单件领单件；同批号一次领齐，多个worker也不能拆走彼此的并列项。"""
        now = time.time()
        工人 = uuid.uuid4().hex
        with self._连接() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("""SELECT * FROM 工作区
                WHERE 状态='待压入' OR (状态='压入中' AND 租约<?)
                ORDER BY 序 LIMIT 1""", (now,)).fetchone()
            if row is None:
                c.commit()
                return None
            批ID = str(row["批ID"] or "")
            if 批ID:
                rows = c.execute("""SELECT * FROM 工作区 WHERE 批ID=?
                    AND (状态='待压入' OR (状态='压入中' AND 租约<?)) ORDER BY 序""",
                                 (批ID, now)).fetchall()
            else:
                rows = [row]
            for 项 in rows:
                c.execute("UPDATE 工作区 SET 状态='压入中',工人=?,租约=?,更新=?,尝试=尝试+1,错误='' WHERE 序=?",
                          (工人, now + 60.0, now, int(项["序"])))
            c.commit()
            序们 = [int(x["序"]) for x in rows]
            marks = ",".join("?" for _ in 序们)
            新 = c.execute("SELECT * FROM 工作区 WHERE 序 IN (%s) ORDER BY 序" % marks, 序们).fetchall()
        出 = [self._文行(x, 含载荷=True) | {"工人": 工人} for x in 新]
        return 出 if 批ID else 出[0]

    def 完成(self, 项, 结果):
        with self._连接() as c:
            c.execute("BEGIN IMMEDIATE")
            n = c.execute("""UPDATE 工作区 SET 状态='已压入',结果=?,错误='',更新=?,租约=0
                WHERE 序=? AND 工人=? AND 状态='压入中'""",
                (json.dumps(结果, ensure_ascii=False), time.time(), int(项["序"]), str(项["工人"]))).rowcount
            c.commit()
        if n != 1:
            raise RuntimeError("慢压缩完成回执与领取租约不符")

    def 失败(self, 项, 错误):
        with self._连接() as c:
            c.execute("UPDATE 工作区 SET 状态='失败',错误=?,更新=?,租约=0 WHERE 序=? AND 工人=? AND 状态='压入中'",
                      (str(错误), time.time(), int(项["序"]), str(项["工人"])))
            c.commit()

    def 重试失败(self):
        with self._连接() as c:
            n = c.execute("UPDATE 工作区 SET 状态='待压入',错误='',更新=?,工人='',租约=0 WHERE 状态='失败'",
                          (time.time(),)).rowcount
            c.commit()
        self.唤醒()
        return int(n)

    def 压入一条(self):
        项 = self.领取()
        if 项 is None:
            return None
        if isinstance(项, list):
            try:
                if self.批压入回调 is not None:
                    结果们 = self.批压入回调(项)
                else:
                    结果们 = [self.压入回调(x) for x in 项]
                if not isinstance(结果们, list) or len(结果们) != len(项) or not all(
                        isinstance(x, dict) for x in 结果们):
                    raise TypeError("慢压缩批回调必须按原顺序返回等长字典回执")
                for x, 结果 in zip(项, 结果们):
                    self.完成(x, 结果)
                return {"id": 项[0]["id"], "批ID": 项[0].get("批ID"), "状态": "已压入",
                        "结果": 结果们, "批": [{"id": x["id"], "状态": "已压入"} for x in 项]}
            except Exception as exc:
                for x in 项:
                    self.失败(x, "%s: %s" % (type(exc).__name__, exc))
                return {"id": 项[0]["id"], "批ID": 项[0].get("批ID"), "状态": "失败", "错误": str(exc)}
        try:
            结果 = self.压入回调(项)
            if not isinstance(结果, dict):
                raise TypeError("慢压缩回调必须返回字典回执")
            self.完成(项, 结果)
            return {"id": 项["id"], "状态": "已压入", "结果": 结果}
        except Exception as exc:
            self.失败(项, "%s: %s" % (type(exc).__name__, exc))
            return {"id": 项["id"], "状态": "失败", "错误": str(exc)}

    def _循环(self):
        while not self._停止.is_set():
            项 = self.压入一条()
            if 项 is None:
                with self._唤醒:
                    self._唤醒.wait(timeout=max(0.05, self.间隔秒))
            elif self.间隔秒:
                # 每条之间真实让出时间；低速只调事件沉淀，不阻塞工作区暂存。
                self._停止.wait(self.间隔秒)

    def 启动(self):
        with self._线程锁:
            if self._线程 and self._线程.is_alive():
                return False
            self._停止.clear()
            self._线程 = threading.Thread(target=self._循环, name="EVA慢压缩", daemon=True)
            self._线程.start()
            return True

    def 唤醒(self):
        with self._唤醒:
            self._唤醒.notify_all()

    def 等待(self, 事件们, 超时=120.0):
        ids = [str(x) for x in (事件们 or [])]
        截止 = time.monotonic() + max(0.0, float(超时))
        while True:
            rows = self.读(ids)
            if all(r.get("状态") in ("已压入", "失败", "缺失") for r in rows):
                坏 = [r for r in rows if r.get("状态") != "已压入"]
                if 坏:
                    raise RuntimeError("慢压缩未成功：" + json.dumps(坏, ensure_ascii=False))
                return rows
            if time.monotonic() >= 截止:
                raise TimeoutError("等待慢压缩超时：" + json.dumps(rows, ensure_ascii=False))
            time.sleep(0.02)
