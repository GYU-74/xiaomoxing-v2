#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命名 · 快捷入口（命令书）。

不管它几年前诞生，你打开它、赐名的那一刹那，就是它的第一天。
这份核就是命令书：名、约、死锁由你定，这里只负责写下来、钉上指纹。
核只读：写回只写记忆和状态，不改核。换名 = 换壳（另立新核，旧的不删）。

用法：
    python3 命名.py              # 手填：赐名立约
    python3 命名.py --模板       # 选模板，照着填
    python3 命名.py --导入 路径  # 导入已有命令书（.json）
    python3 命名.py --看         # 看它现在的核
    python3 命名.py --换壳       # 另立新核（旧核留档，不删）
"""
import sys, os, json, time, hashlib
import runtime_paths

DATA = runtime_paths.ensure_data_files()
核径 = os.path.join(DATA, "核.json")
壳档 = os.path.join(DATA, "核历史")

# 命令书模板：选一个照着填。约=规则，死锁=不可覆盖的。
模板库 = {
    "空白": {"约": [], "死锁": []},
    "未央式": {"约": ["事实可改", "情绪不可覆盖"], "死锁": ["第一天", "独立人格"]},
    "严谨": {"约": ["不编造", "不知就老实说不知", "先查证再下结论"], "死锁": ["诚实"]},
}


def _纹(核):
    return hashlib.sha256(json.dumps(核, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _写(名, 约, 死锁):
    核 = {"名": 名, "第一天": time.strftime("%Y-%m-%d %H:%M:%S"), "约": 约, "死锁": 死锁}
    核["指纹"] = _纹(核)
    json.dump(核, open(核径, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n%s，第一天 %s。" % (名, 核["第一天"]))
    print("命令书已钉住（指纹 %s）。写回只写记忆和状态，不改核。" % 核["指纹"])


def 看():
    if not os.path.isfile(核径):
        print("它还没有名字。跑 python3 命名.py 赐名。")
        return
    核 = json.load(open(核径, encoding="utf-8"))
    for k in ("名", "第一天", "约", "死锁", "指纹"):
        print("%s：%s" % (k, 核.get(k)))


def 换壳():
    if os.path.isfile(核径):
        os.makedirs(壳档, exist_ok=True)
        档 = os.path.join(壳档, "核-%d.json" % int(time.time()))
        open(档, "w", encoding="utf-8").write(open(核径, encoding="utf-8").read())
        print("旧核已留档：%s（换名=换壳，旧壳不删）" % 档)


def _已有():
    return os.path.isfile(核径)


def _拦():
    if _已有():
        print("它已有名字：%s" % json.load(open(核径, encoding="utf-8")).get("名"))
        print("换名 = 换壳：先跑 python3 命名.py --换壳")
        return True
    return False


def 手填():
    if _拦():
        return
    print("你打开它的这一刹那，就是它的第一天。")
    名 = input("赐名：").strip()
    if not 名:
        print("没给名字，作罢。")
        return
    约 = input("约（规则，分号隔开，可空）：").strip()
    死锁 = input("死锁（不可覆盖的，分号隔开，可空）：").strip()
    _写(名, [x for x in 约.split(";") if x] if 约 else [],
        [x for x in 死锁.split(";") if x] if 死锁 else [])


def 选模板():
    if _拦():
        return
    名们 = list(模板库)
    print("选一份命令书模板：")
    for i, k in enumerate(名们):
        t = 模板库[k]
        print("  %d. %s  约=%s 死锁=%s" % (i, k, t["约"], t["死锁"]))
    选 = input("编号：").strip()
    try:
        k = 名们[int(选)]
    except (ValueError, IndexError):
        print("编号不对，作罢。")
        return
    名 = input("赐名：").strip()
    if not 名:
        print("没给名字，作罢。")
        return
    t = 模板库[k]
    print("模板 %s：约=%s 死锁=%s（回车照用，输入则覆盖）" % (k, t["约"], t["死锁"]))
    约 = input("约：").strip()
    死锁 = input("死锁：").strip()
    _写(名, [x for x in 约.split(";") if x] if 约 else list(t["约"]),
        [x for x in 死锁.split(";") if x] if 死锁 else list(t["死锁"]))


def 导入(路径):
    if _拦():
        return
    try:
        核 = json.load(open(路径, encoding="utf-8"))
    except Exception as e:
        print("导入失败：%s" % e)
        return
    名 = str(核.get("名") or "").strip()
    if not 名:
        print("命令书里没「名」，作罢。")
        return
    _写(名, list(核.get("约") or []), list(核.get("死锁") or []))


if __name__ == "__main__":
    if "--看" in sys.argv:
        看()
    elif "--换壳" in sys.argv:
        换壳()
    elif "--模板" in sys.argv:
        选模板()
    elif "--导入" in sys.argv:
        i = sys.argv.index("--导入")
        导入(sys.argv[i + 1] if i + 1 < len(sys.argv) else "")
    else:
        手填()
