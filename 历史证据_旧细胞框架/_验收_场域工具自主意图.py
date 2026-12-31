#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 CX：本机小模型语义意图层自主判断是否调用联网工具（零新常数）。"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
通过 = 未过 = 0


def 判(ok, 名, 实测="", 跳=""):
    global 通过, 未过
    if 跳:
        print("[跳过] %s（NOT_RUN：%s）" % (名, str(跳)[:120]))
        return
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def main():
    import group_chat as g
    import 句向量
    可用 = 句向量.可用()
    缺 = "" if 可用 else "模型库编码器不可用（仓库不含 模型库/，见报告第八节资产清单）"
    判(bool(可用), "CX0 前置：现有权重库编码器可用（借编码器做意图判别，不新造模型）", 跳=缺)

    # CX1 显式命令/关闭工具原样
    r = g.infer_local_tool_request("/web_search 天气", True)
    判(r and r.get("action") == "web_search" and r.get("reason") == "用户显式命令"
       and r.get("query") == "天气", "CX1 显式命令优先不变", r)
    判(g.infer_local_tool_request("现在人工智能领域有什么新进展？", False) is None
       and g.infer_local_tool_request("/web_search 天气", False) is None,
       "CX1b 关闭联网工具时任何意图都返回 None")

    # CX2 语义触发 + 本地不误触
    联 = g.infer_local_tool_request("现在人工智能领域有什么新进展？", True)
    判(联 and 联.get("action") == "web_research" and "语义意图" in str(联.get("reason"))
       and "联网原型" in str(联.get("reason")) and "本地原型" in str(联.get("reason"))
       and 联.get("query") == "现在人工智能领域有什么新进展",
       "CX2 无关键词自然问句由语义意图触发联网检索", 联, 跳=缺)
    天 = g.infer_local_tool_request("今天北京天气怎么样？", True)
    判(天 and 天.get("action") == "web_research" and "语义意图" in str(天.get("reason")),
       "CX2b 实时信息问句触发联网", 天, 跳=缺)
    本地 = ["编程是什么", "你还记得我们上次说的吗", "我们刚才聊到哪里了",
            "小模型的工作原理是什么", "帮我写一段代码"]
    误 = [q for q in 本地 if g.infer_local_tool_request(q, True) is not None]
    判(not 误, "CX2c 本地问答/记忆回忆句不误触发联网", {"误触发": 误}, 跳=缺)

    # CX3 编码器不可用时回落：语义问句返回 None，规则路径仍可用
    原 = 句向量.可用
    try:
        句向量.可用 = lambda *a, **k: False
        判(g.infer_local_tool_request("现在人工智能领域有什么新进展？", True) is None,
           "CX3 无编码器时语义问句返回 None，不抛异常")
        判((g.infer_local_tool_request("/web_search 天气", True) or {}).get("action") == "web_search",
           "CX3b 无编码器时显式命令规则路径仍可用")
    finally:
        句向量.可用 = 原

    # CX4 接入点
    src = open(os.path.join(BASE, "qt_app.py"), encoding="utf-8").read()
    判("infer_local_tool_request" in src and
       "parsed = infer_local_tool_request(prompt, enabled=use_tools)" in src,
       "CX4 单聊本地模型已接入语义意图总入口")

    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
