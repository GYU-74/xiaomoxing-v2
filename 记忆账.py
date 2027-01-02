# -*- coding: utf-8 -*-
"""记忆账（判据 CF）：一条事件流 → 一份账 → 多个视图。

账本体 = 一式断言账 `W`（沿用 16 律：入流·共积·压算·睡判·混自·荒诞·仲裁·锚固·
印证·晋升·修剪·复位），由 `引擎门面.一式会话` 承载。本模块只做四件事：

  入流(文, 源, 权, 维)  唯一写入口：追加日志 + 推进一拍（共积当场把 学习率×权 加进 W）
  读W(文)               唯一读入口：从 W 与活断言现算 权/对/印证/源/态/拍
  联想(文)              关联视图：按 共享分子对条数 → 最强对权 → 拍号 逐维占优，不合成总分
  注册视图(名, 取数)     把句权、证据边这类读者挂成视图，只读不写重要性

不设权的上下限：入多少就记多少，不夹到 20–3000，也不设上限常数；权只由既有律条
（睡窗衰、印证、晋升、修剪）改变。日志 `记忆账.jsonl` 是可读的唯一正本，起机逐行
重放即可把 W 重建出来——所以删掉任一视图，账仍自洽。
"""
from __future__ import annotations

import copy
import ast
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

# 公开读数只有新差分主链；旧固定折旧、旧权适配和None/False对照入口已删除。
_差分参数省略 = object()


def 默认差分尺():
    return {"期待口径": "上一回暂时得数", "扣形": "线性实验",
            "初始期待来源": "TA_2026-12-30_新事第一回为0",
            "记忆边差分": True,
            "E8借路": True, "默认来源": "2026-12-31_纯局部激活新链",
            # 扣上界是绝对扣量上限；None／UNKNOWN＝TA 未裁，现码不暗设闸。
            "扣上界": None, "期待跟随上一回暂时得数": True,
            # 负值回写／同类传导／联想边／出箱转向统一实验闸，默认关。
            "负值实验": False}


def 差分控制(尺):
    """校验差分控制槽；未裁的上界和未给的替代公式都不得暗填。"""
    if not isinstance(尺, dict):
        raise ValueError("差分尺不是字典")
    口径 = str(尺.get("期待口径") or "上一回暂时得数")
    跟随 = 尺.get("期待跟随上一回暂时得数", True)
    if not isinstance(跟随, bool):
        raise ValueError("期待跟随上一回暂时得数必须是布尔开关")
    if 口径 == "上一回暂时得数" and not 跟随:
        raise ValueError("期待跟随实验已关闭，但TA未给关闭后的期待公式；UNKNOWN")
    原上界 = 尺.get("扣上界")
    未裁 = 原上界 is None or (isinstance(原上界, str) and 原上界.strip().upper() == "UNKNOWN")
    if 未裁:
        上界 = None
    else:
        if isinstance(原上界, bool):
            raise ValueError("扣上界必须是非负有限数或UNKNOWN")
        try:
            上界 = float(原上界)
        except (TypeError, ValueError):
            raise ValueError("扣上界必须是非负有限数或UNKNOWN")
        if not math.isfinite(上界) or 上界 < 0.0:
            raise ValueError("扣上界越界：必须是非负有限数")
    return {"期待口径": 口径, "期待跟随上一回暂时得数": 跟随,
            "扣上界": 上界, "扣上界状态": "UNKNOWN" if 上界 is None else "READY",
            "扣行为": ("无上界、每回−1" if 上界 is None else
                     "绝对扣量不超过%s；线性部分每回−1" % 上界),
            "正负边界": "本参数只限制负向重复扣的绝对量，不是暂时得数正数上界"}


def 线性重复扣(第几回, 又看到了=True, 扣形="线性实验", 扣上界=None):
    """重复扣与负向事件分账；上界只截绝对扣量，不改得到、差或期待。"""
    if not 又看到了:
        return 0.0
    if str(扣形 or "") != "线性实验":
        raise ValueError("扣形仍为空槽；只有显式linear/线性实验可运行")
    第几回 = int(第几回)
    量 = 0.0 if 第几回 <= 1 else float(第几回 - 1)
    if 扣上界 is not None:
        量 = min(量, float(扣上界))
    return -量


def _负值实验参数(尺):
    """实验参数全齐才允许写；系数非负、阈值非正，拒绝负反馈被反向写成奖励。"""
    原 = 尺.get("负值实验", False) if isinstance(尺, dict) else False
    if 原 is None or 原 is False:
        return {"开启": False}
    if not isinstance(原, dict):
        raise ValueError("负值实验必须是False或参数字典")
    开 = 原.get("开启", False)
    if not isinstance(开, bool):
        raise ValueError("负值实验.开启必须是布尔开关")
    if not 开:
        return {"开启": False}
    作用量 = str(原.get("作用量") or "")
    if 作用量 not in ("重复扣", "暂时得数"):
        raise ValueError("负值实验缺作用量：只能显式选重复扣或暂时得数")
    出 = {"开启": True, "作用量": 作用量,
          "取样问": str(原.get("取样问") or "")}
    for k in ("自身权系数", "同类权系数", "联想边系数"):
        v = 原.get(k)
        if isinstance(v, bool) or v is None:
            raise ValueError("负值实验缺%s或类型错误" % k)
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise ValueError("负值实验%s不是数值" % k)
        if not math.isfinite(v) or v < 0.0:
            raise ValueError("负值实验%s越界：必须是非负有限数" % k)
        出[k] = v
    阈 = 原.get("出箱阈值")
    if isinstance(阈, bool) or 阈 is None:
        raise ValueError("负值实验缺出箱阈值或类型错误")
    try:
        阈 = float(阈)
    except (TypeError, ValueError):
        raise ValueError("负值实验出箱阈值不是数值")
    if not math.isfinite(阈) or 阈 > 0.0:
        raise ValueError("负值实验出箱阈值越界：必须是非正有限数")
    出["出箱阈值"] = 阈
    return 出


def _解析差分尺(尺):
    if 尺 is _差分参数省略:
        return 默认差分尺()
    if 尺 is None or 尺 is False:
        raise ValueError("旧None/False固定折旧对照入口已删除；纯局部新版只接受差分尺字典")
    if not isinstance(尺, dict):
        raise ValueError("差分尺只能是省略或字典；没有旧对照回退")
    return copy.deepcopy(尺)


def 耗量(文):
    """内部权计量：真 token READY 才用真值；UNKNOWN 只走显式标记的字符代理。"""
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


# 判据 CZ2：同题内逐维占优即可覆盖旧判断——覆盖由差分比较裁，不设固定权门。
# 死锁/契约/命名三类身份既不覆盖别人，也不被别人覆盖。身份名是数据，不是数值常数。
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
事件关系字段 = ("链", "父文", "根", "关系", "检索词", "证据", "原件", "场域",
               "差分得到", "差分得到来源", "E8借路",
               "数值式", "数值结果", "数值动作", "思考过程", "思考过程段", "压缩ID")

数值动作们 = ("引用", "反驳", "询问", "实践")


def 实算数值式(式):
    """只算数字、括号与四则运算；原式照存，解析副本才归一全角符号。"""
    原式 = str(式 or "").strip()
    if not 原式:
        raise ValueError("数值式不能为空")
    if "=" in 原式 or "＝" in 原式:
        raise ValueError("数值式不写等号")
    if len(原式) > 4096:
        raise ValueError("数值式超过本次解析资源上限")
    析式 = 原式.translate(str.maketrans({"＋": "+", "－": "-", "×": "*", "÷": "/",
                                      "（": "(", "）": ")"}))
    if not re.fullmatch(r"[0-9+\-*/().\s]+", 析式):
        raise ValueError("数值式只准含数字、括号和四则运算")
    try:
        树 = ast.parse(析式, mode="eval")
    except (SyntaxError, ValueError) as e:
        raise ValueError("数值式语法无效") from e
    if sum(1 for _ in ast.walk(树)) > 256:
        raise ValueError("数值式节点超过本次解析资源上限")

    def 算(n):
        if isinstance(n, ast.Expression):
            return 算(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            try:
                v = float(n.value)
            except OverflowError as e:
                raise ValueError("数值式数字必须有限") from e
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd, ast.USub)):
            v = 算(n.operand)
            v = v if isinstance(n.op, ast.UAdd) else -v
        elif isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            a, b = 算(n.left), 算(n.right)
            if isinstance(n.op, ast.Add):
                v = a + b
            elif isinstance(n.op, ast.Sub):
                v = a - b
            elif isinstance(n.op, ast.Mult):
                v = a * b
            else:
                if b == 0.0:
                    raise ValueError("数值式不能除零")
                v = a / b
        else:
            raise ValueError("数值式拒绝变量、函数、等号及四则运算以外语法")
        if not math.isfinite(v):
            raise ValueError("数值式结果必须有限")
        return float(v)

    return 原式, 算(树)


def _规范数值元数据(式, 结果, 动作):
    原式, 实算 = 实算数值式(式)
    动作 = str(动作 or "").strip()
    if 动作 not in 数值动作们:
        raise ValueError("数值动作只能是引用、反驳、询问、实践")
    if 结果 is None or float(结果) != 实算:
        raise ValueError("数值结果必须等于原式实算结果")
    return {"数值式": 原式, "数值结果": 实算, "数值动作": 动作}


def _数值签名(d):
    if not any(d.get(k) is not None for k in ("数值式", "数值结果", "数值动作")):
        return ""
    return "|数值=" + sha16(json.dumps(_规范数值元数据(
        d.get("数值式"), d.get("数值结果"), d.get("数值动作")),
        ensure_ascii=False, sort_keys=True))


def _规思考数串(数串):
    if isinstance(数串, (str, bytes)):
        raise ValueError("思考过程必须是浮点数串，不是文本或算式")
    try:
        原 = list(数串)
    except TypeError as e:
        raise ValueError("思考过程必须是浮点数串") from e
    if not 原:
        raise ValueError("思考过程数串不能为空")
    出 = []
    for v in 原:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError("思考过程逐项必须是数值")
        v = float(v)
        if not math.isfinite(v):
            raise ValueError("思考过程逐项必须有限")
        出.append(v)
    return 出


def _规思考段(段):
    出 = []
    for 项 in (段 or []):
        if isinstance(项, dict):
            数串 = _规思考数串(项.get("数串"))
            格 = {"来源": str(项.get("来源") or "外挂程序浮点数串"), "数串": 数串}
            if 项.get("拍") is not None:
                格["拍"] = int(项.get("拍"))
        else:
            格 = {"来源": "外挂程序浮点数串", "数串": _规思考数串(项)}
        出.append(格)
    return 出


