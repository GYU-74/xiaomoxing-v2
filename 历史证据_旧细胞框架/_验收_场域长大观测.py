#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DD：长大观测（只读，不设阈值、不改账）。

三项：分解独立性（借维占比）、组合自证（自带维命中率/覆盖稳定率）、
材料自己长（实时占比/重复使用率）。数据为空给 null，不伪装成 0 或 100%。
"""
import importlib.util
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
样例问 = ["编程是什么", "红色的衣服在夕阳下变暗了", "小模型怎么记住一件事",
          "为什么光照会影响颜色判断", "表格行列怎么统计"]


def _载(名, 路径):
    spec = importlib.util.spec_from_file_location(名, 路径)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _比(部分, 全体):
    return None if not 全体 else round(部分 / 全体, 4)


def 观测():
    m = _载("bus_dd", os.path.join(BASE, "接口总线服务.py"))
    账 = m._记账()
    日志 = 账.日志
    行们 = []
    if os.path.isfile(日志):
        for x in open(日志, encoding="utf-8"):
            x = x.strip()
            if not x:
                continue
            try:
                行们.append(json.loads(x))
            except Exception:
                continue
    报告 = {"日志行数": len(行们)}
    if not 行们:
        报告.update({"说明": "账为空，三项指标均为 null（不伪装成 0）",
                     "借维占比": None, "自带维命中率": None,
                     "覆盖稳定率": None, "实时材料占比": None, "重复使用率": None})
        return 报告, m

    # DD1 分解独立性：借维占比
    问们 = [x.get("文") for x in 行们 if x.get("源") == "真人" and x.get("文")][-8:] or 样例问
    借总 = 维总 = 0
    逐句 = []
    for q in 问们:
        维, 源 = m._先分解(q)
        if not 维:
            continue
        借 = sum(1 for k in 维 if str(k).startswith("文"))
        借总 += 借
        维总 += len(维)
        逐句.append({"问": q[:30], "维数": len(维), "借维": 借, "分解源": 源})
    报告["借维占比"] = _比(借总, 维总)
    报告["逐句"] = 逐句

    # DD2 自带维命中率 / 命中可分解率
    候选句 = []
    for q in 问们[:5]:
        try:
            r = m._load_mr().天花板检索(q, os.path.join(m.DATA, "分子链库"), top=5)
        except Exception:
            continue
        for h in r.get("命中") or []:
            句 = h.get("句", "")
            if 句 and 句 not in 候选句:
                候选句.append(句)
    自成 = sum(1 for s in 候选句 if (账.读W(s).get("维表") or {}))
    可分 = 0
    for s in 候选句[:12]:                 # 只抽前 12 条，避免观测本身太慢
        try:
            维, _ = m._先分解(s)
        except Exception:
            维 = {}
        if 维:
            可分 += 1
    报告["自带维命中率"] = _比(自成, len(候选句))
    报告["命中可分解率"] = _比(可分, min(len(候选句), 12))
    报告["命中样本"] = len(候选句)

    # DD2b 覆盖稳定率
    覆盖题 = {}
    for a in 账.宿主.缓:
        题 = getattr(a, "题", "")
        if str(getattr(a, "态", "")) == "覆盖":
            覆盖题.setdefault(题, []).append(a)
    稳 = 0
    for 题 in 覆盖题:
        同题 = [a for a in 账.宿主.缓 if getattr(a, "题", "") == 题]
        if 同题 and str(getattr(同题[-1], "态", "")) == "活":
            稳 += 1
    报告["覆盖题数"] = len(覆盖题)
    报告["覆盖稳定率"] = _比(稳, len(覆盖题))

    # DD3 材料自己长
    实时 = [x for x in 行们 if x.get("源") == "实时" and (x.get("文") or "").strip()]
    报告["实时材料占比"] = _比(len(实时), len(行们))
    复用 = 0
    for x in 实时[-50:]:
        try:
            if int(账.读W(x["文"]).get("入流次数") or 0) > 1:
                复用 += 1
        except Exception:
            continue
    报告["重复使用率"] = _比(复用, min(len(实时), 50))
    报告["实时样本"] = min(len(实时), 50)
    return 报告, m


def main():
    r1, _ = 观测()
    r2, _ = 观测()
    可复现 = all(r1.get(k) == r2.get(k) for k in
                 ("日志行数", "借维占比", "自带维命中率", "覆盖稳定率",
                  "实时材料占比", "重复使用率"))
    print(json.dumps(r1, ensure_ascii=False, indent=2))
    print("\n可复现：%s" % ("是" if 可复现 else "否"))
    通过 = 0
    未过 = 0

    def 判(ok, 名, 实测=""):
        nonlocal 通过, 未过
        if ok:
            通过 += 1
            print("[通过] %s %s" % (名, 实测))
        else:
            未过 += 1
            print("[未过] %s %s" % (名, 实测))

    src = open(os.path.join(BASE, "_验收_场域长大观测.py"), encoding="utf-8").read()
    判(("chat_" + "query(") not in src and ("账." + "入流(") not in src
       and ("权重库" + ".json") not in src.replace("不改权重库", ""),
       "DD0 只读：不调对话、不入流、不改权重库配置")
    判(r1.get("说明") or r1.get("日志行数", 0) > 0, "DD1-3 能算出观测报告",
       {"日志行数": r1.get("日志行数")})
    判(可复现, "DD4 同一份账两次运行结果一致")
    判(all(k in r1 for k in ("借维占比", "自带维命中率", "覆盖稳定率",
                             "实时材料占比", "重复使用率")),
       "DD5 五项指标字段齐全（空账时为 null，不伪装）")
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
