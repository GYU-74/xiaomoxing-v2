# -*- coding: utf-8 -*-
"""引擎门面：把小模型的细胞生态与一式断言收成同一套 拍/状态/落盘 接口。

设计约束：
- 入口统一、账要一份：细胞与一式各自跑自己的律条，但“多重要”只由一式断言账 W 作权威
  （判据 CF：训练与提问都经 `记忆账.入流` 写同一份 W，见 记忆账.py）。
- 细胞生态没有 S/睡窗，状态里如实写"未定义"，不补一个假值。
- 一式断言按需推进（拍 n），不强制跑满 120 拍。
"""
from __future__ import annotations

import importlib.util
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
YISHI_HOST = os.path.join(BASE, "一式引擎", "05_宿主解释器_v5.2.py")
YISHI_SRC = os.path.join(BASE, "一式引擎", "01_一式源式主件_v5.txt")


def _load(路径, 名):
    spec = importlib.util.spec_from_file_location(名, 路径)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class 一式会话:
    """一式断言会话：真实宿主，可逐拍推进，暴露 醒/睡·S·轮。"""

    种类 = "一式断言"

    def __init__(self, 有锚=True, 课程=True, 压缩影子账=False, 影子日志上限=256):
        self.mod = _load(YISHI_HOST, "yishi_v52")
        self.env = self.mod.载主件(YISHI_SRC)
        if not 有锚:
            self.env["锚"]["ρ"] = 0.0
        self.eng = self.mod.宿主(self.env)
        self.批次 = list(self.mod.语流(有锚)) if 课程 else []
        self.总批 = len(self.批次)
        self.压缩影子账 = bool(压缩影子账)
        self.影子日志上限 = max(32, int(影子日志上限))
        self._睡后缓存 = {"剪": 0, "晋升": 0, "印证": 0, "混合": 0}

    def _推进宿主(self, 批):
        前睡 = self.eng.机.睡
        self.eng.拍(批)
        if self.压缩影子账:
            if 前睡 and not self.eng.机.睡:
                self._睡后缓存 = self.mod.睡后统计(self.eng)
            if not self.eng.机.睡:
                # 场域可用事件批重建；醒时旧账不影响后续律条，睡后统计已缓存。
                self.eng.账簿.clear()
            if len(self.eng.日志) > self.影子日志上限:
                del self.eng.日志[:-self.影子日志上限]

    def 拍(self, n=1):
        for _ in range(max(0, int(n))):
            if not self.批次:
                break
            self._推进宿主(self.批次.pop(0))
        return self.状态()

    def 外部拍(self, 批=None):
        """推进一批外部断言；空批仍执行主件全部律条。"""
        self._推进宿主(list(批 or []))
        return self.状态()

    def 状态(self):
        return {"种类": self.种类,
                "拍": self.eng.机.拍,
                "睡": self.eng.机.睡,
                "轮": self.eng.机.轮,
                "S": round(float(self.eng.S), 3),
                "状态行": self.mod.状态行(self.eng),
                "睡后": dict(self._睡后缓存) if self.压缩影子账 else self.mod.睡后统计(self.eng),
                "剩余批": len(self.批次)}

    def 落盘(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.状态(), f, ensure_ascii=False, indent=2)
        return path


class 细胞会话:
    """细胞生态适配器：包装既有 Sim，不改变其算法；睡窗如实标未定义。"""

    种类 = "细胞生态"

    def __init__(self, sim):
        self.sim = sim

    def 状态(self):
        alive = [c for c in self.sim.cells if getattr(c, "alive", False)]
        权 = [float(getattr(c, "w", 0.0)) for c in alive]
        中位 = sorted(权)[len(权) // 2] if 权 else None
        return {"种类": self.种类, "拍": self.sim.ev, "活胞": len(alive),
                "总胞": len(self.sim.cells), "库": len(self.sim.mem_react),
                "权中位": 中位, "睡": None,
                "状态行": f"细胞生态 · 拍{self.sim.ev} · 睡窗未定义"}


def 状态行(会话) -> str:
    s = 会话.状态()
    if s["种类"] == "一式断言":
        return f"{s['状态行']}  睡后={s['睡后']}"
    return s["状态行"]


if __name__ == "__main__":
    import tempfile
    s = 一式会话()
    print("初始：" + 状态行(s))
    s.拍(120)
    print("120 拍：" + 状态行(s))
    with tempfile.TemporaryDirectory() as td:
        print("落盘：" + s.落盘(os.path.join(td, "状态.json")))
