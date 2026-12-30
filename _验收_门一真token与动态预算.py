#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""门一子项：真 token 接口、缺件闸、动态联想／投影／检索预算与旧账重放。

测试词表是独立验收夹具，不是生产核 v0 资产；生产资产缺失必须保持 NOT_RUN／UNKNOWN。
"""
import hashlib
import importlib.util
import inspect
import json
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
通过 = 未过 = 0


def 判(ok, 名, 实测=None):
    global 通过, 未过
    通过 += bool(ok)
    未过 += (not bool(ok))
    print(("[通过] " if ok else "[未过] ") + 名 +
          ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False, default=str)))


def _载(名, 文件):
    spec = importlib.util.spec_from_file_location(名, os.path.join(BASE, 文件))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _词表配置(根, 名="vocab.txt", 改指纹=False):
    词 = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "ab", "abc", "hello", "world", "##s"]
    词 += list("编程是什么共同分子测试候选蓝衣服和阳光猫会抓老鼠")
    词 += list("，。！？（）“”0123456789")
    词 = list(dict.fromkeys(词))
    raw = ("\n".join(词) + "\n").encode("utf-8")
    vp = os.path.join(根, 名)
    with open(vp, "wb") as f:
        f.write(raw)
    digest = hashlib.sha256(raw).hexdigest()
    if 改指纹:
        digest = "0" * 64
    cp = os.path.join(根, 名 + ".json")
    with open(cp, "w", encoding="utf-8") as f:
        json.dump({"词表": vp, "词表SHA256": digest, "含特殊token": False}, f, ensure_ascii=False)
    return cp


def _读行(路径):
    return [json.loads(x) for x in open(路径, encoding="utf-8") if x.strip()]


def main():
    TD = tempfile.mkdtemp(prefix="gate1_token_budget_")
    旧配置 = os.environ.get("EVA_TOKENIZER_CONFIG")
    try:
        import token计量 as T
        缺配置 = os.path.join(TD, "不存在", "token.json")
        os.environ["EVA_TOKENIZER_CONFIG"] = 缺配置
        T.清空缓存()
        st0 = T.状态()
        拦下 = False
        try:
            T.耗token("编程")
        except T.Token计量不可用:
            拦下 = True
        判(st0["状态"] == "UNKNOWN" and not st0["可用"] and 拦下,
           "T0 无已钉资产＝UNKNOWN；耗token 不回落字符数", st0)

        配置 = _词表配置(TD)
        os.environ["EVA_TOKENIZER_CONFIG"] = 配置
        T.清空缓存()
        st = T.状态()
        判(st["可用"] and st["资产已钉"] and len(st["词表SHA256"]) == 64,
           "T1 本地词表指纹对版才 READY", st)

        例 = T.编码("编程 是什么\n")
        判(例["tokens"] == ["编", "程", "是", "什", "么"] and T.耗token("编程 是什么\n") == 5,
           "T2 真 WordPiece 对拍：中文、空白与换行", 例)
        判(len("编程") == len("ab") and T.耗token("编程") == 2 and T.耗token("ab") == 1,
           "T3 等字符数的中英文不再得到同一个伪 token 数",
           {"编程": T.耗token("编程"), "ab": T.耗token("ab")})
        判(T.编码("ab编程")["tokens"] == ["ab", "编", "程"],
           "T4 中英混排按真实词表切分", T.编码("ab编程")["tokens"])
        判(T.编码("，。！？")["tokens"] == ["，", "。", "！", "？"],
           "T5 全角标点独立成 token", T.编码("，。！？")["tokens"])
        判(T.编码("编程")["tokens"] == T.编码(" 编\n程 ")["tokens"]
           and T.耗token(" \n\t") == 0,
           "T6 空白只分词不伪造内容 token")
        长 = "编程" * 600
        长码 = T.编码(长)
        判(len(长码["tokens"]) == 1200 and not 长码["截断"],
           "T7 超长输入完整编码，不被 256／512 等隐藏上限截断",
           {"token": len(长码["tokens"]), "截断": 长码["截断"]})

        坏配置 = _词表配置(TD, "坏词表.txt", 改指纹=True)
        os.environ["EVA_TOKENIZER_CONFIG"] = 坏配置
        坏 = T.状态()
        判(坏["状态"] == "UNKNOWN" and "指纹不符" in 坏["原因"],
           "T8 换词表或指纹不符立即失效，不沿用旧来源", 坏)
        坏内容径 = os.path.join(TD, "缺UNK词表.txt")
        坏内容 = "[PAD]\n编\n程\n"
        with open(坏内容径, "w", encoding="utf-8") as f:
            f.write(坏内容)
        坏内容配置 = os.path.join(TD, "缺UNK词表.json")
        with open(坏内容配置, "w", encoding="utf-8") as f:
            json.dump({"词表": 坏内容径,
                       "词表SHA256": hashlib.sha256(坏内容.encode("utf-8")).hexdigest()}, f)
        os.environ["EVA_TOKENIZER_CONFIG"] = 坏内容配置
        坏件 = T.状态()
        判(坏件["状态"] == "UNKNOWN" and "词表内容不可用" in 坏件["原因"],
           "T8b 指纹正确但缺 [UNK] 仍是坏件，不得显 READY 后暗降代理", 坏件)
        os.environ["EVA_TOKENIZER_CONFIG"] = 配置

        from 记忆账 import 记忆账
        历史根 = os.path.join(TD, "历史账")
        史 = 记忆账(历史根)
        史.入流批量(["编程", "编程是什么"], 源="榜样")
        史行 = _读行(史.日志)
        W前 = {k: float(v.权) for k, v in 史.宿主.W.items()}
        os.environ["EVA_TOKENIZER_CONFIG"] = 缺配置
        重放 = 记忆账(历史根)
        W后 = {k: float(v.权) for k, v in 重放.宿主.W.items()}
        判(W前 == W后 and all(x.get("权计量") == "真token" for x in 史行),
           "T9 分词器后来缺失也不改写旧日志权值；全量重放逐键一致",
           {"日志计量": [x.get("权计量") for x in 史行], "W键": len(W前)})
        os.environ["EVA_TOKENIZER_CONFIG"] = 配置

        联账 = 记忆账(os.path.join(TD, "联想账"))
        问 = "共同分子测试"
        候选文 = ["共同分子测试候选%d" % i for i in range(5)]
        for s in 候选文:
            联账.入流(s, 源="真人", 权=1.0)
        全, 痕全 = 联账.联想留痕(问)
        判(len(全) == 5 and 痕全["候选数"] == 痕全["返回数"] == 5
           and 痕全["预算"] is None and not 痕全["截断"],
           "B1 五条相关联想默认全出，不再静默截成三条", 痕全)
        二, 痕二 = 联账.联想留痕(问, top=2)
        四, 痕四 = 联账.联想留痕(问, top=4)
        零, 痕零 = 联账.联想留痕(问, top=0)
        判([x["文"] for x in 二] == [x["文"] for x in 全[:2]]
           and [x["文"] for x in 四] == [x["文"] for x in 全[:4]]
           and 痕二["截断"] and 痕四["截断"],
           "B2 不同显式预算产生可回放的不同返回范围",
           {"top2": [x["文"] for x in 二], "top4": [x["文"] for x in 四]})
        判(零 == [] and 痕零["候选数"] == 5 and 痕零["返回数"] == 0 and 痕零["截断"],
           "B3 零预算是真零，不被 max(1, top) 改成一条", 痕零)

        # 投影只裁梦场，不裁梦内原事件链；零梦场预算如实无返回。
        梦测 = _载("门一投影夹具", "_验收_弱权连续梦投影.py")
        梦账 = 梦测.建账(os.path.join(TD, "投影账"), True)
        p全 = 梦账.投影("太阳种子")
        p零 = 梦账.投影("太阳种子", top=0)
        p一 = 梦账.投影("太阳种子", top=1)
        判(p全["候选梦场数"] >= 1 and p全["梦场预算"] is None
           and p零["梦场截断"] and not p零["原记忆"]
           and [x["event_id"] for x in p一["原记忆"]] == [x["event_id"] for x in p全["原记忆"]],
           "B4 投影预算只裁梦场；显式 top=1 仍保留完整内部链",
           {"候选梦场": p全["候选梦场数"], "默认原事件": len(p全["原记忆"]),
            "top0原事件": len(p零["原记忆"]), "top1原事件": len(p一["原记忆"])})

        import 分子链检索 as MR
        库 = os.path.join(TD, "检索库")
        os.makedirs(库)
        with open(os.path.join(库, "层0.txt"), "w", encoding="utf-8") as f:
            f.write("热‖条数=5‖层最高权=1\n")
            for s in 候选文:
                f.write(s + "‖权=1\n")
        MR.写层目录([{"层名": "热", "文件": "层0.txt", "条数": 5, "层最高权": 1}], 库)
        r全 = MR.天花板检索(问, 库)
        r二 = MR.天花板检索(问, 库, top=2)
        r二复 = MR.天花板检索(问, 库, top=2)
        r零 = MR.天花板检索(问, 库, top=0)
        判(len(r全["命中"]) == 5 and r全["候选预算"] is None and not r全["截断"],
           "B5 五条检索候选默认全出，天花板检索不再默认 top=3", r全)
        判(len(r二["命中"]) == 2 and r二["截断"] and r二 == r二复
           and [x["句"] for x in r二["命中"]] == [x["句"] for x in r全["命中"][:2]],
           "B6 显式检索预算可复放，top=2 是全量结果的可审计前缀", r二)
        判(r零["态"] == "预算零" and r零["命中"] == [] and r零["扫描数"] == 0,
           "B7 检索零预算不扫描、不伪造兜底答案", r零)
        判(inspect.signature(联账.联想留痕).parameters["top"].default is None
           and inspect.signature(联账.投影).parameters["top"].default is None
           and inspect.signature(MR.天花板检索).parameters["top"].default is None,
           "B8 三条入口签名均无隐藏 topN")

        数据一 = os.path.join(TD, "公开READY")
        os.environ["XIAOMOXING_DATA"] = 数据一
        B = _载("门一公开READY", "接口总线服务.py")
        账B = B._记账()
        for s in 候选文:
            账B.入流(s, 源="真人", 权=1.0)
        明细 = B._候选预算明细(账B, 问)
        无相关 = B._候选预算明细(账B, "Zzz")
        有槽 = B._候选预算明细(账B, "《色戒》中，梁朝伟主演过什么")
        判(明细["预算"] == 5 and 明细["相关活断言"] == 5 and not 明细["固定topN"]
           and B._候选预算明细(账B, 问, 资源许可=False)["预算"] == 0
           and 无相关["预算"] == 无相关["候选槽数"] > 1
           and 无相关["槽来源"] == "分子槽" and "最低可判候选" not in 无相关
           and 有槽["预算"] == 有槽["候选槽数"] == 2 and 有槽["槽来源"] == "结构槽",
           "B9 预算随相关事件、资源许可与当问槽数变化；不再硬写最低1条",
           {"有相关": 明细, "无相关": 无相关, "有两个槽": 有槽})
        公开, 码 = B.chat_query(问, 模式="手动", 差分尺=None)
        判(码 == 200 and len(公开.get("联想") or []) == 5
           and (公开.get("联想痕") or {}).get("返回数") == 5,
           "B10 公开对话主链不再用 top=2 截掉三条相关记忆",
           {"公开联想数": len(公开.get("联想") or []), "痕": 公开.get("联想痕")})
        判(公开.get("token状态") == "READY" and isinstance(公开.get("本轮token"), float)
           and 公开.get("token来源", "").startswith("bert-wordpiece-local-v1:"),
           "T10 公开问答 READY 时返回真 token 数与资产来源",
           {"token状态": 公开.get("token状态"), "本轮token": 公开.get("本轮token"),
            "token来源": 公开.get("token来源")})
        公开行 = _读行(os.path.join(数据一, "场域编程", "记忆账.jsonl"))
        判(公开行 and all(x.get("权计量") in ("真token", "显式权") for x in 公开行),
           "T11 公开问答落账行携带真 token／显式权口径",
           {"行数": len(公开行), "计量": sorted({x.get("权计量") for x in 公开行})})

        os.environ["EVA_TOKENIZER_CONFIG"] = 缺配置
        数据二 = os.path.join(TD, "公开UNKNOWN")
        os.environ["XIAOMOXING_DATA"] = 数据二
        U = _载("门一公开UNKNOWN", "接口总线服务.py")
        缺件, 码二 = U.chat_query("编程是什么", 模式="手动", 差分尺=None)
        判(码二 == 200 and 缺件.get("token状态") == "UNKNOWN"
           and 缺件.get("本轮token") is None and 缺件.get("本轮计量值") > 0
           and "不是token" in 缺件.get("权计量口径", ""),
           "T12 生产缺件时公开返回 token=null＋UNKNOWN，代理不冒名",
           {"token状态": 缺件.get("token状态"), "本轮token": 缺件.get("本轮token"),
            "本轮计量值": 缺件.get("本轮计量值"), "权计量口径": 缺件.get("权计量口径")})
        print("生产核 v0 已钉分词资产：NOT_RUN（包内无词表实件；测试词表不冒充生产资产）")
    finally:
        if 旧配置 is None:
            os.environ.pop("EVA_TOKENIZER_CONFIG", None)
        else:
            os.environ["EVA_TOKENIZER_CONFIG"] = 旧配置
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
