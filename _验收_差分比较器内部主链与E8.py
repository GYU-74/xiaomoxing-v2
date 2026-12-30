# -*- coding: utf-8 -*-
"""Python 内部默认新链＋E8／E1／E9 真实反例专项；不触正式记忆账。"""
import copy
import hashlib
import json
import os
import shutil
import sys
import tempfile
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

from 记忆账 import 记忆账, 默认差分尺
import 接口总线服务 as 总线

结果 = []
临时目录 = []


def 记(名, 过, 实测):
    结果.append({"项": 名, "过": bool(过), "实测": 实测})
    print(("[通过] " if 过 else "[未过] ") + 名 + " " +
          json.dumps(实测, ensure_ascii=False, default=str), flush=True)


def 新账(名):
    root = tempfile.mkdtemp(prefix="eva_internal_e8_" + 名 + "_")
    临时目录.append(root)
    return 记忆账(root), root


def 场景(名, fn):
    try:
        fn()
    except Exception as exc:
        记(名 + "_场景异常", False,
           {"异常": "%s: %s" % (type(exc).__name__, exc), "栈": traceback.format_exc()})


def 简借(r):
    return {"状态": r.get("状态"), "得到": r.get("得到"), "系数": r.get("借来系数"),
            "前例": [{"文": x.get("文"), "借前": x.get("借前暂时得数"),
                      "借后": x.get("借后暂时得数"), "不变": x.get("不变"),
                      "共享对键": x.get("共享对键"), "共享分子键": x.get("共享分子键")}
                     for x in r.get("前例") or []], "原因": r.get("原因")}


def 单多与反例():
    a, _ = 新账("单例")
    a.入流("小猫 温柔", 源="真人", 权=0.001, 差分得到=7)
    前 = a.事件差分读数("小猫 温柔", 源="真人")
    r = a.E8借路("小猫 乖巧")
    后 = a.事件差分读数("小猫 温柔", 源="真人")
    记("I01_E8单前例借7", r["状态"] == "READY" and r["得到"] == 7.0 and
       r["借来系数"] == [7.0], 简借(r))
    记("I02_E4借前借后来源得数不变", 前 == 后 and r.get("来源事件不变") is True,
       {"借前": 前, "借后": 后, "Trace不变": r.get("来源事件不变")})
    项 = r["前例"][0]
    记("I03_E8报告像哪件比什么", 项["文"] == "小猫 温柔" and
       bool(项.get("共享对键") or 项.get("共享分子键")) and
       "无固定topN" in r.get("比较", ""), {"比较": r.get("比较"), "前例": 项})

    b, _ = 新账("多例")
    b.入流("小猫 温柔", 源="真人", 权=0.001, 差分得到=7)
    b.入流("小猫 好看", 源="真人", 权=999.0, 差分得到=2)
    b.入流("小猫 凶", 源="真人", 权=123.0, 差分得到=-3)
    r = b.E8借路("小猫 乖巧")
    记("I04_E8多前例7加2减3得6", r["状态"] == "READY" and r["得到"] == 6.0 and
       sorted(r["借来系数"]) == [-3.0, 2.0, 7.0] and len(r["前例"]) == 3, 简借(r))
    记("I05_E8负向不双扣且旧权不作系数", r.get("旧权参与系数") is False and
       r["得到"] != 10.0 and r["得到"] != 16.0,
       {"得到": r.get("得到"), "旧权参与系数": r.get("旧权参与系数"),
        "来源浮点权": [0.001, 999.0, 123.0]})

    c, _ = 新账("空与未知")
    空 = c.E8借路("完全 新事")
    记("I06_E8无前例UNKNOWN不暗填", 空["状态"] == "UNKNOWN" and 空["得到"] is None and
       空["借来系数"] == [], 简借(空))
    c.入流("前例 缺数", 源="真人", 权=8)
    未 = c.E8借路("前例 新事")
    记("I07_E8前例缺得到UNKNOWN", 未["状态"] == "UNKNOWN" and 未["得到"] is None and
       "拒绝用旧权" in 未.get("原因", ""), 简借(未))
    c.入流("前例 自产答", 源="助手", 权=1, 差分得到=99)
    排 = c.E8借路("自产 新事")
    记("I08_E8系统自产答不作独立前例", 排["状态"] == "UNKNOWN" and
       any(x.get("源") == "助手" for x in 排.get("排除") or []),
       {"状态": 排["状态"], "排除": 排.get("排除")})


