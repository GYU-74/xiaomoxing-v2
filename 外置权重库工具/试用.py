# -*- coding: utf-8 -*-
"""外置权重库工具 · 最小实验台（不写生产账，不下载任何权重）。

用途：让外部审核方在**没有大权重文件**的机器上，也能把「挂载—过滤—换库—入流」
这条口径亲手跑一遍，并看到哪一步会拒、拒的理由是什么。

跑法：
    python3 外置权重库工具/试用.py

验的是四件事（每条只验自己那一层，不合成总分）：
1. 探测：库不在／目录缺件／缺依赖，都返回 可用=False 与具体原因，不静默当可用。
2. 过滤：白名单 → 非零阈 → 上限 三层闸；外部库按 |值| 取强项（不按下标截断）。
3. 换库：同内容指纹沿用原前缀，换库撞前缀自动改用 `<前缀>2_`；表落临时目录。
4. 外接器：默认关即拒；开了才跑；结果统一 {文,维,证据,产物}；调用产物入流可查。

真权重库怎么挂：把 `model.onnx` + `vocab.txt`（或 `vision.onnx`）放进
`模型库/<名字>/`，在仓根的 `权重库.json` 写
`{"开": true, "库径": "模型库/<名字>"}`，再跑
`python3 外置权重库工具/试用.py --列举` 看只读清单。
"""
import json
import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import 权重库  # noqa: E402
import 外接器  # noqa: E402

_过 = _未过 = 0
_行 = []


def 记(项, 成, 实):
    global _过, _未过
    if 成:
        _过 += 1
    else:
        _未过 += 1
    _行.append("[%s] %s｜%s" % ("通过" if 成 else "未过", 项, 实))


def _临时库(名, 内容):
    """造一个假权重目录：只验格式识别与指纹，不冒充能取向量。"""
    d = tempfile.mkdtemp(prefix="外部库_%s_" % 名)
    with open(os.path.join(d, "model.onnx"), "wb") as f:
        f.write(内容)
    with open(os.path.join(d, "vocab.txt"), "w", encoding="utf-8") as f:
        f.write("[PAD]\n[UNK]\n[CLS]\n[SEP]\n")
    return d


def main(列举=False):
    if 列举:
        print(json.dumps(权重库.列举(), ensure_ascii=False, indent=2))
        return 0

    # 1 探测：三种不过都要给原因
    探 = 权重库.探测("/tmp/根本没有这个库")
    记("探测不存在的路径：可用=False 且报「文件不存在」",
     探["可用"] is False and 探.get("原因") == "文件不存在", 探)
    空 = tempfile.mkdtemp(prefix="空库_")
    探2 = 权重库.探测(空)
    记("探测空目录：可用=False 且报缺件",
     探2["可用"] is False and "缺" in str(探2.get("原因")), 探2)
    关 = 权重库.取维("随便一句话", {})
    记("默认关：取维直接拒，不静默返回空维当成功", 关 == ({}, "开关未开"), 关)

    # 2 三层过滤：白名单 → 非零阈 → 上限
    向 = [0.0, 0.5, -0.02, 0.9, 0.03, 0.7]
    转 = 权重库.转维(向, "ext", 上限=2, 非零阈=0.05)
    记("转维三层闸：近零丢、超上限截、只留前两个合格维",
     转 == {"ext1": 0.5, "ext3": 0.9}, 转)
    强 = 权重库._转维强维(向, "ext", 上限=2, 非零阈=0.05)
    记("强维：按 |值| 取最大两项（下标 3、5），不按下标截断",
     强 == {"ext3": 0.9, "ext5": 0.7}, 强)
    白 = 权重库.转维(向, "ext", 白名单=["ext5"], 上限=64)
    记("白名单掌名：只留点名那一维", 白 == {"ext5": 0.7}, 白)

    # 3 换库前缀隔离（前缀表落临时目录，不碰仓）
    旧配置路径 = 权重库.配置路径
    tmp = tempfile.mkdtemp(prefix="前缀表_")
    权重库.配置路径 = os.path.join(tmp, "权重库.json")
    权重库._前缀表缓存.clear()
    try:
        甲 = _临时库("甲", b"AAAA" * 64)
        乙 = _临时库("乙", b"BBBB" * 64)
        p1 = 权重库._定前缀("词", "ext", 甲, ("model.onnx", "vocab.txt"))
        p2 = 权重库._定前缀("词", "ext", 甲, ("model.onnx", "vocab.txt"))
        p3 = 权重库._定前缀("词", "ext", 乙, ("model.onnx", "vocab.txt"))
        记("同一份库再来一次：前缀不变（认内容指纹，不认路径）", p1 == p2, [p1, p2])
        记("换库撞前缀：自动改用新前缀，两个库不混维", p3 == "ext2_", [p1, p3])
    finally:
        权重库.配置路径 = 旧配置路径
        权重库._前缀表缓存.clear()

    # 4 外接器：默认关即拒 → 开了才跑 → 结果结构统一 → 可入流
    外接器.注册("示例回声", lambda 请求, cfg: {"文": "回声：%s" % 请求,
                                               "维": {"字": 0.4, "声": 1.7},
                                               "证据": ["示例"]},
             描述="仅用于演示外接器口径，不联网", 开=False)
    拒 = 外接器.调用("示例回声", "喂")
    记("外接器默认关：只回原因，不抛给调用方", 拒[0] is None and 拒[1] == "开关未开", 拒)
    果, 因 = 外接器.调用("示例回声", "喂", {"开": True})
    记("开了才跑，且结果统一成 {文,维,证据,产物}、维夹在 0..1",
     not 因 and 果["文"] == "回声：喂" and 果["维"] == {"字": 0.4, "声": 1.0}
     and 果["产物"] is None, 果)

    class _假账:
        def __init__(self):
            self.行 = []

        def 入流(self, 文, **kw):
            self.行.append(dict(文=文, **kw))
            return {"文": 文, "源": kw.get("源"), "维": kw.get("维")}

    账 = _假账()
    包, 因2 = 外接器.调用入流(账, "示例回声", "第二次", {"开": True})
    记("调用即事件：结果进传入的那份账（本脚本用假账，不写生产记忆）",
      not 因2 and len(账.行) == 1 and 账.行[0]["源"] == "示例回声", 账.行)

    print("\n".join(_行))
    print("\n汇总：%d／%d%s" % (_过, _过 + _未过,
                            "" if not _未过 else "（有未过，见上）"))
    return 0 if not _未过 else 1


if __name__ == "__main__":
    raise SystemExit(main(列举="--列举" in sys.argv))
