# -*- coding: utf-8 -*-
"""CN 外部能力：技能搜索一个结果参与事件。"""
import sys, os, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 外部能力, 记忆账

通过, 明细 = 0, []
def 判(条, 名, 数=None):
    global 通过
    if 条: 通过 += 1
    else: 明细.append({"断言": 名, "数": 数})
    print(("✓ " if 条 else "✗ ") + 名, 数 if 数 is not None else "")

账 = 记忆账.记忆账(tempfile.mkdtemp())

# CN1 开关关 → 拒
r, 因 = 外部能力.搜索入流(账, "deepseek", "老师", {"开": False})
判(r is None and "开关" in 因, "CN1 开关未开即拒", 因)

# CN2 未注册技能 → 拒
r, 因 = 外部能力.搜索入流(账, "不存在技能", "老师", {"开": True})
判(r is None and "未注册" in 因, "CN2 未注册技能即拒", 因)

# CN3 无 key 无 mock → 报缺 key
r, 因 = 外部能力.搜索入流(账, "deepseek", "老师", {"开": True})
判(r is None and "DEEPSEEK_API_KEY" in 因, "CN3 无key无mock报缺key", 因)

# CN4 mock 搜索 → 结果入流（源=deepseek）
r, 因 = 外部能力.搜索入流(账, "deepseek", "老师要是章鱼", {"开": True, "mock": True})
判(r is not None and r.get("源") == "deepseek", "CN4 mock搜索结果入流，源=deepseek", r)

# CN5 入流后读得到（结果进了记忆）
w = 账.读W("mock-deepseek:老师要是章鱼")
判(w["在册"], "CN5 搜索结果进记忆（读得到）", {"权": w["权"]})

# CN6 重复搜索同文 = 调用不涨权
w0 = 账.读W("mock-deepseek:老师要是章鱼")["权"]
r2, _ = 外部能力.搜索入流(账, "deepseek", "老师要是章鱼", {"开": True, "mock": True})
w1 = 账.读W("mock-deepseek:老师要是章鱼")["权"]
判(r2.get("调用") and abs(w1 - w0) < 1e-9, "CN6 重复搜索=调用不涨权", {"前": w0, "后": w1})

# CN7 不同文各成事件，权独立累加
外部能力.搜索入流(账, "deepseek", "月光好美", {"开": True, "mock": True})
判(账.读W("mock-deepseek:月光好美")["在册"], "CN7 新搜索成新事件")

# CN8 换能力只换 SKILL：注册一个假图片技能，同接口可用
外部能力.注册("图片mock", lambda 文, cfg: "图片结果:" + str(文))
r3, _ = 外部能力.搜索入流(账, "图片mock", "红色身影", {"开": True})
判(r3 is not None and r3.get("源") == "图片mock", "CN8 换能力只换SKILL，同接口入流", r3)

print("\n合计 通过 %d / 未过 %d" % (通过, len(明细)))
if 明细: print(json.dumps(明细, ensure_ascii=False, indent=2))
sys.exit(0 if not 明细 else 1)
