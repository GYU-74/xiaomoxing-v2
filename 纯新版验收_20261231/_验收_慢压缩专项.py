# -*- coding: utf-8 -*-
"""工作区＋后台慢压缩专项验收。

全部使用一次性隔离目录；不读取或修改随包生产记忆。每个分组失败也保留报告，
其余独立分组继续执行，避免一个失败遮住后面的真实结果。
"""
from __future__ import annotations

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
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
REPORT = HERE / "慢压缩专项_实测证据.json"
RESULTS = []


def record(name, ok, evidence=None):
    row = {"项": name, "过": bool(ok), "证据": evidence}
    RESULTS.append(row)
    print(("[过] " if ok else "[不过] ") + name +
          (" · " + json.dumps(evidence, ensure_ascii=False, default=str)[:900]
           if evidence is not None else ""), flush=True)
    if not ok:
        raise AssertionError(name + "：" + str(evidence)[:1200])


def log_rows(data):
    path = Path(data) / "场域编程" / "记忆账.jsonl"
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def run_queue_group():
    from 慢压缩 import 慢压缩工作区

    data = Path(tempfile.mkdtemp(prefix="慢压缩队列_"))
    calls = []
    fail_switch = {"开": True}

    def callback(item):
        calls.append({"文": item["文"], "极": (item.get("载荷") or {}).get("极"),
                      "时": time.monotonic(), "尝试": item["尝试"]})
        if item["文"] == "失败原件必须保留。" and fail_switch["开"]:
            raise RuntimeError("专项故意失败，不得冒充已压入")
        return {"文": item["文"], "极": (item.get("载荷") or {}).get("极"), "真实回调": True}

    ws = 慢压缩工作区(str(data / "工作区.sqlite3"), callback, 间隔秒=0.20)
    try:
        first = ws.提交("后台事件甲。", 源="专项", 载荷={"极": 1, "差分得到": 2})
        ws.启动()
        begin = time.monotonic()
        staged = [
            ws.暂存("我爱老婆", 源="快通道", 载荷={"公式们": ["我爱老婆＞老婆爱我+老婆替我写代码="]}),
            ws.暂存("565549846+564548664", 源="快通道", 载荷={"数值们": [565549846, 564548664]}),
            ws.暂存("并列公式持续变化", 源="快通道", 载荷={"思考数串": [0.25, -0.5, 0.75]}),
        ]
        elapsed = time.monotonic() - begin
        record("工作区公式与中间数值不被慢闸阻塞", elapsed < 0.15 and
               all(x["状态"] == "仅工作区" for x in staged) and
               all(x["文"] not in {c["文"] for c in calls} for x in staged),
               {"三条暂存耗时秒": round(elapsed, 4), "慢间隔秒": ws.间隔秒,
                "状态": [x["状态"] for x in staged]})
        second = ws.提交("后台事件乙。", 源="专项", 载荷={"极": -1, "差分得到": -3})
        third = ws.提交("后台事件丙。", 源="专项", 载荷={"极": 1, "差分得到": 1})
        done = ws.等待([first["工作区事件"], second["工作区事件"], third["工作区事件"]], 超时=8)
        record("后台逐条压入且正负事件都保留", all(x["状态"] == "已压入" for x in done) and
               [x["结果"]["极"] for x in done] == [1, -1, 1],
               [{"文": x["文"], "状态": x["状态"], "极": x["结果"]["极"]} for x in done])
        successful = [x for x in calls if x["文"] in ("后台事件甲。", "后台事件乙。", "后台事件丙。")]
        gaps = [successful[i + 1]["时"] - successful[i]["时"] for i in range(len(successful) - 1)]
        record("后台相邻事件有真实低速间隔", len(gaps) == 2 and min(gaps) >= 0.15,
               {"间隔秒": [round(x, 4) for x in gaps], "配置秒": ws.间隔秒})
        staged_rows = ws.读([x["工作区事件"] for x in staged])
        record("仅工作区条目永不自动进入压入回调", all(x["状态"] == "仅工作区" for x in staged_rows) and
               not ({x["文"] for x in staged_rows} & {x["文"] for x in calls}),
               {"状态": [x["状态"] for x in staged_rows], "回调数": len(calls)})
    finally:
        ws._停止.set()
        ws.唤醒()
        if ws._线程:
            ws._线程.join(timeout=3)

    failed = ws.提交("失败原件必须保留。", 源="专项", 载荷={"极": -1, "修正关系": "保留原错与重试"})
    outcome = ws.压入一条()
    bad = ws.读([failed["工作区事件"]])[0]
    record("回调失败留下失败状态错误与原件", outcome["状态"] == "失败" and bad["状态"] == "失败" and
           bad["文"] == "失败原件必须保留。" and "专项故意失败" in bad["错误"] and
           bad["载荷"]["修正关系"] == "保留原错与重试",
           {"状态": bad["状态"], "文": bad["文"], "错误": bad["错误"], "载荷": bad["载荷"]})
    fail_switch["开"] = False
    retry_n = ws.重试失败()
    fixed = ws.压入一条()
    retried = ws.读([failed["工作区事件"]])[0]
    record("失败事件可重试且不丢原载荷", retry_n == 1 and fixed["状态"] == "已压入" and
           retried["状态"] == "已压入" and retried["尝试"] == 2 and
           retried["结果"]["极"] == -1,
           {"重试入队": retry_n, "状态": retried["状态"], "尝试": retried["尝试"],
            "结果": retried.get("结果")})

    restart_path = data / "重开.sqlite3"
    before = 慢压缩工作区(str(restart_path), callback, 间隔秒=0)
    only = before.暂存("重开后仍是工作区原件。", 载荷={"公式": "A+B=C"})
    pending = before.提交("重开后仍待压入。", 源="重开专项", 载荷={"极": -1})
    after = 慢压缩工作区(str(restart_path), callback, 间隔秒=0)
    state = after.状态()
    rows = after.读([only["工作区事件"], pending["工作区事件"]])
    record("队列跨实例重开保留暂存和待压入状态", state["仅工作区"] == 1 and state["待压入"] == 1 and
           [x["状态"] for x in rows] == ["仅工作区", "待压入"] and
           rows[1]["文"] == "重开后仍待压入。" and rows[1]["载荷"]["极"] == -1,
           {"状态": state, "条目": rows})
    resumed = after.压入一条()
    record("重开后可续跑原待压入事件", resumed["id"] == pending["工作区事件"] and
           resumed["状态"] == "已压入" and resumed["结果"]["极"] == -1,
           resumed)


