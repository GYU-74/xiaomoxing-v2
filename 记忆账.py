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

from token计量 import 耗token, 计量值, 计量值批量, 状态 as token计量状态

# 不设条目上限：联想视图保留全部入流索引（与日志同序，不截断）。
# 快照触发不设固定阈值：行数比上次快照翻倍才落一次（1,2,4,8…自缩放）。

# 公开读数省略尺＝新差分主链；只有显式 None／False 才进入旧固定折旧对照。
_差分参数省略 = object()


def 默认差分尺():
    return {"期待口径": "上一回暂时得数", "扣形": "线性实验",
            "初始期待来源": "TA_2026-12-30_新事第一回为0",
            "记忆边差分": True, "允许旧权观察适配": False,
            "E8借路": True, "默认来源": "2026-12-30_Python内部主链默认新链"}


def _解析差分尺(尺):
    if 尺 is _差分参数省略:
        return 默认差分尺()
    if 尺 is None or 尺 is False:
        return None
    if not isinstance(尺, dict):
        raise ValueError("边差分尺只能是省略、字典或显式None/False旧对照")
    return copy.deepcopy(尺)


def 耗量(文):
    """内部权计量：真 token READY 才用真值；UNKNOWN 只走显式标记的旧权代理。"""
    return 计量值(文)[0]


def 耗量批量(文们):
    """整批共享一次资产状态与数值缓存，避免每条事件重复读配置。"""
    return [x[0] for x in 计量值批量(文们)]


def _计量账(显式=False):
    """把本次权的计量口径写进日志；重放只读旧权，绝不用新分词器改写历史。"""
    if 显式:
        return {"权计量": "显式权"}
    st = token计量状态()
    return {"权计量": "真token" if st.get("可用") else "非空白字符代理（不是token）",
            "token状态": st.get("状态", "UNKNOWN"),
            "token来源": st.get("token_source", "UNKNOWN"),
            "计量原因": st.get("原因", "")}


def _规范预算(top):
    """None＝不截断；非负整数＝调用方／法院当次明确给出的预算。"""
    if top is None:
        return None
    n = int(top)
    if n < 0:
        raise ValueError("候选预算不能为负")
    return n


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


def _占优明细(新维, 新权, 旧维, 旧权):
    """返回逐维关系，不把多维压成标量；两边都无维时沿用权作为唯一维。"""
    新维 = _规维(新维)
    旧维 = _规维(旧维)
    if not 新维 and not 旧维:
        新维, 旧维 = {"权": float(新权)}, {"权": float(旧权)}
    逐维 = []
    强 = 劣 = False
    for k in sorted(set(新维) | set(旧维)):
        a = float(新维.get(k, 0.0) or 0.0)
        b = float(旧维.get(k, 0.0) or 0.0)
        序 = ">" if a > b else ("<" if a < b else "=")
        强 = 强 or a > b
        劣 = 劣 or a < b
        逐维.append({"维": k, "新": a, "旧": b, "序": 序})
    序 = ("互有胜负" if 强 and 劣 else
          "占优" if 强 else
          "被占优" if 劣 else "并列")
    return {"序": 序, "逐维": 逐维, "严格维": [x["维"] for x in 逐维 if x["序"] == ">"]}


def _占优(新维, 新权, 旧维, 旧权):
    """判据 CZ：每维≥且至少一维>才占优；互有胜负与平手都不算赢。"""
    return _占优明细(新维, 新权, 旧维, 旧权)["序"] == "占优"


def sha16(文):
    return hashlib.sha256(str(文 or "").encode("utf-8")).hexdigest()[:16]


def 自动题(文):
    """一条文本一个题：同一句重复入流落进同一题，印证才有处可加。"""
    return "文:" + sha16(文)[:12]


# 完整事件链：链身份把跨题、跨拍、内外部子事件连成一事；并列式仍按“题＋拍”各自成维。
# 原件只保存用户／工具带来的原文与来源，不用模型自产答替代它。
事件关系字段 = ("链", "父文", "根", "关系", "检索词", "证据", "原件",
               "差分得到", "差分得到来源", "E8借路")


def _事件关系字段(d, 链=None):
    d = d if isinstance(d, dict) else {}
    出 = {}
    链v = str(链 or d.get("链") or "").strip()
    if 链v:
        出["链"] = 链v
    for k in ("父文", "关系", "检索词", "原件", "差分得到来源"):
        v = str(d.get(k) or "").strip()
        if v:
            出[k] = v
    if d.get("差分得到") is not None:
        出["差分得到"] = float(d.get("差分得到"))
    if isinstance(d.get("E8借路"), dict):
        出["E8借路"] = copy.deepcopy(d.get("E8借路"))
    if bool(d.get("根")):
        出["根"] = True
    证据 = [str(x) for x in (d.get("证据") or []) if str(x).strip()]
    if 证据:
        出["证据"] = 证据
    return 出


