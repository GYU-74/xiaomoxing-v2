# -*- coding: utf-8 -*-
"""演示：膜双向（判据 CQ 预演）——入：信号→维；出：目标维→工具→量测→差。

跑法：python3 _演示_膜双向.py（只写临时目录）
"""
import importlib.util
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TD = tempfile.mkdtemp(prefix="demo_mem_")
通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    通过 += 1 if ok else 0
    未过 += 0 if ok else 1
    print(("✓ " if ok else "✗ ") + 名, 实测)


def _载(名, 文件):
    spec = importlib.util.spec_from_file_location(名, os.path.join(BASE, 文件))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    账 = _载("记忆账", "记忆账.py").记忆账(os.path.join(TD, "账"))
    膜mod = _载("膜", "膜.py")
    触 = _载("器官_触觉", "器官_触觉.py")
    out = _载("外接器", "外接器.py")
    m, eng = 触.引擎(os.path.join(TD, "触觉器官"))

    print("=== 入：膜收触觉信号 → 维 → 同一份账 ===")
    膜 = 膜mod.膜(账, TD)
    包, 因 = 膜.入流(触_信号(m, "const", 0.8), 模="触", 源="触觉")
    if 因:
        print("✗ 入膜失败：", 因)
        return 1
    判(not 因 and 包["事件"]["源"] == "触觉", "CQ1/2 触觉经膜入流", 包["结果"]["文"])
    print("    维 =", 包["结果"]["维"])
    w = 账.读W(包["结果"]["文"])
    判(w["维数"] == 6, "CQ2 六个触维进了 W", {"维数": w["维数"], "维表": w.get("维表")})

    闭膜 = 膜mod.膜(账, TD, 闭=lambda: True)
    _, 因2 = 闭膜.入流(触_信号(m, "tap", 0.9), 模="触", 源="触觉")
    判("膜闭" in str(因2), "CQ1 闭() 为真时拒入", 因2)

    print("\n=== 出：目标维 → 工具复现 → 量测回程 → 差 ===")

    def 触觉复现mock(请求, cfg):
        目标 = (请求 or {}).get("维") or {}
        产物 = os.path.join(TD, "触觉_复现.txt")
        open(产物, "w", encoding="utf-8").write("target=%s" % 目标)
        return {"文": "已按目标压出一次触感",
                "维": {"触.硬": 0.77, "触.纹": 0.004, "触.静": 0.912, "触.缓": 0.061},
                "产物": 产物}

    out.注册("触觉复现mock", 触觉复现mock, 描述="按目标维压一次（演示）", 模态="触", 开=True)
    包2, 因3 = 膜.出({"触.硬": 0.8, "触.静": 0.9}, "触觉复现mock", 说明="要一个硬且静压的触感")
    if 因3:
        print("✗ 出膜失败：", 因3)
        return 1
    print("    目标：", 包2["目标"])
    print("    量测：", 包2["量测"])
    print("    差  ：", 包2["差"], "（逐维，不合成总分）")
    print("    产物：", 包2["产物"], "存在=%s" % os.path.isfile(包2["产物"]))
    print("    回程事件：源=%s 拍=%s" % (包2["事件"]["源"], 包2["事件"]["拍"]))
    print("    偏差事件：%s（源=%s）" % (包2["偏差事件"]["文"], 包2["偏差事件"]["源"]))
    判(set(包2["差"]) == {"触.硬", "触.静"} and abs(包2["差"]["触.硬"] + 0.03) < 1e-9,
       "CQ4 回程逐维作差并入账", 包2["差"])
    判(包2["事件"]["维"] == 包2["量测"], "CQ2 量测维原样写入事件", 包2["事件"]["维"])
    判("偏.触.硬" in (包2["偏差事件"]["维"] or {}), "CQ4 偏差事件带 偏.* 维",
       包2["偏差事件"]["维"])
    判(os.path.isfile(包2["产物"]) and "target=" not in 包2["事件"]["文"],
       "CQ3 产物只回路径、正文不含产物内容", len(包2["事件"]["文"]))

    print("\n小计：通过 %d / 未过 %d" % (通过, 未过))
    print("要点：入=量测进账；出=目标交给工具，工具不写账；差逐维出证，不设阈值、不合成总分。")
    return 0 if 未过 == 0 else 1


def 触_信号(m, kind, amp):
    return m._press(kind, amp)


if __name__ == "__main__":
    sys.exit(main())
