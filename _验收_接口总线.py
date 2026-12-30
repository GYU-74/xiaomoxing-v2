#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""关二令文件 · 接口总线服务.py 隔离验收
纪律：本文件在验收器的临时副本里跑，原件只读不动。
用法：python3 /tmp/验.py --件 <副本目录> --令 "python3 _验收_接口总线.py" --claim "接口总线服务.py=<钉>"
"""
import json, os, sys, time, subprocess, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
print("=== 关二令·接口总线验收 ===")
print("  cwd:", HERE)

# 步骤1：副本内写带令牌的总线配置（原件不动）
cfg_path = os.path.join(HERE, "总线配置.json")
try:
    cfg = json.load(open(cfg_path, encoding="utf-8"))
except Exception:
    cfg = {}
cfg["令牌"] = "yan-shou-tken-v1"
cfg["允许跨域"] = ["http://127.0.0.1", "http://localhost"]
json.dump(cfg, open(cfg_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("  步骤1: 总线配置已写（副本内）")

# 步骤2：起服务（独立端口 4567）
PORT = 4567
env = os.environ.copy()
env["PYTHONUNBUFFERED"] = "1"
proc = subprocess.Popen(
    [sys.executable, "接口总线服务.py", str(PORT)],
    cwd=HERE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    text=True, bufsize=1
)
time.sleep(2)
ok = False
for _ in range(30):
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/route-table", timeout=1).read()
        ok = True; break
    except Exception:
        time.sleep(0.3)
if not ok:
    print("  ❌ 服务起不来！")
    try:
        out, _ = proc.communicate(timeout=3)
        print("  启动日志:", out[-2000:])
    except Exception:
        proc.kill()
    sys.exit(1)
print(f"  步骤2: 服务已启 http://127.0.0.1:{PORT}")

results = []

def get(path, auth=None):
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}")
        if auth:
            req.add_header("Authorization", f"Bearer {auth}")
        r = urllib.request.urlopen(req, timeout=5)
        return r.status, r.read().decode("utf-8", errors="replace")[:3000]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")[:300]
    except Exception as e:
        return 0, str(e)

def post(path, body, auth=None):
    try:
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{PORT}{path}", data=data,
            headers={"Content-Type": "application/json"}, method="POST")
        if auth:
            req.add_header("Authorization", f"Bearer {auth}")
        r = urllib.request.urlopen(req, timeout=5)
        return r.status, r.read().decode("utf-8", errors="replace")[:3000]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")[:300]
    except Exception as e:
        return 0, str(e)

# 3a 读路由
s, b = get("/route-table")
results.append(("3a /route-table", s == 200 and "读路由" in b, s))

# 3b 口岸四栏
s, b = get("/port")
results.append(("3b /port", s == 200 and "放行" in b and "归化表" in b and "归化表钉" in b, s))

# 3c 审计
s, b = get("/audit")
results.append(("3c /audit", s == 200, s))

# 3d 总览
s, b = get("/overview")
results.append(("3d /overview", s == 200 and "rss_mb" in b, s))

# 3e 限额
s, b = get("/quota")
results.append(("3e /quota", s == 200 and "限额" in b, s))

# 3f 罪二：body 带 token 应拒
s, b = post("/feed", {"文件": "x.txt", "token": "hacker"})
results.append(("3f body带token拒", s == 401 and "body 带 token" in b, s))

# 3g 无 token 头应拒
s, b = post("/permission", {"域": "x.com"})
results.append(("3g 无token头拒", s == 401, s))

# 3h 正确 token 应放
s, b = post("/permission", {"域": "good.com"}, auth="yan-shou-tken-v1")
results.append(("3h 正确token放", s == 200, s))

# 3i 审计应已落盘 ≥3 条
s, b = get("/audit?limit=1")
import re as _re
m = _re.search(r'"总条数"\s*:\s*(\d+)', b)
n = int(m.group(1)) if m else 0
results.append(("3i 审计落盘", s == 200 and n >= 3, s))

# 3j /读档 无令牌 → 401
s, b = post("/load", {"档": "x"})
results.append(("3j 读档无令牌拒", s == 401, s))

# 3k /配置 无令牌 → 401
s, b = post("/config", {})
results.append(("3k 配置无令牌拒", s == 401, s))

# 3l /读档 路径穿越 → 403
s, b = post("/load", {"档": "../../etc/passwd"}, auth="yan-shou-tken-v1")
results.append(("3l 读档穿越拒", s == 403, s))

# 3m /日志 路径穿越 → 400
s, b = get("/log?run=../../etc")
results.append(("3m 日志穿越拒", s == 400, s))

# 3n URL 带令牌 → 401（不再留兼容通道）
s, b = post("/permission?token=yan-shou-tken-v1", {"域": "x.com"})
results.append(("3n URL令牌拒", s == 401, s))

# 3o 请求体超 1MB → 413
try:
    big = json.dumps({"x": "a" * 1200000}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/feed", data=big,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer yan-shou-tken-v1"},
                                 method="POST")
    try:
        r = urllib.request.urlopen(req, timeout=5); code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    results.append(("3o 1MB上限", code == 413, code))
except Exception as e:
    results.append(("3o 1MB上限", False, str(e)[:40]))

# 步骤4：关服务
try:
    proc.terminate(); proc.wait(timeout=5)
except Exception:
    proc.kill()

all_ok = all(r[1] for r in results)
print()
print("=== 关二令·结果 ===")
for name, ok, code in results:
    print(f"  {'✅' if ok else '❌'} {name} -> HTTP {code}")
print(f"  总判: {'全过' if all_ok else '有挂'}")
if not all_ok:
    sys.exit(1)
print("rc=0")
