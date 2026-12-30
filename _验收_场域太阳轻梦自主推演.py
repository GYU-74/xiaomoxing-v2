# -*- coding: utf-8 -*-
"""太阳轻梦：只开种、自主组合推演、受睡窗预算休息、可重放。

独立复核候选的支持／冲突／未知关系，不用宿主自己的判型函数给宿主签过。
所有记忆账均写临时目录，不触生产数据。
"""
import json
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

import 引擎门面
from 记忆账 import 记忆账

通过 = 0
未过 = []


def 判(ok, 名, 实测=None):
    global 通过
    if ok:
        通过 += 1
        print("[通过] " + 名 + ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False)))
    else:
        未过.append({"断言": 名, "实测": 实测})
        print("[未过] " + 名 + ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False)))


def 工作批(双太阳=False):
    文 = [
        {"文": "太阳种子", "题": "种", "极": 1, "源": "真人", "权": 1.0, "维": {"亮": 1.0}},
        {"文": "同题伙伴", "题": "种", "极": 1, "源": "真人", "权": 1.0, "维": {"亮": 0.8}},
        {"文": "异题同维", "题": "乙", "极": 1, "源": "真人", "权": 1.0, "维": {"亮": 0.7}},
        {"文": "异题异极", "题": "丙", "极": -1, "源": "真人", "权": 1.0, "维": {"亮": 0.6}},
        {"文": "无关事件", "题": "丁", "极": 1, "源": "真人", "权": 1.0, "维": {"静": 0.2}},
        {"文": "额外事件", "题": "戊", "极": 1, "源": "真人", "权": 1.0, "维": {}},
    ]
    if 双太阳:
        文[1]["维"] = {"亮": 1.0}
    return 文


def 独立分子(文):
    s = "".join(ch for ch in str(文 or "") if not ch.isspace())
    return [s[i:i + 2] for i in range(max(1, len(s) - 1))] if s else []


def 独立判型(a, b):
    同题 = str(a.get("题")) == str(b.get("题"))
    同极 = int(a.get("极", 1) or 1) == int(b.get("极", 1) or 1)
    共维 = set(a.get("维") or {}) & set(b.get("维") or {})
    共分 = set(独立分子(a.get("文"))) & set(独立分子(b.get("文")))
    if 同题 and 同极:
        return "同题同极支持候选"
    if 同题:
        return "同题异极冲突候选"
    if 共维 and 同极:
        return "共同维同极协同候选"
    if 共维:
        return "共同维异极冲突候选"
    if 共分:
        return "共同分子关联候选"
    return "自由并列未知关系候选"


def 权指纹(eng):
    return {k: float(v.权) for k, v in eng.W.items()}


