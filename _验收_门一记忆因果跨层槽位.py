# -*- coding: utf-8 -*-
"""外部结果→父事件 ΔW_mem、自动题跨层读回、动态候选槽位的本地反例。"""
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
临时根 = []


def 根(名):
    p = tempfile.mkdtemp(prefix="eva_mem_causal_" + 名 + "_")
    临时根.append(p)
    return p


def 记(名, ok, 实测=None):
    检查.append({"名": 名, "通过": bool(ok), "实测": 实测})
    print(("[通过] " if ok else "[未过] ") + 名 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False)), flush=True)


def 权变行(账):
    if not os.path.isfile(账.日志):
        return []
    with open(账.日志, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip() and json.loads(x).get("类") == "权变"]


def 公开(问, 外部文):
    账 = 记忆账(根("公开"))
    总线._记账 = lambda: 账
    外接器.列表 = lambda: [{"名": "搜索", "开": True}]
    if 外部文 is None:
        外接器.调用 = lambda *a: (None, "空结果")
    else:
        外接器.调用 = lambda *a: ({"文": 外部文, "证据": ["https://example.invalid/causal"]}, "")
    应, 码 = 总线.chat_query(问, 模式="自动", 差分尺=None)
    return 账, 应, 码


def 子事件数(读):
    return [x for 式 in (读.get("并列式") or []) for x in (式.get("子事件") or [])]


