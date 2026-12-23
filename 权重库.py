# -*- coding: utf-8 -*-
"""权重库（可选项）：离线读取外部权重 → 取 embedding → 自动转维表。

纪律（判据 CL）：
- 独立开关：配置 `外部权重.开` 默认 False；不开则整条通路拒绝，不影响其它入流。
- 过滤通道：维名白名单 / 数量上限 / 非零阈，三层过滤，进来的维先过闸。
- 保留更换方式：换库只改配置 `外部权重.库径`，`探测` 自动识别格式，不改代码。
- 不在前台操作：只提供函数与配置项，无 UI、无前台按钮。
- 只借反馈（embedding 当维），不借推理（不让它代答）。
"""
import os

默认配置 = {"开": False, "库径": "", "层": "embed", "维前缀": "ext",
          "白名单": [], "上限": 64, "非零阈": 0.0, "源": "外部"}


def 探测(库径):
    """自动检测：文件在不在、什么格式、依赖齐不齐。返回 {"可用","类型","原因"}。"""
    if not 库径:
        return {"可用": False, "原因": "未配置库径"}
    if not os.path.isfile(库径):
        return {"可用": False, "原因": "文件不存在", "库径": 库径}
    扩 = os.path.splitext(库径)[1].lower()
    if 扩 == ".safetensors":
        try:
            import safetensors  # noqa: F401
            return {"可用": True, "类型": "safetensors"}
        except ImportError:
            return {"可用": False, "类型": "safetensors", "原因": "缺 safetensors 依赖"}
    if 扩 == ".gguf":
        try:
            import gguf  # noqa: F401
            return {"可用": True, "类型": "gguf"}
        except ImportError:
            return {"可用": False, "类型": "gguf", "原因": "缺 gguf 依赖"}
    return {"可用": False, "类型": 扩, "原因": "未支持的格式"}


def 转维(向量, 前缀="ext", 白名单=None, 上限=64, 非零阈=0.0):
    """稠密向量 → 维表，过三层过滤闸：白名单 → 非零阈 → 上限。"""
    出 = {}
    for i, x in enumerate(向量):
        名 = "%s%d" % (前缀, i)
        if 白名单 and 名 not in 白名单:
            continue
        v = float(x)
        if abs(v) <= float(非零阈):
            continue                      # 过滤近零维
        出[名] = v
        if len(出) >= int(上限):
            break                          # 过滤超维
    return 出


def 取维(文, 配置):
    """开关 → 探测 → 取向量 → 转维 全链路；任一步不过都返回 ({}，原因)。"""
    cfg = dict(默认配置)
    cfg.update(配置 or {})
    if not cfg["开"]:
        return {}, "开关未开"
    探 = 探测(cfg["库径"])
    if not 探["可用"]:
        return {}, "探测不可用: " + 探.get("原因", "")
    try:
        向量 = _取句向量(文, cfg)
    except Exception as e:
        return {}, "取向量失败: %s" % e
    return 转维(向量, cfg["维前缀"], cfg["白名单"], cfg["上限"], cfg["非零阈"]), ""


def _取句向量(文, cfg):
    """查 token embedding 表并平均（不走完整前向，不借推理）。

    依赖 safetensors/gguf 实际安装后实现；缺依赖时探测已先拦下。
    """
    raise NotImplementedError("依赖齐备后实现：safetensors/gguf 的 embed 查表平均")