def 自主推演与休息():
    会 = 引擎门面.一式会话(课程=False)
    对照 = 引擎门面.一式会话(课程=False)
    批 = 工作批()
    会.外部拍(批)
    对照.外部拍(批)
    判(len(会.eng.太阳账) == 1 and not 会.eng.梦境账,
       "L1 清醒工作只形成太阳种子，不提前推演")

    会.eng.机.睡 = 1
    对照.eng.机.睡 = 1
    对照.eng.待梦太阳.clear()  # 消融对照：同一批工作、同一睡窗，只撤掉梦，不改其他律条。
    会.外部拍([])
    对照.外部拍([])
    判(len(会.eng.梦境账) == 1 and not 对照.eng.梦境账,
       "L2 实验组自行入睡推演，消融对照无梦")
    梦 = 会.eng.梦境账[0]
    判("全景" not in 梦 and len(梦["事件册"]) < len(批)
       and 梦["推演链"][0] == 梦["原事件"]["event_id"],
       "L3 只从太阳开头，不把工作全景整场搬进梦",
       {"工作事件": len(批), "梦内事件": len(梦["事件册"])})
    判(梦["推演步数"] == 3 and len(梦["推演候选"]) == 3
       and len(梦["推演链"]) == 4 and len(set(梦["推演链"])) == 4,
       "L4 引擎自行形成三步无重复组合链",
       {"链": 梦["推演链"], "步数": 梦["推演步数"]})
    判(梦["休息"]["完成"] is True and 梦["休息"]["剩余本拍预算"] == 0
       and 梦["休息"]["停止原因"] == "达到既有睡窗推演预算，休息",
       "L5 沿用既有睡窗预算，到点主动休息", 梦["休息"])
    工作实验 = [(a.文, a.权, a.事件类) for a in 会.eng.缓 if a.源 != "梦"]
    工作对照 = [(a.文, a.权, a.事件类) for a in 对照.eng.缓]
    判(float(会.eng.S) == float(对照.eng.S) and 权指纹(会.eng) != 权指纹(对照.eng)
       and len(会.eng.缓) == len(对照.eng.缓) + len(梦["推演候选"])
       and 工作实验 == 工作对照
       and all(c.get("W_mem账", {}).get("ΔW_mem合计", 0.0) > 0 for c in 梦["推演候选"]),
       "L6 梦不改 S 或工作事件，但实际写入弱权 W_mem 与源=梦活断言",
       {"S": float(会.eng.S), "新增梦断言": len(会.eng.缓) - len(对照.eng.缓),
        "ΔW_mem合计": [c["W_mem账"]["ΔW_mem合计"] for c in 梦["推演候选"]]})

    坏 = []
    for c in 梦["推演候选"]:
        p = c["parent_event_ids"]
        a, b = 梦["事件册"].get(p[0]), 梦["事件册"].get(p[1])
        期望 = 独立判型(a, b) if a and b else "缺双亲"
        if (c["new_relation"]["类型"] != 期望 or c["truth"] != "UNKNOWN"
                or c["verification_status"] != "UNKNOWN" or c["source"] != "梦／虚"
                or c["核心正训"] is not False or not c["generated_question"]
                or not c["trace_id"]):
            坏.append({"candidate_id": c.get("candidate_id"), "期望": 期望,
                       "实测": c.get("new_relation", {}).get("类型")})
    判(not 坏, "L7 独立重算双亲题／极／维／分子，所有关系候选判型正确且保持虚源", 坏)
    判(len(梦["generated_questions"]) == len(梦["推演候选"])
       and len({c["trace_id"] for c in 梦["推演候选"]}) == len(梦["推演候选"]),
       "L8 每一步都有新问题、独立 Trace 与可追查推演链")

    前候选 = json.dumps(梦["推演候选"], ensure_ascii=False, sort_keys=True)
    会.外部拍([])
    会.外部拍([])
    判(json.dumps(会.eng.梦境账[0]["推演候选"], ensure_ascii=False, sort_keys=True) == 前候选
       and len(会.eng.梦境账) == 1,
       "L9 完成后后续睡拍不续跑、不重复组合")


def 多场梦排队():
    会 = 引擎门面.一式会话(课程=False)
    会.外部拍(工作批(双太阳=True))
    判(len(会.eng.待梦太阳) == 2, "Q1 两个工作太阳分别排队")
    会.eng.机.睡 = 1
    会.外部拍([])
    判(len(会.eng.梦境账) == 1 and len(会.eng.待梦太阳) == 1,
       "Q2 第一睡拍只推进一场梦，另一场留下休息",
       {"梦": len(会.eng.梦境账), "待梦": len(会.eng.待梦太阳)})
    一 = 会.eng.梦境账[0]["candidate_id"]
    数 = 会.eng.梦境账[0]["推演步数"]
    会.外部拍([])
    判(len(会.eng.梦境账) == 2 and len(会.eng.待梦太阳) == 1
       and 会.eng.梦境账[0]["candidate_id"] == 一 and 会.eng.梦境账[0]["推演步数"] == 数
       and 会.eng.梦境账[1]["推演步数"] == 2,
       "Q3 第二睡拍只给第二场当时剩余的两步预算，第一场不被重新叫醒")
    会.外部拍([])
    判(len(会.eng.梦境账) == 2 and not 会.eng.待梦太阳
       and [d["推演步数"] for d in 会.eng.梦境账] == [3, 3],
       "Q4 第三睡拍只补第二场最后一步，随后两场都休息")


def 账指纹(z):
    return {
        "太阳": z.太阳(), "梦境": z.梦境(), "待梦": list(z.宿主.待梦太阳),
        "已梦": sorted(z.宿主.已梦太阳),
        "机": {k: int(getattr(z.宿主.机, k)) for k in ("拍", "睡", "轮")},
        # S 是浮点压力读数，独立账允许 1e-12 尾差；事件 ID、梦链与 W 仍逐项精确比较。
        "S": round(float(z.宿主.S), 12), "W": 权指纹(z.宿主), "入流数": z.入流总数,
        "已写行数": z.已写行数,
    }


