# -*- coding: utf-8 -*-
"""探针（TA 12-31 01:15 四问）：扣到 −10 的负值在现码里流到了哪。只读现码，不改。"""
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from 记忆账 import 记忆账
root = tempfile.mkdtemp(prefix="eva_探针负值_")
try:
    a = 记忆账(root)
    a.入流("去公园散步", 源="真人", 权=1.0, 差分得到=3.0)          # 别的类
    a.入流("想要却得不到", 源="真人", 权=1.0, 差分得到=0.0)        # 同类（共享「想要」）
    for 回 in range(1, 11):
        a.入流("想要就得到", 源="真人", 权=1.0, 维={"回": 回}, 差分得到=1.0, 差分得到来源="探针:想要就得到")
    读 = a.事件差分读数("想要就得到", 源="真人")
    def 权(文): return [round(float(getattr(s, "权", 0.0) or 0.0), 4) for s in a.取断言(文)]
    同 = a.事件差分读数("想要却得不到", 源="真人")
    借 = a.E8借路("想要就去公园")
    出 = {
        "这件事最近暂时得数": 读["最近暂时得数"], "这件事最后一回": 读["明细"][-1],
        "这件事十个回的权": 权("想要就得到"),
        "别的类「去公园散步」的权": 权("去公园散步"),
        "同类「想要却得不到」的权": 权("想要却得不到"), "同类最近暂时得数": 同["最近暂时得数"],
        "新事「想要就去公园」来借": {"状态": 借.get("状态"), "得到": 借.get("得到"),
             "借来系数": 借.get("借来系数"),
             "前例": [(x.get("文"), x.get("借来系数"), x.get("借后暂时得数")) for x in (借.get("前例") or [])]},
    }
    print(json.dumps(出, ensure_ascii=False, indent=1))
    with open(os.path.join(HERE, "探针_负值流到哪_纯新版复跑证据_2026-12-31.json"), "w", encoding="utf-8") as f:
        json.dump(出, f, ensure_ascii=False, indent=2)
finally:
    shutil.rmtree(root, ignore_errors=True)
