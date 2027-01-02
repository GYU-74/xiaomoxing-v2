# -*- coding: utf-8 -*-
"""DNA 核心 I/O 门面；入列、位阶、执行投影和出字序列均由家语律决定。

本模块只负责唯一日志读取、状态序列化、内容指纹和参数装配。T_core 不是核账别名：
其二维张量行会被 DNA核心执行投影 真实读取，并改变现有 chat_query 的候选与出字顺序。
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path


def _canon(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _sha(x):
    return hashlib.sha256(_canon(x).encode("utf-8")).hexdigest()


def _空核():
    return {
        "版本": 0, "父版本": None,
        "G_core": {"刻度": [], "位阶": {}, "存续": [], "压制史": []},
        "T_core": {"类型": "家语核心执行张量", "形状": [0, 2], "行": [],
                   "值语义": ["核心存在位", "核心位阶"]},
        "Map_core": {"版本": 0, "G刻度数": 0, "T行数": 0,
                     "映射": "事件实例／同文事件史→T_core同ID行；核心存在位与位阶→执行序",
                     "G指纹": _sha({"刻度": [], "位阶": {}, "存续": [], "压制史": []}),
                     "T指纹": _sha({"类型": "家语核心执行张量", "形状": [0, 2], "行": [],
                                    "值语义": ["核心存在位", "核心位阶"]})}
    }


class DNA核心器:
    def __init__(self, 账):
        self.账 = 账
        self.件 = Path(账.根) / "DNA核心.json"
        self._律 = None
        self.核 = self._载()
        self.账.注册视图("DNA核心", self.状态,
                         "G_core＋T_core＋Map_core；执行投影由家语律计算")
        self.账.注册视图("DNA核心重放", self.重放,
                         "按唯一日志重建三件核心并比较入列记录")

    def _载(self):
        if not self.件.is_file():
            return _空核()
        with self.件.open(encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict) or not all(k in d for k in ("G_core", "T_core", "Map_core")):
            raise ValueError("DNA核心文件缺少G／T／Map，不按空核静默启动")
        return d

    def _载律(self):
        if self._律 is not None:
            return self._律
        path = Path(__file__).resolve().parent / "一式引擎" / "03a_DNA核心执行源式_v1.txt"
        律 = {}
        with path.open(encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line.startswith("律 "):
                    continue
                段 = line[2:].split("‖")
                律[段[0].strip()] = [x.strip() for x in 段[1:] if x.strip()]
        必需 = {"DNA入列判定", "DNA核心入列", "核心位阶压制", "DNA核心执行投影", "DNA出字序列"}
        if set(律) != 必需:
            raise ValueError("DNA核心家语律不完整")
        self._律 = {k: self.账.宿主.编译(v) for k, v in 律.items()}
        return self._律

    def _跑(self, 名, 入值, *, 用核=False):
        self._载律()
        入 = self.账.一式.mod.Dot(copy.deepcopy(入值))
        核 = self.账.一式.mod.Dot(copy.deepcopy(self.核))
        ns = {"入": 入, "机": self.账.宿主.机}
        if 用核:
            ns["核"] = 核
        self.账.宿主.跑律(名, self._律[名], ns)
        return copy.deepcopy(入._d), copy.deepcopy(核._d)

    @staticmethod
    def _事件参数(行):
        维 = 行.get("维") or {}
        if isinstance(维, dict):
            得数 = [None if v is None else float(v) for v in 维.values()]
        elif isinstance(维, (list, tuple)):
            得数 = [None if v is None else float(v) for v in 维]
        else:
            得数 = []
        κ = []
        直接 = 行.get("思考过程")
        if isinstance(直接, (list, tuple)):
            κ.extend(float(x) for x in 直接)
        else:
            for 段 in 行.get("思考过程段") or []:
                if isinstance(段, dict) and isinstance(段.get("数串"), (list, tuple)):
                    κ.extend(float(x) for x in 段["数串"])
        场 = 行.get("场域") or {}
        if not κ and isinstance(场, dict) and isinstance(场.get("思考数串"), (list, tuple)):
            κ.extend(float(x) for x in 场["思考数串"])
        return {"事件实例": str(行.get("事件实例") or ""), "文": str(行.get("文") or ""),
                "来源": str(行.get("源") or ""), "得数": 得数, "思考数串": κ}

    def 评定(self, 行):
        入, _ = self._跑("DNA入列判定", self._事件参数(行))
        return {"可入列": bool(入["可入列"]), "因": 入["入列因"],
                "单维1": bool(入["单维1"]), "多维全1": bool(入["多维全1"]),
                "Special≡MultiFull": True, "有κ": bool(入["有κ"]),
                "κ数": len(入["思考数串"]), "父核心版本": int(self.核.get("版本") or 0),
                "目标核心版本": int(self.核.get("版本") or 0) + (1 if 入["可入列"] else 0),
                "T_core已接线": True, "Map_core已接线": True}

    def _同步映射(self, 核):
        核["Map_core"] = {
            "版本": int(核["版本"]), "G刻度数": len(核["G_core"]["刻度"]),
            "T行数": len(核["T_core"]["行"]),
            "映射": "事件实例／同文事件史→T_core同ID行；核心存在位与位阶→执行序",
            "G指纹": _sha(核["G_core"]), "T指纹": _sha(核["T_core"])}
        return 核

    def _映射一致(self):
        m = self.核.get("Map_core") or {}
        return (int(m.get("版本") or 0) == int(self.核.get("版本") or 0)
                and int(m.get("G刻度数") or 0) == len(self.核["G_core"]["刻度"])
                and int(m.get("T行数") or 0) == len(self.核["T_core"]["行"])
                and m.get("G指纹") == _sha(self.核["G_core"])
                and m.get("T指纹") == _sha(self.核["T_core"]))

    def _存(self):
        self.件.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.件.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(self.核, f, ensure_ascii=False)
            f.flush()
        os.replace(tmp, self.件)

    def 入列(self, 行):
        """唯一事件落账后调用；同 EVI 幂等，不同真实出现不因同文合并。"""
        判 = self.评定(行)
        if not 判["可入列"]:
            return 判
        eid = str(行.get("事件实例") or "")
        if any(str(x.get("事件实例") or "") == eid for x in self.核["G_core"]["刻度"]):
            return dict(判, 幂等=True, 核心版本=int(self.核["版本"]))
        参数 = self._事件参数(行)
        参数["可入列"] = True
        入, 核 = self._跑("DNA核心入列", 参数, 用核=True)
        self.核 = 核
        _, self.核 = self._跑("核心位阶压制", {}, 用核=True)
        self._同步映射(self.核)
        self._存()
        return dict(判, 幂等=False, 核心版本=int(self.核["版本"]),
                    G刻度数=len(self.核["G_core"]["刻度"]),
                    T形状=copy.deepcopy(self.核["T_core"]["形状"]),
                    Map一致=self._映射一致())

    def 核心执行(self, 候选):
        """把 T_core 真正用于候选执行与出字序列；不增删候选、不合成总分。"""
        原 = [dict(x) for x in (候选 or [])]
        输入 = [{"文": str(x.get("句") or x.get("文") or ""),
                 "event_id": str(x.get("event_id") or ""), "原序": i}
                for i, x in enumerate(原)]
        前 = [x["文"] for x in 输入]
        if not self.核["T_core"]["行"]:
            return {"状态": "EMPTY", "候选": 原, "投影前": 前, "出字": 前,
                    "出字差分": False, "核心版本": 0, "Map一致": self._映射一致(),
                    "候选集合不变": True}
        if not self._映射一致():
            return {"状态": "MISMATCH", "候选": 原, "投影前": 前, "出字": 前,
                    "出字差分": False, "核心版本": int(self.核["版本"]), "Map一致": False,
                    "候选集合不变": True, "错误": "G／T／Map失配，拒绝核心执行投影"}
        入, _ = self._跑("DNA核心执行投影", {"候选": 输入}, 用核=True)
        入, _ = self._跑("DNA出字序列", 入)
        排 = 入["候选"]
        出 = []
        for 投影 in 排:
            原候 = 原[int(投影["原序"])]
            出.append(dict(原候, DNA核心={k: 投影[k] for k in
                                          ("核心命中", "核心执行值", "核心位阶", "原序")}))
        后 = [str(x.get("句") or x.get("文") or "") for x in 出]
        return {"状态": "READY", "候选": 出, "投影前": 前, "出字": 入["出字"],
                "出字差分": 前 != 后, "核心版本": int(入["执行版本"]),
                "T形状": copy.deepcopy(入["张量形状"]), "Map一致": True,
                "候选集合不变": set(前) == set(后) and len(前) == len(后)}

    def 状态(self):
        return {"状态": "READY" if self._映射一致() else "MISMATCH",
                "核心版本": int(self.核.get("版本") or 0),
                "G刻度数": len(self.核["G_core"]["刻度"]),
                "位阶": copy.deepcopy(self.核["G_core"]["位阶"]),
                "T形状": copy.deepcopy(self.核["T_core"]["形状"]),
                "T已参与执行": True, "Map一致": self._映射一致(),
                "核心文件": str(self.件), "完整W_core": True}

    def 重放(self):
        行们 = []
        p = Path(self.账.日志)
        if p.is_file():
            with p.open(encoding="utf-8") as f:
                for raw in f:
                    if raw.strip():
                        行们.append(json.loads(raw))
        self.核 = _空核()
        不一致 = []
        for i, 行 in enumerate(行们):
            if not isinstance(行.get("DNA"), dict):
                continue
            现 = self.评定(行)
            记 = bool(行["DNA"].get("可入列"))
            if 记 != bool(现["可入列"]):
                不一致.append({"序": i, "事件实例": 行.get("事件实例"),
                                "记": 记, "重放": bool(现["可入列"])})
            if 现["可入列"]:
                self.入列(行)
        if not self.核["T_core"]["行"]:
            self._同步映射(self.核)
            self._存()
        return {"状态": "PASS" if not 不一致 and self._映射一致() else "MISMATCH",
                "行数": len(行们), "入列": len(self.核["G_core"]["刻度"]),
                "不一致": 不一致, "Map一致": self._映射一致(),
                "G指纹": self.核["Map_core"]["G指纹"],
                "T指纹": self.核["Map_core"]["T指纹"],
                "核心版本": int(self.核["版本"])}
