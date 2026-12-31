# -*- coding: utf-8 -*-
"""投喂 · 把新材料加进榜样清单（只用标准库）。

用法（在本目录敲）:
    python3 投喂.py 文件1 [文件2 ...]            # 按扩展名自动认模态
    python3 投喂.py --模态 文 我的教材.md         # 手动指定模态（图/声/文）
    python3 投喂.py --列出                       # 看当前清单
    python3 投喂.py --移除 关键词                 # 按路径关键词移除条目

做三件事: 把文件复制进 榜样原件/ → 算字节数与 sha256 → 追加进 04_榜样输入清单.json。
旧清单先备份成 04_榜样输入清单.backup_<时间>.json，不覆盖丢失。
加完可用 跑起来.py --文件 文本.md --落盘 把真实文本逐行加入唯一记忆账。
口径: 材料只作场外刺激，外部字节进式身数=0，这条不因投喂而改变。
"""
import os, sys, json, shutil, hashlib, time

BASE = os.path.dirname(os.path.abspath(__file__))
MAN = os.path.join(BASE, "04_榜样输入清单.json")
DIR = os.path.join(BASE, "榜样原件")
EXT = {".jpg": "图", ".jpeg": "图", ".png": "图", ".gif": "图", ".bmp": "图", ".webp": "图",
       ".wav": "声", ".mp3": "声", ".flac": "声", ".ogg": "声", ".m4a": "声",
       ".md": "文", ".txt": "文", ".py": "文", ".json": "文", ".csv": "文", ".html": "文"}

def load():
    return json.load(open(MAN, encoding="utf-8"))

def save(ms):
    stamp = time.strftime("%Y%m%d_%H%M%S")
    bak = MAN.replace(".json", ".backup_%s.json" % stamp)
    n = 1
    while os.path.exists(bak):
        bak = MAN.replace(".json", ".backup_%s_%d.json" % (stamp, n))
        n += 1
    if os.path.isfile(MAN):
        shutil.copy2(MAN, bak)
    tmp = MAN + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(ms, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, MAN)
    return bak

def 登记(files, forced=None):
    """复制并登记文件，CLI 与 HTTP 投喂共用。

    返回：新增路径列表、新增登记条目、跳过/无效明细、清单与备份路径。
    跳过与无效的每一项均为 {"文件": 原始路径, "原因": 中文说明}。
    """
    if forced not in (None, "图", "声", "文"):
        raise ValueError("模态只能是 图/声/文")
    ms = load()
    if not isinstance(ms, list) or any(not isinstance(m, dict) for m in ms):
        raise ValueError("04_榜样输入清单.json 必须是对象数组")
    os.makedirs(DIR, exist_ok=True)
    added, added_sources, updated, updated_sources = [], [], [], []
    items, skipped, invalid = [], [], []

    def reject(src, reason, bad=False):
        row = {"文件": src, "原因": reason}
        skipped.append(row)
        if bad:
            invalid.append(row)

    for src in files:
        src = os.path.abspath(os.fspath(src))
        if not os.path.isfile(src):
            reject(src, "找不到文件", True)
            continue
        mod = forced or EXT.get(os.path.splitext(src)[1].lower())
        if mod is None:
            reject(src, "认不出模态，请指定 图/声/文", True)
            continue
        name = os.path.basename(src)
        dst = os.path.join(DIR, name)
        copied = False
        try:
            # 先按源内容去重，避免为重复件制造临时副本。
            b = open(src, "rb").read()
            h = hashlib.sha256(b).hexdigest()
            same = next((m for m in ms if m.get("sha256") == h), None)
            if same is not None:
                reject(src, "同内容已登记：%s" % same.get("path", h[:16]))
                continue

            def registered(candidate):
                rel_candidate = "榜样原件/" + os.path.basename(candidate)
                return any(m.get("path") == rel_candidate for m in ms)

            same_path = os.path.abspath(dst) == src
            old_record = next((m for m in ms
                               if same_path and m.get("path") == "榜样原件/" + name), None)
            # 外部来源遇到同名文件/登记路径要换名；已登记的内部原件被编辑
            # 后只更新该条 bytes/sha256，避免同一路径存在多条矛盾哈希。
            if old_record is not None:
                old_record.update({"bytes": len(b), "sha256": h, "sha16": h[:16],
                                   "modality": mod})
                updated.append(old_record["path"])
                updated_sources.append(src)
                items.append(dict(old_record))
                continue
            if not same_path and (os.path.exists(dst) or registered(dst)):
                stem, ext = os.path.splitext(name)
                stamp = time.strftime("%Y%m%d_%H%M%S")
                dst = os.path.join(DIR, "%s_%s%s" % (stem, stamp, ext))
                n = 1
                while os.path.exists(dst) or registered(dst):
                    dst = os.path.join(DIR, "%s_%s_%d%s" % (stem, stamp, n, ext))
                    n += 1
            if os.path.abspath(dst) != src:
                shutil.copy2(src, dst)
                copied = True
                b2 = open(dst, "rb").read()
                h2 = hashlib.sha256(b2).hexdigest()
                if h2 != h:
                    raise OSError("复制后内容哈希不一致，请重试")
                b, h = b2, h2
            rel = "榜样原件/" + os.path.basename(dst)
            item = {"path": rel, "bytes": len(b), "sha256": h,
                    "sha16": h[:16], "modality": mod}
            ms.append(item)
            added.append(rel)
            added_sources.append(src)
            items.append(item)
        except (OSError, ValueError) as e:
            if copied:
                try: os.remove(dst)
                except OSError: pass
            reject(src, "读取或复制失败：%s" % e, True)

    changed = bool(added or updated)
    bak = save(ms) if changed else None
    return {"新增": added, "新增来源": added_sources,
            "更新": updated, "更新来源": updated_sources, "条目": items,
            "跳过": skipped, "无效": invalid, "清单": ms, "备份": bak}

def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__); return
    ms = load()
    if args[0] == "--列出":
        for k, m in enumerate(ms):
            print("[%d] %s  %s  %d字节  %s" % (k, m["modality"], m["path"], m["bytes"], m["sha16"]))
        print("共 %d 件" % len(ms)); return
    if args[0] == "--移除":
        key = args[1]
        keep = [m for m in ms if key not in m["path"]]
        if len(keep) == len(ms):
            print("没有路径含「%s」的条目，未改动。" % key); return
        bak = save(keep)
        print("移除 %d 件，剩 %d 件；旧清单备份: %s" % (len(ms) - len(keep), len(keep), os.path.basename(bak)))
        print("注意: 只从清单移除，榜样原件/ 里的文件本体未删。"); return
    forced = None
    if args[0] == "--模态":
        forced = args[1]; args = args[2:]
        if forced not in ("图", "声", "文"):
            print("模态只能是 图/声/文"); return
    r = 登记(args, forced)
    new_items = [m for m in r["条目"] if m["path"] in set(r["新增"])]
    for rel, item in zip(r["新增"], new_items):
        print("加入 [%s] %s  %d字节  %s" % (
            item["modality"], rel, item["bytes"], item["sha16"]))
    for rel in r["更新"]:
        print("更新登记: %s" % rel)
    for row in r["跳过"]:
        print("跳过: %s（%s）" % (row["文件"], row["原因"]))
    if r["新增"] or r["更新"]:
        print("清单现有 %d 件；旧清单备份: %s" % (
            len(r["清单"]), os.path.basename(r["备份"])))
        print("文本续练: python3 跑起来.py --文件 文本.md --落盘")
    else:
        print("没有新增条目，清单未改动。")

if __name__ == "__main__":
    main()
