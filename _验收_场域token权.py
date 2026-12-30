#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DP：权＝调取 token 的百分比权限（本条 token ÷ 本轮可同时调取的 token 总数）。

隔离：XIAOMOXING_DATA 指向临时目录，账/日志/快照只写临时目录。
"""
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def _载(名, 路径):
    spec = importlib.util.spec_from_file_location(名, 路径)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _读行(路径):
    # 本轮新增“权变”日志改既有事件，不是新文本事件；DP 的 token 占比只对事件行求和。
    return [d for d in (json.loads(x) for x in open(路径, encoding="utf-8") if x.strip())
            if d.get("类") != "权变"]


def _装测试词表(根):
    """独立测试资产：真实 WordPiece 词表＋SHA-256，不是生产核 v0 资产。"""
    词 = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "ab", "hello", "world", "##s"]
    词 += list("编程是什么显式权也照原样进这是一个很长的需求需要读文件改代码跑命令还要把上下文全部带上")
    词 += list("帮我看看这段令测试写产出 dop txt令牌法：；，。！？（）")
    词 = list(dict.fromkeys(词))
    vp = os.path.join(根, "vocab.txt")
    raw = ("\n".join(词) + "\n").encode("utf-8")
    with open(vp, "wb") as f:
        f.write(raw)
    cp = os.path.join(根, "token计量.json")
    with open(cp, "w", encoding="utf-8") as f:
        json.dump({"词表": vp, "词表SHA256": hashlib.sha256(raw).hexdigest(),
                   "含特殊token": False}, f, ensure_ascii=False)
    os.environ["EVA_TOKENIZER_CONFIG"] = cp
    return cp


def main():
    TD = tempfile.mkdtemp(prefix="dp_")
    os.environ["XIAOMOXING_DATA"] = TD
    配置 = _装测试词表(TD)
    try:
        jx = _载("记忆账dp", os.path.join(BASE, "记忆账.py"))
        判(hasattr(jx, "耗token") and jx.耗token("编程 是什么\n") == 5.0,
           "DP0 耗token 由已钉测试词表真实编码；生产资产另报 UNKNOWN／NOT_RUN",
           {"耗token": jx.耗token("编程 是什么\n"), "配置": 配置,
            "token状态": jx.token计量状态()})
        src = open(os.path.join(BASE, "接口总线服务.py"), encoding="utf-8").read()
        判("权=1.0" not in src, "DP0 对话主路径不再写死 权=1.0", {"残留": src.count("权=1.0")})
        账源 = open(os.path.join(BASE, "记忆账.py"), encoding="utf-8").read()
        判('def 入流(self, 文, 源="真人", 权=1.0' not in 账源,
           "DP0 入流默认不再固定 1.0")

        # DP1 / DP2：单条入流＝独占本次全部 token＝1；显式权保留
        账 = jx.记忆账(os.path.join(TD, "账A"))
        单 = 账.入流("编程是什么")
        判(单["权"] == 1.0, "DP1 单条入流独占全部 → 权=1", {"权": 单["权"]})
        显式 = 账.入流("显式权也照原样进", 权=5000)
        判(显式["权"] == 5000.0, "DP2 显式权原样进、不截断", {"权": 显式["权"]})

        # DP3：同批＝同时可调取的那一批 → 权 = 各自 token / 批 token 总和
        短 = "编程是什么"
        长 = "这是一个很长的编程需求，需要读文件、改代码、跑命令，还要把上下文全部带上。"
        批账 = jx.记忆账(os.path.join(TD, "账B"))
        批账.入流批量([短, 长], 源="榜样")
        行 = _读行(批账.日志)
        总 = jx.耗token(短) + jx.耗token(长)
        ok3 = (len(行) == 2 and abs(sum(d["权"] for d in 行) - 1.0) < 1e-9
               and abs(行[0]["权"] - jx.耗token(短) / 总) < 1e-9
               and 行[1]["权"] > 行[0]["权"]
               and all(d.get("权计量") == "真token" for d in 行))
        判(ok3, "DP3 同批按真 token 分百分比（和为 1，长文占比大，口径落日志）",
           {"权": [round(d["权"], 4) for d in 行],
            "token": [jx.耗token(短), jx.耗token(长)],
            "计量": [d.get("权计量") for d in 行]})
        并账 = jx.记忆账(os.path.join(TD, "账C"))
        并账.入流并列式("轮", [{"文": 短, "题": "并A"}, {"文": 长, "题": "并B"}], 源="助手")
        并行 = _读行(并账.日志)
        判(len(并行) == 2 and abs(sum(d["权"] for d in 并行) - 1.0) < 1e-9
           and 并行[1]["权"] > 并行[0]["权"],
           "DP3b 并列式同拍按 token 分百分比",
           {"权": [round(d["权"], 4) for d in 并行]})

        # DP4/DP5/DP6：对话轮百分比
        bus = _载("bus_dp", os.path.join(BASE, "接口总线服务.py"))
        r1, code1 = bus.chat_query("编程是什么", None, "窗DP", 差分尺=None)
        日志 = os.path.join(TD, "场域编程", "记忆账.jsonl")
        行1 = _读行(日志)
        总1 = float(r1.get("本轮token") or 0.0)
        同 = 总1 > 0 and all(abs(d["权"] - jx.耗token(d["文"]) / 总1) < 1e-9 for d in 行1)
        判(code1 == 200 and 同 and all(0 < d["权"] <= 1 for d in 行1)
           and abs(sum(d["权"] for d in 行1) - 1.0) < 1e-9,
           "DP4 对话轮：每条权 = 该文 token / 本轮token，本轮事件权之和 = 1",
           {"行数": len(行1), "本轮token": round(总1, 1),
            "权之和": round(sum(d["权"] for d in 行1), 6),
            "问权": round(next((d["权"] for d in 行1 if d["文"] == "编程是什么"), 0), 5)})

        前 = len(行1)
        长料 = "def foo(x):\n    return x * 2\n" * 20
        r2, code2 = bus.chat_query("帮我看看这段代码",
                                   [{"title": "main.py", "content": 长料}], "窗DP2", 差分尺=None)
        行2 = _读行(日志)[前:]
        总2 = float(r2.get("本轮token") or 0.0)
        问2 = [d for d in 行2 if d["文"] == "帮我看看这段代码"][0]
        材料句 = [d for d in 行2 if d["源"] == "实时"]
        材料总权 = sum(d["权"] for d in 材料句)
        工计 = next((x for x in (r2.get("工具入流") or []) if x.get("文件") == "main.py"), {})
        同2 = 总2 > 0 and all(abs(d["权"] - jx.耗token(d["文"]) / 总2) < 1e-9 for d in 行2)
        判(code2 == 200 and len(材料句) == 2
           and int(工计.get("新入流") or 0) == 2 and int(工计.get("调用") or 0) == 38
           and 0 < 问2["权"] < 材料总权 and 同2 and 总2 > 总1 * 2,
           "DP5 40 行代码＝2 个新事件＋38 次调用；材料合计权 > 问权且逐行公式一致",
           {"问权": round(问2["权"], 5), "材料合计权": round(材料总权, 5),
            "材料新行": len(材料句), "材料调用账": 工计,
            "首行权": round(材料句[0]["权"], 5),
            "本轮token": [round(总1, 1), round(总2, 1)]})

        前2 = len(行2) + 前
        r3, code3 = bus.chat_query("写文件：产出/dp.txt|||令牌权测试", None, "窗T", 差分尺=None)
        行3 = _读行(日志)[前2:]
        法院 = [d for d in 行3 if str(d["源"]).startswith("法院:")]
        判(code3 == 200 and len(法院) >= 3 and all(0 < d["权"] < 1 for d in 法院)
           and len({round(d["权"], 8) for d in 法院}) > 1,
           "DP6 分案后的判词/工具/多巴胺/答的权都是占比（<1，按 token 排），没有写死 1.0",
           {"判词数": len(法院), "判词权": [round(d["权"], 4) for d in 法院[:3]]})

        # DP8：READY 才给 token 数；缺生产资产时必须是 null＋UNKNOWN，不回落冒充。
        判(r1.get("token状态") == "READY" and r1.get("本轮token") == r1.get("本轮计量值")
           and "本地已钉" in str(r1.get("token口径") or ""),
           "DP8 READY 返回真 token、来源与指纹；生产缺件不在此冒充 READY",
           {"token口径": r1.get("token口径"), "token来源": r1.get("token来源"),
            "本轮token": r1.get("本轮token")})

        # DP7：只留日志全量重放，W 逐键全等
        live = bus._记账()
        w1 = {k: float(v.权) for k, v in live.宿主.W.items()}
        仅日志 = tempfile.mkdtemp(prefix="dp_replay_")
        try:
            os.makedirs(os.path.join(仅日志, "场域编程"), exist_ok=True)
            shutil.copy(日志, os.path.join(仅日志, "场域编程", "记忆账.jsonl"))
            z2 = jx.记忆账(仅日志)
            w2 = {k: float(v.权) for k, v in z2.宿主.W.items()}
            差键 = [k for k in set(w1) | set(w2) if w1.get(k) != w2.get(k)]
            判(not 差键, "DP7 重放一致：只留日志全量重放，W 逐键全等",
               {"W键": len(w1), "差键": len(差键)})
        finally:
            shutil.rmtree(仅日志, ignore_errors=True)
    finally:
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
