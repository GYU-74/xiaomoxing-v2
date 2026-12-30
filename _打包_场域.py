# -*- coding: utf-8 -*-
"""打场域包：可运行 zip + 单文件 HTML 整合包。

运行：python3 _打包_场域.py
产物：/workspace/场域编程_可运行包.zip、/workspace/场域编程_整合包.html
"""
import hashlib
import html
import os
import shutil
import zipfile

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = "/workspace"
包名 = "场域编程_可运行包"
暂 = os.path.join("/tmp", "_field_pack", 包名)

文件 = [
    "场域编程.py", "expbook.py", "引擎门面.py",
    "frags.example.json", "frags.assoc.json", "同义词表.txt",
    "一式引擎/01_一式源式主件_v5.txt", "一式引擎/05_宿主解释器_v5.py",
    "一式引擎/05_宿主解释器_v5.2.py",
    "一式引擎/复核_一式引擎.py",
    "_验收_场域回归.py", "_验收_场域口径.py", "_验收_场域证据.py",
    "_验收_场域锚.py", "_验收_场域锚接入.py", "_验收_场域官方交叉验证.py", "_验收_场域分层分权读取.py", "_验收_场域权重分层读取.py", "_验收_场域检索切框架层.py", "_验收_场域判定链.py", "_验收_场域分层排序.py", "_验收_场域守卫.py", "_验收_场域四诊.py", "_验收_场域链不设上限.py", "_验收_场域四诊话术.py", "_验收_场域可打断.py", "_验收_场域回答修正方向.py", "_验收_场域预演同池.py", "_验收_场域预演同参.py", "_验收_场域类型归一.py", "_验收_场域时钟传参.py", "_验收_场域步级校验.py", "_验收_场域同义词表.py", "_验收_场域真实扩样.py", "_验收_场域失败重规划.py", "_验收_场域权重增长空间.py", "_验收_场域复现.py",
    "_验收_场域无意识公式.py", "_验收_场域扩样二.py", "_验收_场域片段打分健壮性.py",
    "_验收_场域多链合并.py", "_验收_场域维数不锁死.py", "_验收_场域槽位回退.py",
    "_验收_场域复现.py",
    "_扩样_表格库.py", "_实测_维数_大库.py",
    "一式引擎/总结_场域编程_现状与改进过程.md",
    "样例_锚/MZP2/MZP2双层样例.家语", "样例_锚/MZP2/编码器_b2135.elf",
    "样例_锚/MZP2/对拍结果.json", "样例_锚/MZP2/官方回放.py",
    "样例_锚/判定链_19环.jsonl",
]
判据 = [n for n in sorted(os.listdir(os.path.join(BASE, "一式引擎")))
        if n.startswith("判据_") and n.endswith(".md")]


