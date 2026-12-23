# -*- coding: utf-8 -*-
"""场域回归合订：R/D/L/S/E/X/Y 的关键不变量。

运行：python3 _验收_场域回归.py
"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import expbook as E
import 场域编程 as F

PASS, FAIL = [], []
表格断言 = [r'regex:"rows"\s*:\s*3', r'regex:"cols"\s*:\s*2']
表格需求 = "统计表格行列并输出 JSON"
CSV = "3,7\n5,2\n9,4\n"
均码 = 'def 求行平均值(rows):\n    return {"平均值": [sum(float(x) for x in r.split(",") if x.strip())/2 for r in rows]}\n'
均断言 = r"regex:平均值.*5\.0, 3\.5, 6\.5"


def check(tid, name, cond, detail=""):
    (PASS if cond else FAIL).append((tid, name, bool(cond), detail))
    print("[%s] %s %s  %s" % ("通过" if cond else "未过", tid, name, detail))


def 会话(tag):
    d = tempfile.mkdtemp(prefix="rg_" + tag + "_")
    with open(os.path.join(d, "三行两列.csv"), "w", encoding="utf-8") as f:
        f.write(CSV)
    return d, F.场域编程会话(d)


def main():
    # R：多维并列工作权，并列层升序、最相关第一（判据 BX）
    d, s = 会话("r")
    r = s.执行(表格需求, 表格断言, 输入="三行两列.csv")
    内 = r["策略组"]["内部候选"]
    check("R", "工作权多维并列、按并列层升序、最相关第一",
          all(list(x["工作权"]) == list(F.工作权维)
              and all(k not in x for k in ("调制", "参与度", "片段权")) for x in 内)
          and all(内[i]["并列层"] <= 内[i + 1]["并列层"] for i in range(len(内) - 1))
          and 内[0]["相关度"] == max(x["相关度"] for x in 内),
          {"首位": 内[0]["相关度"], "层": [x["并列层"] for x in 内]})

    # D：动作轮/生效轮，快照只记求值过程
    组 = r["策略组"]
    check("D", "生效轮=动作轮+1，快照只留求值过程无调制结果",
          组["生效轮"] == 组["动作轮"] + 1
          and "调制" not in 组
          and "调制" not in (s.state.get("快照") or {})
          and "求值过程" in (s.state.get("快照") or {}),
          {"动作轮": 组["动作轮"], "生效轮": 组["生效轮"], "衰减游标": 组["衰减游标"]})

    # AA：长期使用升维（情境账 / 关联边 / 链结晶）
    dA, sA = 会话("aa")
    for _ in range(3):
        rA = sA.执行(表格需求, 表格断言, 输入="三行两列.csv")
    题 = [k for k in sA.state["题和"] if k.startswith("场域:代码/表格:")]
    check("AA1", "情境账按「功能 × 片段」分账，三次成功各记 [3,0]",
          len(题) == 4 and all(sA.state["题和"][k] == [3, 0] for k in 题),
          {"题数": len(题), "样例": sA.state["题和"].get(题[0]) if 题 else None})
    边 = E._边池()
    check("AA3", "已验证链相邻片段成边（4 节点聚合 0.3/0.6）",
          len(边) == 4 and sorted(round(v, 3) for v in 边.values()) == [0.3, 0.3, 0.6, 0.6],
          {"节点数": len(边), "权": sorted(round(v, 3) for v in 边.values())})
    情境 = next((x for x in rA["策略组"]["内部候选"] if x["情境正"] > 0), None)
    check("AA2", "情境支持 = 正/(正+负+1)，三次全成 → 0.75",
          情境 is not None and abs(情境["情境支持"] - 0.75) < 1e-9,
          {"正": 情境["情境正"] if 情境 else None,
           "负": 情境["情境负"] if 情境 else None,
           "支持": 情境["情境支持"] if 情境 else None})

    # AA4：邻域强度在字面接近时参与仲裁（同槽位双候选，基分 9 vs 11）
    d4 = tempfile.mkdtemp(prefix="rg_a4_")
    E.DB = os.path.join(d4, "e.db"); E.db()
    E.frag_add("代码/表格", "读文本X", "读取文本", "str", "list[str]",
               "def 读文本X(v):\n    return [x for x in v.splitlines() if x.strip()]\n",
               source="Path(sys.argv[1]).read_text(encoding='utf-8')", probe="'1'")
    E.frag_add("代码/表格", "候选甲", "逐行取最大", "list[str]", "dict",
               "def 甲(x):\n    return {'m': 1}\n", probe="['1']")
    E.frag_add("代码/表格", "候选乙", "逐行取最大值", "list[str]", "dict",
               "def 乙(x):\n    return {'m': 2}\n", probe="['1']")
    E.frag_add("代码/表格", "旁支", "旁支文本", "dict", "str",
               "def 旁(x):\n    return str(x)\n", probe="{'m':1}")
    名4 = {f["name"]: f["id"] for f in E.frag()}
    前4, _ = E._chain(E.frag(), "逐行取最大值", "str", "dict", 4)
    E.edge_add(名4["候选甲"], 名4["旁支"], 1.0)
    后4, _ = E._chain(E.frag(), "逐行取最大值", "str", "dict", 4)
    甲前 = any(f["name"] == "候选甲" for f in (前4 or []))
    甲后 = any(f["name"] == "候选甲" for f in (后4 or []))
    check("AA4", "邻域强度在字面接近时参与仲裁（边权 1.0 即由乙翻到甲）",
          (not 甲前) and 甲后, {"加边前选甲": 甲前, "加边后选甲": 甲后})

    # AB：准入放宽与扩散标度
    d5 = tempfile.mkdtemp(prefix="rg_ab_")
    E.DB = os.path.join(d5, "e.db"); E.db()
    E.frag_add("代码/表格", "读文本Y", "读取文本", "str", "list[str]",
               "def 读文本Y(v):\n    return [x for x in v.splitlines() if x.strip()]\n",
               source="Path(sys.argv[1]).read_text(encoding='utf-8')", probe="'1'")
    E.frag_add("代码/表格", "候选甲", "逐行取最大", "list[str]", "dict",
               "def 甲(x):\n    return {'m': 1}\n", probe="['1']")
    E.frag_add("代码/表格", "候选乙", "逐行取最大值", "list[str]", "dict",
               "def 乙(x):\n    return {'m': 2}\n", probe="['1']")
    E.frag_add("代码/表格", "输出文本", "结果转文本", "dict", "str",
               "def 丙(x):\n    return str(x)\n", probe="{'m':1}")
    ch1, _ = E._chain(E.frag(), "逐行取最大值", "str", "str", 4)
    check("AB1", "零字面交集的唯一填充者（输出文本）可进链",
          ch1 is not None and any(f["name"] == "输出文本" for f in ch1),
          {"链": [f["name"] for f in ch1] if ch1 else None})
    ch2, why2 = E._chain(E.frag(), "zzzz qqqq", "str", "dict", 4)
    check("AB2", "同槽位多候选且全零交集时不放宽", ch2 is None,
          {"原因": (why2 or "")[:24]})
    ch3, _ = E._chain(E.frag(), "逐行取最大值", "str", "float", 4)
    check("AB6", "终点类型无片段可填时仍拒绝", ch3 is None)

    E.DB = sA.db_path
    结 = sA.state["结晶"]
    check("AA5", "同一链成功 3 次结晶成新片段（probed=1）",
          len(结) == 1 and next(iter(结.values()))["结果"] == "已结晶"
          and any(f["name"].startswith("宏_") and int(f["probed"]) == 1
                  for f in sA.exp.frag()),
          {"结晶": 结})
    for _ in range(2):
        sA.执行(表格需求, 表格断言, 输入="三行两列.csv")
    check("AA7", "同一链重复成功只结晶一次",
          len(sA.state["结晶"]) == 1, {"条数": len(sA.state["结晶"])})

    # Y3：成功记录 50 轮半衰（联想账的时间刻度仍保留）
    d3 = tempfile.mkdtemp(prefix="rg_a3_")
    E.DB = os.path.join(d3, "e.db"); E.db()
    E.frag_add("代码/表格", "甲", "逐行取最大值", "list[str]", "dict", "def 甲(x):\n    return {}\n")
    fid = E.frag()[0]["id"]
    E.assoc_note("甲需求", fid, "事件成功", tick=0)
    池 = E._联想池()
    check("Y3", "成功记录 50 轮半衰",
          abs(E._联想分("甲需求", fid, 池, 时钟=0) - 4.0) < 1e-9
          and abs(E._联想分("甲需求", fid, 池, 时钟=50) - 2.0) < 1e-9,
          {"0": 4.0, "50": 2.0})

    # E：受控登记端到端（资料代码 → 转正 → 断资料仍命中）
    d9, s9 = 会话("e")
    资料 = [{"名称": "求行平均值", "来源": "教材示例", "内容": "逐行取平均值", "权重": 0.7,
             "代码": 均码, "fin": "list[str]", "fout": "dict"}]
    r9 = s9.执行("求行平均值", [均断言], 目标="dict", 输入="三行两列.csv", 资料=资料)
    r9b = s9.执行("求行平均值", [均断言], 目标="dict", 输入="三行两列.csv")
    候选id = [x["id"] for x in (r9.get("登记") or []) if x.get("结果") == "候选已登记"]
    check("E", "登记候选→验证→转正→断资料仍命中",
          r9["状态"] == "已验证" and r9b["状态"] == "已验证"
          and 候选id and bool(r9.get("转正"))
          and all(int(f["probed"]) == 1 for f in s9.exp.frag() if f["id"] in 候选id),
          {"首轮": r9["状态"], "复跑": r9b["状态"], "转正": r9.get("转正")})

    # X1/X3：事件写入与联想翻转
    d10, s10 = 会话("x")
    r10 = s10.执行(表格需求, 表格断言, 输入="三行两列.csv")
    check("X1", "事件成功行数=链上片段数",
          s10.exp.assoc_count("事件") == len(r10["片段"]) == 4,
          {"条目": s10.exp.assoc_count("事件")})

    d11 = tempfile.mkdtemp(prefix="rg_x3_")
    E.DB = os.path.join(d11, "e.db"); E.db()
    for n in ("frags.example.json", "frags.assoc.json"):
        E.frag_import(os.path.join(BASE, n))
    E.frag_add("代码/表格", "求行最大值", "逐行取最大值", "list[str]", "dict",
               'def 求行最大值(rows):\n    return {"最大值": [1]}\n')
    E.frag_add("代码/表格", "求行平均值", "逐行取平均值", "list[str]", "dict", 均码)
    名 = {f["name"]: f["id"] for f in E.frag()}

    def 链(need):
        ch, _ = E._chain([{**f, "_weight": 1.0} for f in E.frag()], need, "any", "dict", 2)
        return [f["name"] for f in ch] if ch else None

    前 = 链("求行数值 最大")
    E.assoc_note("求行数值 最大", 名["求行平均值"], "事件成功", tick=0)
    后 = 链("求行数值 最大")
    check("X3", "字面接近时联想仲裁翻转",
          前 and 后 and 前[-1] == "求行最大值" and 后[-1] == "求行平均值",
          {"前": 前, "后": 后})

    # S：欠债触发射睡、睡中拒工（CH2b 后睡由欠债门触发，不再靠 S 累积）
    d12, s12 = 会话("s")
    s12.yishi.外部拍([{"文": "真锚S", "题": "T-S", "极": 1, "源": "真", "权": 2.0, "维": {}}] +
                     [{"文": "虚S%d" % k, "题": "T-S", "极": 1, "源": "虚", "权": 1.0, "维": {}}
                      for k in range(9)])
    睡 = bool(s12.yishi.状态()["睡"])
    拒 = False
    if 睡:
        try:
            s12.执行(表格需求, 表格断言, 输入="三行两列.csv")
        except F.睡窗拒工:
            拒 = True
    check("S", "欠债触发射睡、睡中拒工", 睡 and 拒,
          {"睡": 睡, "拒工": 拒, "S": s12.yishi.状态().get("S")})

    print("\n合计 通过 %d / 未过 %d" % (len(PASS), len(FAIL)))
    for row in FAIL:
        print("未过：", row)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