def request(port, path, payload=None, params=None, method=None):
    url = "http://127.0.0.1:%d%s" % (port, urllib.parse.quote(path))
    if params:
        url += "?" + urllib.parse.urlencode(params)
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Authorization": "Bearer " + os.environ["EVA_TEST_TOKEN"]}
    if body is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=body, headers=headers,
                                 method=method or ("POST" if body is not None else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw.decode("utf-8"))
        except Exception:
            return exc.code, {"原文": raw.decode("utf-8", "replace")[:1000]}


def wait_http_done(port, ids, timeout=12):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        code, body = request(port, "/工作区", params={"limit": 200})
        if code == 200:
            table = {x["id"]: x for x in body["条"]}
            rows = [table.get(x, {"id": x, "状态": "缺失"}) for x in ids]
            if all(x["状态"] in ("已压入", "失败", "缺失") for x in rows):
                return rows, body
        time.sleep(0.02)
    raise TimeoutError("HTTP 工作区等待超时：" + json.dumps(rows, ensure_ascii=False))


def run_http_group():
    data = Path(tempfile.mkdtemp(prefix="慢压缩HTTP_"))
    token = secrets.token_hex(16)
    os.environ["EVA_TEST_TOKEN"] = token
    (data / "总线配置.json").write_text(json.dumps({
        "令牌": token, "允许跨域": ["http://127.0.0.1"]}), encoding="utf-8")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    env = dict(os.environ, XIAOMOXING_DATA=str(data), EVA_SLOW_INTERVAL="0.12")
    log_path = data / "服务.log"
    with log_path.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen([sys.executable, "接口总线服务.py", str(port)], cwd=ROOT,
                                env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(300):
                if proc.poll() is not None:
                    raise RuntimeError("服务提前退出：" + log_path.read_text(encoding="utf-8")[-2000:])
                try:
                    code, state = request(port, "/状态")
                    if code == 200:
                        break
                except Exception:
                    time.sleep(0.03)
            else:
                raise RuntimeError("服务未就绪")

            staged_texts = ["我爱老婆", "565549846+564548664", "我爱老婆＞老婆爱我+老婆替我写代码="]
            code, staged = request(port, "/工作区", {
                "文本": staged_texts[0], "公式们": [staged_texts[2]],
                "数值们": [565549846, 564548664], "思考数串": [0.1, 0.2]})
            record("HTTP 工作区默认只暂存不写长期记忆", code == 201 and staged["状态"] == "仅工作区" and
                   len(log_rows(data)) == 0,
                   {"HTTP": code, "回执": staged, "长期账行": len(log_rows(data))})
            for text in staged_texts[1:]:
                code, row = request(port, "/工作区", {"文本": text, "源": "HTTP快通道"})
                record("HTTP 快通道原句与数值只暂存：" + text[:12], code == 201 and
                       row["状态"] == "仅工作区" and len(log_rows(data)) == 0,
                       {"HTTP": code, "状态": row.get("状态"), "长期账行": len(log_rows(data))})

            async_events = ["异步后台事件甲。", "异步后台事件乙。"]
            code, accepted = request(port, "/一键训练", {
                "句们": async_events, "源": "HTTP慢压缩专项", "落盘": False,
                "等待压入": False, "差分得到": 2})
            record("异步训练返回202和队列凭证不伪造新事件", code == 202 and
                   accepted.get("新事件") is None and "重复调用" not in accepted and
                   accepted.get("压入状态") == "待压入" and
                   len(accepted.get("工作区事件") or []) == 2 and
                   all(str(x).startswith("WS-") for x in accepted.get("工作区事件") or []),
                   {"HTTP": code, "新事件": accepted.get("新事件"),
                    "工作区事件": accepted.get("工作区事件"), "说明": accepted.get("说明")})
            rows, workspace = wait_http_done(port, accepted["工作区事件"])
            record("HTTP 异步事件最终由后台真实压入", all(x["状态"] == "已压入" for x in rows) and
                   all(x.get("结果", {}).get("外部模型") is False for x in rows) and
                   {x["文"] for x in log_rows(data)} >= set(async_events),
                   [{"文": x["文"], "状态": x["状态"], "压缩ID": x["id"]} for x in rows])
            gaps = [rows[i + 1]["更新"] - rows[i]["更新"] for i in range(len(rows) - 1)]
            record("HTTP 队列完成时间体现真实慢间隔", len(gaps) == 1 and gaps[0] >= 0.08,
                   {"完成间隔秒": [round(x, 4) for x in gaps], "配置秒": 0.12})
            record("工作区暂存原件未混入长期日志", not ({staged_texts[0], staged_texts[1]} &
                   {x.get("文") for x in log_rows(data)}) and workspace["状态"]["仅工作区"] >= 3,
                   {"仅工作区": workspace["状态"]["仅工作区"], "长期账行": len(log_rows(data))})

            same_text = "同文也必须每次新增。"
            before_same = len(log_rows(data))
            same_replies = []
            for _ in range(2):
                code, same = request(port, "/入流", {
                    "文本": same_text, "源": "HTTP同文专项", "差分得到": 1,
                    "等待压入": True})
                same_replies.append((code, same))
            same_rows = [x for x in log_rows(data)
                         if x.get("文") == same_text and x.get("类") != "权变"]
            same_delta_rows = [x for x in log_rows(data)
                               if x.get("文") == same_text and x.get("类") == "权变"]
            record("同文两次各添事件与各自慢路权变且不计调用数",
                   all(code == 200 and not body.get("调用") and "重复调用" not in body
                       for code, body in same_replies)
                   and len(log_rows(data)) == before_same + 4 and len(same_rows) == 2
                   and len(same_delta_rows) == 2
                   and [x.get("增量") for x in same_delta_rows] == [0.3, -0.3]
                   and len({x.get("拍") for x in same_rows}) == 2
                   and same_rows[1].get("同文前件event_id") == same_rows[0].get("事件实例"),
                   {"回执": [{"拍": body.get("拍"), "调用": body.get("调用")}
                            for _, body in same_replies],
                    "事件": [{"拍": x.get("拍"), "得到": x.get("差分得到"),
                              "事件实例": x.get("事件实例"),
                              "同文前件": x.get("同文前件event_id")} for x in same_rows],
                    "权变": [{"增量": x.get("增量"), "目标": x.get("事件实例")}
                             for x in same_delta_rows]})
            from 记忆账 import 记忆账
            replayed = 记忆账(str(data))
            same_read = replayed.事件差分读数(same_text, 源="HTTP同文专项")
            record("同文第二回的差与重复扣落在第二行事件史",
                   len(same_read.get("明细") or []) == 2
                   and same_read["明细"][0].get("暂时得数") == 1.0
                   and same_read["明细"][1].get("期待") == 1.0
                   and same_read["明细"][1].get("差") == 0.0
                   and same_read["明细"][1].get("扣") == -1.0
                   and same_read["明细"][1].get("暂时得数") == -1.0,
                   {"状态": same_read.get("状态"), "明细": same_read.get("明细")})

            code, positive = request(port, "/入流", {
                "文本": "正反馈原件。", "源": "HTTP慢压缩专项", "差分得到": 2,
                "极": 1, "等待压入": True})
            record("正反馈同步等待后才给真实回执", code == 200 and positive["入流"]["极"] == 1 and
                   positive["入流"]["差分得到"] == 2.0 and positive.get("调用") is False and
                   positive["慢压缩回执"]["状态"] == "已压入",
                   {"HTTP": code, "入流": positive.get("入流"),
                    "队列状态": positive.get("慢压缩回执", {}).get("状态")})
            code, negative = request(port, "/入流", {
                "文本": "负反馈原件：这次答错了。", "源": "HTTP慢压缩专项", "差分得到": -3,
                "极": -1, "等待压入": True})
            record("负反馈负得到与原件沿慢链保留", code == 200 and negative["入流"]["极"] == -1 and
                   negative["入流"]["事件类"] == "负极" and negative["入流"]["差分得到"] == -3.0 and
                   any(x.get("文") == "负反馈原件：这次答错了。" and x.get("极") == -1 and
                       x.get("差分得到") == -3.0 for x in log_rows(data)),
                   {"HTTP": code, "入流": negative.get("入流")})
            code, ws_negative = request(port, "/工作区", {
                "文本": "工作区负反馈修正对。", "源": "HTTP慢压缩专项", "差分得到": -4,
                "极": -1, "压入": True, "等待压入": True})
            ws_ingest = (ws_negative.get("事件") or [{}])[0].get("入流", {})
            record("工作区显式压入不丢掉负反馈极性", code == 200 and ws_ingest.get("极") == -1 and
                   ws_ingest.get("事件类") == "负极" and ws_ingest.get("差分得到") == -4.0,
                   {"HTTP": code, "入流": ws_ingest})

            code, ingest_async = request(port, "/入流", {
                "文本": "单条异步入流原件。", "源": "HTTP慢压缩专项", "差分得到": 1})
            record("单条入流异步也是202而非提前成功", code == 202 and ingest_async.get("新事件") is None and
                   len(ingest_async.get("工作区事件") or []) == 1,
                   {"HTTP": code, "新事件": ingest_async.get("新事件"),
                    "工作区事件": ingest_async.get("工作区事件")})
            one, _ = wait_http_done(port, ingest_async["工作区事件"])
            record("单条异步入流最终可回读原事件", one[0]["状态"] == "已压入" and
                   any(x.get("文") == "单条异步入流原件。" for x in log_rows(data)), one[0])
            traces = [x.get("结果", {}).get("事件视图", {}).get("链") for x in rows]
            record("慢压缩Trace指向同一chat_ingest与唯一账", all(
                x == "工作区→后台慢压缩→chat_ingest→记忆账.入流→局部读" for x in traces) and
                all(x.get("结果", {}).get("唯一日志") == "场域编程/记忆账.jsonl" for x in rows),
                {"Trace": traces, "唯一日志": [x.get("结果", {}).get("唯一日志") for x in rows]})
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=3)


