# -*- coding: utf-8 -*-
"""试算（TA 12-31 01:09：「你试试。想要就得到。期望1得到1,它就是0就是一个死数。系统就卡住了」）。

拿 Kimi 的差分比较器（提交 591a1ac6 的 记忆账.py）跑四种情形，只报数，不代裁：
  A 想要就得到：期望 1、得到 1，同一件事连 8 回
  B 绝望：期望 1、得到 0，连 8 回
  C 吃饭：得到 6，连 8 回（对照 TA 12-29 的式子）
  D 想要就得到 8 回后，断供一回（得到 0）、再惊喜一回（得到 2）、再照旧一回（得到 1）
每回入流一条同文事件（维不同、各成维），读 事件差分读数 的逐回明细。
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
树 = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, 树)
from 记忆账 import 记忆账  # noqa: E402

键 = ("拍", "次数", "得到", "期待", "差", "扣", "暂时得数", "新期待")


def 跑(名, 列, 文):
    root = tempfile.mkdtemp(prefix="eva_试算_%s_" % 名)
    try:
        a = 记忆账(root)
        for 回, 得到 in enumerate(列, 1):
            a.入流(文, 源="真人", 权=1.0, 维={"回": 回}, 差分得到=float(得到),
                   差分得到来源="试算:%s" % 名)
        读 = a.事件差分读数(文, 源="真人")
        明 = [{k: x.get(k) for k in 键} for x in 读.get("明细", [])]
        return {"情形": 名, "事件": 文, "入流得到序列": 列, "状态": 读.get("状态"), "逐回": 明}
    finally:
        shutil.rmtree(root, ignore_errors=True)


出 = [
    跑("想要就得到", [1] * 8, "想要就得到"),
    跑("绝望", [0] * 8, "想要却得不到"),
    跑("吃饭", [6] * 8, "天天吃大米饭"),
    跑("先满足后断供再惊喜", [1] * 8 + [0, 2, 1], "想要就得到"),
]
out = os.path.join(HERE, "试算_想要就得到_纯新版复跑证据_2026-12-31.json")
with open(out, "w", encoding="utf-8") as f:
    json.dump(出, f, ensure_ascii=False, indent=2)
for 情 in 出:
    print("== %s ｜事件「%s」｜状态 %s" % (情["情形"], 情["事件"], 情["状态"]))
    print("  回  得到  期待    差   扣  暂时得数  新期待")
    for i, x in enumerate(情["逐回"], 1):
        print("  %-2d %5s %5s %5s %4s %8s %7s" % (i, x["得到"], x["期待"], x["差"], x["扣"], x["暂时得数"], x["新期待"]))
print("证据：", out)
