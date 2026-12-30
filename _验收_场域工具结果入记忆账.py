#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 CW：前台工具搜索结果进同一份记忆账（事件流），下次可直接联想。"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def _载(名, 路径):
    spec = importlib.util.spec_from_file_location(名, 路径)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    TD = tempfile.mkdtemp(prefix="cw_data_")
    os.environ["XIAOMOXING_DATA"] = TD
    try:
        bus = _载("bus_cw", os.path.join(BASE, "接口总线服务.py"))
        mat = [{"title": "测试网页", "url": "http://example.test/a",
                "content": "小模型工具搜索结果会进权重记忆。第二句说明实时抓取。",
                "kind": "已读正文"}]
        r, code = bus.chat_query("小模型工具搜索结果会进权重记忆", mat)
        入 = r.get("工具入流") or []
        判(code == 200 and 入 and 入[0].get("新入流", 0) >= 2,
           "CW1 工具文本按句进同一份记忆账（源=实时，W 是当前权态）", {"code": code, "工具入流": 入})
        账 = bus._记账()
        行们 = [json.loads(x) for x in open(账.日志, encoding="utf-8") if x.strip()]
        实时行 = [x for x in 行们 if x.get("源") == "实时"]
        判(any(x.get("题") == "实时:测试网页" for x in 实时行)
           and 账.读W("小模型工具搜索结果会进权重记忆")["在册"],
           "CW1b 日志可追溯：题=实时:<标题>，读W 在册", {"实时行": len(实时行)})
        判(all(k in r for k in ("答", "命", "层", "网页命中", "知识命中", "临时材料数",
                                "工具入流", "记忆命中")),
           "CW3 旧字段全保留并新增 工具入流/记忆命中")

        r2, code2 = bus.chat_query("小模型工具搜索结果会进权重记忆", mat)
        入2 = (r2.get("工具入流") or [{}])[0]
        判(code2 == 200 and 入2.get("新入流") == 0 and 入2.get("调用", 0) >= 2,
           "CW1c 重复工具结果只记调用不涨权", {"入流": 入2})

        r3, code3 = bus.chat_query("工具搜索结果会进权重记忆")
        回 = r3.get("记忆命中") or []
        判(code3 == 200 and 回 and "【记忆账】" in str(r3.get("答"))
           and "小模型工具搜索结果会进权重记忆" in str(r3.get("答"))
           and not (r3.get("网页命中") or []),
           "CW2 下次不联网也能从记忆账召回（无需全文搜网页）",
           {"记忆命中": len(回), "答": str(r3.get("答"))[:80]})

        r4, code4 = bus.chat_query("这张图什么颜色", [{
            "title": "图.bmp", "content": "图片材料内容不该进文本工具路径",
            "维": {"图.色": 0.5}, "kind": "图片附件"}])
        判(code4 == 200 and (r4.get("图入流") or []) and not (r4.get("工具入流") or []),
           "CW3b 带维图片材料仍走 图入流，不重复进文本工具路径",
           {"图入流": len(r4.get("图入流") or []), "工具入流": r4.get("工具入流")})
    finally:
        os.environ.pop("XIAOMOXING_DATA", None)
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
