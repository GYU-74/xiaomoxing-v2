#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""转档双份.py——把一次运行目录转成家档三件:
  ①存档正本.md(家档格式 KU-MOL/v0.2⊕家档v1.0,对档唯一正本)
  ②总司令版.md(人读白话)
  ③原JSON/原产物保留=引擎内脏(降为影子,候换装)

用法(命令行): python 转档双份.py <输出/某运行目录>
用法(进程内): from 转档双份 import 出三件; 出三件(目录)

只依赖标准库; 打包版由服务进程内调用, 不依赖外部 Python。
"""
import datetime
import gzip
import hashlib
import json
import os
import sys

正本名 = "存档正本.md"
人读名 = "总司令版.md"


def _形(p):
    """给每件一个可核对的形态描述。"""
    n = os.path.basename(p).lower()
    try:
        if n.endswith(".jsonl.gz"):
            with gzip.open(p, "rb") as f:
                c = sum(1 for _ in f)
            return "逐拍账%d条" % c
        if n.endswith(".mid"):
            return "音符MIDI"
        if n.endswith(".notes.json") or n.endswith(".音符.json"):
            return "音符清单"
        if n.endswith(".score.txt"):
            return "乐谱文本"
        if n.endswith(".json"):
            v = json.load(open(p, encoding="utf-8"))
            if isinstance(v, dict):
                if "log" in v:
                    return "拍日志%s拍" % len(v["log"])
                return "状态体%d键" % len(v)
            return "清单%d项" % len(v)
    except Exception:
        return "解析失败照挂"
    return "原产物"


def 出三件(d, 事="落盘存档", 题="小模型v2运行存档", 档号="XMX01"):
    """在目录 d 内生成 存档正本.md 与 总司令版.md, 返回 {'正本','人读','指纹'}。"""
    d = os.path.abspath(d)
    # 正本/人读自身不参与指纹, 避免重复转档时指纹漂移
    files = sorted(f for f in os.listdir(d)
                   if f not in (正本名, 人读名) and os.path.isfile(os.path.join(d, f)))
    hh = hashlib.sha256()
    for f in files:
        with open(os.path.join(d, f), "rb") as fh:
            hh.update(fh.read())
    fp16 = hh.hexdigest()[:16]
    ts = datetime.datetime.now()

    # ① 存档正本（家档格式）
    zheng = [
        "# 存档正本(家档格式 KU-MOL/v0.2⊕家档v1.0)——本目录对档唯一正本",
        "#口径=KU-MOL/v0.2⊕家档v1.0",
        ("#档=YF1:%s:O:0000001:ARCH‖题=%s‖时=%s‖状=FILED‖事=%s"
         "‖因=总司令令「存储一律家档化,不存JSON作正本」‖果=正本+人读双份+JSON影子"
         "‖证=打包指纹%s(全件sha256前16)‖指=同目录原JSON/原产物(引擎内脏,影子件候换装)"
         "‖钉=文件名/字节/指纹逐件‖缺=解析失败照挂UNKNOWN"
         % (档号, 题, ts.strftime("%Y-%m-%d %H:%M"), 事, fp16)),
        "V=FULL_RECONCILED‖P=LOCAL_ORIGINAL",
        "",
        "## 五层(件级)",
        "O=原质:榜样原件与事件泵‖M=分子:本次逐拍账‖A=锚射:内码YF1↔出版码R#/V#/M#"
        "‖V=回证:逐件指纹可回查‖P=权限:LOCAL_ORIGINAL",
        "",
        "## 分子式账(每件一行)",
    ]
    detail = []
    for f in files:
        p = os.path.join(d, f)
        h1 = hashlib.sha256(open(p, "rb").read()).hexdigest()[:8]
        b = os.path.getsize(p)
        zheng.append("件=%s‖形=%s‖字节=%d‖指纹=%s" % (f, _形(p), b, h1))
        detail.append((f, b, h1))
    zheng += ["", "V=FILED‖P=LOCAL_ORIGINAL——新文=0(纯家档化)",
              "",
              "## 单份制声明",
              "正本=本件(家档格式)‖影子=同目录原JSON/原产物(引擎要吃,候换装)‖人读=总司令版.md。",
              "三制并立,不双存歧义:对档只认正本。旧件不回改,改则新版本另起。"]
    zp = os.path.join(d, 正本名)
    open(zp, "w", encoding="utf-8").write("\n".join(zheng) + "\n")

    # ② 总司令版（人读白话）
    ren = ["# 总司令版(人读)·本次运行", "",
           "口径=家档v1.0‖打包指纹=%s‖时间=%s‖件数=%d"
           % (fp16, ts.strftime("%Y-%m-%d %H:%M"), len(detail)),
           "", "## 这一份里有什么(白话)", ""]
    for f, b, h1 in detail:
        ren.append("- **%s**：%s，%s 字节，指纹 %s" % (f, _形(os.path.join(d, f)), b, h1))
    ren += ["", "## 怎么读",
            "拍=时间步‖胞=单元‖hash链=每步指纹,改一步全链变。",
            "想核账就比对上表的字节与指纹;正本在前,白话在此,影子照旧。",
            "", "——正本归档,这一份归你。"]
    rp = os.path.join(d, 人读名)
    open(rp, "w", encoding="utf-8").write("\n".join(ren) + "\n")

    return {"正本": 正本名, "人读": 人读名, "指纹": fp16, "件数": len(detail)}


def main(d):
    r = 出三件(d)
    print("三件齐: %s + %s + 原JSON(影子)  指纹=%s 件数=%d"
          % (r["正本"], r["人读"], r["指纹"], r["件数"]))
    return r


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    main(sys.argv[1])
