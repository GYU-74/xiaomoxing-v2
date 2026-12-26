# -*- coding: utf-8 -*-
"""外部能力 · 兼容门面（注册表已统一到 外接器.py，判据 CP）。

保留旧接口：注册 / 调用 / 搜索入流 + deepseek 样板。
新代码请直接用 外接器.py；这两个模块共用同一张清单，不另起一份。
"""
import 外接器


def 注册(名, fn):
    """挂一个外部能力：fn(文, 配置) → 结果文本。"""
    return 外接器.注册(名, lambda 请求, cfg: fn(str(请求), cfg),
                      描述="旧接口注册：%s" % 名)


def 调用(名, 文, 配置=None):
    """开关 + 注册检查 + 调用。返回 (结果文本, 原因)。"""
    r, 因 = 外接器.调用(名, 文, 配置)
    if 因:
        return "", 因
    return r.get("文", ""), ""


def 搜索入流(账, 名, 文, 配置=None):
    """技能搜索 → 结果入流。返回 (入流结果, 原因)。结果必入流，不代答。"""
    结果, 因 = 调用(名, 文, 配置)
    if 因:
        return None, 因
    if not 结果:
        return None, "空结果"
    _权 = (配置 or {}).get("权")
    r = 账.入流(结果, 源=名, 权=(None if _权 is None else float(_权)))
    return r, ""


deepseek = 外接器.清单["deepseek"]["调用"]