def run_replay_case(with_snapshot):
    label = "快照＋尾段" if with_snapshot else "无快照全量重放"
    data = Path(tempfile.mkdtemp(prefix="慢压缩幂等_"))
    seed = r'''
import json, os, sys
from 记忆账 import 记忆账
root = sys.argv[1]
账 = 记忆账(root)
账.入流("快照内原件甲。", 源="重放专项", 权=1.0, 差分得到=1, 压缩ID="WS-SNAPSHOT-A")
账.入流("快照内原件乙。", 源="重放专项", 权=1.0, 差分得到=-2, 极=-1, 压缩ID="WS-SNAPSHOT-B")
if sys.argv[2] == "snapshot":
    账._写快照()
    账.入流("尾段原件丙。", 源="重放专项", 权=1.0, 差分得到=3, 压缩ID="WS-TAIL-C")
print(json.dumps({"账行": 账.已写行数, "快照": os.path.isfile(账.快照)}, ensure_ascii=False))
'''
    cp = subprocess.run([sys.executable, "-c", seed, str(data), "snapshot" if with_snapshot else "plain"],
                        cwd=ROOT, capture_output=True, text=True, timeout=120)
    record(label + " 隔离账种子写入", cp.returncode == 0,
           {"returncode": cp.returncode, "stdout": cp.stdout[-500:], "stderr": cp.stderr[-1000:]})
    snapshot = data / "场域编程" / "记忆账快照.json"
    if not with_snapshot and snapshot.exists():
        snapshot.unlink()
    before = len(log_rows(data))
    retry = r'''
import json, os, sys
from 记忆账 import 记忆账
root = sys.argv[1]
账 = 记忆账(root)
before = 账.已写行数
a = 账.入流("篡改文本不得覆盖快照原件。", 源="另一个来源", 权=99, 差分得到=99, 压缩ID="WS-SNAPSHOT-A")
b = 账.入流("另一个篡改文本。", 源="另一个来源", 权=99, 差分得到=99, 压缩ID="WS-SNAPSHOT-B")
rows = [a, b]
if sys.argv[2] == "snapshot":
    rows.append(账.入流("尾段也被篡改。", 源="另一个来源", 权=99, 差分得到=99, 压缩ID="WS-TAIL-C"))
print(json.dumps({"前": before, "后": 账.已写行数, "重放行": 账.重放行数,
                  "快照": os.path.isfile(账.快照), "回": rows}, ensure_ascii=False))
'''
    cp = subprocess.run([sys.executable, "-c", retry, str(data), "snapshot" if with_snapshot else "plain"],
                        cwd=ROOT, capture_output=True, text=True, timeout=120)
    if cp.returncode != 0:
        record(label + " 跨进程重试执行", False,
               {"returncode": cp.returncode, "stderr": cp.stderr[-1200:]})
    out = json.loads(cp.stdout)
    expected_texts = ["快照内原件甲。", "快照内原件乙。"] + (["尾段原件丙。"] if with_snapshot else [])
    record(label + " 跨进程压缩ID幂等且原件不可被同ID覆盖",
           out["前"] == before and out["后"] == before and len(log_rows(data)) == before and
           all(x.get("调用") is True and x.get("压缩幂等") is True for x in out["回"]) and
           [x.get("文") for x in out["回"]] == expected_texts,
           {"前": out["前"], "后": out["后"], "实际日志行": len(log_rows(data)),
            "重放行": out["重放行"], "返回原文": [x.get("文") for x in out["回"]],
            "幂等": [x.get("压缩幂等") for x in out["回"]]})


def main():
    errors = []
    groups = [("工作区队列", run_queue_group), ("HTTP快慢通道", run_http_group),
              ("快照尾段幂等", lambda: run_replay_case(True)),
              ("无快照幂等", lambda: run_replay_case(False))]
    for name, fn in groups:
        try:
            fn()
        except Exception as exc:
            error = "%s：%s: %s" % (name, type(exc).__name__, exc)
            errors.append(error)
            print("[分组停止] " + error, flush=True)
    report = {"过": sum(1 for x in RESULTS if x["过"]), "总": len(RESULTS),
              "状态": "PASS" if not errors and all(x["过"] for x in RESULTS) else "FAIL",
              "错误": errors, "项": RESULTS, "生产记忆写入": False,
              "边界": "只验收工作区调度、后台慢压入、唯一账幂等与重放；不冒称完整无意识公式系统已完成"}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("状态", "过", "总", "错误")}, ensure_ascii=False), flush=True)
    return 0 if report["状态"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
