# -*- coding: utf-8 -*-
"""公开素材实际落地：区分网页已取、直连失败、音频未下载和本地音频已核验。"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "公开素材实测_20270102"
sys.path.insert(0, str(ROOT))
from 记忆账 import 记忆账
from 可支配词条 import 挂载
from 素材入口 import 本地音乐, 登记

R = []


def 记(名, 条, 证):
    R.append({"项": 名, "过": bool(条), "证据": 证})
    print(("[过] " if 条 else "[不过] ") + 名 + " " +
          json.dumps(证, ensure_ascii=False, default=str)[:1800], flush=True)
    if not 条:
        raise AssertionError(名)


def 账态(账):
    p = Path(账.日志)
    return [账.入流总数, len(账.宿主.W), p.stat().st_size if p.exists() else 0]


def main():
    转交 = json.loads((OUT / "公开来源转交.json").read_text(encoding="utf-8"))
    wiki = 转交["维基百科"]
    commons = 转交["维基共享音乐"]
    记("P1 维基百科真实网页正文与版本来源已转交",
       wiki["获取状态"] == "PASS_WEB_FETCH" and len(wiki["正文"]) > 100
       and wiki["页面版本"] == 96261047 and wiki["来源URL"].startswith("https://zh.wikipedia.org/"),
       {"状态": wiki["获取状态"], "版本": wiki["页面版本"], "正文字符": len(wiki["正文"]),
        "来源证据": wiki["来源证据"]})
    记("P2 Commons真实音乐许可、作者、远程大小已取且未伪写本地READY",
       commons["获取状态"] == "METADATA_PASS_WEB_FETCH_BINARY_NOT_DOWNLOADED"
       and commons["权利"] == "CC0" and "Bach" in commons["作者"]
       and commons["素材"]["远程字节"] == 3548463
       and commons["素材"]["音频特征"]["状态"] == "UNKNOWN"
       and not commons["素材"]["文件"],
       {"权利": commons["权利"], "作者": commons["作者"],
        "远程字节": commons["素材"]["远程字节"], "音频特征": commons["素材"]["音频特征"]})

    音频路径 = ROOT / "榜样原件" / "A13_0.wav"
    local = 本地音乐(音频路径, 词条="项目音频A13_0", 权利="USER_OWNED")
    h = hashlib.sha256(音频路径.read_bytes()).hexdigest()
    记("P3 项目既有音频实算SHA256与ffprobe特征",
       local["素材"]["SHA256"] == h and local["素材"]["音频特征"]["状态"] == "READY"
       and local["素材"]["音频特征"]["采样率"] == 16000
       and local["素材"]["音频特征"]["声道"] == 1,
       {"SHA256": h, "字节": local["素材"]["字节"], "音频特征": local["素材"]["音频特征"]})

    data = Path(tempfile.mkdtemp(prefix="隔离账_", dir=OUT))
    os.environ["XIAOMOXING_DATA"] = str(data)
    账 = 记忆账(str(data))
    器 = 挂载(账)
    前 = 账态(账)
    w行 = 登记(器, wiki, 范围=("研究", "创作"), 别名=("AI",))
    c行 = 登记(器, commons, 范围=("创作",), 别名=("JS Bach", "BWV846"))
    a行 = 登记(器, local, 范围=("创作",))
    后 = 账态(账)
    记("P4 三条真实来源材料登记不改记忆账、不改W",
       前 == 后 == [0, 0, 0] and len(器.目录()["条目"]) == 3
       and all(x["词条自身无权"] for x in (w行, c行, a行)),
       {"前": 前, "后": 后, "词条": [w行["词条ID"], c行["词条ID"], a行["词条ID"]]})
    取 = 器.取用("人工智能与JS Bach和项目音频A13_0", 任务域="创作")
    记("P5 公开与项目材料只读检索不自动入流",
       取["命中"] == 3 and 账.入流总数 == 0 and 取["自动入流"] is False,
       {"命中": 取["命中"], "入流": 账.入流总数})

    ev = 器.发生事件("结合人工智能公开材料与巴赫音乐元数据，检查项目音频如何参与创作场域。",
                     [w行["词条ID"], c行["词条ID"], a行["词条ID"]], 任务域="创作",
                     源="真人", 权=0.6, 维={"创作任务": 0.4})
    场 = ev["场域集合"]
    记("P6 真实事件一次写入并构建三类材料同一场域集合",
       ev["事件数"] == 1 and ev["培养词条数"] == 3 and 账.入流总数 == 1
       and 场["权来源"] == "仅当前真实事件" and 场["词条自身无权"] is True
       and ev["事件"]["权"] == 0.6 and ev["事件"]["维"] == {"创作任务": 0.4}
       and wiki["正文"] not in 账.宿主.W and "可支配词条" not in ev["事件"]["维"],
       {"事件实例": ev["事件"]["事件实例"], "培养ID": [x["词条ID"] for x in 场["培养词条"]],
        "事件权": ev["事件"]["权"], "事件维": ev["事件"]["维"], "W数": len(账.宿主.W)})

    新账 = 记忆账(str(data))
    新器 = 挂载(新账)
    重放行 = [json.loads(x) for x in Path(新账.日志).read_text(encoding="utf-8").splitlines() if x.strip()]
    记("P7 隔离账跨进程重放保留完整培养引用而登记仍无权",
       len(重放行) == 1 and len((重放行[0].get("场域") or {}).get("培养词条") or []) == 3
       and len(新器.目录()["条目"]) == 3 and 新账.入流总数 == 1
       and wiki["正文"] not in 新账.宿主.W,
       {"重放行": len(重放行), "词条": len(新器.目录()["条目"]), "入流": 新账.入流总数})
    记("P8 百度百科403原样挂账且不登记伪正文",
       转交["百度百科"]["获取状态"] == "FAIL_HTTP_403"
       and all(x["来源"] != "百度百科" for x in 器.目录()["条目"]),
       转交["百度百科"])

    总 = {"状态": "PASS", "过": sum(x["过"] for x in R), "总": len(R),
          "范围": "公开材料转交与无权培养皿落地，不代表素材入口.py公网直连全部通过",
          "维基网页正文": "PASS", "Commons音乐元数据": "PASS",
          "Commons音频二进制": "NOT_DOWNLOADED_TLS_TIMEOUT", "百度百科": "FAIL_HTTP_403",
          "项目音频指纹与ffprobe": "PASS", "隔离账": str(data),
          "登记自动入流": False, "词条自身无权": True}
    (OUT / "公开素材落地_实测证据.json").write_text(
        json.dumps({"项": R, "汇总": 总}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(总, ensure_ascii=False))


if __name__ == "__main__":
    main()
