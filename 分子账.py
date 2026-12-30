#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分子账 v1.2 · 小分子源式版——并列层通用存储（.mzk）

v1.2 相对 v1.1 三处增补（按客户端那边实测后的结论）：
  1. 新增「取片」：按面 + 分子区间只解需要的几块 → 首屏 0.3 ms，不必整面解压；
  2. 落账原子化：先写 .tmp 再 os.replace，中途崩不断账尾（家档不可变，必须）；
  3. 「列」加 --json 供总线调用；打不存在的账给友好提示，不再抛栈。

法：并列层（面）、谁变存谁、追加即账、账尾指最新。
器：载荷 lzma；分子级去重（64KB 定长分子 + sha256 摘码引用）——
    各面公共内容全账只存一份，适合多版本长史（家档/教材版本/快照列）。
输赢口径（诚实）：单版本压体积输 xz；赢的是「一份内容的多版本长史」。
    实测：3 份真产物 523 KB → 账体 84 KB（各自 lzma 77 KB，输 9%）；
         204 KB 逐拍账追加 10 版 → 账体 47 KB（各版 lzma 307 KB，省 85%）。
坑（实测）：定长切分无滚动哈希，中间插一句 → 后续分子全变、体积翻倍。
    故只适合「只追加、不回改」的账——正好是家档的规矩。

令式：
  python3 分子账.py 落 账.mzk 面名 文件
  python3 分子账.py 取 账.mzk 面名 输出文件
  python3 分子账.py 片 账.mzk 面名 起 数 [输出文件]     # 只取指定分子，缺省打印
  python3 分子账.py 列 账.mzk [--json]
