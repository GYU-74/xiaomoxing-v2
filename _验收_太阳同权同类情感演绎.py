# -*- coding: utf-8 -*-
"""同权同类→情感定向→局部复现→真实 ΔW_mem→读W／投影→重放验收。

所有账都在临时试验目录；不改生产权重。弱权与增量由本测试独立重算，
不拿候选自报的“已写”字段代替实际 W、活断言和读数核对。
"""
import copy
import json
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from 记忆账 import 记忆账

结果 = []
证据 = {}


def 记(名, ok, 实测=None):
    行 = {"项": 名, "过": bool(ok), "实测": 实测}
    结果.append(行)
    print(("[通过] " if ok else "[未过] ") + 名 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False)))


def 工作批():
    return [
        {"文": "太阳种子", "题": "种", "极": 1, "源": "真人", "权": 1.0,
         "事件类": "工作", "维": {"亮": 1.0, "情": 0.5}},
        {"文": "合格伙伴甲", "题": "甲", "极": 1, "源": "真人", "权": 1.0,
         "事件类": "工作", "维": {"亮": 0.8}},
        {"文": "合格伙伴乙", "题": "乙", "极": 1, "源": "真人", "权": 1.0,
         "事件类": "工作", "维": {"亮": 0.7}},
        {"文": "合格伙伴丙", "题": "丙", "极": 1, "源": "真人", "权": 1.0,
         "事件类": "工作", "维": {"亮": 0.6}},
        {"文": "异权事件", "题": "权", "极": 1, "源": "真人", "权": 0.5,
         "事件类": "工作", "维": {"亮": 0.9}},
        {"文": "异类事件", "题": "类", "极": 1, "源": "真人", "权": 1.0,
         "事件类": "休息", "维": {"亮": 0.9}},
        {"文": "逆向事件", "题": "向", "极": -1, "源": "真人", "权": 1.0,
         "事件类": "工作", "维": {"亮": 0.9}},
    ]


def 权指纹(z):
    return {k: float(v.权) for k, v in z.宿主.W.items()}


def 工作指纹(z):
    return [(z.宿主.事件ID(a), str(a.文), float(a.权), str(a.事件类), int(a.极))
            for a in z.宿主.缓 if str(a.源) != "梦"]


def 梦指纹(z):
    return {"太阳": z.太阳(), "梦": z.梦境(), "待梦": list(z.宿主.待梦太阳),
            "已梦": sorted(z.宿主.已梦太阳), "W": 权指纹(z),
            "工作": 工作指纹(z), "S": round(float(z.宿主.S), 12)}


def 建账(根, 有梦=True, 批=None):
    z = 记忆账(根)
    z.入流并列式("同权同类情感演绎", 批 if 批 is not None else 工作批(), 源="真人")
    前W = 权指纹(z)
    前读 = z.读W("太阳种子", 边差分尺=None)
    z.宿主.机.睡 = 1
    if not 有梦:
        z.宿主.待梦太阳.clear()
    z.睡拍()
    z._写快照()  # 有梦／无梦的消融状态都固定进快照，避免重开复活梦。
    return z, 前W, 前读


