# -*- coding: utf-8 -*-
"""外置可选项（判据 FH）：外部权重库、作答源。

总司令 2027-01-02：「带上外置可选项，比如外部权重库工具选择接口，提供两个可选项。
让第三方检查：是否模型可以自由的选择不同的权重库或者联网以取得不同的答案。」

所以这里只做两件事：
  甲、**列**出可选的权重库与作答源（列不出＝UNKNOWN，不编造）；
  乙、**记**下这次选了什么（源＝命令，落 `输出/外置选择.json`）。

纪律：
  - 选择不改任何默认权、不入 W、不赋权、不写账行；它是「这一回用谁」，不是「谁更重要」。
  - 不自动选第一个：没选就是 `None`，不许替使用者挑。
  - 选不存在的库／源 → 直接拒，不降级、不猜。
"""
import importlib.util
import json
import os
import time

作答源们 = ("本地资料", "联网取回", "混合")


def _时():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


class 外置选择:
    def __init__(self, 根, 资源=None):
        self.根 = 根
        self.资源 = 资源 or os.path.dirname(os.path.abspath(__file__))
        self.件 = os.path.join(根, "输出", "外置选择.json")
        self._缓 = None

    # ---- 落盘 ----
    def _载(self):
        if self._缓 is not None:
            return self._缓
        初 = {"权重库": {"名": None, "来源": None, "时": None},
              "作答源": {"名": None, "来源": None, "时": None}}
        try:
            if os.path.isfile(self.件):
                with open(self.件, encoding="utf-8") as f:
                    初.update(json.load(f) or {})
        except Exception:
            pass
        self._缓 = 初
        return self._缓

    def _存(self):
        os.makedirs(os.path.dirname(self.件), exist_ok=True)
        tmp = self.件 + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._缓, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.件)

    # ---- 可选项甲：外部权重库 ----
    def 可选权重库(self, 列举=None):
        """列出现有外置权重库。列不出（模块缺／无条目）＝UNKNOWN，不当成空表。"""
        try:
            if 列举 is None:
                径 = os.path.join(self.资源, "权重库.py")
                if not os.path.isfile(径):
                    return {"候选": [], "状态": "UNKNOWN", "因": "权重库.py 不在资源目录"}
                spec = importlib.util.spec_from_file_location("_qbk", 径)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                列举 = mod.列举
            行们 = 列举() or []
        except Exception as e:
            return {"候选": [], "状态": "UNKNOWN", "因": "%s: %s" % (type(e).__name__, e)}
        候选 = []
        for x in 行们:
            if isinstance(x, dict):
                名 = x.get("名") or x.get("名称") or x.get("前缀") or x.get("路径")
                if 名:
                    候选.append({"名": str(名), "可用": bool(x.get("可用", True)),
                                 "启用": bool(x.get("启用", False))})
            elif isinstance(x, str) and x.strip():
                候选.append({"名": x.strip(), "可用": True, "启用": False})
        return {"候选": 候选, "状态": "READY" if 候选 else "UNKNOWN",
                "因": "" if 候选 else "没有可用条目"}

    def 选权重库(self, 名, 列举=None):
        """选定这一回用哪个外置库。不存在的名字直接拒；不改默认、不入 W。"""
        可 = self.可选权重库(列举=列举)
        名 = str(名 or "").strip()
        if 可["状态"] != "READY":
            raise ValueError("权重库列不出，不能选：%s" % 可.get("因"))
        if 名 not in {x["名"] for x in 可["候选"]}:
            raise ValueError("没有这个外置权重库：%s" % 名)
        d = self._载()
        d["权重库"] = {"名": 名, "来源": "命令", "时": _时()}
        self._存()
        return dict(d["权重库"])

    # ---- 可选项乙：作答源 ----
    def 可选作答源(self):
        return {"候选": list(作答源们), "状态": "READY"}

    def 选作答源(self, 名):
        """本地资料／联网取回／混合。只登记这一回，不改总线默认路由。"""
        名 = str(名 or "").strip()
        if 名 not in 作答源们:
            raise ValueError("作答源只能是 %s：%s" % ("／".join(作答源们), 名))
        d = self._载()
        d["作答源"] = {"名": 名, "来源": "命令", "时": _时()}
        self._存()
        return dict(d["作答源"])

    # ---- 当期选择 ----
    def 当前(self):
        d = self._载()
        return {"权重库": dict(d.get("权重库") or {}),
                "作答源": dict(d.get("作答源") or {}),
                "未选即空": (d.get("权重库") or {}).get("名") is None
                            and (d.get("作答源") or {}).get("名") is None}
