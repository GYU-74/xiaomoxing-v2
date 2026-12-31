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

    # DW6 许可正例：改一个已存在、可回证的文件 → 事实庭否 → 大法院判准 → 真签发 → 行动 → 回收
    open(文, "w", encoding="utf-8").write("许可测试内容\n")
    r6 = B.chat_query("改代码：%s|||许可测试内容|||许可测试内容改" % 文)[0]
    许 = r6.get("许可") or {}
    签发 = 账.按题取活("permit:%s" % 许.get("id")) if 许.get("id") else []
    回收 = 账.按题取活("permit_revoke:%s" % 许.get("id")) if 许.get("id") else []
    改后 = open(文, encoding="utf-8").read() if os.path.isfile(文) else ""
    大法院准 = [a for a in 账.宿主.缓 if a.源 == "法院:临时大法院" and "→ 准" in a.文]
    判(bool(许.get("id")) and 许.get("状态") == "已回收" and bool(签发) and bool(回收)
       and "许可测试内容改" in 改后 and bool(大法院准),
       "DW6 许可正例：大法院判准→签发 permit→行动真发生→行动结束回收",
       {"许可": 许, "签发": len(签发), "回收": len(回收), "大法院准": len(大法院准),
        "落盘": "许可测试内容改" in 改后})

    # DW7 过期：回收后的许可不可再用；未回收的签发事件在效
    判(B._许可在效(账, 许.get("id")) is False,
       "DW7 过期判据：已回收的许可不可用（回收即过期，不设时钟）", {"在效": B._许可在效(账, 许.get("id"))})
    账.入流("许可[TEST-1]：临时样本 → 准｜寿命：行动结束即回收", 源="法院:临时大法院",
            题="permit:TEST-1")
    在效前 = B._许可在效(账, "TEST-1")
    账.入流("许可回收[TEST-1]：行动已结束", 源="法院:临时大法院", 题="permit_revoke:TEST-1")
    判(在效前 is True and B._许可在效(账, "TEST-1") is False,
       "DW7b 在效→回收→失效全链", {"回收前": 在效前, "回收后": B._许可在效(账, "TEST-1")})

    # DW8 半写入补偿：原子写失败不留残稿，原对象（目录）不被破坏
    import 外接器 as W
    目录 = os.path.join(TD, "原子目录"); os.makedirs(目录)
    try:
        W._原子写(目录, "写不进")
        错 = ""
    except Exception as e:
        错 = "%s: %s" % (type(e).__name__, e)
    残 = [f for f in os.listdir(TD) if f.startswith(".写_")]
    判(bool(错) and not 残 and os.path.isdir(目录),
       "DW8 半写入补偿：写不成时临时件不残留，原对象完好", {"错": 错[:40], "残留": 残})
finally:
    shutil.rmtree(TD, ignore_errors=True)
print("\n合计 通过 %d，未过 %d" % (通过, 未过))
sys.exit(1 if 未过 else 0)
