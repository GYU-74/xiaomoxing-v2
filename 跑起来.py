# -*- coding: utf-8 -*-
"""跑起来：把真实文本事件追加到纯局部唯一记忆账。

用法：
    python3 跑起来.py "一条真实事件"
    python3 跑起来.py --文件 事件.txt --落盘
    python3 跑起来.py --句 "第一件事" --句 "第二件事" --落盘

文件按非空行逐条入流。每次启动都会由当前记忆账自动执行“快照＋尾段”重放，
然后继续追加；没有新建细胞、空拍泵、旧存档或第二份事件日志。
``--落盘`` 只导出本次事件视图，唯一正本仍是 DATA/场域编程/记忆账.jsonl。
"""
import argparse
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)


def _事件(args):
    rows = []
    rows.extend(str(x or "").strip() for x in (args.句 or []) if str(x or "").strip())
    rows.extend(str(x or "").strip() for x in (args.文本 or []) if str(x or "").strip())
    for path in (args.文件 or []):
        with open(path, encoding="utf-8") as f:
            rows.extend(line.strip() for line in f if line.strip())
    if not rows:
        raise ValueError("没有可入流文本；请给 --句、位置文本或 --文件")
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description="纯局部唯一记忆账文本入流")
    parser.add_argument("文本", nargs="*")
    parser.add_argument("--句", action="append")
    parser.add_argument("--文件", action="append")
    parser.add_argument("--源", default="命令行训练")
    parser.add_argument("--落盘", action="store_true")
    args = parser.parse_args(argv)
    if any(str(x or "").strip().isdigit() for x in (args.文本 or [])):
        parser.error("旧拍数入口已删除；位置参数只接受真实文本，请用完整句子表达事件")
    try:
        rows = _事件(args)
        import 接口总线服务 as service
        result = service.训练文本(rows, 源=args.源)
        if args.落盘:
            result["落盘"] = service.落盘本次()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"状态": "ERROR", "错误": "%s: %s" % (type(exc).__name__, exc)},
                         ensure_ascii=False, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
