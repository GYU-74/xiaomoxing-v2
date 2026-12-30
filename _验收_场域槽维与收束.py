# -*- coding: utf-8 -*-
"""判据 DT5／DT4／DT6 验收：槽维与收束、深度旋钮、窗口临权回落。

DT5 槽维：维不是预先写死的表——《X》＝作品、Y主演＝演员、Y改编＝改编、Y写过＝作者，
         出现几类就有几维；同槽即一条边；两条独立事件指向同一值才算收束。
DT4 深度：「快」只点种子层；数字＝最多几层；不给＝传到收束/前沿空。
DT6 窗口：窗口里的权是临时的（只有它此刻在场），工作做完回落到账里的真权。
"""
import os, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["XIAOMOXING_DATA"] = tempfile.mkdtemp(prefix="caowei_")

import 记忆账
import 接口总线服务 as B

通过 = 0
总数 = 0


def 判(名, 条件, 附=""):
    global 通过, 总数
    总数 += 1
    print(("✓ " if 条件 else "✗ ") + 名 + (("  " + str(附)) if 附 and not 条件 else ""))
    if 条件:
        通过 += 1


书句 = "张爱玲写过小说《色戒》。"
影句 = "《色戒》被李安改编成电影，梁朝伟主演。"

# —— DT5 抽槽：句式长出来，不是固定表
槽书 = 记忆账.抽槽(书句)
槽影 = 记忆账.抽槽(影句)
判("《X》→作品", 槽书.get("作品:色戒") == "作品", 槽书)
判("X写过→作者", 槽书.get("作者:张爱玲") == "作者", 槽书)
判("X改编→改编", 槽影.get("改编:李安") == "改编", 槽影)
判("X主演→演员", 槽影.get("演员:梁朝伟") == "演员", 槽影)
判("一条句能长出多类槽（不封顶）", len(槽影) >= 3, 槽影)

账 = B._记账()
账.入流(书句, 源="榜样")
账.入流(影句, 源="榜样")
账.入流("雪山上风很冷。", 源="榜样")

# —— DT5 收束：从「李安改编的电影」走到「色戒」，不靠字面重叠
r = B.chat_query("李安改编成电影的那本书叫什么")[0]
点 = r.get("点亮") or {}
判("同槽成边：灯从电影句走到书句", 点.get("层", 0) >= 1, 点.get("层"))
判("两条独立事件指向同一值＝收束", (点.get("收束") or {}).get("值") == "色戒", 点.get("收束"))
判("收束即停", 点.get("停止") == "converged", 点.get("停止"))
判("答报收束值", "色戒" in str(r.get("答") or ""), r.get("答"))
判("答源如实标点亮", r.get("答源") == "点亮", r.get("答源"))

# —— DT5 不猜：只有一条证据时不许收束
账2 = B._记账()
import tempfile as _tf
os.environ["XIAOMOXING_DATA"] = _tf.mkdtemp(prefix="caowei2_")
import importlib
importlib.reload(B)
账2 = B._记账()
账2.入流(影句, 源="榜样")
r2 = B.chat_query("李安改编成电影的那本书叫什么")[0]
判("只有一条证据不收束", ((r2.get("点亮") or {}).get("收束") or None) is None,
   (r2.get("点亮") or {}).get("收束"))

# —— DT4 深度：快 = 只点种子层，不越层收束
r3 = B.chat_query("李安改编成电影的那本书叫什么", 深度="快")[0]
判("快答：上限为 0", (r3.get("深度") or {}).get("上限") == 0, r3.get("深度"))
判("快答：没越层去收束", ((r3.get("点亮") or {}).get("收束") or None) is None,
   (r3.get("点亮") or {}).get("收束"))
r4 = B.chat_query("那部电影谁主演的", 深度=1)[0]
判("数字深度如实回传", (r4.get("深度") or {}).get("上限") == 1, r4.get("深度"))
判("实际层不超过上限", int((r4.get("深度") or {}).get("实际层") or 0) <= 1, r4.get("深度"))

