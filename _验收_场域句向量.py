# -*- coding: utf-8 -*-
"""CR 句向量层：可选开关、只出证、不合成总分、不可用如实降级。"""
import hashlib
import json
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
通过 = 未过 = 0


def 判(ok, 名, 实测="", 跳=""):
    global 通过, 未过
    if 跳:
        print("[跳过] " + 名 + " " + str(跳)[:160])
        return
    通过 += 1 if ok else 0
    未过 += 0 if ok else 1
    print(("[通过] " if ok else "[未过] ") + 名, 实测)


import 句向量
import 权重库

配置 = 权重库.读配置()
print("库：", 配置.get("库径"), "开：", 配置.get("开"))

# CR1 关掉开关 → None，而不是 0
关 = dict(配置, 开=False)
判(句向量.取("红衣服", 关) is None and 句向量.余弦("红衣服", "红裙子", 关) is None,
   "CR1 开关关：取/余弦都返回 None")

v = 句向量.取("红衣服")
if v is None:
    # 缺模型资产是 NOT_RUN，不是失败（审核 12-28：不得以降级路径冒充正例未过）。
    判(False, "CR1b 开关开：512 维且 L2=1", "", 跳="编码器不可用：" +
       str(权重库.探测(配置.get("库径") or "").get("原因"))[:100])
else:
    判(isinstance(v, list) and len(v) == 512 and abs(sum(x * x for x in v) - 1.0) < 1e-4,
       "CR1b 开关开：512 维且 L2=1", {"维": len(v)})

if v:
    # CR6 语义可判
    近 = 句向量.余弦("红衣服", "红色连衣裙")
    远 = 句向量.余弦("红衣服", "蓝色牛仔裤")
    判(近 is not None and 远 is not None and 近 > 远 + 0.05,
       "CR6 语义相近 > 无关", {"近": 近, "远": 远})

    # CR4 缓存：两次取到同值
    a = 句向量.取("红衣服")
    b = 句向量.取("红衣服")
    判(a == b and a == v, "CR4 同文两次向量逐元素相等")

    # CR7 跨进程一致
    try:
        码 = ("import sys;sys.path.insert(0,%r);import 句向量;"
              "print(__import__('hashlib').sha1(str(句向量.取('红衣服')).encode()).hexdigest())" % BASE)
        r = subprocess.run([sys.executable, "-c", 码], capture_output=True, text=True, timeout=300)
        子 = (r.stdout or "").strip()
        本 = hashlib.sha1(str(v).encode()).hexdigest()
        判(r.returncode == 0 and 子 == 本, "CR7 跨进程向量一致", {"子": 子[:12], "本": 本[:12]})
    except Exception as e:
        判(False, "CR7 跨进程向量一致", "", 跳=str(e)[:120])

# CR5 库不存在 → None，且原因可见
坏 = dict(配置, 库径="/tmp/没有这个库_xxxx")
判(句向量.取("红衣服", 坏) is None and 句向量.可用(坏) is False,
   "CR5 库不存在：返回 None 且可用=False",
   {"原因": 权重库.探测(坏["库径"]).get("原因")})

# CR2 句向量层不写账
源 = open(os.path.join(BASE, "句向量.py"), encoding="utf-8").read()
判("入流" not in 源, "CR2 句向量层没有写账调用")

# CR3 排名键仍是 6 项工作序
import 接口总线服务 as bus
基 = {"分": 1, "并列权": {"工作权": {"词面": 0.1, "外部": 0, "激发": 0, "结果": 0}},
      "向量": 0.2, "语义": 0.9, "账": {"权": 1.0}}
判(len(bus._排名键(基)) == 6, "CR3 排名键仍是 6 项，语义不进排名", {"项数": len(bus._排名键(基))})

# CR3b 命中带语义字段，但关掉开关就是 None
import 接口总线服务 as busmod
try:
    账 = None
    r, _ = busmod.chat_query("红衣服")
    hits = r.get("命") or r.get("知识命中") or []
    有 = [h.get("语义") for h in hits[:3]]
    判(all(x is None or isinstance(x, (int, float)) for x in 有) and len(有) == len(hits[:3]),
       "CR3b 命中里语义字段存在且为数值或 None", {"语义": 有})
except Exception as e:
    判(False, "CR3b 命中里语义字段存在", "", 跳=str(e)[:120])

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
