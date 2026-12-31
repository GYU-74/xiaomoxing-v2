#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 CF 验收：一份记忆账（入流/读W 一个入口，实时加权，不截断）。

隔离：XIAOMOXING_DATA 指向临时目录，账/日志/快照只写临时目录。
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
PORT = 4573
TOKEN = "cf-test-token"
TD = tempfile.mkdtemp(prefix="cf_bus_")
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


def _url(path):
    return "http://127.0.0.1:%d%s" % (PORT, urllib.parse.quote(path, safe="/?=&"))


def post(path, body, auth=None, timeout=90):
    try:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(_url(path), data=data,
                                     headers={"Content-Type": "application/json"},
                                     method="POST")
        if auth:
            req.add_header("Authorization", "Bearer " + auth)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8", "replace"))
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {"错误": str(e)}


def get(path, timeout=5):
    try:
        req = urllib.request.Request(_url(path))
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return e.code, {}
    except Exception as e:
        return 0, {"错误": str(e)}


def 账本部分():
    """CF0–CF5 / CF7 后半 / CF8：直接对账本，不起服务。"""
    账TD = tempfile.mkdtemp(prefix="cf_acct_")
    m = _载("记忆账", os.path.join(BASE, "记忆账.py"))
    z = m.记忆账(账TD)
    判(callable(z.入流) and callable(z.读W) and callable(z.联想) and callable(z.注册视图)
       and isinstance(z.状态(), dict),
       "CF0 门面可用：入流/读W/联想/注册视图/状态", {"状态": z.状态()["拍"]})

    # CF2 调用≠事件：同一事件重复只记调用次数不涨权；换源才是新事件
    z.入流("苹果熟时红", 源="榜样", 权=1.0)
    甲 = z.读W("苹果熟时红")["权"]
    调 = z.入流("苹果熟时红", 源="榜样", 权=1.0)
    乙 = z.读W("苹果熟时红")["权"]
    判(abs(乙 - 甲) < 1e-9 and 调.get("调用次数") == 1,
       "CF2 调用≠事件：重复只记次数，权不涨", {"甲": 甲, "乙": 乙, "调用": 调.get("调用次数")})
    z.入流("苹果熟时红", 源="真人", 权=1.0)
    丙 = z.读W("苹果熟时红")["权"]
    判(丙 > 乙, "CF2b 换源算新事件，权当场增大", {"乙": 乙, "丙": 丙})

    # CF3 不截断：权 5000 原样进账（旧句权上限 3000 不再约束）
    行 = z.入流("这件事极其重要", 源="真人", 权=5000)
    重 = z.读W("这件事极其重要")
    判(重["权"] > 3000 and 行["权"] == 5000.0,
       "CF3 不截断：入 5000 读到 >3000，无 clamp", {"读W权": 重["权"], "入流权": 行["权"]})

    # CF4 读即出证：sha16/拍/入流次数与日志末行对得上
    末 = json.loads(open(z.日志, encoding="utf-8").read().strip().splitlines()[-1])
    判(重["sha16"] == m.sha16("这件事极其重要") and 重["拍"] == 末["拍"]
       and 重["入流次数"] == 1 and 末["文"] == "这件事极其重要",
       "CF4 读即出证：sha16/拍/次数可追溯到日志行",
       {"sha16": 重["sha16"], "拍": 重["拍"], "日志拍": 末["拍"]})

    # CF5 双源同流：榜样与真人写同一账，拍序递增且互不覆盖
    a = z.入流("猫不会飞", 源="榜样", 权=1.0)
    b = z.入流("猫不会飞", 源="真人", 权=1.0)
    w = z.读W("猫不会飞")
    判(b["拍"] == a["拍"] + 1 and w["入流次数"] == 2 and w["源"] == "真人",
       "CF5 双源同流：同句两源同账、拍序递增", {"拍": [a["拍"], b["拍"]], "源": w["源"]})

    # 联想：共享分子对 → 不合成总分，按条数/共享分子/最强对权/拍号逐维
    z.入流("猫会抓鱼", 源="真人", 权=1.0)
    联 = z.联想("猫会抓老鼠")
    判(len(联) >= 1 and all(set(x) == {"文", "共享对", "共享分子", "最强对权", "拍", "源"}
                           for x in 联),
       "CF1 联想：按共享对/共享分子逐维出证，无合成分数字段",
       {"联想": 联[:1]})

    # CF1e 联想不设默认条数：不给 top 就是全部，top=0 就是真零
    全 = z.联想留痕("猫会抓老鼠")
    判(全["预算"] is None and 全["候选数"] >= 1 and len(全["候选"]) == 全["候选数"]
       and 全["截断"] is False,
       "CF1e 不设默认条数：不给 top 返回全部候选并留痕",
       {"候选数": 全["候选数"], "预算": 全["预算"], "截断": 全["截断"]})
    判(z.联想("猫会抓老鼠", top=0) == [] and z.联想留痕("猫会抓老鼠", top=0)["截断"] is True,
       "CF1f top=0 是真零（不再被 max(1,·) 改成一条）",
       {"条数": len(z.联想("猫会抓老鼠", top=0))})

    # CF1g 同一个词两种语境（苹果·水果 / 苹果·手机）：由词枢的簇权分，不按规定条数
    for 句 in ("苹果是一种水果，苹果多少钱一斤", "苹果发布了新手机，苹果官网标价",
               "水果摊的苹果很甜"):
        z.入流(句, 源="真人", 权=1.0)
    枢 = z.词枢("苹果")
    判(len(枢["簇"]) >= 2 and 枢["首簇"] and any("手机" in w for c in 枢["簇"] for w in c["文"]),
       "CF1g 同一个词分出两簇语境（水果/手机），簇权由账算不按条数",
       {"簇数": len(枢["簇"]), "首簇权": 枢["首簇"]["簇权"], "未解释权": 枢["未解释权"]})
    判(枢["总权"] == round(sum(c["簇权"] for c in 枢["簇"]), 6)
       and abs(枢["未解释权"] - (枢["总权"] - 枢["首簇"]["簇权"])) < 1e-6,
       "CF1h 未解释权=总权−首簇权（权只有一份，剩下多少就是该拨多少算力）",
       {"总权": 枢["总权"], "首簇": 枢["首簇"]["簇权"], "未解释": 枢["未解释权"]})

    # CF1b 单个分子也带得出（不设「共两个才算」的硬门；12-28 软饭例）
    for 句 in ("我想吃软饭老婆", "啊～想吃软饭～", "我不知道，我喜欢吃软饭"):
        z.入流(句, 源="真人", 权=1.0)
    z.入流("今天开会讨论预算", 源="真人", 权=1.0)
    软 = z.联想("软饭", top=10)
    判(len(软) >= 3 and all("软饭" in x["文"] for x in 软),
       "CF1b 只共一个分子也带得出（软饭不小死区）",
       {"条数": len(软), "文": [x["文"] for x in 软]})
    判(not any("预算" in x["文"] for x in 软),
       "CF1c 一个分子都不共的不带出（不靠阈值挡噪声）", {"条数": len(软)})
    判(z.联想("我") == [], "CF1d 单字不成块：不带出", {"条数": len(z.联想("我"))})

    # 视图：注册即读，删掉不影响账
    z.注册视图("句权", lambda t: {"句": t, "权": 20}, "分子链库只读视图")
    判(z.视图("句权", "x")["权"] == 20 and z.视图表_说明().get("句权") == "分子链库只读视图",
       "CF1 视图挂载：句权只读，不进账")

    # 再入 520 条，触发快照（翻倍落：1,2,4,…,512）
    for i in range(520):
        z.入流("第%d拍：细胞在环境里读一行教材，权重靠实时共积。" % i, 源="榜样", 权=1.0)
    总入流 = z.状态()["入流数"]

    # CF8 视图可删：把分子链库的文件删掉，账仍可读（账不依赖视图）
    库 = os.path.join(账TD, "分子链库")
    os.makedirs(库, exist_ok=True)
    for name in ("层0.txt", "层1.txt", "层2.txt", "层目录.txt"):
        with open(os.path.join(库, name), "w", encoding="utf-8") as f:
            f.write("假视图‖0\n")
    z2 = m.记忆账(账TD)          # 快照 + 尾段重放
    判(z2.读W("猫不会飞")["在册"] and z2.状态()["拍"] == z.状态()["拍"],
       "CF8 视图可删：删掉分子链库后账仍自洽", {"拍": z2.状态()["拍"]})
    shutil.rmtree(库, ignore_errors=True)
    z3 = m.记忆账(账TD)
    判(z3.读W("猫不会飞")["在册"], "CF8 视图可删：连层目录一并删掉，账仍可读")

    # 快照：起机只重放尾段
    判(z3.状态()["重放行数"] < 总入流 and z3.状态()["入流数"] == 总入流,
       "CF1 快照：起机从快照续尾段，不重跑全账",
       {"重放": z3.状态()["重放行数"], "入流": z3.状态()["入流数"]})

    # CF9 重建全等：只留日志、无快照全量重放 → W 与快照+尾段那份逐键全等
    仅日志 = tempfile.mkdtemp(prefix="cf_replay_")
    try:
        os.makedirs(os.path.join(仅日志, "场域编程"), exist_ok=True)
        shutil.copy(z3.日志, os.path.join(仅日志, "场域编程", "记忆账.jsonl"))
        z4 = m.记忆账(仅日志)          # 无快照，逐行全量重放
        w3 = {k: float(v.权) for k, v in z3.宿主.W.items()}
        w4 = {k: float(v.权) for k, v in z4.宿主.W.items()}
        差键 = [k for k in set(w3) | set(w4) if w3.get(k) != w4.get(k)]
        判(z4.状态()["重放行数"] == 总入流 and not 差键
           and z4.状态()["拍"] == z3.状态()["拍"] and z4.状态()["入流数"] == z3.状态()["入流数"],
           "CF9 重建全等：无快照全量重放，W 逐键与原跑全等",
           {"W键": len(w3), "差键": len(差键), "重放": z4.状态()["重放行数"]})
        抽 = ["猫不会飞", "猫会抓鱼", "这件事极其重要"]
        d3 = {t: {k: z3.读W(t)[k] for k in ("权", "对", "最强对权", "在册", "入流次数", "位", "拍")}
              for t in 抽}
        d4 = {t: {k: z4.读W(t)[k] for k in ("权", "对", "最强对权", "在册", "入流次数", "位", "拍")}
              for t in 抽}
        判(d3 == d4, "CF9b 读W 全等：重建那份读出的权/对/位/次数逐项相同",
           {"样例": d4["猫不会飞"]})
        判(len(z3.索引) == len(z4.索引),
           "CF9c 联想视图全量不截断：重建后索引条数一致",
           {"索引": len(z3.索引), "总入流": 总入流})
    finally:
        shutil.rmtree(仅日志, ignore_errors=True)

    # CF10 快照不丢维：维是高维取权／DNA 标尺的基础，快照必须带维落、带维还；
    # 旧快照（无「维版」标记、缓里没维）一律不认，退回逐行重放——快照可丢，账不可残。
    维TD = tempfile.mkdtemp(prefix="cf_dim_")
    try:
        zz = m.记忆账(维TD)
        维 = {"字": 0.9, "色": 0.4, "构": 0.2}
        维文 = "维不能丢"
        zz.入流(维文, 源="真人", 权=1.0, 维=维)
        zz._写快照()
        快照 = json.load(open(zz.快照, encoding="utf-8"))
        前 = zz.读W(维文)["维数"]
        zz2 = m.记忆账(维TD)               # 重启：走快照
        后 = zz2.读W(维文)["维数"]
        判(快照.get("维版") == 1 and "维" in (快照["缓"][0]) and 前 == 3 and 后 == 前,
           "CF10 快照带维：重启后读W 维数不减",
           {"维版": 快照.get("维版"), "维数": [前, 后]})
        旧 = {"日志行数": 快照["日志行数"], "机": 快照["机"], "S": 快照["S"],
              "混册": [], "入流数": 快照["入流数"],
              "缓": [{k: v for k, v in r.items() if k != "维"} for r in 快照["缓"]],
              "W": 快照["W"]}
        with open(zz.快照, "w", encoding="utf-8") as f:
            json.dump(旧, f, ensure_ascii=False)
        zz3 = m.记忆账(维TD)
        判(zz3.状态()["重放行数"] > 0 and zz3.读W(维文)["维数"] == 3,
           "CF10b 旧快照不认：无维快照退回全量重放，维从日志重建",
           {"重放": zz3.状态()["重放行数"], "维数": zz3.读W(维文)["维数"]})
    finally:
        shutil.rmtree(维TD, ignore_errors=True)


