# -*- coding: utf-8 -*-
"""扩样：生成几百片「代码/表格」片段，供大库实测使用（不改进种子文件，不动默认库）。

每片都是能真跑的函数（frag_add 带 probe 自检），fin/fout 只用种子库已有的四种类型
str / list[str] / list[list[str]] / dict，这样任意任务都能组出类型链。
"""
import json
import os

列0 = ["地区", "城市", "部门", "类别", "渠道", "门店"]
列1 = ["月份", "日期", "季度", "年份", "周次", "批次"]
列2 = ["金额", "销量", "数量", "成本", "利润", "单价"]
种子名 = {"读文本并按行拆分", "按逗号拆列", "统计行列数", "输出 JSON", "按地区汇总金额",
          "金额列求和", "清洗空行与重复行", "输出列表 JSON", "按月份汇总金额",
          "取金额列最大值", "转成 Markdown 表格"}

表样例 = "[['地区', '月份', '金额'], ['东', '1', '10'], ['南', '2', '20']]"
表样例2 = "[['地区', '月份', '金额'], ['东', '1', '10'], ['东', '2', '20'], ['南', '1', '30']]"
行样例 = "['地区,月份,金额', '东,1,10', '南,2,20']"
字典样例 = "{'东': 30, '南': 70}"


def _f(feature, name, need, fin, fout, code, source="", probe=""):
    return {"feature": feature, "name": name, "need": need, "fin": fin, "fout": fout,
            "code": code, "source": source, "probe": probe}


