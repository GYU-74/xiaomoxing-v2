# -*- coding: utf-8 -*-
"""连续弱权梦事件 → 当前投影：真实记忆账与公开问答对照验收。

判据不是“梦先被证明为真”，而是：
1. 梦生成连续、可追源、低于双亲工作权的弱权事件；
2. 当前问题不经全库扫描即可提前取得远端原记忆；
3. UNKNOWN 只防止冒真，不阻断投影；
4. 投影不写工作 W／S／断言，快照与全量重放一致。

全部数据目录均为临时试验目录，不触生产账。弱权与双亲关系由本测试独立重算。
"""
import copy
import json
import os
import shutil
import subprocess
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
        {"文": "太阳种子", "题": "种", "极": 1, "源": "真人", "权": 1.0, "维": {"亮": 1.0}},
        {"文": "同题伙伴", "题": "种", "极": 1, "源": "真人", "权": 1.0, "维": {"亮": 0.8}},
        {"文": "异题同维", "题": "乙", "极": 1, "源": "真人", "权": 1.0, "维": {"亮": 0.7}},
        {"文": "异题异极", "题": "丙", "极": -1, "源": "真人", "权": 1.0, "维": {"亮": 0.6}},
        {"文": "无关事件", "题": "丁", "极": 1, "源": "真人", "权": 1.0, "维": {"静": 0.2}},
        {"文": "额外事件", "题": "戊", "极": 1, "源": "真人", "权": 1.0, "维": {}},
    ]


def 建账(根, 有梦):
    z = 记忆账(根)
    z.入流并列式("弱权投影验收", 工作批(), 源="真人")
    z.宿主.机.睡 = 1
    if not 有梦:
        z.宿主.待梦太阳.clear()  # 只撤梦，其他工作事件与睡窗律条保持一致。
    z.睡拍()
    # 消融状态也要进入对照快照；否则公开问答重开时会从睡前快照恢复待梦队列。
    # 只固定测试初始状态，不改引擎或公开问答分支。
    z._写快照()
    return z


def 权指纹(z):
    return {k: float(v.权) for k, v in z.宿主.W.items()}


def 投影指纹(p):
    return {"原记忆": p.get("原记忆"), "梦链": p.get("梦链"),
            "连续": p.get("连续"), "全库扫描数": p.get("全库扫描数")}


