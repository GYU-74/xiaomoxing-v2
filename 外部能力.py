# -*- coding: utf-8 -*-
"""外部能力 SKILL 接口：技能搜索/工作 → 结果入流参与事件。

核心一句话：**它就是一个技能，搜索一个结果，参与事件。**
前台（对话/工作）调用外部能力，拿到的结果**入流**进记忆，不是代答完就丢。

纪律（判据 CN）：
- 独立开关：每个技能调用都要 `开=True`，默认拒。
- 结果必入流：搜索/工作的产物走 `账.入流`，源=技能名，成为新事件。
- 换能力只换 SKILL：注册表挂载，deepseek/图片/视频/搜索 同接口，不动模型。
- 调用≠事件：同一技能同一文重复搜索是调用，不涨权（判据 CM）。
"""
import os

注册表 = {}


def 注册(名, fn):
    """挂一个外部能力：fn(文, 配置) → 结果文本。"""
    注册表[名] = fn


def 调用(名, 文, 配置=None):
    """开关 + 注册检查 + 调用。返回 (结果, 原因)。"""
    cfg = 配置 or {}
    if not cfg.get("开"):
        return "", "开关未开"
    if 名 not in 注册表:
        return "", "未注册技能: " + 名
    try:
        return 注册表[名](文, cfg), ""
    except Exception as e:
        return "", "调用失败: %s" % e


def 搜索入流(账, 名, 文, 配置=None):
    """技能搜索 → 结果入流。返回 (入流结果, 原因)。结果必入流，不代答。"""
    结果, 因 = 调用(名, 文, 配置)
    if 因:
        return None, 因
    if not 结果:
        return None, "空结果"
    r = 账.入流(结果, 源=名, 权=float((配置 or {}).get("权", 1.0)))
    return r, ""


# ---- deepseek 样板（有 key 真调，无 key 可 mock） ----
def deepseek(文, cfg):
    key = cfg.get("api_key") or os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        if cfg.get("mock"):
            return "mock-deepseek:" + str(文)
        raise RuntimeError("缺 DEEPSEEK_API_KEY（或开 mock=True 走自测）")
    import json, urllib.request
    req = urllib.request.Request(
        "https://api.deepseek.com/v1/chat/completions",
        data=json.dumps({"model": cfg.get("model", "deepseek-chat"),
                         "messages": [{"role": "user", "content": str(文)}]}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=int(cfg.get("超时", 60))) as r:
        体 = json.loads(r.read().decode("utf-8"))
    return 体["choices"][0]["message"]["content"]


注册("deepseek", deepseek)
