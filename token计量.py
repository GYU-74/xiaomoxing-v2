# -*- coding: utf-8 -*-
"""本地已钉词表的真 token 计量；缺件、未钉或指纹不符一律 UNKNOWN。

只读本地资产，不联网、不下载、不加载模型权重。实现复用框架已有的 BERT 基础切分与
WordPiece；词表 SHA-256 同时进入来源名，换词表不能冒充同一计量口径。

旧权兼容另走 `计量值`：资产 UNKNOWN 时返回非空白字符代理并显式标降级；`耗token`
本身绝不回落字符数。
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import threading

_锁 = threading.RLock()
_状态缓存 = {}
_词表缓存 = {}
_数值缓存 = {}


class Token计量不可用(RuntimeError):
    """没有通过指纹核验的本地分词资产。"""


def _配置路径():
    return os.path.abspath(os.environ.get(
        "EVA_TOKENIZER_CONFIG",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "token计量.json")))


def _文件键(路径):
    try:
        st = os.stat(路径)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return (None, None)


def _sha256(路径):
    h = hashlib.sha256()
    with open(路径, "rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _未知(原因, 配置="", 词表="", 期望=""):
    return {"状态": "UNKNOWN", "可用": False, "原因": str(原因),
            "token_source": "UNKNOWN", "配置": 配置, "词表": 词表,
            "词表SHA256": 期望 or None, "资产已钉": False,
            "实现": "bert-wordpiece-local-v1"}


def 状态():
    """返回当前分词资产状态；只有本地词表存在且 SHA-256 对版才 READY。"""
    cp = _配置路径()
    ck = (cp,) + _文件键(cp)
    with _锁:
        if ck in _状态缓存:
            return copy.deepcopy(_状态缓存[ck])
        if not os.path.isfile(cp):
            出 = _未知("分词配置不存在", 配置=cp)
            _状态缓存[ck] = copy.deepcopy(出)
            return 出
        try:
            with open(cp, encoding="utf-8") as f:
                cfg = json.load(f) or {}
        except Exception as e:
            出 = _未知("分词配置不可读：%s: %s" % (type(e).__name__, e), 配置=cp)
            _状态缓存[ck] = copy.deepcopy(出)
            return 出
        原径 = str(cfg.get("词表") or "").strip()
        vp = os.path.abspath(原径 if os.path.isabs(原径)
                             else os.path.join(os.path.dirname(cp), 原径)) if 原径 else ""
        期望 = str(cfg.get("词表SHA256") or "").strip().lower()
        if not vp:
            出 = _未知("未配置词表", 配置=cp)
        elif not os.path.isfile(vp):
            出 = _未知("本地分词词表不存在", 配置=cp, 词表=vp, 期望=期望)
        elif len(期望) != 64 or any(c not in "0123456789abcdef" for c in 期望):
            出 = _未知("词表未钉合法 SHA-256，不按已钉资产使用", 配置=cp, 词表=vp, 期望=期望)
        else:
            try:
                实测 = _sha256(vp)
            except OSError as e:
                出 = _未知("词表读取失败：%s" % e, 配置=cp, 词表=vp, 期望=期望)
            else:
                if 实测 != 期望:
                    出 = _未知("词表指纹不符", 配置=cp, 词表=vp, 期望=期望)
                    出["实测SHA256"] = 实测
                else:
                    出 = {"状态": "READY", "可用": True, "原因": "",
                          "token_source": "bert-wordpiece-local-v1:" + 实测[:16],
                          "配置": cp, "词表": vp, "词表SHA256": 实测,
                          "实测SHA256": 实测, "资产已钉": True,
                          "实现": "bert-wordpiece-local-v1",
                          "含特殊token": bool(cfg.get("含特殊token", False))}
                    try:
                        词表 = _载词表(出)
                        if 出["含特殊token"] and any(x not in 词表 for x in ("[CLS]", "[SEP]")):
                            raise Token计量不可用("配置要求特殊 token，但词表缺 [CLS]／[SEP]")
                    except (Token计量不可用, OSError, UnicodeError) as e:
                        出 = _未知("词表内容不可用：%s" % e, 配置=cp, 词表=vp, 期望=期望)
                        出["实测SHA256"] = 实测
        _状态缓存[ck] = copy.deepcopy(出)
        return 出


def _载词表(st):
    vp = st["词表"]
    key = (vp, st["词表SHA256"]) + _文件键(vp)
    with _锁:
        if key in _词表缓存:
            return _词表缓存[key]
        with open(vp, encoding="utf-8") as f:
            词表 = {w: i for i, w in enumerate(f.read().splitlines())}
        if "[UNK]" not in 词表:
            raise Token计量不可用("已钉词表缺 [UNK]，不能按 BERT WordPiece 使用")
        _词表缓存[key] = 词表
        return 词表


def 编码(文):
    """文本 → 完整 token/id 序列；不截断超长输入，特殊 token 由已钉配置决定。"""
    st = 状态()
    if not st.get("可用"):
        raise Token计量不可用(st.get("原因") or "分词资产 UNKNOWN")
    词表 = _载词表(st)
    # 这是框架原有编码器使用的同一套基础切分与 WordPiece，不新造字符代理。
    from 权重库 import _基础切, _分词
    tokens = []
    for w in _基础切(str(文 or "")):
        tokens.extend(_分词(w, 词表))
    if st.get("含特殊token"):
        for 特殊 in ("[CLS]", "[SEP]"):
            if 特殊 not in 词表:
                raise Token计量不可用("配置要求特殊 token，但词表缺 " + 特殊)
        tokens = ["[CLS]"] + tokens + ["[SEP]"]
    return {"tokens": tokens, "ids": [词表[t] for t in tokens],
            "token_source": st["token_source"], "词表SHA256": st["词表SHA256"],
            "截断": False}


def 耗token(文):
    """真 token 数；资产不是 READY 就抛出，绝不返回字符数代替。"""
    return float(len(编码(文)["tokens"]))


def 耗非空白字符(文):
    """历史代理单列名称：它不是 token，只供旧权兼容路径显式降级。"""
    return float(sum(1 for ch in str(文 or "") if not ch.isspace()))


def _计量值按状态(文, st):
    """在已知同一资产状态下计量；数值按词表指纹＋原文缓存，不跨资产复用。"""
    文 = str(文 or "")
    if st.get("可用"):
        key = (st.get("token_source"), st.get("词表SHA256"),
               bool(st.get("含特殊token")), 文)
    else:
        key = ("非空白字符代理", 文)
    with _锁:
        if key in _数值缓存:
            return _数值缓存[key]
    if st.get("可用"):
        try:
            值 = 耗token(文)
            出 = dict(st, 权计量口径="真token", 降级=False)
            with _锁:
                _数值缓存[key] = (值, 出)
            return 值, 出
        except (Token计量不可用, OSError, ValueError) as e:
            st = _未知("真 token 编码失败：%s" % e, 配置=st.get("配置", ""),
                       词表=st.get("词表", ""), 期望=st.get("词表SHA256") or "")
    值 = 耗非空白字符(文)
    出 = dict(st, 权计量口径="非空白字符代理（仅兼容旧权，不是token）", 降级=True)
    with _锁:
        _数值缓存[key] = (值, 出)
    return 值, 出


def 计量值(文):
    """返回 (数值, 口径)。READY 用真 token；UNKNOWN 用显式标记的旧权代理。"""
    return _计量值按状态(文, 状态())


def 计量值批量(文们):
    """一批只读一次配置状态，批内重复文本直接复用同指纹下的数值。"""
    st = 状态()
    return [_计量值按状态(文, st) for 文 in (文们 or [])]


def 清空缓存():
    """测试与换配置后使用；不改任何分词资产。"""
    with _锁:
        _状态缓存.clear()
        _词表缓存.clear()
        _数值缓存.clear()
