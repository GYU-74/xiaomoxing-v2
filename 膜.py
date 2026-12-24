# -*- coding: utf-8 -*-
"""膜：外部信号 ⇄ 维 的唯一双向口（判据 CQ）。

入：信号 → 器官量测 → {文, 维} → 入流（同一份 W）
出：目标维 → 外接器（工具）→ 量测回程 → 差 → 入流
铁律：工具不写账；膜不产像素/波形；差不合成总分；膜不新增阈值。
"""
import importlib.util
import os
import sys

_BASE = os.path.dirname(os.path.abspath(__file__))
if _BASE not in sys.path:
    sys.path.insert(0, _BASE)
_HOST = None


def _宿主():
    global _HOST
    if _HOST is None:
        spec = importlib.util.spec_from_file_location(
            "membrane_host", os.path.join(_BASE, "05_宿主解释器.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _HOST = m
    return _HOST


def _载(名, 文件):
    spec = importlib.util.spec_from_file_location(名, os.path.join(_BASE, 文件))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class 膜:
    def __init__(self, 账, 数据目录, 闭=None):
        self.账 = 账
        self.目录 = str(数据目录)
        self.闭 = 闭            # 传 sim 的闭() 就是肺泡闸；None 视为常开
        self._触 = None

    # ---------- 入 ----------
    def 入(self, 信号, 模="文", 料=None, 位=0):
        """返回 ({文, 维}, 原因)。闭() 为真则拒入。"""
        if callable(self.闭) and self.闭():
            return None, "膜闭：外部信号不进"
        if 模 == "触":
            if self._触 is None:
                import 器官_触觉
                self._触 = (器官_触觉, 器官_触觉.引擎(os.path.join(self.目录, "器官")))
            触觉, (m, eng) = self._触
            r = 触觉.判断(m, eng, 信号)
            if not r.get("维"):
                return None, "触觉未出维：" + str(r.get("原因") or "空")
            return {"文": r["文"], "维": r["维"]}, ""
        维 = _宿主().多维分解(信号, 模, 料, 位)
        文 = ""
        if 模 == "文":
            try:
                文 = bytes(信号 or b"").decode("utf-8")
            except Exception:
                文 = bytes(信号 or b"").decode("latin-1")
            try:                      # 与视频器官同口径：权重库开时文模也自动取句向量当维
                import 权重库
                cfg = 权重库.读配置()
                if cfg.get("开") and cfg.get("库径") and 文.strip():
                    外维, _因 = 权重库.取维(文, cfg)
                    if 外维:
                        维 = dict(维 or {})
                        维.update(外维)
            except Exception:
                pass
        return {"文": 文, "维": 维}, ""

    def 入流(self, 信号, 模="文", 源="外部", 权=1.0, 料=None, 位=0, 题=None):
        r, 因 = self.入(信号, 模, 料, 位)
        if 因:
            return None, 因
        if not (r["文"] or "").strip():
            return None, "入膜但无可记文本"
        行 = self.账.入流(r["文"].strip(), 源=源, 权=权,
                           维=(r["维"] or None), 题=题 or (模 if 模 != "文" else None))
        return {"事件": 行, "结果": r}, ""

    def 入视频(self, 帧们, 源="视频", 权=1.0, 题="视频", 起号=1):
        """逐帧并列事件入流（判据 CS）：每帧一条，同一份 W，不另立账。"""
        if callable(self.闭) and self.闭():
            return None, "膜闭：外部信号不进"
        import 器官_视频
        帧们 = list(帧们 or [])
        if not 帧们:
            return None, "没有帧"
        判们 = 器官_视频.判断(帧们, 起号=起号)
        事件们 = []
        for r in 判们:
            行 = self.账.入流(r["文"], 源=源, 权=权, 维=r["维"], 题=题)
            事件们.append(行)
        return {"事件们": 事件们, "帧数": len(事件们)}, ""

    def 入视频文件(self, 路径, 帧率, 源="视频", 权=1.0, 题="视频", 起号=1, 目录=None):
        """先由工具侧按调用方给的帧率抽帧，再逐帧并列入流。"""
        import 器官_视频
        帧们, 因 = 器官_视频.抽帧(路径, 帧率, 目录)
        if 因:
            return None, 因
        return self.入视频(帧们, 源=源, 权=权, 题=题, 起号=起号)

    # ---------- 出 ----------
    def 出(self, 目标维, 工具, 说明="", 配置=None):
        """把目标维交给工具复现；回程量测作差入账。返回 (包, 原因)。"""
        import 外接器 as out
        目标维 = {str(k): float(v) for k, v in (目标维 or {}).items()}
        if not 目标维:
            return None, "没有目标维"
        结果, 因 = out.调用(工具, {"维": dict(目标维), "文": 说明}, 配置)
        if 因:
            return None, 因
        量 = 结果.get("维") or {}
        if not 量:
            return None, "工具没回量测维，无法作差"
        差 = {k: round(float(量.get(k, 0.0)) - v, 3) for k, v in 目标维.items()}
        文 = (结果.get("文") or "").strip() or ("%s 复现完成" % 工具)
        事件 = self.账.入流(文, 源=工具, 权=1.0, 维=量, 题="复现")
        偏差文 = "复现偏差：" + "｜".join("%s %+.3f" % (k, v) for k, v in 差.items())
        差事件 = self.账.入流(偏差文, 源=工具, 权=1.0,
                              维={("偏." + k): abs(v) for k, v in 差.items()}, 题="复现偏差")
        return {"目标": 目标维, "量测": 量, "差": 差, "产物": 结果.get("产物"),
                "事件": 事件, "偏差事件": 差事件}, ""
