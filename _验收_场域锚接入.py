# -*- coding: utf-8 -*-
"""判据 AM：锚接入决策（写入、定档、缓存）。

运行：python3 _验收_场域锚接入.py
"""
import hashlib
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook as E
import 场域编程 as F

PASS, FAIL = [], []
断言 = [r'regex:"rows"\s*:\s*3', r'regex:"cols"\s*:\s*2']
需求 = "统计表格行列并输出 JSON"
样例 = os.path.join(BASE, "样例_锚", "MZP2")


def check(tid, name, cond, detail=""):
    (PASS if cond else FAIL).append((tid, name, bool(cond), detail))
    print("[%s] %s %s  %s" % ("通过" if cond else "未过", tid, name, detail))


def sha12(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:12]


def 会话(tag):
    d = tempfile.mkdtemp(prefix="am_" + tag + "_")
    with open(os.path.join(d, "t.csv"), "w", encoding="utf-8") as f:
        f.write("3,7\n5,2\n9,4\n")
    return d, F.场域编程会话(d)


def main():
    # AM1：空锚不降级——3 次成功后五维证词皆支持（锚维沉默），题和仍 FILED
    d, s = 会话("main")
    for _ in range(3):
        s.执行(需求, 断言, 输入="t.csv")
    权 = {fid: s._记忆权(fid, "代码/表格")["维"] for fid in s.state["经验"]}
    边 = E.证据_列表(上限=9999)
    题边 = [r for r in 边 if r["来源"].startswith("迁移:题和")]
    check("AM1", "空锚不降级：证据/情境/经验支持、锚沉默，题和仍 FILED，边锚全空",
          all(v["证据"] == 1 and v["情境"] == 1 and v["经验"] == 1
              and v["锚"] == 0 for v in 权.values()) and
          all(r["证据态"] == "FILED" for r in 题边) and
          all(r["锚"] == "" for r in 边) and "权" not in s.state,
          {"权证": list(权.values())[:1], "题和档": sorted({r["证据态"] for r in 题边}),
           "空锚": sum(1 for r in 边 if not r["锚"]), "总": len(边)})

    # AM2：带锚未登记不计权威，锚维出冲突
    目标 = next(iter(s.state["经验"]))
    E.证据_add("片段:%s" % 目标, "情境:代码/表格", 30.0, "知识", "记忆", "迁移:题和+",
              证据态="FILED")
    满证 = s._记忆权(目标, "代码/表格")["维"]
    锚串 = ("v1|源=MZP2双层样例.家语:%s|工具=编码器_b2135.elf:%s|中=产物.elf:cfca2c8d0b51"
            "|产物=双层样例.mzp2:266d37223c0d|行为=zlib像素/adler:1dee05fb+1dee03fd"
            % (sha12(os.path.join(样例, "MZP2双层样例.家语")),
               sha12(os.path.join(样例, "编码器_b2135.elf"))))
    c = E.db()
    c.execute("UPDATE 证据边 SET 锚=? WHERE id=?",
              (锚串, E._证据id("片段:%s" % 目标, "情境:代码/表格")))
    c.commit()
    c.close()
    未登记证 = s._记忆权(目标, "代码/表格")["维"]
    check("AM2", "带锚未登记：+30 证据支持；加锚未登记后证据排除、锚维冲突",
          满证["证据"] == 1 and 满证["锚"] == 0 and
          未登记证["证据"] == 0 and 未登记证["锚"] == -1,
          {"加锚前": 满证, "加锚未登记": 未登记证, "缓存": E.锚_定档(锚串)})

    # AM3：登记后生效
    态, 明 = E.证据_登记锚("片段:%s" % 目标, "情境:代码/表格", 锚串, 样例)
    登记后证 = s._记忆权(目标, "代码/表格")["维"]
    check("AM3", "登记真样例锚：缓存 FILED，证据支持且锚维支持",
          态 == "FILED" and E.锚_定档(锚串) == "FILED" and
          登记后证["证据"] == 1 and 登记后证["锚"] == 1,
          {"态": 态, "缓存": E.锚_定档(锚串), "证": 登记后证,
           "产物": 明.get("产物"), "行为": 明.get("行为")})

    # AM4：失效锚降级
    目标2 = [fid for fid in s.state["经验"] if fid != 目标][0]
    E.证据_add("片段:%s" % 目标2, "情境:代码/表格", 30.0, "知识", "记忆", "迁移:题和+",
              证据态="FILED")
    篡锚 = 锚串.replace("产物=双层样例.mzp2:266d37223c0d",
                        "产物=双层样例.mzp2:266d37223c0e")
    态4, 明4 = E.证据_登记锚("片段:%s" % 目标2, "情境:代码/表格", 篡锚, 样例)
    失效证 = s._记忆权(目标2, "代码/表格")["维"]
    check("AM4", "失效锚降级：产物 sha 改一位 → UNRESOLVED，证据排除、锚维冲突",
          态4 == "UNRESOLVED" and E.锚_定档(篡锚) == "UNRESOLVED" and
          失效证["证据"] == 0 and 失效证["锚"] == -1,
          {"态": 态4, "缓存": E.锚_定档(篡锚), "证": 失效证, "原因": 明4.get("原因")})

    # AM5：_记忆权 永不跑子进程（桩掉 subprocess.run 计数）
    原run = E.subprocess.run
    计数 = {"n": 0}

    def 桩(*a, **kw):
        计数["n"] += 1
        return 原run(*a, **kw)

    E.subprocess.run = 桩
    try:
        for _ in range(5):
            s._记忆权(目标, "代码/表格")
            s._记忆权(目标2, "代码/表格")
        s._内部候选(s.exp.frag(), 需求, None, 0.3, "代码/表格")
    finally:
        E.subprocess.run = 原run
    check("AM5", "连续展开与检索：子进程调用数为 0（只读缓存，不复算）",
          计数["n"] == 0, {"子进程调用": 计数["n"]})

    check("AM6", "不回归（AE2/AF1/AG2/AK5 由主套件保证，本套无新增失败）",
          not FAIL, {"未过": [x[0] for x in FAIL]})

    print("\n合计 通过 %d / 未过 %d" % (len(PASS), len(FAIL)))
    for row in FAIL:
        print("未过：", row)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
