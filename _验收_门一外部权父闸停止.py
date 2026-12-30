# -*- coding: utf-8 -*-
"""外部权、真实父节点、同链补证、成答硬停止与外部模型边界反例。

同一脚本先保存修复前失败，再在修复后原样重跑；不调用外部模型作验收。
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from 记忆账 import 记忆账
import 接口总线服务 as 总线
import 外接器

检查 = []
细节 = {}
临时根 = []


def 根(名):
    p = tempfile.mkdtemp(prefix="eva_gate_" + 名 + "_")
    临时根.append(p)
    return p


def 记(名, ok, 实测=None):
    行 = {"名": 名, "通过": bool(ok), "实测": 实测}
    检查.append(行)
    print(("[通过] " if ok else "[未过] ") + 名 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False)), flush=True)


def 公开(问, 外部文, 权表=None):
    账 = 记忆账(根("公开"))
    if 权表:
        原并列 = 账.入流并列式
        def 改权(根文, 式子表, *args, **kwargs):
            改后 = []
            for x in 式子表:
                x = dict(x)
                if x.get("关系") == "检索结果":
                    for 标记, 权 in 权表.items():
                        if 标记 in str(x.get("文") or ""):
                            x["权"] = float(权)
                改后.append(x)
            return 原并列(根文, 改后, *args, **kwargs)
        账.入流并列式 = 改权
    总线._记账 = lambda: 账
    外接器.列表 = lambda: [{"名": "搜索", "开": True}]
    if 外部文 is None:
        外接器.调用 = lambda *a: (None, "空结果")
    else:
        外接器.调用 = lambda *a: ({"文": 外部文, "证据": ["https://example.invalid/local-fixture"]}, "")
    应, 码 = 总线.chat_query(问, 模式="自动", 差分尺=None)
    return 账, 应, 码


def 外部节点(应):
    return [x for x in ((应.get("事件链") or {}).get("节点") or [])
            if x.get("关系") in ("检索词", "检索结果")]


def main():
    原记账 = 总线._记账
    原列表, 原调用 = 外接器.列表, 外接器.调用
    try:
        # 1. 不存在的父节点必须拒绝，且不能留下半个事件。
        账 = 记忆账(根("父闸"))
        try:
            账.入流("挂在不存在的TR下", 源="搜索", 父文="TR", 关系="检索结果")
            单错 = "未拒绝"
        except ValueError as e:
            单错 = str(e)
        单无残留 = not any(a.文 == "挂在不存在的TR下" for a in 账.宿主.缓)
        记("P1 单条假父节点拒绝且无残留", "父节点不存在" in 单错 and 单无残留,
           {"错误": 单错, "无残留": 单无残留})
        try:
            账.入流并列式("孤儿批", [{"文": "孤儿甲", "父文": "TR"},
                                    {"文": "孤儿乙", "父文": "孤儿甲"}], 源="搜索")
            批错 = "未拒绝"
        except ValueError as e:
            批错 = str(e)
        批无残留 = not any(a.文 in ("孤儿甲", "孤儿乙") for a in 账.宿主.缓)
        记("P2 整批假父节点原子拒绝", "父节点不存在" in 批错 and 批无残留,
           {"错误": 批错, "无残留": 批无残留})

        # 2. 自动检索的根、检索词和结果必须形成真实可读父子链。
        外接器.列表 = lambda: [{"名": "搜索", "开": True}]
        外接器.调用 = lambda *a: ({"文": "搜索：TRAE是什么\n- 字节跳动推出的集成开发环境，支持插件扩展。",
                                    "证据": ["https://example.invalid/no-overlap"]}, "")
        补账 = 记忆账(根("补证"))
        补 = 总线._自主补证(补账, "TRAE是什么", 链="CHAIN-PARENT", 父文="TRAE是什么")
        补节点 = ((补.get("事件链") or {}).get("节点") or [])
        文们 = {x.get("文") for x in 补节点}
        坏父 = [x for x in 补节点 if x.get("父文") and x.get("父文") not in 文们]
        记("P3 自动补证先立真实根，所有父节点均存在",
           "TRAE是什么" in 文们 and len(补节点) == 3 and not 坏父,
           {"节点": [{"文": x.get("文"), "父文": x.get("父文"), "关系": x.get("关系")}
                      for x in 补节点], "坏父": 坏父})

        # 3. 外部结果不含问句字眼，也应凭同链关系进入公开答案。
        _, 无字面, 码 = 公开("TRAE是什么", "搜索：TRAE是什么\n- 字节跳动推出的集成开发环境，支持插件扩展。")
        无字面节点 = 外部节点(无字面)
        无字面值 = next((x for x in 无字面节点 if x.get("关系") == "检索结果"), {})
        记("E1 无字面重叠的同链外部结果可答",
           码 == 200 and "集成开发环境" in str(无字面.get("答") or "")
           and "CONFLICT" not in str(无字面.get("答") or ""),
           {"答": 无字面.get("答"), "答源": 无字面.get("答源"),
            "外部当前浮点权": 无字面值.get("当前浮点权"), "裁定": 无字面.get("裁定")})
        读 = 补账.读W("- 字节跳动推出的集成开发环境，支持插件扩展", 边差分尺=None)
        记("E2 事件当前浮点权、当前权和、本轮占比分账",
           all(k in 读 for k in ("当前浮点权", "当前权和", "本轮占比", "链", "父文"))
           and 读.get("链") == "CHAIN-PARENT",
           {k: 读.get(k) for k in ("当前浮点权", "当前权和", "本轮占比", "链", "父文")})
        分账 = 记忆账(根("分账"))
        分账.入流("原有事件甲乙", 权=6.75)
        分前 = 分账.读W("原有事件甲乙", 边差分尺=None)
        分账.入流外部("外部材料丙丁", {"外部": 0.5}, 权=1.0)
        分后 = 分账.读W("原有事件甲乙", 边差分尺=None)
        记("E2b 外部入流后原事件浮点权不冒充权和；衰减与占比分别可见",
           分前.get("当前浮点权") == 分后.get("当前浮点权") == 6.75
           and 分前.get("当前权和") == 20.25 and 分后.get("当前权和") == 17.2125
           and 分前.get("本轮占比") == 1.0 and 分后.get("本轮占比") == 0.5,
           {k: {"前": 分前.get(k), "后": 分后.get(k)}
            for k in ("当前浮点权", "当前权和", "本轮占比")})

        # 4. 两条同字面候选只交换当前浮点权，公开顺序与组合权必须随权改变。
        文 = "搜索：TRAE权因果是什么\n- TRAE甲方案提供本地运行。\n- TRAE乙方案提供云端运行。"
        _, 甲低, _ = 公开("TRAE权因果是什么", 文, {"甲方案": 0.01, "乙方案": 0.99})
        _, 甲高, _ = 公开("TRAE权因果是什么", 文, {"甲方案": 0.99, "乙方案": 0.01})
        def 排(应):
            return [x.get("句") for x in (应.get("知识命中") or [])]
        def 权(应, 标记):
            return next((x.get("当前浮点权") for x in 外部节点(应)
                         if 标记 in str(x.get("文") or "")), None)
        记("E3 只交换外部当前浮点权，公开答案顺序改变",
           排(甲低) != 排(甲高) and 权(甲低, "甲方案") == 0.01
           and 权(甲高, "甲方案") == 0.99
           and str(甲低.get("答")) != str(甲高.get("答")),
           {"甲低": {"答": 甲低.get("答"), "顺序": 排(甲低), "组合": 甲低.get("组合")},
            "甲高": {"答": 甲高.get("答"), "顺序": 排(甲高), "组合": 甲高.get("组合")}})

        # 5. 外部大模型只能复核，不得经字面命中变成独立答案证据。
        复核账 = 记忆账(根("复核"))
        外接器.调用 = 原调用  # 前项 mock 只用于搜索；此项仍走真实 mock 分支，不联网。
        包, 因 = 外接器.调用入流(复核账, "deepseek", "TRAE是什么", {"开": True, "mock": True})
        复核文 = str(((包 or {}).get("事件") or {}).get("文") or "")
        复核读 = 复核账.读W(复核文, 边差分尺=None)
        候选 = [{"句": 复核文, "层": "点亮0", "账": 复核读, "分解维": 复核读.get("维表") or {}}]
        准入, 裁定 = 总线.法院裁答(复核账, 候选, "TRAE是什么", 复核读.get("维表") or {})
        记("X1 DeepSeek只作独立复核，不作公开答案证据",
           bool(包) and not 因 and not 准入 and 复核读.get("关系") == "外部模型复核",
           {"原因": 因, "关系": 复核读.get("关系"), "准入": len(准入), "裁定": 裁定})

        # 6. 第一个关联事件已能组答即硬停；不得继续摸完整条链。
        停账 = 记忆账(根("停止"))
        停账.入流("根事件甲", 源="真人", 题="甲", 链="CHAIN-STOP", 根=True, 关系="根", 权=0.4)
        停账.入流("关联答案乙", 源="真人", 题="乙", 链="CHAIN-STOP", 父文="根事件甲", 关系="补充", 权=0.4)
        停账.入流("不应继续展开丙", 源="真人", 题="丙", 链="CHAIN-STOP", 父文="关联答案乙", 关系="补充", 权=0.2)
        种 = next(a for a in 停账.宿主.缓 if a.文 == "根事件甲")
        展开 = 总线.自由展开址箱(停账, [{"event_id": 停账.宿主.事件ID(种), "文": 种.文,
                                      "source_pin": 停账.宿主.事件ID(种)}], 问="根事件")
        痕 = getattr(展开, "痕迹", {})
        记("S1 组合出答案即停，未展开前沿保留待续",
           len(展开) == 2 and 痕.get("停止") == "answer_found"
           and int(痕.get("未展开前沿") or 0) >= 1
           and "不应继续展开丙" not in {x.get("文") for x in 展开},
           {"展开文": [x.get("文") for x in 展开], "痕迹": 痕})

        空账 = 记忆账(根("停止空"))
        空账.入流("根事件甲", 源="真人", 题="甲", 链="CHAIN-EMPTY-STOP", 根=True, 关系="根")
        空账.入流("查询词乙", 源="搜索", 题="乙", 链="CHAIN-EMPTY-STOP", 父文="根事件甲", 关系="检索词")
        空种 = next(a for a in 空账.宿主.缓 if a.文 == "根事件甲")
        空展 = 总线.自由展开址箱(空账, [{"event_id": 空账.宿主.事件ID(空种), "文": 空种.文,
                                      "source_pin": 空账.宿主.事件ID(空种)}], 问="根事件")
        空痕 = getattr(空展, "痕迹", {})
        记("S2 无可用答案才走到前沿空，不伪报成答",
           len(空展) == 2 and 空痕.get("停止") == "frontier_empty"
           and not 空痕.get("成答事件"),
           {"展开文": [x.get("文") for x in 空展], "痕迹": 空痕})

        细节.update({"无字面": {"答": 无字面.get("答"), "节点": 无字面节点},
                     "权因果": {"甲低": 甲低, "甲高": 甲高}})
        return 检查
    finally:
        总线._记账 = 原记账
        外接器.列表, 外接器.调用 = 原列表, 原调用
        for p in 临时根:
            shutil.rmtree(p, ignore_errors=True)


if __name__ == "__main__":
    try:
        结果 = main()
    except Exception as e:
        记("E0 验收异常终止", False, {"错误": "%s: %s" % (type(e).__name__, str(e)),
                                      "栈": traceback.format_exc()})
        结果 = 检查
    证据 = {"汇总": {"通过": sum(1 for x in 结果 if x["通过"]),
                       "未过": sum(1 for x in 结果 if not x["通过"]), "总数": len(结果)},
            "检查": 结果, "边界": "全部使用本地临时账与隔离夹具；未调用真实外部模型，不证明通用生成能力。"}
    名 = os.environ.get("EVA_GATE_EVIDENCE", "门一外部权父闸停止_实测证据.json")
    with open(os.path.join(BASE, 名), "w", encoding="utf-8") as f:
        json.dump(证据, f, ensure_ascii=False, indent=2)
    print("合计 通过 %d / 未过 %d" % (证据["汇总"]["通过"], 证据["汇总"]["未过"]), flush=True)
    raise SystemExit(1 if 证据["汇总"]["未过"] else 0)