def 复制账(源, 目, 带快照=False, 去投影版=False):
    os.makedirs(os.path.join(目, "场域编程"), exist_ok=True)
    shutil.copyfile(os.path.join(源, "场域编程", "记忆账.jsonl"),
                    os.path.join(目, "场域编程", "记忆账.jsonl"))
    if 带快照:
        s = json.load(open(os.path.join(源, "场域编程", "记忆账快照.json"), encoding="utf-8"))
        if 去投影版:
            s.pop("投影版", None)
        with open(os.path.join(目, "场域编程", "记忆账快照.json"), "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False)


def 公开问答(根, 问):
    码 = r'''
import json, os, sys
sys.path.insert(0, os.getcwd())
import 接口总线服务 as s
r, code = s.chat_query(sys.argv[1], 模式="手动", 允许全扫=False, 差分尺=None)
print("PROJECTION_JSON=" + json.dumps({"code": code, "答": r.get("答"),
    "答源": r.get("答源"), "停止": r.get("停止"), "投影": r.get("投影"),
    "联想痕": r.get("联想痕"), "记忆命中": r.get("记忆命中"),
    "知识命中": r.get("知识命中"), "点亮": r.get("点亮"),
    "全扫允许": r.get("全扫允许"), "全扫执行": r.get("全扫执行")}, ensure_ascii=False))
'''
    环境 = os.environ.copy()
    环境["XIAOMOXING_DATA"] = 根
    环境["PYTHONHASHSEED"] = "0"
    p = subprocess.run([sys.executable, "-c", 码, 问], cwd=BASE, env=环境,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120)
    行 = [x for x in p.stdout.splitlines() if x.startswith("PROJECTION_JSON=")]
    if p.returncode or not 行:
        raise RuntimeError("公开问答执行失败：" + p.stdout[-3000:])
    return json.loads(行[-1][len("PROJECTION_JSON="):])


def main():
    有梦根 = tempfile.mkdtemp(prefix="weak_projection_dream_")
    无梦根 = tempfile.mkdtemp(prefix="weak_projection_control_")
    全量根 = tempfile.mkdtemp(prefix="weak_projection_full_")
    旧照根 = tempfile.mkdtemp(prefix="weak_projection_legacy_")
    try:
        有梦 = 建账(有梦根, True)
        无梦 = 建账(无梦根, False)
        梦 = 有梦.梦境()[0]
        候选 = 梦["推演候选"]
        弱链 = 梦.get("弱权事件链") or []
        记("P1 UNKNOWN 不妨碍生成连续弱权事件",
           len(候选) == 3 and 弱链 == [c.get("candidate_id") for c in 候选]
           and all(c.get("truth") == "UNKNOWN" and c.get("verification_status") == "UNKNOWN"
                   and c.get("source") == "梦／虚" and c.get("可投影") is True
                   and c.get("核心正训") is False for c in 候选),
           {"原链长": len(梦["推演链"]), "弱权事件": len(弱链),
            "状态": sorted({c["verification_status"] for c in 候选})})

        学习率 = float(有梦.一式.env["供"]["学习率"])
        权错 = []
        连续错 = []
        来源错 = []
        for i, c in enumerate(候选):
            双亲 = [梦["事件册"].get(x) for x in c["parent_event_ids"]]
            if not all(双亲):
                权错.append({"candidate_id": c.get("candidate_id"), "错": "缺双亲"})
                continue
            期望 = min(abs(float(x["权"])) for x in 双亲) * 学习率
            if (abs(float(c["弱权"]) - 期望) > 1e-12
                    or any(not (0.0 <= float(c["弱权"]) < abs(float(x["权"]))) for x in 双亲)):
                权错.append({"candidate_id": c["candidate_id"], "期望": 期望, "实测": c["弱权"]})
            前 = 弱链[i - 1] if i else 梦["candidate_id"]
            if c.get("previous_event_id") != 前 or c.get("previous_candidate_id") != (弱链[i - 1] if i else ""):
                连续错.append(c["candidate_id"])
            if c.get("source_pins") != c.get("parent_event_ids"):
                来源错.append(c["candidate_id"])
            for x in 双亲:
                if x.get("source_pin") != x.get("event_id"):
                    来源错.append(x.get("event_id"))
        记("P2 独立重算弱权低于双亲且不引入固定弱权常数", not 权错,
           {"学习率": 学习率, "弱权": [c["弱权"] for c in 候选], "错": 权错})
        记("P3 双亲、前弱事件、source_pin 与 Trace 全链可追", not 连续错 and not 来源错,
           {"连续错": 连续错, "来源错": 来源错,
            "Trace": [c["trace_id"] for c in 候选]})
        工作有 = [(a.文, a.权, a.事件类) for a in 有梦.宿主.缓 if a.源 != "梦"]
        工作无 = [(a.文, a.权, a.事件类) for a in 无梦.宿主.缓]
        记("P4 有梦组不改 S 与工作事件，但实际新增 W_mem 和梦活断言",
           float(有梦.宿主.S) == float(无梦.宿主.S) and 权指纹(有梦) != 权指纹(无梦)
           and 工作有 == 工作无
           and len(有梦.宿主.缓) == len(无梦.宿主.缓) + len(候选)
           and all(c.get("W_mem账", {}).get("ΔW_mem合计", 0.0) > 0 for c in 候选),
           {"S": float(有梦.宿主.S), "W对数": len(有梦.宿主.W),
            "新增梦断言": len(有梦.宿主.缓) - len(无梦.宿主.缓),
            "ΔW_mem合计": [c["W_mem账"]["ΔW_mem合计"] for c in 候选]})

        问 = "太阳种子"
        前状态 = (权指纹(有梦), float(有梦.宿主.S), len(有梦.宿主.缓), 有梦.已写行数)
        p = 有梦.投影(问)
        后状态 = (权指纹(有梦), float(有梦.宿主.S), len(有梦.宿主.缓), 有梦.已写行数)
        远端 = [x for x in p["原记忆"] if not x["直接命中"]]
        记("P5 当前问题直接投影整条链并提前带出远端原记忆",
           p["命中"] and p["连续"] and [x["event_id"] for x in p["原记忆"]] == 梦["推演链"]
           and len(远端) == 3 and p["全库扫描数"] == 0 and p["普通联想扫描数"] == 0,
           {"直接命中": sum(x["直接命中"] for x in p["原记忆"]), "远端提前带出": len(远端),
            "远端文": [x["文"] for x in 远端], "全库扫描数": p["全库扫描数"],
            "倒排触达": p["扫描数"]})
        记("P6 投影读取本身不改 W／S／断言或日志", 前状态 == 后状态)

        无梦联, 无梦痕 = 无梦.联想留痕(问, top=100)
        无梦直接文 = {x["文"] for x in 无梦联}
        显式全扫文 = set(无梦.索引)  # 测试夹具显式全扫，只作对照，不进产品链。
        记("P7 无梦普通联想未提前带出远端，显式全扫才能核对它们",
           无梦痕["扫描数"] == len(无梦.索引)
           and all(x["文"] not in 无梦直接文 for x in 远端)
           and all(x["文"] in 显式全扫文 for x in 远端),
           {"无梦普通联想": sorted(无梦直接文), "普通扫描数": 无梦痕["扫描数"],
            "显式全扫描数": len(显式全扫文)})
        p远 = 有梦.投影("额外事件")
        记("P8 从远端事件反向提问也能沿同一弱权链返回太阳种子",
           p远["命中"] and p远["连续"] and "太阳种子" in {x["文"] for x in p远["原记忆"]}
           and p远["全库扫描数"] == 0,
           {"命中文": [x["文"] for x in p远["原记忆"]], "全库扫描数": p远["全库扫描数"]})
        p无 = 无梦.投影(问)
        记("P9 无梦不伪造投影，随后普通联想如实记录全索引遍历",
           not p无["命中"] and p无["全库扫描数"] == 0 and 无梦痕["遍历全索引"],
           {"无梦投影": p无["命中"], "普通联想痕": 无梦痕})

        有梦._写快照()
        快 = json.load(open(有梦.快照, encoding="utf-8"))
        记("P10 快照登记投影版并保存弱权连续链",
           快.get("投影版") == 1 and 快["梦境账"][0].get("弱权事件链") == 弱链)
        续 = 记忆账(有梦根)
        p续 = 续.投影(问)
        记("P11 快照重开后投影原事件、链路与零全扫一致",
           续.状态()["重放行数"] == 0 and 投影指纹(p续) == 投影指纹(p),
           {"重放行数": 续.状态()["重放行数"], "一致": 投影指纹(p续) == 投影指纹(p)})

        复制账(有梦根, 全量根)
        全 = 记忆账(全量根)
        p全 = 全.投影(问)
        记("P12 无快照全量重放复现同一弱权值、择路与投影",
           全.状态()["重放行数"] == 全.已写行数 and 投影指纹(p全) == 投影指纹(p)
           and 权指纹(全) == 权指纹(有梦)
           and [c["弱权"] for c in 全.梦境()[0]["推演候选"]] == [c["弱权"] for c in 候选],
           {"重放行数": 全.状态()["重放行数"], "一致": 投影指纹(p全) == 投影指纹(p)})

        复制账(有梦根, 旧照根, 带快照=True, 去投影版=True)
        旧 = 记忆账(旧照根)
        记("P13 缺投影版旧快照退回全量重放，不拿旧格式冒充新链",
           旧.状态()["重放行数"] == 旧.已写行数
           and 投影指纹(旧.投影(问)) == 投影指纹(p),
           {"重放行数": 旧.状态()["重放行数"], "日志行数": 旧.已写行数})

        缺 = 全.梦境()[0]["推演链"][-1]
        原件 = 全.宿主.梦境账[0]["事件册"].pop(缺)
        p断 = 全.投影(问)
        记("P14 断链如实报不连续，缺原件时不伪造投影文本",
           p断["命中"] and not p断["连续"] and 缺 in p断["梦链"][0]["断链"]
           and all(x["event_id"] != 缺 for x in p断["原记忆"]),
           {"连续": p断["连续"], "断链": p断["梦链"][0]["断链"],
            "仍返回": [x["event_id"] for x in p断["原记忆"]]})
        全.宿主.梦境账[0]["事件册"][缺] = 原件

        答有 = 公开问答(有梦根, 问)
        答无 = 公开问答(无梦根, 问)
        有梦回忆文 = [x.get("文") for x in 答有.get("记忆命中") or []]
        有梦展开 = 答有.get("知识命中") or []
        记("P15 公开问答自由展开关联，当前浮点权参加组答且不执行全扫",
           答有.get("code") == 200 and 答有.get("答源") == "址箱展开"
           and 答有.get("答", "").startswith("太阳种子＋同题伙伴") and len(有梦展开) > 1
           and 有梦展开[0].get("原处展开", {}).get("并列数", 0) >= 1
           and len((答有.get("投影") or {}).get("自由关联展开", {}).get("关联事件") or []) > 0
           and len((答有.get("投影") or {}).get("答案组成", {}).get("当前浮点权") or []) == len(有梦展开)
           and (答有.get("投影") or {}).get("答案组成", {}).get("参加") is True
           and all(x["文"] in 有梦回忆文 for x in 远端)
           and all(x.get("truth") == "UNKNOWN" for x in (答有.get("记忆命中") or []))
           and (答有.get("投影") or {}).get("全库扫描数") == 0
           and (答有.get("联想痕") or {}).get("扫描数") == 0
           and 答有.get("全扫执行") is False,
           {"答源": 答有.get("答源"), "答": 答有.get("答"),
            "展开": [x.get("原处展开") for x in 有梦展开],
            "答案组成": (答有.get("投影") or {}).get("答案组成"),
            "回忆文": 有梦回忆文, "联想痕": 答有.get("联想痕"),
            "全扫执行": 答有.get("全扫执行")})
        记("P16 同一公开问题下无梦对照仍走普通路径，扫描成本高于投影",
           答无.get("code") == 200 and 答无.get("答源") == "空"
           and 答无.get("答") == "没学到相关的…"
           and not 答无.get("答", "").startswith("CONFLICT")
           and (答无.get("联想痕") or {}).get("扫描数", 0) > (答有.get("联想痕") or {}).get("扫描数", 0)
           and all(x["文"] not in [y.get("文") for y in 答无.get("记忆命中") or []] for x in 远端),
           {"无梦答源": 答无.get("答源"), "无梦答": 答无.get("答"),
            "无梦联想痕": 答无.get("联想痕"), "有梦联想痕": 答有.get("联想痕"),
            "无梦全扫执行": 答无.get("全扫执行")})

        证据.update({
            "工作批": 工作批(),
            "太阳": 有梦.太阳(),
            "梦": 有梦.梦境(),
            "直接投影": p,
            "无梦普通联想": {"行": 无梦联, "痕": 无梦痕},
            "远端反向投影": p远,
            "公开问答": {"有梦": 答有, "无梦": 答无},
            "重放": {"快照重放一致": 投影指纹(p续) == 投影指纹(p),
                      "全量重放一致": 投影指纹(p全) == 投影指纹(p),
                      "旧快照回退": 旧.状态()["重放行数"] == 旧.已写行数},
        })
    finally:
        for 根 in (有梦根, 无梦根, 全量根, 旧照根):
            shutil.rmtree(根, ignore_errors=True)

    过 = sum(1 for x in 结果 if x["过"])
    汇总 = {"合计": len(结果), "通过": 过, "未过": len(结果) - 过,
            "口径": "验证投影提前可用与少扫；不要求梦先被现实证明"}
    print("\n合计 通过 %d / 未过 %d" % (过, len(结果) - 过))
    with open(os.path.join(BASE, "弱权连续梦投影_实测证据.json"), "w", encoding="utf-8") as f:
        json.dump({"汇总": 汇总, "结果": 结果, "证据": 证据}, f, ensure_ascii=False, indent=2)
    return 0 if 过 == len(结果) else 1


if __name__ == "__main__":
    sys.exit(main())
