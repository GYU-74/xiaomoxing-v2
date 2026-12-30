#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DU2／DW／CF2 的 HTTP 实测（真起总线，隔离数据目录）。

要对上的四处（审核回执点名）：
  1) 默认关全扫：不带 g 的未知问不回退全库；带总司令令牌且 g=1 才回退，且落一笔独立 Trace。
     请求体 g=1 而无令牌一律 403（判据 DU4：意图不是授权）。
  2) 点亮只碰倒排：返回里 `访问.事件` < `访问.账内事件`。
  3) 投喂真入账：`入账` > 0，且 记忆账.jsonl 行数真的变多（不是 HTTP 200 就算过）。
  4) 许可正例：改一个已存在可回证的文件 → 大法院准 → 签发 permit → 文件真改 → 行动结束回收。

不起前端（BUS_WEB_ROOT 留空），端口 4589，数据目录全在临时目录里。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = 4589
令牌 = "ev-token-20261227"
TD = tempfile.mkdtemp(prefix="bus_ev_")
通过 = 未过 = 0


def 判(ok, 名, 实=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实))


def 请(path, body=None, token=None, method=None):
    # 本专项验全扫与分案，不差分；HTTP 新默认上线后，旧对照必须显式关闭差分。
    if path == "/对话" and isinstance(body, dict):
        body = dict(body)
        body.setdefault("差分尺", False)
    # 中文路由必须先百分号编码——urllib 不会替你转（上一轮踩过这个坑）。
    url = "http://127.0.0.1:%d%s" % (PORT, urllib.parse.quote(path))
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data is not None else "GET"))
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8", "replace") or "{}")
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {"错误": "%s: %s" % (type(e).__name__, e)}


def _审计():
    p = os.path.join(TD, "输出", "_审计.jsonl")
    if not os.path.isfile(p):
        return []
    return [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]


def _账行():
    p = os.path.join(TD, "场域编程", "记忆账.jsonl")
    if not os.path.isfile(p):
        return 0
    return sum(1 for x in open(p, encoding="utf-8") if x.strip())


def main():
    json.dump({"允许跨域": ["http://127.0.0.1", "http://localhost"],
               "令牌": 令牌},
              open(os.path.join(TD, "总线配置.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    env = os.environ.copy()
    env["XIAOMOXING_DATA"] = TD
    env["BUS_WEB_ROOT"] = ""
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen([sys.executable, "接口总线服务.py", str(PORT)], cwd=BASE, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    try:
        for _ in range(60):
            if 请("/总览")[0] == 200:
                break
            time.sleep(0.5)
        码, 总览 = 请("/总览")
        判(码 == 200 and 总览.get("令牌已设") is True,
           "EV1 GET /总览 拿得到状态（清单请求 1 的正确路由）", {"码": 码, "令牌已设": 总览.get("令牌已设")})
        码2, 抓 = 请("/抓取状态")
        判(码2 == 200 and 抓.get("开") is False,
           "EV1b GET /抓取状态：后台抓取默认关", {"码": 码2, "开": 抓.get("开")})

        问 = "一个完全不在账里的新词zzyqx"
        码3, r1 = 请("/对话", {"text": 问})
        点1 = r1.get("点亮") or {}
        判(码3 == 200 and r1.get("全扫允许") is False and 点1.get("全扫") is False,
           "EV2 不带 g：默认不回退全库（全扫允许=False，点亮.全扫=False）",
           {"全扫允许": r1.get("全扫允许"), "点亮全扫": 点1.get("全扫"), "停止": 点1.get("停止")})
        访 = 点1.get("访问") or {}
        判(访.get("事件") is not None and 访.get("事件", 0) <= 访.get("账内事件", 0),
           "EV2b 点亮访问量如实回报（访问.事件 ≤ 账内事件）", 访)

        码4, r2 = 请("/对话", {"text": 问 + "乙", "g": 0})
        判(r2.get("全扫允许") is False and (r2.get("点亮") or {}).get("全扫") is False,
           "EV3 请求体写 g=0 不被忽略（假关闭也算关）", {"全扫允许": r2.get("全扫允许")})

        # 判据 DU4：请求体 g=1 只是意图，不是授权。无令牌一律 403。
        码5x, r3x = 请("/对话", {"text": 问 + "丙", "g": 1})
        判(码5x == 403 and r3x.get("全扫允许") is False,
           "EV4x 无令牌 g=1：403 拒，全扫允许=False",
           {"码": 码5x, "错误": str(r3x.get("错误"))[:60]})

        码5, r3 = 请("/对话", {"text": 问 + "丙", "g": 1}, token=令牌)
        判(码5 == 200 and r3.get("全扫允许") is True,
           "EV4 带总司令令牌且 g=1 才允许回退全库（全扫允许=True）",
           {"码": 码5, "全扫允许": r3.get("全扫允许"),
            "点亮全扫": (r3.get("点亮") or {}).get("全扫"),
            "点亮激活": len((r3.get("点亮") or {}).get("激活") or [])})
        # 真正没有乘客的未知词：种子空才真的走回退，这时才该标 全扫=True
        码5b, r3b = 请("/对话", {"text": "龘靐齉爩", "g": 1}, token=令牌)
        点3b = r3b.get("点亮") or {}
        判(码5b == 200 and r3b.get("全扫允许") is True and 点3b.get("全扫") is True,
           "EV4c 种子为空且带令牌 g=1：真回退全库并标 点亮.全扫=True",
           {"种子": len(点3b.get("种子") or []), "全扫": 点3b.get("全扫"),
            "命中": len(r3b.get("知识命中") or [])})
        追 = [x for x in _审计() if x.get("路由") == "/对话"]
        判(any("全扫开" in str(x.get("结果")) for x in 追)
           and any("全扫关" in str(x.get("结果")) for x in 追),
           "EV4b 显式 g 都落独立 Trace（开/关各一笔）", {"Trace 笔数": len(追)})

        料 = "投喂验收材料.md"
        open(os.path.join(TD, 料), "w", encoding="utf-8").write(
            "分子链检索是按共享分子找相近句子的方法\n"
            "投喂的材料要按句进入同一份记忆账\n")
        前 = _账行()
        码6, 投 = 请("/投喂", {"文件": 料}, token=令牌)
        后 = _账行()
        判(码6 == 200 and int(投.get("入账") or 0) > 0 and 后 > 前,
           "EV5 投喂真入账：入账>0 且 记忆账行数增长",
           {"入账": 投.get("入账"), "账行": [前, 后], "加了": 投.get("加了")})

        文 = os.path.join(TD, "证据.txt")
        open(文, "w", encoding="utf-8").write("旧内容\n")
        码7, r4 = 请("/对话", {"text": "改代码：%s|||旧内容|||新内容" % 文})
        许 = r4.get("许可") or {}
        改后 = open(文, encoding="utf-8").read() if os.path.isfile(文) else ""
        判(码7 == 200 and bool(许.get("id")) and 许.get("状态") == "已回收"
           and "新内容" in 改后,
           "EV6 许可正例：大法院准→签发→行动→回收（文件真改）",
           {"许可": 许, "落盘": "新内容" in 改后})
        判(any((x.get("庭") == "临时大法院" and x.get("判") == "准")
               for x in (r4.get("判词") or [])),
           "EV6b 判词里能看见分案与大法院判准", {"判词": r4.get("判词")})
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
