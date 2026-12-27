# -*- coding: utf-8 -*-
"""判据 DT2 验收：灯里没答案时，模型自己借只读工具补证，再用新词点一次。

四条：
  1. 搜索关着时：不问不借，返回 自主工具={}，且不偷偷全扫；
  2. 搜索开着时：自己发起，结果按句入同一份账（源=搜索），不另立账；
  3. 回访点亮：用新词（色戒）再点一次，旧句被点亮，答非空；
  4. 留痕：动作里有一条「自主工具」，返回里带 自主工具{名,句}。
"""
import os, sys, tempfile, json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["XIAOMOXING_DATA"] = tempfile.mkdtemp(prefix="zizhu_")

import 接口总线服务 as B
import 外接器

通过 = 0
总数 = 0


def 判(名, 条件, 附=""):
    global 通过, 总数
    总数 += 1
    print(("✓ " if 条件 else "✗ ") + 名 + (("  " + str(附)) if 附 and not 条件 else ""))
    if 条件:
        通过 += 1


账 = B._记账()
账.入流("雪山上风很冷，和别的事无关。", 源="榜样")

# —— 1. 搜索关着：不借、不全扫
r = B.chat_query("那本我忘了名字的书叫什么")[0]
判("搜索关着时不自主调用", (r.get("自主工具") or {}) == {}, r.get("自主工具"))
判("搜索关着时不偷偷全扫", r.get("全扫允许") is False)
判("灯里没答案就不硬凑", (r.get("点亮") or {}).get("停止") in ("conflict", "no_seed", "frontier_empty"),
   (r.get("点亮") or {}).get("停止"))

# —— 2/3/4. 搜索开着：自主发起 → 入账 → 回访点亮
外接器.注册("搜索", lambda req, cfg: {"文": "《色戒》是张爱玲的小说，后来被改编成电影。"}, 开=True)
r = B.chat_query("那本我忘了名字的书叫什么")[0]
自 = r.get("自主工具") or {}
判("搜索开着时自己发起（不问人）", 自.get("名") == "搜索", 自)
判("结果按句入账", int(自.get("句") or 0) >= 1, 自)
新行 = [a for a in 账.宿主.缓 if str(getattr(a, "源", "")) == "搜索"]
判("入的是同一份账（源=搜索）", len(新行) >= 1, len(新行))
点 = r.get("点亮") or {}
判("回访点亮看见新词", any("色戒" in str(x) for x in (点.get("激活") or [])), 点.get("激活"))
判("回访后答非空", bool(str(r.get("答") or "").strip()), r.get("答"))
判("动作里留痕", any(a.get("做") == "自主工具" for a in (r.get("动作") or [])))

# —— 5. 灯里有答案时不该多此一举
r2 = B.chat_query("色戒是谁写的")[0]
判("灯里有答案就不再借工具", (r2.get("自主工具") or {}) == {}, r2.get("自主工具"))

print("%d/%d 通过" % (通过, 总数))
sys.exit(0 if 通过 == 总数 else 1)
