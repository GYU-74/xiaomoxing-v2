# -*- coding: utf-8 -*-
"""判据 DU4 验收：全扫的根授权只认总司令（令牌），请求体 g 只是意图。

四条：
  1. 无 Authorization：不是总司令，g=1 也不许开；
  2. 令牌不对：不算；
  3. 令牌对：才算（当次）；
  4. 路由真的先用这道门——g=1 而没令牌时直接 403，不是静默放行。
"""
import os, sys, tempfile, re, types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["XIAOMOXING_DATA"] = tempfile.mkdtemp(prefix="genquan_")

import 接口总线服务 as B

通过 = 0
总数 = 0


def 判(名, 条件, 附=""):
    global 通过, 总数
    总数 += 1
    print(("✓ " if 条件 else "✗ ") + 名 + (("  " + str(附)) if 附 and not 条件 else ""))
    if 条件:
        通过 += 1


cfg = {"令牌": "总司令的令"}


def 假头(h):
    return types.SimpleNamespace(headers=h)


判("游客（无 Authorization）不是总司令",
   B._是总司令(假头({}), cfg) is False)
判("令牌不对也不是", B._是总司令(假头({"Authorization": "Bearer 猜的"}), cfg) is False)
判("令牌对才是", B._是总司令(假头({"Authorization": "Bearer 总司令的令"}), cfg) is True)
判("大小写不敏感（bearer）",
   B._是总司令(假头({"Authorization": "bearer 总司令的令"}), cfg) is True)
判("夹带不算（Bearer x y）",
   B._是总司令(假头({"Authorization": "Bearer 总司令的令 多余"}), cfg) is False)
判("没设令牌时一律不是（默认拒入）",
   B._是总司令(假头({"Authorization": "Bearer anything"}), {"令牌": ""}) is False)

源 = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "接口总线服务.py"), encoding="utf-8").read()
段 = 源[源.index("全扫, 原值 = _显式全扫"):]
段 = 段[:段.index("模式 = ")]
判("路由先核令牌再认 g", "_是总司令(self, type(self).cfg)" in 段, 段[:80])
判("没令牌不许静默放行（403）", "403" in 段 and "全扫需要总司令授权" in 段)

print("%d/%d 通过" % (通过, 总数))
sys.exit(0 if 通过 == 总数 else 1)
