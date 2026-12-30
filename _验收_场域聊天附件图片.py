#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 CO 验收：聊天附件图片（入口认图 → 场外分解 → 同一份账）。

隔离：XIAOMOXING_DATA 指向临时目录，账/日志只写临时目录。
"""
import hashlib
import importlib.util
import io
import os
import sys
import tempfile
import wave

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TD = tempfile.mkdtemp(prefix="co_data_")
os.environ["XIAOMOXING_DATA"] = TD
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


def _host():
    return _载("host_co", os.path.join(BASE, "05_宿主解释器.py"))


def _样品(dirpath):
    """造一个真 PNG（有 PIL）或最小可解析 PNG（无 PIL）。"""
    p = os.path.join(dirpath, "样图.png")
    try:
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (120, 80), "white")
        d = ImageDraw.Draw(im)
        d.rectangle([10, 10, 60, 40], fill="red")
        d.text((70, 20), "OK", fill="black")
        im.save(p, "PNG")
        return p, True
    except Exception:
        # 1×1 白点 PNG，字节固定；即使无 PIL 也能被字节代理读取。
        raw = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108020000009077"
            "3df80000000c4944415408d763f8ffff3f0005fe02fea735f4c70000000049"
            "454e44ae426082")
        open(p, "wb").write(raw)
        return p, False


def main():
    ca = _载("chat_attachments", os.path.join(BASE, "chat_attachments.py"))
    h = _host()
    图, 有PIL = _样品(TD)

    # CO1 入口认图：不再跳过，且带模态
    r = ca.load_attachments([图])
    材 = r["materials"]
    判(len(材) == 1 and not r["skipped"] and 材[0].get("模态") == "图",
       "CO1 图片作为图模态读入、不再跳过", {"材": len(材), "跳": r["skipped"]})

    # CO2 维只来自场外分解，逐维并列、无总分
    维 = 材[0].get("维") or {}
    raw = open(图, "rb").read()
    料 = {"data": raw, "sha16": hashlib.sha256(raw).hexdigest()[:16]}
    各 = []
    for 位 in (0, 1024, 2048, 3072):
        各.append(h.多维分解(raw[位:位 + 65536] or raw[:65536], "图", 料, 位))
    期望 = {k: round(max(float(v.get(k, 0.0)) for v in 各), 3)
            for k in ("字", "码", "色", "声", "构")}
    子 = {k: 维.get(k) for k in ("字", "码", "色", "声", "构")}
    外 = {k: v for k, v in 维.items() if k not in ("字", "码", "色", "声", "构")}
    判(子 == 期望 and all(k.startswith("图") and -1.0 <= float(v) <= 1.0 for k, v in 外.items())
       and not ({"分", "权"} & set(维)),
       "CO2 五维与场外分解一致、外部视觉维只作 图.* 并列", {"五维": 子, "外部维数": len(外)})
    判("总分：" not in 材[0]["content"] and "未合成总分" in 材[0]["content"],
       "CO2b 摘要不写总分、只逐维出证", 材[0]["content"].splitlines()[4])

    # CO3 坏图回落字节代理，不伪装
    坏 = os.path.join(TD, "坏图.png")
    open(坏, "wb").write(b"not a png at all\x00\xff" * 20)
    r2 = ca.load_attachments([坏])
    材2 = r2["materials"]
    ok3 = bool(材2) and 材2[0].get("真像素") is False and "字节代理" in 材2[0]["content"]
    if 有PIL:
        判(ok3, "CO3 坏图回落字节代理并写明未解真像素",
           {"真像素": 材2[0].get("真像素") if 材2 else None})
    else:
        判(ok3, "CO3（无 PIL 环境）图片走字节代理并写明", 材2[0]["content"].splitlines()[3] if 材2 else "")

    # CO5 只给文字摘要、不外发原图
    判("不是原图" in 材[0]["content"] and "未上传" not in 材[0]["content"]
       and len(材[0]["content"]) < 2000 and b"\x89PNG" not in 材[0]["content"].encode(),
       "CO5 材料是文字摘要、不含原图字节并标明非原图", len(材[0]["content"]))

    # CO6 文本路径不变 + 文本与图混合
    txt = os.path.join(TD, "说明.md")
    open(txt, "w", encoding="utf-8").write("这是一段说明文本，用于回归文本附件。")
    r3 = ca.load_attachments([txt, 图])
    判(len(r3["materials"]) == 2 and r3["materials"][0].get("维") is None
       and r3["materials"][1].get("模态") == "图",
       "CO6 文本与图片可同轮混合，文本行为不变", [m["title"] for m in r3["materials"]])

    # CO6b 目录展开含图
    sub = os.path.join(TD, "夹")
    os.makedirs(sub, exist_ok=True)
    open(os.path.join(sub, "a.txt"), "w", encoding="utf-8").write("夹内文本")
    图2 = os.path.join(sub, "b.png")
    open(图2, "wb").write(raw)
    r4 = ca.load_attachments([sub])
    判(len(r4["materials"]) == 2 and any(m.get("模态") == "图" for m in r4["materials"]),
       "CO6b 目录展开同时认文本与图片", [m["title"] for m in r4["materials"]])

    # CO4 图材料进同一份账（带五维），重复只加调用数
    bus = _载("bus_co", os.path.join(BASE, "接口总线服务.py"))
    d1, s1 = bus.chat_query("", [dict(材[0])])
    d2, s2 = bus.chat_query("", [dict(材[0])])
    入1 = (d1 or {}).get("图入流") or []
    入2 = (d2 or {}).get("图入流") or []
    ok4 = (s1 == 200 and len(入1) == 1 and isinstance(入1[0].get("维"), dict)           and 入1[0]["维"] and 入1[0].get("调用") is False
           and len(入2) == 1 and 入2[0].get("调用") is True)
    判(ok4, "CO4 图材料以源=真人进 W 带五维，重复=调用不涨权",
       {"一次": 入1[:1], "二次调用": (入2[0].get("调用") if 入2 else None)})

    # CO7 前台不新增权重操作：附件材料里没有可分排序的标量
    判(all("分" not in m for m in 材) and all("权" not in m for m in 材),
       "CO7 附件材料不带分/权字段（前台不操作权重）", sorted(材[0].keys()))

    print("\n通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
