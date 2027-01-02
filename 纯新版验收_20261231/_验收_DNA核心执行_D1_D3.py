# -*- coding: utf-8 -*-
"""DNA D1—D3：唯一入流→家语G/T/Map→现有chat_query真实出字差分。"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from 记忆账 import 记忆账

R = []
QUERY = "普通候选乙和核心候选甲的出字顺序是什么"


def 记(名, 条, 证):
    R.append({"项": 名, "过": bool(条), "证据": 证})
    print(("[过] " if 条 else "[不过] ") + 名 + " " +
          json.dumps(证, ensure_ascii=False, default=str)[:2200], flush=True)
    if not 条:
        raise AssertionError(名)


def 新账():
    return 记忆账(tempfile.mkdtemp(prefix="DNA核心验收_"))


def 跑对话(data):
    code = r'''
import json, os, sys
sys.path.insert(0, sys.argv[1])
os.environ["XIAOMOXING_DATA"] = sys.argv[2]
import 接口总线服务 as bus
r, c = bus.chat_query(sys.argv[3], 窗口="DNA核心出字隔离窗", 根差分得到=2)
print(json.dumps({"HTTP":c,"答":r.get("答"),"答源":r.get("答源"),
 "知识命中":[str(x.get("句") or "") for x in r.get("知识命中") or []],
 "DNA核心执行":r.get("DNA核心执行"),
 "账DNA":(r.get("账状态") or {}).get("DNA核心")},ensure_ascii=False))
'''
    cp = subprocess.run([sys.executable, "-c", code, str(ROOT), str(data), QUERY],
                        capture_output=True, text=True, timeout=240)
    if cp.returncode:
        raise AssertionError(cp.stderr[-3000:])
    return json.loads(cp.stdout.strip().splitlines()[-1])


def main():
    a = 新账()
    x = a.入流("单维太阳", 源="真人", 维={"单": 1.0}, 思考过程=[0.2])
    记("N1 单维1且有κ也不入DNA", not x["DNA"]["可入列"] and x["DNA"]["单维1"]
       and a.DNA核心.状态()["G刻度数"] == 0, x["DNA"])
    y = a.入流("多维缺κ", 源="真人", 维={"甲": 1.0, "乙": 1.0})
    记("N2 多维全1但κ为空不入列", not y["DNA"]["可入列"] and y["DNA"]["多维全1"]
       and not y["DNA"]["有κ"] and a.DNA核心.状态()["G刻度数"] == 0, y["DNA"])
    z = a.入流("未知维", 源="真人", 维={"甲": 1.0, "乙": None}, 思考过程=[0.3])
    记("N3 UNKNOWN不当0或1且不入列", not z["DNA"]["可入列"] and z["DNA"]["因"] == "UNKNOWN维"
       and a.DNA核心.状态()["G刻度数"] == 0, z["DNA"])

    b = 新账()
    老 = b.入流("核心候选甲", 源="真人", 维={"甲": 1.0, "乙": 0.8}, 差分得到=2.0)
    核行 = b.入流("核心候选甲", 源="真人", 维={"甲": 1.0, "乙": 1.0},
                  思考过程=[0.25, 0.75], 差分得到=2.0)
    st = b.DNA核心.状态()
    记("N4 合法入列同拍形成G_core／T_core／Map_core",
       核行["DNA"]["可入列"] and st["核心版本"] == 1 and st["G刻度数"] == 1
       and st["T形状"] == [1, 2] and st["Map一致"], st)
    投 = b.核心执行([{"文": "普通候选乙"}, {"文": "核心候选甲"}])
    记("N5 T_core真实改变执行与出字序列且不增删候选",
       投["状态"] == "READY" and 投["出字"] == ["核心候选甲", "普通候选乙"]
       and 投["出字差分"] and 投["候选集合不变"], 投)

    base = Path(tempfile.mkdtemp(prefix="DNA出字基线_"))
    种 = 记忆账(str(base))
    种.入流("核心候选甲", 源="真人", 题="DNA甲", 维={"甲": 1.0, "乙": 0.8}, 差分得到=2.0)
    种.入流("普通候选乙", 源="真人", 题="DNA乙", 维={"甲": 1.0, "乙": 0.7}, 差分得到=3.0)
    control = Path(tempfile.mkdtemp(prefix="DNA出字对照_"))
    treatment = Path(tempfile.mkdtemp(prefix="DNA出字实验_"))
    shutil.rmtree(control)
    shutil.rmtree(treatment)
    shutil.copytree(base, control)
    shutil.copytree(base, treatment)
    实账 = 记忆账(str(treatment))
    入 = 实账.入流("核心候选甲", 源="真人", 题="DNA甲", 维={"甲": 1.0, "乙": 1.0},
                  思考过程=[0.125, 0.875], 差分得到=2.0)
    assert 入["DNA"]["可入列"]
    前 = 跑对话(control)
    后 = 跑对话(treatment)
    集前 = set(前["知识命中"])
    集后 = set(后["知识命中"])
    记("N6 同一候选基线上现有chat_query最终回答发生核心差分",
       前["HTTP"] == 后["HTTP"] == 200 and 前["答"] != 后["答"]
       and 后["DNA核心执行"].get("状态") == "READY"
       and 后["DNA核心执行"].get("出字差分") is True
       and 集前 == 集后 and 前["账DNA"]["G刻度数"] == 0 and 后["账DNA"]["G刻度数"] == 1,
       {"对照答": 前["答"], "实验答": 后["答"], "对照命中": 前["知识命中"],
        "实验命中": 后["知识命中"], "对照核心": 前["账DNA"], "实验核心": 后["账DNA"],
        "实验执行": 后["DNA核心执行"]})

    重载 = 记忆账(str(treatment))
    投前 = 实账.核心执行([{"文": "普通候选乙"}, {"文": "核心候选甲"}])
    投后 = 重载.核心执行([{"文": "普通候选乙"}, {"文": "核心候选甲"}])
    记("N7 跨进程重载保留同版核心与相同出字",
       投前["出字"] == 投后["出字"] == ["核心候选甲", "普通候选乙"]
       and 重载.DNA核心.状态()["Map一致"], 重载.DNA核心.状态())
    重放 = 重载.核重放()
    记("N8 唯一日志显式重放重建G／T／Map且无不一致",
       重放["状态"] == "PASS" and 重放["入列"] == 1 and 重放["Map一致"], 重放)

    c = 新账()
    c.入流("核心旧", 源="真人", 维={"甲": 1.0, "乙": 1.0}, 思考过程=[0.1])
    c.入流("核心新", 源="真人", 维={"甲": 1.0, "乙": 1.0}, 思考过程=[0.2])
    序 = c.核心执行([{"文": "核心旧"}, {"文": "核心新"}, {"文": "非核心"}])
    旧原 = c.取断言("核心旧")
    记("N9 新核心压制旧位阶而旧原件和候选仍存续",
       序["出字"] == ["核心新", "核心旧", "非核心"] and len(旧原) == 1
       and len(c.DNA核心.核["G_core"]["压制史"]) == 2,
       {"出字": 序["出字"], "位阶": c.DNA核心.核["G_core"]["位阶"], "旧原件数": len(旧原)})

    坏 = copy.deepcopy(c.DNA核心.核)
    c.DNA核心.核["Map_core"]["版本"] += 1
    拒 = c.核心执行([{"文": "非核心"}, {"文": "核心新"}])
    记("N10 G／T／Map失配拒绝投影不伪写READY",
       拒["状态"] == "MISMATCH" and not 拒["Map一致"] and not 拒["出字差分"], 拒)
    c.DNA核心.核 = 坏

    总 = {"状态": "PASS", "过": sum(x["过"] for x in R), "总": len(R),
          "范围": "D1—D3真实入流、三件核心、现有chat_query出字差分、重载与显式重放",
          "D1": "PASS_NEGATIVE", "D2": "PASS_NEGATIVE", "D3": "PASS_CHAT_OUTPUT",
          "D4_D10": "不在本专项冒签", "外部生成器": False, "Python产品判定": False,
          "家语源式": "一式引擎/03a_DNA核心执行源式_v1.txt"}
    (HERE / "DNA核心执行_实测证据.json").write_text(
        json.dumps({"项": R, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(总, ensure_ascii=False))


if __name__ == "__main__":
    main()
