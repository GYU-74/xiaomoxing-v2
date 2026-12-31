# -*- coding: utf-8 -*-
"""判据 AP：权重分层读取（CAD 式 LOD）。

运行：python3 _验收_场域权重分层读取.py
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
    d = tempfile.mkdtemp(prefix="ap_")
    with open(os.path.join(d, "t.csv"), "w", encoding="utf-8") as f:
        f.write("3,7\n5,2\n9,4\n")
    s = F.场域编程会话(d)
    s.执行(需求, 断言, 输入="t.csv")

    # AP1：框架层无 code 但轮廓齐
    架 = E.frag(含码=False)
    check("AP1", "框架层：code 全空，name/fin/fout/source 齐全",
          bool(架) and all(f["code"] == "" for f in 架) and
          all(f["name"] and f["fin"] and f["fout"] for f in 架),
          {"片数": len(架), "样例": {k: 架[0][k] for k in ("name", "fin", "fout", "code")}})

    # AP2：渲染层按 id 取回，与全量一致
    全 = {f["id"]: f["code"] for f in E.frag()}
    取 = E.frag_码([架[0]["id"], 架[1]["id"]])
    check("AP2", "渲染层按 id 取回 code，与全量 frag() 逐字一致",
          all(取[i] == 全[i] for i in 取) and len(取) == 2,
          {"取回": len(取), "空ids": E.frag_码([])})

    # AP3：无支持证词的片段只给框架
    层 = s._分层片段(阈值=1)
    低 = [f for f in 层 if f["记忆态"] in ("沉默", "冲突")]
    check("AP3", "无支持证词片段只给框架（code 空、渲染层 False）",
          bool(低) and all(f["code"] == "" and f["渲染层"] is False
                           and all(k not in f for k in ("片段权",)) for f in 低),
          {"低证词数": len(低), "总": len(层),
           "证态分布": sorted({f["记忆态"] for f in 层})})

    # AP4：给某沉默片段一条 FILED 正边 → 证据维支持 → 给渲染层
    目标 = 低[0]["id"]
    E.证据_add("片段:%s" % 目标, "情境:代码/表格", 30.0, "知识", "记忆", "迁移:题和+",
              证据态="FILED")
    层2 = s._分层片段(阈值=1)
    高 = [f for f in 层2 if f["id"] == 目标][0]
    check("AP4", "证据维转支持后给渲染层（code = frag_码，渲染层 True）",
          高["记忆权"]["证据"] == 1 and 高["渲染层"] is True and 高["code"] == 全[目标],
          {"证": 高["记忆权"], "渲染层": 高["渲染层"], "code长": len(高["code"])})

    # AP5：框架层足够组链（与全量 pool 结果一致）
    链架, _ = E._chain(E.frag(含码=False), 需求, "str", "str", 4)
    链全, _ = E._chain(E.frag(), 需求, "str", "str", 4)
    check("AP5", "框架层组链与全量 pool 完全一致",
          [f["id"] for f in (链架 or [])] == [f["id"] for f in (链全 or [])],
          {"框架链": [f["name"] for f in (链架 or [])],
           "全量链": [f["name"] for f in (链全 or [])]})

    # AP6：frag() 缺省仍带码
    check("AP6", "frag() 缺省含码，旧路径不变",
          all(f["code"] for f in E.frag()),
          {"带码片数": sum(1 for f in E.frag() if f["code"])})

    print("\n合计 通过 %d / 未过 %d" % (len(PASS), len(FAIL)))
    for row in FAIL:
        print("未过：", row)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
