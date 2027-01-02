# -*- coding: utf-8 -*-
"""可支配词条培养皿：词条无权，真实事件发生时只参与构建当次场域集合。

登记、启停、检索和组合只写／读培养皿登记日志，不进入记忆账、不改变 W。
只有发生事件()会把培养引用放进当前事件场域，再经记忆账.入流记录真实事件。
行为判定在一式引擎/03b_可支配词条源式_v1.txt；本模块只做 I/O 与参数装配。
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path


def _canon(d):
    return json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha(d):
    return hashlib.sha256(_canon(d).encode("utf-8")).hexdigest()


class 词条支配器:
    def __init__(self, 账):
        self.账 = 账
        self.件 = Path(账.日志).with_name("词条培养皿.jsonl")
        self._律 = None
        self._安装视图()

    def _安装视图(self):
        self.账.注册视图("词条目录", self.目录,
                         "无权培养皿目录；登记与启停不写记忆账")
        self.账.注册视图("可支配词条", self.取用,
                         "只返回培养材料；不自动入流、不赋权、不建事件场")

    def _载律(self):
        if self._律 is not None:
            return self._律
        root = Path(__file__).resolve().parent / "一式引擎" / "03b_可支配词条源式_v1.txt"
        律 = {}
        with root.open(encoding="utf-8") as f:
            for raw in f:
                行 = raw.strip()
                if not 行.startswith("律 "):
                    continue
                段 = 行[2:].split("‖")
                律[段[0].strip()] = [x.strip() for x in 段[1:] if x.strip()]
        必需 = {"词条登记判定", "词条支配判定", "词条取用判定", "词条组合判定", "事件场域构建"}
        if set(律) != 必需:
            raise ValueError("可支配词条家语律不完整")
        self._律 = {k: self.账.宿主.编译(v) for k, v in 律.items()}
        return self._律

    def _跑(self, 名, 值):
        self._载律()
        入 = self.账.一式.mod.Dot(copy.deepcopy(值))
        ns = {"入": 入, "机": self.账.宿主.机}
        self.账.宿主.跑律(名, self._律[名], ns)
        return copy.deepcopy(入._d)

    @staticmethod
    def _词条指纹(词条, 正文, 来源URL, 素材=None):
        return _sha({"词条": str(词条).strip(), "正文": str(正文).strip(),
                     "来源URL": str(来源URL).strip(), "素材": 素材 or None})

    def _追加(self, 元):
        self.件.parent.mkdir(parents=True, exist_ok=True)
        with self.件.open("a", encoding="utf-8") as f:
            f.write(json.dumps(元, ensure_ascii=False) + "\n")
            f.flush()
        return copy.deepcopy(元)

    def 登记(self, 词条, 正文, *, 来源, 来源URL, 权利="UNKNOWN", 作者="",
             标签=(), 别名=(), 范围=(), 类型="百科", 素材=None):
        词条, 正文 = str(词条 or "").strip(), str(正文 or "").strip()
        指纹 = self._词条指纹(词条, 正文, 来源URL, 素材)
        ID = "LEX-" + 指纹[:16]
        判 = self._跑("词条登记判定", {
            "词条": 词条, "正文": 正文, "来源": str(来源 or ""),
            "来源URL": str(来源URL or ""), "权利": str(权利 or "UNKNOWN")})
        if not 判.get("可登记"):
            raise ValueError("词条缺必要字段，未写入：" + str(判.get("登记因")))
        元 = {"词条ID": ID, "词条": 词条, "正文": 正文,
              "来源": str(来源), "来源URL": str(来源URL), "权利": str(权利 or "UNKNOWN"),
              "作者": str(作者 or ""), "标签": [str(x) for x in 标签 if str(x)],
              "别名": [str(x) for x in 别名 if str(x)], "范围": [str(x) for x in 范围 if str(x)],
              "类型": str(类型 or "百科"), "素材": copy.deepcopy(素材),
              "内容指纹": 指纹, "状态": 判["状态"], "可支配": bool(判["可支配"]),
              "词条自身无权": True, "只作培养皿": True, "动作": "登记"}
        return self._追加(元)

    def _日志(self):
        if not self.件.is_file():
            return []
        出 = []
        with self.件.open(encoding="utf-8") as f:
            for raw in f:
                try:
                    元 = json.loads(raw)
                except Exception:
                    continue
                if isinstance(元, dict) and 元.get("词条ID"):
                    出.append(元)
        return 出

    def 目录(self, 含历史=False):
        当前, 历史 = {}, []
        for 序, 元 in enumerate(self._日志(), 1):
            ID = str(元["词条ID"])
            合 = dict(当前.get(ID) or {})
            合.update(copy.deepcopy(元))
            合["培养记录序"] = 序
            当前[ID] = 合
            历史.append({"词条ID": ID, "动作": 元.get("动作"), "状态": 元.get("状态"),
                         "培养记录序": 序})
        组 = {}
        for ID, 元 in 当前.items():
            组.setdefault(str(元.get("词条") or ""), []).append((int(元.get("培养记录序") or 0), ID))
        for _, 们 in 组.items():
            们.sort()
            for i, (_, ID) in enumerate(们, 1):
                当前[ID]["修订号"] = i
        条目 = sorted(当前.values(), key=lambda x: (str(x.get("词条")), int(x.get("修订号") or 0)))
        return {"条目": 条目, "历史": 历史 if 含历史 else [], "历史数": len(历史),
                "培养皿日志": str(self.件), "第二事实库": False,
                "词条自身无权": True, "登记写入记忆账": False}

    def _找(self, ID):
        for 元 in self.目录()["条目"]:
            if 元.get("词条ID") == ID:
                return 元
        raise ValueError("没有该词条：" + str(ID))

    def 支配(self, ID, 动作, *, 原因="", 操作者="总司令"):
        元 = self._找(ID)
        判 = self._跑("词条支配判定", {"动作": str(动作 or "")})
        if not 判.get("支配成功"):
            raise ValueError("未知支配动作：" + str(动作))
        新 = copy.deepcopy(元)
        新.update({"动作": str(动作), "状态": 判["新状态"],
                   "可支配": 判["新状态"] == "可支配", "支配原因": str(原因 or ""),
                   "操作者": str(操作者 or "总司令"), "历史保留": True,
                   "词条自身无权": True})
        self._追加(新)
        return {"词条ID": ID, "状态": 判["新状态"], "历史保留": True,
                "词条自身无权": True, "写入记忆账": False}

    def 取用(self, 任务, *, 任务域=""):
        任务 = str(任务 or "").strip()
        查询 = 任务[3:].strip() if 任务.startswith("词条:") else 任务
        命中 = []
        for 元 in self.目录()["条目"]:
            名们 = [str(元.get("词条") or ""), str(元.get("词条ID") or "")] + list(元.get("别名") or [])
            if not any(n and n in 查询 for n in 名们):
                continue
            判 = self._跑("词条取用判定", {"状态": 元.get("状态"),
                                          "范围": list(元.get("范围") or []), "任务域": str(任务域 or "")})
            if not 判.get("可取"):
                continue
            出 = copy.deepcopy(元)
            出.update({"可取": True, "词条自身无权": True, "自动入流": False})
            命中.append(出)
        return {"任务": 任务, "条目": 命中, "命中": len(命中),
                "全扫": False, "来源": "无权培养皿只读视图", "自动入流": False}

    def 组合(self, IDs, *, 任务=""):
        条目 = [self._找(x) for x in IDs]
        判 = self._跑("词条组合判定", {"条目们": 条目})
        if not 判.get("可组合"):
            raise ValueError("组合要求至少两条且全部处于可支配状态")
        引用 = list(判["组合引用"])
        return {"组合ID": "LEXC-" + _sha({"引用": 引用, "任务": str(任务 or "")})[:16],
                "引用": 引用, "任务": str(任务 or ""), "原文拼接": False,
                "词条自身无权": True, "自动入流": False}

    def 发生事件(self, 事件文, IDs, *, 任务域="", 源="真人", 权=None, 维=None,
                 题=None, 链=None, 原件=None):
        事件文 = str(事件文 or "").strip()
        条目 = [self._找(x) for x in IDs]
        判 = self._跑("事件场域构建", {"事件文": 事件文, "条目们": 条目,
                                      "任务域": str(任务域 or "")})
        if not 判.get("可建场"):
            raise ValueError("事件文为空、词条不可用或任务域不符；未写入事件")
        场域 = {"输入": 事件文, "培养词条": copy.deepcopy(判["培养引用"]),
                "词条自身无权": True, "权来源": "仅当前真实事件"}
        行 = self.账.入流(事件文, 源=源, 权=权, 维=维, 题=题, 链=链,
                         原件=str(原件 or 事件文), 场域=场域)
        return {"事件": 行, "场域集合": 场域, "词条自身无权": True,
                "事件数": 1, "培养词条数": len(判["培养引用"])}


def 挂载(账):
    """把同一套无权培养皿视图挂到现有记忆账；不创建第二个记忆账。"""
    if not hasattr(账, "词条支配"):
        账.词条支配 = 词条支配器(账)
    return 账.词条支配
