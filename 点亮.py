# -*- coding: utf-8 -*-
"""点亮（判据 DU）：不扫全库，从输入种子点亮，沿共享分子往外传，有答案即停。

用户口径（2026-12-27）：
  「每一个事件是一个不等式。他们被点亮是因为有了新的输入。只要组合出了答案就会停止。
    绝对没有全量搜索这个选项的。除非我强制要求」

落法（零新常数）：
- 种子：账里活断言，其分子与问句分子有交集——「只碰含这个输入的事件」。
- 传播：一层一层沿共享分子扩散，边就是分子（对键的另一半已由 `含` 建好）。
- 停止：出现与问同题（`自动题(问)`）的活断言＝账里已有这一问 → `answer_found`；
  前沿空了 → `conflict`（无解，不硬凑）；给 `最多层` 时到顶 → `budget`。
- 不做第二份账：只读 `宿主.缓`，不写账、不改 W、不建索引。
- 全扫不默认：`全扫=False` 时绝不回退库检索；回退由调用方显式开（g=1），并在返回里标出来。
"""
from __future__ import annotations

# 不是判词、不是奖励、不是组合系数的事件：它们是账里的旁证，不做点亮源。
# 凝练也是一轮收束后的摘要（判据 EC）：它是记忆不是正文，能被联想/复问查到，
# 但不许顶替内容当候选——否则下一轮问同一句会答出「上一轮的摘要」而不是事本身。
_旁证源前缀 = ("法院:", "多巴胺", "凝练")
_旁证题前缀 = ("判词:", "奖励:", "组合α", "疑案:", "凝练:")


def _可点(a):
    return (str(getattr(a, "态", "活") or "活") == "活"
            and str(getattr(a, "文", "") or "").strip()
            and not str(getattr(a, "源", "")).startswith(_旁证源前缀)
            and not str(getattr(a, "题", "")).startswith(_旁证题前缀))


def _去重(活):
    """按「文」去重：同一句在账里可能有多条断言（不同源/不同题），点亮只算一句。"""
    见 = set()
    出 = []
    for a in 活:
        文 = str(getattr(a, "文", "") or "")
        if 文 in 见:
            continue
        见.add(文)
        出.append(a)
    return 出


def 点亮(账, 问, 最多层=None, 答题=None):
    """从问句种子点亮，返回激活集/边路径/层数/停止原因。只读账，不写。"""
    问 = str(问 or "").strip()
    宿 = 账.宿主
    问分 = set(宿.分子(问))
    # 问句自己写进账的那条不算种子、也不算答案——它是输入，不是被点亮的内容。
    答题 = str(答题 or (账.自动题(问) + "|答"))
    活 = [a for a in 宿.缓 if _可点(a) and str(getattr(a, "文", "")) != 问]
    # 同一句可能在账里有多条断言（不同源/不同题）：点亮按「文」去重，一句只点一次。
    活 = _去重(活)
    分2事 = {}
    for a in 活:
        for m in 宿.分子(a.文):
            分2事.setdefault(m, []).append(a)

    层0 = [a for a in 活 if 问分 & set(宿.分子(a.文))]
    种子 = list(层0)
    路 = []                      # (从, 共享分子, 到)
    层 = 0
    停 = ""
    if not 问分:
        停 = "no_seed"
    while True:
        if any(str(getattr(a, "题", "")) == 答题 for a in 层0):
            停 = "answer_found"
            break
        if 最多层 is not None and 层 >= int(最多层):
            停 = "budget"
            break
        还有 = []
        for a in list(层0):
            for m in 宿.分子(a.文):
                for b in 分2事.get(m, []):
                    if b not in 层0 and b not in 还有:
                        还有.append(b)
                        路.append((str(a.文)[:24], m, str(b.文)[:24]))
        if not 还有:
            停 = 停 or ("conflict" if not 层0 else "frontier_empty")
            break
        层0 = 层0 + 还有
        层 += 1
    return {"问": 问,
            "种子": [str(a.文) for a in 种子],
            "激活": [str(a.文) for a in 层0],
            "边": 路[:20],
            "层": 层,
            "停止": 停,
            "全扫": False}
