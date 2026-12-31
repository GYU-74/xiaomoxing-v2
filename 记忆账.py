# -*- coding: utf-8 -*-
"""记忆账（判据 CF）：一条事件流 → 一份账 → 多个视图。

账本体 = 一式断言账 `W`（沿用 16 律：入流·共积·压算·睡判·混自·荒诞·仲裁·锚固·
印证·晋升·修剪·复位），由 `引擎门面.一式会话` 承载。本模块只做四件事：

  入流(文, 源, 权, 维)  唯一写入口：追加日志 + 推进一拍（共积当场把 学习率×权 加进 W）
  读W(文)               唯一读入口：从 W 与活断言现算 权/对/印证/源/态/拍
  联想(文)              关联视图：按 共享分子对条数 → 最强对权 → 拍号 逐维占优，不合成总分
  注册视图(名, 取数)     把 句权 / mem_react / 证据边 这类读者挂成视图，只读不写重要性

不设权的上下限：入多少就记多少，不夹到 20–3000，也不设上限常数；权只由既有律条
（睡窗衰、印证、晋升、修剪）改变。日志 `记忆账.jsonl` 是可读的唯一正本，起机逐行
重放即可把 W 重建出来——所以删掉任一视图，账仍自洽。
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import math
import os
import threading
import time

# 不设条目上限：联想视图保留全部入流索引（与日志同序，不截断）。
# 快照触发不设固定阈值：行数比上次快照翻倍才落一次（1,2,4,8…自缩放）。


def 耗token(文):
    """消耗的 token 量：非空白字符数（判据 DP）。

    权不再一律 1.0：入流不显式给权时，权就取这条事件实际消耗的 token 量——
    普通一句几个字就是几个，编程/长信/带满上下文的一轮成百上千，谁耗得多谁权重高。
    没有 tokenizer，用字符计数当 token 计量，不加换算系数（零新常数）。
    """
    return float(sum(1 for ch in str(文 or "") if not ch.isspace()))


def _规维(反馈):
    """外部反馈 → 维表。维名归一（strip+casefold），免得 'Color' 与 'color' 对不上同一维。"""
    try:
        if isinstance(反馈, dict):
            return {str(k).strip().casefold(): float(v) for k, v in 反馈.items()}
        if isinstance(反馈, (list, tuple)):
            return {"d%d" % i: float(v) for i, v in enumerate(反馈)}
    except (TypeError, ValueError):
        return {}
    return {}


# 判据 CZ：达权1且逐维占优即可覆盖同题旧判断；死锁/契约/命名日三类身份不覆盖。
# 这是身份名（数据），不是数值常数。
锁源 = frozenset({"死锁", "契约", "命名"})
锁题前缀 = ("死锁:", "契约:", "命名:")


def _是锁(源, 题):
    """该事件是不是不可覆盖的三类身份之一。"""
    return str(源 or "") in 锁源 or any(str(题 or "").startswith(p) for p in 锁题前缀)


def _占优(新维, 新权, 旧维, 旧权):
    """判据 CZ：逐维不等式占优（每维≥且至少一维>）；两边都无维时以权为唯一维。

    与场域并列层同一语义，不合成总分；平手（全维相等）不算赢。
    """
    新维 = 新维 or {}
    旧维 = 旧维 or {}
    if not 新维 and not 旧维:
        return float(新权) > float(旧权)
    严 = False
    for k in set(新维) | set(旧维):
        a = float(新维.get(k, 0.0) or 0.0)
        b = float(旧维.get(k, 0.0) or 0.0)
        if a < b:
            return False
        if a > b:
            严 = True
    return 严


def sha16(文):
    return hashlib.sha256(str(文 or "").encode("utf-8")).hexdigest()[:16]


def 自动题(文):
    """一条文本一个题：同一句重复入流落进同一题，印证才有处可加。"""
    return "文:" + sha16(文)[:12]


# 判据 DT5：槽从句子自己长出来（《X》＝作品、Y主演＝演员、Y改编＝改编、Y写过＝作者）。
# 这是句式（语法），不是阈值，也不是预先写死的维表——出现多少类槽，就有多少维。
_槽式 = ((re.compile(r"《([^》]{1,40})》"), "作品"),
         (re.compile(r"(?:^|[，。、；：！？\s]|由|被)([\u4e00-\u9fff]{2,4})主演"), "演员"),
         (re.compile(r"(?:^|[，。、；：！？\s]|由|被)([\u4e00-\u9fff]{2,4})改编"), "改编"),
         (re.compile(r"(?:^|[，。、；：！？\s])([\u4e00-\u9fff]{2,4})写过"), "作者"))


def 结构分(式):
    """家算·职衔尺（只管位阶，不进权）：1＝10 分，0＝1 分，…＝5 分；
    小括号＝2×深度（越往里越重）；方括号＝并列（不改分，只表示两个都在）。
    它只用来比位阶与保证存蓄，不参与权的加减、不参与注意分、不参与得数。
    """
    分, 深 = 0.0, 0
    for ch in str(式 or ""):
        if ch == "(":
            深 += 1
        elif ch == ")":
            深 = max(0, 深 - 1)
        elif ch == "1":
            分 += 10.0 * (2 ** 深)
        elif ch == "0":
            分 += 1.0 * (2 ** 深)
        elif ch == "…":
            分 += 5.0 * (2 ** 深)
    return 分


def 抽槽(文):
    """抽槽：{「槽:值」→ 槽名}，如 {"作品:色戒": "作品", "演员:梁朝伟": "演员"}。"""
    出 = {}
    s = str(文 or "")
    for 式, 名 in _槽式:
        for m in 式.findall(s):
            m = str(m or "").strip()
            if m:
                出["%s:%s" % (名, m)] = 名
    return 出


class 记忆账:
    """一份账的读写门面。所有公开方法都持本模块的锁，可被多线程共用。"""

    def __init__(self, data_dir, 日志名="记忆账.jsonl"):
        import 引擎门面
        self.根 = os.path.join(os.path.realpath(data_dir), "场域编程")
        os.makedirs(self.根, exist_ok=True)
        self.日志 = os.path.join(self.根, 日志名)
        self._锁 = threading.RLock()
        self.一式 = 引擎门面.一式会话(课程=False, 压缩影子账=True)
        self.宿主 = self.一式.eng
        self.索引 = {}          # 文 → {次数, 拍, 时, 源, 对}（视图；丢了只少联想线索）
        self.视图表 = {}
        # 边靠踩：每条分子对的“最后被踩的拍”与反向索引（分子 → 键）。
        # 没被踩的边按 学习率/上限 折现（用一式已有常数，零新常数）——梦写的一笔没人跟踩就淡掉。
        self.踩拍 = {}
        self.含 = {}
        # 判据 DU2：点亮只许碰倒排，不许每次遍历全部活断言。
        # 分子→对键由 `含` 建；这里补两张反向视图：对键→文、文→断言（缓只追加，按尾增量补）。
        # 都是视图：丢了按日志重放重建，不是另一份账，不写盘。
        self.对2文 = {}
        self.文断 = {}
        self._文断尾 = 0
        # 判据 DT5：槽倒排（槽:值 → 文）。槽从句子自己长，维数不设上限，不预定义维表。
        self.槽含 = {}
        # 判据 DU3：职衔账（第三本账，与权分家）。只由「授衔事件」改，普通 ΔW 动不了它。
        self.职衔表 = {}
        self.职衔锁 = threading.RLock()
        # 事件签名去重：反复说同一句话只是“调用”，不算新事件，不该涨权。
        # 签名 = 文|题|极|源（带源：榜样说的与真人说的算两个事件）。
        self.已见事件 = set()
        self.已见维 = {}        # 签 → 已展开的维合计（判据 DR：追加要求就往上加，不覆盖）
        self.调用数 = {}
        self.入流总数 = 0
        self.已写行数 = 0
        self.重放行数 = 0
        self._末快照 = 0        # 上次落快照时的日志行数（翻倍才落下一次，自缩放无固定阈值）
        self._读缓存 = {}          # 判据 DT：读缓存只为快，不是正本；账一变（或拍变）就重算，不落地
        self._账版 = 0
        self.读缓存命中 = 0
        self.快照 = os.path.join(self.根, "记忆账快照.json")
        self._重放()

    # ---------- 起机重放 ----------
    def _重放(self):
        """账用快照+尾段重放；联想视图另扫一遍日志（只解析不比权，快）。"""
        总行 = 0
        if os.path.isfile(self.日志):
            with open(self.日志, encoding="utf-8") as f:
                总行 = sum(1 for 行 in f if 行.strip())
        起 = 0
        if 总行 and os.path.isfile(self.快照):
            try:
                with open(self.快照, encoding="utf-8") as f:
                    s = json.load(f)
                if (0 <= int(s.get("日志行数", -1)) <= 总行
                        and int(s.get("维版", 0)) == 1):
                    self._恢复(s)
                    起 = int(s["日志行数"])
                    self._末快照 = 起
            except Exception:
                起 = 0                       # 快照坏了就当没快照，宁可慢也不带病
        if 起 == 0:
            self.入流总数 = 0
        self._重放到尾(起)
        self._建索引()                        # 联想是视图：全量索引，不截断，不影响账
        self.已写行数 = 总行

    def _重放到尾(self, 起=0):
        if not os.path.isfile(self.日志):
            return
        批 = []

        def 冲():
            if not 批:
                return
            if len(批) == 1:
                self._一拍(批[0])
            else:
                self._一拍多(批)     # 同一拍的多条＝并列式，按整批让位，与实时同形
            批.clear()

        with open(self.日志, encoding="utf-8") as f:
            for i, 行 in enumerate(f):
                if i < 起:
                    continue
                行 = 行.strip()
                if not 行:
                    continue
                try:
                    d = json.loads(行)
                except Exception:
                    continue
                拍 = int(d.get("拍") or 0)
                if 批 and not (拍 > 0 and 拍 == int(批[-1].get("拍") or 0)):
                    冲()
                批.append(d)
                self.入流总数 += 1
                self.重放行数 += 1
        冲()

    def _建索引(self):
        """扫日志重建联想视图（只读文本、拍、源；不算权，不进账）。"""
        self.索引 = {}
        self.职衔表 = {}    # 判据 DU3：职衔视图随日志重放重建（不是另一份账）
        if not os.path.isfile(self.日志):
            return
        with open(self.日志, encoding="utf-8") as f:
            for 行 in f:
                行 = 行.strip()
                if not 行:
                    continue
                try:
                    d = json.loads(行)
                except Exception:
                    continue
                self._记索引(d, 计总数=False)

    def _恢复(self, s):
        """从快照还原 W/缓/机：这是账的快照，不是另一份账（判据 CF1）。"""
        mod = self.一式.mod
        宿 = self.宿主
        for k in ("拍", "睡", "轮"):
            宿.机.__setattr__(k, int((s.get("机") or {}).get(k, 0)))
        宿.S = float(s.get("S", 0.0))
        宿.混册 = set(s.get("混册") or [])
        self.入流总数 = int(s.get("入流数", 0))
        for row in s.get("缓") or []:
            a = 宿.造断言(**row)
            宿.缓.append(a)
            宿.入账(a)
        宿.重排()
        for k, v in (s.get("W") or {}).items():
            盒 = mod.权盒(宿)
            盒.v = float(v)
            宿.W[k] = mod.Dot({"权": 盒})

    def _该快照(self):
        """行数比上次落快照翻倍才落（1,2,4,8…）：不自造阈值，随账自缩放。"""
        return self.已写行数 >= max(1, self._末快照 * 2)

    def _写快照(self):
        """落一次快照（日志行数/入流数 与已写入行对齐）；不设大小上限。

        「维」必须随断言一起落：维是高维取权、DNA 标尺与太阳的基础，丢了就只剩空壳。
        带「维版」标记：旧快照（无维）一律不认，退回逐行重放——快照可丢，账不可残。
        """
        宿 = self.宿主
        W = 宿.W
        缓 = [{k: getattr(a, k) for k in ("文", "题", "极", "源", "权", "生",
                                          "印证", "态", "合自", "判", "维")}
              for a in 宿.缓]
        obj = {"维版": 1, "日志行数": self.已写行数,
               "机": {"拍": 宿.机.拍, "睡": 宿.机.睡, "轮": 宿.机.轮},
               "S": float(宿.S), "混册": sorted(宿.混册), "入流数": self.入流总数,
               "缓": 缓, "W": {k: float(v.权) for k, v in W.items()}}
        tmp = self.快照 + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
            f.flush()
        os.replace(tmp, self.快照)
        self._末快照 = self.已写行数

    def _让位(self, 本次权):
        """旧权让位：新事件进来时，旧权整体乘 旧总量/(旧总量+本次权)。

        账上位置是有限的：新事按自己的权站住，旧事就得让出同等份额，否则只加不减。
        真源只豁免“时间衰减”（睡窗按拍衰），不豁免“占位”——新事挤进来，真源一样让。
        不做全局归一（总量不守恒）：让位只压旧权，不削本次权，也不设阈值或下限。
        """
        try:
            本次权 = float(本次权)
        except (TypeError, ValueError):
            return 1.0
        if 本次权 <= 0:
            return 1.0
        W = self.宿主.W
        总 = sum(abs(float(v.权)) for v in W.values())
        if 总 <= 0:
            return 1.0
        f = 总 / (总 + 本次权)
        if 0.0 < f < 1.0:
            for v in W.values():
                v.权 *= f
        return f

    def _一拍(self, d):
        """推进一拍：入流律把断言放进缓，共积律把 学习率×权 当场加进 W。"""
        文 = str(d.get("文") or "")
        if not 文.strip():
            return None
        self._让位(d.get("权", 1.0))      # 旧权先让位，再让本次进账占位
        self.一式.外部拍([{
            "文": 文,
            "题": str(d.get("题") or 自动题(文)),
            "极": 1 if int(d.get("极", 1) or 1) >= 0 else -1,
            "源": str(d.get("源") or "真人"),
            "权": float(d.get("权", 1.0)),
            "维": d.get("维") or {},
        }])
        覆 = self._定覆盖(d)          # 判据 CZ：达权1且占优则覆盖同题旧判断
        return {"拍": int(self.宿主.机.拍), "覆盖": 覆}

    def _定覆盖(self, d):
        """判据 CZ：同题内 达权1 且 逐维占优 → 旧断言置 态=覆盖。

        死锁/契约/命名日三类身份不覆盖、也不去覆盖别人。实时与起机重放走同一函数，
        所以覆盖不写日志也能重放出来。
        """
        文 = str(d.get("文") or "")
        题 = str(d.get("题") or 自动题(文))
        权 = float(d.get("权", 1.0))
        源 = str(d.get("源") or "真人")
        维 = _规维(d.get("维"))
        if 权 < 1.0 or _是锁(源, 题):
            return []
        覆 = []
        for a in list(self.宿主.缓):
            if str(getattr(a, "文", "")) == 文:
                continue                      # 不跟自己比
            if str(getattr(a, "题", "")) != 题:
                continue                      # 只覆盖同题
            if str(getattr(a, "态", "活")) != "活":
                continue                      # 已被睡窗/覆盖处理过的不重复记
            if _是锁(getattr(a, "源", ""), getattr(a, "题", "")):
                continue                      # 锁定的判断不可覆盖
            if _占优(维, 权, _规维(getattr(a, "维", None)), float(getattr(a, "权", 0) or 0)):
                a.态 = "覆盖"
                覆.append({"文": getattr(a, "文", ""), "源": getattr(a, "源", ""),
                           "拍": int(getattr(a, "生", 0) or 0)})
        return 覆

    def _一拍多(self, 行们):
        """并列式：同一拍内多条入流，谁也不吞谁（不合成总分）。"""
        批 = []
        for d in 行们:
            文 = str(d.get("文") or "")
            if not 文.strip():
                continue
            批.append({"文": 文, "题": str(d.get("题") or 自动题(文)),
                       "极": 1 if int(d.get("极", 1) or 1) >= 0 else -1,
                       "源": str(d.get("源") or "真人"),
                       "权": float(d.get("权", 1.0)),
                       "维": d.get("维") or {}})
        self._让位(sum(x["权"] for x in 批))   # 同拍并列式：整批只让位一次（批总权）
        self.一式.外部拍(批)
        return {"拍": int(self.宿主.机.拍)}

    def _记索引(self, 行, 计总数=True):
        文 = str(行.get("文") or "")
        if not 文.strip():
            return
        旧 = self.索引.get(文)
        对 = set(self.宿主.对(文))
        分 = set(self.宿主.分子(文))
        # 边靠踩：本句每次入流算“踩”过它的所有对；顺带建反向索引（含该分子的所有键）
        签 = sha16(文 + "|" + str(行.get("题") or "") + "|" +
                  str(int(行.get("极", 1) or 1)) + "|" + str(行.get("源") or ""))
        self.已见事件.add(签)
        self.已见维[签] = _规维(行.get("维"))
        踩 = int(行.get("拍") or 0) or int(self.宿主.机.拍) or 1   # 拍未知按当前拍，免被当成“很久没踩”
        for k in 对:
            self.踩拍[k] = 踩
            for m in str(k).split("|"):
                self.含.setdefault(m, set()).add(k)
            self.对2文.setdefault(k, set()).add(文)      # 判据 DU2：对键→文（点亮取种子用）
        for s in 抽槽(文):
            self.槽含.setdefault(s, set()).add(文)      # 判据 DT5：槽→文（同槽才算一条边）
        # 判据 DU3：职衔只由「授衔事件」写；普通入流、权涨落一律动不到它。
        题k = str(行.get("题") or "")
        if 题k.startswith("职衔:") and "＝" in 文:
            对象 = 题k[3:]
            式子 = 文.split("＝", 1)[1]
            self.职衔表[对象] = {"对象": 对象, "式子": 式子, "分": 结构分(式子),
                                "授": int(行.get("时") or 0), "源": str(行.get("源") or "")}
        if 旧 is None:
            self.索引[文] = {"次数": 1, "拍": int(行.get("拍") or 0),
                             "时": int(行.get("时") or 0),
                             "源": str(行.get("源") or ""), "对": 对, "分": 分}
        else:
            旧.update({"次数": 旧.get("次数", 0) + 1, "拍": int(行.get("拍") or 旧.get("拍", 0)),
                       "时": int(行.get("时") or 旧.get("时", 0)),
                       "源": str(行.get("源") or 旧.get("源", "")), "对": 对, "分": 分})
        if 计总数:
            self.入流总数 += 1

    # ---------- 判据 DQ：权不是钉死的数，是每次调取的占比 ----------
    def 可调token(self, 加文=None):
        """此刻能被同时调取的事件 token 总量（同一文只算一次，被覆盖的不算）。

        `加文` 用于入流前先把本条自己算进去：还没进账的事件，也是这一次可调取的一份。
        """
        文们 = set()
        for a in self.宿主.缓:
            if str(getattr(a, "态", "活") or "活") == "活" and str(getattr(a, "文", "")).strip():
                文们.add(str(a.文))
        if 加文 is not None and str(加文).strip():
            文们.add(str(加文))
        总 = sum(耗token(w) for w in 文们)
        return 总 if 总 > 0 else 1.0

    def 现权(self, 文):
        """现权 = 本条 token ÷ 此刻可调取总量（0~1]；账变、事件补维，得数自己跟着变。"""
        return 耗token(文) / self.可调token(加文=文)

    @staticmethod
    def _并列(活):
        """判据 DT：同一拍入流的那几条子式＝一个并列式＝一个维度。维数不封顶、不预定义。

        读数＝这一列自己的得数：列内子式的维表逐键相加后取绝对值和（沿用 DR 口径）。
        加和只发生在**同一列内部**；跨列并列，不合成总分。
        「几维的 1」＝有几列各自读数达 1（1 沿用源式里的 1，与 DNA 上链同单位）。
        注意不能拿"权和"当读数：DP 同批归一会让每列恒为 1，逐维就分不出来了。
        """
        并列 = {}
        for a in 活:
            拍k = int(getattr(a, "生", 0) or 0)
            格 = 并列.setdefault(拍k, {"拍": 拍k, "子式": 0, "合维": {}})
            格["子式"] += 1
            for k, v in (getattr(a, "维", None) or {}).items():
                try:
                    格["合维"][str(k)] = 格["合维"].get(str(k), 0.0) + float(v or 0)
                except (TypeError, ValueError):
                    continue
        并列式 = []
        for v in sorted(并列.values(), key=lambda x: x["拍"]):
            读数 = sum(abs(x) for x in v["合维"].values())
            并列式.append({"拍": v["拍"], "子式": v["子式"], "读数": round(读数, 6),
                           "维数": len(v["合维"]), "达1": bool(读数 >= 1.0)})
        return 并列式, sum(1 for v in 并列式 if v["达1"])

    def 并列式读数(self, 题):
        """按事件（题）读它的全部并列式：一个事件展开成几维、每维读到多少、几维达 1。

        子式各有各的文，题才是事件本身——所以这里按题取，不按文取。
        """
        with self._锁:
            活 = [a for a in self.宿主.缓
                  if str(getattr(a, "题", "")) == str(题)
                  and str(getattr(a, "态", "活") or "活") == "活"]
            并列式, 共判1 = self._并列(活)
            return {"题": str(题), "并列式": 并列式,
                    "并列数": len(并列式), "共判1": 共判1}

    def 已问(self, 文, 题=None, 源="真人", 极=1):
        """判据 DV：这句是否已经在账里（同一签名出现过）。第二遍起为真，可重放还原。"""
        签 = sha16(str(文) + "|" + str(题 or 自动题(文)) + "|" + str(int(极)) + "|" + str(源))
        return 签 in self.已见事件

    def 复问(self, 文, 题=None, 源="真人", 极=1):
        """判据 DV：同一句被问过几遍（只读调用数，不改账、不推拍）。

        调用数只在「重复入流」时累加，所以返回值 = 这句此前被重复的次数；
        0 表示第一次问，1 表示第二遍。上下文不靠另建缓存，靠账里已有的签名。
        """
        签 = sha16(str(文) + "|" + str(题 or 自动题(文)) + "|" + str(int(极)) + "|" + str(源))
        return int(self.调用数.get(签, 0))

    # ---------- 唯一写入口 ----------
    耗token = staticmethod(耗token)
    自动题 = staticmethod(自动题)
    sha16 = staticmethod(sha16)

    def 入流(self, 文, 源="真人", 权=None, 维=None, 题=None, 极=1, 记=True):
        """一条事件进账。权显式给的原样进（不截断）；不给＝按当次可调取总量现算。

        判据 DP：权是「调取 token 的百分比权限」= 本条 token ÷ 同时可调取的 token 总数。
        同批（入流批量/并列式/对话轮）由调用方算好每条占比后传权；
        单条没给权也不再写死 1：按账里此刻可调取的全部事件 token 现算（判据 DQ）。
        """
        文 = str(文 or "")
        if not 文.strip():
            raise ValueError("入流文本不能为空")
        权 = self.现权(文) if 权 is None else float(权)
        题k = str(题 or 自动题(文))
        签 = sha16(文 + "|" + 题k + "|" + str(int(极)) + "|" + str(源))
        新维 = _规维(维)
        with self._锁:
            if 签 in self.已见事件:
                旧维 = self.已见维.get(签) or {}
                # 判据 DR：同一句话带**新维**再进来＝追加要求，是新事件，不是重复调用。
                # 只有维没变才是调用——第一次提出不会被固权，后来的要求都能加上去。
                if all(abs(float(新维.get(k, 0.0)) - float(旧维.get(k, 0.0))) <= 0.0
                       for k in set(新维) | set(旧维)):
                    self.调用数[签] = self.调用数.get(签, 0) + 1
                    return {"文": 文, "题": 题k, "极": int(极), "源": str(源),
                            "权": float(权), "维": 维, "时": int(time.time()),
                            "拍": int(self.宿主.机.拍), "调用": True,
                            "调用次数": self.调用数[签]}
            self.已见事件.add(签)
            self.已见维[签] = dict(新维)   # 记“上一次展开”，下次拿它比增量（不累加，免自我加码）
        行 = {"文": 文, "题": 题k, "极": int(极),
              "源": str(源), "权": float(权), "维": 维, "时": int(time.time())}
        with self._锁:
            r = self._一拍(行)
            行["拍"] = r["拍"] if r else int(self.宿主.机.拍)
            if r and r.get("覆盖"):
                行["覆盖"] = r["覆盖"]
            if 记:
                with open(self.日志, "a", encoding="utf-8") as f:
                    f.write(json.dumps(行, ensure_ascii=False) + "\n")
                    f.flush()   # 只 flush 到 OS：训练每拍一条，逐条 fsync 会把训练拖慢
                self.已写行数 += 1
            self._记索引(行)
            if 记 and self._该快照():
                self._写快照()      # 快照的 日志行数/入流数 与已写入的行严格对齐
            return dict(行)

    def 入流并列式(self, 文, 式子表, 源="助手", 权=None):
        """一轮凝练成一条并列式：多个子式同拍入流，互不吞并。

        `式子表` = [{"文":…, "题":…, "极":±1, "权":…, "维":{…}}, …]
        并列式不合成总分：每个子式各自进账，同拍表示"它们是同一轮里的并列项"。
        判据 DP：同拍就是"同时可调取"的那一批——子式没给权时，权 = 该子 token / 本批 token 总和
        （百分比权限，同批加起来=1）；显式给的权原样进。
        """
        式子 = list(式子表 or [])
        if not 式子:
            raise ValueError("并列式至少要有一个子式")
        批总 = sum(耗token(str(子.get("文") or 文)) for 子 in 式子) or 1.0
        行们 = []
        for 子 in 式子:
            文k = str(子.get("文") or 文)
            权k = 子.get("权", 权)
            权k = (耗token(文k) / 批总) if 权k is None else float(权k)
            行们.append({"文": 文k, "题": str(子.get("题") or 自动题(文k)),
                         "极": int(子.get("极", 1) or 1), "源": str(子.get("源") or 源),
                         "权": 权k, "维": 子.get("维"),
                         "时": int(time.time())})
        with self._锁:
            新行们 = []
            for 行 in 行们:
                签 = sha16(行["文"] + "|" + 行["题"] + "|" + str(int(行["极"])) + "|" + str(行["源"]))
                if 签 in self.已见事件:      # 同一事件重复 = 调用：只记次数，不推拍、不加权
                    self.调用数[签] = self.调用数.get(签, 0) + 1
                    行["调用"] = True
                    行["拍"] = int(self.宿主.机.拍)
                    continue
                self.已见事件.add(签)
                行["调用"] = False
                新行们.append(行)
            if 新行们:
                r = self._一拍多(新行们)
                for 行 in 新行们:
                    行["拍"] = r["拍"]
                    self._记索引(行)
                    self.已写行数 += 1
                    with open(self.日志, "a", encoding="utf-8") as f:
                        f.write(json.dumps(行, ensure_ascii=False) + "\n")
                if self._该快照():
                    self._写快照()
            else:
                r = {"拍": int(self.宿主.机.拍)}
        return {"拍": r["拍"], "条数": len(新行们), "式子": [x["文"] for x in 新行们],
                "行": 行们}

    def 入流外部(self, 文, 反馈, 权=None):
        """外部模型的反馈并进同一份账（只留通路，不绑定具体模型）。

        `反馈` 可为 {维名: 值} 或稠密向量 [v0, v1, ...]。
        只借反馈、不借推理：外部权重不进账，进账的只有这一条反馈；
        源=外部，抛掉之后仍能追到"这条维最初是谁带来的"。
        """
        return self.入流(文, 源="外部", 权=权, 维=_规维(反馈))

    def 入流批量(self, 文表, 源="榜样", 权=None, 维=None):
        """一次进多条（训练一片一拍一条），返回真正入账的条数。

        判据 DP：同一批＝同时可调取的那一批；没给权时每条权 = 该条 token / 本批 token 总和。
        """
        表 = list(文表 or [])
        批总 = sum(耗token(w) for w in 表) or 1.0
        n = 0
        for w in 表:
            try:
                权k = 权 if 权 is not None else (耗token(w) / 批总)
                self.入流(w, 源=源, 权=权k, 维=维)
                n += 1
            except ValueError:
                continue
        return n

    # ---------- 唯一读入口 ----------
    def 读W(self, 文):
        """该文本在这份账里的地位：权=它在 W 里所有分子对的权和（不截断）。"""
        文 = str(文 or "")
        with self._锁:
            # 判据 DT4：缓存只在「账版没变、拍也没变」时有效——只是省一次现算，不是把得数固定下来。
            版 = (self._账版, int(self.宿主.机.拍))
            旧读 = self._读缓存.get(文)
            if 旧读 is not None and 旧读[0] == 版:
                self.读缓存命中 += 1
                return copy.deepcopy(旧读[1])
            if not self.含 and self.宿主.W:     # 重放后惰性重建反向索引（纯视图，不写账）
                for k in self.宿主.W:
                    for m in str(k).split("|"):
                        self.含.setdefault(m, set()).add(k)
            W = self.宿主.W
            对 = set(self.宿主.对(文))
            分子 = set(self.宿主.分子(文))
            for k in 对:
                分子 |= set(str(k).split("|"))
            键集 = set(对)
            for m in 分子:                      # 跨对也读：章鱼|老师 同时挂在两端账下
                键集 |= self.含.get(m, set())
            今 = int(self.宿主.机.拍)
            率 = self._衰率()
            权 = 0.0
            数 = 0
            最强 = 0.0
            for k in 键集:
                if k not in W:          # 只读不建：查账不许顺手造键
                    continue
                v = float(W[k].权) * ((1.0 - 率) ** max(0, 今 - int(self.踩拍.get(k, 今))))
                权 += v
                数 += 1
                if abs(v) > abs(最强):
                    最强 = v
            活 = [a for a in self.宿主.缓 if a.文 == 文]
            印 = self.索引.get(文) or {}
            # 判据 CZ：被覆盖的不再算“现行”，读W 取现行的最后一条；被覆盖数照实出证。
            现行 = [a for a in 活 if str(getattr(a, "态", "活")) == "活"]
            末 = (现行 or 活)[-1] if (现行 or 活) else None
            # 判据 DR：得数不是刻在事件上的常数——是此刻活着的那几条事件逐维相加的现算值。
            # 第一次提出只占它展开的那几维；之后每次追加新要求，维进来，得数跟着涨。
            合维 = {}
            for a in 现行:
                for k, v in (getattr(a, "维", None) or {}).items():
                    try:
                        合维[str(k)] = 合维.get(str(k), 0.0) + float(v or 0)
                    except (TypeError, ValueError):
                        continue
            得数 = sum(abs(v) for v in 合维.values())
            # 判据 DT：一个并列式＝一个维度（同一拍入流的那几条子式），维数不封顶、不预定义。
            并列式, 共判1 = self._并列(现行)
            # 位与权是两件事（职衔／职务）：
            #   权＝这份量在账上的份量，实时涨落；
            #   位＝DNA 链上的席位，只收“达到 1”的条目，同链按**上链时间**排（第一天 > 吃饭）。
            # 所以位不是权的函数：权涨到天上，位也不动；跌下 1 就下链（位消失）。
            位 = None
            在上链 = False
            链上数 = 0
            根权 = 0.0
            根文 = None
            根生 = None
            for a in self.宿主.缓:
                if a.源 == "真" and a.态 == "活" and (根生 is None or a.生 < 根生):
                    根文, 根生 = a.文, a.生       # 第一天／第一次命名：最早的那条真源
            if 根文 is not None:
                for k in self.宿主.对(根文):
                    if k in W:
                        根权 += float(W[k].权)
            # DNA 链：权达到 1（单位是源式里的 1，不是新常数）且仍活着；同一文只占一个席位（取最早）
            最早 = {}
            for a in self.宿主.缓:
                if a.态 != "活":
                    continue
                权a = 0.0
                for k in self.宿主.对(a.文):
                    if k in W:
                        权a += float(W[k].权)
                if 权a >= 1.0:
                    旧 = 最早.get(a.文)
                    if 旧 is None or a.生 < 旧[0]:
                        最早[a.文] = (a.生, a.文, a)
            链 = sorted(最早.values(), key=lambda t: (t[0], t[1]))   # 时间给位意义：越早上链位越高
            链上数 = len(链)
            for k, (_, 文k, ak) in enumerate(链):
                if 文k == 文:              # 按文匹配：同文多次入流只占一个席位
                    位, 在上链 = k, True
                    break
        结果 = {"文": 文, "sha16": sha16(文),
                "权": round(权, 6), "对": 数, "最强对权": round(最强, 6),
                "现权": round(self.现权(文), 6),
                "得数": round(得数, 6), "展开维": len(合维),
                # 判据 DR2：两路读数分字段摆出来，不合成一个总分——
                # dim_abs_sum＝逐维相加取绝对值和（现口径）；dim_union_count＝并进来的维数。
                # 主口径要由法院裁，本账不自己裁：未裁时主口径一律 UNKNOWN，不许拿一个数冒充。
                "dim_abs_sum": round(得数, 6), "dim_union_count": len(合维),
                "dr_primary": "UNKNOWN",
                "dr_说明": "主口径未裁：dim_abs_sum 与 dim_union_count 并列，不合成总分",
                "并列式": 并列式, "并列数": len(并列式), "共判1": 共判1,
                "位": 位, "在上链": 在上链, "链上数": 链上数, "根权": round(根权, 6),
                "维数": (sum(1 for v in ((getattr(末, "维", None) or {}) if 末 is not None else {}).values()
                           if float(v or 0) > 0)),
                "维表": dict(getattr(末, "维", None) or {}) if 末 is not None else {},
                "无尺": bool(末 is not None and 根权 <= 0),
                "在册": bool(活) or (文 in self.索引),   # 断言可被忘，账（日志）不丢
                "态": 末.态 if 末 else "未入流",
                "被覆盖": max(0, len(活) - len(现行)),
                "源": 末.源 if 末 else (印.get("源") or ""),
                "印证": max([int(a.印证) for a in 现行], default=0),
                "拍": 末.生 if 末 else 印.get("拍"),
                "入流次数": 印.get("次数", 0),
                "最近入流": ({"拍": 印.get("拍"), "时": 印.get("时"),
                              "源": 印.get("源")} if 印 else None)}
        with self._锁:
            self._读缓存[文] = ((self._账版, int(self.宿主.机.拍)), copy.deepcopy(结果))
        return 结果

    def _衰率(self):
        """边衰速率＝一式已有的遗忘率 (1−供.衰)，零新常数；读不到就不衰（0）。

        之前误用了 `供.学习率`(0.3) 当遗忘率——那是学习速率，遗忘率该是 (1−0.85)=0.15。
        用错的结果：每拍涨 30%、折 30%，净值 -9%，权反而越训越低。
        """
        try:
            return max(0.0, 1.0 - float(self.一式.env["供"]["衰"]))
        except Exception:
            return 0.0

    def 读W批量(self, 文表):
        return [self.读W(t) for t in (文表 or [])]

    # ---------- 奖励归属（判据 DY：r 反馈进候选） ----------
    def 奖励归属(self, 题):
        """这一题上一轮挣到的 r 落到了哪条候选上——只读账里的活断言。

        题名 `奖励句:<题>|<句签>`，句签＝sha16(句)[:8]。返回 {句签: r}；没有就空。
        奖励句是判据 DY 的视图：它不另建账，就是同一份事件流里的几条事件；
        被覆盖后就自然消失（旧判断不再参与这一轮的候选排序）。
        """
        前 = "奖励句:%s|" % str(题 or "")
        出 = {}
        with self._锁:
            for a in list(self.宿主.缓):
                if str(getattr(a, "态", "活") or "活") != "活":
                    continue
                t = str(getattr(a, "题", "") or "")
                if not t.startswith(前):
                    continue
                r = float((_规维(getattr(a, "维", None)) or {}).get("r", 0.0) or 0.0)
                出[t[len(前):]] = r
        return 出

    # ---------- 按题取现行断言（判据 DF：记忆接管） ----------
    def 按题取活(self, 题):
        """只读：同题的活断言，按权降序（并列不合成总分）。

        判据 DF 用它判断「这件事我已经有过判断了没有」——
        有就直接用，不必再去静态库检索一遍。被覆盖的断言自然消失，新判断自动接手。
        """
        题 = str(题 or "")
        出 = []
        with self._锁:
            for a in list(self.宿主.缓):
                if str(getattr(a, "态", "活") or "活") != "活":
                    continue
                if str(getattr(a, "题", "")) != 题:
                    continue
                文 = str(getattr(a, "文", "") or "")
                if not 文.strip():
                    continue
                出.append({"文": 文, "源": str(getattr(a, "源", "") or ""),
                          "权": float(getattr(a, "权", 0) or 0),
                          "维": dict(_规维(getattr(a, "维", None))),
                          "拍": int(getattr(a, "生", 0) or 0)})
        出.sort(key=lambda x: -x["权"])
        return 出

    # ---------- 点亮用的倒排（判据 DU2：只碰倒排，不扫账） ----------
    def _补文断(self):
        """把缓里新增的断言并进「文→断言」视图。

        缓只追加（睡窗/覆盖只改态，不出队），所以按尾部增量补；一旦发现变短就整体重建。
        这是视图不是账：不写日志、不进快照。
        """
        缓 = self.宿主.缓
        n = len(缓)
        if n < self._文断尾:
            self.文断 = {}
            self._文断尾 = 0
        if n == self._文断尾:
            return
        for i in range(self._文断尾, n):
            a = 缓[i]
            文 = str(getattr(a, "文", "") or "")
            if not 文:
                continue
            组 = self.文断.get(文)
            if 组 is None:
                self.文断[文] = [a]
            elif all(x is not a for x in 组):
                组.append(a)
        self._文断尾 = n

    def 含文(self, 分子集):
        """含这些分子的「文」集合：分子→对键→文，只读倒排。

        判据 DU2：点亮取种子、往外传，都走这一条倒排；不遍历全部活断言。
        """
        文们 = set()
        for m in (分子集 or ()):
            for k in self.含.get(m, ()):
                文们 |= self.对2文.get(k, set())
        return 文们

    def 抽槽(self, 文):
        """实例口径的抽槽：交给模块函数，点亮/法院都走同一条（判据 DT5）。"""
        return 抽槽(文)

    def 含槽(self, 槽集):
        """含这些槽的「文」集合：只读倒排，不遍历全部活断言（判据 DT5）。"""
        文们 = set()
        for s in (槽集 or ()):
            文们 |= self.槽含.get(s, set())
        return 文们

    def 取断言(self, 文):
        """按文取断言（同一句可能有多条：不同源/不同题）。只查视图，不扫账。"""
        文 = str(文 or "")
        with self._锁:
            self._补文断()
            return list(self.文断.get(文, []))

    # ---------- 职衔账（判据 DU3：与权分家，家算只排位不进权） ----------
    def 授衔(self, 对象, 式子, 源="总司令"):
        """授衔是一次事件：写进同一份账（题=职衔:<对象>），账里据此重建职衔视图。

        职衔不是权：普通 ΔW、权归零、睡窗衰都改不了它；要改只能再授一次衔。
        """
        对象 = str(对象 or "").strip()
        式子 = str(式子 or "").strip()
        if not 对象 or not 式子:
            raise ValueError("授衔要有对象和式子")
        行 = self.入流("授衔[%s]＝%s" % (对象, 式子), 源=源, 题="职衔:" + 对象)
        with self.职衔锁:
            self.职衔表[对象] = {"对象": 对象, "式子": 式子, "分": 结构分(式子),
                                "授": int(行.get("时") or 0), "源": str(源)}
        return dict(self.职衔表[对象])

    def 职衔(self, 对象):
        """只读：这件的职衔。没授过就返回 {}——空缺是 UNKNOWN，不是 0 分。"""
        with self.职衔锁:
            return dict(self.职衔表.get(str(对象 or "").strip()) or {})

    def 比职衔(self, a, b):
        """只读：比位阶。缺一件就 UNKNOWN，不拿 0 分充数；相等报 tie。"""
        ja, jb = self.职衔(a), self.职衔(b)
        if not ja or not jb:
            return {"序": "UNKNOWN", "a": ja.get("分"), "b": jb.get("分"),
                    "因": "未授衔" if (not ja or not jb) else ""}
        x, y = float(ja["分"]), float(jb["分"])
        序 = "tie" if abs(x - y) <= 0.0 else ("a>b" if x > y else "a<b")
        return {"序": 序, "a": x, "b": y}

    # ---------- 锁断言（判据 CZ：死锁/契约/命名是底层闸） ----------
    def 锁断言(self):
        """只读：账里所有活着的锁断言（源∈锁源 或 题以锁题前缀开头）。

        工具动手之前先问一句"这件事有没有被我锁住"——
        有就不动，高维权也覆盖不了。
        """
        出 = []
        with self._锁:
            for a in list(self.宿主.缓):
                if str(getattr(a, "态", "活") or "活") != "活":
                    continue
                源 = str(getattr(a, "源", "") or "")
                题 = str(getattr(a, "题", "") or "")
                if not _是锁(源, 题):
                    continue
                文 = str(getattr(a, "文", "") or "")
                if not 文.strip():
                    continue
                出.append({"文": 文, "题": 题, "源": 源,
                          "权": float(getattr(a, "权", 0) or 0)})
        出.sort(key=lambda x: -x["权"])
        return 出

    # ---------- 关联视图（联想记忆） ----------
    def 联想留痕(self, 文, top=None):
        """共享分子对条数 → 共享分子数 → 最强对权 → 拍号，逐维占优，不合成总分。

        零新常数：不设「共几个分子才算联想」的门（旧代码写 2），也不设默认条数（旧代码 top=3，
        总线又写死 top=2）。不给 top 就是全部相关候选；top=0 就是真零，不被 max(1,·) 改成一条。
        这里只排相关性，不承担消歧——「苹果」是水果还是手机，由权去分（见 词枢）。
        """
        文 = str(文 or "")
        问对 = set(self.宿主.对(文))
        问分 = set(self.宿主.分子(文))
        if not 问对 and not 问分:
            return {"文": 文, "候选": [], "候选数": 0, "预算": top, "截断": False}
        出 = []
        with self._锁:
            W = self.宿主.W
            for 他, d in self.索引.items():
                if 他 == 文:
                    continue
                共 = 问对 & (d.get("对") or set())
                共分 = 问分 & (d.get("分") or set())
                if not 共 and not 共分:          # 一个分子都不共，才真的无关
                    continue
                强 = max((abs(float(W[k].权)) for k in 共 if k in W), default=0.0)
                出.append((len(共), len(共分), 强, int(d.get("拍", 0)), 他, d.get("源", "")))
        出.sort(key=lambda x: (-x[0], -x[1], -x[2], -x[3]))
        选 = 出 if top is None else 出[:max(0, int(top))]
        return {"文": 文,
                "候选": [{"文": x[4], "共享对": x[0], "共享分子": x[1],
                          "最强对权": round(x[2], 6), "拍": x[3], "源": x[5]} for x in 选],
                "候选数": len(出), "预算": top, "截断": top is not None and len(出) > len(选)}

    def 联想(self, 文, top=None):
        """联想只出证、不消歧；消歧看 词枢 的簇权差。不给 top 不截断。"""
        return self.联想留痕(文, top=top)["候选"]

    def 词枢(self, 分):
        """一个分子（词）的权，以及它的语境簇：消歧靠簇权差，不靠排序位次。

        权(m)   = Σ|W[m|*]|，只读已有分子对，不另造账。
        簇      = 含 m 的活事件按共享分子对连通，一簇＝一种语境（如 苹果·水果 / 苹果·手机）。
        簇权    = 簇内所有含 m 的对权之和。
        未解释权 = 总权 − 首簇权：既是「这词还剩多少没说清」，也是这一轮该拨给辨析的算力。
        没有阈值、没有条数、没有 topN。
        """
        分 = str(分 or "")
        母 = self.含.get(分) or set()
        if not 母:
            return {"分": 分, "总权": 0.0, "簇": [], "首簇": None, "未解释权": 0.0}
        with self._锁:
            W = self.宿主.W
            权表 = {k: abs(float(W[k].权)) for k in 母 if k in W}
            事件 = []
            for 文, d in self.索引.items():
                if 分 not in (d.get("分") or ()):
                    continue
                事对 = {k for k in (d.get("对") or ()) if 分 in str(k).split("|")}
                if 事对:
                    事件.append((文, 事对, d.get("源", "")))
            # 并查集：两件事共享一个含该分子的对，就是同一语境
            父 = list(range(len(事件)))

            def 找(i):
                while 父[i] != i:
                    父[i] = 父[父[i]]
                    i = 父[i]
                return i
            for i in range(len(事件)):
                for j in range(i + 1, len(事件)):
                    if 事件[i][1] & 事件[j][1]:
                        a, b = 找(i), 找(j)
                        if a != b:
                            父[a] = b
            组 = {}
            for i, (文, 事对, 源) in enumerate(事件):
                组.setdefault(找(i), {"文": [], "对": set(), "源": set()})
                组[找(i)]["文"].append(文)
                组[找(i)]["对"] |= 事对
                组[找(i)]["源"].add(源)
            簇们 = []
            for g in 组.values():
                簇权 = sum(权表.get(k, 0.0) for k in g["对"])
                簇们.append({"文": g["文"], "对": sorted(g["对"]), "源": sorted(g["源"]),
                            "簇权": round(簇权, 6)})
            簇们.sort(key=lambda x: (-x["簇权"], -len(x["文"])))
        总 = sum(权表.values())
        return {"分": 分, "总权": round(总, 6), "簇": 簇们,
                "首簇": (簇们[0] if 簇们 else None),
                "未解释权": round(总 - (簇们[0]["簇权"] if 簇们 else 0.0), 6)}

    # ---------- 视图挂载（只读） ----------
    def 注册视图(self, 名, 取数, 说明=""):
        self.视图表[名] = {"取数": 取数, "说明": 说明}
        return 名

    def 视图(self, 名, *a, **k):
        d = self.视图表.get(名)
        if not d:
            raise KeyError("没注册这个视图：%s" % 名)
        return d["取数"](*a, **k)

    def 视图表_说明(self):
        return {k: v.get("说明", "") for k, v in self.视图表.items()}

    # ---------- 状态 ----------
    def 状态(self):
        with self._锁:
            return {"拍": int(self.宿主.机.拍),
                    "睡": int(self.宿主.机.睡),
                    "轮": int(self.宿主.机.轮),
                    "S": round(float(self.宿主.S), 3),
                    "入流数": self.入流总数,
                    "在册断言": len(self.宿主.缓),
                    "W对数": len(self.宿主.W),
                    "重放行数": self.重放行数,
                    "日志": self.日志,
                    "视图": sorted(self.视图表)}
