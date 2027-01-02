# -*- coding: utf-8 -*-
"""可支配词条：词条无权，只作培养皿；真实事件发生时才构建场域集合。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from 记忆账 import 记忆账
from 可支配词条 import 挂载

R = []


def 记(名, 条, 证):
    R.append({"项": 名, "过": bool(条), "证据": 证})
    print(("[过] " if 条 else "[不过] ") + 名 + " " +
          json.dumps(证, ensure_ascii=False, default=str)[:1600], flush=True)
    if not 条:
        raise AssertionError(名)


def main():
    data = Path(tempfile.mkdtemp(prefix="可支配词条_"))
    os.environ["XIAOMOXING_DATA"] = str(data)
    账 = 记忆账(str(data))
    器 = 挂载(账)
    基 = (账.入流总数, len(账.宿主.W), Path(账.日志).stat().st_size if Path(账.日志).exists() else 0)

    wiki = 器.登记("开放记忆模型", "开放记忆模型是一种持续使用真实事件形成记忆的模型设想。",
                   来源="维基百科", 来源URL="https://example.wikipedia.org/wiki/Open_memory",
                   权利="CC-BY-SA-4.0", 作者="Wikipedia contributors", 别名=("开放记忆",))
    baidu = 器.登记("章鱼的触手", "章鱼具有可用于感知与操作的腕。",
                    来源="百度百科", 来源URL="https://baike.baidu.com/item/章鱼", 权利="UNKNOWN")
    music = 器.登记("公共领域练习曲", "音乐素材培养皿：公共领域练习曲",
                    来源="维基共享资源", 来源URL="https://example.commons.org/audio.ogg",
                    权利="PUBLIC_DOMAIN", 类型="音乐素材", 范围=("创作",),
                    素材={"SHA256": "a" * 64, "音频特征": {
                        "状态": "READY", "时长秒": 12.5, "采样率": 44100, "声道": 2}})
    后 = (账.入流总数, len(账.宿主.W), Path(账.日志).stat().st_size if Path(账.日志).exists() else 0)
    记("L1 三类词条登记不改记忆账、不改W、不写事件", 基 == 后 == (0, 0, 0),
       {"前": 基, "后": 后, "培养皿存在": 器.件.exists()})
    记("L2 词条自身无权且权利UNKNOWN不阻止培养使用",
       all(x["词条自身无权"] and x["可支配"] for x in (wiki, baidu, music)),
       {"百科": wiki["状态"], "百度": baidu["状态"], "音乐": music["状态"]})
    记("L3 音乐素材保留可复算指纹与音频特征",
       re.fullmatch(r"[0-9a-f]{64}", music["素材"]["SHA256"]) is not None
       and music["素材"]["音频特征"]["采样率"] == 44100,
       music["素材"])

    取 = 账.视图("可支配词条", "请用开放记忆模型解释", 任务域="研究")
    记("L4 检索只返回培养材料且不自动入流",
       取["命中"] == 1 and 取["自动入流"] is False and 账.入流总数 == 0
       and 取["条目"][0]["词条自身无权"] is True,
       {"命中": 取["命中"], "入流": 账.入流总数})
    记("L5 任务域只约束培养使用，不给词条赋权",
       器.取用("公共领域练习曲", 任务域="创作")["命中"] == 1
       and 器.取用("公共领域练习曲", 任务域="数学")["命中"] == 0
       and 账.入流总数 == 0, {"音乐范围": music["范围"]})

    停 = 器.支配(baidu["词条ID"], "暂停", 原因="本轮不用")
    记("L6 停用只改培养皿状态，不写记忆账且历史保留",
       停["状态"] == "候选" and 停["历史保留"] and 停["写入记忆账"] is False
       and 器.取用("章鱼的触手")["命中"] == 0 and 账.入流总数 == 0, 停)
    恢 = 器.支配(baidu["词条ID"], "恢复", 原因="新事件需要")
    记("L7 恢复是培养皿新记录，不删除旧停用记录",
       恢["状态"] == "可支配" and 器.目录(含历史=True)["历史数"] == 5
       and 账.入流总数 == 0, 恢)

    组 = 器.组合([wiki["词条ID"], music["词条ID"]], 任务="开放记忆音乐场景")
    记("L8 组合只形成引用，不拼原文、不赋权、不入流",
       len(组["引用"]) == 2 and 组["原文拼接"] is False and 组["词条自身无权"]
       and 组["自动入流"] is False and 账.入流总数 == 0, 组)

    ev = 器.发生事件("为开放记忆模型设计一段音乐交互。", [wiki["词条ID"], music["词条ID"]],
                     任务域="创作", 源="真人", 权=0.7, 维={"用户目标": 0.3})
    行, 场 = ev["事件"], ev["场域集合"]
    记("L9 真实事件发生时培养皿构建同一场域集合",
       ev["事件数"] == 1 and ev["培养词条数"] == 2 and len(场["培养词条"]) == 2
       and 场["词条自身无权"] and 场["权来源"] == "仅当前真实事件",
       {"场域键": sorted(场), "培养ID": [x["词条ID"] for x in 场["培养词条"]]})
    记("L10 事件权只属于事件，词条正文与词条维均未进W",
       行["权"] == 0.7 and 行["维"] == {"用户目标": 0.3}
       and wiki["正文"] not in 账.宿主.W and music["正文"] not in 账.宿主.W
       and "可支配词条" not in (行.get("维") or {}),
       {"事件权": 行["权"], "事件维": 行["维"], "W数": len(账.宿主.W)})

    前史 = 器.目录(含历史=True)["历史数"]
    再 = 器.发生事件("再次设计同一音乐交互。", [wiki["词条ID"]], 源="真人", 权=0.4)
    记("L11 每次真实事件是新事件，培养皿不复制词条、不加词条权",
       再["事件"]["事件实例"] != 行["事件实例"] and 账.入流总数 == 2
       and 器.目录(含历史=True)["历史数"] == 前史,
       {"事件1": 行["事件实例"], "事件2": 再["事件"]["事件实例"], "培养史": 前史})

    新账 = 记忆账(str(data))
    新器 = 挂载(新账)
    重放行 = [json.loads(x) for x in Path(新账.日志).read_text(encoding="utf-8").splitlines() if x.strip()]
    记("L12 跨进程重放保留事件场域而词条仍无W",
       len(新器.目录()["条目"]) == 3 and len(重放行) == 2
       and all((x.get("场域") or {}).get("词条自身无权") for x in 重放行)
       and wiki["正文"] not in 新账.宿主.W and music["正文"] not in 新账.宿主.W,
       {"重放行": len(重放行), "词条": len(新器.目录()["条目"]), "W数": len(新账.宿主.W)})

    新版 = 新器.登记("开放记忆模型", "开放记忆模型的修订培养材料。",
                     来源="维基百科", 来源URL=wiki["来源URL"], 权利="CC-BY-SA-4.0")
    记("L13 内容变化形成新词条版本且旧版不归零",
       新版["词条ID"] != wiki["词条ID"] and len(新器.目录()["条目"]) == 4
       and 新器._找(wiki["词条ID"])["正文"] == wiki["正文"], {"旧": wiki["词条ID"], "新": 新版["词条ID"]})
    前 = 账.入流总数
    try:
        新器.登记("缺来源", "缺来源URL", 来源="维基百科", 来源URL="")
        拒 = False
    except ValueError:
        拒 = True
    记("L14 缺必要来源字段拒登记且仍不碰记忆账", 拒 and 账.入流总数 == 前, {"拒": 拒})

    总 = {"状态": "PASS", "过": sum(x["过"] for x in R), "总": len(R),
          "词条自身无权": True, "登记自动入流": False, "第二事实库": False}
    print(json.dumps(总, ensure_ascii=False))
    (HERE / "可支配词条_实测证据.json").write_text(
        json.dumps({"项": R, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
