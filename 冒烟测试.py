# -*- coding: utf-8 -*-
"""打包产物冒烟测试。

用法（在模型包目录，生成 exe 之后）：
    python 冒烟测试.py                 # 自动找 dist/小模型客户端.exe
    python 冒烟测试.py 路径\\到\\exe      # 指定 exe

做的事：把 exe 以 --serve 模式拉起 → 走完整接口链路 → 关掉 → 报告 PASS/FAIL。
只用标准库；产物写到临时目录，不污染 dist/。
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8799
WEB_PORT = 8798


class _Page(BaseHTTPRequestHandler):
    def do_GET(self):
        body = ("<html><head><title>冒烟网页</title></head><body><h1>标题</h1>"
                "<p>第一句话，用来验证抓取。</p><p>第二句话，用来验证切句。</p>"
                "<p>第三句话，用来验证模型读到。</p></body></html>").encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass
BASE = os.path.dirname(os.path.abspath(__file__))
NAMES = ["小模型客户端.exe", "小模型客户端"]


def find_exe(argv):
    if len(argv) > 1:
        p = os.path.abspath(argv[1])
        return p if os.path.isfile(p) else None
    for d in (os.path.join(BASE, "dist"), BASE):
        for n in NAMES:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    return None


def port_free(port):
    s = socket.socket()
    s.settimeout(0.4)
    try:
        return s.connect_ex(("127.0.0.1", port)) != 0
    finally:
        s.close()


def http(path, params=None, payload=None, timeout=120):
    url = "http://127.0.0.1:%d/%s" % (PORT, urllib.parse.quote(path))
    if params:
        url += "?" + urllib.parse.urlencode(params)  # 中文与特殊字符按 querystring 规则编码
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"raw": raw[:300]}
    except Exception as e:  # 连接失败等
        return -1, {"err": str(e)}


def wait_ready(proc, seconds=40):
    t0 = time.time()
    while time.time() - t0 < seconds:
        if proc.poll() is not None:
            return False
        if not port_free(PORT):
            return True
        time.sleep(0.4)
    return False


def kill_tree(proc):
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=8)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def main():
    exe = find_exe(sys.argv)
    print("=" * 52)
    print("  小模型客户端 · 打包产物冒烟测试")
    print("=" * 52)
    if not exe:
        print("[失败] 没找到打包产物。")
        print("       先在 Windows 上双击 build_exe.bat 生成 dist\\小模型客户端.exe，")
        print("       或把 exe 路径作为参数传入：python 冒烟测试.py D:\\xxx\\小模型客户端.exe")
        return 2

    size_mb = os.path.getsize(exe) / 1024 / 1024
    print("产物：%s" % exe)
    print("大小：%.1f MB" % size_mb)
    if size_mb < 5:
        print("[失败] 文件体积过小，可能不是完整打包产物（正常约 20-30 MB）。")
        return 2
    if not port_free(PORT):
        print("[失败] 端口 %d 被占用。请先关掉正在运行的客户端或服务，再试。" % PORT)
        return 2

    data_dir = tempfile.mkdtemp(prefix="smoke_")
    # 权限表：只放行本机，用来验证「无权限被拒 / 有权限放行」
    open(os.path.join(data_dir, "权限.md"), "w", encoding="utf-8").write(
        "#口径=KU-MOL/v0.2\n"
        "实例=总线‖可调=抓取,投喂,落盘‖域=127.0.0.1,localhost‖日限=50‖写=1\n")
    web = ThreadingHTTPServer(("127.0.0.1", WEB_PORT), _Page)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    env = dict(os.environ)
    env["XIAOMOXING_PORT"] = str(PORT)
    env["XIAOMOXING_DATA"] = data_dir   # 产物写临时目录，不污染 dist/
    results = []

    def step(name, ok, detail=""):
        results.append((name, ok, detail))
        print("  %s %s%s" % ("[通过]" if ok else "[失败]", name,
                            ("  -> " + detail) if detail else ""))

    print("\n启动中（一次性单文件程序首次启动需解压，请稍候）…")
    t0 = time.time()
    proc = subprocess.Popen([exe, "--serve"], cwd=os.path.dirname(exe), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_ready(proc):
            step("启动服务", False, "进程未监听端口（可能崩溃或被杀毒软件拦截）")
            return _report(results, 1)
        step("启动服务", True, "%.1f 秒" % (time.time() - t0))

        code, body = http("/状态")
        step("未建模型时 /状态 返回提示", code == 400, "HTTP %s" % code)

        code, body = http("/新跑", payload={"拍数": 30})
        ok = code == 200 and body.get("ev") == 30
        step("新跑 30 拍", ok, "ev=%s" % body.get("ev"))

        code, body = http("/拍", {"n": 10})
        ok = code == 200 and body.get("走了") == 10
        step("推进 10 拍", ok, "ev=%s" % body.get("ev"))

        code, body = http("/状态")
        ok = code == 200 and body.get("ev") == 40 and body.get("cells")
        step("状态与细胞", ok, "ev=%s 细胞=%s" % (body.get("ev"), len(body.get("cells") or [])))

        code, body = http("/记忆", {"limit": 5})
        ok = code == 200 and isinstance(body, dict) and "条" in body
        step("记忆查询", ok, "总条=%s" % (body.get("总条") if isinstance(body, dict) else "?"))

        tmp_md = os.path.join(data_dir, "冒烟投喂.md")
        with open(tmp_md, "w", encoding="utf-8") as f:
            f.write("# 冒烟投喂\n用于验证投喂后进程内热重载。\n")
        before = (http("/重载", payload={})[1] or {}).get("榜数") or 0
        code, body = http("/投喂", payload={"文件": [tmp_md]})
        ok = (code == 200 and bool(body.get("新增"))
              and body.get("生效") == "立即" and body.get("榜数") == before + 1
              and body.get("ev") == 40)
        step("投喂并热重载（不重启）", ok,
             "榜数 %s→%s ev=%s" % (before, body.get("榜数"), body.get("ev")))

        # === AI 浏览器（方案A）：权限 → 抓取 → 入库 → 按句读到 ===
        code, body = http("/工具/抓取", payload={"网址": "http://example.com/"})
        step("无权限域名被拒", code == 403, "HTTP %s · %s" % (code, body.get("错误", "")))

        code, body = http("/工具/抓取", payload={"网址": "http://127.0.0.1:%d/" % WEB_PORT})
        sha = body.get("sha16") or ""
        ok = code == 200 and bool(body.get("新增")) and "title" not in body
        step("有权限抓取入库", ok, "%s · sha=%s" % (body.get("标题", ""), sha[:8]))

        # 写=0：即使有抓取权限，也不许往材料库写
        http("/权限", payload={"域": ["127.0.0.1", "localhost"], "日限": 50,
                               "可调": ["抓取", "投喂", "落盘"], "写": 0})
        code, body = http("/工具/抓取", payload={"网址": "http://127.0.0.1:%d/" % WEB_PORT})
        step("写=0 时抓取被拒", code == 403, "HTTP %s · %s" % (code, body.get("错误", "")))
        http("/权限", payload={"域": ["127.0.0.1", "localhost"], "日限": 50,
                               "可调": ["抓取", "投喂", "落盘"], "写": 1})
        # 设置页「任何网站」= 域 *

        http("/权限", payload={"域": ["*"], "日限": 50,
                               "可调": ["抓取", "投喂", "落盘"], "写": 1})
        code, body = http("/工具/抓取", payload={"网址": "http://127.0.0.1:%d/" % WEB_PORT})
        step("「任何网站」通配放行", code == 200, "HTTP %s" % code)

        code, kb = http("/知识库")
        got = [x for x in (kb or []) if x.get("sha16") == sha] if isinstance(kb, list) else []
        ok = bool(got) and got[0].get("句数", 0) >= 3
        step("知识库可见并已切句", ok, "句数=%s" % (got[0].get("句数") if got else "?"))

        code, body = http("/对话", payload={"文本": "冒烟 网页 抓取"})
        ok = code == 200 and bool(body.get("命中")) and bool(body.get("答"))
        step("对话检索命中", ok, "命中 %s 条" % len(body.get("命中") or []))

        code, body = http("/权限", payload={"域": [], "日限": 50,
                                            "可调": ["抓取", "投喂", "落盘"]})
        code2, _ = http("/工具/抓取", payload={"网址": "http://127.0.0.1:%d/" % WEB_PORT})
        step("设置页保存权限即生效", code == 200 and code2 == 403,
             "保存 HTTP %s → 再抓 HTTP %s" % (code, code2))

        code, body = http("/新跑", payload={"拍数": 60})
        recs = body.get("账") or []
        wen = [x for x in recs if (x.get("stim") or {}).get("解析") == "句"]
        step("模型按句读到", bool(wen), "文拍 %d 条" % len(wen))

        code, body = http("/落盘", payload={})
        run = body.get("目录") if isinstance(body, dict) else None
        step("落盘", code == 200 and bool(run), str(run))

        code, body = http("/产物", {"since": 0})
        arts = (body or {}).get("产物") or []
        ok = (code == 200 and len(arts) >= 1
              and all(all(k in a for k in ("名", "字节", "路径", "序")) for a in arts))
        step("产物事件", ok, "%d 件" % len(arts))

        last = (body or {}).get("末序") or 0
        code2, body2 = http("/产物", {"since": last})
        more = (body2 or {}).get("产物") or []
        step("产物增量", code2 == 200 and len(more) == 0,
             "since=%s → %d 件" % (last, len(more)))

        if run:
            code, body = http("/运行列表")
            ok = code == 200 and any((x.get("目录") == run) for x in (body or []))
            step("运行列表可见", ok)

            code, body = http("/日志", {"运行": run, "起": 0, "止": 100})
            ok = code == 200 and isinstance(body, list) and len(body) >= 30
            step("事件日志可读", ok, "%s 拍" % (len(body) if isinstance(body, list) else 0))

            rows = body if isinstance(body, list) else []
            ju = [x for x in rows if (x.get("stim") or {}).get("解析") == "句"]
            chuang = [x for x in rows if (x.get("stim") or {}).get("解析") == "窗"]
            lens = {(x["stim"].get("字节")) for x in ju}
            ok = bool(ju) and bool(chuang) and len(lens) > 1
            step("解析律（文按句/图声按窗）", ok,
                 "句%d拍 窗%d拍 句长%s" % (len(ju), len(chuang), sorted(lens)[:4]))

            code, body = http("/音符", {"运行": run})
            ok = code == 200 and isinstance(body, list) and len(body) > 0
            step("音符可读", ok, "%s 音" % (len(body) if isinstance(body, list) else 0))

            rb = os.path.join(data_dir, "输出", run)
            zp = os.path.join(rb, "存档正本.md")
            try:
                zt = open(zp, encoding="utf-8").read()
            except Exception:
                zt = ""
            ok = ("档=YF1:" in zt and "‖钉=" in zt
                  and os.path.isfile(os.path.join(rb, "总司令版.md")))
            step("家档三件齐（正本+人读+JSON影子）", ok,
                 "正本 %d 字符" % len(zt))
            step("产物落在隔离目录", os.path.isdir(rb))
    finally:
        kill_tree(proc)
        try:
            web.shutdown()
        except Exception:
            pass
        shutil.rmtree(data_dir, ignore_errors=True)

    return _report(results, 0)


def _report(results, hard_fail):
    total = len(results)
    passed = sum(1 for _, ok, _ in results if ok)
    print("\n" + "-" * 52)
    print("结果：%d / %d 项通过" % (passed, total))
    if hard_fail or passed != total:
        print("结论：不通过。把上面标记 [失败] 的行发我。")
        return 1
    print("结论：通过 —— 这份产物可以拷到别的电脑直接用。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
