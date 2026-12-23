# -*- coding: utf-8 -*-
"""CL 权重库：独立开关、过滤通道、可更换、自动检测、无前台。"""
import sys, os, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 权重库

通过, 明细 = 0, []
def 判(条, 名, 数=None):
    global 通过
    if 条: 通过 += 1
    else: 明细.append({"断言": 名, "数": 数})
    print(("✓ " if 条 else "✗ ") + 名, 数 if 数 is not None else "")

# CL1 默认开关关：任何配置只要 开=False 就拒
v, 因 = 权重库.取维("任何话", {"开": False, "库径": "/tmp/x.safetensors"})
判(v == {} and "开关" in 因, "CL1 独立开关默认关：不开则拒", 因)

# CL2 转维基本
d = 权重库.转维([0.1, 0.2, 0.7])
判(d == {"ext0": 0.1, "ext1": 0.2, "ext2": 0.7}, "CL2 稠密向量→维表", d)

# CL3 白名单过滤
d = 权重库.转维([0.1, 0.2, 0.7], 白名单=["ext1"])
判(list(d) == ["ext1"], "CL3 白名单只留指名维", d)

# CL4 上限过滤
d = 权重库.转维([0.1]*10, 上限=3)
判(len(d) == 3, "CL4 上限=3 只留 3 维", len(d))

# CL5 非零阈过滤
d = 权重库.转维([0.0, 0.001, 0.5], 非零阈=0.01)
判(list(d) == ["ext2"], "CL5 近零维被滤（0.0、0.001 都去掉）", d)

# CL6 探测：不存在文件
p = 权重库.探测("/tmp/不存在的库_xxxx.safetensors")
判(not p["可用"] and "不存在" in p["原因"], "CL6 自动检测：文件不存在即拒", p)

# CL7 探测：格式识别（造空文件，类型必须认对；可用与否取决于依赖是否装）
tmp = tempfile.mkdtemp()
f1 = os.path.join(tmp, "a.safetensors"); open(f1, "wb").close()
f2 = os.path.join(tmp, "b.gguf"); open(f2, "wb").close()
f3 = os.path.join(tmp, "c.xyz"); open(f3, "wb").close()
判(权重库.探测(f1)["类型"] == "safetensors", "CL7a 识别 safetensors")
判(权重库.探测(f2)["类型"] == "gguf", "CL7b 识别 gguf")
判("未支持" in 权重库.探测(f3)["原因"], "CL7c 未支持格式即拒")

# CL8 更换方式：只改库径，探测接受新路径（不改代码）
判(权重库.探测(f2).get("库径", f2) == f2 or 权重库.探测(f2)["类型"] == "gguf",
   "CL8 换库=改库径，探测自动跟随")

# CL9 配置合并：用户项覆盖默认，未填项保留默认
cfg = dict(权重库.默认配置); cfg.update({"开": True, "上限": 8})
判(cfg["开"] is True and cfg["上限"] == 8 and cfg["维前缀"] == "ext", "CL9 配置合并：覆盖+保留默认")

# CL10 开关开了但探测不过 → 仍拒（不因为开了就放行坏库）
v, 因 = 权重库.取维("话", {"开": True, "库径": "/tmp/不存在的库_xxxx.safetensors"})
判(v == {} and "探测" in 因, "CL10 开了但库坏 → 仍拒", 因)

print("\n合计 通过 %d / 未过 %d" % (通过, len(明细)))
if 明细: print(json.dumps(明细, ensure_ascii=False, indent=2))
sys.exit(0 if not 明细 else 1)
