#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DI：对话里能直接动手（读文件/写文件），结果入账并进动作。"""
import importlib.util
import json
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

        r6, _ = m.chat_query("列目录：产出", None, "窗T")
        判(r6.get("答源") == "工具" and "a.txt" in str(r6.get("答") or ""),
           "DI6 列目录：真的列出文件与大小", {"答": str(r6.get("答"))[:24]})

        r7, _ = m.chat_query("执行命令：echo 未央姐姐", None, "窗T")
        判(r7.get("答源") == "工具" and "未央姐姐" in str(r7.get("答") or "")
           and "退出码 0" in str(r7.get("答") or ""),
           "DI7 执行命令：真的跑起来并回退出码", {"答": str(r7.get("答"))[:24]})

        r8, _ = m.chat_query("改代码：产出/a.txt|||蓝衣服和阳光|||蓝衣服和夕阳", None, "窗T")
        新文 = open(路径, encoding="utf-8").read()
        判("替换 1 处" in str(r8.get("答") or "") and "夕阳" in 新文,
           "DI8 改代码：只换那一段并报处数", {"答": str(r8.get("答"))[:30], "文": 新文})

        r9, _ = m.chat_query("改代码：产出/a.txt|||不存在的段|||随便", None, "窗T")
        判("未改动" in str(r9.get("答") or ""),
           "DI9 改代码：找不到就不动文件（不瞎写）", {"答": str(r9.get("答"))[:30]})

        dos9 = [x.get("做") for x in (r9.get("动作") or [])]
        判("改代码" in dos9 and "维比排序" not in dos9,
           "DI10 工具命令不跑检索、动作只写工具", {"动作": dos9})

        # DI11/DI12 锁闸：账里有锁断言时，工具不许动那个对象（判据 CZ）
        账.入流("契约：产出/a.txt 不许改", 源="契约", 权=1.0, 题="契约:产出/a.txt")
        前文 = open(路径, encoding="utf-8").read()
        r11, _ = m.chat_query("改代码：产出/a.txt|||夕阳|||朝霞", None, "窗T")
        _a11 = str(r11.get("答") or "")
        判(("被锁着" in _a11 or "否决" in _a11)
           and open(路径, encoding="utf-8").read() == 前文,
           "DI11 锁闸：契约锁住的对象，工具不动",
           {"答": str(r11.get("答"))[:24], "动作": [x.get("做") for x in r11.get("动作") or []]})
        r12, _ = m.chat_query("写文件：产出/c.txt|||没锁的能写", None, "窗T")
        判(os.path.isfile(os.path.join(TD, "产出", "c.txt")),
           "DI12 非锁对象照常动手", {"答": str(r12.get("答"))[:24]})

        # DI13/DI14 记忆边界：账只能生长，不能被覆盖/删除（这是根的定义，不是阈值）
        账径 = os.path.join(TD, "场域编程", "记忆账.jsonl")
        行前 = sum(1 for _ in open(账径, encoding="utf-8"))
        r13, _ = m.chat_query("写文件：场域编程/记忆账.jsonl|||全删了", None, "窗T")
        行们 = [x for x in open(账径, encoding="utf-8").read().splitlines() if x.strip()]
        完好 = all(json.loads(x) for x in 行们)          # 每一行仍是完整事件
        判("执行闸拦下" in str(r13.get("答") or "") and len(行们) >= 行前 and 完好,
           "DI13 不能覆盖记忆账（只追加，事件行仍完好）",
           {"答": str(r13.get("答"))[:24], "行前": 行前, "行后": len(行们)})
        r14, _ = m.chat_query("执行命令：rm -rf 场域编程", None, "窗T")
        判("执行闸拦下" in str(r14.get("答") or "") and os.path.isfile(账径),
           "DI14 不能删记忆账（拒绝且账还在）", {"答": str(r14.get("答"))[:24]})
        # DI16 提案与裁定都是账里的事件；执行柱不属于法院，只执行、不写判词（判据 DW）
        庭们 = ("无意识", "情绪", "事实", "知识", "现实", "显著性", "临时大法院")
        有 = {t: len(账.按题取活("判词:%s:场域编程/记忆账.jsonl" % t)) for t in 庭们}
        执行柱 = len(账.按题取活("判词:执行柱:场域编程/记忆账.jsonl"))
        # 分案器：写记忆账这一事件由 事实/现实/显著性 受案（相撞才上诉大法院），
        # 无意识/情绪对「写文件」没有管辖，就不该投票——不是固定六庭各出一次。
        判(有["事实"] >= 1 and 有["现实"] >= 1 and 有["显著性"] >= 1
           and 有["临时大法院"] >= 1 and 有["无意识"] == 0 and 有["情绪"] == 0
           and 执行柱 == 0,
           "DI16 分案器按事件管辖出判词：写文件→事实/现实/显著性受案、大法院裁相撞；无意识/情绪不管辖",
           {"各": 有, "执行柱": 执行柱})
        r15, _ = m.chat_query("读文件：场域编程/记忆账.jsonl", None, "窗T")
        判(r15.get("答源") == "工具" and bool(行们) and json.loads(行们[0]) is not None,
           "DI15 读记忆账是允许的（只读无害）", {"答源": r15.get("答源")})
        # 读这一事件只由现实庭（对象读得回）与显著性庭受案；事实庭不管辖（不改已有事实）。
        读案 = {t: len(账.按题取活("判词:%s:场域编程/记忆账.jsonl" % t))
                for t in ("事实", "现实", "显著性")}
        判(读案["现实"] >= 1 and 读案["显著性"] >= 1,
           "DI16b 读文件受案的是现实/显著性（同一对象、不同事件、管辖不同）", 读案)
    finally:
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