def 生成():
    out = []

    # ---------- A 读入（str -> list[str]，带 source 才能作起点） ----------
    A = [
        ("读文本并按字符逐行", "读取 文本 分行 逐行", "text.splitlines()"),
        ("读文本保留空行", "读取 文本 保留 空行", "text.splitlines()"),
        ("读文本按换行符切", "读取 文本 换行符 切分", "text.split('\\n')"),
        ("读文本按段落切分", "读取 文本 段落 切分", "[p for p in text.split('\\n\\n') if p]"),
        ("读文本去掉首尾空白", "读取 文本 去掉 首尾 空白", "text.strip().splitlines()"),
        ("读文本转大写再分行", "读取 文本 大写 分行", "text.upper().splitlines()"),
        ("读文本去空行再分词", "读取 文本 空行 分词", "[x for x in text.splitlines() if x.strip()]"),
    ]
    src = 'Path(sys.argv[1]).read_text(encoding="utf-8")'
    for name, need, expr in A:
        code = ("import sys\nfrom pathlib import Path\n\n\ndef read_text(text: str) -> list[str]:\n"
                "    return %s\n" % expr)
        out.append(_f("代码/表格", name, need, "str", "list[str]", code, src, "'a\\nb'"))

    # ---------- B 拆列（list[str] -> list[list[str]]） ----------
    for 名, 需, 表达式 in [
        ("按逗号拆列", "表格 分行 拆分 逗号 列", "[line.split(',') for line in lines]"),
        ("按分号拆列", "表格 分行 拆分 分号 列", "[line.split(';') for line in lines]"),
        ("按制表符拆列", "表格 分行 拆分 制表符 列", "[line.split('\\t') for line in lines]"),
        ("按竖线拆列", "表格 分行 拆分 竖线 列", "[line.split('|') for line in lines]"),
        ("按空格拆列", "表格 分行 拆分 空格 列", "[line.split() for line in lines]"),
        ("按冒号拆列", "表格 分行 拆分 冒号 列", "[line.split(':') for line in lines]"),
        ("按顿号拆列", "表格 分行 拆分 顿号 列", "[line.split('、') for line in lines]"),
        ("按斜杠拆列", "表格 分行 拆分 斜杠 列", "[line.split('/') for line in lines]"),
        ("按等号拆列", "表格 分行 拆分 等号 列", "[line.split('=') for line in lines]"),
        ("按下划线拆列", "表格 分行 拆分 下划线 列", "[line.split('_') for line in lines]"),
        ("按逗号拆列去空格", "表格 分行 拆列 去空格", "[[c.strip() for c in line.split(',')] for line in lines]"),
        ("按逗号拆列取前三列", "表格 分行 拆列 前三列", "[line.split(',')[:3] for line in lines]"),
        ("按逗号拆列取前两列", "表格 分行 拆列 前两列", "[line.split(',')[:2] for line in lines]"),
        ("按逗号拆列去尾空列", "表格 分行 拆列 去尾 空列", "[[c for c in line.split(',') if c] for line in lines]"),
        ("按空白拆列", "表格 分行 拆列 空白", "[[c for c in line.split() if c] for line in lines]"),
        ("按逗号拆列去表头", "表格 分行 拆列 去表头", "[line.split(',') for line in lines[1:]]"),
        ("按分号拆列去空格", "表格 分行 拆列 分号 去空格", "[[c.strip() for c in line.split(';')] for line in lines]"),
        ("按竖线拆列去空格", "表格 分行 拆列 竖线 去空格", "[[c.strip() for c in line.split('|')] for line in lines]"),
        ("按制表符拆列去空格", "表格 分行 拆列 制表符 去空格", "[[c.strip() for c in line.split('\\t')] for line in lines]"),
        ("按逗号拆列转小写", "表格 分行 拆列 小写", "[[c.lower() for c in line.split(',')] for line in lines]"),
        ("按逗号拆列去空行", "表格 分行 拆列 去空行", "[line.split(',') for line in lines if line.strip()]"),
        ("按逗号拆列取末两列", "表格 分行 拆列 末两列", "[line.split(',')[-2:] for line in lines]"),
        ("按逗号拆列取首列", "表格 分行 拆列 首列", "[[line.split(',')[0]] for line in lines]"),
        ("按逗号拆列加序号", "表格 分行 拆列 序号", "[[str(i)] + line.split(',') for i, line in enumerate(lines, 1)]"),
    ]:
        out.append(_f("代码/表格", 名, 需, "list[str]", "list[list[str]]",
                      "def to_rows(lines: list[str]) -> list[list[str]]:\n    return %s\n" % 表达式,
                      "", 行样例))

    # ---------- C 清洗（list[list[str]] -> list[list[str]]） ----------
    for 名, 需, 表达式 in [
        ("去表头行", "清洗 去表头 表格", "rows[1:]"),
        ("去首列", "清洗 去首列 表格", "[r[1:] for r in rows]"),
        ("去末列", "清洗 去末列 表格", "[r[:-1] for r in rows]"),
        ("去第二列", "清洗 去第二列 表格", "[[c for i, c in enumerate(r) if i != 1] for r in rows]"),
        ("去第一列", "清洗 去第一列 表格", "[[c for i, c in enumerate(r) if i != 0] for r in rows]"),
        ("只保留前两列", "清洗 保留 前两列 表格", "[r[:2] for r in rows]"),
        ("只保留前三列", "清洗 保留 前三列 表格", "[r[:3] for r in rows]"),
        ("只保留首列", "清洗 保留 首列 表格", "[[r[0]] if r else [] for r in rows]"),
        ("只保留末列", "清洗 保留 末列 表格", "[[r[-1]] if r else [] for r in rows]"),
        ("去空行", "清洗 去空行 表格", "[r for r in rows if any(str(c).strip() for c in r)]"),
        ("去重复行", "清洗 去重复行 表格", "[list(x) for x in dict.fromkeys(tuple(r) for r in rows)]"),
        ("去尾行", "清洗 去尾行 表格", "rows[:-1]"),
        ("反转行序", "清洗 反转 行序 表格", "rows[::-1]"),
        ("按首列排序", "清洗 排序 首列 表格", "sorted(rows, key=lambda r: r[0] if r else '')"),
        ("按第三列数值排序", "清洗 排序 第三列 数值 表格", "sorted(rows, key=lambda r: int(r[2]) if len(r) > 2 and str(r[2]).lstrip('-').isdigit() else 0)"),
        ("按第二列排序", "清洗 排序 第二列 表格", "sorted(rows, key=lambda r: r[1] if len(r) > 1 else '')"),
        ("截断前三行", "清洗 截断 前三行 表格", "rows[:3]"),
        ("截断前五行", "清洗 截断 前五行 表格", "rows[:5]"),
        ("截断前十行", "清洗 截断 前十行 表格", "rows[:10]"),
        ("截断后三行", "清洗 截断 后三行 表格", "rows[-3:]"),
        ("转小写", "清洗 转小写 表格", "[[str(c).lower() for c in r] for r in rows]"),
        ("转大写", "清洗 转大写 表格", "[[str(c).upper() for c in r] for r in rows]"),
        ("去单元格空白", "清洗 去空白 表格", "[[str(c).strip() for c in r] for r in rows]"),
        ("空单元格填零", "清洗 填零 表格", "[[c if str(c).strip() else '0' for c in r] for r in rows]"),
        ("去空单元格", "清洗 去空单元格 表格", "[[c for c in r if str(c).strip()] for r in rows]"),
        ("交换前两列", "清洗 交换 前两列 表格", "[[r[1], r[0]] + r[2:] if len(r) > 1 else r for r in rows]"),
        ("补齐三列", "清洗 补齐 三列 表格", "[(r + [''] * 3)[:3] for r in rows]"),
        ("转置表格", "清洗 转置 表格", "[list(col) for col in zip(*rows)] if rows else []"),
        ("表头转大写", "清洗 表头 大写 表格", "([[str(c).upper() for c in rows[0]]] + rows[1:]) if rows else []"),
        ("表头转小写", "清洗 表头 小写 表格", "([[str(c).lower() for c in rows[0]]] + rows[1:]) if rows else []"),
        ("加序号列", "清洗 加序号 表格", "[[str(i)] + r for i, r in enumerate(rows, 1)]"),
        ("加行号从零", "清洗 加行号 从零 表格", "[[str(i)] + r for i, r in enumerate(rows)]"),
        ("合并前两列", "清洗 合并 前两列 表格", "[['-'.join(r[:2])] + r[2:] for r in rows]"),
        ("去首尾空白行", "清洗 去首尾 空白行 表格", "rows[1:-1] if len(rows) > 2 else rows"),
        ("打乱顺序", "清洗 打乱 顺序 表格", "rows[::-1]"),
        ("按行长度排序", "清洗 排序 行长度 表格", "sorted(rows, key=len)"),
        ("去数值为零的行", "清洗 去零 行 表格", "[r for r in rows if not (len(r) > 2 and str(r[2]).lstrip('-').isdigit() and int(r[2]) == 0)]"),
        ("去空字符串行", "清洗 去空字符串 行 表格", "[r for r in rows if any(str(c) != '' for c in r)]"),
        ("每行去重", "清洗 每行 去重 表格", "[[c for i, c in enumerate(r) if c not in r[:i]] for r in rows]"),
        ("每行排序", "清洗 每行 排序 表格", "[sorted(r) for r in rows]"),
        ("去负数行", "清洗 去负数 行 表格", "[r for r in rows if not (len(r) > 2 and str(r[2]).lstrip('-').isdigit() and int(r[2]) < 0)]"),
    ]:
        out.append(_f("代码/表格", 名, 需, "list[list[str]]", "list[list[str]]",
                      "def clean_table(rows: list[list[str]]) -> list[list[str]]:\n    return %s\n" % 表达式,
                      "", 表样例))

    # ---------- D1 分组求和（列0 × 列2） ----------
    for d in 列0:
        for m in 列2:
            name = "按%s汇总%s" % (d, m)
            if name in 种子名:
                continue
            need = "按%s汇总%s 分组 求和 %s" % (d, m, d)
            code = ("def group_sum(rows: list[list[str]]) -> dict:\n    out = {}\n"
                    "    for row in rows[1:]:\n        if len(row) >= 3:\n"
                    "            out[row[0]] = out.get(row[0], 0) + int(float(row[2]))\n    return out\n")
            out.append(_f("代码/表格", name, need, "list[list[str]]", "dict", code, "", 表样例2))

    # ---------- D1b 分组求和（列1 × 列2） ----------
    for d in 列1:
        for m in 列2:
            name = "按%s汇总%s" % (d, m)
            if name in 种子名 or name in {x["name"] for x in out}:
                continue
            need = "按%s汇总%s 分组 求和 %s" % (d, m, d)
            code = ("def group_sum(rows: list[list[str]]) -> dict:\n    out = {}\n"
                    "    for row in rows[1:]:\n        if len(row) >= 3:\n"
                    "            out[row[1]] = out.get(row[1], 0) + int(float(row[2]))\n    return out\n")
            out.append(_f("代码/表格", name, need, "list[list[str]]", "dict", code, "", 表样例2))

    # ---------- D2 分组计数 ----------
    for d in 列0:
        name = "按%s计数" % d
        need = "按%s计数 分组 统计 次数 %s" % (d, d)
        code = ("def group_count(rows: list[list[str]]) -> dict:\n    out = {}\n"
                "    for row in rows[1:]:\n        if row:\n"
                "            out[row[0]] = out.get(row[0], 0) + 1\n    return out\n")
        out.append(_f("代码/表格", name, need, "list[list[str]]", "dict", code, "", 表样例2))

    # ---------- D3 分组平均 / D4 分组最大 ----------
    for d in 列0:
        name = "按%s求平均" % d
        need = "按%s求平均 分组 均值 平均 %s" % (d, d)
        code = ("def group_avg(rows: list[list[str]]) -> dict:\n    s, n = {}, {}\n"
                "    for row in rows[1:]:\n        if len(row) >= 3:\n"
                "            k = row[0]; s[k] = s.get(k, 0) + int(float(row[2])); n[k] = n.get(k, 0) + 1\n"
                "    return {k: round(s[k] / n[k], 2) for k in s}\n")
        out.append(_f("代码/表格", name, need, "list[list[str]]", "dict", code, "", 表样例2))
        name = "按%s求最大" % d
        need = "按%s求最大 分组 最大值 %s" % (d, d)
        code = ("def group_max(rows: list[list[str]]) -> dict:\n    out = {}\n"
                "    for row in rows[1:]:\n        if len(row) >= 3:\n"
                "            v = int(float(row[2])); k = row[0]\n"
                "            out[k] = max(out.get(k, v), v)\n    return out\n")
        out.append(_f("代码/表格", name, need, "list[list[str]]", "dict", code, "", 表样例2))

    # ---------- D5 列聚合 ----------
    for m in 列2:
        for 动作, 词, 表达式 in [
            ("合计", "合计 求和 总和", "round(sum(vals), 2)"),
            ("平均", "平均 均值", "round(sum(vals) / len(vals), 2) if vals else 0"),
            ("最大", "最大 最大值", "max(vals) if vals else 0"),
            ("最小", "最小 最小值", "min(vals) if vals else 0"),
            ("去重数", "去重 计数 唯一", "len(set(vals))"),
            ("非空数", "非空 计数", "len(vals)"),
        ]:
            name = "%s列%s" % (m, 动作)
            if name in 种子名:
                continue
            need = "%s列%s %s %s" % (m, 动作, m, 词)
            code = ("def col_stat(rows: list[list[str]]) -> dict:\n"
                    "    vals = [float(r[2]) for r in rows[1:] if len(r) >= 3 and str(r[2]).strip()]\n"
                    "    return {'value': %s}\n" % 表达式)
            out.append(_f("代码/表格", name, need, "list[list[str]]", "dict", code, "", 表样例2))

    # ---------- D6 表结构统计 ----------
    for 名, 需, 表达式 in [
        ("统计行数", "统计 行数 多少行", "{'rows': len(rows) - 1 if rows else 0}"),
        ("统计列数", "统计 列数 多少列", "{'cols': len(rows[0]) if rows else 0}"),
        ("统计列名", "统计 列名 表头 字段", "{'names': rows[0] if rows else []}"),
        ("统计空值数", "统计 空值 缺失 数量", "{'empty': sum(1 for r in rows for c in r if not str(c).strip())}"),
        ("统计重复行数", "统计 重复行 数量", "{'dup': len(rows) - len({tuple(r) for r in rows})}"),
        ("统计字段数", "统计 字段 个数", "{'fields': sum(len(r) for r in rows)}"),
        ("统计最大行宽", "统计 最大 行宽", "{'width': max((len(r) for r in rows), default=0)}"),
        ("统计首行列数", "统计 首行 列数", "{'cols': len(rows[0]) if rows else 0}"),
        ("统计数据行数", "统计 数据 行数", "{'rows': len(rows) - 1 if rows else 0}"),
        ("统计数值列合计", "统计 数值 列 合计", "{'total': sum(int(float(r[2])) for r in rows[1:] if len(r) > 2 and str(r[2]).replace('.', '', 1).lstrip('-').isdigit())}"),
    ]:
        out.append(_f("代码/表格", 名, 需, "list[list[str]]", "dict",
                      "def table_stat(rows: list[list[str]]) -> dict:\n    return %s\n" % 表达式,
                      "", 表样例2))

    # ---------- E dict -> str ----------
    for 名, 需, 表达式 in [
        ("输出 JSON", "输出 json 文本", "json.dumps(obj, ensure_ascii=False)"),
        ("输出 JSON 缩进", "输出 json 缩进 格式化", "json.dumps(obj, ensure_ascii=False, indent=2)"),
        ("输出 JSON 排序键", "输出 json 排序 键", "json.dumps(obj, ensure_ascii=False, sort_keys=True)"),
        ("输出 JSON 紧凑", "输出 json 紧凑 无空格", "json.dumps(obj, ensure_ascii=False, separators=(',', ':'))"),
        ("输出键值文本", "输出 键值 文本 逐行", "chr(10).join('%s=%s' % (k, v) for k, v in obj.items())"),
        ("输出键值冒号", "输出 键值 冒号 文本", "chr(10).join('%s: %s' % (k, v) for k, v in obj.items())"),
        ("输出键值制表", "输出 键值 制表符 文本", "chr(10).join('%s\\t%s' % (k, v) for k, v in obj.items())"),
        ("输出 CSV 文本", "输出 csv 文本 逗号", "chr(10).join('%s,%s' % (k, v) for k, v in obj.items())"),
        ("输出竖线文本", "输出 竖线 文本", "chr(10).join('%s|%s' % (k, v) for k, v in obj.items())"),
        ("输出 Markdown 列表", "输出 markdown 列表 文本", "chr(10).join('- %s: %s' % (k, v) for k, v in obj.items())"),
        ("输出 HTML 列表", "输出 html 列表 文本", "'<ul>' + ''.join('<li>%s: %s</li>' % (k, v) for k, v in obj.items()) + '</ul>'"),
        ("输出键排序文本", "输出 键 排序 文本", "chr(10).join('%s=%s' % (k, obj[k]) for k in sorted(obj))"),
        ("输出带标题文本", "输出 带标题 文本", "'结果' + chr(10) + chr(10).join('%s=%s' % (k, v) for k, v in obj.items())"),
        ("输出 JSON 数组", "输出 json 数组 文本", "json.dumps([{'key': k, 'value': v} for k, v in obj.items()], ensure_ascii=False)"),
    ]:
        out.append(_f("代码/表格", 名, 需, "dict", "str",
                      "import json\n\n\ndef emit_text(obj: dict) -> str:\n    return %s\n" % 表达式,
                      "", 字典样例))

    # ---------- F list[list[str]] -> str ----------
    for 名, 需, 表达式 in [
        ("转成 Markdown 表格", "转成 markdown 表格 文本 输出", "chr(10).join('| ' + ' | '.join(r) + ' |' for r in rows)"),
        ("转成 CSV 文本", "转成 csv 文本 输出", "chr(10).join(','.join(r) for r in rows)"),
        ("转成 TSV 文本", "转成 tsv 制表 文本 输出", "chr(10).join('\\t'.join(r) for r in rows)"),
        ("转成 HTML 表格", "转成 html 表格 文本 输出", "'<table>' + ''.join('<tr>' + ''.join('<td>%s</td>' % c for c in r) + '</tr>' for r in rows) + '</table>'"),
        ("转成带序号文本", "转成 带序号 文本 输出", "chr(10).join('%d. %s' % (i, ' '.join(r)) for i, r in enumerate(rows, 1))"),
        ("转成 JSON 数组文本", "转成 json 数组 文本 输出", "json.dumps(rows, ensure_ascii=False)"),
        ("转成竖线文本", "转成 竖线 文本 输出", "chr(10).join('|'.join(r) for r in rows)"),
        ("转成空格文本", "转成 空格 文本 输出", "chr(10).join(' '.join(r) for r in rows)"),
        ("转成连字符文本", "转成 连字符 文本 输出", "chr(10).join(' - '.join(r) for r in rows)"),
        ("转成等宽表格", "转成 等宽 对齐 表格 文本", "chr(10).join(''.join(c.ljust(8) for c in r) for r in rows)"),
        ("转成 SQL 插入", "转成 sql 插入 语句 文本", "'insert into t values ' + ', '.join('(' + ', '.join(\"'%s'\" % c for c in r) + ')' for r in rows)"),
        ("转成换行拼接", "转成 换行 拼接 文本", "chr(10).join(' '.join(r) for r in rows)"),
        ("转成逗号拼接", "转成 逗号 拼接 文本", "chr(10).join(','.join(r) for r in rows)"),
        ("转成分号拼接", "转成 分号 拼接 文本", "chr(10).join(';'.join(r) for r in rows)"),
        ("转成键值行文本", "转成 键值 行 文本", "chr(10).join('%s: %s' % (r[0], ' '.join(r[1:])) for r in rows)"),
        ("转成反序 CSV 文本", "转成 反序 csv 文本", "chr(10).join(','.join(r) for r in rows[::-1])"),
    ]:
        out.append(_f("代码/表格", 名, 需, "list[list[str]]", "str",
                      "import json\n\n\ndef rows_text(rows: list[list[str]]) -> str:\n    return %s\n" % 表达式,
                      "", 表样例))

    # ---------- G dict -> dict ----------
    for 名, 需, 表达式 in [
        ("键排序字典", "键排序 字典 升序", "{k: obj[k] for k in sorted(obj)}"),
        ("值排序字典", "值排序 字典 降序", "{k: obj[k] for k, v in sorted(obj.items(), key=lambda kv: -kv[1])}"),
        ("四舍五入整数", "四舍五入 取整 字典", "{k: round(v) for k, v in obj.items()}"),
        ("四舍五入两位", "四舍五入 两位 小数", "{k: round(v, 2) for k, v in obj.items()}"),
        ("绝对值字典", "取绝对值 字典", "{k: abs(v) for k, v in obj.items()}"),
        ("放大十倍", "放大 十倍 字典", "{k: v * 10 for k, v in obj.items()}"),
        ("缩小十倍", "缩小 十倍 字典", "{k: round(v / 10, 4) for k, v in obj.items()}"),
        ("加百分比后缀键", "键加 百分比 后缀", "{'%s占比' % k: v for k, v in obj.items()}"),
        ("转百分比字典", "转成 百分比 字典", "{'%s占比' % k: round(v * 100.0 / (sum(obj.values()) or 1), 2) for k, v in obj.items()}"),
        ("过滤值大于十", "过滤 大于 十 字典", "{k: v for k, v in obj.items() if v > 10}"),
        ("过滤值小于零", "过滤 小于 零 字典", "{k: v for k, v in obj.items() if v < 0}"),
        ("去零值", "去掉 零值 字典", "{k: v for k, v in obj.items() if v != 0}"),
        ("取前三项", "取 前三项 字典", "dict(list(obj.items())[:3])"),
        ("取后三项", "取 后三项 字典", "dict(list(obj.items())[-3:])"),
        ("取最大项", "取 最大项 字典", "({max(obj, key=obj.get): max(obj.values())} if obj else {})"),
        ("取最小项", "取 最小项 字典", "({min(obj, key=obj.get): min(obj.values())} if obj else {})"),
        ("键加前缀", "键 加前缀 字典", "{'合计_' + str(k): v for k, v in obj.items()}"),
        ("键转小写", "键 转 小写 字典", "{str(k).lower(): v for k, v in obj.items()}"),
        ("键转大写", "键 转 大写 字典", "{str(k).upper(): v for k, v in obj.items()}"),
        ("加合计项", "加 合计项 字典", "{**obj, '合计': sum(obj.values())}"),
        ("加总数项", "加 总数项 字典", "{**obj, '总数': sum(obj.values())}"),
        ("加平均项", "加 平均项 字典", "{**obj, '平均': round(sum(obj.values()) / (len(obj) or 1), 2)}"),
        ("加最大项", "加 最大 值 项", "{**obj, '最大': max(obj.values()) if obj else 0}"),
        ("加最小项", "加 最小 值 项", "{**obj, '最小': min(obj.values()) if obj else 0}"),
        ("值加一", "值 加一 字典", "{k: v + 1 for k, v in obj.items()}"),
        ("值减一", "值 减一 字典", "{k: v - 1 for k, v in obj.items()}"),
        ("值取平方", "值 平方 字典", "{k: v * v for k, v in obj.items()}"),
        ("值取负", "值 取负 字典", "{k: -v for k, v in obj.items()}"),
        ("交换键值", "交换 键值 字典", "{str(v): k for k, v in obj.items()}"),
        ("键反序", "键 反序 字典", "dict(reversed(list(obj.items())))"),
        ("值转字符串", "值 转 字符串 字典", "{k: str(v) for k, v in obj.items()}"),
        ("只保留数值", "只保留 数值 字典", "{k: v for k, v in obj.items() if isinstance(v, (int, float))}"),
        ("四舍五入一位", "四舍五入 一位 小数", "{k: round(float(v), 1) for k, v in obj.items()}"),
        ("值取整加总", "值 取整 之后 字典", "{k: int(v) for k, v in obj.items()}"),
    ]:
        out.append(_f("代码/表格", 名, 需, "dict", "dict",
                      "def dict_op(obj: dict) -> dict:\n    return %s\n" % 表达式,
                      "", 字典样例))

    # ---------- H list[list[str]] -> list[str] ----------
    for 名, 需, 表达式 in [
        ("取首列", "取 首列 列表", "[r[0] for r in rows if r]"),
        ("取第二列", "取 第二列 列表", "[r[1] for r in rows if len(r) > 1]"),
        ("取第三列", "取 第三列 列表", "[r[2] for r in rows if len(r) > 2]"),
        ("取末列", "取 末列 列表", "[r[-1] for r in rows if r]"),
        ("取首列去表头", "取 首列 去表头 列表", "[r[0] for r in rows[1:] if r]"),
        ("行拼接逗号", "每行 拼接 逗号 列表", "[','.join(r) for r in rows]"),
        ("行拼接竖线", "每行 拼接 竖线 列表", "['|'.join(r) for r in rows]"),
        ("行拼接空格", "每行 拼接 空格 列表", "[' '.join(r) for r in rows]"),
        ("行拼接分号", "每行 拼接 分号 列表", "[';'.join(r) for r in rows]"),
        ("取每行长度", "每行 长度 列表", "[str(len(r)) for r in rows]"),
        ("取每行首字符", "每行 首字符 列表", "[r[0][:1] if r and r[0] else '' for r in rows]"),
        ("每行转大写", "每行 转大写 列表", "[','.join(r).upper() for r in rows]"),
        ("每行转小写", "每行 转小写 列表", "[','.join(r).lower() for r in rows]"),
        ("每行加前缀", "每行 加前缀 列表", "['行:' + ','.join(r) for r in rows]"),
        ("每行加序号", "每行 加序号 列表", "['%d:%s' % (i, ','.join(r)) for i, r in enumerate(rows, 1)]"),
        ("行倒序", "行 倒序 列表", "[','.join(r) for r in rows[::-1]]"),
        ("去空行列表", "去空行 列表", "[','.join(r) for r in rows if any(str(c).strip() for c in r)]"),
        ("去重行列表", "去重 行 列表", "[','.join(r) for r in dict.fromkeys(tuple(r) for r in rows)]"),
        ("首列排序列表", "首列 排序 列表", "sorted(r[0] for r in rows if r)"),
        ("首列去重列表", "首列 去重 列表", "[r[0] for r in dict.fromkeys(tuple(x) for x in rows) if r]"),
        ("每行取前两项", "每行 前两项 列表", "[','.join(r[:2]) for r in rows]"),
        ("每行去空字段", "每行 去空字段 列表", "[','.join(c for c in r if str(c).strip()) for r in rows]"),
        ("取行数值", "取 行 数值 列表", "[str(v) for v in (int(c) for r in rows[1:] for c in r[2:3] if str(c).lstrip('-').isdigit())]"),
        ("表头加数据计数", "表头 数据 计数 列表", "([rows[0][0]] + [str(len(rows) - 1)]) if rows else []"),
    ]:
        out.append(_f("代码/表格", 名, 需, "list[list[str]]", "list[str]",
                      "def rows_list(rows: list[list[str]]) -> list[str]:\n    return %s\n" % 表达式,
                      "", 表样例))

    # ---------- I list[str] -> str ----------
    for 名, 需, 表达式 in [
        ("列表拼接逗号", "列表 拼接 逗号 文本", "','.join(lines)"),
        ("列表拼接换行", "列表 拼接 换行 文本", "chr(10).join(lines)"),
        ("列表拼接空格", "列表 拼接 空格 文本", "' '.join(lines)"),
        ("列表拼接竖线", "列表 拼接 竖线 文本", "'|'.join(lines)"),
        ("取首行文本", "取 首行 文本", "lines[0] if lines else ''"),
        ("取末行文本", "取 末行 文本", "lines[-1] if lines else ''"),
        ("列表计数文本", "列表 计数 文本 行数", "'共%d行' % len(lines)"),
        ("列表排序拼接", "列表 排序 拼接 文本", "chr(10).join(sorted(lines))"),
        ("列表去重拼接", "列表 去重 拼接 文本", "chr(10).join(dict.fromkeys(lines))"),
        ("列表反序拼接", "列表 反序 拼接 文本", "chr(10).join(reversed(lines))"),
        ("列表大写拼接", "列表 大写 拼接 文本", "'\\n'.join(x.upper() for x in lines)"),
        ("列表长度文本", "列表 长度 文本", "'总数=%d' % len(lines)"),
        ("列表逗号计数", "列表 逗号 计数 文本", "'%d项:%s' % (len(lines), ','.join(lines))"),
    ]:
        out.append(_f("代码/表格", 名, 需, "list[str]", "str",
                      "def list_text(lines: list[str]) -> str:\n    return %s\n" % 表达式,
                      "", 行样例))

    # 去重（同名只留一片）
    seen, uniq = set(), []
    for f in out:
        if f["name"] in seen:
            continue
        seen.add(f["name"])
        uniq.append(f)
    # 函数名带序号：frag_add 按 sha1(code) 去重，同名不同参的片段若函数名相同会被合并成一片
    for i, f in enumerate(uniq, 1):
        code = f["code"]
        for n in ("read_text", "to_rows", "clean_table", "group_sum", "group_count",
                  "group_avg", "group_max", "col_stat", "table_stat", "emit_text",
                  "rows_text", "dict_op", "rows_list", "list_text"):
            if ("def %s(" % n) in code:
                code = code.replace("def %s(" % n, "def %s_%d(" % (n, i))
                break
        f["code"] = code
    return uniq


def 校验():
    """本地先跑一遍每片的 probe，返回失败清单（不依赖入库子进程）。"""
    import sys as _sys
    bad = []
    for f in 生成():
        ns = {}
        code = f["code"]
        if f.get("source"):
            code = "from pathlib import Path\n" + code
        try:
            exec(code, ns)
            fn = [v for v in ns.values() if callable(v) and getattr(v, "__module__", None) == "builtins"]
            fn = [v for k, v in ns.items() if callable(v) and not k.startswith("_") and k not in ("Path", "json")]
            if not fn:
                bad.append((f["name"], "无可调用函数"))
                continue
            r = fn[-1](eval(f["probe"]))
            if r is None:
                bad.append((f["name"], "返回 None"))
        except Exception as exc:
            bad.append((f["name"], "%s: %s" % (type(exc).__name__, exc)))
    return bad


if __name__ == "__main__":
    fs = 生成()
    print("生成", len(fs), "片")
    bad = 校验()
    print("自检失败", len(bad), bad[:10])
    json.dump(fs, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "_扩样_表格库.json"),
                       "w", encoding="utf-8"), ensure_ascii=False, indent=1)