# —— DT6 窗口临权回落
r5 = B.chat_query("《色戒》讲的是什么", 窗口="w1")[0]
回 = (r5.get("窗口") or {}).get("临权回落") or {}
判("窗口临权回落有条数", int(回.get("条数") or 0) >= 1, 回)
判("回落说明在（虚高不进记忆）", "真权" in str(回.get("说明") or ""), 回)

# —— DT7 不确定：多解并存就不硬选一个
os.environ["XIAOMOXING_DATA"] = tempfile.mkdtemp(prefix="caowei3_")
importlib.reload(B)
账3 = B._记账()
for s in (书句, 影句, "钱钟书写过小说《围城》。", "《围城》被黄蜀芹改编成电视剧。"):
    账3.入流(s, 源="榜样")
r6 = B.chat_query("哪些小说被改编成影视了")[0]
点6 = r6.get("点亮") or {}
判("多解并列：不止一个值够格", len(点6.get("多解") or []) >= 2, 点6.get("多解"))
判("两解都在答里", "色戒" in str(r6.get("答") or "") and "围城" in str(r6.get("答") or ""), r6.get("答"))
判("如实说没硬选", "不硬选" in str(r6.get("答") or ""), r6.get("答"))

# —— DT8 事件＞输出＋等反馈：输出挂续，下一轮接上（continue）
os.environ["XIAOMOXING_DATA"] = tempfile.mkdtemp(prefix="caowei4_")
importlib.reload(B)
账4 = B._记账()
账4.入流(书句, 源="榜样")
账4.入流(影句, 源="榜样")
r7 = B.chat_query("李安改编成电影的那本书叫什么")[0]
续7 = r7.get("续") or {}
判("输出挂待反馈口", str(续7.get("待反馈") or "").startswith("待反馈:"), 续7)
判("第一轮没有可接的", 续7.get("接上") == "", 续7)
r8 = B.chat_query("李安改编成电影的那本书叫什么")[0]
续8 = r8.get("续") or {}
判("下一轮接上上一轮", 续8.get("接上") == 续7.get("待反馈"), 续8)
判("接上有痕", any(a.get("做") == "续" for a in (r8.get("动作") or [])))

# —— DT9 追查要总司令同意：答可以当下一问，但不自动往下走
os.environ["XIAOMOXING_DATA"] = tempfile.mkdtemp(prefix="caowei5_")
importlib.reload(B)
账5 = B._记账()
账5.入流(书句, 源="榜样")
账5.入流(影句, 源="榜样")
r9 = B.chat_query("李安改编成电影的那本书叫什么", 窗口="w9")[0]
自 = r9.get("自问") or {}
判("临权在就有得追", 自.get("可追") is True and float(自.get("临权") or 0) > 0, 自)
判("下一问就是这一轮的答", str(自.get("下一问") or "").startswith("就是它：色戒"), 自)
r10 = B.chat_query("那部电影谁主演的", 窗口="w9")[0]
判("没同意就不自动追问", not any(a.get("做") == "同意续查" for a in (r10.get("动作") or [])))
r11 = B.chat_query("继续", 窗口="w9")[0]
判("一句同意才接着追", any(a.get("做") == "同意续查" for a in (r11.get("动作") or [])))

# —— DT10 反馈改路：说「不对」不是重问，是换一条支得住的
os.environ["XIAOMOXING_DATA"] = tempfile.mkdtemp(prefix="caowei6_")
importlib.reload(B)
账6 = B._记账()
for x in (书句, 影句, "钱钟书写过小说《围城》。", "《围城》被黄蜀芹改编成电视剧。"):
    账6.入流(x, 源="榜样")
r12 = B.chat_query("哪些小说被改编成影视了", 窗口="w10")[0]
r13 = B.chat_query("不对", 窗口="w10")[0]
判("说不对就改路（不重问原样）", str(r13.get("答")) != str(r12.get("答")), r13.get("答"))
判("改路留痕", bool((r13.get("改路") or {}).get("换")), r13.get("改路"))
判("动作里有反馈改路", any(a.get("做") in ("反馈改路", "改路") for a in (r13.get("动作") or [])))

print("%d/%d 通过" % (通过, 总数))
sys.exit(0 if 通过 == 总数 else 1)
