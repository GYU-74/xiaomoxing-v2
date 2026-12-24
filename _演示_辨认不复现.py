# -*- coding: utf-8 -*-
"""演示：模型只辨认不复现（判据 CQ 预演，不改任何模型文件）。

跑法：python3 _演示_辨认不复现.py
说明：账、触觉账、产物全部写临时目录；触觉引擎用上传的 touch_ring 原件（复制到临时目录加载）。
"""
import importlib.util
import os
import shutil
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TD = tempfile.mkdtemp(prefix="demo_rec_")
通过 = 未过 = 0


def 判(ok, 名, 实测=""):
    global 通过, 未过
    通过 += 1 if ok else 0
    未过 += 0 if ok else 1
    print(("✓ " if ok else "✗ ") + 名, 实测 if 实测 != "" else "")


def _载(名, 路径):
    spec = importlib.util.spec_from_file_location(名, 路径)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def 一_辨认():
    print("\n=== 一、辨认：把“红衣服”记成判断，不是像素 ===")
    账 = _载("记忆账", os.path.join(BASE, "记忆账.py")).记忆账(os.path.join(TD, "账"))
    判断 = [
        ("红衣服", "这件的颜色", +1, "是红"),
        ("这个颜色有点暗", "亮度比较", -1, "比基准暗"),
        ("那天光照上去不是这个样子", "光照条件", -1, "那种光下不成立"),
        ("再调整角度看看", "观察角度", +1, "换角度再判"),
    ]
    for 文, 题, 极, 义 in 判断:
        行 = 账.入流(文, 源="真人", 权=1.0, 题=题, 极=极)
        print("  入流：%-14s 题=%-6s 极=%+d 拍=%s  ← %s" % (文, 题, 极, 行["拍"], 义))

    print("\n  读W 逐条回看（账里存的是命题与拍，不是图）：")
    for 文, 题, 极, 义 in 判断:
        w = 账.读W(文)
        print("    %-14s 在册=%s 权=%.2f 位=%s 维数=%s" %
              (文, w["在册"], w["权"], w.get("位"), w.get("维数")))

    print("\n  联想（共享分子 → 逐维占优，不合成总分）：")
    想 = 账.联想("红衣服", top=3)
    for x in 想:
        print("    → %s（共享分子=%s 对权=%s 拍=%s）" %
              (x.get("文"), x.get("共享分子"), x.get("强对权"), x.get("拍")))
    if not 想:
        print("    （“红衣服”在账里还没有共同踩过的邻居）")
    return 账


def 二_触觉(账):
    print("\n=== 二、真器官：触觉引擎出“判断词 + 关系”，不出波形复现 ===")
    src = os.path.join("/workspace/.uploads",
                       "624a94fe-babb-482e-8c43-7841d0e8ca97_touch_ring_v12_销刺版.txt")
    if not os.path.isfile(src):
        print("  （上传件不在，跳过触觉）")
        return
    dst = os.path.join(TD, "touch_ring.py")
    shutil.copyfile(src, dst)
    tr = _载("touch_ring", dst)
    eng = tr.Engine(os.path.join(TD, "触账.txt"), fuel0=1024)
    带名 = {"静压带": "触.静", "缓动带": "触.缓", "快动带": "触.快", "冲击带": "触.冲"}
    末文 = ""
    for kind, amp, 义 in (("const", 0.8, "按住不动"), ("tap", 0.9, "轻敲一下"), ("rub", 0.5, "来回摩擦")):
        o = eng.observe(tr._press(kind, amp))
        峰, 纹 = o["feat"]
        维 = {"触.硬": round(峰 / 100.0, 3), "触.纹": round(纹 / 100.0, 3)}
        for 带, 值 in o["shares"]:
            维[带名[带]] = round(值, 3)
        文 = "触感：%s（带：%s）" % (o["dom"], "、".join(o["nodes"]))
        末文 = 文
        行 = 账.入流(文, 源="触觉", 权=1.0, 维=维, 题="触感")
        print("  %-4s → %-5s 主触=%-4s 带=%-14s 维=%s" %
              (义, kind, o["dom"], "、".join(o["nodes"]), 维))
    w = 账.读W(末文)
    print("  读W(%s) 在册=%s 维数=%s 维表=%s" %
          (末文, w["在册"], w["维数"], w.get("维表")))


def 三_复现(账):
    print("\n=== 三、复现：模型只给约束，工具出产物，产物只回路径 ===")
    载 = _载("外接器", os.path.join(BASE, "外接器.py"))
    约束 = {"色": "红", "相对亮度": -0.2, "光照": "那天的光", "角度": 30}

    def 渲染mock(请求, cfg):
        约 = 请求 if isinstance(请求, dict) else {}
        产物 = os.path.join(TD, "复现_红_30度.png")
        open(产物, "wb").write(b"FAKE-PNG")   # 演示：工具产物
        return {"文": "已按约束复现：色=%s 相对亮度=%s 光照=%s 角度=%s；"
                      "产物只回路径，模型不校验也不复现。" %
                      (约.get("色"), 约.get("相对亮度"), 约.get("光照"), 约.get("角度")),
                "产物": 产物}

    载.注册("渲染mock", 渲染mock, 描述="按约束复现一张图（演示用）", 模态="图", 开=True)
    包, 因 = 载.调用入流(账, "渲染mock", 约束, {"开": True})
    if 因:
        print("  ✗ 调用失败：", 因)
        return
    ev, r = 包["事件"], 包["结果"]
    print("  工具返回文：", r["文"])
    print("  产物路径  ：", r["产物"], "（存在=%s）" % os.path.isfile(r["产物"]))
    print("  入流事件  ：源=%s 拍=%s 调用=%s" % (ev["源"], ev["拍"], ev.get("调用")))
    判("FAKE-PNG" not in r["文"] and "base64" not in r["文"].lower(),
       "正文不含产物字节", len(r["文"]))
    判(r["产物"] and os.path.isfile(r["产物"]), "产物只以路径引用", r["产物"])

    print("\n  再辨认（产物回来后是新的可判断材料）：")
    w = 账.读W(r["文"])
    print("    在册=%s 源=%s 权=%.2f 拍=%s" % (w["在册"], "渲染mock", w["权"], w.get("拍")))


def main():
    print("演示目录：", TD)
    账 = 一_辨认()
    二_触觉(账)
    三_复现(账)
    print("\n小计：通过 %d / 未过 %d" % (通过, 未过))
    print("要点：账里只有“命题 + 拍 + 维”，没有像素、没有色桶、没有总分；复现全在工具侧。")
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