def 复制账(源, 目, 带快照=False, 去演绎版=False):
    os.makedirs(os.path.join(目, "场域编程"), exist_ok=True)
    shutil.copyfile(os.path.join(源, "场域编程", "记忆账.jsonl"),
                    os.path.join(目, "场域编程", "记忆账.jsonl"))
    if 带快照:
        s = json.load(open(os.path.join(源, "场域编程", "记忆账快照.json"), encoding="utf-8"))
        if 去演绎版:
            s.pop("演绎版", None)
        with open(os.path.join(目, "场域编程", "记忆账快照.json"), "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False)


def 主对照():
    有梦根 = tempfile.mkdtemp(prefix="eva_directed_dream_")
    无梦根 = tempfile.mkdtemp(prefix="eva_directed_control_")
    全量根 = tempfile.mkdtemp(prefix="eva_directed_full_")
    旧照根 = tempfile.mkdtemp(prefix="eva_directed_legacy_")
    try:
        有梦, 前W, 前读 = 建账(有梦根, True)
        无梦, 无前W, 无前读 = 建账(无梦根, False)
        后W = 权指纹(有梦)
        后读 = 有梦.读W("太阳种子", 边差分尺=None)
        无后读 = 无梦.读W("太阳种子", 边差分尺=None)
        梦 = 有梦.梦境()[0]
        候选 = 梦["推演候选"]
        择伴 = 梦["择伴账"]

        记("D1 入睡前律条后的当前权参与择伴，不用太阳旧权影",
           float(有梦.太阳()[0]["权"]) == 1.0
           and all(float(x["起点权"]) == 0.85 for x in 择伴)
           and all(float(x["选中权"]) == 0.85 for x in 择伴),
           {"太阳旧权影": 有梦.太阳()[0]["权"], "当前起点权": [x["起点权"] for x in 择伴]})

        选文 = [x.get("选中文") for x in 择伴]
        记("D2 同权同类且符合情感期望者按入账序组成连续链",
           选文 == ["合格伙伴甲", "合格伙伴乙", "合格伙伴丙"]
           and all(x["起点类"] == "工作" and x["选中类"] == "工作" and x["期望极"] == 1
                   for x in 择伴)
           and len(梦["推演链"]) == 4,
           {"选文": 选文, "原链": 梦["推演链"]})

        首排除 = {x["文"]: x for x in 择伴[0]["排除"]}
        记("D3 异权、异类、逆向分别留下实际排除原因",
           首排除.get("异权事件", {}).get("同权") is False
           and 首排除.get("异权事件", {}).get("权") == 0.425
           and 首排除.get("异类事件", {}).get("同类") is False
           and 首排除.get("逆向事件", {}).get("同向") is False,
           首排除)

        局部坏 = []
        for i, c in enumerate(候选):
            情 = c.get("复现情景") or {}
            期望起点 = "太阳种子" if i == 0 else ("合格伙伴甲" if i == 1 else "合格伙伴乙")
            期望伙伴 = ("合格伙伴甲", "合格伙伴乙", "合格伙伴丙")[i]
            if (set(情) != {"类型", "太阳触发", "当前起点", "选中伙伴", "局部事件数",
                             "不含其他工作事件", "全景复制", "truth"}
                    or 情.get("类型") != "局部情景复现"
                    or 情.get("当前起点", {}).get("文") != 期望起点
                    or 情.get("选中伙伴", {}).get("文") != 期望伙伴
                    or 情.get("局部事件数") != (2 if i == 0 else 3)
                    or 情.get("不含其他工作事件") is not True or 情.get("全景复制") is not False):
                局部坏.append({"步": i + 1, "情景": 情})
        记("D4 每步只复现太阳触发、当前起点和选中伙伴，不复制全景",
           not 局部坏 and len(梦["事件册"]) == 4 and len(工作批()) == 7,
           {"工作事件": len(工作批()), "梦内原事件": len(梦["事件册"]), "坏": 局部坏})

        问题 = [c["generated_question"] for c in 候选]
        定向坏 = []
        for i, c in enumerate(候选):
            演 = c.get("定向演绎") or {}
            if (演.get("期望极") != 1 or 演.get("方向") != "正向趋近"
                    or 演.get("事件类") != "工作" or c.get("极") != 1
                    or c["复现情景"]["当前起点"]["文"] not in c["generated_question"]
                    or c["复现情景"]["选中伙伴"]["文"] not in c["generated_question"]
                    or "亮" not in c["generated_question"]
                    or "能由哪条真实经历回证" in c["generated_question"]):
                定向坏.append(c.get("candidate_id"))
        记("D5 问题由本步起点、伙伴、共同维与情感方向实际生成",
           not 定向坏 and len(set(问题)) == 3, {"问题": 问题, "坏": 定向坏})

        学习率 = float(有梦.一式.env["供"]["学习率"])
        活梦 = {有梦.宿主.事件ID(a): a for a in 有梦.宿主.缓 if a.源 == "梦" and a.态 == "活"}
        权错 = []
        for c in 候选:
            双亲 = [梦["事件册"].get(x) for x in c["parent_event_ids"]]
            期望 = min(abs(float(x["权"])) for x in 双亲) * 学习率 if all(双亲) else None
            痕 = c.get("W_mem账") or {}
            增量 = 痕.get("ΔW_mem") or {}
            a = 活梦.get(c["event_id"])
            if (期望 is None or c["弱权"] != 0.255 or 期望 != c["弱权"]
                    or not 增量 or any(abs(v - 期望) > 1e-12 for v in 增量.values())
                    or any(abs((痕["写后W"][k] - 痕["写前W"][k]) - 期望) > 1e-12 for k in 增量)
                    or abs(痕["ΔW_mem合计"] - 期望 * len(增量)) > 1e-12
                    or a is None or float(a.权) != 期望 or str(a.事件类) != "工作"
                    or str(a.判) != "UNKNOWN"):
                权错.append({"event_id": c.get("event_id"), "期望": 期望,
                              "痕": 痕, "活断言": bool(a)})
        记("D6 每步弱权同时形成活断言和逐对真实 ΔW_mem",
           not 权错 and len(梦["W_mem账"]) == 3 and len(活梦) == 3,
           {"弱权": [c["弱权"] for c in 候选],
            "每步ΔW_mem合计": [x["ΔW_mem合计"] for x in 梦["W_mem账"]], "错": 权错})

        种对 = set(有梦.宿主.对("太阳种子"))
        原对增量 = {k: 后W.get(k, 0.0) - 前W.get(k, 0.0) for k in 种对}
        记("D7 太阳种子的原始 W 对发生可独立重算的实际变化",
           前W == 无前W and len(原对增量) == 3
           and all(abs(v - 0.765) < 1e-12 for v in 原对增量.values())
           and 权指纹(无梦) == 无前W,
           {"每对入梦前": [前W[k] for k in sorted(种对)],
            "每对入梦后": [后W[k] for k in sorted(种对)],
            "每对ΔW_mem": [原对增量[k] for k in sorted(种对)]})

        记("D8 同一问题的读W相对入睡前与无梦组均实际提高",
           后读["权"] > 前读["权"] and 后读["权"] > 无后读["权"]
           and 后读["W_mem断言权"] == 0.85 and 后读["事件类"] == "工作",
           {"入睡前": 前读["权"], "有梦睡后": 后读["权"], "无梦睡后": 无后读["权"],
            "有梦当前断言权": 后读["W_mem断言权"]})

        梦文读 = [有梦.读W(c["文"], 边差分尺=None) for c in 候选]
        记("D9 后续读W能读到源=梦的弱权活事件，而非只读候选字段",
           all(x["在册"] and x["源"] == "梦" and x["W_mem断言权"] == 0.255
               and x["权"] > 0 and x["事件类"] == "工作" for x in 梦文读),
           [{"源": x["源"], "断言权": x["W_mem断言权"], "W读数": x["权"], "类": x["事件类"]}
            for x in 梦文读])

        p = 有梦.投影("太阳种子")
        记("D10 后续投影按同一事件ID读到当前活 W_mem",
           p["命中"] and p["连续"] and p["梦链"][0]["weak_weights"] == [0.255] * 3
           and p["梦链"][0]["weak_live"] == [True] * 3
           and all(x["当前W_mem对权和"] > 0 for x in p["梦链"][0]["W_mem现值"]),
           {"现权": p["梦链"][0]["weak_weights"], "现值": p["梦链"][0]["W_mem现值"]})

        记("D11 梦只改 W_mem，不改 S 或工作事件；UNKNOWN／Source／核心正训隔离",
           float(有梦.宿主.S) == float(无梦.宿主.S) and 工作指纹(有梦) == 工作指纹(无梦)
           and all(c["truth"] == "UNKNOWN" and c["source"] == "梦／虚"
                   and c["source_pins"] == c["parent_event_ids"]
                   and c["核心正训"] is False and c["W_mem账"]["核心正训"] is False for c in 候选)
           and len(有梦.太阳()) == 1,
           {"S": float(有梦.宿主.S), "工作事件一致": 工作指纹(有梦) == 工作指纹(无梦),
            "太阳数": len(有梦.太阳())})
        记("D12 睡窗休息预算仍生效，没有为写权重无限推演",
           梦["推演步数"] == 3 and 梦["休息"]["完成"] is True
           and 梦["休息"]["停止原因"] == "达到既有睡窗推演预算，休息"
           and 梦["休息"]["不增写S"] is True and 梦["休息"]["外部行动"] is False,
           梦["休息"])

        快 = json.load(open(有梦.快照, encoding="utf-8"))
        记("D13 快照保存演绎版、事件类、局部情景和 W_mem 账",
           快.get("演绎版") == 1 and all("事件类" in x for x in 快["缓"])
           and 快["梦境账"][0].get("W_mem账") == 梦["W_mem账"]
           and all("复现情景" in c for c in 快["梦境账"][0]["推演候选"]),
           {"演绎版": 快.get("演绎版"), "断言数": len(快["缓"])})

        基指纹 = 梦指纹(有梦)
        续 = 记忆账(有梦根)
        快照一致 = 梦指纹(续) == 基指纹
        记("D14 快照重开不重演、不重复加 W，身份与现权一致",
           续.状态()["重放行数"] == 0 and 快照一致
           and 续.投影("太阳种子")["梦链"][0]["W_mem现值"] == p["梦链"][0]["W_mem现值"],
           {"重放行数": 续.状态()["重放行数"], "W对数": len(权指纹(续))})

        复制账(有梦根, 全量根)
        全 = 记忆账(全量根)
        记("D15 无快照全量重放复现同一择伴、局部情景、ΔW_mem 与读数",
           全.状态()["重放行数"] == 全.已写行数 and 梦指纹(全) == 基指纹
           and 全.读W("太阳种子", 边差分尺=None)["权"] == 后读["权"],
           {"重放行数": 全.状态()["重放行数"], "读W": 全.读W("太阳种子", 边差分尺=None)["权"]})

        复制账(有梦根, 旧照根, 带快照=True, 去演绎版=True)
        旧 = 记忆账(旧照根)
        记("D16 缺演绎版旧快照退回全量重放，不拿旧账冒充新权重",
           旧.状态()["重放行数"] == 旧.已写行数 and 梦指纹(旧) == 基指纹,
           {"重放行数": 旧.状态()["重放行数"], "日志行数": 旧.已写行数})

        # 只改独立重开实例，核对投影确实读现权；不写回实验账或快照。
        一 = next(a for a in 续.宿主.缓 if a.源 == "梦" and 续.宿主.事件ID(a) == 候选[0]["event_id"])
        续.宿主.衰减(一, 0.5)
        p衰 = 续.投影("太阳种子")
        续.宿主.退账(一)
        续.宿主.缓.remove(一)
        p失 = 续.投影("太阳种子")
        记("D17 衰减与失活后投影读现值，不回填静态弱权",
           p衰["梦链"][0]["weak_weights"][0] == 0.1275
           and p衰["梦链"][0]["generated_weak_weights"][0] == 0.255
           and p失["梦链"][0]["weak_weights"][0] == 0.0
           and p失["梦链"][0]["weak_live"][0] is False,
           {"衰减后": p衰["梦链"][0]["weak_weights"],
            "失活后": p失["梦链"][0]["weak_weights"],
            "生成时旧值": p失["梦链"][0]["generated_weak_weights"]})

        证据.update({"工作批": 工作批(), "太阳": 有梦.太阳(), "梦": 有梦.梦境(),
                     "读W对照": {"入睡前": 前读, "有梦睡后": 后读, "无梦睡后": 无后读},
                     "原始W对增量": 原对增量, "投影": p,
                     "重放": {"快照一致": 快照一致, "全量一致": 梦指纹(全) == 基指纹,
                               "旧快照回退": 旧.状态()["重放行数"] == 旧.已写行数}})
    finally:
        for 根 in (有梦根, 无梦根, 全量根, 旧照根):
            shutil.rmtree(根, ignore_errors=True)


def 无合格伙伴():
    根 = tempfile.mkdtemp(prefix="eva_no_partner_")
    try:
        批 = [工作批()[0], 工作批()[4], 工作批()[5], 工作批()[6]]
        z, 前W, _ = 建账(根, True, 批)
        梦 = z.梦境()[0]
        记("S1 没有同权同类同向伙伴就停梦，不随机换类凑链",
           梦["推演步数"] == 0 and not 梦["推演候选"] and not 梦["W_mem账"]
           and 梦["择伴账"][0]["选中_id"] is None
           and 梦["休息"]["停止原因"] == "没有同权同类且符合情感期望的当前活伙伴，主动停梦"
           and 权指纹(z) == 前W and not any(a.源 == "梦" for a in z.宿主.缓),
           {"停止": 梦["休息"]["停止原因"], "排除": 梦["择伴账"][0]["排除"]})
    finally:
        shutil.rmtree(根, ignore_errors=True)


def 负向与单条类():
    根 = tempfile.mkdtemp(prefix="eva_negative_dream_")
    类根 = tempfile.mkdtemp(prefix="eva_event_class_")
    try:
        批 = [
            {"文": "失落种子", "题": "负种", "极": -1, "源": "真人", "权": 1.0,
             "事件类": "伤情", "维": {"暗": 1.0, "情": -0.5}},
            {"文": "失落伙伴", "题": "负伙", "极": -1, "源": "真人", "权": 1.0,
             "事件类": "伤情", "维": {"暗": 0.8}},
            {"文": "快乐伙伴", "题": "正伙", "极": 1, "源": "真人", "权": 1.0,
             "事件类": "伤情", "维": {"暗": 0.7}},
        ]
        z, _, _ = 建账(根, True, 批)
        梦 = z.梦境()[0]
        记("S2 负向情感期望实际选择负极伙伴并生成负向弱权事件",
           梦["情感期望"]["期望极"] == -1 and 梦["情感期望"]["方向"] == "负向复现"
           and 梦["择伴账"][0]["选中文"] == "失落伙伴"
           and 梦["推演候选"][0]["极"] == -1
           and "负向复现" in 梦["generated_questions"][0]
           and any(x["文"] == "快乐伙伴" and not x["同向"] for x in 梦["择伴账"][0]["排除"]),
           {"期望": 梦["情感期望"], "问题": 梦["generated_questions"]})

        c = 记忆账(类根)
        c.入流("同文不同类", 题="类签名", 权=1.0, 事件类="甲")
        c.入流("同文不同类", 题="类签名", 权=1.0, 事件类="乙")
        ids = [c.宿主.事件ID(a) for a in c.宿主.缓]
        行 = [json.loads(x) for x in open(c.日志, encoding="utf-8") if x.strip()]
        记("S3 单条入流与日志把事件类纳入身份，异类不再被重复调用吞掉",
           len(ids) == 2 and len(set(ids)) == 2
           and [x.get("事件类") for x in 行] == ["甲", "乙"]
           and c.已问("同文不同类", 题="类签名", 事件类="甲")
           and c.已问("同文不同类", 题="类签名", 事件类="乙"),
           {"事件ID": ids, "日志类": [x.get("事件类") for x in 行]})
    finally:
        shutil.rmtree(根, ignore_errors=True)
        shutil.rmtree(类根, ignore_errors=True)


def main():
    主对照()
    无合格伙伴()
    负向与单条类()
    过 = sum(1 for x in 结果 if x["过"])
    汇总 = {"合计": len(结果), "通过": 过, "未过": len(结果) - 过,
            "主判据": "实际当前权／类选择、局部定向演绎、非零 ΔW_mem、后续读W／投影变化及重放一致"}
    print("\n合计 通过 %d / 未过 %d" % (过, len(结果) - 过))
    with open(os.path.join(BASE, "太阳同权同类情感演绎_实测证据.json"), "w", encoding="utf-8") as f:
        json.dump({"汇总": 汇总, "结果": 结果, "证据": 证据}, f, ensure_ascii=False, indent=2)
    return 0 if 过 == len(结果) else 1


if __name__ == "__main__":
    sys.exit(main())
