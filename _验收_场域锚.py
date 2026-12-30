# -*- coding: utf-8 -*-
"""判据 AL：证据锚的格式与复算。

运行：python3 _验收_场域锚.py
只做解析与复算，不碰场域编程.py / expbook.py。
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zlib

BASE = os.path.dirname(os.path.abspath(__file__))
样例 = os.path.join(BASE, "样例_锚", "MZP2")
源名 = "MZP2双层样例.家语"
工具名 = "编码器_b2135.elf"
中名 = "产物.elf"
产物名 = "双层样例.mzp2"
预期行为 = "1dee05fb+1dee03fd"
预期中 = "cfca2c8d0b51"      # 产物.elf 的 sha256 前 12 位（与哈希总账一致）
预期产物 = "266d37223c0d"    # 双层样例.mzp2 的 sha256 前 12 位

PASS, FAIL = [], []


def check(tid, name, cond, detail=""):
    (PASS if cond else FAIL).append((tid, name, bool(cond), detail))
    print("[%s] %s %s  %s" % ("通过" if cond else "未过", tid, name, detail))


def sha12(路径):
    with open(路径, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:12]


def 锚_解析(串):
    """v1|源=名字:sha12|工具=名字:sha12|中=名字:sha12|产物=名字:sha12|行为=类:值"""
    if not str(串).startswith("v1|"):
        return {}
    出 = {}
    for 段 in str(串).split("|")[1:]:
        键, _, 值 = 段.partition("=")
        名, _, 码 = 值.partition(":")
        出[键.strip()] = (名.strip(), 码.strip())
    return 出


def 行为_复算(mzp2路径):
    """解两层像素，算每层 Adler-32，按层序拼成行为值。"""
    b = open(mzp2路径, "rb").read()
    if b[:4] != b"MZP2":
        raise ValueError("MAGIC 不符")
    i, adler, 像素 = 4, [], []
    while i < len(b) and b[i] in (0, 1):     # 层号只可能是 0/1，尾账以 '{' 开头
        zl = int.from_bytes(b[i + 25:i + 29], "little")
        raw = zlib.decompress(b[i + 29:i + 29 + zl])
        像素.append(list(raw))
        adler.append("%08x" % zlib.adler32(raw))
        i += 29 + zl
    return "+".join(adler), 像素


def 锚_复算(锚, 目录):
    """只拿 源+工具 两件重跑全链，返回 (证据态, 明细)。"""
    明 = {}
    必需 = ("源", "工具", "产物", "行为")
    if not all(k in 锚 and 锚[k][0] for k in 必需):
        return "REPORTED", {"原因": "缺必填段", "有": sorted(锚)}
    for 键 in ("源", "工具"):
        路径 = os.path.join(目录, 锚[键][0])
        if not os.path.isfile(路径):
            return "UNRESOLVED", {"原因": "%s 不存在" % 键, "名": 锚[键][0]}
        if sha12(路径) != 锚[键][1]:
            return "UNRESOLVED", {"原因": "%s sha 不符" % 键, "实算": sha12(路径)}
    中 = 锚.get("中", ("", ""))
    with tempfile.TemporaryDirectory() as td:
        for 键 in ("源", "工具"):
            shutil.copy2(os.path.join(目录, 锚[键][0]), os.path.join(td, 锚[键][0]))
        工具路径 = os.path.join(td, 锚["工具"][0])
        os.chmod(工具路径, 0o755)
        r = subprocess.run([工具路径, 锚["源"][0]], cwd=td, capture_output=True, timeout=120)
        if r.returncode != 0:
            return "UNRESOLVED", {"原因": "编码器退出码", "码": r.returncode}
        中路径 = os.path.join(td, 中[0] or 中名)
        if not os.path.isfile(中路径):
            return "UNRESOLVED", {"原因": "中间产物未生成", "找": 中[0] or 中名}
        if 中[1] and sha12(中路径) != 中[1]:
            return "UNRESOLVED", {"原因": "中间产物 sha 不符", "实算": sha12(中路径)}
        明["中"] = sha12(中路径)
        os.chmod(中路径, 0o755)
        r2 = subprocess.run([中路径], cwd=td, capture_output=True, timeout=120)
        产物路径 = os.path.join(td, 锚["产物"][0])
        with open(产物路径, "wb") as f:
            f.write(r2.stdout)
        if sha12(产物路径) != 锚["产物"][1]:
            return "UNRESOLVED", {"原因": "产物 sha 不符", "实算": sha12(产物路径),
                                 "字节": len(r2.stdout)}
        明["产物"] = sha12(产物路径)
        行为值, 像素 = 行为_复算(产物路径)
        明["行为"] = 行为值
        明["像素"] = 像素
        if 锚["行为"][1] != 行为值:
            return "UNRESOLVED", {"原因": "行为值不符", "声明": 锚["行为"][1], "实算": 行为值}
    return "FILED", 明


def main():
    锚 = ("v1|源=%s:%s|工具=%s:%s|中=%s:%s|产物=%s:%s|行为=zlib像素/adler:%s"
          % (源名, sha12(os.path.join(样例, 源名)), 工具名,
             sha12(os.path.join(样例, 工具名)), 中名, 预期中, 产物名, 预期产物, 预期行为))
    解析 = 锚_解析(锚)
    check("AL1", "格式可解析：五键齐且非空",
          set(解析) == {"源", "工具", "中", "产物", "行为"} and
          all(解析[k][0] for k in 解析), {"键": sorted(解析)})
    check("AL6", "四个文件名段不含路径分隔符（不改名跨机不失锚）",
          all("/" not in 解析[k][0] and "\\" not in 解析[k][0]
              for k in ("源", "工具", "中", "产物")),
          {k: 解析[k][0] for k in ("源", "工具", "中", "产物")})

    态, 明 = 锚_复算(解析, 样例)
    check("AL4", "全链可复算：只拿源+工具重跑，中与产物逐字节一致",
          态 == "FILED",
          {"态": 态, "中": 明.get("中"), "产物": 明.get("产物"), "原因": 明.get("原因")})
    check("AL2", "sha 可对文件：源/工具/中/产物四段都由实算复现",
          态 == "FILED" and 明.get("中") == 预期中 and 明.get("产物") == 预期产物 and
          sha12(os.path.join(样例, 源名)) == 解析["源"][1] and
          sha12(os.path.join(样例, 工具名)) == 解析["工具"][1],
          {"中": 明.get("中"), "产物": 明.get("产物")})
    check("AL3", "行为段是校验值，不是形容词",
          bool(re.fullmatch(r"[0-9a-f]{8}\+[0-9a-f]{8}", 解析["行为"][1])) and
          not any(w in 锚 for w in ("通过", "已验证", "OK")),
          {"行为": 解析["行为"][1]})
    check("AL4b", "行为值可复算：两层 Adler 与对拍结果一致",
          明.get("行为") == 预期行为, {"行为": 明.get("行为")})
    期望 = json.load(open(os.path.join(样例, "对拍结果.json"), encoding="utf-8"))
    真像素 = [p for 层 in 期望["段"] for p in 层["像素RGB"]]
    复算像素 = [v for 层 in (明.get("像素") or []) for v in 层]
    check("AL4c", "像素可复算：解压结果与对拍结果逐字节一致",
          复算像素 == 真像素, {"复算": 复算像素[:6], "期望": 真像素[:6],
                             "字节": len(复算像素)})

    改名 = 锚.replace("工具=%s" % 工具名, "工具=编码器_b2136.elf")
    态5, 明5 = 锚_复算(锚_解析(改名), 样例)
    check("AL5", "换工具名即失效（工具未点名 → 不认）",
          态5 == "UNRESOLVED" and "不存在" in str(明5.get("原因")),
          {"态": 态5, "原因": 明5.get("原因")})

    篡改 = 锚.replace("产物=%s:%s" % (产物名, 预期产物),
                      "产物=%s:266d37223c0e" % 产物名)
    态篡, 明篡 = 锚_复算(锚_解析(篡改), 样例)
    缺行为 = "|".join(s for s in 锚.split("|") if not s.startswith("行为="))
    态缺, _ = 锚_复算(锚_解析(缺行为), 样例)
    check("AL7", "定档正确：全对→FILED；篡改一位→UNRESOLVED；删行为→REPORTED",
          态 == "FILED" and 态篡 == "UNRESOLVED" and 态缺 == "REPORTED",
          {"全对": 态, "篡改": 态篡, "缺行为": 态缺, "篡改原因": 明篡.get("原因")})

    print("\n合计 通过 %d / 未过 %d" % (len(PASS), len(FAIL)))
    for row in FAIL:
        print("未过：", row)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