def 总线部分():
    """CF1 静态 / CF7 旧字段：模块内直接调 chat_query。"""
    环境 = os.environ.copy()
    os.environ["XIAOMOXING_DATA"] = TD           # 总线模块的 DATA 落临时目录
    try:
        m = _载("bus_cf", os.path.join(BASE, "接口总线服务.py"))
        m.reload_manifest()
        r, code = m.chat_query("编程是什么", 允许全扫=True)
        判(code == 200 and r.get("知识命中"), "CF7 对话仍可用", {"code": code})
        判(r.get("账", {}).get("sha16") == _载("记忆账", os.path.join(BASE, "记忆账.py"))
           .sha16("编程是什么") and r["账"].get("本次入流", {}).get("拍", 0) > 0,
           "CF1 对话读的是同一份账（提问当场入流并读W）",
           {"账": {k: r.get("账", {}).get(k) for k in ("sha16", "权", "在册", "入流次数")}})
        旧 = ("答", "命", "层", "网页命中", "知识命中", "临时材料数",
             "片段并列出证", "片段出证说明", "并列权维")
        判(all(k in r for k in 旧), "CF7 旧字段全保留", {"缺": [k for k in 旧 if k not in r]})
        h = r["知识命中"][0]
        判("向量" in h and "账" in h and set(h["并列权"]) == {"工作权", "记忆权", "记忆态", "并列层", "说明"},
           "CF7 命中带向量/账且并列权结构不变", {"向量": h.get("向量"), "账权": h["账"].get("权")})
        分列 = [int(x.get("分") or 0) for x in r["知识命中"]]
        判(分列 == sorted(分列, reverse=True), "CF7 主序仍是分子链原分（CE4 不改）", {"分": 分列})
        src = open(os.path.join(BASE, "接口总线服务.py"), encoding="utf-8").read()
        判(all(('"%s"' % k) not in src for k in ("总分", "调制", "参与度")),
           "CF1 无合并总分字段（总分/调制/参与度）")
    finally:
        os.environ.pop("XIAOMOXING_DATA", None)


