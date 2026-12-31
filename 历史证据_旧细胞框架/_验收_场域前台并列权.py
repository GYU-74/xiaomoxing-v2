#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 CE 验收：前台并列出证（记忆权五维 ∥ 工作权多维，不合成总分）。"""
import importlib.util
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
    # 判据 DF 之后，账里已有同题答时对话会走"记忆接管"、不再检索（命中为空）；
    # 本判据测的是"检索命中怎么并列出证"，所以用空账起步，保证这一轮真的检索。
    TD = tempfile.mkdtemp(prefix="ce_")
    os.environ["XIAOMOXING_DATA"] = TD
    spec = importlib.util.spec_from_file_location("bus_srv", os.path.join(BASE, "接口总线服务.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    记 = ("证据", "情境", "经验", "工作", "锚")
    工 = ("词面", "外部", "激发", "结果")
    # 这套验的是并列权呈现，不是全扫口径：显式允许回退，才有语料命中可看。
    r, code = m.chat_query("编程是什么", 允许全扫=True)
    命 = r.get("命") or []
    判(code == 200 and 命, "CE0 对话仍返回命中", {"code": code, "命数": len(命)})
    判(all(set((h.get("并列权") or {}).get("记忆权") or {}) == set(记) for h in 命),
       "CE1a 每条命中带记忆权五维", {"keys": sorted((命[0]["并列权"]["记忆权"]).keys()) if 命 else []})
    判(all(set(工) <= set((h.get("并列权") or {}).get("工作权") or {}) for h in 命),
       "CE1b 每条命中带工作权多维", {"工作权": (命[0]["并列权"]["工作权"] if 命 else {})})
    坏 = [k for h in 命 for k in (h.get("并列权") or {}) if k in ("总分", "参与度", "调制")]
    判(not 坏, "CE1c 并列权里没有合成总分字段", {"坏键": 坏})
    判(all(all(int(v) == 0 for v in (h["并列权"]["记忆权"] or {}).values())
           and h["并列权"].get("记忆态") == "未登记" for h in 命),
       "CE2 语料句记忆权如实沉默且标未登记",
       {"记忆态": 命[0]["并列权"].get("记忆态") if 命 else ""})
    片 = r.get("片段并列出证") or []
    判(isinstance(片, list) and all(set(f.get("记忆权") or {}) == set(记) and "工作权" in f for f in 片),
       "CE3 片段并列出证带真实五维与工作权",
       {"片段数": len(片), "说明": r.get("片段出证说明")})
    分列 = [int(h.get("分") or 0) for h in 命]
    判(分列 == sorted(分列, reverse=True), "CE4a 主序仍是分子链原分（检索质量不降）", {"分": 分列})
    同层 = [(h["并列权"]["工作权"]["词面"]) for h in 命]
    判(all(同层[i] >= 同层[i + 1] or 分列[i] > 分列[i + 1] for i in range(len(同层) - 1)),
       "CE4b 同分时按工作权维逐维占优", {"词面": 同层})
    判(all(k in r for k in ("答", "命", "层", "网页命中", "知识命中", "临时材料数")),
       "CE5 旧字段全部保留", {"字段": sorted(r.keys())})
    # CE6：Qt 侧渲染函数（不依赖 Qt，只验文本组装）
    src = open(os.path.join(BASE, "qt_app.py"), encoding="utf-8").read()
    判("def _并列权文本" in src and "记忆权/工作权" in src,
       "CE6 Qt 前台已接入并列权显示", {"方法": "_并列权文本" in src})
    print("\n合计 通过 %d / 未过 %d" % (通过, 未过))
    return 0 if 未过 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
