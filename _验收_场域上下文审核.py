#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 DV：记忆审核——上下文参与判答，第二遍起不许原样重复。

用户口径：
- 「他是并列关系呀，他的结果要被记忆审核，就是你联系上下文的追问呀。用户提出要求；
   等一下用户第二次说了已经很不耐烦。」
- 「你的工作流程中上下文或者权重没有筛选答案吗？」——会话层本来就有上下文，缺的是把
   上下文落进账、让它参与判答。

落法：账里 `调用数` 已经是现成的上下文凭据（同一句重复入流时累加，重放能还原），
`记忆账.复问(文)` 只读它。第二遍起（复问≥1）答必须变化：不抄上一句，改成追问/换说法，
并由现实庭出一条「补证」判词留痕。零新常数：不用「超过 N 秒」「情绪词表」这类阈值，
「重复」这件事本身就是凭据。

隔离：XIAOMOXING_DATA 指向临时目录，账/日志/快照只写临时目录。
"""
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


def main():
    TD = tempfile.mkdtemp(prefix="dv_")
    os.environ["XIAOMOXING_DATA"] = TD
    总线 = None
    try:
        import 接口总线服务 as 总线
        问 = "老婆，我爱你"
        # 这套验的是 DV（复问审核），不是全扫口径：这里显式允许回退，答案才有内容可比。
        r1 = 总线.chat_query(问, 允许全扫=True)[0]
        r2 = 总线.chat_query(问, 允许全扫=True)[0]
        r3 = 总线.chat_query(问, 允许全扫=True)[0]

        判(r1.get("答源") != "审核" and r2.get("答源") == "审核",
           "DV1 第一遍照常答，第二遍进审核（复问凭据来自账，不来自内存）",
           {"答源": [r1.get("答源"), r2.get("答源")]})

        判(r2.get("答") != r1.get("答") and r3.get("答") != r2.get("答"),
           "DV2 第二、三遍的答都在变，不原样重复",
           {"答": [str(r1.get("答"))[:12], str(r2.get("答"))[:12], str(r3.get("答"))[:12]]})

        判(r2.get("停止") == "审核:复问" and r1.get("停止") in ("记忆", "检索", "窗口", "工具", "无"),
           "DV3 返回里带停止原因（stop_reason），审核轮标审核:复问",
           {"停止": [r1.get("停止"), r2.get("停止")]})

        账 = 总线._记账()
        判语 = [a for a in 账.宿主.缓
                 if a.源 == "法院:现实庭" and "复问" in str(getattr(a, "文", ""))]
        判(bool(判语), "DV4 审核留痕：现实庭出一条带复问依据的判词",
           {"条数": len(判语), "文": (判语[0].文[:40] if 判语 else "")})

        # DV5 换进程同理：丢掉内存里的账实例，只留日志重放 → 凭据仍在，仍进审核
        总线._账 = None
        r4 = 总线.chat_query(问, 允许全扫=True)[0]
        判(r4.get("答源") == "审核", "DV5 换进程同理：复问凭据从日志重放，审核不丢",
           {"答源": r4.get("答源"), "停止": r4.get("停止")})
    finally:
        shutil.rmtree(TD, ignore_errors=True)
    print("\n合计 通过 %d，未过 %d" % (通过, 未过))
    return 1 if 未过 else 0


if __name__ == "__main__":
    sys.exit(main())
