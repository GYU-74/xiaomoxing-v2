#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DO：不假收敛——候选相撞时并列待证，冲突入账（多巴胺据此决定要不要再去看）。"""
import importlib.util
import os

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


def main():
    os.environ["XIAOMOXING_DATA"] = tempfile.mkdtemp(prefix="do_")
    spec = importlib.util.spec_from_file_location("bus_do", os.path.join(BASE, "接口总线服务.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)

    问 = {"苹果": 1.0, "水果": 1.0, "手机": 1.0}
    果 = {"苹果": 1.0, "水果": 0.9}
    机 = {"苹果": 1.0, "手机": 0.9}
    撞, 证 = m.相撞([果, 机], 问)
    判(撞 and 证["彼此"] < min(证["对问"]),
       "DO1 苹果（水果/手机）：两边都像问、彼此不像 → 相撞", 证)

    撞2, _ = m.相撞([果, {"苹果": 1.0, "水果": 0.9, "手机": 0.1}], 问)
    判(not 撞2, "DO2 两个候选同指一个解释 → 不算相撞（不误报）", {})

    撞3, _ = m.相撞([果], 问)
    判(not 撞3, "DO3 只有一个候选 → 不立案（不空转）", {})

    # DO6：问维有 7 个、候选各只带 3 维——三个相似必须在同一键集上算，否则量纲不同会误判
    问多 = {"苹果": 1.0, "水果": 1.0, "手机": 1.0, "外观": 1.0, "价格": 1.0, "口味": 1.0, "品牌": 1.0}
    撞4, 证4 = m.相撞([{"苹果": 1.0, "水果": 0.9, "口味": 0.8},
                        {"苹果": 1.0, "手机": 0.9, "品牌": 0.8}], 问多)
    判(撞4 and 证4["彼此"] < min(证4["对问"]),
       "DO6 问维多、候选维少也照判（三个相似同键集，量纲一致）", 证4)

    src = open(os.path.join(BASE, "接口总线服务.py"), encoding="utf-8").read()
    段 = src[src.index("def 相撞"):src.index("def chat_query")]
    判("阈值" not in 段.replace("不设阈值", "") and "<" in 段,
       "DO4 相撞只比大小，不设阈值", {"段长": len(段)})

    支 = src[src.index("elif 命中:"):src.index("片段, 片段说明")]
    判("并列待证" in 支 and "疑案：" in 支,
       "DO5 相撞时不拼成一句话：并列待证 + 疑案入账", {"段长": len(支)})
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
