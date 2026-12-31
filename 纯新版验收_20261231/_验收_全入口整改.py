# -*- coding: utf-8 -*-
"""全入口整改验收：HTTP／SSE／CLI／快照重放／Qt 构造／旧链静态扫描。

全部数据写入一次性隔离目录，不读取或修改随包生产记忆。失败也保存报告。
"""
from __future__ import annotations

import json
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import inspect
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
REPORT = HERE / "全入口整改_实测证据.json"
DATA = Path(tempfile.mkdtemp(prefix="全入口整改_"))
TOKEN = secrets.token_hex(16)
ENV = dict(os.environ, XIAOMOXING_DATA=str(DATA))
RESULTS = []


def record(name, ok, evidence=None):
    row = {"项": name, "过": bool(ok), "证据": evidence}
    RESULTS.append(row)
    print(("[过] " if ok else "[不过] ") + name +
          (" · " + json.dumps(evidence, ensure_ascii=False)[:700] if evidence is not None else ""),
          flush=True)
    if not ok:
        raise AssertionError(name + "：" + str(evidence)[:1000])


def request(port, path, payload=None, params=None, raw=False, method=None):
    url = "http://127.0.0.1:%d%s" % (port, urllib.parse.quote(path))
    if params:
        url += "?" + urllib.parse.urlencode(params)
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Authorization": "Bearer " + TOKEN}
    if body is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=body, headers=headers,
                                 method=method or ("POST" if body is not None else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            content = response.read()
            return response.status, content if raw else json.loads(content.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        content = exc.read()
        if raw:
            return exc.code, content
        try:
            return exc.code, json.loads(content.decode("utf-8"))
        except Exception:
            return exc.code, {"原文": content.decode("utf-8", "replace")[:1000]}


def run_http():
    (DATA / "总线配置.json").write_text(json.dumps({
        "令牌": TOKEN, "允许跨域": ["http://127.0.0.1"]}), encoding="utf-8")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    log_path = DATA / "服务.log"
    with log_path.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen([sys.executable, "接口总线服务.py", str(port)], cwd=ROOT,
                                env=ENV, stdout=log, stderr=subprocess.STDOUT)
        try:
            state = None
            for _ in range(300):
                if proc.poll() is not None:
                    raise RuntimeError("服务提前退出：" + log_path.read_text(encoding="utf-8")[-2000:])
                try:
                    code, state = request(port, "/状态")
                    if code == 200:
                        break
                except Exception:
                    time.sleep(0.05)
            else:
                raise RuntimeError("服务未就绪：" + log_path.read_text(encoding="utf-8")[-2000:])
            record("HTTP 状态来自唯一账", state.get("模式") == "纯局部激活" and state.get("全扫") is False,
                   {k: state.get(k) for k in ("模式", "全扫", "账行", "唯一日志")})
            for path, payload in (("/新跑", {}), ("/读档", {}), ("/恢复", {}),
                                  ("/拍", None), ("/细胞", None), ("/借阅", None)):
                code, body = request(port, path, payload)
                record("旧入口明确删除 " + path, code == 404, {"HTTP": code, "返回": body})
            code, body = request(port, "/一键训练", {"拍数": 30})
            record("旧拍数训练拒绝", code == 400, {"HTTP": code, "返回": body})

            events = ["入口太阳事件。", "入口月亮事件。"]
            code, trained = request(port, "/一键训练", {
                "句们": events, "源": "HTTP入口验收", "落盘": True})
            record("HTTP 真实文本批量训练", code == 200 and trained.get("新事件") == 2
                   and trained.get("账行增量") == 2,
                   {k: trained.get(k) for k in ("新事件", "账行增量", "ev", "续训")})
            run = trained["落盘"]["目录"]
            record("新事件导出不是检查点", trained["落盘"]["摘要"]["可恢复"] is False,
                   {"目录": run, "恢复方式": trained["落盘"]["摘要"]["恢复方式"]})
            code, repeated = request(port, "/落盘", {})
            record("重复导出不造新历史", code == 200 and repeated.get("重复落盘") is True,
                   {"目录": repeated.get("目录"), "拍": repeated.get("拍")})

            code, memory = request(port, "/记忆", params={"文本": events[0]})
            record("HTTP 局部记忆", code == 200 and memory["当前"]["在册"]
                   and memory["全扫"] is False and memory["局部痕"]["遍历全索引"] is False,
                   {"当前权": memory["当前"]["当前浮点权"],
                    "路径": memory["局部痕"]["搜索路径"]})
            code, empty_memory = request(port, "/记忆")
            record("空记忆查询不暗退全账", code == 400, empty_memory)

            code, ingest = request(port, "/入流", {
                "文本": "入口第三事件。", "源": "HTTP入口验收", "差分得到": 1, "等待压入": True})
            record("HTTP 单条显式得到入流", code == 200 and ingest["入流"].get("差分得到") == 1.0,
                   {"拍": ingest.get("拍"), "得到": ingest["入流"].get("差分得到")})
            code, chat = request(port, "/对话", {"文本": events[0]})
            record("HTTP 对话同链", code == 200 and isinstance(chat, dict) and "答" in chat,
                   {"状态": chat.get("状态"), "全扫": chat.get("全扫")})
            code, sse = request(port, "/对话/流式", params={"文本": events[0]}, raw=True)
            record("HTTP SSE 同链", code == 200 and b"[DONE]" in sse, {"字节": len(sse)})
            # 停服前排队列：对话与 SSE 提交的慢压必须真的落完，不能停机时吞件。
            # 60 秒是防挂死的上限，不是判据阈值；判据只看「待压入=0 且 压入中=0」。
            deadline = time.monotonic() + 60
            while True:
                code, workspace = request(port, "/工作区", params={"limit": 200})
                pending = int((workspace.get("状态") or {}).get("待压入", 0) or 0)
                working = int((workspace.get("状态") or {}).get("压入中", 0) or 0)
                if code == 200 and pending == 0 and working == 0:
                    break
                if time.monotonic() >= deadline:
                    raise TimeoutError("停服前慢压队列未清空：" + json.dumps(workspace, ensure_ascii=False)[:1200])
                time.sleep(0.05)
            record("停服前对话与SSE慢压队列全部真实完成", code == 200 and pending == 0 and working == 0,
                   {"待压入": pending, "压入中": working,
                    "已压入": (workspace.get("状态") or {}).get("已压入")})
            code, snapshot = request(port, "/存档", {})
            record("HTTP 唯一账快照", code == 200 and snapshot.get("可续跑") is True
                   and snapshot.get("账行", 0) >= 3,
                   {k: snapshot.get(k) for k in ("档", "账行", "续跑方式")})
            code, runs = request(port, "/运行列表")
            record("历史目录只读", code == 200 and any(
                x.get("目录") == run and not x.get("可恢复") for x in runs), run)
            code, rows = request(port, "/日志", params={
                "运行": run, "起": 0, "止": 20, "原始": 1})
            record("导出日志含真实主链Trace", code == 200 and len(rows) == 2 and all(
                x.get("链") == "工作区→后台慢压缩→chat_ingest→记忆账.入流→局部读" for x in rows), len(rows))
            for path in ("/总览", "/限额"):
                code, body = request(port, path)
                record("通用只读路由 " + path, code == 200,
                       body.get("记忆库") if path == "/总览" else body.get("实值"))
            code, table = request(port, "/路由表")
            flat = json.dumps(table, ensure_ascii=False)
            record("发布路由表无旧入口", code == 200 and all(x not in flat for x in (
                "/新跑", "/读档", "/恢复", "/细胞", "/借阅", "/拍?")), {"HTTP": code})
            code, final_state = request(port, "/状态")
            record("停服前基准账态可读", code == 200,
                   {k: final_state.get(k) for k in ("ev", "入流总数", "账行")})
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=3)
    return final_state


def run_cli(base):
    outputs = []
    for offset, (script, text) in enumerate((("接着练.py", "CLI第四事件。"),
                                            ("跑起来.py", "CLI第五事件。")), 1):
        expected = int(base["ev"]) + offset
        cp = subprocess.run([sys.executable, script, "--句", text,
                             "--源", "CLI入口验收", "--落盘"], cwd=ROOT, env=ENV,
                            capture_output=True, text=True, timeout=240)
        record(script + " 可执行", cp.returncode == 0,
               {"returncode": cp.returncode, "stderr": cp.stderr[-1000:]})
        out = json.loads(cp.stdout)
        outputs.append(out)
        record(script + " 自动重放续练", out.get("ev") == expected and out.get("新事件") == 1
               and out.get("账行增量") == 1
               and out["摘要"].get("入流总数") == int(base["入流总数"]) + offset
               and out["摘要"].get("账行") == int(base["账行"]) + offset,
               {k: out.get(k) for k in ("ev", "新事件", "账行增量")}
               | {"重放行数": out["摘要"].get("重放行数"),
                  "入流总数": out["摘要"].get("入流总数"), "账行": out["摘要"].get("账行"),
                  "停服前基准": {k: base.get(k) for k in ("ev", "入流总数", "账行")}})
    cp = subprocess.run([sys.executable, "跑起来.py", "1200"], cwd=ROOT, env=ENV,
                        capture_output=True, text=True, timeout=60)
    record("旧 CLI 拍数入口拒绝", cp.returncode != 0 and "旧拍数入口已删除" in cp.stderr,
           {"returncode": cp.returncode, "stderr": cp.stderr[-300:]})
    log_path = DATA / "场域编程" / "记忆账.jsonl"
    rows = [json.loads(x) for x in log_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    expected_texts = {"入口太阳事件。", "入口月亮事件。", "入口第三事件。", "CLI第四事件。", "CLI第五事件。"}
    record("五个入口事件只有一份正本", expected_texts.issubset({x.get("文") for x in rows})
           and len(list(DATA.rglob("记忆账.jsonl"))) == 1,
           {"日志行": len(rows), "正本件数": len(list(DATA.rglob("记忆账.jsonl")))})


def run_static_and_gui():
    forbidden = re.compile(r"host\.Sim|class\s+细胞会话|\bSIM\b|new_sim|mem_react|_restore_state")
    hits = []
    for path in ROOT.glob("*.py"):
        if path.name == "冒烟测试.py":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if forbidden.search(line):
                hits.append({"文件": path.name, "行": number, "文": line.strip()[:200]})
    record("产品源码旧 Sim 执行链零命中", not hits, hits)
    host_text = (ROOT / "05_宿主解释器.py").read_text(encoding="utf-8")
    record("根多模态工具无旧算法与主入口", not re.search(
        r"class\s+(Cell|Sim)|def\s+(snapshot|restore|run_pump|main)|__main__", host_text),
        {"行数": len(host_text.splitlines())})
    legacy_sources = ("01_细胞源式主件.txt", "02_环境源式主件.txt", "03_事件泵源式.txt")
    record("当前主树不携带旧细胞与环境事件泵源式", all(not (ROOT / x).exists() for x in legacy_sources),
           {"已移除": [x for x in legacy_sources if not (ROOT / x).exists()]})
    cp = subprocess.run([sys.executable, "-m", "compileall", "-q", str(ROOT),
                         "-x", "纯新版验收_20261231|__pycache__"],
                        capture_output=True, text=True, timeout=240)
    record("全产品树编译", cp.returncode == 0, {"returncode": cp.returncode, "stderr": cp.stderr[-1000:]})

    import build_release
    helper_text = (ROOT / "build_exe_helper.py").read_text(encoding="utf-8")
    smoke_text = (ROOT / "冒烟测试.py").read_text(encoding="utf-8")
    release_main = (ROOT / "build_release.py").read_text(encoding="utf-8")
    record("发布链与冒烟真实携带慢压缩", "慢压缩.py" in build_release.APP_FILES and
           '"慢压缩"' in helper_text and '("慢压缩.py",           ".")' in helper_text and
           '"记忆账.py", "慢压缩.py"' in release_main and
           '"/工作区"' in smoke_text and "工作区→后台慢压缩→chat_ingest→记忆账.入流→局部读" in smoke_text and
           "异步入流不提前伪造成功" in smoke_text,
           {"发布白名单": "慢压缩.py" in build_release.APP_FILES,
            "exe隐藏导入": '"慢压缩"' in helper_text,
            "exe数据文件": '("慢压缩.py",           ".")' in helper_text,
            "编译清单": '"记忆账.py", "慢压缩.py"' in release_main,
            "冒烟工作区与异步202": '"/工作区"' in smoke_text and "异步入流不提前伪造成功" in smoke_text})

    import expbook
    import 接口总线服务 as 总线
    必传 = all(inspect.signature(fn).parameters[名].default is inspect.Parameter.empty
             for fn, 名 in ((expbook._chain, "联想差分尺"),
                            (expbook._联想分, "差分尺"),
                            (expbook.assoc_note, "差分尺"),
                            (expbook.compose, "联想差分尺"),
                            (总线._自主补证, "差分尺")))
    cp = subprocess.run([sys.executable, "expbook.py", "compose", "--need", "无尺入口验收"],
                        cwd=ROOT, env=ENV, capture_output=True, text=True, timeout=60)
    record("经验册组合器无尺旧入口在调用前拒绝", 必传 and cp.returncode == 2
           and "--联想差分尺" in cp.stderr,
           {"签名均必传": 必传, "returncode": cp.returncode, "stderr": cp.stderr[-500:]})

    gui_code = r'''
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--no-sandbox --disable-gpu"
os.environ["QT_QUICK_BACKEND"] = "software"
from PySide6.QtWidgets import QApplication
import qt_app
app = QApplication([])
w = qt_app.MainWindow(auto_start=False)
assert hasattr(w, "train_input") and hasattr(w, "mem_text_edit")
assert hasattr(w, "workspace_btn") and hasattr(w, "retry_slow_btn")
assert w.workspace_btn.text() == "只暂存工作区"
assert not hasattr(w, "cell_view") and not hasattr(w, "target_spin")
assert w.stack.count() >= 15
print({"pages": w.stack.count(), "train": w.train_input.isReadOnly(), "memory": hasattr(w, "memory_table")})
w.deleteLater()
app.processEvents()
'''
    cp = subprocess.run([sys.executable, "-c", gui_code], cwd=ROOT, env=ENV,
                        capture_output=True, text=True, timeout=180)
    record("Qt 新训练与局部记忆页真实构造", cp.returncode == 0,
           {"returncode": cp.returncode, "stdout": cp.stdout[-500:], "stderr": cp.stderr[-1200:]})


def main():
    error = None
    try:
        base = run_http()
        run_cli(base)
        run_static_and_gui()
    except Exception as exc:
        error = "%s: %s" % (type(exc).__name__, exc)
        print("[停止] " + error, flush=True)
    report = {"过": sum(1 for x in RESULTS if x["过"]), "总": len(RESULTS),
              "状态": "PASS" if error is None and all(x["过"] for x in RESULTS) else "FAIL",
              "错误": error, "项": RESULTS,
              "隔离数据": str(DATA), "生产记忆写入": False}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("状态", "过", "总", "错误")}, ensure_ascii=False), flush=True)
    return 0 if report["状态"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