def main():
    原记账 = 总线._记账
    原列表, 原调用 = 外接器.列表, 外接器.调用
    try:
        # M1：有真实父链的外部反馈，必须让父事件自己的当前浮点权发生有来源的变化。
        账 = 记忆账(根("父权"))
        账.入流("目标事件甲", 源="真人", 权=6.75, 链="CHAIN-CAUSAL", 根=True, 关系="根")
        前 = 账.读W("目标事件甲", 边差分尺=None)
        外 = 账.入流外部("全新外部材料乙", {"外部": 0.5}, 权=0.25,
                        链="CHAIN-CAUSAL", 父文="目标事件甲", 证据=["local:external"])
        后 = 账.读W("目标事件甲", 边差分尺=None)
        变 = 权变行(账)
        记("M1 外部反馈使父事件当前浮点权真实改变并留下ΔW_mem",
           后.get("当前浮点权") == 前.get("当前浮点权") + 0.25
           and len(变) == 1 and 变[0].get("增量") == 0.25
           and 变[0].get("来源事件") == 外.get("文"),
           {"前": 前.get("当前浮点权"), "后": 后.get("当前浮点权"),
            "外部权": 外.get("权"), "权变": 变})

        # M2：同一外部事件重复只是调用，不得反复给父事件加权。
        再 = 账.入流外部("全新外部材料乙", {"外部": 0.5}, 权=0.25,
                        链="CHAIN-CAUSAL", 父文="目标事件甲", 证据=["local:external"])
        再后 = 账.读W("目标事件甲", 边差分尺=None)
        记("M2 重复外部事件只记调用，不重复刷父权",
           bool(再.get("调用")) and 再后.get("当前浮点权") == 后.get("当前浮点权")
           and len(权变行(账)) == 1,
           {"调用": 再.get("调用"), "父权": 再后.get("当前浮点权"),
            "权变行数": len(权变行(账))})

        # M3：权变不是前台缓存；同目录重开必须按快照／日志得到同一父权。
        重开 = 记忆账(os.path.dirname(os.path.dirname(账.日志)))
        重读 = 重开.读W("目标事件甲", 边差分尺=None)
        记("M3 ΔW_mem可重放，重开前后父事件权一致",
           重读.get("当前浮点权") == 后.get("当前浮点权")
           and len(权变行(重开)) == 1,
           {"重开前": 后.get("当前浮点权"), "重开后": 重读.get("当前浮点权"),
            "重放权变行": 权变行(重开)})

        # M4：负外部反馈也必须回流，但原外部事件与父事件均不得删除。
        账.入流("负向外部材料丙", 源="搜索", 权=0.5, 极=-1, 链="CHAIN-CAUSAL",
                父文="目标事件甲", 关系="检索结果", 证据=["local:negative"])
        负后 = 账.读W("目标事件甲", 边差分尺=None)
        记("M4 负反馈产生反向ΔW_mem且保留原事件",
           负后.get("当前浮点权") == 后.get("当前浮点权") - 0.5
           and 账.读W("全新外部材料乙", 边差分尺=None).get("在册")
           and 账.读W("负向外部材料丙", 边差分尺=None).get("在册")
           and len(权变行(账)) == 2,
           {"正向后": 后.get("当前浮点权"), "负向后": 负后.get("当前浮点权"),
            "权变行数": len(权变行(账))})

        # C1：同一问句、两套干净账；无字面重叠结果既改公开答案，也改问句根自己的权。
        文 = "搜索：跨层权变是什么\n- 完全不共享问句字眼的独立外部答案。"
        有账, 有, 有码 = 公开("跨层权变是什么", 文)
        无账, 无, 无码 = 公开("跨层权变是什么", None)
        有权 = 有账.读W("跨层权变是什么", 边差分尺=None).get("当前浮点权")
        无权 = 无账.读W("跨层权变是什么", 边差分尺=None).get("当前浮点权")
        记("C1 同输入有无外部材料：答案与问句根本身权均有因果差异",
           有码 == 无码 == 200 and 有.get("答") != 无.get("答")
           and "独立外部答案" in str(有.get("答")) and 有权 != 无权
           and not 权变行(无账)
           and any(x.get("文") == "跨层权变是什么" for x in 权变行(有账))
           and any(x.get("文") == "搜索：跨层权变是什么" for x in 权变行(有账)),
           {"有": {"答": 有.get("答"), "根权": 有权, "权变": 权变行(有账)},
            "无": {"答": 无.get("答"), "根权": 无权, "权变": 权变行(无账)}})

        # C2：根与各子式各用自动题，仍须凭真实父链从根读回完整事件。
        链账 = 记忆账(根("跨层"))
        链 = "CHAIN-AUTO-TOPIC"
        链账.入流("根事件", 源="真人", 链=链, 根=True, 关系="根", 权=0.4)
        for i in range(3):
            链账.入流("理由%d" % i, 源="真人" if i == 0 else "搜索", 链=链,
                      父文="根事件", 关系="刚看到" if i == 0 else "跨层理由",
                      证据=(["local:seen"] if i == 0 else []), 权=0.2)
        根读 = 链账.并列式读数(链账.自动题("根事件"))
        子们 = 子事件数(根读)
        文们 = {x.get("文") for x in 子们}
        记("C2 自动题不切断父子链，根读回根与三个跨题理由",
           {"根事件", "理由0", "理由1", "理由2"}.issubset(文们),
           {"根题": 链账.自动题("根事件"), "读回文": sorted(文们),
            "并列式数": len(根读.get("并列式") or [])})
        链读 = 链账.事件链读数(链)
        见 = next((x for x in 链读.get("节点") or [] if x.get("文") == "理由0"), {})
        记("C3 跨层关系、来源、父文与证据均随事件读回",
           见.get("关系") == "刚看到" and 见.get("源") == "真人"
           and 见.get("父文") == "根事件" and 见.get("证据") == ["local:seen"],
           {"节点": 见})

        # C4：读子事件只沿自己的后继，不把同父兄弟混成自己的展开。
        链账.入流("理由0的后继", 源="真人", 链=链, 父文="理由0", 关系="补充", 权=0.1)
        子读 = 链账.并列式读数(链账.自动题("理由0"))
        子文 = {x.get("文") for x in 子事件数(子读)}
        记("C4 子事件读回自身后继，不混入同父兄弟",
           "理由0" in 子文 and "理由0的后继" in 子文
           and "理由1" not in 子文 and "理由2" not in 子文 and "根事件" not in 子文,
           {"读回文": sorted(子文)})

        # B1：没有可计数的当前问题时是真 0；普通问句则按实际分子槽，不设最低 1。
        空账 = 记忆账(根("预算"))
        无槽 = 总线._候选预算明细(空账, "", 资源许可=True)
        记("B1 无可用问题或槽时预算为0，不再硬编码最少1条",
           无槽.get("预算") == 0 and 无槽.get("相关活断言") == 0
           and 无槽.get("候选槽数") == 0,
           无槽)
        有槽 = 总线._候选预算明细(空账, "《色戒》中，梁朝伟主演过什么", 资源许可=True)
        记("B2 无相关时预算由当问实际结构槽数决定",
           有槽.get("预算") == 2 and 有槽.get("候选槽数") == 2
           and 有槽.get("槽来源") == "结构槽",
           有槽)
        普通 = 总线._候选预算明细(空账, "Zzz", 资源许可=True)
        普通预期 = len(set(总线._load_mr().切分子("Zzz")))
        记("B3 普通问句按实际分子槽给预算，不退回最低1条",
           普通预期 > 1 and 普通.get("预算") == 普通预期
           and 普通.get("候选槽数") == 普通预期 and 普通.get("槽来源") == "分子槽"
           and "最低可判候选" not in 普通,
           {"预算": 普通, "实测分子数": 普通预期})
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
            "检查": 结果,
            "边界": "全部为本地临时账；不调用真实外部模型；不证明自由生成、生产token或W_core审计。"}
    名 = os.environ.get("EVA_MEM_EVIDENCE", "门一记忆因果跨层槽位_实测证据.json")
    with open(os.path.join(BASE, 名), "w", encoding="utf-8") as f:
        json.dump(证据, f, ensure_ascii=False, indent=2)
    print("合计 通过 %d / 未过 %d" % (证据["汇总"]["通过"], 证据["汇总"]["未过"]), flush=True)
    raise SystemExit(1 if 证据["汇总"]["未过"] else 0)
