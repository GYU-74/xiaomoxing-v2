# -*- coding: utf-8 -*-
"""判据 AO：分层分权读取。

运行：python3 _验收_场域分层分权读取.py
"""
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


def check(tid, name, cond, detail=""):
    (PASS if cond else FAIL).append((tid, name, bool(cond), detail))
    print("[%s] %s %s  %s" % ("通过" if cond else "未过", tid, name, detail))


def main():
    d = tempfile.mkdtemp(prefix="ao_")
    with open(os.path.join(d, "t.csv"), "w", encoding="utf-8") as f:
        f.write("3,7\n5,2\n9,4\n")
    s = F.场域编程会话(d)
    s.执行(需求, 断言, 输入="t.csv")

    # AO1：默认全量，与不带过滤参数的旧行为一致
    全 = E.证据_列表(上限=9999)
    默认 = E.证据_列表(None, 9999)
    check("AO1", "默认全量：两种调用逐行一致",
          全 == 默认 and len(全) > 0, {"条数": len(全)})

    # AO2：按区分层
    工作 = E.证据_列表(区="工作", 上限=9999)
    记忆 = E.证据_列表(区="记忆", 上限=9999)
    check("AO2", "按区分层：区=工作 只出工作边，区=记忆 只出记忆边",
          bool(工作) and all(r["区碎片"] == "工作" for r in 工作) and
          bool(记忆) and all(r["区碎片"] == "记忆" for r in 记忆) and
          len(工作) + len(记忆) + len(E.证据_列表(区="知识", 上限=9999)) >= len(全),
          {"工作": len(工作), "记忆": len(记忆), "总": len(全)})

    # 造一条 LOCAL 敏感边与一条 REDACTED 边
    E.证据_add("片段:私密", "情境:家庭住址门牌", 5.0, "知识", "记忆", "迁移:题和+",
              证据态="FILED", 权限="LOCAL")
    E.证据_add("片段:公开", "情境:脱敏后的统计口径", 5.0, "知识", "记忆", "迁移:题和+",
              证据态="FILED", 权限="REDACTED")

    # AO3：外发视图只放行 REDACTED
    外 = E.证据_外发(上限=9999)
    check("AO3", "外发视图只含 REDACTED，无一 LOCAL/INTERNAL",
          bool(外) and all(r["权限"] == "REDACTED" for r in 外),
          {"外发条数": len(外), "权限": sorted({r["权限"] for r in 外})})

    # AO4：LOCAL 敏感边按结论也查不到
    泄 = E.证据_外发("片段:私密")
    内部 = E.证据_列表("片段:私密")
    check("AO4", "LOCAL 敏感边：外发查不到，内部能查到",
          泄 == [] and len(内部) == 1 and 内部[0]["权限"] == "LOCAL",
          {"外发": len(泄), "内部": len(内部)})

    # AO5：分权不改记忆权证词（内部展开视角全量）
    权前 = s._记忆权("私密")["维"]
    再查 = E.证据_外发(上限=9999)
    权后 = s._记忆权("私密")["维"]
    check("AO5", "分权读取不改变 _记忆权（内部视角始终全量，LOCAL 边计入）",
          权前["证据"] == 1 and 权前 == 权后,
          {"记忆权": 权前, "外发后": 权后})

    # AO6：按证据态分层，且可与权限叠加
    自报 = E.证据_列表(证据态="REPORTED", 上限=9999)
    自报外发 = E.证据_列表(证据态="REPORTED", 权限="REDACTED", 上限=9999)
    check("AO6", "按证据态分层，可与权限叠加",
          all(r["证据态"] == "REPORTED" for r in 自报) and
          all(r["证据态"] == "REPORTED" and r["权限"] == "REDACTED" for r in 自报外发),
          {"自报": len(自报), "自报且可外发": len(自报外发)})

    print("\n合计 通过 %d / 未过 %d" % (len(PASS), len(FAIL)))
    for row in FAIL:
        print("未过：", row)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
