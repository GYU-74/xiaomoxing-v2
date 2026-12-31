#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 AU：组策略箱四层（望·闻·问·切）。"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook
import 场域编程

通过 = 未过 = 0
表格断言 = [r'regex:"rows"\s*:\s*3', r'regex:"cols"\s*:\s*2']
表格需求 = "统计表格行列并输出 JSON"


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def 新会话():
    td = tempfile.mkdtemp(prefix="au_")
    expbook.DB = os.path.join(td, "t.db")
    with open(os.path.join(td, "三行两列.csv"), "w", encoding="utf-8") as f:
        f.write("a,b\n1,2\n3,4\n")
    return 场域编程.场域编程会话(td), td


S, _ = 新会话()
r = S.执行(表格需求, 表格断言, 输入="三行两列.csv")
sg = r.get("策略组") or {}

# AU1 四层齐全
必备 = {"望": ("类别", "功能", "起点", "目标"),
        "闻": ("内部", "外部", "答案序列", "首选"),
        "问": ("回路", "交叉", "待问"),
        "切": ("动作", "执行", "交付")}
缺 = {k: [x for x in v if x not in sg.get(k, {})] for k, v in 必备.items()}
判(all(not v for v in 缺.values()), "AU1 望闻问切四层齐全",
   {"缺失": {k: v for k, v in 缺.items() if v}})

# AU2 望能分类
三 = [S._望("统计表格行列并输出 JSON", [], "代码/表格", "dict", "str")["类别"],
      S._望("把这段文本按逗号拆开", [], "代码/文本", "dict", "str")["类别"],
      S._望("读取文件并保存结果到目录", [], "代码/文件", "dict", "str")["类别"]]
判(len(set(三)) == 3 and 三 == ["数据统计", "文本处理", "文件操作"],
   "AU2 望把三句归入三个不同类别", {"三类": 三})

# AU3 闻复用并列层排序
闻 = sg["闻"]
内 = sg["内部候选"]
外候选 = sg.get("外部候选") or []
判(闻["首选"]["id"] == 内[0]["id"]
   and 闻["内部"][0]["并列层"] == 内[0]["并列层"]
   and all(闻["内部"][i]["并列层"] <= 闻["内部"][i + 1]["并列层"]
           for i in range(len(闻["内部"]) - 1))
   and [x.get("sha256") for x in 闻["外部"]] == [x.get("sha256") for x in 外候选]
   and all("分" not in x and "并列层" in x for x in 闻["内部"] + 闻["外部"]),
   "AU3 闻首条 == 内部候选首条，内部外按并列层序，无标量分",
   {"闻首": 闻["首选"]["id"], "内首": 内[0]["id"], "外部数": len(闻["外部"])})

# AU4 问做回路检查
问 = sg["问"]
判("通" in 问["回路"] and "预演链" in 问["回路"]
   and (not 问["回路"]["通"] or len(问["回路"]["预演链"]) > 0),
   "AU4 问含回路检查，执行成功时预演链非空",
   {"通": 问["回路"]["通"], "预演链": 问["回路"]["预演链"],
    "实际链": [f["name"] for f in r.get("片段", [])]})

# AU5 问做交叉对比
交 = 问["交叉"]
判(all(k in 交 for k in ("重叠", "仅内部", "仅外部", "一致")),
   "AU5 问含交叉对比四键", {"交叉": 交})

# AU6 / AU7a 缺起点 → 追问
r6 = S.执行("随便算点什么", ["nonempty"], 起点="zzz", 目标="dict")
sg6 = r6.get("策略组") or {}
判(r6["状态"] == "待问" and sg6.get("切", {}).get("动作") == "确认"
   and sg6.get("切", {}).get("执行") is False
   and "zzz" in r6.get("原因", ""),
   "AU6+AU7a 缺起点时切=确认（递方案求确认），不执行，原因点到类型",
   {"状态": r6["状态"], "动作": sg6.get("切", {}).get("动作"),
    "类": (sg6.get("问", {}).get("待问") or [{}])[0].get("类"),
    "原因": r6.get("原因", "")[:60]})

# AU7b 缺中间件 → 追问
r7 = S.执行("随便算点什么", ["nonempty"], 起点="any", 目标="zzz")
sg7 = r7.get("策略组") or {}
判(r7["状态"] == "待问"
   and (sg7.get("问", {}).get("待问") or [{}])[0].get("类") == "缺中间件",
   "AU7b 起点有人供给但接不到目标 → 缺中间件",
   {"状态": r7["状态"], "类": (sg7.get("问", {}).get("待问") or [{}])[0].get("类"),
    "原因": r7.get("原因", "")[:70]})

# AU8 正常时切=执行
判(sg.get("切", {}).get("动作") == "执行" and sg["切"]["执行"] is True
   and sg.get("问", {}).get("待问") == [],
   "AU8 回路通时切=执行，待问为空",
   {"动作": sg.get("切", {}).get("动作"), "状态": r["状态"],
    "待问": sg.get("问", {}).get("待问")})

# AU8b 追问不写权：追问前后记忆权证词不变
权前 = {f["id"]: S._记忆权(f["id"])["维"] for f in S.exp.frag(含码=False)}
S.执行("随便算点什么", ["nonempty"], 起点="zzz", 目标="dict")
权后 = {f["id"]: S._记忆权(f["id"])["维"] for f in S.exp.frag(含码=False)}
判(权前 == 权后, "AU8b 追问不动任何片段记忆权证词",
   {"变动": [k for k in 权前 if 权前[k] != 权后.get(k)]})

print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
sys.exit(0 if 未过 == 0 else 1)
