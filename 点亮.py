# -*- coding: utf-8 -*-
"""点亮（判据 DU／DU2）：不扫全库，从输入种子点亮，沿共享分子往外传，有答案即停。

用户口径（2026-12-27）：
  「每一个事件是一个不等式。他们被点亮是因为有了新的输入。只要组合出了答案就会停止。
    绝对没有全量搜索这个选项的。除非我强制要求」

落法（零新常数）：
- 种子：拿问句的分子去查账里的倒排（`记忆账.含文`：分子→对键→文），
  只碰「含这个输入」的那几条事件，不遍历全部活断言。
- 传播：一个文命中的分子再查同一条倒排，取回同分子上的其它文；边就是分子。
- 停止：前沿里出现与问同题（`自动题(问)`）的活断言＝账里已有这一问 → `answer_found`；
  前沿空了 → `conflict`（无解，不硬凑）；给 `最多层` 时到顶 → `budget`。
- 不做第二份账：只读账的视图（含/对2文/索引/缓），不写账、不改 W、不建新索引。
- 全扫不默认：`全扫=False` 时绝不回退库检索；回退由调用方显式开（g=1），并在返回里标出来。
- 如实回报访问量：`访问.事件`＝本轮实际查过的文，`访问.账内`＝账里一共多少文，
  两者一比就能看出有没有全表扫。
"""
from __future__ import annotations
import re

# 槽：账里的句子自己长出「哪一类指向哪个值」，不预定义维表、不设上限。
# 这是语法（书名号、《X》被Y改编、Y主演、Y写过），不是阈值。
_槽式 = ((re.compile(r"《([^》]{1,40})》"), "作品"),
         (re.compile(r"([\u4e00-\u9fff]{2,4})主演"), "演员"),
         (re.compile(r"([\u4e00-\u9fff]{2,4})改编"), "改编"),
         (re.compile(r"([\u4e00-\u9fff]{2,4})写过"), "作者"))


def _槽(账, 文):
    """抽槽：账里有就用账的口径，没有再用本文件的兜底（同一套句式）。"""
    f = getattr(账, "抽槽", None)
    if callable(f):
        try:
            return f(文)
        except Exception:
            pass
    出 = {}
    for 式, 名 in _槽式:
        for m in 式.findall(str(文 or "")):
            m = m.strip()
            if m and not any(w in m for w in _疑问):
                出["%s:%s" % (名, m)] = 名
    return 出

# 不是判词、不是奖励、不是组合系数的事件：它们是账里的旁证，不做点亮源。
# 凝练也是一轮收束后的摘要（判据 EC）：它是记忆不是正文，能被联想/复问查到，
# 但不许顶替内容当候选——否则下一轮问同一句会答出「上一轮的摘要」而不是事本身。
_旁证源前缀 = ("法院:", "多巴胺", "凝练")
_旁证题前缀 = ("判词:", "奖励:", "组合α", "疑案:", "凝练:")
# 问句的疑问/语气成分不是内容：它们不是「新输入」，不能当种子分子。
# 这是语法，不是阈值——「什么」出现在任何一句里都说明不了两句相关。
_疑问 = ("什么", "怎么", "为什", "哪个", "哪些", "哪儿", "哪里", "多少",
         "是不", "不是", "叫什", "那本", "这本", "一本", "这本")


def _可点(a):
    return (str(getattr(a, "态", "活") or "活") == "活"
            and str(getattr(a, "文", "") or "").strip()
            and not str(getattr(a, "源", "")).startswith(_旁证源前缀)
            and not str(getattr(a, "题", "")).startswith(_旁证题前缀))


def 点亮(账, 问, 最多层=None, 答题=None):
    """从问句种子点亮，返回激活集/边路径/层数/停止原因/访问量。只读账，不写。"""
    问 = str(问 or "").strip()
    宿 = 账.宿主
    问分 = set(宿.分子(问))
    # 疑问/语气分子不参与种子：否则「什么」这种两字虚词会把上一轮的答照进来（答非所问）。
    问分 = {m for m in 问分 if not any(w in m for w in _疑问)}
    # 问句自己写进账的那条不算种子、也不算答案——它是输入，不是被点亮的内容。
    答题 = str(答题 or (账.自动题(问) + "|答"))
    索 = 账.索引 if hasattr(账, "索引") else {}

    def _分(文):
        """该文含的分子：优先用账里已建好的索引，缺了才现算。"""
        格 = 索.get(文) or {}
        return set(格.get("分") or 宿.分子(文))

    _组 = {}

    def _取组(文):
        if 文 not in _组:
            _组[文] = [a for a in 账.取断言(文)
                      if _可点(a) and str(getattr(a, "文", "")) != 问]
        return _组[文]

    前沿 = [文 for 文 in (账.含文(问分) | 账.含槽(_槽(账, 问))) if _取组(文)]
    前沿.sort()
    种子 = list(前沿)
    访问 = set(前沿)               # 实际查过的文＝点亮访问量
    看过分 = set()
    路 = []                        # (从, 共享分子, 到)
    层 = 0
    停 = ""
    if not 问分:
        停 = "no_seed"
    while True:
        if any(str(getattr(a, "题", "")) == 答题 for 文 in 前沿 for a in _取组(文)):
            停 = "answer_found"
            break
        if 最多层 is not None and 层 >= int(最多层):
            停 = "budget"
            break
        还有 = []
        for 文 in list(前沿):
            for m in _分(文):
                看过分.add(m)
                for w in 账.含文({m}):
                    if w in 访问:
                        continue
                    if not _取组(w):
                        continue
                    访问.add(w)
                    还有.append(w)
                    路.append((str(文)[:24], m, str(w)[:24]))
            # 判据 DT5：同槽也算一条边——「李安改编的那部」与「张爱玲写的那本」
            # 通过 作品:色戒 相连，不必等字面重叠。
            for s in _槽(账, 文):
                for w in 账.含槽({s}):
                    if w in 访问 or not _取组(w):
                        continue
                    访问.add(w)
                    还有.append(w)
                    路.append((str(文)[:24], s, str(w)[:24]))
        if not 还有:
            停 = 停 or ("conflict" if not 前沿 else "frontier_empty")
            break
        还有.sort()
        前沿 = 前沿 + 还有
        层 += 1
    # 判据 DT5：收束——同一个值被两条以上独立的账内事件指到，这一串就指向它。
    # 不设条数阈值：「两条各自独立的事都说到它」本身即判据；只有一条就照旧并列或 CONFLICT。
    指 = {}
    for w in 前沿:
        for key in _槽(账, w):
            槽名, 值 = key.split(":", 1)
            格 = 指.setdefault(值, {"槽": set(), "文": set()})
            格["槽"].add(槽名)
            格["文"].add(str(w))
    收束 = None
    for 值, 格 in 指.items():
        if len(格["文"]) >= 2:
            收束 = {"值": 值, "槽": sorted(格["槽"]), "文": sorted(格["文"])}
            break
    if 收束 and 停 not in ("answer_found", "budget"):
        停 = "converged"
    return {"问": 问,
            "种子": [str(w) for w in 种子],
            "激活": [str(w) for w in 前沿],
            "边": 路[:20],
            "层": 层,
            "停止": 停,
            "收束": 收束,
            "全扫": False,
            # 判据 DU2：如实回报「碰了多少」，用来证明不是全表扫。
            "访问": {"事件": len(访问), "账内事件": len(索),
                     "看过分子": len(看过分),
                     "看过的断言": sum(len(_取组(w)) for w in 访问)}}
