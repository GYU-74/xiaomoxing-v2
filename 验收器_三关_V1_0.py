#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验收器 · 三关件 V1.0 —— 2026-11-30 总司令令立
==========================================================================
对来路交付件自动验收：静态扫 → 隔离试跑 → 钉对拍。三关全过判「可收」，
任一关拒判「打回」并给出带径理由。被验件只读，测试全在临时副本进行。

用法:
  python3 验收器_三关_件V1_0.py --件 <目录或文件> \
      --令 "python3 相对副本的令" \
      [--claim 相对产物路径=钉16 ...]   # 第三关对拍，可多次
      [--超时 300] [--内存MB 2048] [--CPU秒 120]
  python3 验收器_三关_件V1_0.py --自检

纪律（铁律，不因自动化松一寸）:
  1. 被验件原件只读：试跑前后原件 sha 全量复核，变了即整局拒。
  2. 每跑每签：--令 显式给，产物钉显式给，缺一项就少一关的效力。
  3. 隔离是纪律闸，不是安全沙箱：只限资源、不封网络；来路件仍不许
     直接碰家档、主件与 W。
判词口径：能运行 ≠ 已证明；三关全过也只到「可收」，签不签由审者落槌。
"""
import argparse
import ast
import hashlib
import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import time

STD = set(getattr(sys, "stdlib_module_names", ())) | {"sys", "os"}


def 钉16(b):
    return hashlib.sha256(b).hexdigest()[:16]


# ══════════ 关一 · 静态扫 ══════════
def 静态扫(根):
    """递归 .py，AST 取 import 根；非标准库即拒。返回 (过, [{件,行,模块,由}])。"""
    拒 = []
    n = 0
    for dp, _dn, fns in os.walk(根):
        for fn in fns:
            if not fn.endswith(".py"):
                continue
            p = os.path.join(dp, fn)
            n += 1
            try:
                tree = ast.parse(open(p, encoding="utf-8", errors="replace").read())
            except SyntaxError as e:
                拒.append({"件": os.path.relpath(p, 根), "行": e.lineno or 0,
                           "模块": "(语法错误)", "由": str(e)[:80]})
                continue
            for nd in ast.walk(tree):
                mod = None
                if isinstance(nd, ast.Import):
                    for a in nd.names:
                        根名 = a.name.split(".")[0]
                        if 根名 not in STD:
                            拒.append({"件": os.path.relpath(p, 根), "行": nd.lineno,
                                       "模块": a.name, "由": "import 非标准库"})
                elif isinstance(nd, ast.ImportFrom):
                    if nd.level:            # 相对导入：包内自带，放行
                        continue
                    根名 = (nd.module or "").split(".")[0]
                    if 根名 and 根名 not in STD:
                        拒.append({"件": os.path.relpath(p, 根), "行": nd.lineno,
                                   "模块": nd.module, "由": "from 非标准库"})
    return (len(拒) == 0, 拒, n)


# ══════════ 隔离子进程 ══════════
def _限资源(CPU秒, 内存MB):
    def f():
        resource.setrlimit(resource.RLIMIT_CPU, (CPU秒, CPU秒 + 5))
        resource.setrlimit(resource.RLIMIT_AS, (内存MB << 20, 内存MB << 20))
        if hasattr(resource, "RLIMIT_NPROC"):
            try:
                resource.setrlimit(resource.RLIMIT_NPROC, (256, 256))
            except (ValueError, OSError):
                pass
    return f


# ══════════ 主流程 ══════════
def 验收(件, 令, claims, 超时, 内存MB, CPU秒):
    t0 = time.time()
    件 = os.path.abspath(件)
    if not os.path.exists(件):
        raise SystemExit("被验件不存在: " + 件)

    # 铁律1：原件指纹（试跑后复核）
    原纹 = {}
    if os.path.isdir(件):
        for dp, _dn, fns in os.walk(件):
            for fn in fns:
                p = os.path.join(dp, fn)
                原纹[os.path.relpath(p, 件)] = 钉16(open(p, "rb").read())
    else:
        原纹[os.path.basename(件)] = 钉16(open(件, "rb").read())

    # 临时副本：被验件只读，全在副本里跑
    副 = tempfile.mkdtemp(prefix="验_")
    副件 = os.path.join(副, os.path.basename(件.rstrip(os.sep)))
    if os.path.isdir(件):
        shutil.copytree(件, 副件)
    else:
        shutil.copy2(件, 副件)

    回 = {"件": 件, "时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
          "令": 令, "钉": {}, "关": {}, "原件只读": None}

    # 关一
    过, 拒, n_py = 静态扫(副件)
    回["关"]["一_静态扫"] = {"过": 过, "扫py数": n_py, "拒": 拒}

    # 关二（关一挂也照跑，多攒证据；但判只看三关全过）
    try:
        p = subprocess.run(令, shell=True, cwd=副件, timeout=超时,
                           capture_output=True, text=True,
                           preexec_fn=_限资源(CPU秒, 内存MB))
        回["关"]["二_隔离试跑"] = {"过": p.returncode == 0, "rc": p.returncode,
                                "耗时s": round(time.time() - t0, 2),
                                "stdout尾": p.stdout[-600:], "stderr尾": p.stderr[-300:]}
    except subprocess.TimeoutExpired:
        回["关"]["二_隔离试跑"] = {"过": False, "rc": None, "耗时s": 超时,
                                "由": "超时被杀", "stdout尾": "", "stderr尾": ""}

    # 关三：钉对拍（claim 的径相对副本根）；无 claim 不作判、不挡判，只降效力
    对拍 = []
    for c in claims:
        径, _, 期钉 = c.partition("=")
        实径 = os.path.join(副件, 径)
        if not os.path.isfile(实径):
            对拍.append({"径": 径, "过": False, "由": "产物不存在"})
            continue
        实钉 = 钉16(open(实径, "rb").read())
        对拍.append({"径": 径, "过": 实钉 == 期钉, "期钉": 期钉, "实钉": 实钉})
    关三过 = all(x["过"] for x in 对拍) if 对拍 else True
    回["关"]["三_钉对拍"] = {"过": 关三过, "对拍": 对拍,
                            "效力": ("对拍 %d 条" % len(对拍)) if 对拍 else "未对拍（效力降一档）"}

    # 铁律1复核
    变 = []
    if os.path.isdir(件):
        for dp, _dn, fns in os.walk(件):
            for fn in fns:
                p = os.path.join(dp, fn)
                r = os.path.relpath(p, 件)
                if 原纹.get(r) != 钉16(open(p, "rb").read()):
                    变.append(r)
    else:
        if 原纹[os.path.basename(件)] != 钉16(open(件, "rb").read()):
            变.append(os.path.basename(件))
    回["原件只读"] = (len(变) == 0)
    if 变:
        回["原件被改"] = 变

    全过 = (回["关"]["一_静态扫"]["过"] and 回["关"]["二_隔离试跑"]["过"]
            and 回["关"]["三_钉对拍"]["过"] and 回["原件只读"])
    回["判"] = "可收" if 全过 else "打回"
    回["自检未过"] = 0 if 全过 else 1
    回["钉"] = 钉16(json.dumps(回, ensure_ascii=False, sort_keys=True).encode())
    shutil.rmtree(副, ignore_errors=True)
    return 回


# ══════════ 自检 ══════════
def 自检():
    未过 = []
    案 = tempfile.mkdtemp(prefix="验自检_")

    def 立件(name, files, 令, claims=(), 超时=60):
        d = os.path.join(案, name)
        os.makedirs(d)
        for fn, body in files.items():
            p = os.path.join(d, fn)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w", encoding="utf-8").write(body)
        回 = 验收(d, 令 % {"d": d}, list(claims), 超时=超时, 内存MB=512, CPU秒=30)
        return 回

    # 1 干净件 → 可收（产物钉先算好）
    净 = os.path.join(案, "净")
    os.makedirs(净)
    open(os.path.join(净, "a.py"), "w").write(
        "import json\nopen('out.json','w').write(json.dumps({'ok':1}))\n")
    import hashlib as _h
    期 = _h.sha256(open(os.path.join(净, "a.py"), "rb").read()).hexdigest()[:16]
    r1 = 验收(净, "python3 a.py", [], 超时=60, 内存MB=512, CPU秒=30)
    # 产物钉：先跑一遍算出 out.json 的钉，再带着 claim 重验
    d2 = os.path.join(案, "净2"); shutil.copytree(净, d2)
    subprocess.run("python3 a.py", shell=True, cwd=d2, capture_output=True)
    产钉 = _h.sha256(open(os.path.join(d2, "out.json"), "rb").read()).hexdigest()[:16]
    r1b = 验收(净, "python3 a.py", ["out.json=" + 产钉], 超时=60, 内存MB=512, CPU秒=30)
    if not (r1["判"] == "可收" and r1["原件只读"] and r1b["关"]["三_钉对拍"]["过"]):
        未过.append("干净件应收而拒")

    # 2 非标准库 → 关一拒
    r2 = 立件("脏", {"b.py": "import numpy\nprint(1)\n"}, "python3 b.py")
    if r2["判"] != "打回" or r2["关"]["一_静态扫"]["过"]:
        未过.append("非stdlib件应被关一拒")

    # 3 跑挂 → 关二拒
    r3 = 立件("挂", {"c.py": "import sys; sys.exit(3)\n"}, "python3 c.py")
    if r3["关"]["二_隔离试跑"]["过"]:
        未过.append("rc!=0 应被关二拒")

    # 4 钉不符 → 关三拒
    r4 = 立件("错钉", {"d.py": "open('o.txt','w').write('x')\n"}, "python3 d.py",
              claims=["o.txt=0000000000000000"])
    if r4["关"]["三_钉对拍"]["过"]:
        未过.append("错钉应被关三拒")

    # 5 原件只读：验收「进行中」手改原件 → 整局拒（后台线程 0.5s 后落笔）
    open(os.path.join(净, "a.py"), "w").write(
        "import json, time\nopen('out.json','w').write(json.dumps({'ok':1}))\ntime.sleep(4)\n")
    import threading
    def 捣蛋():
        time.sleep(0.5)
        open(os.path.join(净, "a.py"), "a").write("# 改\n")
    th = threading.Thread(target=捣蛋); th.start()
    r5 = 验收(净, "python3 a.py", [], 超时=60, 内存MB=512, CPU秒=30)
    th.join()
    if r5["判"] != "打回" or r5["原件只读"]:
        未过.append("原件被改应整局拒")
    open(os.path.join(净, "a.py"), "w").write(
        "import json\nopen('out.json','w').write(json.dumps({'ok':1}))\n")

    # 6 超时 → 关二拒
    r6 = 立件("慢", {"e.py": "import time; time.sleep(30)\n"}, "python3 e.py", 超时=3)
    if r6["关"]["二_隔离试跑"]["过"]:
        未过.append("超时件应被关二拒")

    shutil.rmtree(案, ignore_errors=True)
    回 = {"自检未过": len(未过), "条": 未过, "时刻": time.strftime("%Y-%m-%d %H:%M:%S")}
    回["运行钉"] = 钉16(json.dumps(回, ensure_ascii=False, sort_keys=True).encode())
    print(json.dumps(回, ensure_ascii=False, indent=1))
    return 回


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--件")
    ap.add_argument("--令", default="")
    ap.add_argument("--claim", action="append", default=[])
    ap.add_argument("--超时", type=int, default=300)
    ap.add_argument("--内存MB", type=int, default=2048)
    ap.add_argument("--CPU秒", type=int, default=120)
    ap.add_argument("--自检", action="store_true")
    a = ap.parse_args()
    if a.自检:
        自检(); return
    if not a.件 or not a.令:
        raise SystemExit("缺 --件 或 --令（或加 --自检）")
    回 = 验收(a.件, a.令, a.claim, a.超时, a.内存MB, a.CPU秒)
    print(json.dumps(回, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
