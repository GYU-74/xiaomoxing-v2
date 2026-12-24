#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 CY：单聊实时打断；新要求立即入同一份记忆账，旧结果不覆盖当前轮。"""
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
TD = tempfile.mkdtemp(prefix="cy_")
PORT = 4593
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


def main():
    os.environ["XIAOMOXING_DATA"] = TD
    m = _载("bus_cy", os.path.join(BASE, "接口总线服务.py"))
    新 = "刚才的程序要求是什么"
    旧行数 = 0
    logp = None
    try:
        行 = m.chat_ingest(新, 源="真人", 权=1.0)
        res, code = 行 if isinstance(行, tuple) else (行, 200)
        logp = m._记账().日志
        if os.path.isfile(logp):
            旧行数 = sum(1 for x in open(logp, encoding="utf-8") if x.strip())
        last = json.loads(open(logp, encoding="utf-8").read().strip().splitlines()[-1])
        判(code == 200 and res.get("拍", 0) > 0 and res.get("账", {}).get("在册")
           and last.get("文") == 新 and last.get("源") == "真人",
           "CY1 新要求立即以真人事件进同一份记忆账",
           {"拍": res.get("拍"), "文": last.get("文"), "源": last.get("源")})
        再, code2 = m.chat_ingest(新, 源="真人", 权=1.0)
        if not isinstance(再, dict):
            再, code2 = 再, 200
        行数2 = sum(1 for x in open(logp, encoding="utf-8") if x.strip())
        判(code2 == 200 and 再.get("调用") and 行数2 == 旧行数,
           "CY1b 同一要求重复入流只记调用，不推拍不涨日志",
           {"调用": 再.get("调用"), "日志行数": [旧行数, 行数2]})
        判(再.get("拍") == res.get("拍"), "CY1c 重复不入新拍",
           {"首拍": res.get("拍"), "再拍": 再.get("拍")})
    except Exception as e:
        判(False, "CY1 立即入流", "%s: %s" % (type(e).__name__, e))

    # 总线 HTTP /入流 路由（不依赖 Qt）
    cfg = {"允许跨域": ["http://127.0.0.1"], "令牌": "cy-test-token", "日限默认": 5, "已签卡": [],
           "环境自检测": {"放行": ["读", "写", "问", "说", "时钟"], "考察": [], "缺口": []}}
    with open(os.path.join(TD, "总线配置.json"), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["XIAOMOXING_DATA"] = TD
    proc = subprocess.Popen([sys.executable, "接口总线服务.py", str(PORT)], cwd=BASE,
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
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
        s, r = 0, {}
        if ok:
            data = json.dumps({"文本": "新想法：把输出改成表格", "源": "真人"},
                              ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                "http://127.0.0.1:%d%s" % (PORT, urllib.parse.quote("/入流")), data=data,
                                         headers={"Content-Type": "application/json"},
                                         method="POST")
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    s = resp.status
                    r = json.loads(resp.read().decode("utf-8", "replace"))
            except Exception as e:
                r = {"错误": str(e)}
        判(s == 200 and r.get("拍", 0) > 0 and r.get("账", {}).get("在册"),
           "CY2 POST /入流 路由可用（新要求不等旧轮即可进账）",
           {"code": s, "拍": r.get("拍"), "错误": r.get("错误")})
    finally:
        try:
            proc.terminate(); proc.wait(timeout=5)
        except Exception:
            proc.kill()

    # 前台源码结构断言（本机无 PySide6，不能起 Qt 控件）
    src = open(os.path.join(BASE, "qt_app.py"), encoding="utf-8").read()
    sec = src.split("def send_chat", 1)[1].split("def _build_train", 1)[0]
    判("self.chat_send_btn.setEnabled(False)" not in sec
       and "self._chat_epoch += 1" in sec and "def stale()" in sec,
       "CY3 发送不再禁用；每次发送递增轮次号")
    判("ingest(prompt)" in sec and "cancelled=stale" in sec
       and sec.count("if stale():") >= 5 and 'result.get("cancelled")' in sec,
       "CY3b 新要求先入流；旧工作检查点在工具/总线/回调处退出且旧结果丢弃",
       {"stale检查数": sec.count("if stale():")})
    判('self._chat_dialog_history.append({"role": "user", "name": "我", "content": prompt})'
       in sec and "history_before = list(self._chat_dialog_history)" in sec,
       "CY3c 新要求立即进对话历史（旧轮完成不覆盖）")
    lw = src.split("def _local_web_materials", 1)[1].split("def send_chat", 1)[0]
    判("cancelled=None" in lw and "_ChatCancelled" in lw and lw.count("_chk()") >= 5,
       "CY3d 本地网页工具在搜索/逐条/读取检查点可被取消",
       {"检查点数": lw.count("_chk()")})
    判("class _ChatCancelled" in src and "已打断上一轮，新要求已接入当前工作" in sec,
       "CY3e 有打断提示与取消异常类型")
    bus_src = open(os.path.join(BASE, "bus.py"), encoding="utf-8").read()
    判("def ingest(self, text" in bus_src and '"/入流"' in bus_src,
       "CY4 总线客户端 Bus.ingest 已接 /入流")
    # 场域不单独成页：它是对话工作区里的一个作用（工作区=当前界面，不另立页面）
    判("self._build_field_code()" not in src
       and "15: \"场域编程" not in src
       and "elif index == 15" not in src
       and "open_chat_field_dialog" in src
       and "chat_field_action" in src,
       "CY5 场域不再是独立页，只作对话工具入口",
       {"建页": "self._build_field_code()" in src})

    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    shutil.rmtree(TD, ignore_errors=True)
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
