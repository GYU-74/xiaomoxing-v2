#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分子链浏览器 · PY 器（V0.1）
==========================================================================
法（咱们的）：`.分子链` 剧本里的动词，宿主无关。
器（分物种）：本件是 PY 器，CDP 驾驶员；C++ 外场 exe 另件，同卡同剧本。
内核（别人的）：机器上现成 Chromium/Edge，起 --remote-debugging-port。

动词（V0.1 四件）：
  开 "网址"            开页并等到可交互
  等 "选择子" 超时=5000  轮询等元素出现（≤100ms 一圈，超时判败落账）
  行 "js"              执行 JS，结果入栈
  取 "选择子"           取文本入栈
  照 "名"              截图存证，落产物记钉
  终                   停机

口岸纪律：
  - 外发域名对照白名单卡（总线配置.json 的 抓取域，缺省 127.0.0.1/localhost），卡外拒入并登审计
  - 截图/取文/审计/计时全落产物目录，各记 sha256 前 16
  - 探不到内核 = 缺口，照实报，不 mock

用法：
  python3 分子链浏览器_器_PY.py --自检 [--端口 9222]
  python3 分子链浏览器_器_PY.py --剧本 浏览器剧本_首页.分子链 [--端口 9222]
==========================================================================
"""
import argparse, base64, hashlib, json, os, re, socket, ssl, struct, sys, time
import urllib.request
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = HERE
CFG = os.path.join(DATA, "总线配置.json")
OUT = os.path.join(DATA, "输出")
AUDIT = os.path.join(OUT, "_浏览器审计.jsonl")
ALIAS = {"chrome": "内核", "chromium": "内核", "chromium-browser": "内核",
         "google-chrome": "内核", "google-chrome-stable": "内核",
         "msedge": "内核", "microsoft-edge": "内核"}
PROBE = ["chrome", "chromium", "chromium-browser", "google-chrome",
         "google-chrome-stable", "msedge", "microsoft-edge"]


def 钉(b):
    return hashlib.sha256(b).hexdigest()[:16]


def 载白名单():
    try:
        cfg = json.load(open(CFG, encoding="utf-8"))
        return cfg.get("抓取域") or ["127.0.0.1", "localhost"]
    except Exception:
        return ["127.0.0.1", "localhost"]


def 审计(动, 域, 果, 由=""):
    try:
        os.makedirs(OUT, exist_ok=True)
        row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "动作": 动,
               "域名": 域, "结果": 果, "由": 由}
        with open(AUDIT, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass


def 域放行(url):
    host = (urlparse(url).hostname or "").lower()
    白 = [x.lower() for x in 载白名单()]
    return host in 白 or any(host == x.lstrip("*.") or host.endswith("." + x.lstrip("*."))
                             for x in 白)


# ======================= WebSocket（stdlib 手搓） =======================
class WS:
    def __init__(self, url, timeout=10):
        u = urlparse(url)
        host, port = u.hostname, u.port or (443 if u.scheme == "wss" else 80)
        path = (u.path or "/") + (("?" + u.query) if u.query else "")
        raw = socket.create_connection((host, port), timeout=timeout)
        if u.scheme == "wss":
            raw = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
        key = base64.b64encode(os.urandom(16)).decode()
        req = ("GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\n"
               "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
               "Sec-WebSocket-Version: 13\r\n\r\n" % (path, host, port, key))
        raw.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = raw.recv(4096)
            if not chunk:
                raise ConnectionError("握手断流")
            buf += chunk
        head, _, rest = buf.partition(b"\r\n\r\n")
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise ConnectionError("握手失败：" + head.split(b"\r\n")[0].decode("latin1"))
        self.sock = raw
        self.buf = rest

    def send(self, text):
        data = text.encode("utf-8")
        n = len(data)
        hdr = bytearray([0x81])
        if n < 126:
            hdr.append(0x80 | n)
        elif n < (1 << 16):
            hdr.append(0x80 | 126); hdr += struct.pack(">H", n)
        else:
            hdr.append(0x80 | 127); hdr += struct.pack(">Q", n)
        mask = os.urandom(4)
        hdr += mask
        self.sock.sendall(bytes(hdr) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("连接关闭")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def recv(self):
        """读一条消息；处理 ping/pong/close 与分片。"""
        parts = []
        while True:
            b1, b2 = self._read(2)
            fin, op = b1 & 0x80, b1 & 0x0F
            ln = b2 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", self._read(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", self._read(8))[0]
            payload = self._read(ln)
            if op == 0x9:      # ping → pong
                mask = os.urandom(4)
                self.sock.sendall(bytes([0x8A, 0x80 | len(payload)]) + mask +
                                  bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))
                continue
            if op == 0x8:      # close
                raise ConnectionError("对端关闭")
            parts.append(payload)
            if fin:
                return b"".join(parts).decode("utf-8", "replace")

    def call(self, mid, method, params=None, timeout=30):
        self.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        end = time.time() + timeout
        while time.time() < end:
            msg = json.loads(self.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError("%s: %s" % (method, msg["error"].get("message")))
                return msg.get("result", {})
        raise TimeoutError(method)

    def close(self):
        try: self.sock.close()
        except Exception: pass


# ======================= CDP 驾驶员 =======================
class 驾驶员:
    def __init__(self, port=9222):
        self.port = port
        self.mid = 0
        ver = json.load(urllib.request.urlopen(
            "http://127.0.0.1:%d/json/version" % port, timeout=3))
        self.browser_ws = ver["webSocketDebuggerUrl"]
        self.b = WS(self.browser_ws)
        self.p = None

    def _id(self):
        self.mid += 1
        return self.mid

    def 开(self, url, 超时=5000):
        res = self.b.call(self._id(), "Target.createTarget", {"url": "about:blank"})
        tid = res["targetId"]
        lst = json.load(urllib.request.urlopen(
            "http://127.0.0.1:%d/json/list" % self.port, timeout=3))
        page = next((x for x in lst if x.get("id") == tid), None)
        if not page:
            raise RuntimeError("新标签没露面")
        self.p = WS(page["webSocketDebuggerUrl"])
        self.p.call(self._id(), "Page.enable")
        self.p.call(self._id(), "Runtime.enable")
        # 预热：先把 Runtime 编译/上下文烧热，免得首圈冷启顶着 100ms 线
        t_w = time.time()
        self.p.call(self._id(), "Runtime.evaluate",
                    {"expression": "1", "returnByValue": True})
        预热ms = round((time.time() - t_w) * 1000, 1)
        t0 = time.time()
        self.p.call(self._id(), "Page.navigate", {"url": url})
        # 等到可交互：readyState complete + 轮询中位可测
        gaps = []
        while (time.time() - t0) * 1000 < 超时:
            s = time.time()
            r = self.p.call(self._id(), "Runtime.evaluate",
                            {"expression": "document.readyState", "returnByValue": True})
            gaps.append((time.time() - s) * 1000)
            if r.get("result", {}).get("value") == "complete":
                break
            time.sleep(0.05)
        else:
            审计("开", urlparse(url).hostname or "?", "败", "readyState 超时")
            raise TimeoutError("开页超时：" + url)
        审计("开", urlparse(url).hostname or "?", "过", "")
        return {"targetId": tid, "开页ms": round((time.time() - t0) * 1000, 1),
                "预热ms": 预热ms,
                "轮询中位ms": round(sorted(gaps)[len(gaps) // 2], 1) if gaps else None}

    def 行(self, js):
        r = self.p.call(self._id(), "Runtime.evaluate",
                        {"expression": js, "returnByValue": True, "awaitPromise": True})
        return r.get("result", {}).get("value")

    def 等(self, 选择子, 超时=5000):
        t0 = time.time(); gaps = []
        expr = "!!document.querySelector(%s)" % json.dumps(选择子, ensure_ascii=False)
        while (time.time() - t0) * 1000 < 超时:
            s = time.time()
            if self.行(expr):
                审计("等", 选择子, "过", "")
                return {"等了ms": round((time.time() - t0) * 1000, 1),
                        "轮询中位ms": round(sorted(gaps)[len(gaps) // 2], 1) if gaps else None}
            gaps.append((time.time() - s) * 1000)
            time.sleep(0.05)
        审计("等", 选择子, "败", "超时")
        raise TimeoutError("等元素超时：" + 选择子)

    def 取(self, 选择子):
        expr = ("(function(){var e=document.querySelector(%s);"
                "return e? (e.innerText||e.textContent||\"\") : null})()"
                % json.dumps(选择子, ensure_ascii=False))
        return self.行(expr)

    def 照(self, 名):
        r = self.p.call(self._id(), "Page.captureScreenshot", {"format": "png"})
        return base64.b64decode(r["data"])

    def close(self):
        # 只断本器连接，不 Browser.close——内核是别人的，关窗不断内核
        try:
            if self.p: self.p.close()
        except Exception: pass
        try: self.b.close()
        except Exception: pass


# ======================= 剧本执行 =======================
_行式 = re.compile(r'^\s*(\S+)(?:\s+"([^"]*)")?(.*)$')


def 解析剧本(text):
    步 = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        m = _行式.match(s)
        if not m:
            raise ValueError("认不得的行：" + s)
        动, 参, 余 = m.group(1), m.group(2) or "", m.group(3) or ""
        超时 = 5000
        mm = re.search(r"超时=(\d+)", 余)
        if mm: 超时 = int(mm.group(1))
        步.append((动, 参, 超时, s))
    return 步


def _开重试(d, url, 超时):
    """CDP 瞬断重试一次：teardown/连接拒绝时重连再开。"""
    for i in range(2):
        try:
            return d.开(url, 超时)
        except (ConnectionError, OSError, TimeoutError) as e:
            if i == 1:
                raise
            审计("重连", urlparse(url).hostname or "?", "重试", str(e)[:80])
            try: d.close()
            except Exception: pass
            time.sleep(0.3)
            d.__init__(d.port)


def 跑剧本(path, port):
    步 = 解析剧本(open(path, encoding="utf-8").read())
    run_dir = os.path.join(OUT, "浏览器_" + time.strftime("%Y%m%d_%H%M%S"))
    os.makedirs(run_dir, exist_ok=True)
    d = 驾驶员(port)
    数, 文, 计 = [], "", {}
    try:
        for 动, 参, 超时, 原 in 步:
            if 动 == "开":
                if not 域放行(参):
                    审计("开", urlparse(参).hostname or "?", "拒", "卡外域名")
                    raise PermissionError("卡外域名拒入：" + 参)
                计["开"] = _开重试(d, 参, 超时)
            elif 动 == "等":
                计.setdefault("等", []).append(d.等(参, 超时))
            elif 动 == "行":
                数.append({"动": 动, "值": d.行(参)})
            elif 动 == "取":
                v = d.取(参)
                数.append({"动": 动, "选择子": 参, "值": v})
                if v: 文 += v + "\n"
            elif 动 == "照":
                t0 = time.time()
                png = d.照(参)
                fp = os.path.join(run_dir, "图_%s.png" % (参 or "照"))
                open(fp, "wb").write(png)
                计.setdefault("照", []).append(
                    {"名": 参, "字节": len(png), "钉": 钉(png),
                     "ms": round((time.time() - t0) * 1000, 1)})
            elif 动 == "终":
                break
            else:
                raise ValueError("未知动词：" + 动)
    finally:
        d.close()

    产 = []
    for 名, 体 in (("数.json", json.dumps(数, ensure_ascii=False, indent=1).encode()),
                   ("文.txt", 文.encode("utf-8")),
                   ("计时.json", json.dumps(计, ensure_ascii=False, indent=1).encode())):
        fp = os.path.join(run_dir, 名)
        open(fp, "wb").write(体)
        产.append({"件": 名, "字节": len(体), "钉": 钉(体)})
    for x in 计.get("照", []):
        产.append({"件": "图_%s.png" % x["名"], "字节": x["字节"], "钉": x["钉"]})
    print(json.dumps({"目录": os.path.basename(run_dir), "产物": 产,
                      "计时": 计}, ensure_ascii=False, indent=1))
    return run_dir


# ======================= 自检 =======================
def 自检(port):
    import shutil
    hit = next((n for n in PROBE if shutil.which(n)), None)
    版本 = None
    try:
        ver = json.load(urllib.request.urlopen(
            "http://127.0.0.1:%d/json/version" % port, timeout=2))
        版本 = ver.get("Browser")
    except Exception:
        pass
    内核 = {"探到": bool(hit or 版本), "路径": shutil.which(hit) if hit else None,
            "版本": 版本, "归化名": "内核"}
    端口 = {"端口": port, "可连": bool(版本)}
    if not 版本:
        端口["由"] = "调试图口不可连"
    # 器自测：WS 帧编解码（不碰内核）
    帧测 = "未测"
    try:
        raw = socket.socketpair()
        class _S:
            def __init__(self, s): self.sock = s; self.buf = b""
        a, b = _S(raw[0]), raw[1]
        a.sock = raw[0]
        ws = WS.__new__(WS); ws.sock = raw[0]; ws.buf = b""
        ws.send("ping-帧")
        # 手工读一帧
        h = raw[1].recv(2); n = h[1] & 0x7F
        mask = raw[1].recv(4); body = raw[1].recv(n)
        ok = bytes(c ^ mask[i % 4] for i, c in enumerate(body)).decode() == "ping-帧" and h[0] == 0x81
        帧测 = "过" if ok else "挂"
        raw[0].close(); raw[1].close()
    except Exception as e:
        帧测 = "挂：" + str(e)[:60]
    回 = {"内核": 内核, "调试口": 端口, "WS帧自测": 帧测,
          "缺口": not 版本,
          "说明": "内核是别人的——探不到就报缺口，不 mock"}
    print(json.dumps(回, ensure_ascii=False, indent=1))
    return 回


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--自检", action="store_true")
    ap.add_argument("--剧本")
    ap.add_argument("--端口", type=int, default=9222)
    a = ap.parse_args()
    if a.自检:
        自检(a.端口); return
    if not a.剧本:
        raise SystemExit("缺 --剧本 或 --自检")
    # 拒入报法：统一 JSON 报错，不抛裸 traceback
    try:
        跑剧本(a.剧本, a.端口)
    except PermissionError as e:
        审计("剧本", a.剧本, "拒", str(e)[:120])
        print(json.dumps({"错": str(e), "类": "卡外拒入", "剧本": a.剧本},
                         ensure_ascii=False), file=sys.stderr)
        sys.exit(3)
    except Exception as e:
        审计("剧本", a.剧本, "败", str(e)[:120])
        print(json.dumps({"错": str(e), "类": type(e).__name__, "剧本": a.剧本},
                         ensure_ascii=False), file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
