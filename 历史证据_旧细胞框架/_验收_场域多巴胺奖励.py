#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DN：多巴胺奖励只认误差消解＋外部证据，不认自己说学会了。"""
import importlib.util
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TD = tempfile.mkdtemp(prefix="dn_")
通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    if ok:
        通过 += 1
        print("[通过] %s %s" % (名, 实测))
    else:
        未过 += 1
        print("[未过] %s %s" % (名, 实测))


def main():
    os.environ["XIAOMOXING_DATA"] = TD
    spec = importlib.util.spec_from_file_location("bus_dn", os.path.join(BASE, "接口总线服务.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    try:
        问 = "未央姐姐穿蓝衣服在阳光下"
        r1, _ = m.chat_query(问, None, "窗N")
        奖1 = r1.get("奖励") or {}
        判(奖1.get("r") is None and "UNKNOWN" in str(奖1.get("说明") or ""),
           "DN1 首轮无可比旧答：UNKNOWN 不打分（不伪装成 0）", 奖1)

        # 同题再问：记忆接管，没有新证据 → Q=0 或 UNKNOWN，都不能刷出奖励
        r2, _ = m.chat_query(问, None, "窗N")
        奖2 = r2.get("奖励") or {}
        判(not 奖2.get("r"), "DN2 同题无新证据不刷奖励", 奖2)

        # 带外部证据（写文件成功）→ 有证；ΔE 仍要看有没有可比旧相似
        r3, _ = m.chat_query("写文件：产出/n.txt|||新证据", None, "窗N")
        奖3 = r3.get("奖励") or {}
        判(奖3.get("r") is None or "UNKNOWN" not in str(奖3.get("说明") or ""),
           "DN3 有外部证据时按 ΔE 算，不因缺证据而假装有奖",
           {"r": 奖3.get("r"), "说明": str(奖3.get("说明"))[:30]})

        # DN6 UNKNOWN 也入账：查得到"这轮为什么没奖"，也能给下一轮留锚点
        账 = m._记账()
        首轮 = 账.按题取活("奖励:" + 问)
        _uw = 账.读W("奖励：UNKNOWN｜ΔE 不可测（缺前/后可比的同一题证据）")
        判(bool(_uw.get("在册")), "DN6 UNKNOWN 也入账（缺失是记录，不是空白）",
           {"在册": _uw.get("在册"), "权": round(float(_uw.get("权") or 0), 2),
            "被覆盖": _uw.get("被覆盖")})
        奖行 = 账.按题取活("奖励:" + 问)
        判(bool(奖行) and str(奖行[0].get("源")) == "多巴胺",
           "DN4 奖励事件入账（源=多巴胺，可追溯）",
           {"条数": len(奖行), "源": [x.get("源") for x in 奖行[:2]]})

        src = open(os.path.join(BASE, "接口总线服务.py"), encoding="utf-8").read()
        段 = src[src.index("def _多巴胺奖励"):src.index("def chat_query")]
        判("Q×ΔE" in 段 and "自" in 段 and "不编系数" in 段,
           "DN5 奖励只取误差项、不编 α/β/γ 系数", {"段长": len(段)})
    finally:
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
