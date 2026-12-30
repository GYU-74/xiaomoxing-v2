# -*- coding: utf-8 -*-
"""场域编程：需求 → 内部记忆/外部检索 → 策略组 → 组合验证 → 记忆回馈 → 一式睡窗归纳。

组合 expbook 中已登记的片段；系统自身不凭空生成函数体。资料可携带可运行代码，
经登记成为「候选片段」（probed=0，未自检），本轮即可参与组合尝试；只有链上真实
通过断言（verdict=verified）才转正为 probed=1，并才获得片段权收益。
安全底线只剩一条：未通过断言的组合不得当作成品输出（compose 只在 verified 落盘）。

记忆权（长期慢权）与工作权（当前快权）分开且并列（判据 BX）：
记忆权按五维并列出证（支持=1/冲突=-1/沉默=0），不合成总分、不写结果；
工作权是当前事件的多维不等式（词面/外部/激发 + 被激发后带入的记忆维），
排序用不等式占优的并列层。状态只保留求值过程（证据边/题和/经验/工作事件），
每次需要时层层展开。

外部资料仍按证据计分（外部检索、外部支持度、外部记忆权），但它携带的代码可以
被登记——这是「记住老师给的公式」，不是「发明公式」。验证结果回馈三类记忆权重：
片段验证权、外部记忆权与经验计数；一式睡窗不改片段验证权，复位归纳只聚合
真实工作结果，事件批持久化后可重放续跑。
"""
from __future__ import annotations

import contextlib
import functools
from itertools import combinations, product
import hashlib
import io
import json
import math
import os
import re
import sys
import threading
import time
import zlib

_字块式 = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]+")
槽位回退上限 = 8        # 判据 BR：断言判失败后最多换这么多次同槽候选（不是链长上限）
联合快筛上限 = 300      # 判据 BV：多段联合替换的本地断言快筛总次数上限
外部记忆上限 = 100
策略账上限 = 50
向量维 = 256
融合系数初值 = 0.30
学习率 = 0.02
α下限, α上限 = 0.05, 1.0
扩散系数 = 0.5          # 预注册：邻域强度对排序的贡献权重，未标定
边加, 边减 = 0.10, 0.05  # 预注册：共现边权步长
结晶阈 = 3              # 预注册：同一链成功多少次后结晶成件
# 判据 BX：记忆权五维并列（长期慢权），工作权当前事件多维并列（无意识公式）
记忆权维 = ("证据", "情境", "经验", "工作", "锚")
工作权维 = ("词面", "外部", "激发") + 记忆权维


def _维证(正, 负):
    """一维证词：支持=1 / 冲突=-1 / 沉默=0。只做不等式比较，不算加权总分。"""
    if 正 > 负:
        return 1
    if 负 > 正:
        return -1
    return 0


def _判态(维):
    """多维并列证词 → 四态：支持/冲突/并存/沉默（沉默不算反对）。"""
    vs = list(维.values())
    if 1 in vs and -1 not in vs:
        return "支持"
    if -1 in vs and 1 not in vs:
        return "冲突"
    if 1 in vs and -1 in vs:
        return "并存"
    return "沉默"


def _按权排(rows, 键, 次键):
    """多维并列排序：不等式占优分层（Pareto 层），不合成单一总分。

    A 占优 B 当且仅当每一键 A≥B 且至少一维 A>B。非支配层为并列层 0，
    去掉后下一层为 1，依此类推；同层按调用方给的次键稳定。
    """
    if not rows:
        return rows

    def 向(r):
        w = r.get("工作权") or {}
        return tuple(float(w.get(k, 0.0)) for k in 键)

    def 占优(va, vb):
        return all(x >= y for x, y in zip(va, vb)) and any(x > y for x, y in zip(va, vb))

    向表 = {id(r): 向(r) for r in rows}
    剩 = list(rows)
    出, 层 = [], 0
    while 剩:
        顶 = [r for r in 剩
              if not any(o is not r and 占优(向表[id(o)], 向表[id(r)]) for o in 剩)]
        顶.sort(key=次键)
        for r in 顶:
            r["并列层"] = 层
        出.extend(顶)
        顶们 = {id(r) for r in 顶}
        剩 = [r for r in 剩 if id(r) not in 顶们]
        层 += 1
    return 出


# 望的类别规则：命中数最大者胜，同分按此处顺序取先者（判据 AU2）
_场景规则 = [
    (("行", "列", "表", "统计", "计数", "数目", "多少"), "数据统计"),
    (("文本", "拆", "切分", "分词", "替换", "json", "解析", "字符串"), "文本处理"),
    (("文件", "路径", "目录", "读入", "写入", "保存"), "文件操作"),
]

# 从对方回答里认起终点：只说清了的才改，认不出就不猜（判据 AY）
_澄清规则 = [
    (re.compile(r"(?:起点|入口)\s*(?:用|是|改为|改成|=|:|：)?\s*([A-Za-z_]\w*)"), "起点"),
    (re.compile(r"从\s*([A-Za-z_]\w*)\s*(?:开始|出发|起点)"), "起点"),
    (re.compile(r"(?:用|以)\s*([A-Za-z_]\w*)\s*作(?:为)?\s*(?:起点|入口)"), "起点"),
    (re.compile(r"(?:目标|终点)\s*(?:用|是|改为|改成|=|:|：)?\s*([A-Za-z_]\w*)"), "目标"),
    (re.compile(r"(?:输出|结果)\s*(?:要|用|是|改为)\s*([A-Za-z_]\w*)"), "目标"),
    (re.compile(r"(?:用|以)\s*([A-Za-z_]\w*)\s*作(?:为)?\s*(?:目标|终点|输出)"), "目标"),
]


def _字块(text):
    out = set()
    for chunk in _字块式.findall(str(text or "").lower()):
        if chunk.isascii():
            if len(chunk) >= 2:
                out.add(chunk)
        elif len(chunk) == 1:
            out.add(chunk)
        else:
            for i in range(len(chunk) - 1):
                out.add(chunk[i:i + 2])
    return out


def _向量(text, 维=None):
    """确定性特征哈希向量：字块 → crc32 定位 + 符号，tf 加权后 L2 归一。

    不是学习出来的语义嵌入；同一文本在任何进程都得同一向量（不用内置 hash）。
    """
    d = 向量维 if 维 is None else max(8, int(维))
    v = [0.0] * d
    tf = {}
    for 块 in _字块(text):
        tf[块] = tf.get(块, 0) + 1
    for 块, n in tf.items():
        h = zlib.crc32(块.encode("utf-8"))
        v[h % d] += (-1.0 if (h >> 16) & 1 else 1.0) * (1.0 + math.log(n))
    norm = math.sqrt(sum(x * x for x in v))
    if norm > 0.0:
        v = [x / norm for x in v]
    return v


def _转置(M):
    return [list(col) for col in zip(*M)] if M else []


def _矩阵乘(A, B):
    """A: m×k，B: k×n → m×n；空矩阵返回 []，维度不符由调用方保证。"""
    if not A or not B:
        return []
    return [[sum(x * y for x, y in zip(row, col)) for col in _转置(B)] for row in A]


def _余弦矩阵(查询表, 文档表, 维=None):
    """Q(m×d) · Dᵀ(d×n) → m×n。输入已 L2 归一，点积即余弦。"""
    Q = [_向量(t, 维) for t in 查询表]
    D = [_向量(t, 维) for t in 文档表]
    if not Q or not D:
        return [[0.0] * len(D) for _ in Q]
    return _矩阵乘(Q, _转置(D))


class 睡窗拒工(RuntimeError):
    pass


