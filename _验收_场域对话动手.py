#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DI：对话里能直接动手（读文件/写文件），结果入账并进动作。"""
import importlib.util
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TD = tempfile.mkdtemp(prefix="di_")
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
    os.environ["XIAOMOXING_DATA"] = TD
    spec = importlib.util.spec_from_file_location("bus_di", os.path.join(BASE, "接口总线服务.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    try:
        r1, _ = m.chat_query("写文件：产出/a.txt|||未央姐姐，蓝衣服和阳光。", None, "窗T")
        路径 = os.path.join(TD, "产出", "a.txt")
        判(r1.get("答源") == "工具" and os.path.isfile(路径)
           and open(路径, encoding="utf-8").read() == "未央姐姐，蓝衣服和阳光。",
           "DI1 对话里写文件：真的落盘了",
           {"答": r1.get("答"), "存在": os.path.isfile(路径)})

        r2, _ = m.chat_query("读文件：产出/a.txt", None, "窗T")
        判(r2.get("答源") == "工具" and "未央姐姐" in str(r2.get("答") or ""),
           "DI2 对话里读文件：真的读回内容", {"答": str(r2.get("答"))[:20]})

        dos = [x.get("做") for x in (r2.get("动作") or [])]
        判("读文件" in dos, "DI3 动作里写明读了文件（先说再做）", {"动作": dos})

        账 = m._记账()
        句 = "未央姐姐，蓝衣服和阳光"          # 入流按句切，句尾的 。 会被切掉
        W = 账.读W(句)
        判(int(W.get("在册") or 0) >= 1, "DI4 读到的内容进账（住户）",
           {"在册": W.get("在册"), "权": round(float(W.get("权") or 0), 3)})

        权值 = r2.get("权值") or []
        判(bool(权值) and all(isinstance(x.get("权"), float) for x in 权值),
           "DI5 权值是纯浮点数，不套壳",
           {"例": [x.get("权") for x in 权值[:3]]})
    finally:
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
