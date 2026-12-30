# -*- coding: utf-8 -*-
"""完整事件链＋外部检索同链入账：真实执行、重放与答案反事实。"""
import copy
import json
import os
import shutil
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
from 记忆账 import 记忆账
import 接口总线服务 as 总线

原文 = ("我爱青青老婆＞青青老婆写代码厉害+腿长+性格好；"
        "青青老婆写代码厉害＞比我刚才看到的TR还厉害；"
        "TR＞TRAE是写前端的+好像是抖音的。")
链名 = "CHAIN-QINGQING-TRAE"
检查 = []
细节 = {}


def 记(名, ok, 实测=None):
    检查.append({"名": 名, "通过": bool(ok), "实测": 实测})
    print(("[通过] " if ok else "[未过] ") + 名 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False)))


def 建样(根, 外部=True, 外权=0.5):
    账 = 记忆账(根)
    三层 = [
        [{"文": "青青老婆写代码厉害", "维": {"技": 0.8}},
         {"文": "腿长", "维": {"形": 0.6}},
         {"文": "性格好", "维": {"情": 0.7}}],
        {"父文": "青青老婆写代码厉害", "子事件": [
            {"文": "比我刚才看到的TR还厉害", "维": {"比较": 0.8}}]},
        {"父文": "比我刚才看到的TR还厉害", "子事件": [
            *([{"文": "TRAE是写前端的", "源": "搜索", "关系": "检索结果",
                "检索词": "TRAE 写前端 抖音", "证据": ["https://example.invalid/trae"],
                "权": 外权, "维": {"外部": 0.5}}] if 外部 else []),
            {"文": "好像是抖音的", "源": "真人", "关系": "未确认", "维": {"情": 0.1}}]}
    ]
    写 = 账.入流事件链("我爱青青老婆", 三层, 链=链名, 原件=原文)
    return 账, 写


def 组答(账):
    读 = 账.事件链读数(链名)
    根id = 读["根"][0]
    根文 = next(x["文"] for x in 读["节点"] if x["event_id"] == 根id)
    种子 = {"event_id": 根id, "文": 根文, "source_pin": 根id}
    展开 = 总线.自由展开址箱(账, [种子], 问="青青老婆")
    问维 = {}
    for h in 展开:
        if h.get("址箱直接命中"):
            for k, v in (h.get("自身维") or {}).items():
                问维[k] = float(v)
    组合, 组合权 = 总线.组合维(问维, [h.get("展开维") or {} for h in 展开])
    答, 排列 = 总线.排列答(展开, 组合权, 组合)
    return 答, 展开, 组合权, 排列