class 场域编程会话:
    种类 = "场域编程"

    def __init__(self, data_dir, 入账=None):
        self.入账 = 入账          # 可选：把验证结果同步写进同一份记忆账（判据 CG）
        self.data_dir = os.path.realpath(data_dir)
        self.root = os.path.join(self.data_dir, "场域编程")
        os.makedirs(self.root, exist_ok=True)
        self.db_path = os.path.join(self.root, "经验册.db")
        self.state_path = os.path.join(self.root, "场状态.json")
        self._lock = threading.RLock()
        self._打断 = threading.Event()
        import expbook
        import 引擎门面
        self.exp = _册视图(expbook, self.db_path)
        self.exp.DB = self.db_path
        self.state = self._load_state()
        self.向量维 = self._取维数()
        if not self.state.get("种子已导入"):
            base = os.path.dirname(os.path.abspath(__file__))
            for name in ("frags.example.json", "frags.assoc.json"):
                self.exp.frag_import(os.path.join(base, name))
            self.state["种子已导入"] = True
            self._save_state()
        self.yishi = 引擎门面.一式会话(课程=False, 压缩影子账=True)
        for 批 in self.state["引擎批"]:
            self.yishi.外部拍(批)
        self._迁移证据()
        新指纹 = self.指纹()
        旧指纹 = (self.state.get("复现") or {}).get("代码") or {}
        变 = sorted(k for k in 新指纹 if 旧指纹 and 旧指纹.get(k) != 新指纹[k])
        self.state["复现"] = {"代码": 新指纹, "指纹变化": 变,
                             "检查时间": int(time.time())}
        if 变:
            self._动作("指纹变化", "；".join(变) + "，行为可能不同于上一帧", False)
        self._save_state()

    def _取维数(self):
        """维数不锁死：状态 > 环境变量 EXPBOOK_DIM > 模块默认。

        任意正整数都收，不必是 2 的幂——维数只是哈希桶的个数，不是模型维度。
        向量不落地（判据 BK2），所以改维数不需要迁移任何历史数据。
        """
        for src in (self.state.get("哈希维数"), self.state.get("向量维"),
                    os.environ.get("EXPBOOK_DIM")):
            try:
                if src:
                    return max(8, int(src))
            except (TypeError, ValueError):
                continue
        return 向量维

    def 设置维数(self, n):
        """改特征哈希维数并持久化，返回实际生效值。"""
        n = max(8, int(n))
        self.向量维 = n
        self.state["哈希维数"] = n
        self._save_state()
        return n

    def 导出家档(self):
        """把场状态.json 转成 KU-MOL 正本并生对应 .mzp2 像件（判据 BT），返回产物信息。"""
        import 场域家档
        self._save_state()
        return 场域家档.转场状态(self.state_path, self.root)

    def _迁移证据(self):
        """把题和/工作事件/联想/共现增量同步到统一证据边，返回本次写入条数。

        三路源用三种游标：题和是字典且值单调增长，比对上轮快照，值变了才重写；
        工作事件只追加，记已迁下标；联想与共现可被原地改写，留在库里做反连接。
        幂等靠「结论+碎片」覆盖，重复调用不会新增。
        """
        游 = self.state.setdefault("迁移游标", {})
        行 = []
        快照 = 游.setdefault("题和", {})
        for 题, 极 in (self.state.get("题和") or {}).items():
            段 = str(题).split(":")
            fid = 段[-1]
            功能 = 段[1] if len(段) > 2 else ""
            对 = list(极) if isinstance(极, list) else [0, 0]
            正 = int(对[0]) if 对 else 0
            负 = int(对[1]) if len(对) > 1 else 0
            if 快照.get(题) == [正, 负]:
                continue
            if 正 > 0:
                行.append(("片段:%s" % fid, "情境:%s" % 功能, float(正),
                          "知识", "记忆", "迁移:题和+", None, "FILED"))
            if 负 > 0:
                行.append(("片段:%s" % fid, "情境:%s" % 功能, -float(负),
                          "知识", "记忆", "迁移:题和-", None, "FILED"))
            快照[题] = [正, 负]
        事件表 = self.state.get("工作事件") or []
        起 = int(游.get("工作", 0))
        if 起 > len(事件表):   # 列表被截断过，从头重迁，靠覆盖幂等吸收
            起 = 0
        for ev in 事件表[起:]:
            验证过 = ev.get("结果") == "已验证"
            行.append(("片段:%s" % ev.get("片段", ""), "事件:%s" % ev.get("时间", 0),
                      1.0 if 验证过 else -0.2, "知识", "工作", "迁移:工作事件",
                      None, "FILED" if 验证过 else "REPORTED"))
        游["工作"] = len(事件表)
        n = self.exp.证据_批量(行)
        n += self.exp.证据_迁移_联想()
        n += self.exp.证据_迁移_共现()
        self.state["证据已迁移"] = True
        self._save_state()
        return n

    def _记忆权(self, fid, 功能=None, 工作计=None):
        """记忆权（长期慢权）：五维并列出证，不合成总分、不写结果（判据 BX）。

        维=证据/情境/经验/工作/锚；每维只出 支持=1/冲突=-1/沉默=0。
        只从当前求值过程（证据边/题和/经验/工作事件）现算，不读 state["权"]。
        """
        边 = self.exp.证据_列表("片段:%s" % fid, 上限=500)
        成 = 败 = 0
        锚好 = 锚坏 = False
        for r in 边:
            锚 = r.get("锚") or ""
            if 锚:
                if self.exp.锚_定档(锚) != "FILED":
                    锚坏 = True
                    continue
            if r.get("证据态") not in self.exp.证据态权威:
                continue
            锚好 = 锚好 or bool(锚)
            src = str(r.get("来源") or "")
            w = float(r.get("权重") or 0.0)
            if src.startswith("迁移:题和+") and w > 0:
                成 += 1
            elif src.startswith("迁移:题和-") and w < 0:
                败 += 1
        证_证据 = _维证(成, 败)
        证_锚 = -1 if 锚坏 else (1 if 锚好 else 0)

        正 = 负 = 0
        前缀 = ("场域:%s:" % 功能) if 功能 else "场域:"
        for k, v in (self.state.get("题和") or {}).items():
            if not str(k).startswith(前缀) or not str(k).endswith(":" + fid):
                continue
            if isinstance(v, list) and len(v) >= 2:
                正 += int(v[0])
                负 += int(v[1])
        证_情境 = _维证(正, 负)

        经 = (self.state.get("经验") or {}).get(fid, {})
        s, f = int(经.get("成功", 0)), int(经.get("失败", 0))
        证_经验 = _维证(s, f)

        if 工作计 is None:
            工作计 = {}
            for ev in self.state.get("工作事件") or []:
                格 = 工作计.setdefault(ev.get("片段"), [0, 0])
                格[0 if ev.get("结果") == "已验证" else 1] += 1
        w正, w负 = 工作计.get(fid, [0, 0])
        证_工作 = _维证(int(w正), int(w负))

        维 = {"证据": 证_证据, "情境": 证_情境, "经验": 证_经验,
             "工作": 证_工作, "锚": 证_锚}
        return {"维": 维, "态": _判态(维),
                "过程": {"证据": [成, 败], "情境": [正, 负], "经验": [s, f],
                        "工作": [int(w正), int(w负)], "锚": {"好": 锚好, "坏": 锚坏}}}

    def _工作权(self, 相关度, 外部支持, 记忆, 激发):
        """工作权（当前快权/无意识公式）：事情 > 某维 + 某维，各维并列不合成总分。

        激发=当前事件是否碰到该片段（词面>0 或 外部支持>0）；激发后带动五维记忆权
        并列参与，未激发时记忆维沉默（0），不拿旧记忆去压无关查询。
        """
        w = {"词面": float(相关度), "外部": float(外部支持), "激发": 1 if 激发 else 0}
        for k in 记忆权维:
            w[k] = int(记忆["维"].get(k, 0)) if 激发 else 0
        return w

    def _分层片段(self, 阈值=1):
        """CAD 式 LOD：按记忆权五维并列证词决定是否补渲染层（完整 code）。

        渲染条件是不等式：支持维数 > 冲突维数 且 支持维数 >= 阈值。
        框架层足够检索与组链；不写标量片段权。
        """
        架 = self.exp.frag(含码=False)
        工作计 = {}
        for ev in self.state.get("工作事件") or []:
            格 = 工作计.setdefault(ev.get("片段"), [0, 0])
            格[0 if ev.get("结果") == "已验证" else 1] += 1
        证表 = {f["id"]: self._记忆权(f["id"], 工作计=工作计) for f in 架}
        要渲染 = []
        for f in 架:
            fid = f["id"]
            维 = 证表[fid]["维"]
            支持 = sum(1 for v in 维.values() if v == 1)
            冲突 = sum(1 for v in 维.values() if v == -1)
            if 支持 > 冲突 and 支持 >= int(阈值):
                要渲染.append(fid)
        码 = self.exp.frag_码(要渲染)
        out = []
        for f in 架:
            fid = f["id"]
            渲 = fid in 码
            d = dict(f)
            d["记忆权"] = 证表[fid]["维"]
            d["记忆态"] = 证表[fid]["态"]
            d["渲染层"] = 渲
            if 渲:
                d["code"] = 码[fid]
            out.append(d)
        return out

    def _load_state(self):
        if os.path.isfile(self.state_path):
            with open(self.state_path, encoding="utf-8") as f:
                state = json.load(f)
            if not isinstance(state, dict):
                raise ValueError("场状态必须是 JSON 对象")
        else:
            state = {}
        state["版本"] = 4
        state.pop("权", None)              # 判据 BX：旧标量结果不再作为权威、不再写
        state.setdefault("动作", [])
        state.setdefault("最近备忘", {})
        state.setdefault("引擎批", [])
        state.setdefault("工作事件", [])
        state.setdefault("归纳账", [])
        state.setdefault("归纳游标", 0)
        state.setdefault("外部记忆", {})
        state.setdefault("经验", {})
        state.setdefault("策略账", [])
        state.setdefault("最近策略", {})
        state.setdefault("学习", {"α": 融合系数初值, "支持均值": None,
                                  "样本": 0, "轨迹": []})
        state.setdefault("快照", {"求值过程": {}, "α": 融合系数初值, "轮": 0})
        # 旧版落盘的标量调制结果：判据 BX 不写结果，加载即丢弃
        if isinstance(state.get("快照"), dict):
            state["快照"].pop("调制", None)
        state.setdefault("衰减游标", 0)
        state.setdefault("衰减关闭", False)
        state.setdefault("题和", {})
        state.setdefault("链账", {})
        state.setdefault("结晶", {})
        state.setdefault("澄清账", [])
        state.setdefault("断点", None)
        state.setdefault("进行中", None)     # 判据 BJ：一帧里「正在进行的自己」
        state.setdefault("复现", {})         # 判据 BJ：代码指纹
        state.setdefault("迁移游标", {})
        state.setdefault("哈希维数", None)   # None = 用默认/环境变量；显式设置后持久化
        return state

    def 指纹(self):
        """两个执行体的 sha256。同文档配不同代码，长出来的是另一个东西（判据 BJ 边界 1）。"""
        base = os.path.dirname(os.path.abspath(__file__))
        出 = {}
        for n in ("场域编程.py", "expbook.py"):
            p = os.path.join(base, n)
            try:
                with open(p, "rb") as f:
                    出[n] = hashlib.sha256(f.read()).hexdigest()[:16]
            except OSError:
                出[n] = None
        return 出

    def 恢复(self):
        """看上一帧有没有没闭合的动作。返回 None 表示干净收尾（判据 BJ2）。"""
        if self.state.get("进行中"):
            return dict(self.state["进行中"])
        if self.state.get("断点"):
            return dict(self.state["断点"])
        return None

    def _save_state(self):
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.state, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.state_path)

    def _动作(self, kind, summary, ok=True):
        self.state["动作"].append({"时间": int(time.time()), "动作": kind,
                                   "摘要": str(summary)[:500], "ok": bool(ok)})
        self.state["动作"] = self.state["动作"][-100:]

    def _学习(self, 链上支持, verdict):
        """按真实结果调融合系数 α：跟踪「外部支持度相对高低」与成败的相关性。

        e = 2×(y−0.5)×(s−μ)：支持度高于历史均值且成功 → e>0 → α 增；
        高于均值却失败、或低于均值却成功 → α 减。首样本只建参照，不改 α。
        """
        if not 链上支持:
            return None
        st = self.state["学习"]
        s = round(sum(链上支持) / len(链上支持), 6)
        y = 1.0 if verdict == "verified" else 0.0
        μ = st.get("支持均值")
        前 = float(st["α"])
        row = {"时间": int(time.time()), "支持度": round(s, 6),
               "结果": "成功" if y else "失败", "α前": round(前, 6)}
        if μ is None:
            st["支持均值"] = round(s, 6)
            row["说明"] = "首样本仅建参照"
            row["α后"] = round(前, 6)
        else:
            μ = float(μ)
            e = 2.0 * (y - 0.5) * (s - μ)
            if abs(s - μ) <= 0.01:
                后 = 前
                row["说明"] = "支持度接近基线，不推动 α"
            else:
                后 = max(α下限, min(α上限, 前 + 学习率 * e))
                st["α"] = round(后, 6)
            st["支持均值"] = round(0.98 * μ + 0.02 * s, 6)
            row.update({"误差": round(e, 6), "α后": round(后, 6)})
        st["样本"] = int(st.get("样本", 0)) + 1
        st["轨迹"] = (st.get("轨迹") or [])[-49:] + [row]
        return row

    def _求值过程(self):
        """当前求值过程清单：只列源与维，不展开、不算结果（判据 BX）。"""
        return {"证据边": self.exp.证据_数(),
                "题和": len(self.state.get("题和") or {}),
                "经验": len(self.state.get("经验") or {}),
                "工作事件": len(self.state.get("工作事件") or []),
                "维": list(记忆权维)}

    def _取快照(self):
        """取当前快照（轮次/α/求值过程）；不缓存任何派生权重结果。"""
        snap = self.state.get("快照") or {}
        if "轮" not in snap or "求值过程" not in snap:
            snap = {"α": float(self.state["学习"]["α"]), "轮": int(snap.get("轮", 0)),
                    "时间": int(time.time()), "求值过程": self._求值过程()}
            self.state["快照"] = snap
        snap.pop("调制", None)
        return snap

    def _更新快照(self, α):
        """动作结束后只推进轮次与求值过程清单；不写派生结果。"""
        旧 = int((self.state.get("快照") or {}).get("轮", 0))
        self.state["快照"] = {"α": round(float(α), 6), "轮": 旧 + 1,
                              "时间": int(time.time()), "求值过程": self._求值过程()}

    def _结晶(self, 功能, fragments, need, 签, 断言, 输入):
        """把反复成功的链固化成单顶层函数片段；必须真自检通过才登记。

        不过自检就不登记，库不受污染——这条与「未验证不得当成品」同一底线。
        """
        全 = {f["id"]: f for f in self.exp.frag()}
        链 = [全[f["id"]] for f in fragments if f["id"] in 全]
        if len(链) < 2 or not (链[0].get("source") or "").strip():
            self.state["结晶"][签] = {"结果": "未结晶", "原因": "链不完整或缺起点表达式"}
            return self.state["结晶"][签]
        code, 宏名 = self.exp._macro_code(链)
        脚本 = (code + "\ndef main():\n    v = " + 链[0]["source"].strip()
                + "\n    v = " + 宏名 + "(v)\n    print(v)\n\n"
                + "if __name__ == '__main__':\n    main()\n")
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, 宏名 + ".py")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(脚本)
            res = self.exp.verify_code(功能 or "代码/组合", "结晶：" + need, p,
                                       list(断言 or []), 0, 1, 60,
                                       [sys.executable, p] + ([输入] if 输入 else []),
                                       False, True)
        if res.get("verdict") != "verified":
            self.state["结晶"][签] = {"结果": "自检未过", "原因": str(res.get("reason"))[:200]}
            self._动作("结晶未过", f"{宏名}：{self.state['结晶'][签]['原因']}", ok=False)
            return self.state["结晶"][签]
        item = self.exp.frag_add(功能, 宏名, need, 链[0]["fin"], 链[-1]["fout"],
                                 code, source=链[0]["source"])
        self.exp.frag_mark(item["id"], 1)
        self.state["结晶"][签] = {"结果": "已结晶", "id": item["id"], "名称": 宏名,
                                 "片段数": len(链)}
        self._动作("链结晶", f"{宏名}：{len(链)} 段链固化为新片段 {item['id']}")
        return self.state["结晶"][签]

    def _引擎拍(self, 批, 事件=None):
        前 = self.yishi.状态()
        后 = self.yishi.外部拍(批)
        if callable(self.入账):       # 场域结果进同一份记忆账：工作记忆里可读、可回馈，不再只活在场域自己会话里
            for item in 批:
                try:
                    self.入账(str(item.get("文") or ""), 源=str(item.get("源") or "真"),
                              权=(float(item["权"]) if item.get("权") is not None else None),
                              维=item.get("维"),
                              题=item.get("题"), 极=int(item.get("极", 1)))
                except Exception:
                    pass
        self.state["引擎批"].append(list(批))
        if 事件:
            self.state["工作事件"].extend(事件)
        if 前["睡"] and not 后["睡"]:
            self._自动归纳(后)
        return 后

    def _自动归纳(self, 睡窗状态):
        起 = int(self.state["归纳游标"])
        事件 = self.state["工作事件"][起:]
        片段 = {}
        for event in 事件:
            fid = event["片段"]
            row = 片段.setdefault(fid, {"片段": fid, "成功": 0, "失败": 0,
                                          "当前记忆权": self._记忆权(fid)["维"]})
            row["成功" if event["结果"] == "已验证" else "失败"] += 1
            row["当前记忆权"] = self._记忆权(fid)["维"]
        self.state["归纳账"].append({
            "序号": len(self.state["归纳账"]) + 1,
            "复位拍": 睡窗状态["拍"], "事件数": len(事件),
            "开始游标": 起, "结束游标": len(self.state["工作事件"]),
            "片段": list(片段.values()), "一式睡后": 睡窗状态["睡后"]})
        self.state["归纳游标"] = len(self.state["工作事件"])
        self._动作("自动归纳", f"睡窗复位：{len(事件)} 条工作事件，{len(片段)} 个片段")

    def 推进睡窗(self, 拍数=3):
        请求 = max(1, min(int(拍数), 3))
        with self._lock:
            if not self.yishi.状态()["睡"]:
                raise ValueError("当前不在睡窗；只有疲惫触发后才能推进空拍")
            走了 = 0
            for _ in range(请求):
                if not self.yishi.状态()["睡"]:
                    break
                睡窗 = self._引擎拍([])
                走了 += 1
            self._动作("推进睡窗", f"空拍 {走了}；{睡窗['状态行']}")
            self._save_state()
            result = self.状态()
            result.update({"ok": True, "动作结果": "推进睡窗", "走了": 走了})
            return result

    def _输入路径(self, value):
        text = str(value or "").strip()
        if not text:
            return ""
        path = os.path.realpath(text if os.path.isabs(text)
                                else os.path.join(self.data_dir, text))
        if os.path.commonpath([self.data_dir, path]) != self.data_dir:
            raise ValueError("输入文件必须位于小模型数据目录内")
        if not os.path.isfile(path):
            raise ValueError("输入文件不存在")
        if os.path.getsize(path) > 1024 * 1024:
            raise ValueError("输入文件超过 1 MiB")
        return path

    def _资料(self, rows):
        if rows in (None, ""):
            return []
        if not isinstance(rows, list) or len(rows) > 10:
            raise ValueError("资料必须是最多 10 条的数组")
        result, total = [], 0
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("每条资料必须是对象")
            name = str(row.get("名称") or "外部资料")[:120]
            source = str(row.get("来源") or row.get("url") or name)[:500]
            content = str(row.get("内容") or "")
            code = str(row.get("代码") or "")
            total += len(content) + len(code)
            if total > 50000:
                raise ValueError("外部资料合计超过 50000 字符")
            weight = float(row.get("权重", 0.5))
            类型 = row.get("类型") if isinstance(row.get("类型"), dict) else {}
            result.append({"名称": name, "来源": source,
                           "权重": max(0.0, min(1.0, weight)),
                           "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
                           "字符": len(content), "摘录": content[:500],
                           "_全文": content, "_代码": code,
                           "_fin": str(row.get("fin") or 类型.get("fin") or ""),
                           "_fout": str(row.get("fout") or 类型.get("fout") or ""),
                           "_功能": str(row.get("功能") or ""),
                           "_起点": str(row.get("起点") or "")})
        return result

    @staticmethod
    def _公开资料(sources):
        return [{k: v for k, v in row.items() if not k.startswith("_")} for row in sources]

    def _登记候选(self, sources, 功能):
        """把资料携带的可运行代码登记为候选片段（probed=0）。

        只登记、不生成：代码必须由资料原文给出，语法的错与类型缺失都只拒绝该条。
        候选在本轮即可参与组合（compose 默认允许 probed=0），但只有链上真实验证
        通过才转正为 probed=1，也才可能获得片段权收益。

        注意 expbook 的 `source` 是「起点表达式」（会被拼成 v = <source>），不是溯源
        字段；溯源与 sha256 记在场域自己的 候选登记 里，绝不写进 source。
        """
        登记, 账 = [], self.state.setdefault("候选登记", {})
        for row in sources:
            code = row.get("_代码") or ""
            if not code.strip():
                continue
            fin, fout = row["_fin"], row["_fout"]
            if not fin or not fout:
                登记.append({"名称": row["名称"], "结果": "未登记",
                             "原因": "缺 fin/fout 类型声明，无法参与类型链"})
                continue
            try:
                compile(code, "<资料代码>", "exec")
            except SyntaxError as exc:
                登记.append({"名称": row["名称"], "结果": "未登记",
                             "原因": f"代码语法错误：{exc.msg}"})
                continue
            need = f"{row['名称']} {row['_全文'][:120]}".strip()
            起点 = str(row.get("_起点") or "").strip()
            item = self.exp.frag_add(row["_功能"] or 功能, row["名称"], need, fin, fout,
                                     code, source=起点)
            账[item["id"]] = {"名称": row["名称"], "来源": row["来源"],
                              "sha256": row["sha256"], "功能": row["_功能"] or 功能,
                              "fin": fin, "fout": fout, "登记时间": int(time.time()),
                              "状态": "候选" if item["probed"] == 0 else "已自检"}
            登记.append({"名称": row["名称"], "结果": "候选已登记", "id": item["id"],
                         "probed": item["probed"], "来源": row["来源"]})
            self._动作("登记候选", f"{row['名称']} → {item['id']}（probed={item['probed']}）")
        return 登记

    def 打断(self):
        """置打断标志：下一次执行在动手前停下，留下断点。协作式，不强杀。"""
        self._打断.set()
        return True

    def 清除打断(self):
        self._打断.clear()
        return True

    def _被叫停(self, memo, need):
        """中断收尾：存断点、不组合、不写权。"""
        memo["状态"] = "已打断"
        self.state["断点"] = {"时间": int(time.time()), "需求": need[:200],
                            "四诊": memo.get("四诊"), "原因": "对方打断"}
        self._动作("打断", "收到打断，本轮未组合", False)
        self._save_state()
        return self._响应("已打断", {"verdict": "unverified", "fragments": [], "gates": [],
                                    "reason": "已按打断停下，未执行组合；可续跑或改需求"}, memo)

    def _望(self, need, asserts, 功能, 目标, 起点):
        """望：看场景、定类别。只用关键词命中数，不是语义模型；不参与代码选择。

        命中相同时按规则顺序取先者，保证同一句话永远归同一类。
        """
        文本 = (need + " " + " ".join(asserts or [])).lower()
        计 = {}
        for 序, (词表, 名) in enumerate(_场景规则):
            n = sum(1 for w in 词表 if w in 文本)
            if n:
                计[名] = (n, -序)
        类别 = max(计, key=lambda k: 计[k]) if 计 else "通用"
        return {"类别": 类别, "功能": 功能, "起点": 起点, "目标": 目标,
                "断言数": len(asserts or []),
                "命中词": sorted({w for 词表, _ in _场景规则 for w in 词表 if w in 文本}),
                "规则": "关键词命中数最大者胜，同分按规则顺序"}

    def _闻(self, 内部候选, 外部候选):
        """闻：把已有并列层排好、标出来源，不新造公式。

        内部与外部都用多维并列层（不合成总分），各自已是并列层序，只标注来源。
        """
        内 = [{"来源": "记忆", "id": r["id"], "名称": r["名称"],
               "并列层": r["并列层"], "相关度": r["相关度"],
               "记忆权": r["记忆权"], "记忆态": r["记忆态"],
               "工作权": r["工作权"]}
              for r in 内部候选]
        外 = [{"来源": "外部", "名称": c.get("名称"), "并列层": c.get("并列层", 0),
               "相关度": c.get("相关度", 0.0), "传入权重": c.get("传入权重", 0.0),
               "工作权": c.get("工作权") or {},
               "sha256": c.get("sha256")}
              for c in (外部候选 or [])]
        答 = 内 + 外
        return {"内部": 内, "外部": 外, "答案序列": 答,
                "首选": 答[0] if 答 else None,
                "计数": {"内部": len(内), "外部": len(外)},
                "规则": "内部按工作权并列层、外部按并列层，记忆在前"}

    def _解析澄清(self, 答):
        """从对方的回答里认出「起点/目标」，只说清楚的部分才改，其余不动。

        认不出就返回空字典——宁可保持原判断，也不猜对方的意思。
        """
        出 = {}
        for 正则, 键 in _澄清规则:
            m = 正则.search(str(答 or ""))
            if m and 键 not in 出:
                出[键] = m.group(1)
        return 出

    def _问(self, 望, 闻, need, max_len, 工作权表=None, 允许放宽=True, 时钟=None, 输入=""):
        """问：查回路、交叉对比、把缺的东西问回去。

        待问只在两种硬情况下产生（见判据 AU 边界 3），其余放行给组合器试。
        """
        起点, 目标 = 望["起点"], 望["目标"]
        # 与 compose 共用 _选池：同一批片段、同一套自检排除、同一套工作权表。
        # 之前这里自己拿全库，且不传工作权，出现「问说走 A、切去走 B」——真实任务抓到过。
        功能 = 望.get("功能") or ""
        池, 全量 = self.exp._选池(功能, False, 工作权表, 含码=False)
        链, 原因 = None, ""
        try:
            联想尺 = self.state.get("联想差分尺")
            if 联想尺 is None:
                # 未配置新尺：保持旧调用与旧固定折旧对照路径。
                链, 原因 = self.exp._chain(池, need, 起点, 目标, max_len, None, None, 时钟)
                if not 链 and 允许放宽:
                    放宽, _ = self.exp._chain(全量, need, 起点, 目标, max_len, None, None, 时钟)
                    if 放宽:
                        链, 原因 = 放宽, "按功能未通，跨域放宽后接通"
            else:
                链, 原因 = self.exp._chain(池, need, 起点, 目标, max_len, None, None, 时钟, 联想尺)
                if not 链 and 允许放宽:
                    放宽, _ = self.exp._chain(全量, need, 起点, 目标, max_len, None, None, 时钟, 联想尺)
                    if 放宽:
                        链, 原因 = 放宽, "按功能未通，跨域放宽后接通"
        except Exception as exc:
            链, 原因 = None, str(exc)
        步级, 重试记 = [], []
        if 链:   # 步级校验：逐段真跑，定位到第几段断，而不是等整链跑完再判
            try:   # 判据 BH：断了先换同槽候选再试，换来的候选仍要真跑
                链, 重试记 = self.exp.重规划(链, 全量, need, 输入)
                码 = self.exp.frag_码([f["id"] for f in 链 if not (f.get("code") or "").strip()])
                步级 = self.exp.步级校验(
                    [{**f, "code": (f.get("code") or "").strip() or 码.get(f["id"], "")} for f in 链], 输入)
            except Exception as exc:
                步级 = [{"段": 0, "通过": False, "错误": "步级校验异常：%s" % exc}]
        回路 = {"通": bool(链), "预演链": [f.get("name") for f in (链 or [])],
                "上限": max_len if max_len else "不限", "原因": 原因,
                "同池": len(池), "放宽": bool(允许放宽), "重规划": 重试记,
                "修正链": list(链 or [])}
        入 = {x["名称"] for x in 闻["内部"]}
        出 = {x["名称"] for x in 闻["外部"] if x.get("名称")}
        交叉 = {"内部数": len(入), "外部数": len(出),
                "重叠": sorted(入 & 出), "仅内部": sorted(入 - 出),
                "仅外部": sorted(出 - 入), "一致": bool(入 & 出)}
        待问 = []
        if not 回路["通"]:
            前缀, 断点 = self.exp._最长前缀(池, need, 起点, 目标, max_len)
            框架 = {"已定": [f.get("name") for f in (前缀 or [])],
                    "缺口": (None if 断点 == 目标 else
                             {"类型": 断点, "说明": "从 %s 接不下去" % 断点})}
        else:
            框架 = {"已定": 回路["预演链"], "缺口": None}
        复述 = {"您是说": "%s场景，把 %s 变成 %s，并满足 %d 条断言"
                         % (望["类别"], 起点, 目标, 望["断言数"]),
                "类别": 望["类别"], "起点": 起点, "目标": 目标,
                "断言数": 望["断言数"]}
        if not 回路["通"]:
            有起点 = (起点 == "any") or any(f.get("fin") == 起点 for f in 池)
            if not 有起点:
                待问.append({"类": "缺起点",
                             "问": "没有任何片段的输出类型等于 %s；请给一个起点表达式，"
                                   "或补一片以它为输出的片段" % 起点})
            else:
                待问.append({"类": "缺中间件",
                             "问": "从 %s 到 %s 在 %s 段内接不上；是不是缺了某类中间件？"
                                   "请说明要经过哪些步骤"
                                   % (起点, 目标, max_len if max_len else "不限")})
        return {"复述": 复述, "回路": 回路, "框架": 框架, "交叉": 交叉,
                "步级": 步级, "待问": 待问}

    def _切(self, 望, 闻, 问):
        """切：给行动。问题没澄清就先把方案框架递过去，问一句「这样办行不行」。"""
        复述 = 问.get("复述", {}).get("您是说", "")
        if 问["待问"]:
            框 = 问.get("框架") or {}
            已定 = "、".join([x for x in (框.get("已定") or []) if x]) or "还没定下第一步"
            缺 = 框.get("缺口")
            话术 = "您是说：%s；我打算这样办：先走 %s%s；这样办行不行？" % (
                复述, 已定, ("，再补 %s" % 缺["类型"]) if 缺 else "")
            return {"动作": "确认", "执行": False, "交付": None,
                    "话术": 话术, "问题": [x["问"] for x in 问["待问"]]}
        链 = 问.get("回路", {}).get("预演链") or []
        坏 = [x for x in (问.get("步级") or []) if x.get("通过") is False]
        换 = [x for x in (问.get("回路", {}).get("重规划") or []) if x.get("换成")]
        注 = ""
        if 换:
            注 = ("；第 %d 段「%s」预跑断了，已换同槽「%s」再试"
                  % (换[-1]["段"], 换[-1]["失败片段"], 换[-1]["换成"]))
        附 = ("；但第 %d 段「%s」独立预跑就断了（%s）"
              % (坏[0]["段"], 坏[0].get("名称"), str(坏[0].get("错误"))[:60])) if 坏 else ""
        return {"动作": "执行", "执行": True, "交付": 闻["首选"], "问题": [],
                "话术": "您是说：%s；类型链能接（%s），我这就试%s%s"
                        % (复述, " → ".join(链), 注, 附)}

    def _外部权(self, key, 相关度, 传入权重):
        """外部资料的并列工作权：词面/传入/结果/激发，不合成派生权重。"""
        旧 = self.state.get("外部记忆", {}).get(key) or {}
        成功 = int(旧.get("成功", 0))
        失败 = int(旧.get("失败", 0))
        结果 = _维证(成功, 失败)
        激发 = 1 if (float(相关度) > 0.0 or float(传入权重) > 0.0) else 0
        return {"词面": float(相关度), "传入": float(传入权重), "结果": 结果,
                "激发": 激发, "成功": 成功, "失败": 失败}

    def _外部检索(self, sources, 查询文本):
        """外部检索：词面/传入/结果多维并列层排序，去重后取前 3 条。不存派生权重。"""
        候选, 已见, 文档 = [], set(), []
        for row in sources:
            key = row["sha256"]
            if key in 已见:
                continue
            已见.add(key)
            文档.append((row, f"{row['名称']} {row['_全文'][:2000]}"))
        if not 文档:
            return []
        余弦 = _余弦矩阵([查询文本], [text for _, text in 文档], self.向量维)[0]
        for (row, _), 相关度 in zip(文档, 余弦):
            key = row["sha256"]
            相关度 = round(max(0.0, min(1.0, float(相关度))), 4)
            传入 = round(max(0.0, min(1.0, float(row["权重"]))), 4)
            权 = self._外部权(key, 相关度, 传入)
            候选.append({"名称": row["名称"], "来源": row["来源"], "sha256": key,
                         "传入权重": 传入, "相关度": 相关度,
                         "工作权": {k: 权[k] for k in ("词面", "传入", "结果", "激发")},
                         "摘录": row["摘录"]})
        候选 = _按权排(候选, ("词面", "传入", "结果", "激发"),
                       lambda c: (-c["相关度"], -c["传入权重"], c["sha256"]))
        return 候选[:3]

    def _内部候选(self, pool, 查询文本, 支持表=None, α=None, 功能=None):
        """并列检索（判据 BX）：相关度是当前事件的词面维，记忆权与外部支持是并列维。

        相关度取双通道最大值：256 维特征哈希余弦 与 词元重合率（与组合器同一套 tok）。
        工作权 = 词面/外部/激发 + 激发后带入的五维记忆权；不合成 调制/参与度 总分。
        排序用不等式占优的并列层；未激发（词面=0 且外部=0）时记忆维沉默，不压相关片段。
        """
        if not pool:
            self._工作全表, self._工作位全表 = {}, {}
            return []
        查询文本 = self.exp.归一词(查询文本)   # 判据 BF：同义词归一只在打分前，不改存储
        文本表 = [self.exp.归一词(f"{f['name']} {f['need']}") for f in pool]
        余弦 = _余弦矩阵([查询文本], 文本表, self.向量维)[0]
        查询词 = self.exp.tok(查询文本)
        查询词数 = max(1, len(查询词))
        支持表 = 支持表 or [0.0] * len(pool)
        题和 = self.state.get("题和", {})
        工作计 = {}
        for ev in self.state.get("工作事件") or []:
            格 = 工作计.setdefault(ev.get("片段"), [0, 0])
            格[0 if ev.get("结果") == "已验证" else 1] += 1
        rows = []
        for frag, 余, 文本, 支持 in zip(pool, 余弦, 文本表, 支持表):
            fid = frag["id"]
            词分 = len(查询词 & self.exp.tok(文本)) / 查询词数
            相关度 = round(max(0.0, min(1.0, max(float(余), 词分))), 4)
            记忆 = self._记忆权(fid, 功能, 工作计)
            激发 = (词分 > 0.0) or (float(支持) > 0.0)
            工作权 = self._工作权(相关度, round(float(支持), 4), 记忆, 激发)
            正, 负 = (题和.get("场域:%s:%s" % (功能, fid)) or [0, 0]) if 功能 else (0, 0)
            情境 = round(int(正) / float(int(正) + int(负) + 1), 4)
            经验 = self.state["经验"].get(fid, {})
            rows.append({"id": fid, "名称": frag["name"], "需求": frag["need"],
                         "相关度": 相关度, "余弦": round(float(余), 4),
                         "词元": round(词分, 4),
                         "外部支持": round(float(支持), 4),
                         "记忆权": 记忆["维"], "记忆态": 记忆["态"],
                         "工作权": 工作权,
                         "情境正": int(正), "情境负": int(负),
                         "情境支持": 情境,
                         "成功": int(经验.get("成功", 0)), "失败": int(经验.get("失败", 0))})
        rows = _按权排(rows, 工作权维, lambda r: (-r["相关度"], r["id"]))
        # 判据 BU：回退需要全池并列位次，不能只留 top-5（否则链上其余片段默认 0 排最前）
        self._工作全表 = {r["id"]: {k: r["工作权"][k] for k in 工作权维} for r in rows}
        self._工作位全表 = {r["id"]: -int(r["并列层"]) for r in rows}
        self._参与全表 = dict(self._工作位全表)   # 旧名兼容：值越大越占优
        return rows[:5]

    def _外部支持度(self, 片段文本表, 外部候选):
        """内部片段 × 外部候选 的余弦矩阵（m×n），取每行最大值；只排除冲突候选。"""
        if not 片段文本表 or not 外部候选:
            return [0.0] * len(片段文本表)
        可用 = [c for c in 外部候选
                if int((c.get("工作权") or {}).get("结果", 0)) != -1]
        if not 可用:
            return [0.0] * len(片段文本表)
        候选文 = [f"{c['名称']} {c['摘录']}" for c in 可用]
        M = _余弦矩阵(片段文本表, 候选文, self.向量维)
        return [round(max(0.0, min(1.0, max(row, default=0.0))), 4) for row in M]

    def _外部回馈(self, 外部候选, verdict, status):
        """外部记忆回馈：只记成败/命中过程与传入证据，不写派生权重结果。"""
        变化 = {}
        for cand in 外部候选:
            key = cand["sha256"]
            旧 = self.state["外部记忆"].get(key, {})
            成功 = int(旧.get("成功", 0)) + (1 if verdict == "verified" else 0)
            失败 = int(旧.get("失败", 0)) + (1 if verdict == "failed" else 0)
            命中 = int(旧.get("命中", 0)) + 1
            传入 = float(cand.get("传入权重", 0.5))
            self.state["外部记忆"][key] = {
                "名称": cand["名称"], "来源": cand["来源"], "传入权重": round(传入, 4),
                "命中": 命中, "成功": 成功, "失败": 失败,
                "最近结果": status, "最近时间": int(time.time()), "摘录": cand["摘录"]}
            变化[key] = {"名称": cand["名称"], "传入权重": round(传入, 4),
                         "成功": 成功, "失败": 失败, "命中": 命中,
                         "结果": _维证(成功, 失败)}
        if len(self.state["外部记忆"]) > 外部记忆上限:
            rows = sorted(self.state["外部记忆"].items(),
                          key=lambda kv: int(kv[1].get("最近时间", 0)))
            for key, _ in rows[:len(self.state["外部记忆"]) - 外部记忆上限]:
                self.state["外部记忆"].pop(key, None)
        return 变化

    def _外部摘要(self):
        rows = [{"sha256": key, **{k: v for k, v in rec.items() if k != "摘录"}}
                for key, rec in self.state["外部记忆"].items()]
        rows.sort(key=lambda r: (-int(r.get("命中", 0)), r.get("名称") or "", r["sha256"]))
        return {"总数": len(rows), "前10": rows[:10]}

    def _多链(self, memo, need, asserts, 子需求, 功能, 目标, 起点, max_len,
              pool, 工作权表, 时钟, input_path, 联想, α, 外部候选, 支持表):
        """一份需求里两件独立的事：各走一条链，逐条预跑到产出，再合并验断言（判据 BO）。

        并列关系由调用方显式给（子需求），不从中文里猜「并且/同时」——猜并列就是猜意图。
        任一条不通则整轮不执行：不许「先跑通的那条先干」，那会产出半成品。
        断言验的是合并后的结果，不是各子链的中间产物；记账也只认合并结果。
        """

        def _拒(原因):
            memo["状态"] = "已拒绝"
            self._动作("多链", 原因, False)
            self._save_state()
            return self._响应("已拒绝", {"verdict": "unverified", "fragments": [],
                                        "chain": [], "reason": 原因, "gates": []}, memo)

        子 = [str(x).strip() for x in (子需求 or [])]
        if not (2 <= len(子) <= 5) or any(not x for x in 子):
            return _拒("子需求必须是 2–5 条非空字符串（显式给出并列项，不由系统猜）")

        链s, 不通 = [], []
        for k, 子k in enumerate(子, 1):
            望k = self._望(子k, asserts, 功能, 目标, 起点)
            内部k = self._内部候选(pool, 子k + " " + " ".join(asserts), 支持表, α, 功能)
            工作权k = dict(self._工作全表)
            闻k = self._闻(内部k, 外部候选)
            问k = self._问(望k, 闻k, 子k, max_len, 工作权k, bool(联想), 时钟, input_path)
            路 = 问k.get("回路") or {}
            链k = 路.get("修正链") or []
            链s.append(链k)
            if not 路.get("通") or not 链k:
                不通.append({"第几条": k, "子需求": 子k[:80],
                             "原因": 路.get("原因") or "没有从起点到目标的类型链"})
        if 不通:
            原因 = "；".join("第 %d 条「%s」不通：%s"
                            % (x["第几条"], x["子需求"], x["原因"]) for x in 不通)
            memo["状态"] = "待问"
            memo["多链"] = {"子需求": 子, "不通": 不通}
            self._动作("多链预演", 原因, False)
            self._save_state()
            return self._响应("待问", {"verdict": "unverified", "fragments": [], "chain": [],
                                      "reason": 原因, "gates": []}, memo)

        # 逐条预跑到产出：只补链上片段的渲染层（框架层无 code）
        码 = self.exp.frag_码([f["id"] for 链k in 链s for f in 链k])
        产出s, 步级s = [], []
        for k, 链k in enumerate(链s, 1):
            记录, 值 = self.exp.步级校验(
                [{**f, "code": 码.get(f["id"], "")} for f in 链k],
                input_path, 返回产出=True)
            坏 = [r for r in 记录 if r.get("通过") is False]
            步级s.append({"第几条": k, "记录": 记录})
            if 坏:
                不通.append({"第几条": k, "段": 坏[0].get("段"), "名称": 坏[0].get("名称"),
                             "原因": "第 %d 段「%s」预跑断了：%s"
                                     % (坏[0].get("段"), 坏[0].get("名称"),
                                        (坏[0].get("错误") or "").strip())})
            elif 值 is None:
                不通.append({"第几条": k, "原因": "预跑没拿到产出（末段是顶层语句片段或断过）"})
            产出s.append(值)
        if 不通:
            原因 = "；".join("第 %d 条子链%s" % (x["第几条"], x["原因"]) for x in 不通)
            memo["状态"] = "待问"
            memo["多链"] = {"子需求": 子, "不通": 不通, "步级": 步级s}
            self._动作("多链预跑", 原因, False)
            self._save_state()
            return self._响应("待问", {"verdict": "unverified", "fragments": [], "chain": [],
                                      "reason": 原因, "gates": []}, memo)

        # 合并：只有三种形态，且键冲突必须报错，不许后者覆盖前者
        def _解(v):
            """子链走到 str 多半是 JSON 文本；能解就按解出来的形态合并，解不动保持原样。"""
            if isinstance(v, str):
                try:
                    return json.loads(v)
                except Exception:
                    return v
            return v

        产出s = [_解(v) for v in 产出s]
        if all(isinstance(v, dict) for v in 产出s):
            冲突, 见过 = [], set()
            for v in 产出s:
                for kk in v:
                    if kk in 见过:
                        if kk not in 冲突:
                            冲突.append(kk)
                    else:
                        见过.add(kk)
            合 = {}
            for v in 产出s:
                合.update(v)
            if 冲突:
                return _拒("子链结果有同名键 %s：合并会覆盖，拒绝静默改数" % "、".join(冲突))
            形态 = "dict 合并"
        elif all(isinstance(v, list) for v in 产出s):
            合 = [x for v in 产出s for x in v]
            形态 = "list 拼接"
        else:
            return _拒("子链产出类型不一致（%s）：只支持全 dict 合并或全 list 拼接，不强拼"
                       % " / ".join(type(v).__name__ for v in 产出s))

        text = 合 if isinstance(合, str) else json.dumps(合, ensure_ascii=False)
        gates = []
        for spec in asserts:
            ok, 说明 = self.exp._断言(spec, 0, text)
            gates.append({"断言": spec, "过": ok, "说明": 说明})
        verdict = "verified" if gates and all(g["过"] for g in gates) else "failed"
        status = "已验证" if verdict == "verified" else "失败"

        # 片段：所有子链并集，保序去重
        fragments, seen = [], set()
        for 链k in 链s:
            for f in 链k:
                if f["id"] not in seen:
                    seen.add(f["id"])
                    fragments.append(f)

        changes = {}
        if not self.state.get("衰减关闭"):
            self.state["衰减游标"] = int(self.state.get("衰减游标", 0)) + 1
        本轮 = int(self.state.get("衰减游标", 0))
        for frag in fragments:
            fid = frag["id"]
            前证 = self._记忆权(fid, 功能)["维"]
            经验 = self.state["经验"].setdefault(fid, {"成功": 0, "失败": 0})
            经验["成功" if verdict == "verified" else "失败"] += 1
            联想尺 = self.state.get("联想差分尺")
            if 联想尺 is None:
                self.exp.assoc_note(need, fid,
                                    "事件成功" if verdict == "verified" else "事件失败", tick=本轮)
            else:
                self.exp.assoc_note(need, fid,
                                    "事件成功" if verdict == "verified" else "事件失败",
                                    tick=本轮, 差分尺=联想尺)
            题账 = self.state.setdefault("题和", {})
            格 = 题账.setdefault("场域:%s:%s" % (功能, fid), [0, 0])
            格[0 if verdict == "verified" else 1] += 1
            后证 = self._记忆权(fid, 功能)["维"]
            changes[fid] = {"事件": "成功" if verdict == "verified" else "失败",
                            "前": 前证, "后": 后证}
        链id = [f["id"] for f in fragments]
        for a, b in zip(链id, 链id[1:]):
            self.exp.edge_add(a, b, 边加 if verdict == "verified" else -边减)

        self.state["策略账"].append({
            "时间": int(time.time()), "需求": need[:200], "结果": status,
            "片段": 链id, "多链": {"子需求": 子, "形态": 形态},
            "权过程变化": changes})
        self.state["策略账"] = self.state["策略账"][-策略账上限:]
        批, 事件 = [], []
        for frag in fragments:
            fid = frag["id"]
            批.append({"文": "场域动作验证成功" if verdict == "verified" else "场域动作验证失败",
                       "题": f"场域验证:{fid}", "极": 1 if verdict == "verified" else -1,
                       "源": "真", "权": 1.0})
            事件.append({"时间": int(time.time()), "需求": need[:500], "片段": fid,
                         "结果": status})
        if 批:
            self._引擎拍(批, 事件)
        raw = {"verdict": verdict, "fragments": fragments,
               "chain": [f.get("name") for f in fragments],
               "gates": gates, "reason": "；".join(g["说明"] for g in gates),
               "多链": {"子需求": 子, "形态": 形态, "步级": 步级s}}
        memo.update({"状态": status, "片段": fragments, "权过程变化": changes,
                     "多链": raw["多链"]})
        self._动作("多链合并", "；".join("%d)%s" % (k, "→".join(f.get("name") for f in 链k))
                                    for k, 链k in enumerate(链s, 1)))
        self._动作("验证", "%s：%s" % (status, raw["reason"]), verdict == "verified")
        self._save_state()
        self._迁移证据()
        return self._响应(status, raw, memo)

    def _槽位回退(self, 链, 参与, pool, need, 试跑, 上限=None, 预筛=None, 快筛上限=None):
        """断言判失败后，回到最没底的那一段换同槽候选重跑（判据 BR + BU）。

        BH 的重规划只管「预跑真抛错」；这里管另一种失败：每段都跑得通，
        拼起来却过不了断言——典型是某个槽位选了个"能接上但意图不对"的片段。
        BU 修正：①参与度用全池表，不再只有 top-5；②预算按段轮转分配，每段先试第一
        候选再轮第二；③同槽同分按名称/需求更短优先；④有快筛时先用步级校验筛掉
        过不了断言的候选，正式 compose 只对快筛通过的做（审计仍逐条记）。
        同槽 = fin/fout 都相同（换完上下游仍接得上），换到真通过就停；全试完仍不过，
        原样返回失败，绝不把「换过一版」当成「已验证」。
        """
        出 = {"尝试": [], "链": None, "raw": None, "预筛淘汰": 0}
        if not 链:
            return 出
        上限 = 槽位回退上限 if 上限 is None else max(0, int(上限))
        型 = lambda t: " ".join(str(t or "").split())
        占 = {f["id"] for f in 链}
        顺 = sorted(range(len(链)), key=lambda i: (参与.get(链[i]["id"], 0.0), i))
        槽候选 = {}
        for i in 顺:
            原 = 链[i]
            同槽 = [f for f in pool
                    if 型(f.get("fin")) == 型(原.get("fin"))
                    and 型(f.get("fout")) == 型(原.get("fout"))
                    and f["id"] not in 占]
            同槽.sort(key=lambda f: (-self.exp._frag_score(need, {**f, "need": f.get("need") or ""}),
                                    len(f.get("name") or ""), len(f.get("need") or ""), f["id"]))
            槽候选[i] = 同槽
        n = 0
        轮 = 0
        首个淘汰 = None
        while any(len(槽候选[i]) > 轮 for i in 顺):
            for i in 顺:
                if len(槽候选[i]) <= 轮:
                    continue
                if n >= 上限:
                    return 出
                原 = 链[i]
                候选 = 槽候选[i][轮]
                新 = list(链)
                新[i] = 候选
                if 预筛 is not None and 预筛(新) is False:
                    出["预筛淘汰"] += 1
                    if 首个淘汰 is None:
                        首个淘汰 = (i, 原, 候选, 新)
                    continue
                n += 1
                raw = 试跑(新)
                裁决 = raw.get("verdict")
                出["尝试"].append({"段": i + 1, "原": 原.get("name"),
                                   "换成": 候选.get("name"), "裁决": 裁决})
                if 裁决 == "verified":
                    出["链"], 出["raw"] = 新, raw
                    return 出
            轮 += 1
        # 全被快筛挡掉时也留一条正式尝试（可审计：确实判失败，不是没试就放弃）
        if n == 0 and 首个淘汰 is not None and 上限 > 0:
            i, 原, 候选, 新 = 首个淘汰
            raw = 试跑(新)
            出["尝试"].append({"段": i + 1, "原": 原.get("name"),
                               "换成": 候选.get("name"), "裁决": raw.get("verdict")})
        # 判据 BU：同槽换不动时，试「插入自环片」（清洗/加项这类同类型片段）——结构不改，
        # 只在一个类型边界塞一片，再由断言快筛裁。自环分记 0 后，它们靠这里凭断言进来。
        if 预筛 is not None and 出["链"] is None:
            当前 = list(链)
            for 边界 in range(len(当前) + 1):
                t = 型(当前[边界]["fin"]) if 边界 == 0 else 型(当前[边界 - 1]["fout"])
                自环 = [f for f in pool
                       if 型(f.get("fin")) == t and 型(f.get("fout")) == t
                       and f["id"] not in {x["id"] for x in 当前}]
                自环.sort(key=lambda f: (-self.exp._frag_score(need, {**f, "need": f.get("need") or ""}),
                                        len(f.get("name") or ""), len(f.get("need") or ""), f["id"]))
                for 候选 in 自环:
                    新 = 当前[:边界] + [候选] + 当前[边界:]
                    if 预筛(新) is False:
                        出["预筛淘汰"] += 1
                        continue
                    n += 1
                    raw = 试跑(新)
                    裁决 = raw.get("verdict")
                    出["尝试"].append({"段": 边界 + 1, "原": "(插入自环)",
                                       "换成": 候选.get("name"), "裁决": 裁决})
                    if 裁决 == "verified":
                        出["链"], 出["raw"] = 新, raw
                        return 出
                    if n >= 上限:
                        return 出
        # 判据 BV：单槽/插自环都不行时，按「改 2 段 → 3 段……」枚举笛卡尔积。
        # 每一槽仍是同槽候选；每次组合先本地断言快筛，过了才进正式 compose。
        if 预筛 is not None and 出["链"] is None and len(链) >= 2:
            快吃 = 0
            快上 = 联合快筛上限 if 快筛上限 is None else max(0, int(快筛上限))
            K = len(链)
            for d in range(2, K + 1):
                if 快吃 >= 快上 or n >= 上限:
                    break
                位组们 = sorted(
                    combinations(range(K), d),
                    key=lambda g: (sum(参与.get(链[i]["id"], 0.0) for i in g), g))
                组数 = max(1, len(位组们))
                每槽 = max(2, int((快上 / 组数) ** (1.0 / d))) if 快上 else 2
                for 位组 in 位组们:
                    候选表 = [槽候选[i][:每槽] for i in 位组]
                    if any(not x for x in 候选表):
                        continue
                    for 组合 in product(*候选表):
                        if 快吃 >= 快上 or n >= 上限:
                            break
                        新链 = list(链)
                        for i, c in zip(位组, 组合):
                            新链[i] = c
                        快吃 += 1
                        if 预筛(新链) is False:
                            出["预筛淘汰"] += 1
                            continue
                        n += 1
                        raw = 试跑(新链)
                        裁决 = raw.get("verdict")
                        改动 = [{"段": i + 1, "原": 链[i].get("name"), "换成": c.get("name")}
                                for i, c in zip(位组, 组合)]
                        出["尝试"].append({"段": 位组[0] + 1, "原": 改动[0]["原"],
                                           "换成": 改动[0]["换成"], "裁决": 裁决,
                                           "改动": 改动})
                        if 裁决 == "verified":
                            出["链"], 出["raw"] = 新链, raw
                            return 出
                if 快吃 >= 快上 or n >= 上限:
                    break
        return 出

    def 执行(self, 需求, 断言, 输入="", 资料=None, 功能="代码/表格", 目标="str",
             起点="any", 最长链=None, 联想=True, 澄清=None, 续跑=False, 子需求=None):
        need = str(需求 or "").strip()
        if not need or len(need) > 4000:
            raise ValueError("需求必须为 1–4000 字符")
        if not isinstance(断言, list) or not (1 <= len(断言) <= 10):
            raise ValueError("断言必须是 1–10 条的数组；没有断言不得输出代码")
        asserts = [str(x)[:500] for x in 断言]
        input_path = self._输入路径(输入)
        sources = self._资料(资料)
        # 不设深度上限：并列候选同时探索，深链不该被段数截断；
        # 防爆炸靠 _chain 的 used（防环）与探索预算（超了就明说「预算耗尽」）
        max_len = None if 最长链 is None else max(1, int(最长链))
        with self._lock:
            self.exp.DB = self.db_path
            if self.yishi.状态()["睡"]:
                睡窗 = self.yishi.状态()
                self._动作("睡窗拒工", f"第{睡窗['轮']}轮：{need[:120]}", False)
                self._save_state()
                raise 睡窗拒工(f"一式正在睡窗第{睡窗['轮']}轮；请推进睡窗，当前不执行代码组合")
            memo = {"需求": need, "断言": asserts,
                    "输入": os.path.relpath(input_path, self.data_dir) if input_path else "",
                    "资料": self._公开资料(sources), "状态": "检索中"}
            # 判据 BJ：一帧从这里开始。断电/换窗口后靠它知道「刚才走到哪」
            self.state["进行中"] = {
                "时间": int(time.time()), "需求": need[:500], "断言": list(asserts),
                "输入": memo["输入"], "功能": 功能, "目标": 目标, "起点": 起点,
                "阶段": "开始", "链": [], "指纹": (self.state.get("复现") or {}).get("代码") or {}}
            self._save_state()
            self.state["最近备忘"] = memo
            self._动作("分解", need)
            if self._打断.is_set():   # 随时可打断：还没动手就先停
                return self._被叫停(memo, need)
            # 准备材料先起：资料携带的代码先登记为候选，本轮就能参与组合；
            # 权重仍走上一轮快照（异步生效），两者互不阻塞。
            登记 = self._登记候选(sources, 功能)
            if 登记:
                memo["登记"] = 登记
            # 框架层：主路径只取 id/name/need 做检索与并列求权，不读 code（AQ）
            pool = self.exp.frag(含码=False)
            查询文本 = need + " " + " ".join(asserts)
            快照 = self._取快照()
            动作轮 = int(快照.get("轮", 0))
            self._动作("取快照", f"动作轮 {动作轮}；求值过程从当前证据现展开")
            # 四诊：望→闻→问→切，全部在动手之前完成（判据 AU）
            α = float(self.state["学习"]["α"])
            望 = self._望(need, asserts, 功能, 目标, 起点)
            外部候选 = self._外部检索(sources, 查询文本)
            外部支持 = self._外部支持度([f"{f['name']} {f['need']}" for f in pool], 外部候选)
            内部候选 = self._内部候选(pool, 查询文本, 外部支持, α, 功能)
            工作权表 = dict(self._工作全表)
            闻 = self._闻(内部候选, 外部候选)
            时钟 = int(self.state.get("衰减游标", 0))
            问 = self._问(望, 闻, need, max_len, 工作权表, bool(联想), 时钟, input_path)
            if 澄清:   # 对方的回答不是干扰，是修正「问」的方向
                答 = str(澄清)[:500]
                改 = self._解析澄清(答)
                if 改:   # 说清了起终点，就按对方说的重算，不是只贴在复述后面
                    望.update({k: v for k, v in 改.items() if k in ("起点", "目标")})
                    问 = self._问(望, 闻, need, max_len, 工作权表, bool(联想), 时钟, input_path)
                    if "起点" in 改:
                        起点 = 改["起点"]
                    if "目标" in 改:
                        目标 = 改["目标"]
                    问["澄清生效"] = 改
                    self._动作("澄清改正", str(改))
                问["对方回答"] = 答
                问["复述"]["您是说"] = 问["复述"]["您是说"] + (
                    "；按您说的把%s（原话：%s）"
                    % ("、".join("%s改为%s" % (k, v) for k, v in 改.items()), 答)
                    if 改 else "；您补充：" + 答)
                self.state.setdefault("澄清账", [])
                self.state["澄清账"] = (self.state["澄清账"] + [{
                    "时间": int(time.time()), "需求": need[:200], "回答": 答,
                    "生效": 改 or None}])[-50:]
                self._动作("澄清入问", 答 + ("（已改正 %s）" % 改 if 改 else ""))
            切 = self._切(望, 闻, 问)
            memo["四诊"] = {"望": 望, "闻": 闻, "问": 问, "切": 切}
            帧 = self.state.get("进行中") or {}
            if 帧:
                帧.update({"阶段": "四诊完成",
                           "链": [f["id"] for f in (问.get("回路", {}).get("修正链") or [])],
                           "复述": 问.get("复述", {}).get("您是说", ""),
                           "重规划": 问.get("回路", {}).get("重规划") or []})
                self.state["进行中"] = 帧
                self._save_state()
            if self._打断.is_set():   # 四诊做完、动手之前，仍可叫停
                return self._被叫停(memo, need)
            self._动作("望", f"{望['类别']}：{望['命中词']}")
            self._动作("闻", f"内部 {闻['计数']['内部']}；外部 {闻['计数']['外部']}；"
                            f"首选 {闻['首选']['名称'] if 闻['首选'] else '无'}")
            self._动作("问", f"回路{'通' if 问['回路']['通'] else '不通'}；待问 {len(问['待问'])} 条",
                       not 问["待问"])
            if 子需求:   # 判据 BO：并列项各自成链。主需求只作记账名，不要求它本身走得通——
                # 「统计行列，并且预测下月销量」整体本来就不该有一条类型链。
                return self._多链(memo, need, asserts, 子需求, 功能, 目标, 起点, max_len,
                                  pool, 工作权表, 时钟, input_path, 联想, α, 外部候选, 外部支持)
            if not 切["执行"]:
                memo["状态"] = "待问"
                memo["四诊"] = {"望": 望, "闻": 闻, "问": 问, "切": 切}
                memo["策略组"] = {"望": 望, "闻": 闻, "问": 问, "切": 切,
                                  "内部候选": 内部候选, "外部候选": 外部候选,
                                  "外部支持": 外部支持, "工作权": 工作权表,
                                  "向量维": self.向量维,
                                  "融合系数": α, "动作轮": 动作轮,
                                  "规则": "四诊：望定场景、闻按并列层排答案、问查回路、切给行动；"
                                          "问未澄清不执行"}
                self.state["最近策略"] = {"时间": int(time.time()), "需求": need[:200],
                                          **memo["策略组"]}
                self._动作("追问", "；".join(切["问题"]), False)
                self._save_state()
                return self._响应("待问", {"verdict": "unverified", "fragments": [],
                                          "gates": [], "reason": "；".join(切["问题"])}, memo)
            try:
                stream = io.StringIO()
                # 判据 BJ3：续跑就用帧里记下的那条链，不重新检索——否则只是「再做一遍」
                续链 = None
                if 续跑:
                    帧记 = self.state.get("进行中") or {}
                    ids = 帧记.get("链") or []
                    if ids:
                        按id = {f["id"]: f for f in self.exp.frag()}
                        续链 = [按id[i] for i in ids if i in 按id] or None
                固定 = 续链 or (问.get("回路", {}).get("修正链") or None)
                with contextlib.redirect_stdout(stream):
                    self.exp.compose(功能, need, 目标, 起点, max_len, False,
                                     asserts, 0, 1, 60, True, input_path,
                                     bool(联想), 工作权表, 时钟, 固定)
                lines = [x for x in stream.getvalue().splitlines() if x.strip()]
                raw = json.loads(lines[-1]) if lines else {"ok": False, "reason": "组合器无返回"}
                if "verdict" not in raw:
                    memo["状态"] = "已拒绝"
                    self._动作("组合", raw.get("reason", "没有可用类型链"), False)
                    self._save_state()
                    return self._响应("已拒绝", raw, memo)
                if raw["verdict"] == "failed" and not 续跑:
                    # 判据 BR：链没跑错、只是拼起来过不了断言 → 回最没底的槽位换同槽候选再试。
                    # 续跑不换：BJ3 要求按帧里那条链复现，换链就不是复现了。
                    def 试跑(新链):
                        段流 = io.StringIO()
                        with contextlib.redirect_stdout(段流):
                            self.exp.compose(功能, need, 目标, 起点, max_len, False,
                                             asserts, 0, 1, 60, True, input_path,
                                             bool(联想), 工作权表, 时钟, 新链)
                        行 = [x for x in 段流.getvalue().splitlines() if x.strip()]
                        return json.loads(行[-1]) if 行 else {"verdict": "failed",
                                                              "reason": "组合器无返回"}
                    参与表 = dict(getattr(self, "_工作位全表", {}) or {})
                    参与表.update({row["id"]: -int(row["并列层"]) for row in 内部候选})

                    池表 = {f["id"]: f for f in pool}

                    def 快检(新链):
                        """判据 BU：步级校验+断言本地快筛，过了才进正式 compose。"""
                        新链 = [{**池表.get(f["id"], {}), **f} for f in 新链]
                        缺码 = [f for f in 新链 if not (f.get("code") or "").strip()]
                        码表 = self.exp.frag_码([f["id"] for f in 缺码]) if 缺码 else {}
                        全链 = [{**f, "code": (f.get("code") or "").strip() or 码表.get(f["id"], "")}
                                for f in 新链]
                        记, 末值 = self.exp.步级校验(全链, input_path, 上限=max(8, len(全链)),
                                                   返回产出=True)
                        if 记 and any(x.get("通过") is False for x in 记):
                            return False
                        if 末值 is None:
                            return None       # 末段跳过等：快筛判不了，交给正式试跑
                        断 = getattr(self.exp, "_断言", None)
                        if not callable(断):
                            return None
                        return all(断(sp, 0, str(末值))[0] for sp in asserts)

                    回退 = self._槽位回退(raw.get("fragments") or [], 参与表,
                                        pool, need, 试跑, 预筛=快检)
                    if 回退["尝试"]:
                        memo["槽位回退"] = 回退["尝试"]
                        if 回退.get("预筛淘汰"):
                            memo["槽位回退预筛"] = 回退["预筛淘汰"]
                        memo["回退原链"] = [f.get("name") for f in (raw.get("fragments") or [])]
                        def 回退话(a):
                            if a.get("改动"):
                                return "第%s段 %s %s" % (
                                    "、".join(str(x["段"]) for x in a["改动"]),
                                    "；".join("%s→%s" % (x["原"], x["换成"])
                                             for x in a["改动"]), a["裁决"])
                            return "第%d段 %s→%s %s" % (a["段"], a["原"], a["换成"], a["裁决"])
                        self._动作("断言回退", "；".join(回退话(a) for a in 回退["尝试"]),
                                  bool(回退["链"]))
                    if 回退["链"] is not None:
                        raw = 回退["raw"]
                verdict = raw["verdict"]
                status = {"verified": "已验证", "failed": "失败",
                          "unverified": "未验证"}[verdict]
                fragments = raw.get("fragments", [])
                有效 = verdict in ("verified", "failed") and bool(fragments)
                changes, 外部变化, 学习行 = {}, {}, None
                # 内部/外部候选与 α 已在四诊阶段算好；动作后用当前过程重展一次，不写结果
                if 有效:
                    联想 = []
                    # 长期记忆的轮次时钟：只在本轮有效验证后推进；关闭时不推进
                    if not self.state.get("衰减关闭"):
                        self.state["衰减游标"] = int(self.state.get("衰减游标", 0)) + 1
                    本轮 = int(self.state.get("衰减游标", 0))
                    for frag in fragments:
                        fid = frag["id"]
                        前证 = self._记忆权(fid, 功能)["维"]
                        经验 = self.state["经验"].setdefault(fid, {"成功": 0, "失败": 0})
                        经验["成功" if verdict == "verified" else "失败"] += 1
                        # 事件联想：把「哪类需求用过谁、成没成」写回 assoc，
                        # 供下一次同类需求检索时抬高/压低排序（幂等）。
                        联想尺 = self.state.get("联想差分尺")
                        if 联想尺 is None:
                            新联想 = self.exp.assoc_note(
                                need, fid, "事件成功" if verdict == "verified" else "事件失败",
                                tick=本轮)
                        else:
                            新联想 = self.exp.assoc_note(
                                need, fid, "事件成功" if verdict == "verified" else "事件失败",
                                tick=本轮, 差分尺=联想尺)
                        if 新联想:
                            联想.append(fid)
                        changes[fid] = {"事件": "成功" if verdict == "verified" else "失败",
                                        "前": 前证}
                    # 转正：只有链上且验证通过，候选才从 probed=0 升为 1（自检通过）
                    if verdict == "verified":
                        转正 = []
                        for frag in fragments:
                            fid = frag["id"]
                            if any(项.get("id") == fid for 项 in 登记):
                                if self.exp.frag_mark(fid, 1):
                                    转正.append(fid)
                                    self._动作("候选转正", f"{fid}：链上验证通过，probed=0→1")
                        if 转正:
                            memo["转正"] = 转正
                    if 联想:
                        memo["事件联想"] = 联想
                    # 升维一：情境账（与一式 题和 同构，按「功能 × 片段」分账）
                    题账 = self.state.setdefault("题和", {})
                    for frag in fragments:
                        题 = f"场域:{功能}:{frag['id']}"
                        格 = 题账.setdefault(题, [0, 0])
                        格[0 if verdict == "verified" else 1] += 1
                    # 升维二：关联边（同一链上相邻片段共现）
                    链id = [f["id"] for f in fragments]
                    for a, b in zip(链id, 链id[1:]):
                        self.exp.edge_add(a, b, 边加 if verdict == "verified" else -边减)
                    # 升维三：链账与本链成功达阈后结晶成新片段
                    if verdict == "verified" and len(链id) >= 2:
                        签 = 功能 + "|" + ",".join(链id)
                        链账 = self.state.setdefault("链账", {})
                        链账[签] = int(链账.get(签, 0)) + 1
                        if (链账[签] >= 结晶阈
                                and 签 not in self.state.setdefault("结晶", {})):
                            结晶结果 = self._结晶(功能, fragments, need, 签,
                                                  asserts, input_path)
                            if 结晶结果:
                                memo["结晶"] = 结晶结果
                    # 动作之后才算检索与工作权：本轮资料只影响下一轮现算
                    外部候选 = self._外部检索(sources, 查询文本)
                    片段文本表 = [f"{f['name']} {f['need']}" for f in pool]
                    支持表 = self._外部支持度(片段文本表, 外部候选)
                    外部支持 = {f["id"]: sup for f, sup in zip(pool, 支持表)}
                    内部候选 = self._内部候选(pool, 查询文本, 支持表, α, 功能)
                    外部变化 = self._外部回馈(外部候选, verdict, status)
                    学习行 = self._学习([外部支持.get(f["id"], 0.0) for f in fragments]
                                        if 外部候选 else [], verdict)
                    for frag in fragments:
                        fid = frag["id"]
                        changes[fid]["后"] = self._记忆权(fid, 功能)["维"]
                else:
                    外部候选 = self._外部检索(sources, 查询文本)
                    片段文本表 = [f"{f['name']} {f['need']}" for f in pool]
                    支持表 = self._外部支持度(片段文本表, 外部候选)
                    外部支持 = {f["id"]: sup for f, sup in zip(pool, 支持表)}
                    内部候选 = self._内部候选(pool, 查询文本, 支持表, α, 功能)
                if 内部候选:
                    self._更新快照(α)
                生效轮 = int((self.state.get("快照") or {}).get("轮", 动作轮 + 1))
                策略组 = {"望": 望, "闻": 闻, "问": 问, "切": 切,
                          "内部候选": 内部候选, "外部候选": 外部候选,
                          "外部支持": 外部支持, "工作权": 工作权表,
                          "向量维": self.向量维,
                          "融合系数": α, "动作轮": 动作轮, "生效轮": 生效轮,
                          "衰减游标": int(self.state.get("衰减游标", 0)),
                          "规则": "四诊：望定场景、闻按并列层排答案、问查回路并交叉对比、切给行动；"
                                  "记忆权五维并列出证（支持/冲突/沉默），工作权=当前事件"
                                  "词面/外部/激发+被激发的记忆维，按不等式占优并列层排序；"
                                  "不合成调制/参与度，不写结果，每次现展开；"
                                  "α 初始 0.30，按真实结果学习；外部资料只作证据不进代码"}
                memo["策略组"] = 策略组
                self.state["最近策略"] = {"时间": int(time.time()), "需求": need[:200], **策略组}
                self._动作("内部检索", f"{len(pool)} 个片段；经验 {len(self.state['经验'])} 条")
                self._动作("外部检索", f"资料 {len(sources)} 条；入策略组 {len(外部候选)} 条；外部记忆 {len(self.state['外部记忆'])} 条")
                self._动作("策略组", f"动作轮 {动作轮}；生效轮 {生效轮}；"
                                    + ("外部候选：" + "、".join(c["名称"] for c in 外部候选)
                                       if 外部候选 else "无外部候选；工作权按并列层"))
                memo.update({"状态": status, "片段": fragments, "权过程变化": changes,
                             "外部回馈": 外部变化, "学习": 学习行})
                self._动作("组合", " -> ".join(raw.get("chain", [])) or "无链")
                self._动作("验证", f"{status}：{raw.get('reason', '')}", verdict == "verified")
                if 有效:
                    self.state["策略账"].append({
                        "时间": int(time.time()), "需求": need[:200], "结果": status,
                        "片段": [f["id"] for f in fragments],
                        "动作轮": 动作轮, "生效轮": 生效轮,
                        "工作权": {row["id"]: row["工作权"] for row in 内部候选},
                        "权过程变化": changes, "外部回馈": 外部变化})
                    self.state["策略账"] = self.state["策略账"][-策略账上限:]
                    批, 事件 = [], []
                    for frag in fragments:
                        fid = frag["id"]
                        批.append({"文": "场域动作验证成功" if verdict == "verified" else "场域动作验证失败",
                                   "题": f"场域验证:{fid}", "极": 1 if verdict == "verified" else -1,
                                   "源": "真", "权": 1.0})
                        事件.append({"时间": int(time.time()), "需求": need[:500], "片段": fid,
                                     "结果": status})
                    睡窗 = self._引擎拍(批, 事件)
                    self._动作("一式工作", f"{len(批)} 条断言；{睡窗['状态行']}")
                    self._动作("记忆回馈", f"权过程 {len(changes)} 个；经验 {len(fragments)} 个；外部记忆 {len(外部变化)} 条")
                self._save_state()
                self._迁移证据()
                return self._响应(status, raw, memo)
            except Exception as exc:
                memo["状态"] = "失败"
                self._动作("异常", str(exc), False)
                self._save_state()
                raise

    def _响应(self, status, raw, memo):
        # 判据 BJ1：落定才闭帧；待问/已打断留着，让下一次恢复看得见没做完的事
        if status in ("已验证", "失败", "未验证", "已拒绝"):
            self.state["进行中"] = None
        self._save_state()
        # 判据 BT：每轮落定后把场状态转成 KU-MOL 正本 + .mzp2 像件（只追加，版本自增）
        家档 = None
        if self.state.get("家档导出", True):
            try:
                import 场域家档
                r = 场域家档.转场状态(self.state_path, self.root)
                家档 = {"档号": r["档号"], "版本": r["版本"], "新写": r["新写"],
                        "正本": os.path.relpath(r["正本"], self.data_dir),
                        "像": os.path.relpath(r["像"], self.data_dir)}
            except Exception as exc:
                家档 = {"错误": str(exc)}
        verified = status == "已验证"
        saved = str(raw.get("path") or "") if verified else ""
        if saved:
            saved = os.path.relpath(saved, self.data_dir)
        return {"ok": verified, "状态": status, "需求": memo["需求"],
                "代码": str(raw.get("code") or "") if verified else "",
                "文件": saved, "片段": raw.get("fragments", []),
                "验证": raw.get("gates", []), "原因": raw.get("reason", ""),
                "可用类型链": raw.get("available", []), "备忘": memo,
                "策略组": memo.get("策略组", {}),
                "登记": memo.get("登记", []), "转正": memo.get("转正", []),
                "事件联想": memo.get("事件联想", []),
                "结晶": memo.get("结晶"),
                "外部回馈": memo.get("外部回馈", {}),
                "学习": memo.get("学习"),
                "融合系数": float(self.state["学习"]["α"]),
                "外部记忆": self._外部摘要(),
                "动作": self.state["动作"][-12:],
                "记忆权": {f["id"]: {"维": self._记忆权(f["id"])["维"],
                                    "态": self._记忆权(f["id"])["态"]}
                          for f in raw.get("fragments", [])},
                "睡窗": self.yishi.状态(), "工作事件数": len(self.state["工作事件"]),
                "最近归纳": self.state["归纳账"][-1] if self.state["归纳账"] else None,
                "家档": 家档}

    def 状态(self):
        with self._lock:
            self.exp.DB = self.db_path
            # 只做计数，不读 code（AQ）
            frags = self.exp.frag(含码=False)
            return {"种类": self.种类, "片段数": len(frags),
                    "候选片段": sum(1 for f in frags if int(f.get("probed", 0)) == 0),
                    "自检通过": sum(1 for f in frags if int(f.get("probed", 0)) == 1),
                    "事件联想": self.exp.assoc_count("事件"),
                    "衰减游标": int(self.state.get("衰减游标", 0)),
                    "衰减关闭": bool(self.state.get("衰减关闭")),
                    "情境题数": len(self.state.get("题和", {})),
                    "打断": bool(self._打断.is_set()),
                    "断点": self.state.get("断点"),
                    "澄清账": self.state.get("澄清账", [])[-5:],
                    "链账": len(self.state.get("链账", {})),
                    "结晶": self.state.get("结晶", {}),
                    "关联边": sum(1 for _ in self.exp._边池().items()),
                    "证据边": self.exp.证据_数(),
                    "未锚边": self.exp.证据_未锚数(),
                    "记忆权": {fid: self._记忆权(fid)["维"]
                               for fid in sorted(set(self.state["经验"])
                                                 | {str(k).split(":")[-1]
                                                    for k in self.state.get("题和", {})})},
                    "备忘": self.state["最近备忘"],
                    "动作": self.state["动作"][-20:],
                    "睡窗": self.yishi.状态(), "工作事件数": len(self.state["工作事件"]),
                    "工作事件": self.state["工作事件"][-20:],
                    "归纳账": self.state["归纳账"][-20:], "归纳游标": self.state["归纳游标"],
                    "引擎批数": len(self.state["引擎批"]), "引擎续跑": "按持久化事件批重放",
                    "外部记忆": self._外部摘要(), "经验": dict(self.state["经验"]),
                    "最近策略": self.state["最近策略"],
                    "快照": {"轮": int(self.state["快照"].get("轮", 0)),
                             "α": float(self.state["快照"].get("α", 融合系数初值)),
                             "求值过程": dict(self.state["快照"].get("求值过程") or {})},
                    "学习": {"α": float(self.state["学习"]["α"]),
                             "支持均值": self.state["学习"].get("支持均值"),
                             "样本": int(self.state["学习"].get("样本", 0)),
                             "轨迹": (self.state["学习"].get("轨迹") or [])[-10:]},
                    "策略账数": len(self.state["策略账"]),
                    "策略账": self.state["策略账"][-10:],
                    "成品目录": "场域编程/compose_out"}