def _事件关系字段(d, 链=None):
    d = d if isinstance(d, dict) else {}
    出 = {}
    链v = str(链 or d.get("链") or "").strip()
    if 链v:
        出["链"] = 链v
    for k in ("父文", "关系", "检索词", "原件", "差分得到来源", "压缩ID"):
        v = str(d.get(k) or "").strip()
        if v:
            出[k] = v
    if d.get("差分得到") is not None:
        出["差分得到"] = float(d.get("差分得到"))
    if isinstance(d.get("E8借路"), dict):
        出["E8借路"] = copy.deepcopy(d.get("E8借路"))
    if any(d.get(k) is not None for k in ("数值式", "数值结果", "数值动作")):
        出.update(_规范数值元数据(d.get("数值式"), d.get("数值结果"), d.get("数值动作")))
    段 = d.get("思考过程段")
    if not 段 and d.get("思考过程") is not None:
        段 = [{"来源": "外挂程序浮点数串", "数串": d.get("思考过程")}]
    if (not 段 and isinstance(d.get("E8借路"), dict)
            and d["E8借路"].get("状态") == "READY"
            and d["E8借路"].get("借来系数") is not None):
        段 = [{"来源": "E8借路前例系数", "数串": d["E8借路"].get("借来系数")}]
    if 段:
        出["思考过程段"] = _规思考段(段)
        出["思考过程"] = [v for x in 出["思考过程段"] for v in x["数串"]]
    if bool(d.get("根")):
        出["根"] = True
    原证 = d.get("证据") or []
    if not isinstance(原证, (list, tuple)):
        原证 = [原证]
    证据 = [copy.deepcopy(x) for x in 原证
            if x is not None and x != "" and str(x).strip()]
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
        # 可重建倒排视图：文→该文事件史、事件签→是否已收；读取不再扫整条事件史。
        self.事件史含 = {}
        self._事件签含 = set()
        self.含 = {}
        # 判据 DU2：点亮只许碰倒排，不许每次遍历全部活断言。
        # 分子→对键由 `含` 建；这里补两张反向视图：对键→文、文→断言（缓只追加，按尾增量补）。
        # 都是视图：丢了按日志重放重建，不是另一份账，不写盘。
        self.对2文 = {}
        self.文断 = {}
        self.事件断 = {}
        self.题断 = {}
        self.源断 = {}
        self._奖励含 = {}
        self._文断尾 = 0
        # 思考数串倒排：(长度, 坐标, 浮点值)→event_id。查询只读同长坐标及相邻 ULP 地址。
        # 覆盖事件可留陈旧地址，但命中后会按原断言当前态复核，绝不借旧数串复活。
        self._思考倒排 = {}
        self._思考索引重建数 = 0
        # 已执行的负值实验只作幂等视图；起机扫唯一日志重建，不是另一份权账。
        self._负值实验IDs = set()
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
        self.场域表 = {}        # 文 → 场域集合（中央代码／事态权重值／其他信号／维度系数）
        # 判据 CZ2：锁是稀疏索引——只留「源∈锁源／题以锁题前缀开头」的文，
        # 工具闸按这份小表取，不扫全账活断言（全扫是稠密路子，这里不用）。
        self.锁文 = set()
        # 判据 DQ2：可调取文表按增量对齐——权是占比，但算占比不靠每事件全账扫一遍。
        self._可调 = {}
        self._可调数 = 0.0
        self._可调长 = -1       # 上次对齐时 缓 的长度；-1＝待重建
        # 判据 EA：维末值（借路）——维名 → (值, 拍, 文)，只记最近一次，不进权。
        self.维末 = {}
        # 只有显式压缩 ID 用于防止同一持久化事件被后台重放；文本相同不妨碍新事件入账。
        self.压缩事件 = {}      # 压缩ID → 已入唯一账原行；只由日志／快照重建，不是第二份账
        self.入流总数 = 0
        self.已写行数 = 0
        self.重放行数 = 0
        self._末快照 = 0        # 上次落快照时的日志行数（翻倍才落下一次，自缩放无固定阈值）
        self._读缓存 = {}          # 判据 DT：读缓存只为快，不是正本；账一变（或拍变）就重算，不落地
        self._账版 = 0
        self.读缓存命中 = 0
        self.快照 = os.path.join(self.根, "记忆账快照.json")
        # 睡时把址箱（索引视图）落盘：起机读它，不再重扫全日志。只存视图，日志仍是正本。
        self.址箱件 = os.path.join(self.根, "址箱缓存.json.gz")
        self.任务页表 = {}
        # 判据 FM：当前场域——小事件入账就进场域，边来边长；结场才定稿落档。
        self.当前场域 = {"名": "", "起": "", "条数": 0, "维": [], "组J": {}, "组条": {}, "行": []}      # 睡时按任务重排的地址页表：地址不动，只换排列
        # 判据 EZ：DNA 位阶评定接在真实入流路径上，不是另跑的夹具。
        # 核（W_core）落自己的一本账，与 W_mem、Ω 分账；判定/位阶走家语源式。
        self.核账件 = os.path.join(self.根, "核账.json")
        self.核 = None
        self._dna编译 = None
        # 判据 EY：字词没权。有权的是记忆形成的分层向量矩阵库；
        # 事件的无意识系数＝它对这些记忆的调用量，不是它自己的分。
        self.维库件 = os.path.join(self.根, "维库.json")
        self.维库 = None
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
        # 睡醒：址箱命中就不再扫全日志建索引，只补尾段（判据 ET）。
        醒了 = self._唤醒(总行)
        if 醒了:
            self._补索引尾(醒了)
        else:
            self._建索引()                    # 没睡过：才全量建一次视图
        self._补文断()
        if not (醒了 and getattr(self, "_醒有思考", False)):
            self._重建思考索引()              # 睡醒已带思考倒排就不重建；运行中增量挂接
        self.已写行数 = 总行
        if not os.path.isfile(self.核账件):
            try:
                self.核重放()            # 核账丢了就从唯一日志重建，不静默当空核
            except Exception:
                pass
        self.睡眠()                           # 起机整理一次，下次起机直接读

    def 排页表(self, 任务=None):
        """按当前任务重排地址页表（判据 EU）：地址不动，只换排列。

        深＝维达 1（根、确定），浅＝不到 1；同分内用 (任务, 行数) 作种子抖动，
        既随机又固定：同一任务两次能排出不同顺序，但每次都落盘可复现。
        这不是第二份账——页表只存地址顺序，删了照常按索引走。
        """
        import random
        任务 = str(任务 or "").strip()
        键 = set(self.宿主.对(任务)) if 任务 else set()
        文维 = {}
        for _a in (getattr(self.宿主, "缓", None) or []):
            文维[str(getattr(_a, "文", ""))] = getattr(_a, "维", None)
        层 = {}
        for 文, 行 in (self.索引 or {}).items():
            维 = 文维.get(文) or {}
            最深 = 0.0
            if isinstance(维, dict):
                for v in 维.values():
                    try:
                        最深 = max(最深, float(v))
                    except (TypeError, ValueError):
                        continue
            关 = len(键 & set(self.宿主.对(文))) if 键 else 0
            层.setdefault((关, 1 if 最深 >= 1.0 else 0), []).append(文)
        页 = []
        深浅 = {0: [], 1: []}
        r = random.Random("%s|%d" % (任务, int(self.已写行数)))
        for k in sorted(层, key=lambda x: (-x[0], -x[1])):
            组 = 层[k]
            r.shuffle(组)                       # 同分内打散：不走死板顺序
            页.extend(组)
            深浅[k[1]].extend(组)
        self.任务页表 = {"任务": 任务, "行数": int(self.已写行数),
                        "页": 页, "深": 深浅[1], "浅": 深浅[0]}
        self._存页表()                        # 排完就落盘：醒时直接按这张表抵达
        return self.任务页表

    def _存页表(self):
        """把任务页表并进睡件（读改写）；页表只是地址顺序，丢了照常按索引走。"""
        import gzip
        try:
            件 = {}
            if os.path.isfile(self.址箱件):
                with gzip.open(self.址箱件, "rt", encoding="utf-8") as f:
                    件 = json.load(f)
            件["任务页表"] = self.任务页表
            tmp = self.址箱件 + ".tmp"
            with gzip.open(tmp, "wt", encoding="utf-8") as f:
                json.dump(件, f, ensure_ascii=False)
            os.replace(tmp, self.址箱件)
        except Exception:
            pass

    def 睡眠(self):
        """睡：把索引视图（址箱）落盘，起机不重扫全日志。

        只存视图，不是第二份账：日志仍是正本，视图丢了重扫即可，权与历史不受影响。
        先写临时件再换名，半写不留残稿。
        """
        import gzip
        try:
            self._写快照()                    # 睡时把运行状态一起落：起机只补尾段，不逐行重放
        except Exception:
            pass                              # 快照失败不连累址箱
        try:
            件 = {"版": 1, "行数": int(self.已写行数),
                  "索引": self.索引, "链含": self.链含,
                  "边踩史": self.边踩史, "事件史": self.事件史,
                  "任务页表": getattr(self, "任务页表", {})}
            try:                          # 思考倒排能序列化才存；不能就起机重建，别带病
                件["思考倒排"] = self._思考倒排
                json.dumps(件["思考倒排"])
            except Exception:
                件.pop("思考倒排", None)
            tmp = self.址箱件 + ".tmp"
            with gzip.open(tmp, "wt", encoding="utf-8") as f:
                json.dump(件, f, ensure_ascii=False)
            os.replace(tmp, self.址箱件)
        except Exception:
            pass                              # 睡不成不影响干活；下次起机重扫即可

    def _唤醒(self, 总行=0):
        """读睡时留下的址箱；行数不超账就认，返回已整理到第几行，否则 0。"""
        import gzip
        if not os.path.isfile(self.址箱件):
            return 0
        try:
            with gzip.open(self.址箱件, "rt", encoding="utf-8") as f:
                件 = json.load(f)
            if int(件.get("版", 0)) != 1:
                return 0
            到 = int(件.get("行数", 0))
            if 到 < 0 or 到 > int(总行 or 0):
                return 0
            self.索引 = 件.get("索引") or {}
            self.链含 = 件.get("链含") or {}
            self.边踩史 = 件.get("边踩史") or {}
            self.事件史 = 件.get("事件史") or []
            self._签集 = {}
            for _k, _史 in (self.边踩史 or {}).items():
                self._签集[_k] = {str(x.get("事件签")) for x in _史 if isinstance(x, dict)}
            self.任务页表 = 件.get("任务页表") or {}
            if 件.get("思考倒排"):
                self._思考倒排 = 件["思考倒排"]
                self._醒有思考 = True
            return 到
        except Exception:
            return 0

    def _补索引尾(self, 起=0):
        """唤醒后只补尾段：从第 起 行往后逐条挂索引，不重扫前面。"""
        if not os.path.isfile(self.日志):
            return
        with open(self.日志, encoding="utf-8") as f:
            for i, 行 in enumerate(f):
                if i < 起 or not 行.strip():
                    continue
                try:
                    d = json.loads(行)
                except Exception:
                    continue
                self._记索引(d, 计总数=False, 日志序=i)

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
            if str(d.get("类") or "") == "边权变":
                self._应用边权变(d)
                self.重放行数 += 1
                i += 1
                continue
            if str(d.get("类") or "") == "址箱实验出箱":
                self._应用实验出箱(d)
                self.重放行数 += 1
                i += 1
                continue
            if str(d.get("类") or "") == "思考过程":
                self._应用思考过程(d)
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
                if str(后.get("类") or "") in ("睡拍", "权变", "边权变", "址箱实验出箱", "思考过程"):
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
        self._签集 = {}          # 边踩史每键的事件签集合：判重 O(1)，不再逐条扫史
        self.事件史 = []
        self.事件史含 = {}
        self._事件签含 = set()
        self._负值实验IDs = set()
        self.职衔表 = {}    # 判据 DU3：职衔视图随日志重放重建（不是另一份账）
        self.锁文 = set()   # 判据 CZ2：锁视图随日志重放重建，只留锁题的文
        self.维末 = {}      # 判据 EA：维末值随日志重放重建（借路来源）
        if not os.path.isfile(self.日志):
            return
        with open(self.日志, encoding="utf-8") as f:
            for 日志序, 行 in enumerate(f, 1):
                行 = 行.strip()
                if not 行:
                    continue
                try:
                    d = json.loads(行)
                except Exception:
                    continue
                if str(d.get("实验ID") or ""):
                    self._负值实验IDs.add(str(d.get("实验ID")))
                if str(d.get("类") or "") in ("权变", "边权变", "址箱实验出箱", "思考过程"):
                    continue                # 元数据改既有断言／址箱，不新增文本索引或入流次数
                self._记索引(d, 计总数=False, 日志序=日志序)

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
            压缩ID = str(getattr(a, "压缩ID", "") or "")
            if 压缩ID:
                self.压缩事件[压缩ID] = dict(row)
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
            self._登记思考断言(a)
        覆 = self._定覆盖(d)          # 判据 CZ2：逐维占优即覆盖同题旧判断（无固定权门）
        self._对齐可调(文, 有覆盖=bool(覆))   # 判据 DQ2：可调文表按增量对齐，不每事件扫全账
        return {"拍": int(self.宿主.机.拍), "覆盖": 覆}

    def _应用权变(self, d):
        """把一条已记录的 ΔW_mem 应用到原事件；实时与重放共用同一入口。"""
        event_id = str(d.get("event_id") or "")
        增量 = float(d.get("增量", 0.0) or 0.0)
        if not math.isfinite(增量):
            raise ValueError("ΔW_mem 必须是有限数")
        self._补文断()
        目标 = self.事件断.get(event_id)
        if 目标 is None:
            raise ValueError("权变目标事件不存在：%s" % event_id)
        前权 = float(getattr(目标, "权", 0.0) or 0.0)
        活 = str(getattr(目标, "态", "活") or "活") == "活"
        if 活:
            self.宿主.退账(目标)
        目标.权 = 前权 + 增量
        if not math.isfinite(float(目标.权)):
            raise ValueError("权变后的W_mem必须是有限数")
        if 活:
            self.宿主.入账(目标)
            self.宿主.重排()
        if str(d.get("实验ID") or ""):
            self._负值实验IDs.add(str(d.get("实验ID")))
        self._账版 += 1
        self._读缓存.clear()
        return {"event_id": event_id, "文": str(getattr(目标, "文", "") or ""),
                "前权": 前权, "增量": 增量, "后权": float(目标.权)}

    def 权变(self, 文, 增量, 链=None, 来源事件="", 关系="关联反馈", 证据=None, 记=True,
             实验ID="", 实验=None):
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
                  "证据": [copy.deepcopy(x) for x in (证据 or [])
                          if x is not None and x != "" and str(x).strip()],
                  "拍": int(self.宿主.机.拍), "时": int(time.time()),
                  "账层": "W_mem", "核心正训": False}
            if 实验ID:
                行["实验ID"] = str(实验ID)
                行["实验"] = copy.deepcopy(实验 or {})
            if 记:
                with open(self.日志, "a", encoding="utf-8") as f:
                    f.write(json.dumps(行, ensure_ascii=False) + "\n")
                    f.flush()
                self.已写行数 += 1
            self._应用权变(行)
            if 记 and self._该快照():
                self._写快照()
            return dict(行)

    def _应用边权变(self, d):
        """实时与重放共用：把显式实验增量写到既有分子对边，不造新边。"""
        对键 = str(d.get("对键") or "")
        if 对键 not in self.宿主.W:
            raise ValueError("边权变目标不存在：%s" % 对键)
        增量 = float(d.get("增量", 0.0) or 0.0)
        if not math.isfinite(增量):
            raise ValueError("边权变增量必须是有限数")
        前 = float(self.宿主.W[对键].权)
        后 = 前 + 增量
        if not math.isfinite(后):
            raise ValueError("边权变后的W必须是有限数")
        self.宿主.W[对键].权.v = 后
        if str(d.get("实验ID") or ""):
            self._负值实验IDs.add(str(d.get("实验ID")))
        self._账版 += 1
        self._读缓存.clear()
        return {"对键": 对键, "前权": 前, "增量": 增量, "后权": 后}

    def 边权变(self, 对键, 增量, 来源事件="", 实验ID="", 实验=None, 记=True):
        """显式负值实验的联想边写入口；原边、增量、来源与实验号全部留日志。"""
        对键 = str(对键 or "")
        增量 = float(增量)
        with self._锁:
            if 对键 not in self.宿主.W:
                raise ValueError("边权变只允许改既有边：%s" % 对键)
            if not math.isfinite(增量):
                raise ValueError("边权变增量必须是有限数")
            前 = float(self.宿主.W[对键].权)
            行 = {"类": "边权变", "对键": 对键, "前权": 前,
                  "增量": 增量, "后权": 前 + 增量, "来源事件": str(来源事件 or ""),
                  "实验ID": str(实验ID or ""), "实验": copy.deepcopy(实验 or {}),
                  "拍": int(self.宿主.机.拍), "时": int(time.time()),
                  "账层": "W_mem联想边", "核心正训": False}
            if 记:
                with open(self.日志, "a", encoding="utf-8") as f:
                    f.write(json.dumps(行, ensure_ascii=False) + "\n")
                    f.flush()
                self.已写行数 += 1
            self._应用边权变(行)
            if 记 and self._该快照():
                self._写快照()
            return dict(行)

    def _应用实验出箱(self, d):
        """逻辑出箱保留原地址和原事件；投影与取样共同读取这份可重放过滤态。"""
        箱 = self.宿主.址箱
        if not isinstance(箱, dict):
            箱 = self.宿主.址箱 = {"在场": False, "词序": [], "格": {}, "址": {}}
        event_id = str(d.get("event_id") or "")
        文 = str(d.get("文") or "")
        ids = set(str(x) for x in (箱.get("实验出箱") or []))
        文们 = set(str(x) for x in (箱.get("实验出箱文") or []))
        if event_id:
            ids.add(event_id)
        if 文:
            文们.add(文)
        箱["实验出箱"] = sorted(ids)
        箱["实验出箱文"] = sorted(文们)
        痕 = 箱.setdefault("实验出箱痕", {})
        if event_id:
            痕[event_id] = {"文": 文, "实验ID": str(d.get("实验ID") or ""),
                            "作用量": d.get("作用量"), "出箱阈值": d.get("出箱阈值"),
                            "拍": int(d.get("拍", 0) or 0)}
        if str(d.get("实验ID") or ""):
            self._负值实验IDs.add(str(d.get("实验ID")))
        self._账版 += 1
        self._读缓存.clear()

    def 记录实验出箱(self, 文, event_id, 作用量, 出箱阈值, 实验ID, 记=True):
        with self._锁:
            行 = {"类": "址箱实验出箱", "文": str(文 or ""), "event_id": str(event_id or ""),
                  "作用量": float(作用量), "出箱阈值": float(出箱阈值),
                  "实验ID": str(实验ID), "拍": int(self.宿主.机.拍), "时": int(time.time()),
                  "账层": "醒后址箱实验过滤态", "核心正训": False}
            if 记:
                with open(self.日志, "a", encoding="utf-8") as f:
                    f.write(json.dumps(行, ensure_ascii=False) + "\n")
                    f.flush()
                self.已写行数 += 1
            self._应用实验出箱(行)
            if 记 and self._该快照():
                self._写快照()
            return dict(行)

    def _应用思考过程(self, d):
        """把外挂程序的浮点数串贴到原事件；不求值、不推拍、不改权。"""
        event_id = str(d.get("event_id") or "")
        self._补文断()
        目标 = self.事件断.get(event_id)
        if 目标 is None:
            raise ValueError("思考过程目标事件不存在：%s" % event_id)
        段 = _规思考段(getattr(目标, "思考过程段", None) or [])
        新 = _规思考段([{"来源": d.get("来源") or "外挂程序浮点数串",
                         "数串": d.get("思考过程"), "拍": d.get("拍")}])[0]
        if not any(x == 新 for x in 段):
            段.append(新)
        _贴事件关系(目标, {"思考过程段": 段})
        self._登记思考断言(目标)
        self._账版 += 1
        self._读缓存.clear()
        return {"event_id": event_id, "文": str(getattr(目标, "文", "") or ""),
                "思考过程": copy.deepcopy(getattr(目标, "思考过程", [])),
                "思考过程段": copy.deepcopy(getattr(目标, "思考过程段", []))}

    def 记录思考过程(self, 文, 数串, 来源="外挂程序浮点数串", event_id=None, 记=True):
        """数串挂在触发事件旁；它不是新事件、答案、维值或差分得到。"""
        数串 = _规思考数串(数串)
        with self._锁:
            候选 = [a for a in self.取断言(文)
                    if str(getattr(a, "态", "活") or "活") == "活"
                    and (not event_id or self.宿主.事件ID(a) == str(event_id))]
            if not 候选:
                raise ValueError("思考过程必须挂在现存活事件上")
            目标 = 候选[-1]
            行 = {"类": "思考过程", "文": str(getattr(目标, "文", "") or ""),
                  "event_id": self.宿主.事件ID(目标), "思考过程": 数串,
                  "来源": str(来源 or "外挂程序浮点数串"),
                  "拍": int(self.宿主.机.拍), "时": int(time.time())}
            现段 = _规思考段(getattr(目标, "思考过程段", None) or [])
            新段 = _规思考段([{"来源": 行["来源"], "数串": 数串, "拍": 行["拍"]}])[0]
            if any(x == 新段 for x in 现段):
                行["调用"] = True
                return 行
            if 记:
                with open(self.日志, "a", encoding="utf-8") as f:
                    f.write(json.dumps(行, ensure_ascii=False) + "\n")
                    f.flush()
                self.已写行数 += 1
            self._应用思考过程(行)
            if 记 and self._该快照():
                self._写快照()
            行["思考过程段"] = copy.deepcopy(getattr(目标, "思考过程段", []))
            return 行

    def _登记思考断言(self, a):
        """把一条断言的数串增量挂进倒排；不写第二份事件账。"""
        event_id = self.宿主.事件ID(a)
        for 段 in _规思考段(getattr(a, "思考过程段", None) or []):
            数串 = 段["数串"]
            for 位, 值 in enumerate(数串):
                self._思考倒排.setdefault((len(数串), 位, 值), set()).add(event_id)

    def _重建思考索引(self):
        """起机时从当前断言重建一次；日志仍是正本，索引丢失不影响权与历史。"""
        self._思考倒排 = {}
        for a in self.宿主.缓:
            self._登记思考断言(a)
        self._思考索引重建数 += 1

    def 思考过程激活(self, 数串):
        """同长逐坐标查当前值及左右各一个 ULP 地址，再对少量候选精确复核。"""
        问 = _规思考数串(数串)
        出 = []
        键读 = 0
        with self._锁:
            self._补文断()
            候选 = None
            for 位, 值 in enumerate(问):
                地址 = (值, math.nextafter(值, -math.inf), math.nextafter(值, math.inf))
                本层 = set()
                for 近 in 地址:
                    键读 += 1
                    本层 |= self._思考倒排.get((len(问), 位, 近), set())
                候选 = 本层 if 候选 is None else (候选 & 本层)
                if not 候选:
                    break
            候选 = 候选 or set()
            检查活 = 0
            for event_id in sorted(候选):
                a = self.事件断.get(event_id)
                if a is None or str(getattr(a, "态", "活") or "活") != "活":
                    continue
                检查活 += 1
                for 段 in _规思考段(getattr(a, "思考过程段", None) or []):
                    旧 = 段["数串"]
                    if len(旧) != len(问):
                        continue
                    if not all(abs(x - y) <= max(math.ulp(x), math.ulp(y))
                               for x, y in zip(问, 旧)):
                        continue
                    出.append({"event_id": event_id, "文": str(getattr(a, "文", "") or ""),
                               "题": str(getattr(a, "题", "") or ""), "源": str(getattr(a, "源", "") or ""),
                               "当前浮点权": float(getattr(a, "权", 0.0) or 0.0),
                               "激活数串": [v * float(getattr(a, "权", 0.0) or 0.0) for v in 旧],
                               "拍": int(getattr(a, "生", 0) or 0),
                               "匹配来源": 段["来源"], "匹配数串": copy.deepcopy(旧)})
        出.sort(key=lambda x: (x["拍"], x["event_id"], x["匹配来源"]))
        return {"状态": "READY" if 出 else "空", "激活": 出,
                "扫描活事件数": 检查活, "倒排候选事件数": len(候选),
                "索引键读取": 键读, "索引地址数": len(self._思考倒排),
                "索引重建数": self._思考索引重建数, "全扫": False,
                "搜索路径": "同长数串→逐坐标ULP倒排→候选交集→原活事件复核",
                "相近口径": "同长；逐项差不超过两数ULP较大值；无固定topN"}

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
        """判据 CZ2：同题内 逐维占优 → 旧断言置 态=覆盖（覆盖由差分比较裁，不设固定权门）。

        旧码的「达权1」在纯新版失效：这里的权是本轮 token 占比，同一轮各条加起来才是 1，
        任何一条都 < 1，那道门等于让覆盖永远不发生——固定单位不适用于占比权，故撤销。
        死锁/契约/命名三类身份不覆盖、也不去覆盖别人。实时与起机重放走同一函数，
        所以覆盖不写日志也能重放出来。
        """
        文 = str(d.get("文") or "")
        题 = str(d.get("题") or 自动题(文))
        权 = float(d.get("权", 1.0))
        源 = str(d.get("源") or "真人")
        维 = _规维(d.get("维"))
        if _是锁(源, 题):
            return []
        覆 = []
        比较 = []
        self._补文断()
        for a in list(self.题断.get(题, [])):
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
                self._登记思考断言(a)
        self._对齐可调([x["文"] for x in 批])   # 判据 DQ2：整批一次对齐，不逐条扫全账
        return {"拍": int(self.宿主.机.拍)}

    def _记索引(self, 行, 计总数=True, 日志序=None):
        文 = str(行.get("文") or "")
        if not 文.strip():
            return
        旧 = self.索引.get(文)
        压缩ID = str(行.get("压缩ID") or "").strip()
        if 压缩ID:
            self.压缩事件[压缩ID] = copy.deepcopy(dict(行))
        对 = set(self.宿主.对(文))
        分 = set(self.宿主.分子(文))
        # 每个日志事件各有位置；同文同拍的并列事件也不在事件史里合并。
        日志序 = int(日志序 if 日志序 is not None else self.已写行数)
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
                   "链", "父文", "关系", "证据", "原件", "差分得到", "差分得到来源", "E8借路",
                   "数值式", "数值结果", "数值动作", "思考过程", "思考过程段", "压缩ID")
                  if 行.get(k) is not None}
        事件签 = hashlib.sha256(json.dumps(
            {"日志序": 日志序, "原事件": 原事件}, ensure_ascii=False,
            sort_keys=True, default=str).encode("utf-8")).hexdigest()
        if 事件签 not in self._事件签含:
            记 = {"事件签": 事件签, "拍": 踩, "得到": 得到,
                  "得到来源": str(行.get("差分得到来源") or
                                 ("事件显式差分得到" if 得到 is not None else "未显式给")),
                  "E8借路": copy.deepcopy(行.get("E8借路")) if isinstance(行.get("E8借路"), dict) else None,
                  "原事件": copy.deepcopy(原事件)}
            self._事件签含.add(事件签)
            self.事件史.append(记)
            self.事件史含.setdefault(文, []).append(记)
        for k in 对:
            self.踩拍[k] = 踩
            史 = self.边踩史.setdefault(k, [])
            # 同一条日志被重复索引时幂等；同拍的不同原事件仍并列保留，读数时再相加。
            签集 = self._签集.setdefault(k, set())
            if 事件签 not in 签集:
                签集.add(事件签)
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
        if _是锁(行.get("源"), 题k or 自动题(文)):
            self.锁文.add(文)      # 判据 CZ2：锁文进小表，工具闸不扫全账
        # 判据 EA：维末值——这一行带了哪些维，就把它们的最新值记下来供下一次借路。
        for _k, _v in (行.get("维") or {}).items():
            try:
                self.维末[str(_k)] = (float(_v), int(行.get("拍") or 0), 文)
            except (TypeError, ValueError):
                continue
        if 题k.startswith("职衔:") and "＝" in 文:
            对象 = 题k[3:]
            式子 = 文.split("＝", 1)[1]
            self.职衔表[对象] = {"对象": 对象, "式子": 式子, "分": 结构分(式子),
                                "授": int(行.get("时") or 0), "源": str(行.get("源") or "")}
        if 行.get("场域"):
            self.场域表[文] = copy.deepcopy(行.get("场域"))    # 场域集合是视图：随日志重建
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
    def _重算可调(self):
        """整体重建「可调取文表」：只在缓的构成被引擎改过（睡窗修剪、混合体生成）时做。"""
        表 = {}
        for a in self.宿主.缓:
            if str(getattr(a, "态", "活") or "活") != "活":
                continue
            文 = str(getattr(a, "文", "") or "")
            if 文.strip():
                表[文] = 耗量(文)
        self._可调 = 表
        self._可调数 = sum(表.values())
        self._可调长 = len(self.宿主.缓)

    def _对齐可调(self, 新手=None, 有覆盖=False):
        """判据 DQ2：可调文表按增量对齐，不每事件扫全账。

        缓长正好按新增条数增长（最常见的一条事件、一批并列式）就只补新增那几条；
        被覆盖（态变了但缓长不变）、修剪或混合体生成（缓长对不上）时才整体重建一次。
        """
        新手们 = [str(x or "") for x in (新手 if isinstance(新手, (list, tuple)) else [新手])
                  if str(x or "").strip()]
        if 有覆盖 or self._可调长 < 0 or len(self.宿主.缓) != self._可调长 + len(新手们):
            self._重算可调()
            return
        变 = False
        for 文 in 新手们:
            if 文 not in self._可调:
                self._可调[文] = 耗量(文)
                self._可调数 += self._可调[文]
                变 = True
        self._可调长 = len(self.宿主.缓)
        if 变:
            self._可调数 = sum(self._可调.values())

    def 可调token(self, 加文=None):
        """此刻能被同时调取的事件 token 总量（同一文只算一次，被覆盖的不算）。

        `加文` 用于入流前先把本条自己算进去：还没进账的事件，也是这一次可调取的一份。
        账里活文按增量表维护：逐事件 O(1)，只有修剪／混合体／覆盖之后才重建一次。
        """
        with self._锁:
            if self._可调长 < 0 or len(self.宿主.缓) != self._可调长:
                self._重算可调()
            总 = self._可调数
            if 加文 is not None:
                加文 = str(加文).strip()
                if 加文 and 加文 not in self._可调:
                    总 += 耗量(加文)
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
            直接 = [a for a in self.取题断言(str(题))
                    if str(getattr(a, "态", "活") or "活") == "活"]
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

    # ---------- 唯一写入口 ----------
    耗token = staticmethod(耗token)       # 只归真 token；UNKNOWN 会抛出，不回落字符数
    耗量 = staticmethod(耗量)             # 显式计量入口，口径随日志落账
    耗量批量 = staticmethod(耗量批量)
    计量状态 = staticmethod(token计量状态)
    计量账 = staticmethod(_计量账)
    自动题 = staticmethod(自动题)
    sha16 = staticmethod(sha16)

    def 入流(self, 文, 源="真人", 权=None, 维=None, 题=None, 极=1, 记=True, 事件类=None,
             链=None, 父文="", 根=False, 关系="", 检索词="", 证据=None, 原件=None,
             计量账=None, 差分得到=None, 差分得到来源=None, E8借路=None,
             数值式=None, 数值结果=None, 数值动作=None, 压缩ID=None, 场域=None):
        """一条事件进账。权显式给的原样进（不截断）；不给＝按当次可调取总量现算。

        判据 DP：权是「调取 token 的百分比权限」= 本条 token ÷ 同时可调取的 token 总数。
        同批（入流批量/并列式/对话轮）由调用方算好每条占比后传权；
        单条没给权也不再写死 1：按账里此刻可调取的全部事件 token 现算（判据 DQ）。
        """
        文 = str(文 or "")
        if not 文.strip():
            raise ValueError("入流文本不能为空")
        父文 = str(父文 or "").strip()
        悬空父 = ""
        if 父文 and not self.取断言(父文):
            # 判据 ES：事件必入账——父钉找不到不拒收。原值留着、标悬空，
            # 挂不上不等于没发生；不因结构不全丢掉这次真实事件。
            悬空父, 父文 = 父文, ""
        压缩ID = str(压缩ID or "").strip()
        if 压缩ID:
            with self._锁:
                已压 = self.压缩事件.get(压缩ID)
                if 已压 is not None:
                    回 = copy.deepcopy(dict(已压))
                    回.update({"调用": True, "压缩幂等": True})
                    return 回
        自算权 = 权 is None
        权 = self.现权(文) if 自算权 else float(权)
        题k = str(题 or 自动题(文))
        类名 = str(事件类 or ("正极" if int(极) >= 0 else "负极"))
        # 每次调用都是一次新事件；相同文本、题、源、极性或维均不合并、不计数。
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
                                  "差分得到来源": 差分得到来源, "E8借路": E8借路,
                                  "数值式": 数值式, "数值结果": 数值结果, "数值动作": 数值动作,
                                  "压缩ID": 压缩ID}, 链=链))
        if 父文:
            行["父节点核验"] = {"状态": "PASS", "父文": 父文, "依据": "账内已有同文事件"}
        if 悬空父:
            # 父钉没挂上：事件照存，只把没挂上的原值记在案，不补造父节点。
            行["父节点核验"] = {"状态": "缺父", "父文": 悬空父, "依据": "账内没有同文事件；只标悬空，不拒收"}
        if 场域:
            行["场域"] = copy.deepcopy(场域)     # 一次进空间＝一个场域集合，随行存
        with self._锁:
            行["DNA"] = self.DNA评定(
                文, 维, 源=源,
                思考数串=((场域 or {}).get("思考数串") if isinstance(场域, dict) else None))
            行["刺激J"] = (lambda j: j if j is not None else "UNKNOWN")(
                self.事件J(行))
            行["码表"] = self.码表判定(文)
            # 判据 FK：事件事实＝「谁说了／发生了什么」，发生即真。
            # 它和「内容是否为真」是两层：本条入流，就证明这句话确实说过；
            # 内容真假另有工具／网页／材料去证，不许用后者否定前者。
            行["事件事实"] = {"已发生": True, "陈述": str(文 or ""),
                             "来源": str(源 or ""), "依据": "本条入流即发生，不需另证"}
            self._记维库(维, 入核=bool(行["DNA"].get("可入列")))
            self._入场域(行)
            r = self._一拍(行)
            行["拍"] = r["拍"] if r else int(self.宿主.机.拍)
            if r and r.get("覆盖"):
                行["覆盖"] = r["覆盖"]
            if 记:
                with open(self.日志, "a", encoding="utf-8") as f:
                    f.write(json.dumps(行, ensure_ascii=False) + "\n")
                    f.flush()   # 只 flush 到 OS：训练每拍一条，逐条 fsync 会把训练拖慢
                self.已写行数 += 1
            self._记索引(行, 日志序=self.已写行数)
            父权变 = self._外部关系权变(行, 记=记)
            if 父权变:
                行["父事件权变"] = 父权变
            if 记 and self._该快照():
                self._写快照()      # 快照的 日志行数/入流数 与已写入的行严格对齐
            return dict(行)

    def 记录数值式(self, 式, 动作="实践", 源="实验", 链=None, 父文="", 记=True):
        """把引用、反驳、询问、实践产生的数值式作为本回新刺激写入原事件流。"""
        原式, 结果 = 实算数值式(式)
        动作 = str(动作 or "").strip()
        元 = _规范数值元数据(原式, 结果, 动作)
        return self.入流(原式, 源=源, 维={"数值结果": 结果}, 题="数值式:" + sha16(原式),
                         极=1 if 结果 >= 0.0 else -1, 记=记, 链=链, 父文=父文,
                         关系="数值式" + 动作, 差分得到=结果,
                         差分得到来源="数值式实算:" + 动作, **元)

    def _载DNA律(self):
        """装载家语源式 03a：判定、核心入列、位阶压制。缺件即报，不静默跳过。"""
        if self._dna编译 is not None:
            return self._dna编译
        径 = os.path.join(os.path.dirname(os.path.abspath(self.一式.mod.__file__)),
                          "03a_DNA入列源式_v1.txt")
        律 = {}
        with open(径, encoding="utf-8") as f:
            for 行 in f:
                行 = 行.strip()
                if not 行.startswith("律 "):
                    continue
                段 = 行[2:].split("‖")
                律[段[0].strip()] = [s.strip() for s in 段[1:] if s.strip()]
        self._dna编译 = {n: self.宿主.编译(c) for n, c in 律.items()}
        return self._dna编译

    def _载核(self):
        if self.核 is not None:
            return self.核
        初 = {"版本": 0, "刻度": [], "位阶": {}, "已压版": 0, "存续": [], "取用序": []}
        try:
            if os.path.isfile(self.核账件):
                with open(self.核账件, encoding="utf-8") as f:
                    初.update(json.load(f) or {})
        except Exception:
            pass
        self.核 = self.一式.mod.Dot(初)
        return self.核

    def _存核账(self):
        os.makedirs(os.path.dirname(self.核账件), exist_ok=True)
        tmp = self.核账件 + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dict(self.核._d), f, ensure_ascii=False)
        os.replace(tmp, self.核账件)

    def 核位阶(self, 文):
        """在核里返回位阶（0＝最新最先取用）；不在核里返回 None。名字不参与。"""
        阶 = (self._载核().位阶 or {}).get(str(文 or ""))
        return None if 阶 is None else int(阶)

    def _载维库(self):
        if self.维库 is not None:
            return self.维库
        初 = {"条": {}, "核": {}, "深": {}, "浅": {}}
        try:
            if os.path.isfile(self.维库件):
                with open(self.维库件, encoding="utf-8") as f:
                    旧 = json.load(f) or {}
                for k in 初:
                    if isinstance(旧.get(k), dict):
                        初[k] = {str(a): int(b) for a, b in 旧[k].items()}
        except Exception:
            pass
        self.维库 = 初
        return self.维库

    def _存维库(self):
        os.makedirs(os.path.dirname(self.维库件), exist_ok=True)
        tmp = self.维库件 + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._载维库(), f, ensure_ascii=False)
        os.replace(tmp, self.维库件)

    def _记维库(self, 维, 入核=False):
        """判据 EY：每次真实事件把它的维记进库——库才是权重的载体，词不是。

        层按记忆自身的读数分：任一维达 1＝深；全不到 1＝浅；进核者另计一层。
        """
        库 = self._载维库()
        深 = any(v is not None and float(v) == 1.0
                 for v in (维 or {}).values() if isinstance(v, (int, float)))
        for k in (维 or {}):
            k = str(k)
            库["条"][k] = int(库["条"].get(k, 0)) + 1
            if 入核:
                库["核"][k] = int(库["核"].get(k, 0)) + 1
            # 核是最深的一层，不是与深浅并列：入核必同时计深。
            if 入核 or 深:
                库["深"][k] = int(库["深"].get(k, 0)) + 1
            else:
                库["浅"][k] = int(库["浅"].get(k, 0)) + 1
        self._存维库()

    def 调用谱(self, 维们, 系数=None):
        """判据 EY：一次检索＝一次调用。返回每一维调到了哪层多少条记忆。

        不合成相似度总分：字词没权，不能拿它当分；只报各层被调用的条数。
        `系数` 未裁时为 None，只报条数；给了才乘，仍不压成标量。
        """
        库 = self._载维库()
        谱 = {}
        for k in (维们 or {}):
            k = str(k)
            层 = {名: int(库[名].get(k, 0)) for 名 in ("核", "深", "浅")}
            层["条"] = int(库["条"].get(k, 0))
            if 系数 is not None:
                层["加权"] = round(float(系数) * 层["条"], 6)
            谱[k] = 层
        return 谱

    def _载词表(self):
        """判据 FD：码表＝家语正本词表（只读）。缺件＝UNKNOWN，不造一张假词表。"""
        if getattr(self, "_词表", None) is not None:
            return self._词表
        径 = os.path.join(os.path.dirname(os.path.abspath(self.一式.mod.__file__)),
                          "家语正本", "词表.txt")
        词 = []
        if os.path.isfile(径):
            with open(径, encoding="utf-8") as f:
                词 = [x.rstrip("\n") for x in f if x.strip()]
        self._词表 = 词
        return self._词表

    def _词长索引(self):
        """按首字索引、长度降序：最长匹配用，避免把长词切碎。"""
        if getattr(self, "_词索引", None) is not None:
            return self._词索引
        索 = {}
        for w in sorted(self._载词表(), key=len, reverse=True):
            if w:
                索.setdefault(w[0], []).append(w)
        self._词索引 = 索
        return 索

    def 码表判定(self, 文):
        """判据 FE：用真词表判「已知／生词」，并按三种情形分流。

        旧组合＝全是已知词；语义修正＝生字但都是表里已有的字（旧字新组合）；
        新指令＝出现表里没有的**字**，这才需要扩词——而扩不扩由照出器决定，不由我改表。
        """
        表 = self._载词表()
        if not 表:
            return {"状态": "UNKNOWN", "因": "本树没有 家语正本/词表.txt"}
        索 = self._词长索引()
        字集 = {ch for w in 表 for ch in w}
        跳 = set(" \t\r\n，。！？；：、（）「」『』《》…—,.!?;:()[]{}<>\"'")
        s, i, 已知, 生 = str(文 or ""), 0, [], []
        while i < len(s):
            if s[i] in 跳:          # 空白与标点不是词，也不算生词
                i += 1
                continue
            命中 = None
            for w in 索.get(s[i], ()):
                if s.startswith(w, i):
                    命中 = w
                    break
            if 命中:
                已知.append(命中)
                i += len(命中)
            else:
                生.append(s[i])
                i += 1
        if not s:
            分流 = "空"
        elif not 生:
            分流 = "旧组合"
        elif all(ch in 字集 for ch in 生):
            分流 = "语义修正"
        else:
            分流 = "新指令"
        return {"状态": "READY", "分流": 分流, "已知": 已知, "生词": 生,
                "已知数": len(已知), "生词数": len(生),
                "须扩词": 分流 == "新指令"}

    def 在词表(self, 词):
        """该词是不是码表里已有的词。空表（缺件）返回 UNKNOWN，不返回 False。"""
        表 = self._载词表()
        if not 表:
            return "UNKNOWN"
        return str(词) in set(表)

    def 词表指纹(self):
        """码表基线：词数、WL 字节、sha256。没有词表就 UNKNOWN，不填 0。"""
        表 = self._载词表()
        if not 表:
            return {"状态": "UNKNOWN", "因": "本树没有 家语正本/词表.txt"}
        return {"状态": "READY", "词数": len(表),
                "WL字节": sum(len(w.encode()) + 1 for w in 表) + 1,
                "sha256": hashlib.sha256(
                    "\n".join(表).encode("utf-8")).hexdigest()[:16]}

    def 层向量(self, 维):
        """判据 FB：一维在库里的分层调用向量（核／深／浅各多少条）。"""
        库 = self._载维库()
        return [int(库[n].get(str(维), 0)) for n in ("核", "深", "浅")]

    def 层距离(self, 维A, 维B):
        """判据 FB：记忆层之间的距离——比两维的分层调用向量，不比字面。

        返回值是「余弦＋距离(1−余弦)」；任一侧在库里全零 → UNKNOWN，
        不许当 0 距离（没有调用记录不等于完全一样）。
        """
        va, vb = self.层向量(维A), self.层向量(维B)
        na = math.sqrt(sum(x * x for x in va))
        nb = math.sqrt(sum(y * y for y in vb))
        if na == 0 or nb == 0:
            return {"余弦": "UNKNOWN", "距离": "UNKNOWN",
                    "因": "有一维在库里没有调用记录", "A": va, "B": vb}
        cos = sum(x * y for x, y in zip(va, vb)) / (na * nb)
        return {"余弦": round(cos, 6), "距离": round(1.0 - cos, 6), "A": va, "B": vb}

    def 抵达(self, 任务=None, 维们=None, 上限=5000):
        """判据 FB：页表与维库合流——**一次调用**同时回答「到哪一页」和「调到哪些记忆」。

        页表只给地址顺序（不删候选、不判谁胜）；调用谱只报各层被调用的条数
        （不合成相似度）。两者都不改谁的权。
        """
        任务 = str(任务 or "").strip()
        表 = self.任务页表
        if not 表 or str(表.get("任务") or "") != 任务:
            表 = self.排页表(任务)
        序 = list(表.get("页") or [])
        谱 = self.调用谱(维们 or {})
        文维 = {}
        for _a in (getattr(self.宿主, "缓", None) or []):
            文维[str(getattr(_a, "文", ""))] = getattr(_a, "维", None) or {}

        def 调用量(文):
            return sum(int((谱.get(str(k)) or {}).get("条", 0)) for k in (文维.get(文) or {}))

        读, 字 = [], 0
        for w in 序:
            if 读 and 字 + len(w) > int(上限):
                break
            读.append(w)
            字 += len(w)
        深集 = set(表.get("深") or [])
        return {"状态": "READY" if 序 else "UNKNOWN", "任务": 任务, "页数": len(序),
                "读页": 1 if 序 else 0, "页内序": 读, "字数": 字,
                "深页": sum(1 for w in 序 if w in 深集),
                "浅页": sum(1 for w in 序 if w not in 深集),
                "调用谱": 谱, "调用量前": sorted(读, key=lambda w: -调用量(w))[:5],
                "回退": not any(调用量(w) > 0 for w in 读), "全扫": False}

    def 事件J(self, 行):
        """判据 FA：外部刺激 J——显式 `差分得到` 优先，其次维表里的 外部／激发。

        都没有＝None（UNKNOWN）。**不填 0**：没刺激不等于零刺激。
        """
        差 = (行 or {}).get("差分得到")
        if 差 is not None:
            return float(差)
        维 = (行 or {}).get("维")
        if isinstance(维, dict):
            for k in ("外部", "激发"):
                if 维.get(k) is not None:
                    return float(维[k])
        return None

    def 系数占比(self, J们):
        """判据 FA：系数＝外部刺激占比，**不由人给数值**。

        本项系数 = J(本项) ÷ ΣJ(同拍)，与「权＝本条 token ÷ 同拍可调取总数」同构。
        J 缺项、或 ΣJ≤0 → 全项 UNKNOWN；不填 0、不默认 1、不平摊。
        """
        值 = [None if x is None else float(x) for x in (J们 or [])]
        if not 值:
            return {"系数": [], "ΣJ": 0.0, "状态": "UNKNOWN", "因": "无项"}
        总 = sum(x for x in 值 if x is not None)
        if any(x is None for x in 值):
            return {"系数": ["UNKNOWN"] * len(值), "ΣJ": 总,
                    "状态": "UNKNOWN", "因": "有项缺 J"}
        if 总 <= 0:
            return {"系数": ["UNKNOWN"] * len(值), "ΣJ": 总,
                    "状态": "UNKNOWN", "因": "ΣJ≤0，不平摊"}
        return {"系数": [round(x / 总, 6) for x in 值], "ΣJ": 总, "状态": "READY"}

    # ==== 场域（判据 FL）：一场结束才分解，不逐句调权 ====
    def _场域件(self):
        return os.path.join(self.根, "场域.jsonl")

    # 判据 FQ：字有结构身份——「我／你／他」是主语，「的得地和在是」是虚词。
    # 这不是给字赋权（字仍没权），是分身份：虚词不承载内容，主语标出「谁」。
    主语字 = frozenset("我你他她它您咱俺您")
    主语词 = ("我们", "你们", "他们", "她们", "咱们", "大家", "自己", "对方")
    虚字 = frozenset("的得地了着过和与及在是也都很就才又再还只把被给对从向往"
                     "这那个吧吗呢啊呀哦嘛么之所为其而且但因所以如果")
    虚词 = ("因为", "所以", "但是", "而且", "如果", "虽然", "然后", "以及", "或者", "不是")

    动作字 = frozenset("写改跑做看查删加算读取给要想说讲编译测试装启动停修")

    def 字类(self, 文):
        """把一段字按结构身份分组：主语／虚词／内容。只分组，不打分、不赋权。

        判据 FR：**动作句必有施事**——省略的主语就是「你」（祈使/对话默认），
        不许留空主语；只有不含动作的无主句（如「下雨了」）才记无主，不硬补。
        """
        文 = str(文 or "")
        主 = [w for w in self.主语词 if w in 文] + [c for c in 文 if c in self.主语字]
        虚 = [w for w in self.虚词 if w in 文] + [c for c in 文 if c in self.虚字]
        来源 = "显式"
        if not 主:
            if any(c in self.动作字 for c in 文):
                主, 来源 = ["你"], "省略（动作句默认主语＝你，不许留空）"
            else:
                来源 = "无主句（不含动作，不硬补）"
        占 = set("".join(主) + "".join(虚))
        内 = [c for c in 文 if c.strip() and c not in 占]
        return {"主语": 主, "主语来源": 来源, "虚词": 虚, "内容": 内}

    def _址箱档(self):
        """址箱暂存档：α 系数＋维度地址（总线写，这里只读）。"""
        return os.path.join(os.path.dirname(self.根), "输出", "α暂存.jsonl")

    def 址箱起点(self, 问):
        """判据 FO／FP：址箱是**维度节点**，节点最小到**单字**。

        两层匹配，整词优先：
          - 整词命中 → `层=整词`，命中的地址词算已分解段，只解待解段（可剪分解）；
          - 无整词命中 → 降到**单字**节点（`层=单字`），命中的字算已到位置，
            只作续解线索（不剪分解，避免常用字乱剪）。
        都没有才 `从头`。单字是节点，不给字赋权。
        """
        问 = str(问 or "")
        if not 问.strip():
            return {"从头": True, "层": None, "起点": [], "已解": [], "待解": [],
                    "字已解": [], "字待解": [], "结构": {"主语": [], "虚词": []},
                    "因": "空问"}
        字们 = [c for c in 问 if c.strip()]
        行们 = []
        try:
            径 = self._址箱档()
            if os.path.isfile(径):
                for line in open(径, encoding="utf-8"):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        d = json.loads(line)
                    except Exception:
                        continue
                    if d.get("维度地址"):
                        行们.append(d)
        except Exception:
            pass
        最佳, 最佳重 = None, 0
        for d in 行们:
            重 = sum(1 for a in d["维度地址"]
                     if str(a).strip() and str(a) in 问)
            if 重 > 最佳重:
                最佳, 最佳重 = d, 重
        if 最佳 is not None and 最佳重 > 0:
            地址 = [str(x) for x in 最佳["维度地址"] if str(x).strip()]
            已解 = [a for a in 地址 if a in 问]
            剩 = 问
            for a in sorted(已解, key=len, reverse=True):
                剩 = 剩.replace(a, " ", 1)
            待解 = [x for x in re.split(r"[\s,，。、；;:：()（）]+", 剩) if x.strip()]
            类 = self.字类(问)
            字已 = [c for c in 类["内容"] if any(c in a for a in 已解)]
            return {"从头": False, "层": "整词", "起点": 地址, "已解": 已解,
                    "待解": 待解, "字已解": 字已, "字待解": [c for c in 类["内容"] if c not in 字已],
                    "结构": {"主语": 类["主语"], "虚词": 类["虚词"]},
                    "问": str(最佳.get("问") or ""), "拍": 最佳.get("拍"),
                    "因": "从已到过的地址节点续解（整词）"}
        最佳字, 重字 = None, 0
        类 = self.字类(问)     # 只用内容字找节点：主语标「谁」、虚词不承载内容
        for d in 行们:
            串 = "".join(str(x) for x in d["维度地址"])
            重 = sum(1 for c in 类["内容"] if c in 串)
            if 重 > 重字:
                最佳字, 重字 = d, 重
        if 最佳字 is not None and 重字 > 0:
            串 = "".join(str(x) for x in 最佳字["维度地址"])
            字已 = [c for c in 类["内容"] if c in 串]
            return {"从头": False, "层": "单字",
                    "起点": [str(x) for x in 最佳字["维度地址"]],
                    "已解": [], "待解": [问.strip()],
                    "字已解": 字已, "字待解": [c for c in 类["内容"] if c not in 字已],
                    "结构": {"主语": 类["主语"], "虚词": 类["虚词"]},
                    "问": str(最佳字.get("问") or ""), "拍": 最佳字.get("拍"),
                    "因": "无整词命中，按单字节点续解（线索，不剪分解）"}
        类 = self.字类(问)
        return {"从头": True, "层": None, "起点": [], "已解": [], "待解": [问.strip()],
                "字已解": [], "字待解": 类["内容"],
                "结构": {"主语": 类["主语"], "虚词": 类["虚词"]},
                "因": "址箱没有任何内容字重叠"}

    def _入场域(self, 行):
        """判据 FM：小事件实时入账即入当前场域——场域是生长出来的，不是段末才建。"""
        场 = self.当前场域
        场["条数"] = int(场.get("条数") or 0) + 1
        if not 场.get("起"):
            场["起"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        场["维"] = sorted(set(场.get("维") or []) | set((行.get("维") or {}).keys()))
        源 = str(行.get("源") or "UNKNOWN")
        场["组条"][源] = int(场["组条"].get(源, 0)) + 1
        场["组J"].setdefault(源, []).append(self.事件J(行))
        场["行"].append({"文": str(行.get("文") or "")[:40], "源": 源})
        return 场

    def 当前场域系(self):
        """实时读数：组系数＝该组 ΣJ ÷ 当前场域 ΣJ；任一项缺 J → 全 UNKNOWN。"""
        场 = self.当前场域
        总J, 缺 = 0.0, False
        for js in (场.get("组J") or {}).values():
            for j in js:
                if j is None:
                    缺 = True
                else:
                    总J += float(j)
        系数 = {}
        for k, js in (场.get("组J") or {}).items():
            s, 坏 = 0.0, False
            for j in js:
                if j is None:
                    坏 = True
                else:
                    s += float(j)
            系数[k] = "UNKNOWN" if (坏 or 缺 or 总J <= 0) else round(s / 总J, 6)
        条 = int(场.get("条数") or 0)
        return {"条数": 条, "起": 场.get("起", ""),
                "维": list(场.get("维") or []), "组条": dict(场.get("组条") or {}),
                "组系数": 系数, "ΣJ": 总J,
                "调用谱": self.调用谱(list(场.get("维") or [])),
                # 判据 FN：场域是**录入缓存**（热），与址箱（读取缓存）分账，不许混用。
                "缓存": {"层": "热·录入", "在内存": 条,
                        "下沉": "结场 → 场域.jsonl → 慢压缩" if 条 else "（空场不占位）",
                        "不是": "址箱（那是读取缓存：α＋地址）"}}

    def 结场(self, 名=""):
        """停顿/换题时把当前场域定稿落档，并开新场；早先的小事件不再逐条重算。"""
        读数 = self.当前场域系()
        if 读数["条数"] <= 0:
            return {"空场": True, "压缩ID": None, "条数": 0}
        体 = {"版本": 1, "包": "场域压缩包", "名": str(名 or ""),
              "起": self.当前场域.get("起", ""),
              "时": time.strftime("%Y-%m-%dT%H:%M:%S"), "条数": 读数["条数"],
              "维": 读数["维"], "组系数": 读数["组系数"], "调用谱": 读数["调用谱"],
              "行": list(self.当前场域.get("行") or [])}
        体["压缩ID"] = "FLD-" + sha16(json.dumps(体, ensure_ascii=False,
                                                sort_keys=True, default=str))
        场 = dict(体, 来源=sorted((self.当前场域.get("组条") or {}).keys()),
                 无意识系数串="UNKNOWN", 说明="串的写法未裁，先留空；不许编编码",
                 已落库=True, 落库方式="结场即一次慢压缩：小事件整理成场域压缩包")
        场.pop("起", None)
        with open(self._场域件(), "a", encoding="utf-8") as f:
            f.write(json.dumps(场, ensure_ascii=False) + "\n")
        self.当前场域 = {"名": str(名 or ""), "起": "", "条数": 0,
                        "维": [], "组J": {}, "组条": {}, "行": []}
        return 场

    def 场域式子(self, 名=""):
        """判据 FS：分解**必须有输出**——把当前场域写成一行式子，不许算完就丢。

        形如：`写代码 ＞ 5*{用户} + 3*{实时}；ΣJ=8；无意识系数串=UNKNOWN`。
        系数取各组刺激 J 的实测量（不是占比、不是我编的数）；
        「法院临权」那一项口径未裁 → 写 UNKNOWN，不编 10。
        """
        组J = dict((self.当前场域 or {}).get("组J") or {})
        项, 总 = [], 0.0
        for g, v in 组J.items():
            列 = list(v) if isinstance(v, (list, tuple)) else [v]
            if any(x is None for x in 列) or not 列:
                项.append("UNKNOWN*{%s}" % g)
                continue
            v = sum(float(x) for x in 列)
            总 += v
            项.append("%g*{%s}" % (round(v, 4), g))
        条 = int((self.当前场域 or {}).get("条数") or 0)
        左 = str(名 or (self.当前场域 or {}).get("名") or "").strip() or "本次事件"
        if not 条:
            return {"式": "", "状态": "空场", "条数": 0, "文": ""}
        if any(x.startswith("UNKNOWN") for x in 项):
            式 = "%s ＞ %s；ΣJ=UNKNOWN；无意识系数串=UNKNOWN" % (左, " + ".join(项))
            状 = "UNKNOWN"
        else:
            式 = "%s ＞ %s；ΣJ=%g；无意识系数串=UNKNOWN" % (左, " + ".join(项) or "UNKNOWN", 总)
            状 = "READY"
        return {"式": 式, "左": 左, "项": 项, "ΣJ": (None if 状 == "UNKNOWN" else round(总, 6)),
                "串": "UNKNOWN", "法院临权项": "UNKNOWN（口径未裁，不编 10）",
                "条数": 条, "维": list((self.当前场域 or {}).get("维") or []),
                "状态": 状, "文": 式}

    def 场域分解(self, 行们, 名=""):
        """判据 FL：工作区／一段结束，把这一段当**一个场域**分解并落档。

        不是每句话各自调权：段内只跑快路（Ω 临时权），段末才做一次场域分解。
        输出：条数、维度并集、按 J 占比的分组系数（判据 FA）、调用谱（无意识系数）。
        无意识系数串的写法**未裁** → 记 `UNKNOWN`，不编编码。
        """
        行们 = [x for x in (行们 or []) if isinstance(x, dict)]
        维集, 组J = set(), {}
        for 行 in 行们:
            维集 |= set((行.get("维") or {}).keys())
            组J.setdefault(str(行.get("源") or "UNKNOWN"), []).append(self.事件J(行))
        # 组系数＝该组 ΣJ ÷ 全场 ΣJ（与「权＝本条÷同拍总数」同构）；任一项缺 J 或 ΣJ≤0 → 全 UNKNOWN。
        总J, 缺 = 0.0, False
        for js in 组J.values():
            for j in js:
                if j is None:
                    缺 = True
                else:
                    总J += float(j)
        系数 = {}
        for k, js in 组J.items():
            s, 坏 = 0.0, False
            for j in js:
                if j is None:
                    坏 = True
                else:
                    s += float(j)
            系数[k] = "UNKNOWN" if (坏 or 缺 or 总J <= 0) else round(s / 总J, 6)
        场 = {"名": str(名 or ""), "时": time.strftime("%Y-%m-%dT%H:%M:%S"),
              "条数": len(行们), "维": sorted(维集), "来源": sorted(组J),
              "组系数": 系数, "调用谱": self.调用谱(sorted(维集)),
              "无意识系数串": "UNKNOWN",
              "说明": "串的写法未裁，先留空；不许编编码",
              "临时权": [{"文": str(x.get("文") or "")[:40],
                          "权": float(x.get("当前浮点权") or 0.0)} for x in 行们],
              "已落库": False}
        with open(self._场域件(), "a", encoding="utf-8") as f:
            f.write(json.dumps(场, ensure_ascii=False) + "\n")
        return 场

    def 停顿落库(self, 场):
        """判据 FL：**只在停顿／间隔阶段**把临时赋权交出去入库。

        这一刻不直接改 W_mem——真入库走慢压缩队列；这里只报「去哪些临时权、交给谁」，
        所以它在快路里可安全调用，不会边聊边翻账。
        """
        场 = dict(场 or {})
        场["已落库"] = True
        return {"去临时权": 场.get("临时权") or [],
                "入权重库": "慢压缩队列（总线 _慢压缩）",
                "已落库": True, "条数": int(场.get("条数") or 0)}

    def 先干(self, 文们, 动作=None, 并发=4):
        """判据 FG：先干后序——**不在起跑前排谁重要**，边干边降序。

        敌人到眼前先开枪：谁先产出谁排前，顺序是执行的副产物，不是执行的前提。
        失败不吞：该条仍列在序里并标入 `失败`，不因为一处失败拖住整轮。
        """
        import concurrent.futures as cf
        import time as _t
        文们 = [w for w in (文们 or [])]
        if not 文们:
            return {"序": [], "耗时": 0.0, "失败": [], "并发": int(并发)}
        动作 = 动作 or (lambda w: None)
        起 = _t.time()
        完, 败 = [], []
        with cf.ThreadPoolExecutor(max_workers=max(1, int(并发))) as ex:
            未 = {ex.submit(动作, w): w for w in 文们}
            for f in cf.as_completed(未):
                w = 未[f]
                try:
                    f.result()
                    完.append(w)
                except Exception:
                    败.append(w)
                    完.append(w)
        return {"序": 完, "耗时": round(_t.time() - 起, 4),
                "失败": 败, "并发": int(并发)}

    def 核心序(self, 文们, 按距=None):
        """判据 EZ3／FB：核内先出、位阶小者先；给了 `按距`（任务维）再按层距离近者先。

        顺序：核内 → 位阶 → 层距离 → 原序。距离算不出（维缺失或库中全零）＝排最后，
        **不当 0**；核外仍整体排在核内之后。
        """
        文维 = {}
        for _a in (getattr(self.宿主, "缓", None) or []):
            文维[str(getattr(_a, "文", ""))] = getattr(_a, "维", None) or {}

        def 距(w):
            if not 按距:
                return 0.0
            维 = 文维.get(w) or {}
            ds = [float(d) for k in 维
                  for d in [self.层距离(按距, k).get("距离")] if isinstance(d, (int, float))]
            return min(ds) if ds else 9.99

        键们 = []
        for i, w in enumerate(文们 or []):
            阶 = self.核位阶(w)
            键们.append(((0, 阶, 距(w), i) if 阶 is not None else (1, 0, 距(w), i), w))
        键们.sort(key=lambda x: x[0])
        return [w for _, w in 键们]

    def _读日志行(self):
        行们 = []
        try:
            with open(self.日志, encoding="utf-8") as f:
                for 线 in f:
                    线 = 线.strip()
                    if 线:
                        try:
                            行们.append(json.loads(线))
                        except Exception:
                            pass
        except FileNotFoundError:
            pass
        return 行们

    def 核重放(self, 行们=None, 校验=True):
        """判据 EZ4：核账丢了也能从唯一日志重建；校验逐行比 `DNA.可入列`。"""
        行们 = self._读日志行() if 行们 is None else list(行们)
        self.核 = self.一式.mod.Dot(
            {"版本": 0, "刻度": [], "位阶": {}, "已压版": 0, "存续": [], "取用序": []})
        入列, 不一致 = 0, []
        for i, 行 in enumerate(行们):
            场域 = 行.get("场域")
            学 = 场域.get("思考数串") if isinstance(场域, dict) else None
            现 = self.DNA评定(行.get("文"), 行.get("维"), 源=行.get("源"), 思考数串=学)
            if 现["可入列"]:
                入列 += 1
            记的 = 行.get("DNA") or {}
            if 校验 and "可入列" in 记的 and bool(记的["可入列"]) != bool(现["可入列"]):
                不一致.append({"序": i, "文": 行.get("文"),
                              "记": bool(记的["可入列"]), "重放": bool(现["可入列"])})
        self._存核账()
        return {"行数": len(行们), "入列": 入列, "不一致": 不一致,
                "核心版本": int(self.核.版本)}

    def DNA评定(self, 文, 维=None, 源="", 思考数串=None):
        """判据 EZ：每条真实事件入账前都过一次 DNA 位阶评定（家语律执行）。

        返回只读结论；可入列者才推进核心版本与位阶，核心落 核账.json。
        异常不外抛——入流的唯一拒收点仍是空串（判据 ES）。
        """
        try:
            编译 = self._载DNA律()
            核 = self._载核()
            得数 = []
            if isinstance(维, dict):
                得数 = [None if v is None else float(v) for v in 维.values()]
            elif isinstance(维, (list, tuple)):
                得数 = [None if v is None else float(v) for v in 维]
            入 = self.一式.mod.Dot({"文": str(文 or ""), "得数": 得数,
                                    "思考数串": 思考数串, "来源": str(源 or ""), "判词": ""})
            ns = {"入": 入, "核": 核, "供": self.一式.mod.Dot({}),
                  "库": self._载维库(), "机": self.宿主.机}
            self.宿主.跑律("DNA入列判定", 编译["DNA入列判定"], ns)
            if 入.可入列:
                self.宿主.跑律("DNA核心入列", 编译["DNA核心入列"], ns)
                self.宿主.跑律("核心位阶压制", 编译["核心位阶压制"], ns)
                self._存核账()
            return {"可入列": bool(入.可入列), "因": str(入.入列因),
                    "维数": len(得数), "多维全1": bool(入.多维全1),
                    "有κ": bool(入.有κ), "核心版本": int(核.版本)}
        except Exception as e:
            return {"可入列": False, "因": "UNKNOWN", "错误": str(e)[:160]}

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
            新行们 = 行们
            for 行 in 新行们:
                行["调用"] = False
                行["并列入流"] = True
            r = self._一拍多(新行们)
            for 行 in 新行们:
                行["拍"] = r["拍"]
                with open(self.日志, "a", encoding="utf-8") as f:
                    f.write(json.dumps(行, ensure_ascii=False) + "\n")
                    f.flush()
                self.已写行数 += 1
                self._记索引(行, 日志序=self.已写行数)
            # 判据 FM：小事件一入账即进当前场域——并列式同拍多条也逐条入场。
            for 行 in 新行们:
                self._入场域(行)
            权变们 = []
            for 行 in 新行们:
                变 = self._外部关系权变(行)
                if 变:
                    行["父事件权变"] = 变
                    权变们.extend(变)
            if self._该快照():
                self._写快照()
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
        try:
            控制 = 差分控制(尺)
        except ValueError as e:
            基["原因"] = str(e)
            return 基
        基["控制"] = copy.deepcopy(控制)
        口径 = 控制["期待口径"]
        基["期待口径"] = 口径
        if 口径 != "上一回暂时得数":
            基["原因"] = "纯局部新版没有EMA／旧权对照；期待口径UNKNOWN：" + 口径
            return 基
        if str(尺.get("扣形") or "") != "线性实验":
            基["原因"] = "扣形不是已显式选择的线性实验"
            return 基
        try:
            初始期待 = float(尺.get("初始期待", 0.0) or 0.0)
            α = None
        except (TypeError, ValueError):
            基["原因"] = "初始期待不是数值"
            return 基
        if not math.isfinite(初始期待):
            基["原因"] = "初始期待必须为有限数"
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
            扣 = 线性重复扣(次, True, "线性实验", 控制["扣上界"])
            暂时 = 差 + 扣
            新期待 = 暂时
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
                "控制": copy.deepcopy(控制), "扣上界": 控制["扣上界"],
                "扣上界状态": 控制["扣上界状态"], "扣行为": 控制["扣行为"],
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
        try:
            控制 = 差分控制(尺)
        except ValueError as e:
            基["原因"] = str(e)
            return 基
        基["控制"] = copy.deepcopy(控制)
        口径 = 控制["期待口径"]
        if 口径 != "上一回暂时得数":
            基["原因"] = "纯局部新版没有EMA／旧权对照；期待口径UNKNOWN：" + 口径
            return 基
        if str(尺.get("扣形") or "") != "线性实验":
            基["原因"] = "扣形不是已显式选择的线性实验"
            return 基
        try:
            初始 = float(尺.get("初始期待", 0.0) or 0.0)
            α = None
        except (TypeError, ValueError):
            基["原因"] = "初始期待不是数值"
            return 基
        if not math.isfinite(初始):
            基["原因"] = "初始期待必须为有限数"
            return 基
        with self._锁:
            史 = [copy.deepcopy(x) for x in self.事件史含.get(文, [])
                  if 源 is None or str((x.get("原事件") or {}).get("源") or "") == str(源)]
        基["读取路径"] = "文→事件史倒排；不遍历全事件史"
        基["读取事件数"] = len(史)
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
            扣 = 线性重复扣(次, True, "线性实验", 控制["扣上界"])
            暂时 = 差 + 扣
            新期待 = 暂时
            明细.append({"拍": 拍, "次数": 次, "得到": 得到,
                         "得到来源": [str(x.get("得到来源") or "") for x in 组],
                         "期待": 期待, "差": 差, "扣": 扣, "暂时得数": 暂时,
                         "新期待": 新期待, "α": α,
                         "事件签": [str(x.get("事件签") or "") for x in 组]})
        基.update({"状态": "READY", "期待口径": 口径, "初始期待": 初始,
                   "扣形": "线性实验", "α": α, "明细": 明细,
                   "控制": copy.deepcopy(控制), "扣上界": 控制["扣上界"],
                   "扣上界状态": 控制["扣上界状态"], "扣行为": 控制["扣行为"],
                   "最近暂时得数": float(明细[-1]["暂时得数"]),
                   "最近拍": int(明细[-1]["拍"]), "原因": ""})
        return 基

    def E8借路(self, 文, 尺=_差分参数省略, 点亮集=None):
        """只在本轮已点亮集内借前例；未传集合时先走局部倒排点亮，不作全索引联想。

        候选集合只由共享分子对／共享分子决定，不设 topN 或相似阈值；旧最强对权
        既不决定借入数，也不参与借路和。系统自产答、梦、凝练和差分尺状态不作前例。
        """
        尺 = _解析差分尺(尺)
        文 = str(文 or "")
        痕 = {"状态": "UNKNOWN", "新事": 文, "得到": None,
              "比较": "本轮点亮集内的共享分子对＋共享分子；无固定topN/阈值",
              "前例": [], "排除": [], "借来系数": [], "相加总和": None,
              "来源事件不变": None, "旧权参与系数": False, "原因": ""}
        if not isinstance(尺, dict) or not bool(尺.get("E8借路", True)):
            痕["原因"] = "E8借路未启用或差分尺已显式关闭"
            return 痕
        允许源 = tuple(str(x) for x in (尺.get("E8前例源") or
                                      ("真人", "真", "榜样", "课本", "实验")))
        if 点亮集 is None:
            候选, 搜索 = self.局部候选(文)
        else:
            候选, 搜索 = self.局部候选(文, 点亮文=[
                str(x.get("文") or "") if isinstance(x, dict) else str(x)
                for x in (点亮集 or [])])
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

    def 联想边读数(self, 对键):
        """只读既有联想边；查询不得顺手造键。"""
        对键 = str(对键 or "")
        with self._锁:
            if 对键 not in self.宿主.W:
                return {"状态": "UNKNOWN", "对键": 对键, "权": None, "原因": "既有W中没有这条边"}
            return {"状态": "READY", "对键": 对键, "权": float(self.宿主.W[对键].权),
                    "读取路径": "对键→W直达；不扫全账"}

    def 址箱取样(self, 文, 点亮集=None):
        """按当前W_mem从址箱投影或本轮局部点亮集取样；实验出箱项不得复活。

        这不是默认问答的新主链，而是负值实验的公开前后对照口。只有全部当前权非负、
        总和为正才给占比和首选；否则UNKNOWN，不用max(权,ε)或softmax伪造取样。
        """
        文 = str(文 or "")
        箱 = self.宿主.址箱 or {}
        出ids = set(str(x) for x in (箱.get("实验出箱") or []))
        出文 = set(str(x) for x in (箱.get("实验出箱文") or []))
        出 = {"状态": "UNKNOWN", "问": 文, "址箱在场": bool(箱.get("在场")),
              "址箱命中": False, "候选": [], "排除": [], "首选": None,
              "总和": None, "全扫": False, "搜索路径": ""}
        投 = self.投影(文) if 箱.get("在场") else {"命中": False}
        出["址箱命中"] = bool(投.get("命中"))
        if 投.get("命中"):
            候选 = [{"文": x.get("文"), "event_id": x.get("event_id"),
                      "源": x.get("源")} for x in (投.get("原记忆") or [])]
            搜索 = {"扫描数": 投.get("扫描数", 0), "全扫": False}
            出["搜索路径"] = "当前址箱→原事件→实验出箱过滤→当前W_mem取样"
        else:
            候选, 搜索 = self.局部候选(文, 点亮集=点亮集) if 点亮集 is not None else self.局部候选(文)
            出["搜索路径"] = "局部倒排点亮集→实验出箱过滤→当前W_mem取样；址箱未命中"
        出["搜索"] = 搜索
        self._补文断()
        见过 = set()
        for c in 候选:
            文c = str(c.get("文") or "")
            if not 文c or 文c in 见过:
                continue
            见过.add(文c)
            原id = str(c.get("event_id") or "")
            活 = [a for a in self.取断言(文c) if str(getattr(a, "态", "活") or "活") == "活"]
            if not 活:
                出["排除"].append({"文": 文c, "原因": "没有当前活断言"})
                continue
            a = 活[-1]
            event_id = self.宿主.事件ID(a)
            if 文c in 出文 or event_id in 出ids or 原id in 出ids:
                出["排除"].append({"文": 文c, "event_id": event_id, "原因": "负值实验出箱"})
                continue
            出["候选"].append({"文": 文c, "event_id": event_id,
                                "源": str(getattr(a, "源", "") or ""),
                                "当前浮点权": float(getattr(a, "权", 0.0) or 0.0)})
        出["候选"].sort(key=lambda x: (-x["当前浮点权"], x["文"]))
        值 = [x["当前浮点权"] for x in 出["候选"]]
        总 = sum(值)
        出["总和"] = 总
        if 值 and all(math.isfinite(x) and x >= 0.0 for x in 值) and math.isfinite(总) and 总 > 0.0:
            for x in 出["候选"]:
                x["取样占比"] = x["当前浮点权"] / 总
            出["状态"] = "READY"
            出["首选"] = 出["候选"][0]["文"]
        else:
            出["原因"] = "候选为空、存在负权或权总和不为正；取样与占比UNKNOWN"
        return 出

    def 应用负值实验(self, 文, 尺=_差分参数省略, 源=None):
        """负值→自身权／同类权／共享联想边／址箱出箱与转向；默认关，参数不齐不写。

        增量统一为 `作用量×调用方显式系数`。作用量只能选最近重复扣或最近暂时得数；
        这里不采用罗吉克演示数值，也不宣称任何系数已获TA裁定。每次实验以原事件、
        次数、作用量和完整参数生成幂等号，所有变化追加到唯一日志并可全量重放。
        """
        尺 = _解析差分尺(尺)
        文 = str(文 or "")
        基 = {"状态": "UNKNOWN", "文": 文, "默认关": True, "触发": False,
              "自身权变": None, "同类权变": [], "联想边权变": [], "址箱出箱": False,
              "取样前": None, "取样后": None, "转向": None, "原因": ""}
        try:
            实验 = _负值实验参数(尺)
            差分控制(尺)
        except ValueError as e:
            基["原因"] = str(e)
            return 基
        if not 实验.get("开启"):
            基.update({"状态": "OFF", "原因": "负值实验默认关；未读数、未写权、未改址箱"})
            return 基
        基["实验参数"] = copy.deepcopy(实验)
        读 = self.事件差分读数(文, 尺, 源=源)
        基["差分读数"] = 读
        if 读.get("状态") != "READY":
            基["原因"] = "差分读数UNKNOWN，拒绝权变：" + str(读.get("原因") or "")
            return 基
        末 = 读["明细"][-1]
        作用量 = float(末["扣"] if 实验["作用量"] == "重复扣" else 末["暂时得数"])
        基["作用量"] = 作用量
        基["次数"] = int(末["次数"])
        if 实验.get("取样问"):
            基["取样前"] = self.址箱取样(实验["取样问"])
        if not math.isfinite(作用量):
            基["原因"] = "负值实验作用量不是有限数"
            return 基
        if 作用量 >= 0.0:
            基.update({"状态": "READY", "原因": "作用量非负，本回不触发负值权变"})
            return 基
        with self._锁:
            现行 = [a for a in self.取断言(文)
                    if str(getattr(a, "态", "活") or "活") == "活"
                    and (源 is None or str(getattr(a, "源", "") or "") == str(源))]
            if not 现行:
                基["原因"] = "负值实验找不到当前活目标事件"
                return 基
            目标 = 现行[-1]
            目标id = self.宿主.事件ID(目标)
            实验ID = "NEG-" + sha16(json.dumps(
                {"event_id": 目标id, "次数": 基["次数"], "作用量": 作用量, "实验": 实验},
                ensure_ascii=False, sort_keys=True, default=str))
            基["实验ID"] = 实验ID
            if 实验ID in self._负值实验IDs:
                基.update({"状态": "READY", "触发": True, "幂等跳过": True,
                           "原因": "同一事件同一回同一参数已执行，不重复扣权"})
                return 基
            前读 = self.读当前(文)
            同类, 搜索 = self.局部候选(文)
            允许源 = {"真人", "真", "榜样", "课本", "实验"}
            同类计划 = []
            # 自身既有对边与同类共享对边都按显式边系数变化；只有一个共享分子时没有共享对边可伪造。
            边键 = set(self.宿主.对(文))
            for c in 同类:
                文c = str(c.get("文") or "")
                if not 文c or 文c == 文 or str(c.get("源") or "") not in 允许源:
                    continue
                活c = [a for a in self.取断言(文c)
                       if str(getattr(a, "态", "活") or "活") == "活"]
                if not 活c:
                    continue
                a = 活c[-1]
                增量 = 作用量 * 实验["同类权系数"]
                后 = float(getattr(a, "权", 0.0) or 0.0) + 增量
                if not math.isfinite(增量) or not math.isfinite(后):
                    基["原因"] = "同类权变会产生非有限数；整回拒绝"
                    return 基
                同类计划.append({"文": 文c, "event_id": self.宿主.事件ID(a),
                                  "前权": float(getattr(a, "权", 0.0) or 0.0),
                                  "增量": 增量, "后权": 后,
                                  "共享分子键": list(c.get("共享分子键") or []),
                                  "共享对键": list(c.get("共享对键") or [])})
                边键 |= set(c.get("共享对键") or [])
            自身增量 = 作用量 * 实验["自身权系数"]
            自身后 = float(getattr(目标, "权", 0.0) or 0.0) + 自身增量
            边计划 = []
            for k in sorted(边键):
                if k not in self.宿主.W:
                    基["原因"] = "共享联想边不存在，整回拒绝：" + k
                    return 基
                增量 = 作用量 * 实验["联想边系数"]
                前 = float(self.宿主.W[k].权)
                if not math.isfinite(增量) or not math.isfinite(前 + 增量):
                    基["原因"] = "联想边权变会产生非有限数；整回拒绝"
                    return 基
                边计划.append({"对键": k, "前权": 前, "增量": 增量, "后权": 前 + 增量})
            if not math.isfinite(自身增量) or not math.isfinite(自身后):
                基["原因"] = "自身权变会产生非有限数；整回拒绝"
                return 基
            出箱 = bool(作用量 <= 实验["出箱阈值"])
            说明 = {"口径": "增量=作用量×显式系数；出箱=作用量≤显式阈值",
                    "系数裁定": "UNKNOWN；调用方实验值，不是TA已裁公式",
                    "来源事件": 文, "来源event_id": 目标id, "次数": 基["次数"],
                    "作用量": 作用量, "实验": copy.deepcopy(实验)}
            # 所有参数和目标先验算，再开始追加日志；不在缺参数时写半套实验。
            基["自身权变"] = self.权变(
                文, 自身增量, 来源事件=文, 关系="负值实验自身回写",
                证据=[目标id, "负值实验默认关；本回显式开启"], 实验ID=实验ID, 实验=说明)
            for p in 同类计划:
                基["同类权变"].append(self.权变(
                    p["文"], p["增量"], 来源事件=文, 关系="负值实验共享分子同类传导",
                    证据=[目标id] + p["共享分子键"], 实验ID=实验ID, 实验=说明))
            for p in 边计划:
                基["联想边权变"].append(self.边权变(
                    p["对键"], p["增量"], 来源事件=文, 实验ID=实验ID, 实验=说明))
            if 出箱:
                基["址箱出箱"] = self.记录实验出箱(
                    文, 目标id, 作用量, 实验["出箱阈值"], 实验ID)
            后读 = self.读当前(文)
            基["读W前"] = {"当前浮点权": 前读.get("当前浮点权"), "W_mem断言权": 前读.get("W_mem断言权")}
            基["读W后"] = {"当前浮点权": 后读.get("当前浮点权"), "W_mem断言权": 后读.get("W_mem断言权")}
            基["同类搜索"] = 搜索
            基["触发"] = True
            基["状态"] = "READY"
            基["原因"] = ""
        if 实验.get("取样问"):
            基["取样后"] = self.址箱取样(实验["取样问"])
            前首 = (基["取样前"] or {}).get("首选")
            后首 = (基["取样后"] or {}).get("首选")
            基["转向"] = {"前首选": 前首, "后首选": 后首,
                           "发生": bool(前首 and 后首 and 前首 != 后首)}
        return 基

    def 读当前(self, 文):
        """只读该文当前活断言与并列式；不是差分权，不扫全账，也不提供旧折旧回退。"""
        文 = str(文 or "")
        with self._锁:
            活 = self.取断言(文)
            印 = self.索引.get(文) or {}
            现行 = [a for a in 活 if str(getattr(a, "态", "活") or "活") == "活"]
            末 = (现行 or 活)[-1] if (现行 or 活) else None
            合维 = {}
            for a in 现行:
                for k, v in (getattr(a, "维", None) or {}).items():
                    try:
                        合维[str(k)] = 合维.get(str(k), 0.0) + float(v or 0.0)
                    except (TypeError, ValueError):
                        continue
            得数 = sum(abs(v) for v in 合维.values())
            并列式, 共判1 = self._并列(现行)
            当前权 = float(getattr(末, "权", 0.0) or 0.0) if 末 else 0.0
            return {"文": 文, "sha16": sha16(文),
                    "得数": round(得数, 6), "展开维": len(合维),
                    "dim_abs_sum": round(得数, 6), "dim_union_count": len(合维),
                    "dr_primary": "UNKNOWN",
                    "dr_说明": "主口径未裁：dim_abs_sum 与 dim_union_count 并列，不合成总分",
                    "并列式": 并列式, "并列数": len(并列式), "共判1": 共判1,
                    "位": None, "在上链": False, "链上数": None, "根权": None,
                    "维数": (sum(1 for v in ((getattr(末, "维", None) or {}) if 末 is not None else {}).values()
                               if float(v or 0.0) > 0.0)),
                    "维表": dict(getattr(末, "维", None) or {}) if 末 is not None else {},
                    "无尺": None, "在册": bool(活) or (文 in self.索引),
                    "态": 末.态 if 末 else "未入流",
                    "被覆盖": max(0, len(活) - len(现行)),
                    "源": 末.源 if 末 else (印.get("源") or ""),
                    "差分得到": (float(getattr(末, "差分得到")) if 末 is not None and
                                  getattr(末, "差分得到", None) is not None else None),
                    "差分得到来源": str(getattr(末, "差分得到来源", "") or "") if 末 else "",
                    "E8借路": (copy.deepcopy(getattr(末, "E8借路", None))
                                if 末 is not None and isinstance(getattr(末, "E8借路", None), dict) else None),
                    "数值式": str(getattr(末, "数值式", "") or "") if 末 else "",
                    "数值结果": (float(getattr(末, "数值结果")) if 末 is not None and
                                  getattr(末, "数值结果", None) is not None else None),
                    "数值动作": str(getattr(末, "数值动作", "") or "") if 末 else "",
                    "思考过程": (copy.deepcopy(getattr(末, "思考过程", None) or [])
                                  if 末 is not None and str(getattr(末, "态", "活") or "活") == "活" else []),
                    "思考过程段": (copy.deepcopy(getattr(末, "思考过程段", None) or [])
                                    if 末 is not None and str(getattr(末, "态", "活") or "活") == "活" else []),
                    "关系": str(getattr(末, "关系", "") or "") if 末 else "",
                    "链": str(getattr(末, "链", "") or "") if 末 else "",
                    "父文": str(getattr(末, "父文", "") or "") if 末 else "",
                    "证据": copy.deepcopy(getattr(末, "证据", None) or []) if 末 else [],
                    "事件类": str(getattr(末, "事件类", "") or "") if 末 else "",
                    "当前浮点权": 当前权, "W_mem断言权": 当前权,
                    "当前权和": None, "现权": None, "本轮占比": None,
                    "印证": max([int(a.印证) for a in 现行], default=0),
                    "拍": 末.生 if 末 else 印.get("拍"), "入流次数": 印.get("次数", 0),
                    "最近入流": ({"拍": 印.get("拍"), "时": 印.get("时"), "源": 印.get("源")}
                                  if 印 else None),
                    "读取路径": "文→当前活断言倒排＋同拍并列式；不扫全账", "全扫": False}

    def 局部读(self, 文, 边差分尺=_差分参数省略):
        return self.读W(文, 边差分尺=边差分尺)

    def 读W(self, 文, 边差分尺=_差分参数省略):
        """唯一差分读W：当前断言倒排＋相关边差分；旧None/False对照入口已删除。"""
        边差分尺 = _解析差分尺(边差分尺)
        文 = str(文 or "")
        with self._锁:
            if not self.含 and self.宿主.W:
                for k in self.宿主.W:
                    for m in str(k).split("|"):
                        self.含.setdefault(m, set()).add(k)
            W = self.宿主.W
            对 = set(self.宿主.对(文))
            分子 = set(self.宿主.分子(文))
            for k in 对:
                分子 |= set(str(k).split("|"))
            键集 = set(对)
            for m in 分子:
                键集 |= self.含.get(m, set())
            今 = int(self.宿主.机.拍)
            权 = 0.0
            数 = 0
            最强 = 0.0
            边明细 = []
            边未知 = False
            for k in 键集:
                if k not in W:
                    continue
                数 += 1
                边 = self._边差分读数(k, 今, 边差分尺)
                边明细.append(边)
                if 边.get("状态") != "READY":
                    边未知 = True
                    continue
                v = float(边["最终厚度"])
                权 += v
                if abs(v) > abs(最强):
                    最强 = v
            if len(边明细) < len([k for k in 键集 if k in W]):
                边未知 = True
            权读 = None if 边未知 else round(权, 6)
            结果 = self.读当前(文)
            结果.update({"权": 权读, "对": 数,
                         "最强对权": None if 边未知 else round(最强, 6),
                         "当前权和": 权读,
                         "边差分": {"状态": "UNKNOWN" if 边未知 else "READY",
                                    "明细": 边明细, "未知": bool(边未知),
                                    "说明": "踩边按差分算厚度；仅最近踩边后的未踩拍数乘留存率"},
                         "边差分明细": copy.deepcopy(边明细),
                         "差分尺": copy.deepcopy(边差分尺),
                         "读取路径": "局部差分读：该文断言＋相关边倒排＋同拍并列式；不扫全账",
                         "全扫": False})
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
        前 = str(题 or "")
        出 = {}
        with self._锁:
            self._补文断()
            for 签, a in (self._奖励含.get(前) or {}).items():
                if str(getattr(a, "态", "活") or "活") != "活":
                    continue
                r = float((_规维(getattr(a, "维", None)) or {}).get("r", 0.0) or 0.0)
                出[签] = r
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
            for a in self.取题断言(题):
                if str(getattr(a, "态", "活") or "活") != "活":
                    continue
                文 = str(getattr(a, "文", "") or "")
                if not 文.strip():
                    continue
                出.append({"文": 文, "源": str(getattr(a, "源", "") or ""),
                          "权": float(getattr(a, "权", 0) or 0),
                          "维": dict(_规维(getattr(a, "维", None))),
                          # 出处必须随题回去：谁说的、第几页、原件在哪、谁问的。
                          "证据": copy.deepcopy(getattr(a, "证据", None) or []),
                          "原件": copy.deepcopy(getattr(a, "原件", None) or None),
                          "关系": str(getattr(a, "关系", "") or ""),
                          "父文": str(getattr(a, "父文", "") or ""),
                          "检索词": str(getattr(a, "检索词", "") or ""),
                          "链": str(getattr(a, "链", "") or ""),
                          "场域": copy.deepcopy(getattr(a, "场域", None) or self.场域表.get(文) or {}),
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
            self.事件断 = {}
            self.题断 = {}
            self.源断 = {}
            self._奖励含 = {}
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
            self.事件断[self.宿主.事件ID(a)] = a
            题 = str(getattr(a, "题", "") or "")
            self.题断.setdefault(题, []).append(a)
            self.源断.setdefault(str(getattr(a, "源", "") or ""), []).append(a)
            if 题.startswith("奖励句:") and "|" in 题:
                原题, 签 = 题[len("奖励句:"):].rsplit("|", 1)
                self._奖励含.setdefault(原题, {})[签] = a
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

    def 取题断言(self, 题):
        """按题取原断言，只查题倒排；供记答、差分尺与并列式读取。"""
        with self._锁:
            self._补文断()
            return list(self.题断.get(str(题 or ""), []))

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

    # ---------- 判据 EA：不等式串流（系数×维，维值从上一回事件借） ----------
    def 场域集合(self, 中央代码, 用户要求="", 其他信号=None, 维度系数=None, 式=None,
                 并列念头=None):
        """一次进空间＝一个场域集合，四件东西一起走：

        ｛中央代码｝／｛事态权重值｝（｛中央代码｝＞｛数｝+｛用户要求｝ 解出来的）／
        ｛当时实时发生或输入的其他信号｝／｛思考过程调动的维度与产生的系数｝。
        式缺维就照实 UNKNOWN，不填 0；不给式就不编事态权重。

        `并列念头`：当下自己冒出来的想法，与课本知识点同拍并列、各是一条事件
        （源=想，权按当轮 token 占比，维名就是它自己）——它不是注记，能借给式子。
        """
        集 = {"中央代码": str(中央代码 or ""), "用户要求": str(用户要求 or ""),
              "其他信号": [str(x) for x in (其他信号 or []) if str(x).strip()],
              "维度系数": {str(k): float(v) for k, v in (维度系数 or {}).items()
                        if isinstance(v, (int, float)) and not isinstance(v, bool)},
              "拍": int(self.宿主.机.拍)}
        念 = []
        for 文 in (并列念头 or []):
            文 = str(文 or "").strip()
            if not 文:
                continue
            权 = float(self.现权(文))
            self.入流(文, 源="想", 权=权, 维={文: 权}, 题="想:%d" % 集["拍"],
                      关系="同拍并列")
            念.append({"文": 文, "权": round(权, 6)})
        if 念:
            集["并列念头"] = 念
        if 式:
            集["事态式"] = str(式)
            集["事态权重值"] = self.解不等式(式)
        return 集

    def 借维(self, 名):
        """借路：这个维最近一次在账里出现时的值；没借到就是 None（UNKNOWN，不拿 0 充数）。"""
        return self.维末.get(str(名 or "").strip())

    _项 = re.compile(r"([+\-]?)\s*(\d+(?:\.\d+)?)?\s*\*?\s*[（(]?\s*([^()（）+\-*]+?)\s*[）)]?\s*(?=[+\-]|$)")

    def 解不等式(self, 式):
        """一条不等式串流：标签＞Σ(系数×维) ＝ Σ(系数×维)。

        字词本身没权：权只在系数与维值上；维值每次从账里最近一次事件借（差分借路），
        所以同一条式子在不同的两回里会算出不同的数。各段各自算，不合成总分；
        缺借路即 UNKNOWN，报告缺哪个维。
        """
        原 = str(式 or "").strip()
        if not 原:
            return {"状态": "UNKNOWN", "原因": "空式", "式": 原}
        # 字词没有权属：进空间时字词已经换成浮点，｛5+6+7+6｝ 只是把这几笔当场加起来，
        # 记在那个名字下面（事态权值｛…｝），不查账、不借维。
        直 = {}
        for m in re.finditer(r"([^\s＞<＝=+\-*｛｝]+)\s*[｛{]([^{}]*)[｝}]", 原):
            名 = m.group(1).strip()
            内 = m.group(2)
            数 = [float(t.replace(" ", "")) for t in re.findall(r"[+\-]?\s*\d+(?:\.\d+)?", 内)]
            if 数:
                直[名] = (sum(数), 0, "括号和：%s" % 内.strip())
        原 = re.sub(r"[｛{][^{}]*[｝}]", "", 原).strip()
        头 = re.split(r"[＞<]", 原, maxsplit=1)
        标, 主 = "", 原
        if len(头) == 2 and 头[0].strip() and not re.search(r"\d|\*", 头[0]):
            标, 主 = 头[0].strip(), 头[1].strip()
        符 = "＞" if "＞" in 原 or ">" in 原 else ("＜" if "＜" in 原 or "<" in 原 else "=")
        部们 = [x.strip() for x in re.split(r"[=＝]", 主) if x.strip()]
        算, 缺 = [], []
        for 部 in 部们:
            值, 借 = 0.0, {}
            for m in self._项.finditer(部):
                号, 系, 名 = m.group(1) or "", m.group(2), (m.group(3) or "").strip()
                if not 系 and not 名:
                    continue
                if not 名:
                    值 += (float(系) if 号 != "-" else -float(系))
                    continue
                记 = 直.get(名) or self.借维(名)
                if 记 is None:
                    缺.append(名)
                    continue
                借[名] = {"值": round(float(记[0]), 6), "拍": 记[1], "文": 记[2]}
                值 += (-1.0 if 号 == "-" else 1.0) * float(系 or 1.0) * float(记[0])
            算.append({"段": 部, "值": round(值, 6), "借": 借})
        if 缺:
            return {"状态": "UNKNOWN", "原因": "维没借到值：" + "、".join(sorted(set(缺))),
                    "式": 原, "各段": 算, "标": 标}
        if not 算:
            return {"状态": "UNKNOWN", "原因": "式里没有可算的项（括号里既无数值也无借得到的维）",
                    "式": 原, "标": 标}
        if len(算) == 1:
            return {"状态": "READY", "标": 标, "符": "=", "各段": 算,
                    "差": 算[0]["值"], "式": 原}
        左, 右 = 算[0]["值"], 算[1]["值"]
        差 = round(左 - 右, 6)
        段判 = "=" if abs(差) <= 1e-9 else ("＞" if 差 > 0 else "＜")
        出 = {"状态": "READY", "标": 标, "符": 符, "各段": 算, "左": 左, "右": 右,
              "差": 差, "判": 段判, "段成立": 段判 == "=", "式": 原}
        标记 = self.借维(标) if 标 else None
        if 符 in ("＞", "＜"):
            if 标记 is None:
                出.update({"成立": None, "成立原因": "标签维没借到值：%s" % (标 or "无标签")})
            else:
                标值 = round(float(标记[0]), 6)
                主值 = 算[0]["值"]
                真判 = "=" if abs(标值 - 主值) <= 1e-9 else ("＞" if 标值 > 主值 else "＜")
                出.update({"标值": 标值, "判": 真判, "成立": 真判 == 符})
        return 出

    def 记不等式(self, 式, 源="真人", 动作="实践", 链=None, 父文=""):
        """把一条不等式算一遍再当事件入账：差就是这一回的显式得到，下一回从它借。"""
        解 = self.解不等式(式)
        if 解.get("状态") != "READY":
            return dict(解, 落账=False)
        行 = self.入流(str(式), 源=源, 维=({解["标"]: 解["差"]} if 解.get("标") else
                                        {"式差": 解["差"]}),
                      题="不等式:" + (解.get("标") or sha16(str(式))[:8]),
                      差分得到=解["差"], 差分得到来源="不等式串流:" + 动作,
                      关系="不等式" + 动作, 链=链, 父文=父文)
        return dict(解, 落账=True, 拍=行.get("拍"), 权=行.get("权"))


    def 混生(self, 甲文, 乙文, 题=None):
        """判据 DZ：把「混自」这道律从睡窗开到读时——两条在场事件混出一句新文。

        规则照主件，一条不改：两端必须有共享分子（共节非空）才混得成；
        混册按合自签名反坍缩（同一对只混一次）；权取 混权（出生即合格、恒低于两源之和）；
        维取 并维（两端维并集＋情／势两维）。**混文也是事件**：源=合自、权=混权，入流落日志，
        重开账仍在；它只是权低、不被 E8 当独立前例借，不靠"不写账"来防污染——
        没人跟踩就衰到 0，被真实事件踩到才涨。
        """
        甲文 = str(甲文 or "").strip()
        乙文 = str(乙文 or "").strip()
        with self._锁:
            # 式不是句：不等式串流是算式，不参与混文（混出来只是一堆符号拼接）。
            for 端 in (甲文, 乙文):
                if re.search(r"[＞<＝]|=\s*[0-9(（]", 端):
                    return {"状态": "UNKNOWN", "原因": "是式子不是句子，不参与混生"}
            A = [a for a in self.取断言(甲文) if str(getattr(a, "态", "活") or "活") == "活"]
            B = [a for a in self.取断言(乙文) if str(getattr(a, "态", "活") or "活") == "活"]
            if not A or not B or 甲文 == 乙文:
                return {"状态": "UNKNOWN", "原因": "两端不在册或是同一句"}
            a, b = A[-1], B[-1]
            共 = self.宿主.共节(a, b)
            if not 共:
                return {"状态": "UNKNOWN", "原因": "两端没有共享分子，混不出新文"}
            签 = "|".join(sorted([sha16(a.文), sha16(b.文)]))
            if 签 in self.宿主.混册:
                return {"状态": "跳过", "原因": "这一对已经混过（混册反坍缩）", "合自": 签}
            新文 = self.宿主.混文(a, b)
            if not 新文.strip() or 新文 in (a.文, b.文):
                return {"状态": "UNKNOWN", "原因": "混出来与两端相同", "合自": 签}
            权 = float(self.宿主.混权(a, b))
            维 = self.宿主.并维(a, b)
            题名 = str(题 or (a.题 if a.题 == b.题 else "混:" + 签))
            新 = self.入流(新文, 源="合自", 权=权, 维=维, 题=题名,
                          极=int(getattr(a, "极", 1) or 1), 事件类="合自",
                          关系="混自", 证据=["混自:" + 签, a.文, b.文],
                          原件=新文)
            self.宿主.混册.add(签)
            self.宿主.账簿.append({"件": "blend", "题": 题名, "权": round(权, 3),
                                   "长": len(新文), "轮": int(self.宿主.机.轮),
                                   "拍": int(self.宿主.机.拍),
                                   "读时": True, "甲": a.文, "乙": b.文, "合自": 签})
            self._对齐可调(新文)            # 新文进了缓：可调文表补一条，不重建
            return {"状态": "READY", "文": 新文, "合自": 签, "权": round(权, 6),
                    "维": dict(维), "共节": 共, "题": 题名, "事件": 新,
                    "甲": {"文": a.文, "源": a.源, "权": round(float(a.权), 6)},
                    "乙": {"文": b.文, "源": b.源, "权": round(float(b.权), 6)},
                    "落账": "入流落日志（源=合自，权=混权）；不是外部事实，低权、靠踩留"}

    # ---------- 锁断言（判据 CZ2：死锁/契约/命名是底层闸，走锁文小表） ----------
    def 锁断言(self):
        """只读：账里所有活着的锁断言（源∈锁源 或 题以锁题前缀开头）。

        工具动手之前先问一句"这件事有没有被我锁住"——
        有就不动，高维权也覆盖不了。
        读取路径：锁文小表 → 该文的活断言；不遍历缓、不扫全账。
        """
        出 = []
        with self._锁:
            for 文 in sorted(self.锁文):          # 判据 CZ2：只走锁文小表，不扫全账活断言
                for a in self.取断言(文):
                    if str(getattr(a, "态", "活") or "活") != "活":
                        continue
                    源 = str(getattr(a, "源", "") or "")
                    题 = str(getattr(a, "题", "") or "")
                    if not _是锁(源, 题):
                        continue
                    出.append({"文": 文, "题": 题, "源": 源,
                              "权": float(getattr(a, "权", 0) or 0)})
        出.sort(key=lambda x: -x["权"])
        return 出

    # ---------- 局部激活主链：倒排地址→动态点亮集 ----------
    def 局部候选(self, 文, 点亮文=None, top=None):
        """只读输入命中的倒排地址，或调用方已经点亮的文集合；不遍历全索引。

        `点亮文=[]` 是真实的空点亮集，不得暗中回退全找。返回结构与旧联想候选一致，
        供 E8、差分与组合继续使用，但搜索路径和实际访问量分账留痕。
        """
        top = _规范预算(top)
        文 = str(文 or "")
        问对 = set(self.宿主.对(文))
        问分 = set(self.宿主.分子(文))
        已给 = 点亮文 is not None
        if 已给:
            文们 = {str(x or "") for x in 点亮文 if str(x or "")}
            路径 = "本轮址箱／倒排点亮集→候选原事件"
        else:
            文们 = set()
            for p in 问对:
                文们 |= self.对2文.get(p, set())
            文们 |= self.含文(问分)
            路径 = "输入分子对／分子→倒排地址→局部点亮集"
        痕 = {"搜索路径": 路径, "扫描数": 0, "索引总数": len(self.索引),
              "遍历全索引": False, "全扫": False, "点亮集限定": bool(已给),
              "点亮输入数": len(文们), "索引键读取": (0 if 已给 else len(问对) + len(问分)),
              "候选数": 0, "返回数": 0, "预算": top, "截断": False}
        出 = []
        with self._锁:
            for 他 in sorted(文们):
                if 他 == 文:
                    continue
                d = self.索引.get(他)
                if not d:
                    continue
                痕["扫描数"] += 1
                if (他.startswith("差分尺:") or str(d.get("源") or "") == "尺"
                        or str(d.get("题") or "").startswith("差分尺:")):
                    continue
                共 = 问对 & (d.get("对") or set())
                共分 = 问分 & (d.get("分") or set())
                if not 共 and not 共分:
                    continue
                强 = max((abs(float(self.宿主.W[k].权)) for k in 共 if k in self.宿主.W), default=0.0)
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

    # ---------- 关联视图：只有局部倒排，不再保留全索引联想留痕 ----------
    def 联想(self, 文, top=None):
        return self.局部候选(文, top=top)[0]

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
            实验出箱ids = set(str(x) for x in (箱.get("实验出箱") or []))
            实验出箱文 = set(str(x) for x in (箱.get("实验出箱文") or []))
            用址 = bool(箱.get("在场"))
            出["址箱在场"] = 用址
            出["实验出箱过滤"] = {"event_id数": len(实验出箱ids), "文数": len(实验出箱文)}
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
            if not 命中:
                return 出
            self._补文断()
            活梦 = {self.宿主.事件ID(a): a for a in self.源断.get("梦", [])
                    if str(getattr(a, "态", "活")) == "活"}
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
                    原文 = str(原.get("文") or "")
                    原event_id = str(原.get("event_id") or event_id)
                    if (原文 in 实验出箱文 or 原event_id in 实验出箱ids
                            or event_id in 实验出箱ids):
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
