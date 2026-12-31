# -*- coding: utf-8 -*-
"""Z1–Z9 验收：相关度双通道统一 + α 基线改慢。

运行：python3 _验收_场域口径.py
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
需要 = "统计表格行列并输出 JSON"


def check(tid, name, cond, detail=""):
    (PASS if cond else FAIL).append((tid, name, bool(cond), detail))
    print("[%s] %s %s  %s" % ("通过" if cond else "未过", tid, name, detail))


def 会话(tag):
    d = tempfile.mkdtemp(prefix="z_" + tag + "_")
    with open(os.path.join(d, "三行两列.csv"), "w", encoding="utf-8") as f:
        f.write("3,7\n5,2\n9,4\n")
    return F.场域编程会话(d)


def main():
    s = 会话("rel")
    池 = s.exp.frag()

    # Z1：余弦归零时词元通道兜底
    行1 = s._内部候选(池, "这个csv一共多少行多少列")
    首1 = 行1[0]
    check("Z1", "余弦 0 时相关度仍 > 0（词元兜底）",
          any(r["余弦"] == 0.0 for r in 行1) and 首1["相关度"] > 0,
          {"首位": (首1["名称"], 首1["相关度"], 首1["余弦"], 首1["词元"])})

    # Z2：日志查询不再错配到表格片段
    行2 = s._内部候选(池, "读取日志统计告警数量")
    check("Z2", "日志查询首位是日志片段，不再错配统计行列数",
          行2[0]["名称"] == "统计日志行与告警",
          [(r["名称"], r["相关度"]) for r in 行2[:3]])

    # Z3：与 expbook 同一套分词，可复算
    q = "读取日志统计告警数量"
    文本 = f"{行2[0]['名称']} {行2[0]['需求']}"
    期望 = round(len(E.tok(q) & E.tok(文本)) / max(1, len(E.tok(q))), 4)
    check("Z3", "词元通道与 expbook.tok 同口径，可复算",
          abs(行2[0]["词元"] - 期望) < 1e-9, {"实测": 行2[0]["词元"], "复算": 期望})

    # Z4：判据 BX：工作权多维并列、按不等式占优并列层排序，不合成标量
    合 = all(list(r.get("工作权") or {}) == list(F.工作权维) and
             all(k not in r for k in ("调制", "参与度", "片段权")) for r in 行2)
    序 = all(行2[i]["并列层"] <= 行2[i + 1]["并列层"] for i in range(len(行2) - 1))
    check("Z4", "工作权八维并列、按并列层升序，无调制/参与度标量", 合 and 序,
          {"一致": 合, "有序": 序, "层": [r["并列层"] for r in 行2]})

    # Z5：α 不再自限（递变支持度序列下位移明显）
    s5 = 会话("alpha")
    for i in range(60):
        v = 0.2 + 0.6 * (i % 5) / 4.0
        s5._学习([v], "verified" if v > 0.5 else "failed")
    轨迹 = s5.state["学习"]["轨迹"]
    αs = [r["α后"] for r in 轨迹]
    位移 = round(max(αs) - min(αs), 6)
    check("Z5", "递变序列下 α 位移 ≥ 0.01（原实现 0.000455）",
          位移 >= 0.01,
          {"位移": 位移, "α": s5.state["学习"]["α"], "样本": s5.state["学习"]["样本"]})

    # Z6：高支持 + 失败 → α 下降
    s6 = 会话("down")
    s6._学习([0.8], "verified")
    前6 = s6.state["学习"]["α"]
    s6._学习([0.9], "failed")
    后6 = s6.state["学习"]["α"]
    check("Z6", "高支持却失败 → α 下降", 后6 < 前6, {"前": 前6, "后": 后6})

    # Z7：低支持 + 成功 → α 下降（外部没帮上忙）
    s7 = 会话("lowok")
    s7._学习([0.8], "verified")
    前7 = s7.state["学习"]["α"]
    s7._学习([0.2], "verified")
    后7 = s7.state["学习"]["α"]
    check("Z7", "低支持却成功 → α 下降", 后7 < 前7, {"前": 前7, "后": 后7})

    # Z8：首样本 / 无支持 / 范围
    s8 = 会话("guard")
    s8._学习([0.6], "verified")
    r1 = s8._学习([], "verified")
    α = s8.state["学习"]["α"]
    check("Z8", "首样本只建参照、无支持不更新、α 在 0.05–1.0",
          s8.state["学习"]["轨迹"][0].get("说明") == "首样本仅建参照"
          and r1 is None and 0.05 <= α <= 1.0,
          {"首样本": s8.state["学习"]["轨迹"][0].get("说明"), "空支持": r1, "α": α})

    # Z9：真实执行仍正常，且候选带新字段
    r9 = s.执行(需要, 断言, 输入="三行两列.csv")
    内 = r9["策略组"]["内部候选"]
    check("Z9", "真实执行已验证，候选含 余弦/词元/记忆权/工作权/并列层",
          r9["状态"] == "已验证" and all("余弦" in x and "词元" in x
                                        and "记忆权" in x and "工作权" in x
                                        and "并列层" in x for x in 内)
          and all(all(k not in x for k in ("调制", "参与度")) for x in 内),
          {"状态": r9["状态"], "条数": len(内)})

    print("\n合计 通过 %d / 未过 %d" % (len(PASS), len(FAIL)))
    for row in FAIL:
        print("未过：", row)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
