# -*- coding: utf-8 -*-
"""址箱自由展开与排列答案反事实：关联、当前浮点权、组合、排列都必须因果进答。"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)


def 子(根, 模式):
    os.environ["XIAOMOXING_DATA"] = 根
    import 接口总线服务 as s

    def 首关联():
        z = s._记账()
        p = z.投影("子")
        种子 = [x for x in p.get("原记忆", []) if x.get("直接命中")]
        展开 = s.自由展开址箱(z, 种子, 问="子")
        h = next(x for x in 展开 if x.get("址箱关联展开") and x.get("可答"))
        a = next(a for a in z.取断言(h.get("文"))
                 if z.宿主.事件ID(a) == h.get("event_id"))
        return z, h, a

    if 模式 == "拆组合":
        s.组合维 = lambda 问维, 候维们: ({}, [])
    elif 模式 == "拆排列":
        s.排列答 = lambda 命中, 组合权, 组合: ("", [])
    elif 模式 == "拆关联":
        原展开 = s.自由展开址箱
        def 只留直接(账, 种子, 问=""):
            return [h for h in 原展开(账, 种子, 问=问) if h.get("址箱直接命中")]
        s.自由展开址箱 = 只留直接
    elif 模式 == "改组合权":
        原组合 = s.组合维
        def 改权(问维, 候维们):
            维, 权 = 原组合(问维, 候维们)
            if len(权) >= 2:
                小 = 0.01
                权 = ([dict(x, 权重=小) for x in 权[:-1]]
                      + [dict(权[-1], 权重=1.0 - 小 * (len(权) - 1))])
            return 维, 权
        s.组合维 = 改权
    elif 模式 == "改当前权":
        z, _, 目标 = 首关联()
        目标.权 = 0.1
        z._账版 += 1
        z._读缓存.clear()
    elif 模式 == "改并列读数":
        # 固定同一个直接种子做低层复放，不改进入口；避免把投影变化误当读数因果。
        z = s._记账()
        投影前 = z.投影("子")
        种子 = [x for x in 投影前.get("原记忆", []) if x.get("直接命中")]
        前展 = s.自由展开址箱(z, 种子, 问="子")
        前h = next(x for x in 前展 if x.get("址箱关联展开") and x.get("可答"))
        目标 = next(a for a in z.取断言(前h["文"]) if z.宿主.事件ID(a) == 前h["event_id"])
        原维 = copy.deepcopy(getattr(目标, "维", None) or {})
        前组合 = s.组合维({k: float(v) for h in 前展 if h.get("址箱直接命中")
                           for k, v in (h.get("自身维") or {}).items()},
                          [h.get("展开维") or {} for h in 前展])
        前权 = next(x["权重"] for h, x in zip(前展, 前组合[1]) if h["event_id"] == 前h["event_id"])
        目标.维 = {"亮": 0.05}
        z._账版 += 1
        z._读缓存.clear()
        后展 = s.自由展开址箱(z, 种子, 问="子")
        后痕 = getattr(后展, "痕迹", {})
        读数反例 = {"event_id": 前h["event_id"], "文": 前h["文"],
                    "前读数": 前h["到达并列读数"], "改后目标维": {"亮": 0.05},
                    "前组合权": 前权, "前成答事件": getattr(前展, "痕迹", {}).get("成答事件"),
                    "后成答事件": 后痕.get("成答事件"),
                    "后目标仍展开": any(x.get("event_id") == 前h["event_id"] for x in 后展),
                    "后展开文": [x.get("文") for x in 后展], "后停止": 后痕}
        目标.维 = 原维
        z._账版 += 1
        z._读缓存.clear()
    elif 模式 == "新增关联":
        z = s._记账()
        z.入流并列式("太阳新感知", [{"文": "太阳种子旁的新感官", "题": "新感官事件",
                                    "维": {"空间": 0.37}, "权": 0.42,
                                    "源": "真人", "事件类": "工作"}], 源="真人")
    elif 模式 == "改候选整句":
        原展开 = s.自由展开址箱
        def 换整句(账, 种子, 问=""):
            出 = 原展开(账, 种子, 问=问)
            for h in 出:
                h["句"] = "固定句禁入:" + str(h.get("event_id") or "")
            return 出
        s.自由展开址箱 = 换整句
    r, code = s.chat_query("子", 模式="手动", 允许全扫=False, 差分尺=None)
    投 = r.get("投影") or {}
    组成 = 投.get("答案组成") or {}
    暂维残留 = []
    try:
        for a in s._记账().宿主.缓:
            for k in (getattr(a, "维", None) or {}):
                if str(k).startswith("并列式:"):
                    暂维残留.append(str(k))
    except Exception:
        暂维残留 = ["读取失败"]
    return {"code": code, "答": r.get("答"), "答源": r.get("答源"),
            "排列": 组成.get("排列") or [], "组合权": 组成.get("组合权") or [],
            "当前浮点权": 组成.get("当前浮点权") or [],
            "可达种子": 组成.get("可达种子") or [],
            "自由关联展开": 投.get("自由关联展开") or {},
            "知识命中": [{"event_id": h.get("event_id"), "句": h.get("句"),
                          "直接": h.get("址箱直接命中"), "关联": h.get("址箱关联展开"),
                          "当前浮点权": h.get("当前浮点权"),
                          "到达并列读数": h.get("到达并列读数"),
                          "并列数": (h.get("原处展开") or {}).get("并列数"),
                          "展开维数": len(h.get("展开维") or {})}
                         for h in (r.get("知识命中") or [])],
            "暂维残留": 暂维残留, "全扫执行": r.get("全扫执行"),
            "新增事件在账": any(a.文 == "太阳种子旁的新感官" for a in s._记账().宿主.缓),
            "读数反例": (读数反例 if 模式 == "改并列读数" else {})}


def main():
    import _验收_太阳同权同类情感演绎 as 夹具
    根 = tempfile.mkdtemp(prefix="eva_permutation_base_")
    工 = tempfile.mkdtemp(prefix="eva_permutation_cases_")
    try:
        z, _, _ = 夹具.建账(根, True)
        while int(z.宿主.机.睡):
            z.睡拍()
        z._写快照()
        出 = {}
        for 模式 in ("基线", "拆组合", "拆排列", "改组合权", "拆关联", "改当前权", "改并列读数", "新增关联", "改候选整句"):
            子根 = os.path.join(工, 模式)
            夹具.复制账(根, 子根, 带快照=True)
            p = subprocess.run([sys.executable, os.path.abspath(__file__), "--子", 子根, 模式],
                               cwd=BASE, capture_output=True, text=True, timeout=120)
            if p.returncode:
                raise RuntimeError(模式 + " 子进程失败：" + p.stderr[-1000:])
            出[模式] = json.loads(p.stdout.strip().splitlines()[-1])
        基 = 出["基线"]
        结果 = []
        def 记(名, ok, 实测=None):
            结果.append({"项": 名, "过": bool(ok), "实测": 实测})
            print(("[通过] " if ok else "[未过] ") + 名 +
                  ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False)), flush=True)
        记("G1 一个直接事件自由展开关联；每条并列式现场成维并进入排列",
           基["code"] == 200 and 基["答源"] == "址箱展开"
           and len(基["自由关联展开"].get("直接事件") or []) == 1
           and len(基["自由关联展开"].get("关联事件") or []) >= 1
           and 基["自由关联展开"].get("停止") == "answer_found"
           and len(基["知识命中"]) < int(基["自由关联展开"].get("账内文数") or 0)
           and len({x.get("并列式") for x in 基["排列"]}) == len(基["排列"])
           and {x["event_id"] for x in 基["知识命中"]} <=
               {eid for x in 基["排列"] for eid in (x.get("子事件") or [])}
           and all(any(k.startswith("并列式:") for k in x.get("维贡献") or {}) for x in 基["排列"])
           and all((x.get("关联") and int(x.get("展开维数") or 0) >= 2) or x.get("直接")
                   for x in 基["知识命中"])
           and 基["全扫执行"] is False,
           {"答": 基["答"], "自由关联展开": 基["自由关联展开"], "组合权": 基["组合权"]})
        记("G2 拆掉组合，答案必须改变且不得拼命中句充答",
           出["拆组合"]["答"] != 基["答"] and 出["拆组合"]["答源"] == "冲突"
           and not 出["拆组合"]["排列"], 出["拆组合"])
        记("G3 拆掉排列，答案必须改变且不得拼命中句充答",
           出["拆排列"]["答"] != 基["答"] and 出["拆排列"]["答源"] == "冲突"
           and not 出["拆排列"]["排列"], 出["拆排列"])
        记("G4 只改组合权，答案顺序随之改变",
           出["改组合权"]["答"] != 基["答"]
           and 出["改组合权"]["排列"][0]["event_id"] == 基["知识命中"][-1]["event_id"]
           and 出["改组合权"]["排列"][0]["组合权"] > 0.9,
           {"基线答": 基["答"], "改权答": 出["改组合权"]["答"]})
        记("G5 拆掉关联展开，关联事件和答案必须一起改变",
           出["拆关联"]["答"] != 基["答"]
           and not 出["拆关联"]["自由关联展开"].get("关联事件")
           and len(出["拆关联"]["排列"]) == 1
           and 出["拆关联"]["全扫执行"] is False,
           {"基线答": 基["答"], "拆关联答": 出["拆关联"]["答"]})
        目标 = next(x for x in 基["知识命中"] if x.get("关联"))
        甲id = 目标["event_id"]  # 成答即停后，只改本轮实际入选的首个关联，不点名未展开事件。
        def 权中(运行, eid):
            return next(x["组合权"] for x in 运行["排列"] if x["event_id"] == eid)
        记("G6 只改一个关联事件的当前浮点权，它的组合权和答案顺序随之改变",
           出["改当前权"]["答"] != 基["答"]
           and next(x["当前浮点权"] for x in 出["改当前权"]["知识命中"]
                    if x["event_id"] == 甲id) == 0.1
           and 权中(出["改当前权"], 甲id) < 权中(基, 甲id),
           {"甲基线组合权": 权中(基, 甲id), "甲改当前权后": 权中(出["改当前权"], 甲id),
            "基线答": 基["答"], "改后答": 出["改当前权"]["答"]})
        记("G7 新关联不注册维表也成为首个成答事件，随后立即停止",
           出["新增关联"]["新增事件在账"]
           and "太阳种子旁的新感官" in 出["新增关联"]["答"]
           and any(x["句"] == "太阳种子旁的新感官" and x["关联"]
                   and x["当前浮点权"] == 0.42 and x["并列数"] == 1
                   for x in 出["新增关联"]["知识命中"])
           and 出["新增关联"]["自由关联展开"].get("停止") == "answer_found"
           and len(出["新增关联"]["知识命中"]) == len(基["知识命中"]),
           {"基线条数": len(基["排列"]), "新增后条数": len(出["新增关联"]["排列"]),
            "新事件": [x for x in 出["新增关联"]["知识命中"] if x["句"] == "太阳种子旁的新感官"],
            "停止": 出["新增关联"]["自由关联展开"]})
        记("G8 答案结束后，当场并列维不写入记忆账",
           all(not x["暂维残留"] for x in 出.values()),
           {k: v["暂维残留"] for k, v in 出.items()})
        记("G9 替换全部候选整句，答案不得随之改变或混入固定句",
           出["改候选整句"]["答"] == 基["答"]
           and "固定句禁入" not in 出["改候选整句"]["答"]
           and len(出["改候选整句"]["排列"]) == len(基["排列"]),
           {"基线答": 基["答"], "替换整句后答": 出["改候选整句"]["答"]})
        读数反例 = 出["改并列读数"]["读数反例"]
        记("G10 固定同一种子，只改关联读数，成答路径随之改变",
           读数反例.get("前成答事件") == 读数反例.get("event_id")
           and 读数反例.get("后成答事件") != 读数反例.get("event_id")
           and not 读数反例.get("后目标仍展开"),
           读数反例)
        过 = sum(1 for x in 结果 if x["过"])
        汇总 = {"合计": len(结果), "通过": 过, "未过": len(结果) - 过,
                "口径": "关联自由递归、当前浮点权、组合和排列必须因果影响答案；当场并列维散场"}
        print("\n合计 通过 %d / 未过 %d" % (过, len(结果) - 过), flush=True)
        with open(os.path.join(BASE, "址箱排列答案_实测证据.json"), "w", encoding="utf-8") as f:
            json.dump({"汇总": 汇总, "结果": 结果, "证据": 出}, f, ensure_ascii=False, indent=2)
        return 0 if 过 == len(结果) else 1
    finally:
        shutil.rmtree(根, ignore_errors=True)
        shutil.rmtree(工, ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--子":
        print(json.dumps(子(sys.argv[2], sys.argv[3]), ensure_ascii=False))
        sys.exit(0)
    sys.exit(main())
