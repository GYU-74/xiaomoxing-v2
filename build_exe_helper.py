# -*- coding: utf-8 -*-
"""小模型客户端 · PyInstaller 打包脚本（供 build_exe.bat 调用）
纯 Python，不走 cmd 续行/引号/CRLF，稳。失败时写 build.log 里有完整命令。"""
import os, sys, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(HERE, "dist")
BLD  = os.path.join(HERE, "build")
LOG  = os.path.join(HERE, "build.log")
EXE  = os.path.join(DIST, "小模型客户端.exe")

os.makedirs(DIST, exist_ok=True)
os.makedirs(BLD, exist_ok=True)

with open(LOG, "w", encoding="utf-8") as log:
    log.write("CWD=" + HERE + "\n\n")

args = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm", "--clean",
    "--onefile", "--windowed",
    "--distpath", DIST,
    "--workpath", BLD,
    "--specpath", HERE,
    "--name", "小模型客户端",
]

hidden = ["http.server","http","http.client","html","html.parser",
          "socketserver","email","email.message","email.parser","email.utils",
          "urllib.request","urllib.error","urllib.parse",
          "statistics","gzip","glob","random","hashlib","lzma",
          "记忆账","DNA核心","引擎门面","token计量","场域编程","expbook","慢压缩"]
for m in hidden:
    args += ["--hidden-import", m]

add_data = [
    ("04_榜样输入清单.json", "."),
    ("05_宿主解释器.py",    "."),
    ("yinfu.py",           "."),
    ("转档双份.py",         "."),
    ("分子账.py",           "."),
    ("权限.md",             "."),
    ("接口总线服务.py",     "."),
    ("记忆账.py",           "."),
    ("DNA核心.py",          "."),
    ("引擎门面.py",         "."),
    ("token计量.py",        "."),
    ("场域编程.py",         "."),
    ("expbook.py",          "."),
    ("慢压缩.py",           "."),
    ("一式引擎/05_宿主解释器_v5.2.py", "一式引擎"),
    ("一式引擎/01_一式源式主件_v5.txt", "一式引擎"),
    ("一式引擎/03a_DNA核心执行源式_v1.txt", "一式引擎"),
    ("榜样原件",            "榜样原件"),
]
for src, dst in add_data:
    src_path = os.path.join(HERE, src)
    if not os.path.exists(src_path):
        print("缺失 add-data：%s" % src, file=sys.stderr)
    args += ["--add-data", src + os.pathsep + dst]

args.append("app.py")

with open(LOG, "a", encoding="utf-8") as log:
    log.write("CMD=" + " ".join(args) + "\n\n")
    log.flush()

print("正在打包，完整输出见 build.log ...")
rc = subprocess.call(args, cwd=HERE)
with open(LOG, "a", encoding="utf-8") as log:
    log.write("\n\nRET=%d\n" % rc)

sys.exit(rc)