def 复制日志(源, 目, 快照=False, 去轻梦版=False):
    os.makedirs(os.path.join(目, "场域编程"), exist_ok=True)
    shutil.copyfile(os.path.join(源, "场域编程", "记忆账.jsonl"),
                    os.path.join(目, "场域编程", "记忆账.jsonl"))
    if 快照:
        p = os.path.join(源, "场域编程", "记忆账快照.json")
        d = json.load(open(p, encoding="utf-8"))
        if 去轻梦版:
            d.pop("轻梦版", None)
        with open(os.path.join(目, "场域编程", "记忆账快照.json"), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)


def 重放推演():
    根 = tempfile.mkdtemp(prefix="light_dream_live_")
    全量根 = tempfile.mkdtemp(prefix="light_dream_full_")
    旧照根 = tempfile.mkdtemp(prefix="light_dream_legacy_")
    try:
        z = 记忆账(根)
        z.入流并列式("轻梦多太阳重放", 工作批(双太阳=True), 源="真人")
        z.宿主.机.睡 = 1
        z.睡拍()
        判(len(z.梦境()) == 1 and z.状态()["待梦数"] == 1
           and z.梦境()[0]["推演步数"] == 3,
           "R1 真实记忆账保存第一场推演链，第二场仍在休息队列")
        z._写快照()
        快 = json.load(open(z.快照, encoding="utf-8"))
        判(快.get("轻梦版") == 1 and "推演链" in 快["梦境账"][0]
           and 快["梦境账"][0]["休息"]["完成"] is True,
           "R2 快照包含轻梦版、推演链和休息状态")
        一指纹 = 账指纹(z)

        续 = 记忆账(根)
        判(账指纹(续) == 一指纹 and 续.状态()["重放行数"] == 0,
           "R3 睡后重开由快照逐字段恢复第一场梦与待梦队列")
        续.睡拍()
        判(len(续.梦境()) == 2 and 续.状态()["待梦数"] == 1
           and [d["推演步数"] for d in 续.梦境()] == [3, 2],
           "R4 重开后第二场只推进当拍剩余两步，不为赶满而越过休息预算")
        续.睡拍()
        判(len(续.梦境()) == 2 and 续.状态()["待梦数"] == 0
           and [d["推演步数"] for d in 续.梦境()] == [3, 3]
           and sum(len(d["推演候选"]) for d in 续.梦境()) == 6,
           "R5 第三睡拍补足第二场最后一步，两场都完成并休息")
        前 = json.dumps(续.梦境(), ensure_ascii=False, sort_keys=True)
        续.宿主.机.睡 = 1  # 第三轮已复位；另起一个测试睡窗验证完成后幂等。
        续.睡拍()
        判(json.dumps(续.梦境(), ensure_ascii=False, sort_keys=True) == 前,
           "R6 完成后另入睡窗也不再新增或改写任何推演")
        终指纹 = 账指纹(续)

        复制日志(根, 全量根, 快照=False)
        全 = 记忆账(全量根)
        判(账指纹(全) == 终指纹 and 全.状态()["重放行数"] == 全.已写行数,
           "R7 无快照全量重放复现同一择路、推演、W 与休息状态（S 容差 1e-12）")

        复制日志(根, 旧照根, 快照=True, 去轻梦版=True)
        旧 = 记忆账(旧照根)
        判(账指纹(旧) == 终指纹 and 旧.状态()["重放行数"] == 旧.已写行数,
           "R8 缺轻梦版的旧快照退回全量重放，不拿旧格式冒充新梦")
    finally:
        shutil.rmtree(根, ignore_errors=True)
        shutil.rmtree(全量根, ignore_errors=True)
        shutil.rmtree(旧照根, ignore_errors=True)


def main():
    自主推演与休息()
    多场梦排队()
    重放推演()
    print("\n合计 通过 %d / 未过 %d" % (通过, len(未过)))
    if 未过:
        print(json.dumps(未过, ensure_ascii=False, indent=2))
    return 0 if not 未过 else 1


if __name__ == "__main__":
    sys.exit(main())
