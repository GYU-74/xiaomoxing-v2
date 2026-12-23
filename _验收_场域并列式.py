# -*- coding: utf-8 -*-
"""判据 CJ：一轮凝练成一条并列式——多个子式同拍入流，谁也不吞谁。"""
import sys, os, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 记忆账

通过, 明细 = 0, []
def 判(ok, 名, 实测=None):
    global 通过
    if ok: 通过 += 1
    else: 明细.append({"断言": 名, "实测": 实测})
    print(("  [通过] " if ok else "  [未过] ") + 名 + ("" if 实测 is None else " " + json.dumps(实测, ensure_ascii=False)))

A = 记忆账.记忆账(tempfile.mkdtemp())
r = A.入流并列式("用户不耐烦", [
    {"文": "用户说要改公式", "题": "意图", "极": 1, "权": 1.0},
    {"文": "可是是哪个公式", "题": "冲突", "极": -1, "权": 0.5},
    {"文": "先做起来", "题": "决定", "极": 1, "权": 1.2}])
判(r["条数"] == 3, "J1 一轮三条子式全部入账", r["条数"])
拍们 = [A.读W(文)["拍"] for 文 in r["式子"]]
判(len(set(拍们)) == 1, "J2 三条共用同一拍（并列，不是先后覆盖）", 拍们)
判(all(A.读W(文)["源"] == "助手" for 文 in r["式子"]), "J3 源标记为助手（候选也是事件）", 拍们 and A.读W(r["式子"][0])["源"])
判(all(A.读W(文)["在册"] for 文 in r["式子"]), "J4 每条都独立在册（不合成一条总分）", {})
权们 = [A.读W(文)["权"] for 文 in r["式子"]]
判(len(set(round(x, 4) for x in 权们)) > 1, "J5 各子式权各自独立（未被平均）", [round(x, 3) for x in 权们])
r2 = A.入流并列式("下一轮", [{"文": "另一件事", "题": "意图", "极": 1, "权": 1.0}])
判(r2["拍"] != r["拍"], "J6 下一轮才换拍（同一轮不换）", {"首轮": r["拍"], "次轮": r2["拍"]})
try:
    A.入流并列式("空", [])
    判(False, "J7 空并列式应报错", {})
except ValueError:
    判(True, "J7 空并列式报错（不许空转）", {})

print("\n合计 通过 %d / 未过 %d" % (通过, len(明细)))
if 明细: print(json.dumps(明细, ensure_ascii=False, indent=2))
sys.exit(0 if not 明细 else 1)
