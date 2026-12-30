# -*- coding: utf-8 -*-
"""醒后址箱：乱序字词→地址→网络中心→原事件链；直达、可重放、旧址可忘。"""
import json
import os
import shutil
import sys
import tempfile
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import _验收_太阳同权同类情感演绎 as 夹具

结果 = []
证据 = {}


def 记(名, ok, 实测=None):
    结果.append({"项": 名, "过": bool(ok), "实测": 实测})
    print(("[通过] " if ok else "[未过] ") + 名 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False)), flush=True)


def 权指纹(z):
    return {k: float(v.权) for k, v in z.宿主.W.items()}


def 投影指纹(p):
    return {"原记忆": p.get("原记忆"), "梦链": p.get("梦链"),
            "命中地址": p.get("命中地址"), "网络中心": p.get("网络中心"),
            "搜索路径": p.get("搜索路径"), "连续": p.get("连续")}


def 复制日志(源, 目):
    os.makedirs(os.path.join(目, "场域编程"), exist_ok=True)
    shutil.copyfile(os.path.join(源, "场域编程", "记忆账.jsonl"),
                    os.path.join(目, "场域编程", "记忆账.jsonl"))


def main():
    根 = tempfile.mkdtemp(prefix="eva_awake_addr_")
    全量根 = tempfile.mkdtemp(prefix="eva_awake_addr_full_")
    try:
        z, _, _ = 夹具.建账(根, True)
        记("A1 睡中尚未把旧址箱摆进醒后工作区", not z.醒后址箱()["在场"])
        while int(z.宿主.机.睡):
            z.睡拍()
        z._写快照()
        箱 = z.醒后址箱()
        记("A2 完全醒后形成乱序字词址箱与太阳网络中心",
           int(z.宿主.机.睡) == 0 and 箱["在场"] and 箱["词数"] == 20
           and 箱["地址数"] == 1 and 箱["词序"] != sorted(箱["词序"])
           and len(箱["词序"]) == len(set(箱["词序"])),
           {"拍": int(z.宿主.机.拍), "词数": 箱["词数"], "地址数": 箱["地址数"],
            "词序": 箱["词序"]})
        址文 = json.dumps(箱["址"], ensure_ascii=False)
        记("A3 地址只存 ID／链／Trace，不复制梦全文",
           "太阳种子" not in 址文 and "合格伙伴甲" not in 址文
           and all("文" not in x for x in 箱["址"].values())
           and all(x.get("truth") == "UNKNOWN" for x in 箱["址"].values()),
           {"地址": list(箱["址"])})

        问们 = ["太阳", "种子", "伙伴", "子", "甲"]
        投 = {}
        for 问 in 问们:
            p = z.投影(问)
            投[问] = p
            记("A4 词段／单字经地址直达同一网络中心：" + 问,
               p["址箱在场"] and p["址箱命中"] and p["命中"] and p["连续"]
               and len(p["命中地址"]) == 1 and len(p["网络中心"]) == 1
               and [x["文"] for x in p["原记忆"]] == ["太阳种子", "合格伙伴甲", "合格伙伴乙", "合格伙伴丙"]
               and p["全库扫描数"] == 0 and p["普通联想扫描数"] == 0,
               {"地址": p["命中地址"], "中心": p["网络中心"], "址格触达": p["扫描数"],
                "原记忆": [x["文"] for x in p["原记忆"]]})
        记("A5 单字只读对应址格，不遍历址箱或记忆全库",
           投["子"]["址箱词读取"] == 1 and 投["子"]["扫描数"] == 1
           and 投["子"]["扫描数"] < 箱["词数"],
           {"词读取": 投["子"]["址箱词读取"], "址格触达": 投["子"]["扫描数"],
            "址箱词数": 箱["词数"]})
        for 问 in ["异类事件", "工作"]:
            p = z.投影(问)
            记("A6 非链上词／纯事件类不占地址：" + 问,
               not p["命中"] and not p["址箱命中"] and p["全库扫描数"] == 0)

        基 = {"箱": 箱, "W": 权指纹(z), "梦": z.梦境()}
        续 = 夹具.记忆账(根)
        记("A7 快照重开恢复同一乱序、地址和 W，不重复造箱",
           续.状态()["重放行数"] == 0 and 续.醒后址箱() == 箱 and 权指纹(续) == 基["W"]
           and 投影指纹(续.投影("子")) == 投影指纹(投["子"]),
           {"重放行数": 续.状态()["重放行数"], "词数": 续.状态()["址箱词数"]})
        复制日志(根, 全量根)
        全 = 夹具.记忆账(全量根)
        记("A8 无快照全量重放复现同一址箱与直达结果",
           全.状态()["重放行数"] == 全.已写行数 and 全.醒后址箱() == 箱
           and 权指纹(全) == 基["W"] and 投影指纹(全.投影("子")) == 投影指纹(投["子"]),
           {"重放行数": 全.状态()["重放行数"], "日志行数": 全.已写行数})

        一 = next(a for a in 续.宿主.缓 if a.源 == "梦")
        续.宿主.衰减(一, 0.5)
        p衰 = 续.投影("子")
        记("A9 址箱直达后仍读当前活 W_mem，不拿旧弱权冒充现值",
           p衰["梦链"][0]["weak_weights"][0] == 0.1275
           and p衰["梦链"][0]["generated_weak_weights"][0] == 0.255,
           {"现权": p衰["梦链"][0]["weak_weights"]})

        # 真实公开问答走同一醒后址箱；只跑一拍，不用模拟返回代替。
        os.environ["XIAOMOXING_DATA"] = 根
        import 接口总线服务 as s
        st = time.time()
        r, code = s.chat_query("子", 模式="手动", 允许全扫=False, 差分尺=None)
        秒 = time.time() - st
        知 = r.get("知识命中") or []
        组 = (r.get("投影") or {}).get("答案组成") or {}
        记("A10 单字触发后自由展开关联，并列式与当前浮点权参加组答",
           code == 200 and r.get("答源") == "址箱展开" and r.get("答", "").startswith("太阳种子")
           and (r.get("投影") or {}).get("址箱命中") is True
           and (r.get("投影") or {}).get("网络中心") == 投["子"]["网络中心"]
           and len(知) == 2 and 知[0].get("event_id") == 投["子"]["网络中心"][0]
           and len((r.get("投影") or {}).get("自由关联展开", {}).get("关联事件") or []) == 1
           and (r.get("投影") or {}).get("自由关联展开", {}).get("停止") == "answer_found"
           and 知[0].get("原处展开", {}).get("并列数", 0) >= 1
           and bool(知[0].get("原处展开", {}).get("分解维"))
           and 组.get("参加") is True and len(组.get("组合权") or []) == 2
           and len(组.get("当前浮点权") or []) == 2
           and "合格伙伴甲" in r.get("答", "") and "合格伙伴丙" in r.get("答", "")
           and [x.get("文") for x in (r.get("记忆命中") or [])] == ["太阳种子", "合格伙伴甲", "合格伙伴乙", "合格伙伴丙"]
           and (r.get("联想痕") or {}).get("扫描数") == 0 and r.get("全扫执行") is False,
           {"秒": round(秒, 3), "答源": r.get("答源"), "答": r.get("答"),
            "地址": (r.get("投影") or {}).get("命中地址"),
            "展开": 知[0].get("原处展开") if 知 else None, "答案组成": 组})

        # 同一址箱、同一套记忆，只换触发词，激活节点和答案必须随之改变。
        r甲, code甲 = s.chat_query("甲", 模式="手动", 允许全扫=False, 差分尺=None)
        知甲 = r甲.get("知识命中") or []
        记("A11 只换触发词，直接种子与自由组答顺序随之改变",
           code甲 == 200 and r甲.get("答源") == "址箱展开" and r甲.get("答", "").startswith("合格伙伴甲")
           and len(知甲) == 2 and 知甲[0].get("event_id") != 知[0].get("event_id")
           and (r甲.get("投影") or {}).get("自由关联展开", {}).get("停止") == "answer_found"
           and (r甲.get("投影") or {}).get("自由关联展开", {}).get("直接事件") == [知甲[0].get("event_id")]
           and (r甲.get("投影") or {}).get("答案组成", {}).get("参加") is True
           and all(x.get("可答") for x in 知甲)
           and r甲.get("答") != r.get("答") and r甲.get("全扫执行") is False,
           {"问": "甲", "答": r甲.get("答"), "event_id": [x.get("event_id") for x in 知甲],
            "前问": "子", "前答": r.get("答")})

        # 多节点同时被“伙伴”激活时，也都须实际进入既有向量组合，而非只留一个展示字段。
        r伙, code伙 = s.chat_query("伙伴", 模式="手动", 允许全扫=False, 差分尺=None)
        知伙 = r伙.get("知识命中") or []
        权伙 = (r伙.get("投影") or {}).get("答案组成", {}).get("组合权") or []
        记("A12 多个种子自由展开同一关联网，连续问答不重复吃进自产答",
           code伙 == 200 and r伙.get("答源") == "址箱展开" and len(知伙) == 4
           and len((r伙.get("投影") or {}).get("自由关联展开", {}).get("直接事件") or []) == 3
           and (r伙.get("投影") or {}).get("自由关联展开", {}).get("停止") == "answer_found"
           and len(权伙) == 4 and all(x.get("原处展开", {}).get("分解维") for x in 知伙)
           and all(x.get("可答") for x in 知伙)
           and all(x in r伙.get("答", "") for x in ("合格伙伴甲", "合格伙伴乙", "合格伙伴丙"))
           and r伙.get("全扫执行") is False,
           {"答": r伙.get("答"), "组合权": 权伙,
            "event_id": [x.get("event_id") for x in 知伙]})

        # 下一场没有新梦的睡眠：醒来时当前址箱为空，旧址不能借梦倒排复活。
        账 = s._记账()
        账.宿主.机.睡 = 1
        while int(账.宿主.机.睡):
            账.睡拍()
        新箱 = 账.醒后址箱()
        p忘 = 账.投影("子")
        记("A13 下一场无新梦醒来重建空工作区，旧址随醒退场",
           新箱["在场"] and 新箱["地址数"] == 0 and 新箱["词数"] == 0
           and not p忘["命中"] and not p忘["址箱命中"] and p忘["全库扫描数"] == 0,
           {"新箱词数": 新箱["词数"], "旧词再命中": p忘["命中"]})

        证据.update({"醒后址箱": 箱, "直接投影": {k: 投影指纹(v) for k, v in 投.items()},
                     "快照重放": 续.状态(), "全量重放": 全.状态(),
                     "公开问答": {"code": code, "答源": r.get("答源"), "答": r.get("答"),
                                   "知识命中": r.get("知识命中"), "投影": r.get("投影"), "耗时秒": 秒},
                     "触发词反事实": {"code": code甲, "答源": r甲.get("答源"), "答": r甲.get("答"),
                                     "知识命中": r甲.get("知识命中"), "投影": r甲.get("投影")},
                     "多节点答案组合": {"code": code伙, "答源": r伙.get("答源"), "答": r伙.get("答"),
                                     "知识命中": r伙.get("知识命中"), "投影": r伙.get("投影")},
                     "下一场醒后": {"址箱": 新箱, "旧词命中": p忘["命中"]}})
    finally:
        shutil.rmtree(根, ignore_errors=True)
        shutil.rmtree(全量根, ignore_errors=True)
    过 = sum(1 for x in 结果 if x["过"])
    汇总 = {"合计": len(结果), "通过": 过, "未过": len(结果) - 过,
            "口径": "字词触发址箱→原活事件分解与并列式展开→既有裁答和组合；不拼整条原链"}
    print("\n合计 通过 %d / 未过 %d" % (过, len(结果) - 过), flush=True)
    with open(os.path.join(BASE, "醒后址箱_实测证据.json"), "w", encoding="utf-8") as f:
        json.dump({"汇总": 汇总, "结果": 结果, "证据": 证据}, f, ensure_ascii=False, indent=2)
    return 0 if 过 == len(结果) else 1


if __name__ == "__main__":
    sys.exit(main())
