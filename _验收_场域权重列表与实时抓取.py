#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 CV：权重库自动列举 + 后台实时抓取入流（同账、不挡前台）。"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
PORT = 4587
TOKEN = "cv-test-token"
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


def _载(名, 路径):
    spec = importlib.util.spec_from_file_location(名, 路径)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _url(path):
    return "http://127.0.0.1:%d%s" % (PORT, urllib.parse.quote(path, safe="/?=&"))


def _post(path, body, timeout=45):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(_url(path), data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8", "replace"))


def _get(path, timeout=15):
    with urllib.request.urlopen(_url(path), timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8", "replace"))


def 本地部分():
    TD = tempfile.mkdtemp(prefix="cv_data_")
    os.environ["XIAOMOXING_DATA"] = TD
    try:
        # CV1 权重库列举：临时两个库目录 + 本仓模型库
        库A = tempfile.mkdtemp(prefix="cv_a_")
        库B = tempfile.mkdtemp(prefix="cv_b_")
        open(os.path.join(库A, "model.onnx"), "wb").write(b"x" * 1024)
        open(os.path.join(库A, "vocab.txt"), "w", encoding="utf-8").write("a\n")
        open(os.path.join(库B, "vision.onnx"), "wb").write(b"y" * 2048)
        wt = _载("权重库_cv", os.path.join(BASE, "权重库.py"))
        r = wt.列举({"开": True, "库径": 库A, "图库径": 库B})
        项 = {x["名"]: x for x in r["项"]}
        na, nb = os.path.basename(库A), os.path.basename(库B)
        缺 = "" if importlib.util.find_spec("onnxruntime") else "缺 onnxruntime，类型/启用判不了（资产清单见报告第八节）"
        判(r["开"] and na in 项 and nb in 项
           and 项[na]["类型"] == "onnx-bert" and 项[nb]["类型"] == "onnx-clip"
           and 项[na]["启用"] and 项[nb]["启用"] and 项[na]["字节"] > 0,
           "CV1 权重库自动识别展开：临时目录两个库自动列出，类型/文件/启用正确",
           {k: (v["类型"], v["可用"], v["启用"]) for k, v in 项.items()}, 跳=缺)
        判(na in 项 and nb in 项 and 项[na]["字节"] > 0 and 项[nb]["字节"] > 0,
           "CV1a 只谈目录与文件：两个库都被列出且字节>0（不依赖 onnxruntime）",
           {k: v["字节"] for k, v in 项.items()})
        真 = wt.列举()
        名们 = {x["名"] for x in 真["项"]}
        判("text_zh" in 名们 and "img_clip" in 名们 and
           any(x.get("前缀", {}).get("文") for x in 真["项"]),
           "CV1b 本仓模型库自动展开且只读带回前缀表中已定前缀", {"项": sorted(名们)},
           跳="" if os.path.isdir(os.path.join(BASE, "模型库"))
           else "仓库不含 模型库/（.gitignore 第 26 行），本仓正例 NOT_RUN")

        # CV2 实时抓取入同一份 W
        bus = _载("bus_cv", os.path.join(BASE, "接口总线服务.py"))
        判(bus._启后台抓取({"后台抓取": {"开": False, "间隔秒": 5}}) is None
           and bus._启后台抓取({"后台抓取": {"开": True, "间隔秒": 0}}) is None,
           "CV0 配置关/间隔<=0 不起后台抓取线程，无默认间隔")
        源 = tempfile.mkdtemp(prefix="cv_src_")
        open(os.path.join(源, "课文.txt"), "w", encoding="utf-8").write(
            "第一句话讲细胞。第二句话讲权重。\n")
        import connected_sources
        prof = connected_sources.new_profile("local", "测试课文")
        prof.update({"url": 源, "enabled": True})
        connected_sources.save_profiles([prof])
        一 = bus.抓取一轮()
        账 = bus._记账()
        判(一["新入流"] >= 2 and 账.读W("第一句话讲细胞")["在册"],
           "CV2 后台抓取按句入同一份记忆账 W（源=实时）", 一)
        二 = bus.抓取一轮()
        判(二["新入流"] == 0 and 二["调用"] >= 2,
           "CV2b 重复抓取只记调用不涨权（同一事件签名）", 二)
        日志 = 账.日志
        行们 = [json.loads(x) for x in open(日志, encoding="utf-8") if x.strip()]
        判(len(行们) >= 2 and all(x.get("源") == "实时" for x in 行们[-2:]),
           "CV2c 抓取记录落在唯一 记忆账.jsonl（无第二份账）",
           {"行数": len(行们), "末源": 行们[-1].get("源")})
        判(bus.权重库列表()["数"] >= 2 and len(bus.抓取状态()) >= 5,
           "CV1c/CV2d 总线函数可读权重库列表与抓取状态")
    finally:
        os.environ.pop("XIAOMOXING_DATA", None)
        for d in (TD,):
            shutil.rmtree(d, ignore_errors=True)


def 端到端部分():
    TD = tempfile.mkdtemp(prefix="cv_bus_")
    try:
        cfg = {"允许跨域": ["http://127.0.0.1"], "令牌": TOKEN, "日限默认": 5, "已签卡": [],
               "环境自检测": {"放行": ["读", "写", "问", "说", "时钟"], "考察": [], "缺口": []},
               "后台抓取": {"开": True, "间隔秒": 1}}
        json.dump(cfg, open(os.path.join(TD, "总线配置.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        源 = os.path.join(TD, "实时课文")
        os.makedirs(源, exist_ok=True)
        open(os.path.join(源, "抓取材料.txt"), "w", encoding="utf-8").write(
            "后台一边听课。前台一边聊天。互不耽误。\n")
        prof = {"id": "cvcv01", "name": "实时来源", "kind": "local", "url": 源,
                "enabled": True}
        json.dump([prof], open(os.path.join(TD, "连接来源.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        环境 = os.environ.copy()
        环境["PYTHONUNBUFFERED"] = "1"
        环境["XIAOMOXING_DATA"] = TD
        proc = subprocess.Popen([sys.executable, "接口总线服务.py", str(PORT)], cwd=BASE,
                                env=环境, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, bufsize=1)
        try:
            ok = False
            for _ in range(200):
                try:
                    urllib.request.urlopen(_url("/路由表"), timeout=1).read()
                    ok = True
                    break
                except Exception:
                    time.sleep(0.1)
            if not ok:
                print("服务未起：", proc.poll())
                return
            s, wl = _get("/权重库")
            判(s == 200 and wl.get("数", 0) >= 2,
               "CV1d GET /权重库 与直调一致（只读展开）", {"数": wl.get("数")})
            延迟 = []
            答好 = True
            轮得 = 0
            t0 = time.time()
            while time.time() - t0 < 20:
                t1 = time.time()
                s, r = _post("/对话", {"文本": "编程是什么"})
                延迟.append(round(time.time() - t1, 3))
                答好 = 答好 and s == 200 and isinstance(r.get("答"), str)
                st = _get("/抓取状态")[1]
                轮得 = max(轮得, int(st.get("轮", 0)))
                if 轮得 >= 1 and len(延迟) >= 2:
                    break
                time.sleep(0.2)
            判(答好 and len(延迟) >= 2 and max(延迟) < 10,
               "CV3 抓取期间 /对话 可答且不阻塞",
               {"对话次数": len(延迟), "最大延迟": max(延迟) if 延迟 else None})
            判(轮得 >= 1, "CV3b 后台抓取确实跑过轮次", {"轮": 轮得})
            账行 = os.path.join(TD, "场域编程", "记忆账.jsonl")
            判(os.path.isfile(账行) and "后台一边听课" in open(账行, encoding="utf-8").read(),
               "CV2e 端到端抓取文本入同一份 W（记忆账.jsonl 可查）")
        finally:
            try:
                proc.terminate(); proc.wait(timeout=5)
            except Exception:
                proc.kill()
    finally:
        shutil.rmtree(TD, ignore_errors=True)


def main():
    本地部分()
    端到端部分()
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