def _贴事件关系(a, d):
    """关系随活断言走；实时、日志重放和快照恢复都调用同一口径。"""
    for k, v in _事件关系字段(d).items():
        try:
            setattr(a, k, copy.deepcopy(v))
        except Exception:
            try:
                a.__dict__[k] = copy.deepcopy(v)
            except Exception:
                pass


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
        # 每条分子对的原始踩边史：只从唯一事件日志重建，不另造事实或固定状态。
        self.边踩史 = {}
        # 每条原事件只在这里登记一次，供 E8 重放事件级暂时得数；不是另一份正本。
        self.事件史 = []
        self.含 = {}
        # 判据 DU2：点亮只许碰倒排，不许每次遍历全部活断言。
        # 分子→对键由 `含` 建；这里补两张反向视图：对键→文、文→断言（缓只追加，按尾增量补）。
        # 都是视图：丢了按日志重放重建，不是另一份账，不写盘。
        self.对2文 = {}
        self.文断 = {}
        self._文断尾 = 0
        # 梦投影倒排只是可重建视图：分子／对 →（梦，原事件），查询不遍历记忆全库。
        self._梦倒排 = {}
        self._梦册 = {}
        self._梦进度 = {}
        self._梦尾 = {}
        # 判据 DT5：槽倒排（槽:值 → 文）。槽从句子自己长，维数不设上限，不预定义维表。
        self.槽含 = {}
        # 完整事件链倒排：链 → 文；读取只取该链，不扫描 Source 或全库。
        self.链含 = {}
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
                        and int(s.get("维版", 0)) == 1
                        and int(s.get("太阳版", 0)) == 1
                        and int(s.get("轻梦版", 0)) == 1
                        and int(s.get("投影版", 0)) == 1
                        and int(s.get("演绎版", 0)) == 1
                        and int(s.get("址箱版", 0)) == 1
                        and int(s.get("事件链版", 0)) == 1):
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
        """重放尾段；同一拍号的连续工作行必须按并列式同拍恢复。

        旧实现逐行一拍，会把 live 的一批并列事件拆成不同拍，进而改变事件 ID、
        太阳身份与轻梦择路。睡拍始终单独成拍，不与工作行合并。
        """
        if not os.path.isfile(self.日志):
            return
        行们 = []
        with open(self.日志, encoding="utf-8") as f:
            for i, 行 in enumerate(f):
                if i < 起 or not 行.strip():
                    continue
                try:
                    行们.append(json.loads(行))
                except Exception:
                    continue
        i = 0
        while i < len(行们):
            d = 行们[i]
            if str(d.get("类") or "") == "权变":
                self._应用权变(d)
                self.重放行数 += 1
                i += 1
                continue
            if str(d.get("类") or "") == "睡拍":
                self._一拍(d)
                self.重放行数 += 1
                i += 1
                continue
            组 = [d]
            try:
                同拍 = int(d.get("拍", 0) or 0)
            except (TypeError, ValueError):
                同拍 = 0
            j = i + 1
            while 同拍 > 0 and j < len(行们):
                后 = 行们[j]
                if str(后.get("类") or "") in ("睡拍", "权变"):
                    break
                try:
                    后拍 = int(后.get("拍", 0) or 0)
                except (TypeError, ValueError):
                    后拍 = 0
                if 后拍 != 同拍:
                    break
                组.append(后)
                j += 1
            if len(组) > 1 or d.get("并列入流"):
                self._一拍多(组)
            else:
                self._一拍(d)
            self.入流总数 += len(组)
            self.重放行数 += len(组)
            i = j

    def _建索引(self):
        """扫日志重建联想视图（只读文本、拍、源；不算权，不进账）。"""
        self.索引 = {}
        self.链含 = {}
        self.边踩史 = {}
        self.事件史 = []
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
                if str(d.get("类") or "") == "权变":
                    continue                # 权变改既有断言，不新增文本索引或入流次数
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
            基础 = {k: row.get(k) for k in ("文", "题", "极", "源", "权", "生",
                                          "印证", "态", "合自", "判", "维", "事件类")}
            a = 宿.造断言(**基础)
            _贴事件关系(a, row)
            宿.缓.append(a)
            宿.入账(a)
        宿.重排()
        for k, v in (s.get("W") or {}).items():
            盒 = mod.权盒(宿)
            盒.v = float(v)
            宿.W[k] = mod.Dot({"权": 盒})
        # 太阳／待梦／梦境与 W 同属可恢复运行账；缺太阳版的旧快照不会走到这里。
        宿.太阳账 = copy.deepcopy(s.get("太阳账") or [])
        宿.待梦太阳 = [str(x) for x in (s.get("待梦太阳") or [])]
        宿.梦境账 = copy.deepcopy(s.get("梦境账") or [])
        宿.已梦太阳 = set(str(x) for x in (s.get("已梦太阳") or []))
        宿.址箱 = copy.deepcopy(s.get("址箱") or 宿.址箱)
        宿.已址梦 = set(str(x) for x in (s.get("已址梦") or []))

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
        缓 = []
        for a in 宿.缓:
            行 = {k: getattr(a, k) for k in ("文", "题", "极", "源", "权", "生",
                                           "印证", "态", "合自", "判", "维", "事件类")}
            行.update(_事件关系字段({k: getattr(a, k, None) for k in 事件关系字段}))
            缓.append(行)
        obj = {"维版": 1, "太阳版": 1, "轻梦版": 1, "投影版": 1, "演绎版": 1, "址箱版": 1,
               "事件链版": 1,
               "日志行数": self.已写行数,
               "机": {"拍": 宿.机.拍, "睡": 宿.机.睡, "轮": 宿.机.轮},
               "S": float(宿.S), "混册": sorted(宿.混册), "入流数": self.入流总数,
               "缓": 缓, "W": {k: float(v.权) for k, v in W.items()},
               "太阳账": copy.deepcopy(宿.太阳账),
               "待梦太阳": list(宿.待梦太阳),
               "梦境账": copy.deepcopy(宿.梦境账),
               "已梦太阳": sorted(宿.已梦太阳),
               "址箱": copy.deepcopy(宿.址箱), "已址梦": sorted(宿.已址梦)}
        tmp = self.快照 + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
            f.flush()
        os.replace(tmp, self.快照)
        self._末快照 = self.已写行数

    def _一拍(self, d):
        """推进一拍：工作事件走原入流律；睡拍走同一宿主的空拍主链。"""
        if str(d.get("类") or "") == "睡拍":
            # 入睡前是实际睡窗触发状态；自然触发时它与上拍末态相同，
            # 显式疲劳试验也由此进入可重放日志，不靠重开后的临时手工状态。
            self.宿主.机.睡 = 1 if int(d.get("入睡前", 1) or 0) else 0
            前 = len(self.宿主.梦境账)
            self.一式.外部拍([])
            新梦 = self.宿主.梦境账[前:]
            return {"拍": int(self.宿主.机.拍), "覆盖": [],
                    "梦": [str(x.get("candidate_id")) for x in 新梦]}
        文 = str(d.get("文") or "")
        if not 文.strip():
            return None
        前 = len(self.宿主.缓)
        self.一式.外部拍([{
            "文": 文,
            "题": str(d.get("题") or 自动题(文)),
            "极": 1 if int(d.get("极", 1) or 1) >= 0 else -1,
            "源": str(d.get("源") or "真人"),
            "权": float(d.get("权", 1.0)),
            "维": d.get("维") or {},
            "事件类": str(d.get("事件类") or ("正极" if int(d.get("极", 1) or 1) >= 0 else "负极")),
        }])
        for a in self.宿主.缓[前:]:
            _贴事件关系(a, d)
        覆 = self._定覆盖(d)          # 判据 CZ：达权1且占优则覆盖同题旧判断
        return {"拍": int(self.宿主.机.拍), "覆盖": 覆}

    def _应用权变(self, d):
        """把一条已记录的 ΔW_mem 应用到原事件；实时与重放共用同一入口。"""
        event_id = str(d.get("event_id") or "")
        增量 = float(d.get("增量", 0.0) or 0.0)
        if not math.isfinite(增量):
            raise ValueError("ΔW_mem 必须是有限数")
        目标 = None
        for a in self.宿主.缓:
            if self.宿主.事件ID(a) == event_id:
                目标 = a
                break
        if 目标 is None:
            raise ValueError("权变目标事件不存在：%s" % event_id)
        前权 = float(getattr(目标, "权", 0.0) or 0.0)
        目标.权 = 前权 + 增量
        self._账版 += 1
        self._读缓存.clear()
        return {"event_id": event_id, "文": str(getattr(目标, "文", "") or ""),
                "前权": 前权, "增量": 增量, "后权": float(目标.权)}

    def 权变(self, 文, 增量, 链=None, 来源事件="", 关系="关联反馈", 证据=None, 记=True):
        """外部关系到达既有事件时，追加一条可重放的 ΔW_mem，不改 W_core。

        增量由本轮外部事件的实际权与极性计算后传入，不设固定学习率或固定奖励。
        原事件、外部事件与权变历史全部保留；这里只改当前活断言的浮点权。
        """
        文 = str(文 or "").strip()
        增量 = float(增量)
        if not 文:
            raise ValueError("权变需要目标事件")
        if not math.isfinite(增量):
            raise ValueError("ΔW_mem 必须是有限数")
        with self._锁:
            现行 = [a for a in self.取断言(文)
                    if str(getattr(a, "态", "活") or "活") == "活"]
            if not 现行:
                raise ValueError("权变目标没有活断言：%s" % 文)
            目标 = 现行[-1]
            前权 = float(getattr(目标, "权", 0.0) or 0.0)
            行 = {"类": "权变", "文": 文, "event_id": self.宿主.事件ID(目标),
                  "前权": 前权, "增量": 增量, "后权": 前权 + 增量,
                  "来源事件": str(来源事件 or ""), "关系": str(关系 or "关联反馈"),
                  "链": str(链 or getattr(目标, "链", "") or ""),
                  "证据": [str(x) for x in (证据 or []) if str(x).strip()],
                  "拍": int(self.宿主.机.拍), "时": int(time.time()),
                  "账层": "W_mem", "核心正训": False}
            if 记:
                with open(self.日志, "a", encoding="utf-8") as f:
                    f.write(json.dumps(行, ensure_ascii=False) + "\n")
                    f.flush()
                self.已写行数 += 1
            self._应用权变(行)
            if 记 and self._该快照():
                self._写快照()
            return dict(行)

    def _外部关系权变(self, 行, 记=True):
        """外部结果沿真实父链回流全部祖先；不设固定层数，也不停在检索词壳上。"""
        关系 = str(行.get("关系") or "")
        父文 = str(行.get("父文") or "").strip()
        if not 父文 or 关系 not in ("外部反馈", "检索结果", "外部材料", "外部工具结果"):
            return []
        增量 = float(行.get("权", 0.0) or 0.0) * int(行.get("极", 1) or 1)
        链 = str(行.get("链") or "")
        出 = []
        见过 = set()
        当前 = 父文
        while 当前 and 当前 not in 见过:
            见过.add(当前)
            候选 = [a for a in self.取断言(当前)
                    if str(getattr(a, "态", "活") or "活") == "活"
                    and (not 链 or str(getattr(a, "链", "") or "") == 链)]
            if not 候选:
                break                    # 父闸已在写入前拒绝缺父；这里仍不伪造下一层
            目标 = 候选[-1]
            出.append(self.权变(当前, 增量, 链=链, 来源事件=行.get("文") or "",
                                关系=关系, 证据=行.get("证据") or [], 记=记))
            当前 = str(getattr(目标, "父文", "") or "").strip()
        return 出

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
        比较 = []
        for a in list(self.宿主.缓):
            if str(getattr(a, "文", "")) == 文:
                continue                      # 不跟自己比
            if str(getattr(a, "题", "")) != 题:
                continue                      # 只覆盖同题
            if str(getattr(a, "态", "活")) != "活":
                continue                      # 已被睡窗/覆盖处理过的不重复记
            if _是锁(getattr(a, "源", ""), getattr(a, "题", "")):
                continue                      # 锁定的判断不可覆盖
            明细 = _占优明细(维, 权, _规维(getattr(a, "维", None)),
                             float(getattr(a, "权", 0) or 0))
            比较.append({"文": getattr(a, "文", ""), "源": getattr(a, "源", ""),
                         "拍": int(getattr(a, "生", 0) or 0), **明细})
            if 明细["序"] == "占优":
                a.态 = "覆盖"
                覆.append({"文": getattr(a, "文", ""), "源": getattr(a, "源", ""),
                           "拍": int(getattr(a, "生", 0) or 0)})
        d["占优比较"] = 比较               # 谁比谁重不再只现算；随原事件进入唯一日志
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
                       "维": d.get("维") or {},
                       "事件类": str(d.get("事件类") or ("正极" if int(d.get("极", 1) or 1) >= 0 else "负极"))})
        前 = len(self.宿主.缓)
        self.一式.外部拍(批)
        for i, a in enumerate(self.宿主.缓[前:]):
            if i < len(批):
                _贴事件关系(a, 行们[i])
        return {"拍": int(self.宿主.机.拍)}

    def _记索引(self, 行, 计总数=True):
        文 = str(行.get("文") or "")
        if not 文.strip():
            return
        旧 = self.索引.get(文)
        对 = set(self.宿主.对(文))
        分 = set(self.宿主.分子(文))
        # 边靠踩：本句每次入流算“踩”过它的所有对；顺带建反向索引（含该分子的所有键）
        类名 = str(行.get("事件类") or ("正极" if int(行.get("极", 1) or 1) >= 0 else "负极"))
        签材 = 文 + "|" + str(行.get("题") or "") + "|" + str(int(行.get("极", 1) or 1)) + "|" + str(行.get("源") or "") + "|" + 类名
        if 行.get("差分得到") is not None:
            签材 += "|差分得到=" + str(float(行.get("差分得到")))
        if isinstance(行.get("E8借路"), dict):
            签材 += "|E8=" + sha16(json.dumps(行.get("E8借路"), ensure_ascii=False,
                                             sort_keys=True, default=str))
        签 = sha16(签材)
        self.已见事件.add(签)
        self.已见维[签] = _规维(行.get("维"))
        踩 = int(行.get("拍") or 0) or int(self.宿主.机.拍) or 1   # 拍未知按当前拍，免被当成“很久没踩”
        原得到 = 行.get("差分得到")
        try:
            得到 = float(原得到) if 原得到 is not None else None
            if 得到 is not None and not math.isfinite(得到):
                得到 = None
        except (TypeError, ValueError):
            得到 = None
        原事件 = {k: copy.deepcopy(行.get(k)) for k in
                  ("文", "题", "极", "源", "权", "维", "事件类", "拍", "时",
                   "链", "父文", "关系", "证据", "原件", "差分得到", "差分得到来源", "E8借路")
                  if 行.get(k) is not None}
        事件签 = hashlib.sha256(json.dumps(
            原事件, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        if not any(str(x.get("事件签") or "") == 事件签 for x in self.事件史):
            self.事件史.append({"事件签": 事件签, "拍": 踩, "得到": 得到,
                                "得到来源": str(行.get("差分得到来源") or
                                               ("事件显式差分得到" if 得到 is not None else "未显式给")),
                                "E8借路": copy.deepcopy(行.get("E8借路")) if isinstance(行.get("E8借路"), dict) else None,
                                "原事件": copy.deepcopy(原事件)})
        for k in 对:
            self.踩拍[k] = 踩
            史 = self.边踩史.setdefault(k, [])
            # 同一条日志被重复索引时幂等；同拍的不同原事件仍并列保留，读数时再相加。
            if not any(x.get("事件签") == 事件签 for x in 史):
                史.append({"事件签": 事件签, "拍": 踩, "得到": 得到,
                           "得到来源": str(行.get("差分得到来源") or
                                          ("事件显式差分得到" if 得到 is not None else "未显式给")),
                           "原事件": 原事件})
            for m in str(k).split("|"):
                self.含.setdefault(m, set()).add(k)
            self.对2文.setdefault(k, set()).add(文)      # 判据 DU2：对键→文（点亮取种子用）
        for s in 抽槽(文):
            self.槽含.setdefault(s, set()).add(文)      # 判据 DT5：槽→文（同槽才算一条边）
        链 = str(行.get("链") or "").strip()
        if 链:
            self.链含.setdefault(链, set()).add(文)      # 完整事件链：链→文，不扫全库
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
        总 = sum(耗量批量(list(文们)))
        return 总 if 总 > 0 else 1.0

    def 现权(self, 文):
        """现权按当次计量口径现算；资产 UNKNOWN 时是显式降级代理，不冒称 token 权。"""
        return 耗量(文) / self.可调token(加文=文)

    def _并列(self, 活):
        """判据 DT：同一拍入流的那几条子式＝一个并列式＝一个维度。维数不封顶、不预定义。

        读数＝这一列自己的得数：列内子式的维表逐键相加后取绝对值和（沿用 DR 口径）。
        加和只发生在**同一列内部**；跨列并列，不合成总分。
        「几维的 1」＝有几列各自读数达 1（1 沿用源式里的 1，与 DNA 上链同单位）。
        注意不能拿"权和"当读数：DP 同批归一会让每列恒为 1，逐维就分不出来了。
        """
        并列 = {}
        for a in 活:
            拍k = int(getattr(a, "生", 0) or 0)
            格 = 并列.setdefault(拍k, {"拍": 拍k, "子式": 0, "合维": {}, "子事件": []})
            格["子式"] += 1
            # 子事件是这一并列式继续展开的入口；只读现账，不另建固定维表。
            格["子事件"].append({"event_id": self.宿主.事件ID(a),
                                "文": str(getattr(a, "文", "") or ""),
                                "题": str(getattr(a, "题", "") or ""),
                                "当前浮点权": float(getattr(a, "权", 0.0) or 0.0),
                                "维": copy.deepcopy(getattr(a, "维", None) or {})})
            for k, v in (getattr(a, "维", None) or {}).items():
                try:
                    格["合维"][str(k)] = 格["合维"].get(str(k), 0.0) + float(v or 0)
                except (TypeError, ValueError):
                    continue
        并列式 = []
        for v in sorted(并列.values(), key=lambda x: x["拍"]):
            读数 = sum(abs(x) for x in v["合维"].values())
            并列式.append({"拍": v["拍"], "子式": v["子式"], "读数": round(读数, 6),
                           "维数": len(v["合维"]), "达1": bool(读数 >= 1.0),
                           "子事件": copy.deepcopy(v["子事件"])})
        return 并列式, sum(1 for v in 并列式 if v["达1"])

    def 并列式读数(self, 题):
        """按题读本事件，并沿真实父文边读它的跨题后继。

        自动题只负责同文归题，不再是切断完整事件的边界。读取只走已有链倒排：
        根可读回全部后代；从某个子事件读只带自己的后继，不混入父或同父兄弟。
        每个“题＋拍”仍各自成列，跨列不合成总分。
        """
        with self._锁:
            直接 = [a for a in self.宿主.缓
                    if str(getattr(a, "题", "")) == str(题)
                    and str(getattr(a, "态", "活") or "活") == "活"]
            活 = []
            见过 = set()
            待 = list(直接)
            while 待:
                父 = 待.pop(0)
                eid = self.宿主.事件ID(父)
                if eid in 见过:
                    continue
                见过.add(eid)
                活.append(父)
                链 = str(getattr(父, "链", "") or "").strip()
                if not 链:
                    continue
                父文 = str(getattr(父, "文", "") or "")
                for 文 in sorted(self.链含.get(链, set())):
                    for 子 in self.取断言(文):
                        if (self.宿主.事件ID(子) not in 见过
                                and str(getattr(子, "链", "") or "") == 链
                                and str(getattr(子, "父文", "") or "") == 父文
                                and str(getattr(子, "态", "活") or "活") == "活"):
                            待.append(子)
            题组 = {}
            for a in 活:
                题组.setdefault(str(getattr(a, "题", "") or ""), []).append(a)
            并列式 = []
            for 题k, 行们 in 题组.items():
                列, _ = self._并列(行们)
                for 式 in 列:
                    式["题"] = 题k
                    式["维名"] = "并列式:%s:%s" % (题k, str(式.get("拍")))
                    并列式.append(式)
            并列式.sort(key=lambda x: (int(x.get("拍", 0) or 0), str(x.get("题") or "")))
            return {"题": str(题), "并列式": 并列式,
                    "并列数": len(并列式), "共判1": sum(1 for x in 并列式 if x.get("达1")),
                    "跨题读回": len({str(getattr(a, "题", "") or "") for a in 活}) > 1,
                    "读回事件数": len(活)}

    def 事件链读数(self, 链):
        """一条完整事件可跨题、跨拍；每个“题＋拍”仍是一组并列式、一个维度。

        只走 链→文→原活断言 的倒排，不扫描全库。跨列不合成总分。
        """
        链 = str(链 or "").strip()
        with self._锁:
            活, 见过 = [], set()
            for 文 in sorted(self.链含.get(链, set())):
                for a in self.取断言(文):
                    eid = self.宿主.事件ID(a)
                    if (str(getattr(a, "链", "") or "") == 链
                            and str(getattr(a, "态", "活") or "活") == "活"
                            and eid not in 见过):
                        见过.add(eid)
                        活.append(a)
            题组 = {}
            for a in 活:
                题组.setdefault(str(getattr(a, "题", "") or ""), []).append(a)
            并列式 = []
            for 题, 行们 in 题组.items():
                列, _ = self._并列(行们)
                for 式 in 列:
                    式["题"] = 题
                    式["维名"] = "并列式:%s:%s" % (题, str(式.get("拍")))
                    并列式.append(式)
            并列式.sort(key=lambda x: (int(x.get("拍", 0) or 0), str(x.get("题") or "")))
            节点 = []
            for a in 活:
                行 = {"event_id": self.宿主.事件ID(a), "文": str(getattr(a, "文", "") or ""),
                      "题": str(getattr(a, "题", "") or ""), "源": str(getattr(a, "源", "") or ""),
                      "拍": int(getattr(a, "生", 0) or 0),
                      "当前浮点权": float(getattr(a, "权", 0.0) or 0.0),
                      "维": copy.deepcopy(getattr(a, "维", None) or {})}
                行.update(_事件关系字段({k: getattr(a, k, None) for k in 事件关系字段}))
                节点.append(行)
            节点.sort(key=lambda x: (x["拍"], x["题"], x["event_id"]))
            return {"链": 链, "根": [x["event_id"] for x in 节点 if x.get("根")],
                    "节点": 节点, "并列式": 并列式, "并列数": len(并列式),
                    "共判1": sum(1 for x in 并列式 if x.get("达1"))}

    def 已问(self, 文, 题=None, 源="真人", 极=1, 事件类=None):
        """判据 DV：这句是否已经在账里（同一签名出现过）。第二遍起为真，可重放还原。"""
        类名 = str(事件类 or ("正极" if int(极) >= 0 else "负极"))
        签 = sha16(str(文) + "|" + str(题 or 自动题(文)) + "|" + str(int(极)) + "|" + str(源) + "|" + 类名)
        return 签 in self.已见事件

    def 复问(self, 文, 题=None, 源="真人", 极=1, 事件类=None):
        """判据 DV：同一句被问过几遍（只读调用数，不改账、不推拍）。

        调用数只在「重复入流」时累加，所以返回值 = 这句此前被重复的次数；
        0 表示第一次问，1 表示第二遍。上下文不靠另建缓存，靠账里已有的签名。
        """
        类名 = str(事件类 or ("正极" if int(极) >= 0 else "负极"))
        签 = sha16(str(文) + "|" + str(题 or 自动题(文)) + "|" + str(int(极)) + "|" + str(源) + "|" + 类名)
        return int(self.调用数.get(签, 0))

    # ---------- 唯一写入口 ----------
    耗token = staticmethod(耗token)       # 只归真 token；UNKNOWN 会抛出，不回落字符数
    耗量 = staticmethod(耗量)             # 旧权兼容入口，口径随日志落账
    耗量批量 = staticmethod(耗量批量)
    计量状态 = staticmethod(token计量状态)
    计量账 = staticmethod(_计量账)
    自动题 = staticmethod(自动题)
    sha16 = staticmethod(sha16)

    def 入流(self, 文, 源="真人", 权=None, 维=None, 题=None, 极=1, 记=True, 事件类=None,
             链=None, 父文="", 根=False, 关系="", 检索词="", 证据=None, 原件=None,
             计量账=None, 差分得到=None, 差分得到来源=None, E8借路=None):
        """一条事件进账。权显式给的原样进（不截断）；不给＝按当次可调取总量现算。

        判据 DP：权是「调取 token 的百分比权限」= 本条 token ÷ 同时可调取的 token 总数。
        同批（入流批量/并列式/对话轮）由调用方算好每条占比后传权；
        单条没给权也不再写死 1：按账里此刻可调取的全部事件 token 现算（判据 DQ）。
        """
        文 = str(文 or "")
        if not 文.strip():
            raise ValueError("入流文本不能为空")
        父文 = str(父文 or "").strip()
        if 父文 and not self.取断言(父文):
            raise ValueError("父节点不存在：%s；拒绝挂载，未写入事件" % 父文)
        自算权 = 权 is None
        权 = self.现权(文) if 自算权 else float(权)
        题k = str(题 or 自动题(文))
        类名 = str(事件类 or ("正极" if int(极) >= 0 else "负极"))
        签材 = 文 + "|" + 题k + "|" + str(int(极)) + "|" + str(源) + "|" + 类名
        if 差分得到 is not None:
            签材 += "|差分得到=" + str(float(差分得到))
        if isinstance(E8借路, dict):
            签材 += "|E8=" + sha16(json.dumps(E8借路, ensure_ascii=False,
                                             sort_keys=True, default=str))
        签 = sha16(签材)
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
                            "权": float(权), "维": 维, "事件类": 类名, "时": int(time.time()),
                            "拍": int(self.宿主.机.拍), "调用": True,
                            "调用次数": self.调用数[签]}
            self.已见事件.add(签)
            self.已见维[签] = dict(新维)   # 记“上一次展开”，下次拿它比增量（不累加，免自我加码）
        行 = {"文": 文, "题": 题k, "极": int(极),
              "源": str(源), "权": float(权), "维": 维, "事件类": 类名, "时": int(time.time())}
        if 差分得到 is not None:
            差分得到 = float(差分得到)
            if not math.isfinite(差分得到):
                raise ValueError("差分得到必须为有限数")
            # 新刺激是原事件的显式输入；不拿系统旧当前浮点权或 DP 权代写。
            行["差分得到"] = 差分得到
        行.update(计量账 or _计量账(显式=not 自算权))
        行.update(_事件关系字段({"父文": 父文, "根": 根, "关系": 关系,
                                  "检索词": 检索词, "证据": 证据, "原件": 原件,
                                  "差分得到来源": 差分得到来源, "E8借路": E8借路}, 链=链))
        if 父文:
            行["父节点核验"] = {"状态": "PASS", "父文": 父文, "依据": "账内已有同文事件"}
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
            父权变 = self._外部关系权变(行, 记=记)
            if 父权变:
                行["父事件权变"] = 父权变
            if 记 and self._该快照():
                self._写快照()      # 快照的 日志行数/入流数 与已写入的行严格对齐
            return dict(行)

    def 睡拍(self, 记=True):
        """推进并记录一次真实宿主空拍；只有当前处于睡窗才允许调用。

        睡拍也进唯一日志，因此起机全量重放能重建同一场梦，而不是只恢复工作事件。
        睡拍不是新输入事件，不增加「入流数」；它仍占一行日志并参与快照行数对齐。
        """
        with self._锁:
            if not int(self.宿主.机.睡):
                raise ValueError("当前不在睡窗；不能伪造睡拍")
            行 = {"类": "睡拍", "入睡前": int(self.宿主.机.睡), "时": int(time.time())}
            r = self._一拍(行)
            行["拍"] = int(r["拍"])
            行["梦"] = list(r.get("梦") or [])
            if 记:
                with open(self.日志, "a", encoding="utf-8") as f:
                    f.write(json.dumps(行, ensure_ascii=False) + "\n")
                    f.flush()
                self.已写行数 += 1
                if self._该快照():
                    self._写快照()
            return dict(行)

    def 入流并列式(self, 文, 式子表, 源="助手", 权=None, 链=None):
        """一轮凝练成一条并列式：多个子式同拍入流，互不吞并。

        `式子表` = [{"文":…, "题":…, "极":±1, "权":…, "维":{…}}, …]
        并列式不合成总分：每个子式各自进账，同拍表示"它们是同一轮里的并列项"。
        判据 DP：同拍就是"同时可调取"的那一批——子式没给权时，权 = 该子 token / 本批 token 总和
        （百分比权限，同批加起来=1）；显式给的权原样进。
        """
        式子 = list(式子表 or [])
        if not 式子:
            raise ValueError("并列式至少要有一个子式")
        # 父节点整批预检：允许父事件在本批先定义；任一父节点不存在就整批拒绝，绝不半写入。
        批文 = {str(子.get("文") or 文) for 子 in 式子 if str(子.get("文") or 文).strip()}
        缺父 = sorted({str(子.get("父文") or "").strip() for 子 in 式子
                       if str(子.get("父文") or "").strip()
                       and str(子.get("父文") or "").strip() not in 批文
                       and not self.取断言(str(子.get("父文") or "").strip())})
        if 缺父:
            raise ValueError("父节点不存在：%s；整批拒绝，未写入事件" % "、".join(缺父))
        值们 = 耗量批量([str(子.get("文") or 文) for 子 in 式子])
        批总 = sum(值们) or 1.0
        行们 = []
        for i, 子 in enumerate(式子):
            文k = str(子.get("文") or 文)
            原权 = 子.get("权", 权)
            权k = (值们[i] / 批总) if 原权 is None else float(原权)
            行 = {"文": 文k, "题": str(子.get("题") or 自动题(文k)),
                  "极": int(子.get("极", 1) or 1), "源": str(子.get("源") or 源),
                  "权": 权k, "维": 子.get("维"),
                  "事件类": str(子.get("事件类") or ("正极" if int(子.get("极", 1) or 1) >= 0 else "负极")),
                  "时": int(time.time())}
            if 子.get("差分得到") is not None:
                差分得到 = float(子.get("差分得到"))
                if not math.isfinite(差分得到):
                    raise ValueError("差分得到必须为有限数")
                行["差分得到"] = 差分得到
            行.update(子.get("计量账") or _计量账(显式=原权 is not None))
            行.update(_事件关系字段(子, 链=链))
            if str(子.get("父文") or "").strip():
                行["父节点核验"] = {"状态": "PASS", "父文": str(子.get("父文") or "").strip(),
                                    "依据": "账内已有或本批定义同文事件"}
            行们.append(行)
        with self._锁:
            新行们 = []
            for 行 in 行们:
                签材 = (行["文"] + "|" + 行["题"] + "|" + str(int(行["极"])) + "|" +
                        str(行["源"]) + "|" + str(行["事件类"]))
                if 行.get("差分得到") is not None:
                    签材 += "|差分得到=" + str(float(行["差分得到"]))
                if isinstance(行.get("E8借路"), dict):
                    签材 += "|E8=" + sha16(json.dumps(行.get("E8借路"), ensure_ascii=False,
                                                     sort_keys=True, default=str))
                签 = sha16(签材)
                if 签 in self.已见事件:      # 同一事件重复 = 调用：只记次数，不推拍、不加权
                    self.调用数[签] = self.调用数.get(签, 0) + 1
                    行["调用"] = True
                    行["拍"] = int(self.宿主.机.拍)
                    continue
                self.已见事件.add(签)
                行["调用"] = False
                行["并列入流"] = True
                新行们.append(行)
            if 新行们:
                r = self._一拍多(新行们)
                for 行 in 新行们:
                    行["拍"] = r["拍"]
                    self._记索引(行)
                    self.已写行数 += 1
                    with open(self.日志, "a", encoding="utf-8") as f:
                        f.write(json.dumps(行, ensure_ascii=False) + "\n")
                权变们 = []
                for 行 in 新行们:
                    变 = self._外部关系权变(行)
                    if 变:
                        行["父事件权变"] = 变
                        权变们.extend(变)
                if self._该快照():
                    self._写快照()
            else:
                r = {"拍": int(self.宿主.机.拍)}
                权变们 = []
        return {"拍": r["拍"], "条数": len(新行们), "式子": [x["文"] for x in 新行们],
                "行": 行们, "父事件权变": 权变们}

    def 入流事件链(self, 根文, 层们, 源="真人", 链=None, 原件=None):
        """把一条完整事件按层写入 W_mem；每层是一组同拍并列子事件。

        层们 = [ [子事件…], {"父文":…, "子事件":[…]}, … ]。
        第一层与根同拍；后续每层各自推进一拍。子事件可带 源/题/维/父文/关系/检索词/证据。
        """
        根文 = str(根文 or "").strip()
        if not 根文:
            raise ValueError("完整事件链需要根事件")
        层们 = list(层们 or [])
        链 = str(链 or ("CHAIN-" + sha16(根文 + "|" + str(time.time_ns()))))
        原件 = str(原件 or 根文)
        链题 = "事件链:" + 链
        写入 = []
        for i, 层 in enumerate(层们):
            if isinstance(层, dict):
                父 = str(层.get("父文") or 根文)
                子们 = list(层.get("子事件") or [])
            else:
                父 = 根文
                子们 = list(层 or [])
            批 = []
            if i == 0:
                批.append({"文": 根文, "题": 链题, "源": 源, "根": True, "关系": "根", "原件": 原件})
            for 子 in 子们:
                d = dict(子 or {})
                if not str(d.get("文") or "").strip():
                    continue
                d.setdefault("源", 源)
                d.setdefault("题", 链题)
                d.setdefault("父文", 父)
                d.setdefault("原件", 原件)
                批.append(d)
            if 批:
                写入.append(self.入流并列式(根文, 批, 源=源, 链=链))
        if not 写入:
            写入.append(self.入流并列式(根文, [
                {"文": 根文, "题": 链题, "源": 源, "根": True, "关系": "根", "原件": 原件}], 源=源, 链=链))
        return {"链": 链, "题": 链题, "写入": 写入, "读数": self.事件链读数(链)}

    def 入流外部(self, 文, 反馈, 权=None, 题=None, 链=None, 父文="", 检索词="", 证据=None, 原件=None):
        """外部模型的反馈并进同一份账（只留通路，不绑定具体模型）。

        `反馈` 可为 {维名: 值} 或稠密向量 [v0, v1, ...]。
        只借反馈、不借推理：外部权重不进账，进账的只有这一条反馈；
        源=外部，抛掉之后仍能追到"这条维最初是谁带来的"。
        """
        return self.入流(文, 源="外部", 权=权, 维=_规维(反馈), 题=题,
                          链=链, 父文=父文, 关系="外部反馈", 检索词=检索词,
                          证据=证据, 原件=原件)

    def 入流批量(self, 文表, 源="榜样", 权=None, 维=None, 事件类=None):
        """一次进多条（训练一片一拍一条），返回真正入账的条数。

        判据 DP：同一批＝同时可调取的那一批；没给权时每条权 = 该条 token / 本批 token 总和。
        """
        表 = list(文表 or [])
        值们 = 耗量批量(表)
        批总 = sum(值们) or 1.0
        批计量 = _计量账(显式=权 is not None)
        n = 0
        for i, w in enumerate(表):
            try:
                权k = 权 if 权 is not None else (值们[i] / 批总)
                self.入流(w, 源=源, 权=权k, 维=维, 事件类=事件类, 计量账=批计量)
                n += 1
            except ValueError:
                continue
        return n

    # ---------- 唯一读入口 ----------
    def _边差分读数(self, 对键, 今, 尺):
        """从唯一事件日志重建一条分子对的差分读数；只读，不写回 W 或原事件。

        同拍踩到同一边的不同原事件，其显式`差分得到`相加为本回新刺激；
        第一回期待默认 0，新口径的下一回期待就是本回暂时得数。只有最近踩边之后
        没再踩的拍数才乘旧式留存率 (1-率)；缺得到、缺口径或缺参数一律 UNKNOWN。
        """
        对键 = str(对键 or "")
        今 = int(今)
        基 = {"对键": 对键, "状态": "UNKNOWN", "期待口径": None, "明细": [],
              "最终厚度": None, "未踩拍数": None, "原因": ""}
        if not isinstance(尺, dict):
            基["原因"] = "未给边差分尺"
            return 基
        口径 = str(尺.get("期待口径") or "上一回暂时得数")
        基["期待口径"] = 口径
        if 口径 not in ("EMA实验", "上一回暂时得数"):
            基["原因"] = "未知期待口径：" + 口径
            return 基
        if str(尺.get("扣形") or "") != "线性实验":
            基["原因"] = "扣形不是已显式选择的线性实验"
            return 基
        try:
            初始期待 = float(尺.get("初始期待", 0.0) or 0.0)
            α = (float(尺.get("α")) if 尺.get("α") is not None else None)
        except (TypeError, ValueError):
            基["原因"] = "初始期待或α不是数值"
            return 基
        if not math.isfinite(初始期待) or (α is not None and not math.isfinite(α)):
            基["原因"] = "初始期待与α必须为有限数"
            return 基
        if 口径 == "EMA实验" and α is None:
            基["原因"] = "EMA实验缺α"
            return 基
        史 = list(self.边踩史.get(对键) or [])
        if not 史:
            基["原因"] = "唯一事件日志中没有这条边的踩边史；拒绝用旧W补写"
            return 基
        前拍 = None
        同拍 = {}
        for 记 in 史:
            拍 = int(记.get("拍", 0) or 0)
            if 前拍 is not None and 拍 < 前拍:
                raise ValueError("时钟倒退：%s 的踩边史 %s→%s" % (对键, 前拍, 拍))
            if 拍 > 今:
                raise ValueError("时钟倒退：读取拍 %s 早于踩边拍 %s" % (今, 拍))
            前拍 = 拍
            if 记.get("得到") is None:
                基["原因"] = "踩边原事件没有显式差分得到；拒绝用旧当前浮点权代写"
                基["缺得到事件"] = [str((记.get("原事件") or {}).get("文") or "")]
                return 基
            同拍.setdefault(拍, []).append(记)
        新期待 = 初始期待
        明细 = []
        for 次, 拍 in enumerate(sorted(同拍), 1):
            组 = 同拍[拍]
            得到 = sum(float(x["得到"]) for x in 组)
            期待 = 初始期待 if 次 == 1 else 新期待
            差 = 得到 - 期待
            扣 = 0.0 if 次 == 1 else -float(次 - 1)
            暂时 = 差 + 扣
            新期待 = (期待 + α * 差) if 口径 == "EMA实验" else 暂时
            明细.append({"拍": 拍, "次数": 次, "得到": 得到,
                         "得到来源": "同拍显式差分得到相加", "期待": 期待,
                         "差": 差, "扣": 扣, "暂时得数": 暂时, "新期待": 新期待,
                         "α": α, "事件签": [str(x.get("事件签") or "") for x in 组],
                         "原事件": [copy.deepcopy(x.get("原事件") or {}) for x in 组]})
        末拍 = int(明细[-1]["拍"])
        未踩 = max(0, 今 - 末拍)
        率 = self._衰率()
        留存 = 1.0 - 率
        if not math.isfinite(留存) or not (0.0 <= 留存 <= 1.0):
            基.update({"明细": 明细, "原因": "边留存率不在[0,1]，UNKNOWN"})
            return 基
        厚度 = float(明细[-1]["暂时得数"]) * (留存 ** 未踩)
        return {"对键": 对键, "状态": "READY", "期待口径": 口径,
                "初始期待": 初始期待, "初始期待来源": str(
                    尺.get("初始期待来源") or
                    ("TA_2026-12-30_新事第一回为0" if 口径 == "上一回暂时得数"
                     else "调用方独立显式给")),
                "α": α, "扣形": "线性实验", "明细": 明细,
                "最近踩拍": 末拍, "读取拍": 今, "未踩拍数": 未踩,
                "边衰速率": 率, "未踩留存率": 留存,
                "最近暂时得数": float(明细[-1]["暂时得数"]),
                "最终厚度": 厚度, "正存活": bool(厚度 > 0), "原因": ""}

    def 事件差分读数(self, 文, 尺=_差分参数省略, 源=None):
        """从唯一日志重放一件前例的事件级暂时得数；只读，不写原事件。

        同文同源同拍的多条并列事件，其显式／E8 自动得到先相加，再减期待、扣重复。
        任一参与事件缺得到，整条前例 UNKNOWN；绝不改拿当前浮点权、DP 权或 token 权。
        """
        尺 = _解析差分尺(尺)
        文 = str(文 or "")
        基 = {"文": 文, "源": (str(源) if 源 is not None else None), "状态": "UNKNOWN",
              "最近暂时得数": None, "明细": [], "原因": ""}
        if not isinstance(尺, dict):
            基["原因"] = "前例事件差分尺被显式关闭，不能提供新链借入系数"
            return 基
        口径 = str(尺.get("期待口径") or "上一回暂时得数")
        if 口径 not in ("上一回暂时得数", "EMA实验"):
            基["原因"] = "未知期待口径：" + 口径
            return 基
        if str(尺.get("扣形") or "") != "线性实验":
            基["原因"] = "扣形不是已显式选择的线性实验"
            return 基
        try:
            初始 = float(尺.get("初始期待", 0.0) or 0.0)
            α = float(尺["α"]) if 尺.get("α") is not None else None
        except (TypeError, ValueError):
            基["原因"] = "初始期待或α不是数值"
            return 基
        if not math.isfinite(初始) or (α is not None and not math.isfinite(α)):
            基["原因"] = "初始期待与α必须为有限数"
            return 基
        if 口径 == "EMA实验" and α is None:
            基["原因"] = "EMA实验缺α"
            return 基
        with self._锁:
            史 = [copy.deepcopy(x) for x in self.事件史
                  if str((x.get("原事件") or {}).get("文") or "") == 文
                  and (源 is None or str((x.get("原事件") or {}).get("源") or "") == str(源))]
        if not 史:
            基["原因"] = "唯一事件日志没有该文该源的前例事件"
            return 基
        同拍 = {}
        前拍 = None
        for 记 in 史:
            拍 = int(记.get("拍", 0) or 0)
            if 前拍 is not None and 拍 < 前拍:
                raise ValueError("时钟倒退：前例事件史 %s→%s" % (前拍, 拍))
            前拍 = 拍
            if 记.get("得到") is None:
                基["原因"] = "前例原事件没有显式或E8自动差分得到；拒绝用旧权补写"
                基["缺得到事件"] = [文]
                return 基
            值 = float(记.get("得到"))
            if not math.isfinite(值):
                基["原因"] = "前例差分得到不是有限数"
                return 基
            同拍.setdefault(拍, []).append(记)
        新期待 = 初始
        明细 = []
        for 次, 拍 in enumerate(sorted(同拍), 1):
            组 = 同拍[拍]
            得到 = sum(float(x["得到"]) for x in 组)
            期待 = 初始 if 次 == 1 else 新期待
            差 = 得到 - 期待
            扣 = 0.0 if 次 == 1 else -float(次 - 1)
            暂时 = 差 + 扣
            新期待 = 期待 + α * 差 if 口径 == "EMA实验" else 暂时
            明细.append({"拍": 拍, "次数": 次, "得到": 得到,
                         "得到来源": [str(x.get("得到来源") or "") for x in 组],
                         "期待": 期待, "差": 差, "扣": 扣, "暂时得数": 暂时,
                         "新期待": 新期待, "α": α,
                         "事件签": [str(x.get("事件签") or "") for x in 组]})
        基.update({"状态": "READY", "期待口径": 口径, "初始期待": 初始,
                   "扣形": "线性实验", "α": α, "明细": 明细,
                   "最近暂时得数": float(明细[-1]["暂时得数"]),
                   "最近拍": int(明细[-1]["拍"]), "原因": ""})
        return 基

    def E8借路(self, 文, 尺=_差分参数省略):
        """新事与全部结构相关前例比较，借各前例最近暂时得数并相加。

        候选集合只由共享分子对／共享分子决定，不设 topN 或相似阈值；旧最强对权
        既不决定借入数，也不参与借路和。系统自产答、梦、凝练和差分尺状态不作前例。
        """
        尺 = _解析差分尺(尺)
        文 = str(文 or "")
        痕 = {"状态": "UNKNOWN", "新事": 文, "得到": None,
              "比较": "共享分子对＋共享分子；全部结构相关前例，无固定topN/阈值",
              "前例": [], "排除": [], "借来系数": [], "相加总和": None,
              "来源事件不变": None, "旧权参与系数": False, "原因": ""}
        if not isinstance(尺, dict) or not bool(尺.get("E8借路", True)):
            痕["原因"] = "E8借路未启用或差分尺已显式关闭"
            return 痕
        允许源 = tuple(str(x) for x in (尺.get("E8前例源") or
                                      ("真人", "真", "榜样", "课本", "实验")))
        候选, 搜索 = self.联想留痕(文, top=None)
        痕["搜索"] = 搜索
        痕["允许前例源"] = list(允许源)
        结构 = []
        for c in 候选:
            源 = str(c.get("源") or "")
            if 源 not in 允许源:
                痕["排除"].append({"文": c.get("文"), "源": 源,
                                   "原因": "非独立前例源；自产答／梦／外部未证结果不自动借"})
                continue
            结构.append(c)
        # 总和与顺序无关；陈列只按结构证据与文本，旧最强对权不得经排序后门影响借路。
        结构.sort(key=lambda x: (-int(x.get("共享对", 0)), -int(x.get("共享分子", 0)),
                                str(x.get("文") or "")))
        if not 结构:
            痕["原因"] = "没有共享分子对／共享分子的可借独立前例"
            return 痕
        总 = 0.0
        for c in 结构:
            前 = self.事件差分读数(str(c.get("文") or ""), 尺, 源=str(c.get("源") or ""))
            项 = {"文": str(c.get("文") or ""), "源": str(c.get("源") or ""),
                  "共享对": int(c.get("共享对", 0)), "共享分子": int(c.get("共享分子", 0)),
                  "共享对键": list(c.get("共享对键") or []),
                  "共享分子键": list(c.get("共享分子键") or []),
                  "借前暂时得数": 前.get("最近暂时得数"),
                  "借来系数": 前.get("最近暂时得数"), "前例读数": 前}
            if 前.get("状态") != "READY":
                项["借后暂时得数"] = None
                项["不变"] = None
                痕["前例"].append(项)
                痕["原因"] = "前例暂时得数UNKNOWN：%s｜%s" % (c.get("文"), 前.get("原因"))
                return 痕
            系数 = float(前["最近暂时得数"])
            总 += 系数
            后 = self.事件差分读数(str(c.get("文") or ""), 尺, 源=str(c.get("源") or ""))
            项["借后暂时得数"] = 后.get("最近暂时得数")
            项["不变"] = bool(后.get("状态") == "READY" and
                              后.get("最近暂时得数") == 前.get("最近暂时得数"))
            痕["前例"].append(项)
            痕["借来系数"].append(系数)
        if not math.isfinite(总) or not all(x.get("不变") for x in 痕["前例"]):
            痕["原因"] = "借路和不是有限数，或借前借后来源得数发生变化"
            return 痕
        痕.update({"状态": "READY", "得到": 总, "相加总和": 总,
                   "来源事件不变": True, "原因": ""})
        return 痕

    def 读W(self, 文, 边差分尺=_差分参数省略):
        """该文本在账里的地位；省略尺走新差分主链，显式 None／False 才走旧对照。

        边差分模式只替换相关分子对的当前读数，不改 W、原事件浮点权、DNA 位或日志。
        任一相关边缺新刺激／参数时，权与当前权和为 None，绝不静默退回旧固定折旧。
        """
        边差分尺 = _解析差分尺(边差分尺)
        文 = str(文 or "")
        with self._锁:
            # 判据 DT4：缓存只在「账版没变、拍也没变」时有效——只是省一次现算，不是把得数固定下来。
            版 = (self._账版, int(self.宿主.机.拍))
            旧读 = self._读缓存.get(文) if 边差分尺 is None else None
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
            边明细 = []
            边未知 = False
            for k in 键集:
                if k not in W:          # 只读不建：查账不许顺手造键
                    continue
                数 += 1
                if 边差分尺 is None:
                    v = float(W[k].权) * ((1.0 - 率) ** max(0, 今 - int(self.踩拍.get(k, 今))))
                else:
                    边 = self._边差分读数(k, 今, 边差分尺)
                    边明细.append(边)
                    if 边.get("状态") != "READY":
                        边未知 = True
                        continue
                    v = float(边["最终厚度"])
                权 += v
                if abs(v) > abs(最强):
                    最强 = v
            if 边差分尺 is not None and len(边明细) < len([k for k in 键集 if k in W]):
                边未知 = True
            边状态 = ("OFF" if 边差分尺 is None else
                      ("UNKNOWN" if 边未知 else "READY"))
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
        权读 = None if 边未知 else round(权, 6)
        最强读 = None if 边未知 else round(最强, 6)
        结果 = {"文": 文, "sha16": sha16(文),
                "权": 权读, "对": 数, "最强对权": 最强读,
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
                "差分得到": (float(getattr(末, "差分得到")) if 末 is not None and
                              getattr(末, "差分得到", None) is not None else None),
                "差分得到来源": (str(getattr(末, "差分得到来源", "") or "") if 末 else ""),
                "E8借路": (copy.deepcopy(getattr(末, "E8借路", None))
                            if 末 is not None and isinstance(getattr(末, "E8借路", None), dict) else None),
                "关系": str(getattr(末, "关系", "") or "") if 末 else "",
                "链": str(getattr(末, "链", "") or "") if 末 else "",
                "父文": str(getattr(末, "父文", "") or "") if 末 else "",
                "证据": copy.deepcopy(getattr(末, "证据", None) or []) if 末 else [],
                "事件类": str(getattr(末, "事件类", "") or "") if 末 else "",
                # 三种读数分账：事件当前浮点权≠全部相关分子对权和≠本轮可调占比。
                "当前浮点权": float(getattr(末, "权", 0.0) or 0.0) if 末 else 0.0,
                "当前权和": 权读,
                "边差分": {"状态": 边状态, "明细": 边明细,
                           "未知": bool(边未知),
                           "说明": ("旧固定折旧路径" if 边差分尺 is None else
                                    "踩边按差分算厚度；仅最近踩边后的未踩拍数乘留存率")},
                "边差分明细": copy.deepcopy(边明细),
                "本轮占比": round(self.现权(文), 6),
                "W_mem断言权": float(getattr(末, "权", 0.0) or 0.0) if 末 else 0.0,
                "印证": max([int(a.印证) for a in 现行], default=0),
                "拍": 末.生 if 末 else 印.get("拍"),
                "入流次数": 印.get("次数", 0),
                "最近入流": ({"拍": 印.get("拍"), "时": 印.get("时"),
                              "源": 印.get("源")} if 印 else None)}
        with self._锁:
            if 边差分尺 is None:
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

    def 读W批量(self, 文表, 边差分尺=_差分参数省略):
        return [self.读W(t, 边差分尺=边差分尺) for t in (文表 or [])]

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
    def 联想(self, 文, top=None):
        """默认返回全部相关候选；只有调用方／法院当次显式给 top 才截断。"""
        return self.联想留痕(文, top=top)[0]

    def 联想留痕(self, 文, top=None):
        """共享分子对条数 → 共享分子数 → 最强对权 → 拍号 逐维占优，不合成总分。

        这是无梦对照的普通醒时路径：实际遍历多少条索引就报多少，不冒称倒排直达。
        top=None 不隐藏截断；top=0 是合法的零预算，不再被 max(1, …) 偷偷改大。
        """
        top = _规范预算(top)
        文 = str(文 or "")
        问对 = set(self.宿主.对(文))
        问分 = set(self.宿主.分子(文))
        痕 = {"搜索路径": "普通联想→遍历记忆账索引", "扫描数": 0,
              "索引总数": len(self.索引), "遍历全索引": bool(问对 or 问分),
              "候选数": 0, "返回数": 0, "预算": top, "截断": False}
        if not 问对 and not 问分:
            return [], 痕
        出 = []
        with self._锁:
            W = self.宿主.W
            痕["扫描数"] = len(self.索引)
            for 他, d in self.索引.items():
                if 他 == 文:
                    continue
                # 差分尺只保存期待与次数，是内部状态旁证，不是可答文本。
                if (他.startswith("差分尺:") or str(d.get("源") or "") == "尺"
                        or str(d.get("题") or "").startswith("差分尺:")):
                    continue
                共 = 问对 & (d.get("对") or set())
                共分 = 问分 & (d.get("分") or set())
                if not 共 and not 共分:
                    continue
                强 = max((abs(float(W[k].权)) for k in 共 if k in W), default=0.0)
                出.append((len(共), len(共分), 强, int(d.get("拍", 0)), 他, d.get("源", ""),
                           tuple(sorted(共)), tuple(sorted(共分))))
        出.sort(key=lambda x: (-x[0], -x[1], -x[2], -x[3]))
        选 = 出 if top is None else 出[:top]
        行 = [{"文": x[4], "共享对": x[0], "共享分子": x[1], "最强对权": round(x[2], 6),
                "拍": x[3], "源": x[5], "共享对键": list(x[6]), "共享分子键": list(x[7])} for x in 选]
        痕["候选数"] = len(出)
        痕["返回数"] = len(行)
        痕["截断"] = len(行) < len(出)
        return 行, 痕

    # ---------- 连续弱权梦事件 → 当前投影 ----------
    def _清梦索引(self):
        self._梦倒排 = {}
        self._梦册 = {}
        self._梦进度 = {}
        self._梦尾 = {}

    def _补梦索引(self):
        """只增量索引梦链上的原事件；它是只读视图，不改梦、不改 Source／W。"""
        现役 = {str(d.get("candidate_id")): d for d in self.宿主.梦境账
                if d.get("candidate_id")}
        变形 = set(现役) != set(self._梦册)
        if not 变形:
            for 梦号, 梦 in 现役.items():
                链 = [str(x) for x in (梦.get("推演链") or [])]
                进度 = int(self._梦进度.get(梦号, 0))
                if 进度 > len(链) or (进度 and self._梦尾.get(梦号) != 链[进度 - 1]):
                    变形 = True
                    break
        if 变形:
            self._清梦索引()
        for 梦号, 梦 in 现役.items():
            self._梦册[梦号] = 梦
            链 = [str(x) for x in (梦.get("推演链") or [])]
            进度 = int(self._梦进度.get(梦号, 0))
            册 = 梦.get("事件册") or {}
            for event_id in 链[进度:]:
                原 = 册.get(event_id) or {}
                原文 = str(原.get("文") or "")
                for p in set(self.宿主.对(原文)):
                    self._梦倒排.setdefault("对:" + p, set()).add((梦号, event_id))
                for m in set(self.宿主.分子(原文)):
                    self._梦倒排.setdefault("分:" + m, set()).add((梦号, event_id))
            self._梦进度[梦号] = len(链)
            self._梦尾[梦号] = 链[-1] if 链 else ""

    def 投影(self, 文, top=None):
        """醒后先查当前工作区址箱，词→地址→网络中心→连续原事件链。

        睡中或旧账没有醒后址箱时，才沿用原梦倒排。`top=None` 不限制梦场数；
        显式 top 只限制地址对应的梦场数，不截断已命中梦的内部链。
        UNKNOWN 不阻止直达，也不冒称事实。
        """
        top = _规范预算(top)
        文 = str(文 or "")
        出 = {"投影版": 1, "演绎版": 1, "址箱版": 1, "命中": False, "投影命中": False, "问": 文,
              "搜索路径": "问分子／对→梦倒排→连续弱权事件链→原事件",
              "全扫": False, "全库扫描数": 0, "普通联想扫描数": 0,
              "扫描数": 0, "索引键读取": 0, "原记忆": [], "梦链": [],
              "址箱在场": False, "址箱命中": False, "址箱词读取": 0,
              "命中地址": [], "网络中心": [], "词序": [],
              "连续": None, "truth": "UNKNOWN", "source": "梦／虚",
              "排序": "共享对→共享分子→当前活 W_mem 弱权→命中节点数，逐维比较，不合成总分",
              "W_mem口径": "逐条按 event_id 读当前活梦断言现权与当前对权和；失活=0，不回填生成时旧数",
              "说明": "弱权关系可待证；投影只提前建立可用路径，不把 UNKNOWN 改成事实"}
        if not 文.strip():
            return 出
        with self._锁:
            箱 = self.宿主.址箱 or {}
            用址 = bool(箱.get("在场"))
            出["址箱在场"] = 用址
            if 用址:
                # 当前醒后工作区只查址箱；旧址不在这里，就不能借梦倒排复活。
                self._梦册 = {str(d.get("candidate_id")): d for d in self.宿主.梦境账
                              if d.get("candidate_id")}
                问词 = sorted(self.宿主._址词(文))
                出["词序"] = list(箱.get("词序") or [])
                出["索引键读取"] = len(问词)
                出["址箱词读取"] = len(问词)
                出["搜索路径"] = "问单字／分子→当前工作区址箱→地址→太阳网络中心→连续原事件链"
                出["排序"] = "址箱共享词→当前活 W_mem 弱权→命中节点数；不合成总分"
                命中 = {}
                地址命中 = {}
                for 词 in 问词:
                    位置们 = list((箱.get("格") or {}).get(词) or [])
                    出["扫描数"] += len(位置们)
                    for 位 in 位置们:
                        地址 = str(位.get("地址") or "")
                        址 = (箱.get("址") or {}).get(地址) or {}
                        梦号 = str(址.get("dream_id") or "")
                        event_id = str(位.get("event_id") or "")
                        if not 梦号 or not event_id:
                            continue
                        格 = 命中.setdefault((梦号, event_id), {"共享对": 0, "共享分子": 0})
                        格["共享分子"] += 1
                        地址命中[地址] = 址
                出["址箱命中"] = bool(地址命中)
                出["命中地址"] = sorted(地址命中)
                出["网络中心"] = sorted({str(x.get("网络中心") or "") for x in 地址命中.values()
                                         if x.get("网络中心")})
            else:
                self._补梦索引()
                问对 = set(self.宿主.对(文))
                问分 = set(self.宿主.分子(文))
                出["索引键读取"] = len(问对) + len(问分)
                命中 = {}
                for 类, 键们 in (("对", 问对), ("分", 问分)):
                    for 键 in 键们:
                        位置们 = self._梦倒排.get(类 + ":" + 键, set())
                        出["扫描数"] += len(位置们)
                        for 梦号, event_id in 位置们:
                            格 = 命中.setdefault((梦号, event_id), {"共享对": 0, "共享分子": 0})
                            格["共享对" if 类 == "对" else "共享分子"] += 1
            活梦 = {self.宿主.事件ID(a): a for a in self.宿主.缓
                    if str(getattr(a, "态", "活")) == "活" and str(getattr(a, "源", "")) == "梦"}
            现值册 = {}
            for 梦 in self.宿主.梦境账:
                for c in (梦.get("推演候选") or []):
                    cid = str(c.get("event_id") or c.get("candidate_id") or "")
                    a = 活梦.get(cid)
                    文c = str(c.get("文") or "")
                    现值册[cid] = {
                        "当前活": a is not None,
                        "当前W_mem权": (float(getattr(a, "权", 0.0) or 0.0) if a is not None else 0.0),
                        "当前W_mem对权和": (sum(float(self.宿主.W[k].权) for k in self.宿主.对(文c)
                                               if k in self.宿主.W) if a is not None else 0.0),
                    }
            if not 命中:
                return 出
            梦序 = {}
            for (梦号, event_id), 格 in 命中.items():
                项 = 梦序.setdefault(梦号, {"命中事件": [], "共享对": 0, "共享分子": 0})
                项["命中事件"].append(event_id)
                项["共享对"] = max(项["共享对"], 格["共享对"])
                项["共享分子"] = max(项["共享分子"], 格["共享分子"])
            for 梦号, 项 in 梦序.items():
                梦 = self._梦册.get(梦号) or {}
                项["最强弱权"] = max((现值册.get(str(c.get("event_id") or c.get("candidate_id") or ""),
                                                  {}).get("当前W_mem权", 0.0)
                                      for c in (梦.get("推演候选") or [])), default=0.0)
            序 = sorted(梦序, key=lambda d: (-梦序[d]["共享对"], -梦序[d]["共享分子"],
                                             -梦序[d]["最强弱权"],
                                             -len(梦序[d]["命中事件"]), d))
            出["候选梦场数"] = len(序)
            出["梦场预算"] = top
            选梦 = 序 if top is None else 序[:top]
            出["梦场截断"] = len(选梦) < len(序)
            for 梦号 in 选梦:
                梦 = self._梦册.get(梦号) or {}
                册 = 梦.get("事件册") or {}
                链 = [str(x) for x in (梦.get("推演链") or [])]
                候选册 = {str(c.get("candidate_id")): c for c in (梦.get("推演候选") or [])}
                弱链 = [str(x) for x in (梦.get("弱权事件链") or [])]
                弱事件 = [候选册[x] for x in 弱链 if x in 候选册]
                连续 = (len(链) == len(弱链) + 1 and len(弱事件) == len(弱链))
                for i, c in enumerate(弱事件):
                    期望前 = 弱链[i - 1] if i else str(梦.get("candidate_id"))
                    连续 = 连续 and str(c.get("previous_event_id")) == 期望前
                断链 = [x for x in 链 if x not in 册]
                连续 = 连续 and not 断链
                命中事件 = set(梦序[梦号]["命中事件"])
                for 位, event_id in enumerate(链):
                    原 = 册.get(event_id)
                    if not 原:
                        continue
                    相邻 = [c for c in 弱事件 if event_id in (c.get("parent_event_ids") or [])]
                    投影权 = max((现值册.get(str(c.get("event_id") or c.get("candidate_id") or ""),
                                             {}).get("当前W_mem权", 0.0) for c in 相邻), default=0.0)
                    直 = 命中.get((梦号, event_id)) or {}
                    出["原记忆"].append({
                        "文": str(原.get("文") or ""), "event_id": event_id,
                        "source_pin": str(原.get("source_pin") or event_id),
                        "源": str(原.get("源") or ""), "原事件源": str(原.get("源") or ""),
                        "题": str(原.get("题") or ""), "极": int(原.get("极", 1) or 0),
                        "维": copy.deepcopy(原.get("维") or {}),
                        "权": float(原.get("权", 0) or 0),
                        "原事件权": float(原.get("权", 0) or 0),
                        "拍": int(原.get("生", 0) or 0), "链位置": 位,
                        "直接命中": event_id in 命中事件,
                        "共享对": int(直.get("共享对", 0)), "共享分子": int(直.get("共享分子", 0)),
                        "投影权": 投影权, "最强对权": 投影权,
                        "投影源": "梦／虚", "truth": "UNKNOWN",
                        "verification_status": "UNKNOWN", "核心正训": False,
                        "dream_id": 梦号,
                        "trace_id": (相邻[-1].get("trace_id") if 相邻 else 梦.get("trace_id")),
                        "原事件": copy.deepcopy(原),
                    })
                梦地址 = next((a for a, x in 地址命中.items() if str(x.get("dream_id")) == 梦号), "") if 用址 else ""
                出["梦链"].append({
                    "dream_id": 梦号, "地址": 梦地址,
                    "网络中心": str((地址命中.get(梦地址) or {}).get("网络中心") or "") if 梦地址 else "",
                    "hit_event_ids": sorted(命中事件),
                    "original_event_ids": 链, "weak_event_ids": 弱链,
                    "trace_ids": [str(c.get("trace_id") or "") for c in 弱事件],
                    "连续": bool(连续), "断链": 断链,
                    "weak_weights": [float(现值册.get(str(c.get("event_id") or c.get("candidate_id") or ""),
                                                        {}).get("当前W_mem权", 0.0)) for c in 弱事件],
                    "generated_weak_weights": [float(c.get("弱权", c.get("权", 0)) or 0) for c in 弱事件],
                    "weak_live": [bool(现值册.get(str(c.get("event_id") or c.get("candidate_id") or ""),
                                                {}).get("当前活")) for c in 弱事件],
                    "W_mem现值": [copy.deepcopy(现值册.get(str(c.get("event_id") or c.get("candidate_id") or ""),
                                                       {"当前活": False, "当前W_mem权": 0.0, "当前W_mem对权和": 0.0}))
                                   for c in 弱事件],
                })
            出["命中"] = bool(出["原记忆"])
            出["投影命中"] = 出["命中"]
            出["连续"] = all(x["连续"] for x in 出["梦链"]) if 出["梦链"] else False
            出["返回原事件数"] = len(出["原记忆"])
            出["弱权事件数"] = sum(len(x["weak_event_ids"]) for x in 出["梦链"])
            出["省去普通联想"] = 出["命中"]
            return 出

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

    # ---------- 太阳与梦境只读视图 ----------
    def 太阳(self):
        """太阳职衔与单维 1 尺证据；返回副本，读者不能绕账改写。"""
        with self._锁:
            return copy.deepcopy(self.宿主.太阳账)

    def 梦境(self):
        """逻辑复现候选；均为虚源、UNKNOWN，不是事实或核心正训样本。"""
        with self._锁:
            return copy.deepcopy(self.宿主.梦境账)

    def 醒后址箱(self):
        """当前工作区址箱只读副本：词序、词→地址和网络中心，不含梦全文副本。"""
        with self._锁:
            return copy.deepcopy(self.宿主.址箱)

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
                    "太阳数": len(self.宿主.太阳账),
                    "待梦数": len(self.宿主.待梦太阳),
                    "梦境数": len(self.宿主.梦境账),
                    "址箱在场": bool((self.宿主.址箱 or {}).get("在场")),
                    "址箱词数": len((self.宿主.址箱 or {}).get("词序") or []),
                    "址箱地址数": len((self.宿主.址箱 or {}).get("址") or {}),
                    "重放行数": self.重放行数,
                    "日志": self.日志,
                    "视图": sorted(self.视图表)}
