# -*- coding: utf-8 -*-
"""课程爬梯_v3.py · 防跨档/防回放课程器（curriculum-3.0.0，由 1214 本地爬梯演习抓获 v2 回放漏洞后升版）

继承 curriculum-2.1.0 全部造料、双泄题闸与注册终审判分器，仅加固升档状态机：
1. 档位绑定：终判必须显式携带 target_level 且等于该科当前档，缺省或拿低档位满分卷升高档位一律 pending；
2. 一次性消费：每个学科记录 consumed_pins，已消费过的 evidence_pin / review_record_id 回放一律 pending；
3. 升档留痕：promotion_history 记录 from/to/凭证号/核验器，原子写盘，旧状态文件自动补默认字段兼容读取。

只写调用方指定 work 目录；全过打印 CURRICULUM_V3_SELFTEST_RC=0，失败 RC=9。
"""
import json
import sys
import tempfile
from pathlib import Path

import 课程爬梯_v2 as _v2

VER = "curriculum-3.0.0"
按档造料 = _v2.按档造料
查泄题 = _v2.查泄题
机器初筛 = _v2.机器初筛
注册终审判分器 = _v2.注册终审判分器
训练概念 = _v2.训练概念
_钉 = _v2._钉
_终判真实有效 = _v2._终判真实有效
_规范 = _v2._规范
_3gram = _v2._3gram


def 载状态(work: Path) -> dict:
    状 = _v2.载状态(work)
    状.setdefault("consumed_pins", {})
    状.setdefault("promotion_history", [])
    return 状


def 存状态(work: Path, 状态: dict) -> None:
    _v2.存状态(work, 状态)


def _凭证号(终判: dict) -> str:
    return str(终判.get("evidence_pin") or f"human:{终判.get('review_record_id', '')}")


def 申请升档(状态: dict, 科: str, 终判: dict | None) -> dict:
    """真重算/完整审核链＋target_level 绑档＋凭证一次性消费，三者齐备才升一档。"""
    旧档 = 状态.get(科, 1)
    有效, 依据 = _终判真实有效(终判)
    if not 有效:
        if 科 not in 状态.setdefault("pending", []):
            状态["pending"].append(科)
        return {"subject": 科, "from": 旧档, "to": 旧档, "status": "pending",
                "reason": f"无有效权威终判，保持原档不自动升档（{依据}）"}

    目标档 = 终判.get("target_level")
    if 目标档 != 旧档:
        if 科 not in 状态.setdefault("pending", []):
            状态["pending"].append(科)
        return {"subject": 科, "from": 旧档, "to": 旧档, "status": "pending",
                "reason": f"终判档位不符（target_level={目标档}，当前档={旧档}），拒绝跨档/无档升档"}

    证号 = _凭证号(终判)
    已耗 = 状态.setdefault("consumed_pins", {}).setdefault(科, [])
    if 证号 in 已耗:
        if 科 not in 状态.setdefault("pending", []):
            状态["pending"].append(科)
        return {"subject": 科, "from": 旧档, "to": 旧档, "status": "pending",
                "reason": f"终判凭证 {证号} 已消费，拒绝回放重复升档"}

    if 旧档 < 3:
        状态[科] = 旧档 + 1
    已耗.append(证号)
    状态["promotion_unverified"] = False
    if 科 in 状态.get("pending", []):
        状态["pending"].remove(科)
    记录 = {"subject": 科, "from": 旧档, "to": 状态[科], "credential": 证号,
            "authority": 终判["authority"], "verified_by": 依据}
    状态.setdefault("promotion_history", []).append(记录)
    return {"subject": 科, "from": 旧档, "to": 状态[科], "status": "promoted",
            "authority": 终判["authority"], "verified_by": 依据, "credential": 证号}


def _真终判(档: int) -> dict:
    a = 55 + 档
    问, 答 = f"MIDI {a} 与 {a + 7} 相差几个半音？", "相差7个半音，构成纯五度。"
    vid = "recompute_midi_interval"
    return {"authority": "computable", "pass": True, "verifier": vid, "target_level": 档,
            "question": 问, "answer": 答, "evidence_pin": _钉(f"{vid}|{问}|{答}")}


def 自测() -> dict:
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        状态 = 载状态(work)
        料 = 按档造料(work, Path(__file__).resolve().parent, 3, 状态)
        真考卷 = Path(__file__).resolve().parent / "logs" / "frozen_exam.json"
        泄 = 查泄题(料, 真考卷)

        r伪 = 申请升档(状态, "代码", {"authority": "computable", "pass": True, "target_level": 1})
        r无档 = 申请升档(状态, "乐理", {k: v for k, v in _真终判(1).items() if k != "target_level"})
        低卷 = _真终判(1)
        r1 = 申请升档(状态, "乐理", 低卷)
        # 升 L2 后拿 L1 满分卷再交 → 跨档回放必须拦下
        r跨档回放 = 申请升档(状态, "乐理", 低卷)
        # 换一张 target_level=2 的真卷升 L3，再交一次 → 同档重复消费必须拦下
        高卷 = _真终判(2)
        r2 = 申请升档(状态, "乐理", 高卷)
        r同档回放 = 申请升档(状态, "乐理", 高卷)
        # 错题真重算仍拦
        错卷 = dict(高卷)
        错卷["target_level"] = 3
        错卷["answer"] = "相差5个半音。"
        错卷["evidence_pin"] = _钉(f"recompute_midi_interval|{错卷['question']}|{错卷['answer']}")
        r错 = 申请升档(状态, "乐理", 错卷)
        存状态(work, 状态)
        回读 = 载状态(work)

        ok = (泄["suspect_count"] == 0 and r伪["status"] == "pending" and r无档["status"] == "pending"
              and r1["status"] == "promoted" and r跨档回放["status"] == "pending"
              and r2["status"] == "promoted" and r同档回放["status"] == "pending"
              and r错["status"] == "pending" and 回读["乐理"] == 3
              and len(回读["consumed_pins"]["乐理"]) == 2 and len(回读["promotion_history"]) == 2)
        return {
            "version": VER, "clean_train_leak": 泄["suspect_count"],
            "forged_stays": r伪["status"], "missing_target_level_stays": r无档["status"],
            "L1_promotes": r1["status"], "cross_level_replay_stays": r跨档回放["status"],
            "L2_promotes": r2["status"], "same_level_replay_stays": r同档回放["status"],
            "wrong_answer_stays": r错["status"], "final_level": 回读["乐理"],
            "consumed_count": len(回读["consumed_pins"]["乐理"]), "pass": ok,
        }


if __name__ == "__main__":
    rep = 自测()
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    print(f"CURRICULUM_V3_SELFTEST_RC={0 if rep['pass'] else 9}")
    sys.exit(0 if rep["pass"] else 9)
