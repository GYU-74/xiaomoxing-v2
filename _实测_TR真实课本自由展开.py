# -*- coding: utf-8 -*-
"""完整 TR 副本的真实课本展开实测；只写临时账，不触生产记忆与权重。"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)


def main():
    根 = tempfile.mkdtemp(prefix="tr_real_book_expand_")
    os.environ["XIAOMOXING_DATA"] = 根
    try:
        import 接口总线服务 as s
        账 = s._记账()
        课本 = sorted(x for x in os.listdir(os.path.join(BASE, "榜样原件"))
                     if x.startswith("课本_") and x.endswith(".md"))
        入流数 = 0
        空维 = 0
        题数 = {}
        t0 = time.time()
        for 名 in 课本:
            题 = "课本:" + 名
            with open(os.path.join(BASE, "榜样原件", 名), encoding="utf-8") as f:
                文们 = [x.strip() for x in f if x.strip()]
            题数[题] = len(文们)
            for 文 in 文们:
                维, _ = s._先分解(文)
                if not 维:
                    空维 += 1
                账.入流(文, 源="榜样", 题=题, 维=维 or None)
                入流数 += 1
        建账秒 = time.time() - t0

        候选 = [a for a in 账.宿主.缓
                if a.源 == "榜样" and a.态 == "活" and "记忆" in a.文]
        if not 候选:
            候选 = [a for a in 账.宿主.缓 if a.源 == "榜样" and a.态 == "活"]
        if not 候选:
            raise RuntimeError("真实课本没有形成活事件")
        a = 候选[0]
        种子 = {"event_id": 账.宿主.事件ID(a), "文": a.文, "source_pin": 账.宿主.事件ID(a)}

        t1 = time.time()
        展开 = s.自由展开址箱(账, [种子], 问="记忆")
        展开痕 = getattr(展开, "痕迹", {})
        展开秒 = time.time() - t1
        直接 = [h for h in 展开 if h.get("址箱直接命中")]
        问维 = {}
        for h in 直接:
            for k, v in (h.get("自身维") or {}).items():
                问维[k] = float(v)
        组合, 组合权 = s.组合维(问维, [h.get("展开维") or {} for h in 展开])
        答, 排列 = s.排列答(展开, 组合权, 组合)

        维册 = {}
        题并列 = {}
        for h in 展开:
            维册.update(h.get("并列维") or {})
            式表 = (h.get("原处展开") or {}).get("并列式") or []
            子 = (式表[0].get("子事件") or []) if 式表 else []
            if 子:
                题并列[str(子[0].get("题") or "")] = int((h.get("原处展开") or {}).get("并列数") or 0)
        覆盖子事件 = {eid for x in 排列 for eid in (x.get("子事件") or [])}
        展开事件 = {h.get("event_id") for h in 展开}
        不同组合权 = sorted({float(x.get("权重") or 0.0) for x in 组合权})
        不同当前权 = sorted({float(h.get("当前浮点权") or 0.0) for h in 展开})
        检查 = {
            "真实课本非空": len(课本) == 10 and 入流数 > 0,
            "一个种子发生关联展开": len(直接) == 1 and len(展开) > 1,
            "真实账含多并列式事件": any(v > 1 for v in 题并列.values()),
            "展开事件全部进入组答": 展开事件 <= 覆盖子事件,
            "每个关联并列式只渲染一维": len({x.get("并列式") for x in 排列}) == len(排列),
            "组合排列形成答案": bool(组合) and bool(答) and len(组合权) == len(展开),
            "成答即停而非全账展开": (展开痕.get("停止") == "answer_found"
                                      and len(展开) < len(账.宿主.缓)
                                      and int(展开痕.get("未展开前沿") or 0) > 0),
            "权值不是单一固定值": len(不同组合权) > 1 and len(不同当前权) > 1,
        }
        汇总 = {
            "通过": all(检查.values()),
            "课本数": len(课本),
            "课本原始行数": 入流数,
            "编码空维行数": 空维,
            "账内事件数": len(账.宿主.缓),
            "倒排文数": len(账.索引),
            "直接事件数": len(直接),
            "自由展开事件数": len(展开),
            "当场并列式维数": len(维册),
            "组答渲染维数": len(排列),
            "多维题数": sum(1 for v in 题并列.values() if v > 1),
            "单题最大并列维数": max(题并列.values(), default=0),
            "不同当前浮点权数": len(不同当前权),
            "不同组合权数": len(不同组合权),
            "组合权最小值": min(不同组合权, default=0.0),
            "组合权最大值": max(不同组合权, default=0.0),
            "答案字符数": len(答),
            "答案SHA256": hashlib.sha256(答.encode("utf-8")).hexdigest(),
            "建账秒": round(建账秒, 6),
            "展开秒": round(展开秒, 6),
            "全库检索": False,
            "路径": "课本逐行入流→题／拍并列式→分子倒排与子事件自由展开→组合→子事件组答",
            "停止": 展开痕.get("停止", "UNKNOWN"),
            "成答事件": 展开痕.get("成答事件", ""),
            "未展开前沿": int(展开痕.get("未展开前沿") or 0),
            "生产权重": "未触碰；全部写入临时目录",
        }
        证据 = {"汇总": 汇总, "检查": 检查, "种子": 种子, "展开停止痕": 展开痕,
                "每题原始行数": 题数, "展开后每题并列维数": 题并列,
                "当前浮点权样例": 不同当前权[:20], "组合权样例": 不同组合权[:20],
                "排列样例": 排列[:12]}
        with open(os.path.join(BASE, "TR真实课本自由展开_实测证据.json"), "w", encoding="utf-8") as f:
            json.dump(证据, f, ensure_ascii=False, indent=2)
        print(json.dumps(汇总, ensure_ascii=False, indent=2))
        return 0 if 汇总["通过"] else 1
    finally:
        shutil.rmtree(根, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
