# -*- coding: utf-8 -*-
"""打包产物冒烟：只验纯局部唯一记忆账入口。

用法：python 冒烟测试.py [小模型客户端.exe 路径]
测试数据与随机令牌只落在临时目录；旧细胞路由必须明确 404，不能回退。
"""
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

PORT = 8799
BASE = os.path.dirname(os.path.abspath(__file__))
NAMES = ["小模型客户端.exe", "小模型客户端"]


def find_exe(argv):
    if len(argv) > 1:
        return os.path.abspath(argv[1]) if os.path.isfile(argv[1]) else None
    for directory in (os.path.join(BASE, "dist"), BASE):
        for name in NAMES:
            path = os.path.join(directory, name)
            if os.path.isfile(path):
                return path
    return None


def port_free():
    sock = socket.socket()
    sock.settimeout(0.3)
    try:
        return sock.connect_ex(("127.0.0.1", PORT)) != 0
    finally:
        sock.close()


def http(path, params=None, payload=None, token="", timeout=120):
    url = "http://127.0.0.1:%d%s" % (PORT, urllib.parse.quote(path))
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = None
    headers = {"Accept": "application/json", "Authorization": "Bearer " + token}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    request = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8"))
        except Exception:
            return exc.code, {}
    except Exception as exc:
        return -1, {"错误": str(exc)}


def stop(proc):
    proc.terminate()
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=3)


def main():
    exe = find_exe(sys.argv)
    if not exe:
        print("[失败] 没找到打包产物；可传入 exe 路径。")
        return 2
    if not port_free():
        print("[失败] 端口被占用：%d" % PORT)
        return 2
    data_dir = tempfile.mkdtemp(prefix="pure_local_smoke_")
    token = secrets.token_hex(16)
    with open(os.path.join(data_dir, "总线配置.json"), "w", encoding="utf-8") as f:
        json.dump({"令牌": token, "允许跨域": ["http://127.0.0.1"]}, f)
    env = dict(os.environ, XIAOMOXING_PORT=str(PORT), XIAOMOXING_DATA=data_dir,
               EVA_SLOW_INTERVAL="0.05")
    proc = subprocess.Popen([exe, "--serve"], cwd=os.path.dirname(exe), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    checks = []

    def check(name, condition, detail=""):
        checks.append((name, bool(condition)))
        print("%s %s%s" % ("[通过]" if condition else "[失败]", name,
                           (" · " + str(detail)) if detail else ""), flush=True)

    try:
        deadline = time.time() + 40
        while time.time() < deadline and port_free() and proc.poll() is None:
            time.sleep(0.3)
        check("服务启动", proc.poll() is None and not port_free())
        if proc.poll() is not None:
            return 1

        code, body = http("/状态", token=token)
        check("唯一账状态", code == 200 and body.get("模式") == "纯局部激活" and body.get("全扫") is False,
              body.get("账行"))
        for path, payload in (("/新跑", {}), ("/读档", {}), ("/恢复", {})):
            code, _ = http(path, payload=payload, token=token)
            check("旧入口删除 " + path, code == 404, code)
        code, _ = http("/拍", token=token)
        check("旧入口删除 /拍", code == 404, code)

        code, body = http("/一键训练", payload={"拍数": 30}, token=token)
        check("旧拍数训练拒绝", code == 400, body.get("错误"))
        code, staged = http("/工作区", payload={
            "文本": "我爱老婆＞老婆爱我+老婆替我写代码=",
            "数值们": [565549846, 564548664]}, token=token)
        check("工作区公式只暂存", code == 201 and staged.get("状态") == "仅工作区", staged)
        events = ["冒烟太阳事件。", "冒烟月亮事件。"]
        code, body = http("/一键训练", payload={"句们": events, "源": "打包冒烟", "落盘": True},
                          token=token)
        check("真实文本训练", code == 200 and body.get("新事件") == 2 and body.get("账行增量") == 2,
              {k: body.get(k) for k in ("新事件", "账行增量")})
        run = ((body.get("落盘") or {}).get("目录") if isinstance(body, dict) else None)
        check("新事件导出", bool(run) and ((body.get("落盘") or {}).get("摘要") or {}).get("可恢复") is False,
              run)

        code, memory = http("/记忆", {"文本": events[0]}, token=token)
        check("局部记忆读取", code == 200 and memory.get("全扫") is False and
              (memory.get("当前") or {}).get("在册") is True,
              (memory.get("局部痕") or {}).get("搜索路径"))
        code, snap = http("/存档", payload={}, token=token)
        check("唯一账快照", code == 200 and snap.get("可续跑") is True and snap.get("账行", 0) >= 2,
              snap.get("档"))
        code, runs = http("/运行列表", token=token)
        check("运行视图只读", code == 200 and any(x.get("目录") == run and not x.get("可恢复") for x in runs),
              run)
        code, rows = http("/日志", {"运行": run, "起": 0, "止": 20, "原始": 1}, token=token)
        check("导出日志可读", code == 200 and isinstance(rows, list) and len(rows) == 2,
              len(rows) if isinstance(rows, list) else code)
        check("导出日志走后台慢压Trace", isinstance(rows, list) and len(rows) == 2 and all(
            x.get("链") == "工作区→后台慢压缩→chat_ingest→记忆账.入流→局部读" for x in rows),
            [x.get("链") for x in rows] if isinstance(rows, list) else code)
        code, chat = http("/对话", payload={"文本": events[0]}, token=token)
        check("对话同走局部链", code == 200 and isinstance(chat, dict) and "答" in chat,
              chat.get("状态"))
        code, accepted = http("/入流", payload={
            "文本": "冒烟异步慢压事件。", "源": "打包冒烟", "差分得到": 1}, token=token)
        ids = accepted.get("工作区事件") or []
        check("异步入流不提前伪造成功", code == 202 and accepted.get("新事件") is None and len(ids) == 1,
              {"HTTP": code, "工作区事件": ids})
        final = {}
        deadline = time.time() + 20
        while ids and time.time() < deadline:
            code, workspace = http("/工作区", token=token)
            if code == 200:
                final = next((x for x in workspace.get("条", []) if x.get("id") == ids[0]), {})
                if final.get("状态") in ("已压入", "失败"):
                    break
            time.sleep(0.05)
        check("异步事件最终真实压入", final.get("状态") == "已压入", final.get("状态"))
    finally:
        if proc.poll() is None:
            stop(proc)
    failed = [name for name, ok in checks if not ok]
    print("结果：%d/%d" % (len(checks) - len(failed), len(checks)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
