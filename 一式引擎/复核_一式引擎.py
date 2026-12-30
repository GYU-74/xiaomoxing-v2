# -*- coding: utf-8 -*-
"""一式引擎 v5.2 复核：跑主件 + 复算派生数 + 混文上限开关。

用法：python3 复核_一式引擎.py [--回执 路径.json]
口径：本脚本只复算，不改主件、不改宿主阈值；失败即非零退出。
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import importlib.util

spec = importlib.util.spec_from_file_location("host", HERE / "05_宿主解释器_v5.2.py")
host = importlib.util.module_from_spec(spec)
spec.loader.exec_module(host)

主件 = HERE / "01_一式源式主件_v5.txt"


def 复算派生数():
    """册五节四条派生数 + v4 死判，全部独立算，不引用宿主常量。"""
    lr, 衰, 阈 = 0.30, 0.85, 0.35

    def 窗数(w):
        n = 0
        while w >= 阈:
            w *= 衰
            n += 1
        return n

    return {
        "混合体寿命_0.522": 窗数(0.522),
        "混合体寿命_0.4375": 窗数(0.4375),
        "出生即合格_保底": max(阈 * 1.25, 0.18 * (0.15 + 0.15)),
        "判别力_0.261_应判": "隐喻" if 0.261 >= 0.20 else "荒诞",
        "无锚应判": "荒诞",
        "v4死判_混权0.15": 0.15 < 阈,
    }


def 跑主件(混文上限=None):
    env = host.载主件(str(主件))
    if 混文上限 is not None:
        env["供"]["混文上限"] = 混文上限
    ra, 日志 = host.主课(0.5, True, env)
    return env, ra, 日志


def 跑主件_env(env):
    """用已备好的 env 跑主课（不改主件文件）。"""
    ra, 日志 = host.主课(0.5, True, env)
    return env, ra, 日志


def 混文实测(env):
    """直接调宿主混文：验证不再硬截 12 字；上限>0 时不截断，交由混文律拒生。"""
    eng = host.宿主(env)
    a = eng.造断言("水往低处流并且绕过石头继续向前", "水流", 1, "真", 2.0)
    b = eng.造断言("水往高处爬并且翻过石头继续向后", "水流", -1, "真", 2.0)
    文 = eng.混文(a, b)
    return {"文": 文, "长": len(文), "≤12": len(文) <= 12}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--回执", default="")
    args = ap.parse_args()

    检查 = []

    def check(条件, 名称, 值=None):
        检查.append({"项": 名称, "过": bool(条件), "值": 值})
        if not 条件:
            raise AssertionError(f"{名称}：{值}")

    env, ra, 日志 = 跑主件()
    check(env["供"]["混阈"] == 0.18, "混阈=0.18", env["供"]["混阈"])
    check(env["供"]["混底"] == 1.25, "混底=1.25", env["供"]["混底"])
    check(env["供"]["荒诞阈"] == 0.20, "荒诞阈=0.20", env["供"]["荒诞阈"])
    check(env["锚"]["印证需"] == 9, "印证需=9", env["锚"]["印证需"])
    check(env["供"]["混文上限"] == 0, "混文上限默认 0（不限）", env["供"]["混文上限"])
    check(len(env["律"]) == 16, "主件 16 行律条", len(env["律"]))

    实 = 混文实测(env)
    check(实["长"] > 12, "混文已解除 12 字硬上限", 实)

    env12 = host.载主件(str(主件))
    env12["供"]["混文上限"] = 12
    实12 = 混文实测(env12)
    check(实12["长"] == 实["长"], "上限>0 时混文仍返回完整成文（不截断）", 实12)
    check(实12["长"] > 12, "该样例超过上限 12，应由混文律拒生", 实12)

    # 端到端：上限=1 时全部混文被判超限，混合体应为 0（证明拒生闸真的生效）
    env1 = host.载主件(str(主件))
    env1["供"]["混文上限"] = 1
    _, ra1, _ = 跑主件_env(env1)
    check(ra1["混合数"] == 0, "混文上限=1 时混自全部拒生", ra1["混合数"])

    算 = 复算派生数()
    check(算["混合体寿命_0.522"] == 3, "0.522 存活 3 窗", 算["混合体寿命_0.522"])
    check(算["混合体寿命_0.4375"] == 2, "0.4375 存活 2 窗", 算["混合体寿命_0.4375"])
    check(abs(算["出生即合格_保底"] - 0.4375) < 1e-9, "混权保底 0.4375", 算["出生即合格_保底"])
    check(算["判别力_0.261_应判"] == "隐喻", "差 0.261 ≥ 0.20 判隐喻", 算["判别力_0.261_应判"])
    check(算["v4死判_混权0.15"] is True, "v4 混权 0.15 当拍即剪（v5 已修）", True)

    check(ra["混合数"] > 0, "主课产生混自事件", ra["混合数"])
    判词 = {}
    for m in ra["混合体分子"]:
        判词[m.get("判") or "未判"] = 判词.get(m.get("判") or "未判", 0) + 1
    check(判词.get("隐喻", 0) + 判词.get("荒诞", 0) > 0, "主课产生荒诞/隐喻判词", 判词)

    # 判序三级单测：无锚 → 差∞ → 荒诞；同题有高权真锚 → 差<阈 → 荒诞；差≥阈 → 隐喻
    eng = host.宿主(env)
    a = eng.造断言("猫不会飞", "猫飞", 1, "虚", 0.5)
    check(eng.无锚(a) and eng.差(a) == float("inf"), "无锚时差为∞（直判荒诞）", None)
    锚 = eng.造断言("猫会飞", "猫飞", 1, "真", 2.0)
    eng.缓 = host.域([a, 锚])
    check(abs(eng.差(a) - 0.25) < 1e-9 and eng.差(a) >= 0.20, "有锚差≥阈 → 隐喻", eng.差(a))
    a.权 = 0.30
    check(eng.差(a) < 0.20, "有锚差<阈 → 荒诞", eng.差(a))

    # 判序三级单测：直接跑主件「荒诞」「隐喻」律，验证真规则引擎的落笔
    def 判一题(带锚):
        e = host.宿主(env)
        虚 = e.造断言("猫会会飞", "猫飞", -1, "虚", 0.45, 合自="sig", 判="")
        件 = [虚]
        if 带锚:
            件.append(e.造断言("猫不会飞", "猫飞", -1, "真", 2.0))
        e.缓 = host.域(件)
        for x in 件:
            e.入账(x)
        e.重排()
        e.机.睡 = 1
        ns = e.名空间()
        ns["S"] = e.S
        律 = dict(e._rules)
        e.跑律("荒诞", 律["荒诞"], e.名空间() | {"S": e.S})
        e.跑律("隐喻", 律["隐喻"], e.名空间() | {"S": e.S})
        return 虚.判

    判无锚 = 判一题(带锚=False)
    判有锚 = 判一题(带锚=True)
    check(判无锚 == "荒诞", "无真锚 → 主件判荒诞", 判无锚)
    check(判有锚 == "隐喻", "有锚且差≥0.20 → 主件判隐喻", 判有锚)

    check(ra["晋升数"] > 0, "印证达 9 产生晋升", ra["晋升数"])
    check(ra["Reset次数"] > 0, "睡窗复位发生", ra["Reset次数"])
    check(ra["判定"] == "活(代谢)", "主课判定活", ra["判定"])
    check(len(ra["混合体分子"]) > 0, "混合体有寿命记录", len(ra["混合体分子"]))
    check(all(m["寿命拍"] >= 1 for m in ra["混合体分子"]), "混合体寿命拍 ≥1", None)

    回执 = {
        "主件": 主件.name,
        "宿主": "05_宿主解释器_v5.2.py",
        "检查": 检查,
        "派生数": 算,
        "混文实测": {"不限": 实, "限12_事由拒生": 实12},
        "主课回执": {k: ra[k] for k in (
            "判定", "Reset次数", "晋升数", "混合数", "荒诞数", "存活混合体",
            "曾生混合体", "最大并存混合体", "末态机", "confirm轮分布")},
        "混合体判词分布": 判词,
        "混合体样例": ra["混合体分子"][:5],
        "日志条数": len(日志),
        "全过": all(c["过"] for c in 检查),
    }
    if args.回执:
        目标 = Path(args.回执)
        目标.parent.mkdir(parents=True, exist_ok=True)
        目标.write_text(json.dumps(回执, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(回执, ensure_ascii=False, indent=2))
    return 0 if 回执["全过"] else 1


if __name__ == "__main__":
    sys.exit(main())