class _册视图:
    """按会话绑定库的 expbook 代理。

    expbook 的所有函数读模块级 `DB`，而 `self.exp` 若直接就是模块，两个会话会互相抢：
    后建的那个把全局指针改走，先建的之后所有调用都读写别人的库（AT16 实测过）。
    代理在**每次取属性前**把全局指针拨回自己，于是 `会话.exp.证据_add(...)` 这种
    直接调模块函数的写法也不再串库。写属性（如 `衰减时钟`）照旧转发到模块。
    """

    def __init__(self, 模块, 路径):
        object.__setattr__(self, "_模块", 模块)
        object.__setattr__(self, "_路径", 路径)

    def __getattr__(self, 名):
        self._模块.DB = self._路径
        return getattr(self._模块, 名)

    def __setattr__(self, 名, 值):
        setattr(self._模块, 名, 值)


def _归位(方法):
    """每个入口先把自己的库归位并持锁，再干活。

    代理只管 expbook 访问；会话自身还读 `state`、写动作账，需要同一把锁串起来。
    退出不还原：还原会让「公开方法→私有方法」的嵌套调用重回别人的库。
    """

    @functools.wraps(方法)
    def 包(self, *args, **kwargs):
        with self._lock:
            self.exp.DB = self.db_path
            return 方法(self, *args, **kwargs)
    return 包


for _名, _成员 in list(vars(场域编程会话).items()):
    # 静态/类方法不碰 self，也没有会话状态可归位，包了反而会把 self 塞给它们
    if _名.startswith("__") or isinstance(_成员, (staticmethod, classmethod)):
        continue
    if not callable(_成员):
        continue
    setattr(场域编程会话, _名, _归位(_成员))
del _名, _成员