def main():
    if os.path.isdir(暂):
        shutil.rmtree(暂)
    os.makedirs(暂)
    for rel in 文件 + ["一式引擎/" + n for n in 判据]:
        src = os.path.join(BASE, rel)
        if not os.path.isfile(src):
            print("跳过缺件", rel)
            continue
        dst = os.path.join(暂, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    数据 = os.path.join(暂, "数据")
    os.makedirs(数据, exist_ok=True)
    with open(os.path.join(数据, "三行两列.csv"), "w", encoding="utf-8") as f:
        f.write("3,7\n5,2\n9,4\n")

    说明 = """场域编程 可运行包
====================
1) python3 _验收_场域回归.py    预期末行：合计 通过 16 / 未过 0
2) python3 _验收_场域证据.py    预期末行：合计 通过 31 / 未过 0
3) python3 _验收_场域口径.py    预期末行：合计 通过 9 / 未过 0
4) python3 _验收_场域锚.py      预期末行：合计 通过 9 / 未过 0
5) python3 _验收_场域锚接入.py  预期末行：合计 通过 6 / 未过 0
6) python3 _验收_场域官方交叉验证.py 预期末行：合计 通过 4 / 未过 0 / 跳过 0
7) python3 _验收_场域分层分权读取.py 预期末行：合计 通过 6 / 未过 0
8) python3 _验收_场域权重分层读取.py 预期末行：合计 通过 6 / 未过 0
9) python3 _验收_场域检索切框架层.py 预期末行：合计 通过 4 / 未过 0
10) python3 _验收_场域判定链.py  预期末行：合计 通过 7 / 未过 0
11) python3 _验收_场域分层排序.py  预期末行：合计 通过 6 / 未过 0
12) python3 _验收_场域守卫.py      预期末行：合计 通过 19 / 未过 0 / 跳过 0
13) python3 _验收_场域四诊.py      预期末行：合计 通过 9 / 未过 0
14) python3 _验收_场域链不设上限.py  预期末行：合计 通过 8 / 未过 0
15) python3 _验收_场域四诊话术.py    预期末行：合计 通过 8 / 未过 0
16) python3 _验收_场域可打断.py      预期末行：合计 通过 8 / 未过 0
17) python3 _验收_场域回答修正方向.py 预期末行：合计 通过 8 / 未过 0
18) python3 _验收_场域预演同池.py    预期末行：合计 通过 3 / 未过 0
19) python3 _验收_场域预演同参.py    预期末行：合计 通过 4 / 未过 0
20) python3 _验收_场域类型归一.py    预期末行：合计 通过 5 / 未过 0
21) python3 _验收_场域时钟传参.py    预期末行：合计 通过 4 / 未过 0
22) python3 _验收_场域步级校验.py    预期末行：合计 通过 6 / 未过 0
23) python3 _验收_场域同义词表.py    预期末行：合计 通过 4 / 未过 0
24) python3 _验收_场域真实扩样.py    预期末行：合计 通过 5 / 未过 0
25) python3 _验收_场域失败重规划.py  预期末行：合计 通过 6 / 未过 0
26) python3 _验收_场域权重增长空间.py 预期末行：合计 通过 7 / 未过 0
27) python3 _验收_场域复现.py       预期末行：合计 通过 6 / 未过 0
28) python3 _验收_场域无意识公式.py  预期末行：合计 通过 6 / 未过 0
29) python3 _验收_场域扩样二.py      预期末行：合计 通过 5 / 未过 0
30) python3 _验收_场域片段打分健壮性.py 预期末行：合计 通过 7 / 未过 0
31) python3 _验收_场域多链合并.py      预期末行：合计 通过 9 / 未过 0
32) python3 _验收_场域维数不锁死.py    预期末行：合计 通过 8 / 未过 0
33) python3 _验收_场域槽位回退.py      预期末行：合计 通过 9 / 未过 0
34) python3 一式引擎/复核_一式引擎.py
35) python3 _扩样_表格库.py           生成 307 片并自检（自检失败 0）
36) python3 _实测_维数_大库.py        5 档维数 × 9 任务，约 10 分钟
    （当前实测：五档都是 1/9 已验证，暴露的三条缺陷见 判据_场域大库实测.md）

存档区：
  一式引擎/总结_场域编程_现状与改进过程.md   现状、存储格式、按判据的改进过程、下一步

场域编程.py 依赖同目录 expbook.py 与 一式引擎/；数据放 数据/ 下。
升维三步：情境账（题和）、关联边、链结晶。见 一式引擎/判据_场域升维.md。
证据边三轴：证据态/锚/权限。见 判据_场域证据边.md（AK）与 判据_场域锚格式.md（AL）。
"""
    with open(os.path.join(暂, "README_先看.txt"), "w", encoding="utf-8") as f:
        f.write(说明)

    行 = []
    for root, _, names in os.walk(暂):
        for n in sorted(names):
            p = os.path.join(root, n)
            rel = os.path.relpath(p, 暂)
            with open(p, "rb") as f:
                h = hashlib.sha256(f.read()).hexdigest()
            行.append("%s  %s" % (h, rel))
    with open(os.path.join(暂, "SHA256SUMS.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(行) + "\n")

    zpath = os.path.join(OUT, 包名 + ".zip")
    if os.path.exists(zpath):
        os.remove(zpath)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, names in os.walk(暂):
            for n in sorted(names):
                p = os.path.join(root, n)
                z.write(p, os.path.join(包名, os.path.relpath(p, 暂)))
    with open(zpath, "rb") as f:
        zh = hashlib.sha256(f.read()).hexdigest()
    with open(zpath + ".sha256", "w", encoding="utf-8") as f:
        f.write(zh + "  " + os.path.basename(zpath) + "\n")

    # 单文件 HTML 整合包
    块 = []
    for rel in ["场域编程.py", "expbook.py"]:
        with open(os.path.join(BASE, rel), encoding="utf-8") as f:
            code = f.read()
        块.append("<h3>%s（%d 行）</h3><pre>%s</pre>"
                  % (html.escape(rel), len(code.splitlines()), html.escape(code)))
    for n in 判据:
        with open(os.path.join(BASE, "一式引擎", n), encoding="utf-8") as f:
            txt = f.read()
        块.append("<h3>%s</h3><pre>%s</pre>" % (html.escape(n), html.escape(txt)))
    总结名 = "总结_场域编程_现状与改进过程.md"
    with open(os.path.join(BASE, "一式引擎", 总结名), encoding="utf-8") as f:
        块.append("<h3>%s</h3><pre>%s</pre>" % (html.escape(总结名), html.escape(f.read())))
    doc = ("<!doctype html><html lang=\"zh\"><meta charset=\"utf-8\">"
           "<title>场域编程 整合包</title><style>body{max-width:1000px;margin:2em auto;"
           "font:15px/1.7 -apple-system,Segoe UI,sans-serif;padding:0 1em;color:#222}"
           "pre{background:#f6f6f6;padding:12px;overflow:auto;font-size:12px;"
           "line-height:1.45;border-radius:6px}h3{margin-top:1.6em;color:#0a5}"
           "h1{border-bottom:2px solid #0a5;padding-bottom:.3em}</style>"
           "<h1>场域编程 整合包</h1><p>源码与判据原文，单文件无外链。</p>"
           "<p>验收：回归 16/16、证据 31/31、口径 9/9、锚 9/9、锚接入 6/6、官方交叉 4/4、分权读取 6/6、权重分层 6/6、检索框架层 4/4、判定链 7/7、分层排序 6/6、守卫 19/19、四诊 9/9、链不设上限 8/8、四诊话术 8/8、可打断 8/8、回答修正方向 8/8、预演同池 3/3、预演同参 4/4、类型归一 5/5、时钟传参 4/4、步级校验 6/6、同义词表 4/4、真实扩样 5/5、失败重规划 6/6、权重增长 7/7、复现 6/6、无意识公式 6/6、扩样二 5/5、片段打分健壮性 7/7、多链合并 9/9、维数不锁死 8/8、槽位回退 9/9、expbook 上游 35/35。大库实测（319 片）五档维数均 1/9，缺陷与下一步见 判据_场域大库实测.md 与 总结。</p>"
           + "".join(块) + "</html>")
    hpath = os.path.join(OUT, "场域编程_整合包.html")
    with open(hpath, "w", encoding="utf-8") as f:
        f.write(doc)
    print("zip", os.path.getsize(zpath), zh)
    print("html", os.path.getsize(hpath), "块数", len(块))


if __name__ == "__main__":
    main()
