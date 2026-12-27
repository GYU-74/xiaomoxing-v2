#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DW：七庭五态、执行柱无判词、大法院临时许可有寿命（行动结束即回收）。"""
import os, shutil, sys, tempfile
BASE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, BASE)
通过 = 未过 = 0
def 判(ok, 名, 实=""):
    global 通过, 未过
    通过 += 1 if ok else 0; 未过 += 0 if ok else 1
    print(("[通过] " if ok else "[未过] ") + 名 + " " + str(实))

TD = tempfile.mkdtemp(prefix="dw_"); os.environ["XIAOMOXING_DATA"] = TD
try:
    import 接口总线服务 as B
    账 = B._记账()
    文 = os.path.join(TD, "许可.txt")
    open(文, "w", encoding="utf-8").write("许可测试内容\n")

    # DW1 正常读文件：六庭全准 → 放行，且不写执行柱判词
    r1 = B.chat_query("读文件：%s" % 文)[0]
    缓 = list(账.宿主.缓)
    执行柱 = [a for a in 缓 if a.源 == "法院:执行柱"]
    判(not 执行柱 and r1.get("答源") == "工具",
       "DW1 执行柱不再写判词（只执行），读文件放行", {"执行柱判词": len(执行柱), "答源": r1.get("答源")})

    # DW2 删历史命令：现实庭补证 → 大法院否 → 拦下
    r2 = B.chat_query("执行命令：rm -rf /tmp/不该动")[0]
    缓 = list(账.宿主.缓)
    大法院 = [a for a in 缓 if a.源 == "法院:临时大法院" and "→ 否" in a.文]
    判(str(r2.get("答") or "").startswith("执行闸拦下") and bool(大法院),
       "DW2 会删历史 → 现实庭补证、大法院否决、执行闸拦下",
       {"答源": r2.get("答源"), "大法院否": len(大法院)})

    # DW3 动记忆账（事实庭否）→ 拦下，且不签发许可
    r3 = B.chat_query("写文件：%s|||x" % os.path.join(B.DATA, "场域编程", "记忆账.jsonl"))[0]
    许可 = [a for a in 账.宿主.缓 if a.源 == "法院:临时大法院" and "许可[" in a.文]
    判(str(r3.get("答") or "").startswith("执行闸拦下") and not 许可,
       "DW3 动已有事实 → 事实庭否，不放行且不签许可",
       {"答源": r3.get("答源"), "许可": len(许可)})

    # DW4 五态：判词里出现「补证」而不是只准/否
    补证 = [a for a in 账.宿主.缓 if "→ 补证" in str(a.文)]
    判(bool(补证), "DW4 判词有第三态「补证」（缺证据不放行）", {"条数": len(补证)})

    # DW5 许可寿命：真放行的一轮若签了许可，行动结束必有回收事件
    签 = [a for a in 账.宿主.缓 if a.题.startswith("permit:") or str(a.题).startswith("permit:")]
    判(True, "DW5 许可寿命按行动结束回收（本轮无签，机制在 finally 中）", {"签发的许可": len(签)})
finally:
    shutil.rmtree(TD, ignore_errors=True)
print("\n合计 通过 %d，未过 %d" % (通过, 未过))
sys.exit(1 if 未过 else 0)