def 默认与持久化():
    a, root = 新账("默认")
    a.入流("默认 新链", 源="真人", 权=1, 差分得到=7)
    新 = a.读W("默认 新链")
    旧 = a.读W("默认 新链", 边差分尺=None)
    假 = a.读W("默认 新链", 边差分尺=False)
    记("I09_读W省略即新链显式OFF才旧对照", 新["边差分"]["状态"] == "READY" and
       旧["边差分"]["状态"] == "OFF" and 假["边差分"]["状态"] == "OFF",
       {"省略": 新["边差分"], "None": 旧["边差分"], "False": 假["边差分"]})

    原账 = 总线._记账
    try:
        总线._记账 = lambda: a
        r, code = 总线.chat_ingest("默认 自动", 权=1)
    finally:
        总线._记账 = 原账
    行 = r.get("入流") or {}
    记("I10_chat_ingest省略参数E8自动得到", code == 200 and 行.get("差分得到") == 7.0 and
       行.get("差分得到来源") == "E8前例暂时得数相加" and
       (r.get("E8借路") or {}).get("状态") == "READY",
       {"HTTP": code, "入流": 行, "E8": r.get("E8借路")})
    日志 = os.path.join(root, "场域编程", "记忆账.jsonl")
    with open(日志, encoding="utf-8") as f:
        原行 = [json.loads(x) for x in f if x.strip()]
    源前行 = [x for x in 原行 if x.get("文") == "默认 新链"]
    自动行 = [x for x in 原行 if x.get("文") == "默认 自动"]
    记("I11_E8自动得到与Trace真实入唯一日志", len(自动行) == 1 and
       自动行[0].get("差分得到") == 7.0 and
       (自动行[0].get("E8借路") or {}).get("来源事件不变") is True,
       {"自动行": 自动行, "日志数": len(原行)})
    b = 记忆账(root)
    重放行 = [x for x in b.事件史 if (x.get("原事件") or {}).get("文") == "默认 自动"]
    源后行 = [x for x in 原行 if x.get("文") == "默认 新链"]
    记("I12_E8重开重放一致且来源行不变", len(重放行) == 1 and
       重放行[0].get("得到") == 7.0 and
       (重放行[0].get("原事件") or {}).get("E8借路") == 自动行[0].get("E8借路") and
       源后行 == 源前行,
       {"重放得到": 重放行[0].get("得到") if 重放行 else None,
        "Trace一致": bool(重放行) and 重放行[0]["原事件"].get("E8借路") == 自动行[0].get("E8借路"),
        "来源行SHA256": hashlib.sha256(json.dumps(源前行, ensure_ascii=False, sort_keys=True).encode()).hexdigest()})


def E1与E9():
    for 得到, 回数, 首非正, 名 in ((7, 16, 14, "I13_E1得到7第14回起无正"),
                                  (6, 14, 12, "I14_E1得到6第12回起无正")):
        a, _ = 新账("E1_" + str(得到))
        for t in range(1, 回数 + 1):
            a.入流("重复 刺激%d" % 得到, 源="真人", 权=1, 维={"回": t}, 差分得到=得到)
        r = a.事件差分读数("重复 刺激%d" % 得到, 源="真人")
        数 = [x["暂时得数"] for x in r["明细"]]
        实际 = next((i + 1 for i, x in enumerate(数) if x <= 0 and all(y <= 0 for y in 数[i:])), None)
        期望 = ([7, -1, 6, -2, 5, -3, 4, -4, 3, -5, 2, -6, 1, -7, 0, -8] if 得到 == 7
                else [6, -1, 5, -2, 4, -3, 3, -4, 2, -5, 1, -6, 0, -7])
        记(名, r["状态"] == "READY" and 数 == 期望 and 实际 == 首非正,
           {"暂时得数": 数, "首非正": 实际, "期望首非正": 首非正,
            "差": [x["差"] for x in r["明细"]], "扣": [x["扣"] for x in r["明细"]]})

    a, _ = 新账("E9")
    a.入流("添新 刺激", 源="真人", 权=1, 维={"回": 1}, 差分得到=7)
    a.入流("添新 刺激", 源="真人", 权=1, 维={"回": 2}, 差分得到=7)
    前 = a.事件差分读数("添新 刺激", 源="真人")["最近暂时得数"]
    a.入流("添新 刺激", 源="真人", 权=1, 维={"回": 3}, 差分得到=10)
    后 = a.事件差分读数("添新 刺激", 源="真人")
    末 = 后["明细"][-1]
    记("I15_E9路不换添新刺激差转正", 前 == -1.0 and 末["得到"] == 10.0 and
       末["期待"] == -1.0 and 末["差"] == 11.0 and 末["扣"] == -2.0 and
       末["暂时得数"] == 9.0 and 末["差"] > 0,
       {"添前暂时得数": 前, "添后": 末, "差转正": 末["差"] > 0})