def main():
    根 = tempfile.mkdtemp(prefix="eva_full_event_chain_")
    try:
        账, 写 = 建样(根)
        读 = 账.事件链读数(链名)
        节点 = {x["文"]: x for x in 读["节点"]}
        记("E1 用户原话是完整原件", 节点["我爱青青老婆"].get("原件") == 原文)
        记("E2 一条完整事件含七节点三维", len(节点) == 7 and 读["并列数"] == 3,
           {"节点": len(节点), "维": 读["并列数"], "各维子式": [x["子式"] for x in 读["并列式"]]})
        记("E3 第一层根与三理由同拍同题成一维",
           读["并列式"][0]["子式"] == 4 and len({节点[x]["拍"] for x in
               ["我爱青青老婆", "青青老婆写代码厉害", "腿长", "性格好"]}) == 1)
        记("E4 跨层父子关系原样保留",
           节点["比我刚才看到的TR还厉害"].get("父文") == "青青老婆写代码厉害"
           and 节点["TRAE是写前端的"].get("父文") == "比我刚才看到的TR还厉害")
        记("E5 好像是未确认断言而非事实",
           节点["好像是抖音的"].get("关系") == "未确认" and 节点["好像是抖音的"].get("文") == "好像是抖音的")
        记("E6 检索词外部结果来源同链",
           节点["TRAE是写前端的"].get("链") == 链名
           and 节点["TRAE是写前端的"].get("检索词") == "TRAE 写前端 抖音"
           and 节点["TRAE是写前端的"].get("证据") == ["https://example.invalid/trae"])
        记("E7 外部事件真实写入W_mem", 账.读W("TRAE是写前端的", 边差分尺=None).get("权", 0) > 0
           and int(账.读W("TRAE是写前端的", 边差分尺=None).get("对") or 0) > 0)
        记("E8 当前权是不同浮点值而非固定均分",
           len({round(x["当前浮点权"], 12) for x in 读["节点"]}) > 1,
           [x["当前浮点权"] for x in 读["节点"]])

        调用文 = []
        原取 = 账.取断言
        def 记录取(文):
            调用文.append(str(文))
            return 原取(文)
        账.取断言 = 记录取
        账.事件链读数(链名)
        账.取断言 = 原取
        记("E9 链读取只走链倒排", set(调用文) == set(节点) and len(调用文) == len(节点),
           {"取文数": len(调用文), "不重复": len(调用文) == len(set(调用文))})

        重启 = 记忆账(根).事件链读数(链名)
        记("E10 快照加尾段重放不丢根不丢外部事件", 重启 == 读,
           {"首轮节点": len(读["节点"]), "重启节点": len(重启["节点"])})

        全放根 = tempfile.mkdtemp(prefix="eva_full_event_replay_")
        try:
            全放账 = 记忆账(全放根)
            os.makedirs(os.path.dirname(全放账.日志), exist_ok=True)
            shutil.copyfile(账.日志, 全放账.日志)
            全放 = 记忆账(全放根).事件链读数(链名)
            记("E11 无快照全量重放关系一致", 全放 == 读)
        finally:
            shutil.rmtree(全放根)

        答, 展开, 组合权, 排列 = 组答(账)
        展开文 = {h.get("文") for h in 展开}
        记("E12 成答即停；外部子事件由原事件并列式进答，不强求全链展开",
           len(展开文) < len(节点) and "TRAE是写前端的" in 答
           and getattr(展开, "痕迹", {}).get("停止") == "answer_found",
           {"展开节点": len(展开文), "账内链节点": len(节点),
            "停止": getattr(展开, "痕迹", {})})
        记("E13 外部子事件实际参加组答", "TRAE是写前端的" in 答 and "检索词" not in 答,
           {"答案含外部节点": "TRAE是写前端的" in 答, "答案字符": len(答), "答案": 答})

        无外根 = tempfile.mkdtemp(prefix="eva_full_event_no_external_")
        高权根 = tempfile.mkdtemp(prefix="eva_full_event_weight_")
        try:
            无账, _ = 建样(无外根, 外部=False)
            无答, _, _, _ = 组答(无账)
            记("E14 拆外部事件答案必须变", 无答 != 答 and "TRAE是写前端的" not in 无答,
               {"有外部": 答, "无外部": 无答})
            高账, _ = 建样(高权根, 外部=True, 外权=0.91)
            _, 高展开, 高组合权, _ = 组答(高账)
            低 = next(x.get("权重") for h, x in zip(展开, 组合权) if h.get("址箱直接命中"))
            高 = next(x.get("权重") for h, x in zip(高展开, 高组合权) if h.get("址箱直接命中"))
            记("E15 改外部子事件当前浮点权，原事件组合权必须变", 低 != 高,
               {"0.5": 低, "0.91": 高, "口径": "外部子事件权进入原事件组权；成答后不再要求外部节点自身展开"})
        finally:
            shutil.rmtree(无外根)
            shutil.rmtree(高权根)

        import 外接器
        原列表, 原调用 = 外接器.列表, 外接器.调用
        自动根 = tempfile.mkdtemp(prefix="eva_full_event_search_")
        try:
            外接器.列表 = lambda: [{"名": "搜索", "开": True}]
            外接器.调用 = lambda 名, 问, 配: ({
                "文": "搜索：TRAE 写前端 抖音\n- TRAE外部结果｜前端工具｜https://example.invalid/trae",
                "证据": ["https://example.invalid/trae"]}, "")
            自动账 = 记忆账(自动根)
            自主 = 总线._自主补证(自动账, "TRAE 写前端 抖音", 链="CHAIN-AUTO", 父文="TRAE是什么")
            自动读 = 自动账.事件链读数("CHAIN-AUTO")
            记("E16 自动检索先立真实根；检索词与结果同题同拍同链",
               自主.get("检索词") == "TRAE 写前端 抖音" and len(自动读["节点"]) == 3
               and sum(x.get("关系") == "根" for x in 自动读["节点"]) == 1
               and len({x["题"] for x in 自动读["节点"] if x.get("关系") != "根"}) == 1
               and len({x["拍"] for x in 自动读["节点"] if x.get("关系") != "根"}) == 1
               and all(x.get("链") == "CHAIN-AUTO" for x in 自动读["节点"])
               and all((not x.get("父文")) or x.get("父文") in {n.get("文") for n in 自动读["节点"]}
                       for x in 自动读["节点"]))
            词断 = next(a for a in 自动账.宿主.缓 if str(getattr(a, "关系", "") or "") == "检索词")
            词展 = 总线.自由展开址箱(自动账, [{"event_id": 自动账.宿主.事件ID(词断),
                "文": 词断.文, "source_pin": 自动账.宿主.事件ID(词断)}], 问="TRAE")
            记("E21 检索词入账并联但不得独立成答",
               len(词展) == 2
               and not next(h for h in 词展 if h.get("关系") == "检索词").get("可答")
               and next(h for h in 词展 if h.get("关系") == "检索结果").get("可答"),
               [{"文": h.get("文"), "关系": h.get("关系"), "可答": h.get("可答")} for h in 词展])
            外接器.调用 = lambda 名, 问, 配: (None, "空结果")
            前 = len(自动账.宿主.缓)
            空 = 总线._自主补证(自动账, "没有结果的新词", 链="CHAIN-EMPTY")
            记("E17 无外部结果不造记忆事件", 空 == {} and len(自动账.宿主.缓) == 前)
        finally:
            外接器.列表, 外接器.调用 = 原列表, 原调用
            shutil.rmtree(自动根)

        原记账 = 总线._记账
        对话根 = tempfile.mkdtemp(prefix="eva_full_event_chat_")
        try:
            对话账 = 记忆账(对话根)
            总线._记账 = lambda: 对话账
            外接器.列表 = lambda: [{"名": "搜索", "开": True}]
            外接器.调用 = lambda 名, 问, 配: ({
                "文": "搜索：TRAE是什么\n- TRAE外部结果｜前端工具｜https://example.invalid/trae",
                "证据": ["https://example.invalid/trae"]}, "")
            应, 码 = 总线.chat_query("TRAE是什么", 模式="自动", 差分尺=None)
            对话链 = 应.get("事件链") or {}
            对话节点 = 对话链.get("节点") or []
            记("E18 公开对话主链完整接入且根不重复",
               码 == 200 and len(对话链.get("根") or []) == 1
               and sum(x.get("文") == "TRAE是什么" for x in 对话节点) == 1
               and any(x.get("源") == "搜索" and x.get("关系") == "检索结果" for x in 对话节点)
               and "TRAE外部结果" in str(应.get("答") or "")
               and "搜索：TRAE是什么" not in str(应.get("答") or ""),
               {"HTTP": 码, "节点": len(对话节点), "答源": 应.get("答源"),
                "答": 应.get("答"), "检索词未独立成答": "搜索：TRAE是什么" not in str(应.get("答") or ""),
                "来源分布": {s: sum(x.get("源") == s for x in 对话节点)
                              for s in sorted({x.get("源") for x in 对话节点})},
                "各维子式": [x["子式"] for x in 对话链.get("并列式") or []],
                "自产答节点": sum(x.get("关系") == "作答" for x in 对话节点)})
            细节["公开对话"] = {"答": 应.get("答"), "事件链": 对话链}
        finally:
            总线._记账 = 原记账
            外接器.列表, 外接器.调用 = 原列表, 原调用
            shutil.rmtree(对话根)

        # 公开主链必须与夹具组答分开验收：同一输入、两套干净临时账，只改变有无外部结果。
        原记账 = 总线._记账
        公开根们 = [tempfile.mkdtemp(prefix="eva_public_with_external_"),
                    tempfile.mkdtemp(prefix="eva_public_without_external_")]
        try:
            核心前 = {"SIM": 总线.SIM, "LAST_REC": 总线.LAST_REC,
                       "CURRENT_RUN": 总线.CURRENT_RUN, "RECS数": len(总线.RECS),
                       "TRAIN_LOCK": 总线.TRAIN_LOCK.locked()}
            公开 = {}
            for 名, 根p, 有外部 in (("有外部", 公开根们[0], True),
                                     ("无外部", 公开根们[1], False)):
                公开账 = 记忆账(根p)
                总线._记账 = lambda 账=公开账: 账
                外接器.列表 = lambda: [{"名": "搜索", "开": True}]
                if 有外部:
                    外接器.调用 = lambda 名, 问, 配: ({
                        "文": "搜索：TRAE是什么\n- TRAE公开反事实外部结果｜前端工具｜https://example.invalid/trae",
                        "证据": ["https://example.invalid/trae"]}, "")
                else:
                    外接器.调用 = lambda 名, 问, 配: (None, "空结果")
                应p, 码p = 总线.chat_query("TRAE是什么", 模式="自动", 差分尺=None)
                公开[名] = {"HTTP": 码p, "答": str(应p.get("答") or ""),
                             "答源": 应p.get("答源"), "事件链": 应p.get("事件链") or {}}
            有答, 无答 = 公开["有外部"]["答"], 公开["无外部"]["答"]
            记("E22 公开主链同输入拆外部结果答案必须变",
               公开["有外部"]["HTTP"] == 200 and 公开["无外部"]["HTTP"] == 200
               and 有答 != 无答 and "TRAE公开反事实外部结果" in 有答
               and "搜索：TRAE是什么" not in 有答
               and "TRAE公开反事实外部结果" not in 无答
               and not any("TRAE公开反事实外部结果" in str(x.get("文") or "")
                           for x in (公开["无外部"]["事件链"].get("节点") or [])),
               公开)
            细节["公开主链同输入反事实"] = 公开
            核心后 = {"SIM": 总线.SIM, "LAST_REC": 总线.LAST_REC,
                       "CURRENT_RUN": 总线.CURRENT_RUN, "RECS数": len(总线.RECS),
                       "TRAIN_LOCK": 总线.TRAIN_LOCK.locked()}
            记("E23 公开对话未加载或改写核心训练会话状态",
               核心前["SIM"] is 核心后["SIM"] and 核心前["LAST_REC"] is 核心后["LAST_REC"]
               and 核心前["CURRENT_RUN"] == 核心后["CURRENT_RUN"]
               and 核心前["RECS数"] == 核心后["RECS数"]
               and 核心前["TRAIN_LOCK"] == 核心后["TRAIN_LOCK"],
               {"SIM已加载": 核心后["SIM"] is not None,
                "LAST_REC已存在": 核心后["LAST_REC"] is not None,
                "CURRENT_RUN": 核心后["CURRENT_RUN"], "RECS数": 核心后["RECS数"],
                "TRAIN_LOCK": 核心后["TRAIN_LOCK"],
                "边界": "只证本进程核心训练会话状态未动；不是独立W_core权重哈希审计"})
            细节["核心训练会话隔离"] = {
                "SIM已加载": 核心后["SIM"] is not None,
                "LAST_REC已存在": 核心后["LAST_REC"] is not None,
                "CURRENT_RUN": 核心后["CURRENT_RUN"], "RECS数": 核心后["RECS数"],
                "TRAIN_LOCK": 核心后["TRAIN_LOCK"],
                "边界": "只证本进程核心训练会话状态未动；不是独立W_core权重哈希审计"}
        finally:
            总线._记账 = 原记账
            外接器.列表, 外接器.调用 = 原列表, 原调用
            for 根p in 公开根们:
                shutil.rmtree(根p)

        回流根 = tempfile.mkdtemp(prefix="eva_full_event_backflow_")
        try:
            回账 = 记忆账(回流根)
            回写 = 回账.入流事件链("旧触发词", [[
                {"文": "旧事实", "维": {"字": 0.4}}]], 链="CHAIN-BACKFLOW")
            回账.入流("旧自产答含共享分子甲乙", 源="助手", 题="旧题|答",
                       链="CHAIN-BACKFLOW", 父文="旧触发词", 关系="作答", 维={"字": 0.4})
            回账.入流("当前外部事件含甲乙", 源="搜索", 题="新外部题", 维={"外部": 0.5})
            外 = next(a for a in 回账.宿主.缓 if a.文 == "当前外部事件含甲乙")
            回展 = 总线.自由展开址箱(回账, [{"event_id": 回账.宿主.事件ID(外),
                "文": 外.文, "source_pin": 回账.宿主.事件ID(外)}], 问="当前外部")
            回文 = {h.get("文") for h in 回展}
            自产 = [h for h in 回展 if h.get("文") == "旧自产答含共享分子甲乙"]
            记("E19 共享分子到自产答后不得回流旧链或独立成证",
               "旧自产答含共享分子甲乙" in 回文 and "旧触发词" not in 回文
               and "旧事实" not in 回文 and len(自产) == 1 and not 自产[0].get("可答"),
               {"展开文": sorted(回文), "自产答可答": [x.get("可答") for x in 自产]})
            细节["共享分子回流反事实"] = {"展开文": sorted(回文), "自产答": 自产}
        finally:
            shutil.rmtree(回流根)

        外断 = next(a for a in 账.宿主.缓
                     if str(getattr(a, "文", "") or "") == "TRAE是写前端的")
        外断.印证 = 9
        账.宿主.机.睡 = 1
        while int(账.宿主.机.睡):
            账.睡拍()
        记("E20 外部结果不得经旧印证晋升律洗真",
           外断.源 == "搜索" and 外断.判 != "真" and 外断.印证 == 9,
           {"源": 外断.源, "判": 外断.判, "印证": 外断.印证,
            "旧律门槛": "印证与晋升均只接受源=虚；外部源不在入口"})

        细节.update({"链": 链名, "原件": 原文, "节点": 读["节点"], "并列式": 读["并列式"],
                     "答案": 答, "自由展开事件数": len(展开), "排列": 排列})
        return 检查
    finally:
        shutil.rmtree(根)


if __name__ == "__main__":
    try:
        结果 = main()
    except Exception as e:
        记("E0 验收异常终止", False, {"错误": "%s: %s" % (type(e).__name__, str(e))})
        结果 = 检查
    证据 = {"汇总": {"通过": sum(1 for x in 结果 if x["通过"]),
                       "未过": sum(1 for x in 结果 if not x["通过"]),
                       "总数": len(结果)},
                "检查": 结果, "细节": 细节,
                "边界": "外部结果为隔离夹具；只证明事件链、W_mem与组答因果，不证明网页事实为真。"}
    with open(os.path.join(BASE, "完整事件链外部入流_实测证据.json"), "w", encoding="utf-8") as f:
        json.dump(证据, f, ensure_ascii=False, indent=2)
    print("合计 通过 %d / 未过 %d" % (证据["汇总"]["通过"], 证据["汇总"]["未过"]))
    raise SystemExit(1 if 证据["汇总"]["未过"] else 0)