def 并发部分():
    """CF6：一键训练运行中，/对话 仍能答。"""
    cfg = {"允许跨域": ["http://127.0.0.1"], "令牌": TOKEN, "日限默认": 5, "已签卡": [],
           "环境自检测": {"放行": ["读", "写", "问", "说", "时钟"], "考察": [], "缺口": []}}
    with open(os.path.join(TD, "总线配置.json"), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    环境 = os.environ.copy()
    环境["PYTHONUNBUFFERED"] = "1"
    环境["XIAOMOXING_DATA"] = TD
    proc = subprocess.Popen([sys.executable, "接口总线服务.py", str(PORT)], cwd=BASE,
                            env=环境, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1)
    try:
        ok = False
        for _ in range(100):
            try:
                urllib.request.urlopen("http://127.0.0.1:%d/route-table" % PORT, timeout=1).read()
                ok = True
                break
            except Exception:
                time.sleep(0.2)
        if not ok:
            print("服务未起：", proc.poll())
            return
        目标 = 200
        结果 = {}

        def 跑训练():
            结果["训练"] = post("/一键训练", {"拍数": 目标, "落盘": False}, timeout=180)

        th = threading.Thread(target=跑训练, daemon=True)
        th.start()
        延迟 = []
        训练中答 = 0
        t0 = time.time()
        while th.is_alive() and time.time() - t0 < 120:
            ev = get("/状态", timeout=2)[1].get("ev")
            t1 = time.time()
            s, r = post("/对话", {"文本": "编程是什么"}, auth=None, timeout=30)
            延迟.append(round(time.time() - t1, 3))
            if s == 200 and isinstance(ev, int) and 0 < ev < 目标:
                训练中答 += 1
            time.sleep(0.1)
        th.join(timeout=180)
        s, d = 结果.get("训练", (0, {}))
        判(s == 200 and d.get("ev") == 目标 and d.get("入流", 0) > 0,
           "CF6 训练跑到目标且每拍文本入账",
           {"ev": d.get("ev"), "入流": d.get("入流")})
        判(训练中答 > 0 and 延迟 and max(延迟) < 15,
           "CF6 训练进行中 /对话 可答（分片让锁）",
           {"训练中答数": 训练中答, "最大延迟": max(延迟) if 延迟 else None})
        s, r = post("/对话", {"文本": "教材里讲什么"}, timeout=30)
        判(s == 200 and r.get("账状态", {}).get("入流数", 0) > 0,
           "CF6 训练后账里已有训练文本", {"入流数": r.get("账状态", {}).get("入流数")})
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def main():
    try:
        账本部分()
        总线部分()
        并发部分()
    finally:
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