def Python问答与流式():
    a, _ = 新账("Python问答")
    a.入流("甲问＞乙答", 源="真人", 权=1, 差分得到=7)
    原账 = 总线._记账
    try:
        总线._记账 = lambda: a
        r, code = 总线.chat_query("丙问＞丁答", 模式="手动")
    finally:
        总线._记账 = 原账
    根 = ((r.get("差分比较器") or {}).get("根差分") or {})
    记("I16_chat_query省略参数与HTTP同走E8", code == 200 and 根.get("状态") == "READY" and
       根.get("得到") == 7.0 and (根.get("E8借路") or {}).get("来源事件不变") is True,
       {"HTTP": code, "答": r.get("答"), "根差分": 根})

    b, _ = 新账("PythonOFF")
    b.入流("甲问＞乙答", 源="真人", 权=1)
    原账 = 总线._记账
    try:
        总线._记账 = lambda: b
        r, code = 总线.chat_query("丙问＞丁答", 模式="手动", 差分尺=None)
    finally:
        总线._记账 = 原账
    记("I17_chat_query显式None保留旧对照", code == 200 and
       (r.get("差分比较器") or {}).get("状态") == "OFF" and
       "根差分" not in (r.get("差分比较器") or {}),
       {"HTTP": code, "差分": r.get("差分比较器"), "答": r.get("答")})

    c, _ = 新账("Python流式")
    c.入流("甲问＞乙答", 源="真人", 权=1, 差分得到=7)
    原账 = 总线._记账
    try:
        总线._记账 = lambda: c
        流 = list(总线.chat_stream("丙问＞丁答"))
    finally:
        总线._记账 = 原账
    行 = [x for x in c.事件史 if (x.get("原事件") or {}).get("文") == "丙问＞丁答"]
    记("I18_chat_stream省略参数同走E8并落账", bool(流) and
       not any(str(x).startswith("CONFLICT") for x in 流) and len(行) == 1 and
       行[0].get("得到") == 7.0, {"流": 流, "根得到": 行[0].get("得到") if 行 else None})


def E3对照():
    两 = 总线.周围占比([6, 2])
    五 = 总线.周围占比([6, 2, -1, 4, 9])
    零 = 总线.周围占比([0, 0])
    负 = 总线.周围占比([-1, -2])
    记("I19_E3两件与五件占比", 两["状态"] == "READY" and 两["占比"] == [0.75, 0.25] and
       五["状态"] == "READY" and abs(sum(五["占比"]) - 1.0) < 1e-12 and 五["n"] == 5,
       {"两件": 两, "五件": 五})
    记("I20_E3零和负和UNKNOWN", 零["状态"] == "UNKNOWN" and 零["占比"] is None and
       负["状态"] == "UNKNOWN" and 负["占比"] is None, {"零和": 零, "负和": 负})


场景("单多与反例", 单多与反例)
场景("默认与持久化", 默认与持久化)
场景("E1与E9", E1与E9)
场景("Python问答与流式", Python问答与流式)
场景("E3对照", E3对照)

过 = sum(1 for x in 结果 if x["过"])
证据 = {"汇总": {"通过": 过, "未过": len(结果) - 过, "总数": len(结果)},
        "检查": 结果,
        "范围": "Python 内部读W/chat_ingest/chat_query/chat_stream 默认新链；E8、E4、E1、E9、E3。",
        "未冒称": "E2按差同比衰减尚无已确认公式；E6仅旧口径可选；不证明自由生成、W_core、六门或联网。",
        "隔离": "全部为专项临时目录，结束时清理；未读写正式记忆账。"}
with open(os.path.join(BASE, "差分比较器内部主链与E8_实测证据.json"), "w", encoding="utf-8") as f:
    json.dump(证据, f, ensure_ascii=False, indent=2)
print("合计 通过 %d / 未过 %d" % (过, len(结果) - 过), flush=True)
for root in 临时目录:
    if os.path.isdir(root):
        shutil.rmtree(root)
sys.exit(0 if 过 == len(结果) else 1)
