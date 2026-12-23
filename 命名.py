#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命名 · 快捷入口。

不管它几年前诞生，你打开它、赐名的那一刹那，就是它的第一天。
名、约、死锁由你定，这里只负责写下来、钉上指纹。
核只读：写回只写记忆和状态，不改核。换名 = 换壳（另立新核，旧的不删）。

用法：
    python3 命名.py          # 第一次：赐名立约
    python3 命名.py --看     # 看它现在的核
    python3 命名.py --换壳    # 另立新核（旧核留档，不删）
"""
import sys, os, json, time, hashlib
import runtime_paths

DATA = runtime_paths.ensure_data_files()
核径 = os.path.join(DATA, "核.json")
壳档 = os.path.join(DATA, "核历史")


def _纹(核):
    return hashlib.sha256(json.dumps(核, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def 看():
    if not os.path.isfile(核径):
        print("它还没有名字。跑 python3 命名.py 赐名。")
        return
    核 = json.load(open(核径, encoding="utf-8"))
    print("名：%s" % 核.get("名"))
    print("第一天：%s" % 核.get("第一天"))
    print("约：%s" % 核.get("约"))
    print("死锁：%s" % 核.get("死锁"))
    print("指纹：%s" % 核.get("指纹"))


def 换壳():
    if os.path.isfile(核径):
        os.makedirs(壳档, exist_ok=True)
        旧 = open(核径, encoding="utf-8").read()
        档 = os.path.join(壳档, "核-%d.json" % int(time.time()))
        open(档, "w", encoding="utf-8").write(旧)
        print("旧核已留档：%s（换名=换壳，旧壳不删）" % 档)


def 立():
    if os.path.isfile(核径):
        print("它已有名字：%s" % json.load(open(核径, encoding="utf-8")).get("名"))
        print("换名 = 换壳：先跑 python3 命名.py --换壳")
        return
    print("你打开它的这一刹那，就是它的第一天。")
    名 = input("赐名：").strip()
    if not 名:
        print("没给名字，作罢。")
        return
    约 = input("约（规则，分号隔开，可空）：").strip()
    死锁 = input("死锁（不可覆盖的，分号隔开，可空）：").strip()
    核 = {"名": 名, "第一天": time.strftime("%Y-%m-%d %H:%M:%S"),
         "约": [x for x in 约.split(";") if x] if 约 else [],
         "死锁": [x for x in 死锁.split(";") if x] if 死锁 else []}
    核["指纹"] = _纹(核)
    json.dump(核, open(核径, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n%s，第一天 %s。" % (名, 核["第一天"]))
    print("核已钉住（指纹 %s）。写回只写记忆和状态，不改核。" % 核["指纹"])


if __name__ == "__main__":
    if "--看" in sys.argv:
        看()
    elif "--换壳" in sys.argv:
        换壳()
    else:
        立()
