# -*- coding: utf-8 -*-
"""句向量（可选层）：真语义向量，作并列出证（判据 CR）。

开 → 借权重库的编码器算向量；关/库不可用 → 返回 None，调用方回落特征哈希。
纪律：只作并列维，不改权/位/分，不合成总分，不做第二本账。
"""
import hashlib

_缓存 = {}
_缓存上限 = 512          # 工程缓存容量，不是模型参数


def _配置(配置=None):
    try:
        import 权重库
        cfg = 权重库.读配置()
    except Exception:
        return None
    if 配置:
        cfg.update(配置)
    if not cfg.get("开") or not cfg.get("库径"):
        return None
    return cfg


def 可用(配置=None):
    """开关开、库在、依赖齐、且库含文本编码器才算可用；否则 False。"""
    cfg = _配置(配置)
    if not cfg:
        return False
    try:
        import 权重库
        探 = 权重库.探测(cfg["库径"])
    except Exception:
        return False
    return bool(探.get("可用")) and "bert" in str(探.get("类型", ""))


def 取(文, 配置=None):
    """L2 归一的句向量；不可用返回 None。缓存按 (库径, 文哈希)。"""
    cfg = _配置(配置)
    if not cfg or not 可用(cfg):
        return None
    键 = (cfg["库径"], hashlib.sha1(str(文).encode("utf-8")).hexdigest())
    if 键 in _缓存:
        return _缓存[键]
    import 权重库
    向量 = 权重库._取句向量(文, cfg)
    if len(_缓存) >= _缓存上限:
        _缓存.clear()
    _缓存[键] = 向量
    return 向量


def 余弦(a, b, 配置=None):
    """真语义余弦；任一侧不可用返回 None（不伪装成 0）。"""
    va, vb = 取(a, 配置), 取(b, 配置)
    if not va or not vb:
        return None
    return round(sum(x * y for x, y in zip(va, vb)), 4)


def 近邻(问, 候选, 配置=None, 前=3):
    """按余弦给候选排序；不可用返回 None。"""
    q = 取(问, 配置)
    if q is None:
        return None
    出 = []
    for c in 候选:
        v = 取(c, 配置)
        if v is None:
            continue
        出.append((round(sum(x * y for x, y in zip(q, v)), 4), c))
    出.sort(key=lambda t: (-t[0], t[1]))
    return 出[:int(前)]
