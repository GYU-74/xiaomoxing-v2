#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""口岸白名单查对·器 V1.1（PY 物种）：V1.0 升照签一轨。
模式：
  直跑        —— 环境自检测：器探明宿主（py／pip／g++），喂真实清单，照实回
  --自检      —— 固定进料，逐条比对
  --对拍 径   —— 固定进料，出数落盘，与 C++ 外场字节对拍
"""
import os, sys, shutil, platform, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))

def 载解释器():
    p = os.path.join(HERE, "分子链编程语言_V2_0.py")
    spec = importlib.util.spec_from_file_location("分子链V2", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def 载主件():
    with open(os.path.join(HERE, "口岸白名单_主件_汉语_V1_1.txt"), encoding="utf-8") as f:
        return f.read()

# 器建账（挂会清账，故账由器立）：卡=白名单（能力→可碰径）／察=考察期／照=临时签照（一事一签，跑毕即销）
卡 = {"读": "库", "写": "库", "说": "台", "问": "台"}
察 = {"时钟": "试运行"}
照 = {"起子": "照一号"}
定料 = ["问", "读，写，网，时钟，起子，pip"]   # 对拍固定进料（两物种同料）

应出 = [
    "口岸白名单·合并制 V1.1",
    "一卡三态：白名单／考察期／拒入；态归总司令综审签发，器不自动签发",
    "临时签照：一事一签，跑毕即销，照不转正；器可代请，总司令批",
    "卡载三栏：能力｜可碰径｜限额；键禁逗号等号引号，逗号为轨",
    "器多物种：同卡多器，PY／C++／JS 皆可为器；换器不换卡，卡不记物种",
    "起机规程：器看环境出能力清单，对照本卡，放行／考察／照签／缺口照实报",
    "解释器定位：辅助教学与对拍，不代签发",
    "放行‖读，写，",
    "‖考察‖时钟，",
    "‖照签‖起子，",
    "‖缺口‖网，pip，",
    "‖问",
]

def 探环境():
    """器看环境：只报探得到的，探不到不吹。"""
    能 = ["读", "写", "问", "说", "时钟"]
    if importlib.util.find_spec("pip") is not None:
        能.append("pip")
    if shutil.which("g++") is not None:
        能.append("g++")
    return 能, {
        "台": platform.platform(),
        "py": platform.python_version(),
        "pip": "有" if importlib.util.find_spec("pip") is not None else "无",
        "g++": shutil.which("g++") or "无",
    }

def 跑(进料):
    分子链 = 载解释器()
    it = 分子链.解释器(载主件(), 进料=list(进料))
    it.账 = {"卡": dict(卡), "察": dict(察), "照": dict(照)}   # 器建账
    it.跑()
    return it

def main():
    if "--自检" in sys.argv:
        it = 跑(定料)
        实出 = it.出
        if 实出 == 应出:
            print("自检未过 0‖口岸白名单器V1.1‖步=%d" % it.步数)
            return 0
        print("自检未过 1‖逐条对比如下")
        for n in range(max(len(应出), len(实出))):
            a = 应出[n] if n < len(应出) else "<无>"
            b = 实出[n] if n < len(实出) else "<无>"
            print("  [%d]%s 应=%r" % (n, "同" if a == b else "异", a))
            if a != b:
                print("      实=%r" % b)
        return 1
    i = sys.argv.index("--对拍") if "--对拍" in sys.argv else -1
    if i > 0:
        it = 跑(定料)
        with open(sys.argv[i + 1], "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(it.出) + "\n")
        print("对拍出数‖%s‖步=%d‖出=%d条" % (sys.argv[i + 1], it.步数, len(it.出)))
        return 0
    # 实战：环境自检测
    能, 骨 = 探环境()
    print("器报·环境骨相‖台=%s‖py=%s‖pip=%s‖g++=%s" % (骨["台"], 骨["py"], 骨["pip"], 骨["g++"]))
    it = 跑(["问", "，".join(能)])
    sys.stdout.write("\n".join(it.出) + "\n")
    return 0

if __name__ == "__main__":
    sys.exit(main())