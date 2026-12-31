#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 BY 验收：一键训练接口（细胞生态仿真·实时态）。

隔离：XIAOMOXING_DATA 指向临时目录，服务只写临时目录，不碰模型目录产物。
"""
import json
import os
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
PORT = 4571
TD = tempfile.mkdtemp(prefix="by_train_")
TOKEN = "by-test-token"

通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def _url(path):
    return "http://127.0.0.1:%d%s" % (PORT, urllib.parse.quote(path, safe="/?=&"))


def get(path, auth=None, timeout=10):
    try:
        req = urllib.request.Request(_url(path))
        if auth:
            req.add_header("Authorization", "Bearer " + auth)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, str(e)


def post(path, body, auth=None, timeout=60):
    try:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            _url(path), data=data,
            headers={"Content-Type": "application/json"}, method="POST")
        if auth:
            req.add_header("Authorization", "Bearer " + auth)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, str(e)


def jload(text):
    try:
        return json.loads(text)
    except Exception:
        return {}


def main():
    cfg = {"允许跨域": ["http://127.0.0.1", "http://localhost"], "令牌": TOKEN,
           "日限默认": 5, "已签卡": [], "环境自检测": {"放行": ["读", "写", "问", "说", "时钟"],
                                                  "考察": [], "缺口": []}}
    with open(os.path.join(TD, "总线配置.json"), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["XIAOMOXING_DATA"] = TD
    proc = subprocess.Popen([sys.executable, "接口总线服务.py", str(PORT)],
                            cwd=BASE, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, bufsize=1)
    try:
        ok = False
        for _ in range(80):
            try:
                urllib.request.urlopen("http://127.0.0.1:%d/route-table" % PORT,
                                       timeout=1).read()
                ok = True
                break
            except Exception:
                time.sleep(0.2)
        if not ok:
            print("服务未起：", proc.poll())
            try:
                out, _ = proc.communicate(timeout=2)
                print(out[-1500:])
            except Exception:
                pass
            return 1

        s, b = get("/route-table")
        判(s == 200 and "一键训练" in b, "BY0 路由表含一键训练", {"status": s})

        # BY1 新建 + 推进 + 默认落盘
        s, b = post("/一键训练", {"拍数": 20})
        d = jload(b)
        s2, b2 = get("/状态")
        st = jload(b2)
        判(s == 200 and d.get("ev") == 20 and d.get("走了") == 20
           and d.get("目标") == 20 and d.get("到达目标") is True,
           "BY1 一键训练新建跑到目标拍", {"status": s, "ev": d.get("ev"), "走了": d.get("走了")})
        判(s2 == 200 and st.get("ev") == 20,
           "BY1b 完成后 GET /状态 为同一实时态", {"ev": st.get("ev")})

        # BY2 默认落盘
        lr = d.get("落盘") if isinstance(d.get("落盘"), dict) else {}
        run_dir = os.path.join(TD, "输出", str(lr.get("目录") or ""))
        判(bool(lr.get("目录")) and os.path.isfile(os.path.join(run_dir, "摘要.json"))
           and os.path.isfile(os.path.join(run_dir, "断点.json"))
           and os.path.isfile(os.path.join(run_dir, "逐拍账.jsonl.gz")),
           "BY2 默认落盘生成 摘要/断点/逐拍账",
           {"目录": lr.get("目录"), "拍": lr.get("拍")})

        # BY3 续训到新目标
        s, b = post("/一键训练", {"拍数": 30, "续训": True, "落盘": False})
        d = jload(b)
        判(s == 200 and d.get("ev") == 30 and d.get("走了") == 10
           and d.get("落盘") is None and d.get("续训") is True
           and (d.get("摘要") or {}).get("未落盘拍") == 10,
           "BY3 续训只推进差额、落盘=false 不写盘",
           {"ev": d.get("ev"), "走了": d.get("走了"), "未落盘": (d.get("摘要") or {}).get("未落盘拍")})
        # 续训无会话（重置服务内会话不可能；用 yishi 模式测拒）
        s, b = post("/新跑", {"mode": "yishi", "拍数": 0})
        s2, b2 = post("/一键训练", {"拍数": 10, "续训": True})
        判(s == 200 and s2 == 400 and "续训" in b2,
           "BY3b yishi 模式续训细胞被拒 400", {"status": s2})
        # 非续训可切回 cell 新建
        s, b = post("/一键训练", {"拍数": 6, "落盘": False})
        判(s == 200 and jload(b).get("ev") == 6, "BY3c 非续训可从 yishi 切回 cell 新建",
           {"status": s})

        # BY4 参数越界
        for body, name in (({"拍数": 0}, "拍数0"), ({"拍数": 100001}, "拍数超限"),
                           ({"拍数": "abc"}, "拍数非整数")):
            s, b = post("/一键训练", body)
            判(s == 400, "BY4 参数越界拒 400：" + name, {"status": s})

        # BY5 Bus 同接口 + Qt 客户端接线（静态）
        import bus as busmod
        bc = busmod.Bus("http://127.0.0.1:%d" % PORT, token=TOKEN)
        out = bc.one_click_train(ticks=9, persist=False)
        判(out.get("ev") == 9 and out.get("走了") == 9,
           "BY5 Bus.one_click_train 调用同路由", {"ev": out.get("ev")})
        s, b = post("/one-click-train", {"拍数": 4, "落盘": False})
        s2, b2 = post("/train-once", {"拍数": 5, "落盘": False})
        判(s == 200 and s2 == 200 and jload(b2).get("ev") == 5,
           "BY5a 英文别名 /one-click-train、/train-once 可用", {"status": [s, s2]})
        src = open(os.path.join(BASE, "qt_app.py"), encoding="utf-8").read()
        判("one_click_btn = QPushButton(\"一键训练\")" in src
           and "def one_click_train(self):" in src
           and "self.bus.one_click_train(" in src
           and "self.one_click_btn.clicked.connect(self.one_click_train)" in src,
           "BY5b Qt 客户端有一键训练按钮/处理函数/总线调用")

        # BY5c 训练中的实时态：长任务并发轮询 /状态 能看到中间 ev
        目标 = 500
        结果 = {}
        def run_long():
            结果["r"] = post("/一键训练", {"拍数": 目标, "落盘": False}, timeout=120)
        th = threading.Thread(target=run_long, daemon=True)
        th.start()
        中间 = []
        t0 = time.time()
        while th.is_alive() and time.time() - t0 < 20:
            s, b = get("/状态", timeout=2)
            if s == 200:
                ev = jload(b).get("ev")
                if isinstance(ev, int) and 0 < ev < 目标:
                    中间.append(ev)
            time.sleep(0.05)
        th.join(timeout=30)
        s, b = 结果.get("r", (0, ""))
        判(s == 200 and jload(b).get("ev") == 目标 and len(中间) > 0,
           "BY5c 训练进行中 GET /状态 可读实时中间拍",
           {"中间样本": 中间[:5], "样本数": len(中间), "终值": jload(b).get("ev")})

        # BY6 一键训练后既有接口继续可用
        s, b = get("/细胞")
        cells = jload(b) if b.startswith("[") else []
        s2, b2 = post("/落盘", {})
        判(s == 200 and isinstance(cells, list) and len(cells) > 0 and s2 == 200,
           "BY6 一键训练后 /细胞、/落盘 继续可用",
           {"细胞数": len(cells), "落盘": s2})

        # BY7 路由表/文档同步
        src_doc = open(os.path.join(BASE, "接口总线_API文档.md"), encoding="utf-8").read()
        判("POST /一键训练" in src_doc, "BY7 API 文档已补一键训练路由")
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            proc.kill()

    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
