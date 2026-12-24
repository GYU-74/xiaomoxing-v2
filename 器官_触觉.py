# -*- coding: utf-8 -*-
"""触觉器官：包 器官/touch_ring_v12_销刺版.py（用户提供原件），只出判断材料与维。

纪律（判据 CQ）：器官只出量测与命名判断；它自己的分子式账是器官词典，不并入 W。
"""
import importlib.util
import os

_BASE = os.path.dirname(os.path.abspath(__file__))
_ENG = os.path.join(_BASE, "器官", "touch_ring_v12_销刺版.py")
带名 = {"静压带": "触.静", "缓动带": "触.缓", "快动带": "触.快", "冲击带": "触.冲"}


def 引擎(目录):
    """返回 (原件模块, 引擎实例)；器官账落在 目录/触账.txt。"""
    spec = importlib.util.spec_from_file_location("touch_ring_v12", _ENG)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    os.makedirs(目录, exist_ok=True)
    return m, m.Engine(os.path.join(目录, "触账.txt"), fuel0=1024)


def 判断(m, eng, data):
    """一次触感 → {文: 触名+四带, 维: 触.*}；坏件如实报，不伪装。"""
    o = eng.observe(data)
    if not isinstance(o, dict) or o.get("kind") != "OK":
        return {"文": "触感件无法读取", "维": {},
                "原因": str((o or {}).get("reason") or (o or {}).get("kind"))}
    峰, 纹 = o["feat"]
    维 = {"触.硬": round(峰 / 100.0, 3), "触.纹": round(纹 / 100.0, 3)}
    for 带, 值 in o["shares"]:
        维[带名.get(带, "触." + 带)] = round(值, 3)
    文 = "触感：%s（带：%s）" % (o["dom"], "、".join(o["nodes"]))
    return {"文": 文, "维": 维, "主触": o["dom"], "新": bool(o.get("new"))}