格式：印鉴 "MZK1" ＋ 分子池 ＋ 段序列 ＋ 账尾(json) ＋ 账尾长＋"MZKEND"。"""
import argparse, hashlib, json, lzma, os, shutil, struct, sys

印鉴 = b"MZK1"; 封口 = b"MZKEND"
分子量 = 64 * 1024
摘码 = lambda 字节: hashlib.sha256(字节).hexdigest()[:24]


def 读账尾(档):
    """读账尾，回 (态, 账尾起点)。账尾起点=体部终点，落账掀账就掀到这。"""
    档.seek(-(4 + len(封口)), 2)
    尾长 = struct.unpack("<I", 档.read(4))[0]
    assert 档.read(len(封口)) == 封口, "账尾封口缺失"
    档.seek(-(4 + len(封口) + 尾长), 2)
    起点 = 档.tell()
    return json.loads(档.read(尾长)), 起点


def 写账尾(档, 态):
    尾 = json.dumps({键: 值 for 键, 值 in 态.items() if 键 != "_账尾位"},
                    separators=(",", ":")).encode()
    档.write(尾 + struct.pack("<I", len(尾)) + 封口)


def 开账(径):
    if not os.path.exists(径) or os.path.getsize(径) == 0:
        档 = open(径, "wb"); 档.write(印鉴)
        return 档, {"册": {}, "池": {}, "_账尾位": 4}
    档 = open(径, "r+b")
    assert 档.read(4) == 印鉴
    态, 账尾位 = 读账尾(档)
    态["_账尾位"] = 账尾位
    return 档, 态


def 取分子(档, 态, 码):
    偏, 压长 = 态["池"][码]
    档.seek(偏)
    return lzma.decompress(档.read(struct.unpack("<I", 档.read(4))[0]))


def 段解码(档, 态, 面):
    """回 [(码, 长), ...]，只解这一面的段索引（几十 KB，毫秒级）。"""
    偏, 压长, _总长, _数 = 态["册"][面]
    档.seek(偏)
    段 = lzma.decompress(档.read(压长))
    数 = struct.unpack("<I", 段[:4])[0]
    游, 目 = 4, []
    for _ in range(数):
        码 = 段[游:游 + 24].decode(); 长 = struct.unpack("<I", 段[游 + 24:游 + 28])[0]
        目.append((码, 长)); 游 += 28
    return 目


def _落(账径, 面名, 字节):
    档, 态 = 开账(账径)
    档.seek(态["_账尾位"]); 档.truncate()      # 掀旧账尾，体部截至此处
    目 = []
    for 起 in range(0, len(字节), 分子量):
        分 = 字节[起:起 + 分子量]; 码 = 摘码(分)
        目.append((码, len(分)))
        if 码 not in 态["池"]:
            偏 = 档.tell(); 压 = lzma.compress(分, preset=6)
            档.write(struct.pack("<I", len(压)) + 压)
            态["池"][码] = [偏, len(压)]
    段 = struct.pack("<I", len(目)) + b"".join(
        码.encode() + struct.pack("<I", 长) for 码, 长 in 目)
    段偏 = 档.tell(); 压段 = lzma.compress(段, preset=6)
    档.write(压段)
    态["册"][面名] = [段偏, len(压段), len(字节), len(目)]
    态["_账尾位"] = 档.tell()
    写账尾(档, 态)
    档.flush(); os.fsync(档.fileno()); 档.close()
    return len(目), len(态["池"])


def 落面(账径, 面名, 字节, 原子=True):
    """落一面。原子=True：复制到 .tmp 追加后 os.replace，中途崩不坏原账。"""
    if 原子 and os.path.exists(账径) and os.path.getsize(账径) > 0:
        临时 = 账径 + ".tmp"
        shutil.copy2(账径, 临时)
        try:
            分, 池 = _落(临时, 面名, 字节)
            os.replace(临时, 账径)
            return 分, 池
        finally:
            if os.path.exists(临时):
                os.remove(临时)
    return _落(账径, 面名, 字节)


def 取面(账径, 面名):
    档 = open(账径, "rb"); assert 档.read(4) == 印鉴
    态, _ = 读账尾(档)
    偏, 压长, 总长, _ = 态["册"][面名]
    档.seek(偏)
    段 = lzma.decompress(档.read(压长))
    数 = struct.unpack("<I", 段[:4])[0]
    游, 串 = 4, []
    for _ in range(数):
        码 = 段[游:游 + 24].decode(); 游 += 28
        串.append(取分子(档, 态, 码))
    字节 = b"".join(串)
    assert len(字节) == 总长, "取账长度不符"
    档.close()
    return 字节


def 取片(账径, 面名, 起=0, 数=1):
    """只解指定区间的分子——首屏用这个，不必整面解压。"""
    档 = open(账径, "rb"); assert 档.read(4) == 印鉴
    态, _ = 读账尾(档)
    目 = 段解码(档, 态, 面名)
    起 = max(0, int(起)); 数 = max(1, int(数))
    out = [取分子(档, 态, 码) for 码, _长 in 目[起:起 + 数]]
    档.close()
    return b"".join(out)


def 面表(账径):
    档 = open(账径, "rb"); assert 档.read(4) == 印鉴
    态, _ = 读账尾(档); 档.close()
    return [{"面": 名, "字节": 总长, "分子": 数, "偏": 偏}
            for 名, (偏, _压, 总长, 数) in sorted(态["册"].items())], len(态["池"])


def 落(令):
    字节 = open(令.文, "rb").read()
    分, 池 = 落面(令.账, 令.面, 字节)
    print(f"〔落账〕面「{令.面}」＞{len(字节)} B＝{分} 分子"
          f"｜分子池 {池}｜账体 {os.path.getsize(令.账) // 1024} KB")


def 取(令):
    字节 = 取面(令.账, 令.面)
    open(令.出, "wb").write(字节)
    print(f"〔取账〕面「{令.面}」→ {令.出}（{len(字节)} B）")


def 片(令):
    字节 = 取片(令.账, 令.面, 令.起, 令.数)
    if 令.出:
        open(令.出, "wb").write(字节)
        print(f"〔取片〕面「{令.面}」{令.起}+{令.数} → {令.出}（{len(字节)} B）")
    else:
        sys.stdout.buffer.write(字节)


def 列(令):
    if not os.path.exists(令.账):
        print("账不存在：%s" % 令.账); return
    面, 池 = 面表(令.账)
    if 令.json:
        print(json.dumps({"面": 面, "分子池": 池,
                          "账体": os.path.getsize(令.账)}, ensure_ascii=False))
        return
    print(f"{'面名':28s} {'字节':>10s} {'分子':>6s} 段偏移")
    for x in 面:
        print(f"{x['面']:28s} {x['字节']:>10d} {x['分子']:>6d} {x['偏']}")
    print(f"分子池 {池} 分子；账体 {os.path.getsize(令.账) // 1024} KB")


def 主令():
    器 = argparse.ArgumentParser()
    子 = 器.add_subparsers(dest="令名", required=True)
    for 名 in ("落", "取", "片", "列"):
        小 = 子.add_parser(名); 小.add_argument("账")
    子.choices["落"].add_argument("面"); 子.choices["落"].add_argument("文")
    子.choices["取"].add_argument("面"); 子.choices["取"].add_argument("出")
    子.choices["片"].add_argument("面")
    子.choices["片"].add_argument("起"); 子.choices["片"].add_argument("数")
    子.choices["片"].add_argument("出", nargs="?")
    子.choices["列"].add_argument("--json", action="store_true")
    令 = 器.parse_args()
    {"落": 落, "取": 取, "片": 片, "列": 列}[令.令名](令)


if __name__ == "__main__":
    主令()
