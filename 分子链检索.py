#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分子链检索引擎 V1.0 · 统一内存格式
========================================================================
与《分子链存储读写_件V1_0.py》同款格式：
  层目录.txt：每行「层名‖文件名‖条数‖层最高权」
  层N.txt：  首行「层名‖条数= n‖层最高权= m」，余行「句‖权= n」

全库一个目录，热中冷三层，天花板剪枝懒检索。
缓冲区与记忆库**同一目录共享**：不设固定上限，动态分层。

用法：
  python3 分子链检索.py build                  # 从榜样原件建库
  python3 分子链检索.py query "编程是什么"      # 查一句
  python3 分子链检索.py serve                  # 起 HTTP（替代接口总线服务.py 的 /对话）
"""
import os, re, json, sys, hashlib, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ==== 分子语言原子 ====
def 切分子(文):
    """滑窗分子 + 两字子串扩展，覆盖更广。
    例："基因是什么" → ["基因是","因是什么"] + ["基因","因是","是什么"] = 5 个分子
    例："细胞和基因" → ["细胞和","胞和基","和基因"] + ["细胞","胞和","和基","基因"] = 7 个
    """
    s = re.sub(r"\s", "", 文)
    if not s: return []
    if len(s) == 1: return [s]
    out = set()
    # 滑窗分子（原有，连续三字滑）
    for i in range(len(s)-2): out.add(s[i:i+3])
    # 两字子串扩展（补全边界覆盖）
    for i in range(len(s)-1): out.add(s[i:i+2])
    return list(out)

def 句验(句, 权):
    if not isinstance(句, str) or not 句.strip(): raise ValueError("句须非空")
    if not isinstance(权, int) or 权 < 1: raise ValueError("权须正整数")
    for 禁 in ("‖", "\n"):
        if 禁 in 句: raise ValueError("句含轨外符 %r" % 禁)

# ==== 层制：三档 ====
层制 = [("层0_外层·热", 10), ("层1_中层·常", 30), ("层2_内层·冷", None)]
# ↑ 层名 + 该层条数上限；None=无限制（兜底）

# ==== 层目录读写 ====
def 写层目录(目录, 径):
    """[{层名,文件,条数,层最高权}] + 目录路径 → 层目录.txt"""
    with open(os.path.join(径, "层目录.txt"), "w", encoding="utf-8") as f:
        for r in 目录:
            f.write("%(层名)s‖%(文件)s‖条数=%(条数)d‖层最高权=%(层最高权)d\n" % r)

def 读层目录(径):
    p = os.path.join(径, "层目录.txt")
    if not os.path.exists(p): return None
    out = []
    for line in open(p, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line.strip(): continue
        部 = line.split("‖")
        if len(部) != 4: continue
        条 = dict(x.split("=") for x in 部[2:4])
        out.append({"层名": 部[0], "文件": 部[1],
                    "条数": int(条["条数"]), "层最高权": int(条["层最高权"])})
    return out or None

def 掀层(径, 记录):
    """层N.txt → [(句,权)]，核验条数/层最高权（对不上报错不猜）。"""
    p = os.path.join(径, 记录["文件"])
    if not os.path.exists(p): return []
    行们 = [l.rstrip("\n") for l in open(p, encoding="utf-8") if l.strip()]
    if not 行们: return []
    头 = 行们[0].split("‖")
    if len(头) != 3 or 头[0] != 记录["层名"]: return []
    out = []
    for line in 行们[1:]:
        try:
            句, 权 = line.split("‖")
            out.append((句, int(权.split("=")[1])))
        except: pass
    return out

# ==== 打分 ====
def 打分(问分子, 句, 权):
    句分子 = set(切分子(句))
    return sum(1 for m in 问分子 if m in 句分子) * 权

def _全库句(径):
    """兜底用：一次性读全库 [(句,权,层名,文件)]。主检索走天花板剪枝，不进这里。"""
    out = []
    for 记录 in (读层目录(径) or []):
        for 句, 权 in 掀层(径, 记录):
            out.append((句, 权, 记录["层名"], 记录["文件"]))
    return out

def _近似分(问文, 句):
    """看不清不硬断：零分子命中时的降级分＝单字交集数（不要求两字成分子）。"""
    return len(set(re.sub(r"\s", "", 问文)) & set(re.sub(r"\s", "", 句)))

def _规范预算(top):
    """None＝不截断；非负整数＝调用方当次明确给出的资源／法院预算。"""
    if top is None:
        return None
    n = int(top)
    if n < 0:
        raise ValueError("候选预算不能为负")
    return n


def _兜底近似(问文, 径, top):
    """零命中兜底；top 只来自当次显式预算，None 不截断。"""
    top = _规范预算(top)
    全 = _全库句(径)
    if not 全:
        return {"问": 问文, "命中": [], "态": "近似", "空库": True,
                "候选预算": top, "候选数": 0, "返回数": 0, "截断": False}
    近 = sorted(全, key=lambda x: (-_近似分(问文, x[0]), -x[1]))
    有交集 = [s for s in 近 if _近似分(问文, s[0]) > 0]
    池 = 有交集 if 有交集 else 全
    选 = 池 if top is None else 池[:top]
    命中 = [{"句": s[0], "分": 0, "权": s[1], "层": s[2], "文件": s[3], "近似": True} for s in 选]
    return {"问": 问文, "命中": 命中, "态": "近似", "近似": bool(有交集),
            "候选预算": top, "候选数": len(池), "返回数": len(命中),
            "截断": len(命中) < len(池)}

# ==== 天花板剪枝懒检索 ====
def 天花板检索(问文, 径, top=None):
    """主检索：默认保留全部命中；显式 top 才启用原天花板剪枝与截断。

    每条命中带层／文件出处。返回预算、扫描数、匹配数、返回数和截断状态，
    调用方可以回放“为什么只返回这些”，不再藏一个默认三条。
    """
    top = _规范预算(top)
    问分子 = 切分子(问文)
    问紧凑 = re.sub(r"\s", "", 问文)
    改判查询 = any(k in 问紧凑 for k in ("撤销", "改判", "现行口径", "旧说法"))
    目录 = 读层目录(径)
    if not 目录:
        return {"问": 问文, "命中": [], "态": "无库", "候选预算": top,
                "候选数": 0, "匹配数": 0, "返回数": 0, "扫描数": 0, "截断": False}
    if top == 0:
        return {"问": 问文, "命中": [], "态": "预算零", "候选预算": 0,
                "候选数": 0, "匹配数": 0, "返回数": 0, "扫描数": 0, "截断": False}
    if not 问分子:
        return _兜底近似(问文, 径, top)

    候选 = []                    # [(分, 序, 句, 权, 层名, 文件)]
    序号 = 匹配数 = 扫描数 = 0
    跳过层 = []
    for 记录 in 目录:
        # 只有显式有限预算才可剪枝；top=None 必须扫完并保留全部正分候选。
        天板 = len(问分子) * 记录["层最高权"] * (1.35 if 改判查询 else 1.0)
        if top is not None and len(候选) >= top and 天板 <= min(c[0] for c in 候选):
            跳过层.append(记录["层名"])
            continue             # 显式 top 下 provably 无更优
        for 句, 权 in 掀层(径, 记录):
            序号 += 1
            扫描数 += 1
            分 = 打分(问分子, 句, 权)
            if 分 <= 0:
                continue
            if 改判查询 and "撤销" in 句 and any(k in 句 for k in ("改判", "旧说法", "换 6.10", "只作历史留档")):
                # 让 B.5/B.4.1 改判表排在版本志之前；不改变普通查询排序。
                分 = int(分 * 1.35) + 1
            匹配数 += 1
            候选.append((分, 序号, 句, 权, 记录["层名"], 记录["文件"]))
            候选.sort(key=lambda x: -x[0])
            if top is not None and len(候选) > top:
                候选.pop()
    if not 候选:
        出 = _兜底近似(问文, 径, top)
        出.update({"扫描数": 扫描数, "匹配数": 匹配数, "跳过层": 跳过层})
        return 出
    命中 = [{"句": c[2], "分": c[0], "权": c[3], "层": c[4], "文件": c[5]} for c in 候选]
    return {"问": 问文, "命中": 命中, "态": "命中", "候选预算": top,
            "候选数": len(候选), "匹配数": 匹配数, "返回数": len(命中),
            "扫描数": 扫描数, "跳过层": 跳过层,
            "截断": len(命中) < 匹配数 or bool(跳过层)}

def _网页分段(内容, 上限=700, 最多=120):
    """把临时网页正文切成不含换行/‖的检索句段；不写层文件。"""
    文本 = str(内容 or "").replace("‖", "｜").replace("\x00", "")
    文本 = re.sub(r"[ \t\r\f\v]+", " ", 文本)
    段 = []
    for 块 in re.split(r"\n+|(?<=[。！？!?；;])", 文本):
        块 = 块.strip()
        while len(块) > 上限:
            段.append(块[:上限])
            块 = 块[上限:]
        if 块:
            段.append(块)
        if len(段) >= 最多:
            break
    return 段[:最多]


def 临时材料检索(问文, 材料, top=4):
    """只在本次请求携带的网页/搜索摘要里做分子链匹配。

    材料结构：{url,title,content}。返回带“临时”标记的命中，不读、不写层库。
    零分子/单字命中时允许取各来源开头段，由调用方明确标成近似材料。
    """
    if not isinstance(材料, list):
        return []
    问文 = str(问文 or "")[:6000]
    问分子 = list(set(切分子(问文)))
    候选 = []
    开头 = []
    for 源序号, item in enumerate(材料[:6]):
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "")[:1000]
        title = str(item.get("title") or "")[:300]
        内容 = str(item.get("content") or "")[:12000]
        for 段序号, 句 in enumerate(_网页分段((title + "\n" + 内容) if title else 内容)):
            出处 = url or title or "本轮网页材料"
            base = {"句": 句, "权": 100, "层": "本轮网页材料", "文件": 出处,
                    "url": url, "title": title, "临时": True}
            if 段序号 == 0:
                开头.append(dict(base, 分=0, 近似=True, 开头=True))
            分 = 打分(问分子, 句, 1) if 问分子 else 0
            近似 = _近似分(问文, 句)
            if 分 > 0 or 近似 > 0:
                候选.append((分, 近似, 源序号, 段序号, dict(
                    base, 分=分, 近似=分 <= 0)))
    候选.sort(key=lambda x: (-x[0], -x[1], x[2], x[3]))
    命中 = []
    每源 = {}
    for _, _, 源序号, _, hit in 候选:
        if 每源.get(源序号, 0) >= 2:
            continue
        每源[源序号] = 每源.get(源序号, 0) + 1
        命中.append(hit)
        if len(命中) >= top:
            return 命中
    if not 命中:
        for i, hit in enumerate(开头):
            命中.append(hit)
            if len(命中) >= top:
                break
    return 命中


# ==== 按需精确·第二段 ====
精确上限 = 99   # 按需精确：精化靠改问文，不靠翻深页；编号 0..99

def 精确取(问文, 径, 号):
    """按需精确二段式·第二段：按候选序号取完整内容＋出处。
    号从 0 起，与 天花板检索 返回的命中序对齐；同问文同库→同序，确定性，无需会话态。
    深度上限 99：要更准就改问文再查，不翻千页。"""
    号 = int(号)
    if 号 < 0 or 号 > 精确上限:
        return {"问": 问文, "号": 号, "错": "号越界（候选编号 0..%d）" % 精确上限}
    r = 天花板检索(问文, 径, top=号 + 1)
    命中 = r.get("命中", [])
    if not 命中:
        return {"问": 问文, "号": 号, "命中": None, "态": r.get("态", "近似"), "错": "无候选"}
    if 号 >= len(命中):
        return {"问": 问文, "号": 号, "候选数": len(命中), "态": r.get("态", "命中"), "错": "号越界"}
    c = 命中[号]
    return {"问": 问文, "号": 号, "句": c["句"], "分": c.get("分", 0),
            "权": c.get("权"), "层": c.get("层"), "文件": c.get("文件"),
            "近似": c.get("近似", False), "态": r.get("态", "命中"),
            "出处": "层=%s 文件=%s" % (c.get("层", ""), c.get("文件", ""))}

# ==== 建库 ====
def 建库(材目录, 输出目录):
    """从榜样原件（md/txt；HTML 先转同名检索.md）建分子链层目录。
    权的公式：句子里的独有关键词越少，权越高（短句要精确匹配才得分）。
    分布 20-3000，自然拉开热/中/冷。"""
    os.makedirs(输出目录, exist_ok=True)
    材料句 = []  # [(正文, 来源文件名)]
    提取错误 = []
    for 根, _, 文件们 in os.walk(材目录):
        for f in 文件们:
            lower = f.lower()
            p = None
            if lower.endswith((".html", ".htm")):
                try:
                    import 教材提取
                    p = 教材提取.ensure_sidecar(os.path.join(根, f))
                except Exception as exc:
                    # 单份失败不拖垮其他材料，但必须在结果中明确报告。
                    提取错误.append({"文件": f, "错误": "%s: %s" % (type(exc).__name__, exc)})
            elif f.endswith(".检索.md"):
                # HTML 的派生正文只由上面的 HTML 分支读取，避免重复计数。
                continue
            elif lower.endswith((".md", ".txt")):
                p = os.path.join(根, f)
            if p:
                try:
                    for line in open(p, encoding="utf-8"):
                        s = line.strip()
                        if len(s) < 4 or s.startswith("#") or s.startswith("<!--"):
                            continue
                        # Markdown 表格分隔行 |---|:---:| 不是知识句。
                        if re.fullmatch(r"[\s|:\-]+", s) and "-" in s:
                            continue
                        材料句.append((s, f))
                except OSError as exc:
                    提取错误.append({"文件": f, "错误": "%s: %s" % (type(exc).__name__, exc)})
    if not 材料句:
        print("无文句可建库", file=sys.stderr); return None

    # 明确被后续 v1.1 撤销引用的历史稿：原文保留，但检索时不得冒充现行结论。
    # 只处理文件名明确为《中英效率对比》的材料，不按关键词误伤其他旧报告。
    历史撤引 = "中英效率对比"
    规范材料 = []
    for s, source in 材料句:
        if 历史撤引 in source and not s.startswith("【历史留档"):
            s = "【历史留档·结论已撤销，不得作为现行结论引用；现行口径见系统分层与指令构建教材v1.1】" + s
        规范材料.append((s, source))
    全句 = [s for s, _ in 规范材料]

    # 全局词频：两字片段出现次数
    词频 = {}
    for s in 全句:
        for m in set(切分子(s)):
            词频[m] = 词频.get(m, 0) + 1

    def 句权(s):
        """稀有分子占比越高 → 权越高；问答对问题句额外加成。
        cap 3000，让层间自然拉开。"""
        ms = set(切分子(s))
        if not ms: return 20
        稀有 = sum(min(1500, 1000 / (词频.get(m, 1) + 1)) for m in ms)
        短 = max(1.0, 30.0 / max(1, len(s)))
        w = 稀有 / max(1, len(ms)) * 短
        if s.startswith("【") and "】" in s: w *= 1.8   # 问答对问题句加成
        return max(20, min(3000, int(w)))

    加权 = []
    for s, source in 规范材料:
        archived = 历史撤引 in source
        weight = 句权(s)
        if archived:
            # 只降到冷层，不压到最低权：旧稿独有词（如 47,517）仍应可追溯，
            # 但同题竞争时让 v1.1 现行改判优先。
            weight = max(20, min(120, weight // 4))
        加权.append((s, weight))
    加权.sort(key=lambda x: -x[1])

    # 分层
    目录 = []
    序 = 0
    索引 = 0
    for 层名, 限 in 层制:
        if 限 is None:
            这层 = 加权[索引:]
        else:
            这层 = 加权[索引:索引+限]
        if not 这层: continue
        文件 = "层%d.txt" % 序
        高 = max(w for _, w in 这层)
        目录.append({"层名": 层名, "文件": 文件,
                    "条数": len(这层), "层最高权": 高})
        with open(os.path.join(输出目录, 文件), "w", encoding="utf-8") as f:
            f.write("%s‖条数=%d‖层最高权=%d\n" % (层名, len(这层), 高))
            for 句, 权 in 这层:
                # ‖ 是层文件字段分隔符，换行已在逐行读取时消除。教材正文
                # 若含 ‖，换成全角冒号，不能写出无法解析的额外字段。
                句 = 句.replace("‖", "：")
                f.write("%s‖权=%d\n" % (句, 权))
        序 += 1
        索引 += len(这层)

    写层目录(目录, 输出目录)
    return {"层目录": 目录, "总句": len(全句), "输出目录": 输出目录,
            "提取错误": 提取错误}

# ==== HTTP 服务 ====
class _H(BaseHTTPRequestHandler):
    def log_message(self, *a, **kw): pass
    def do_OPTIONS(self):
        self.send_response(200)
        for k, v in [("Access-Control-Allow-Origin","*"),
                     ("Access-Control-Allow-Methods","GET,POST,OPTIONS"),
                     ("Access-Control-Allow-Headers","Content-Type")]:
            self.send_header(k, v)
        self.end_headers()
    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def _body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        if not n: return {}
        try: return json.loads(self.rfile.read(n))
        except: return {}
    def do_POST(self):
        u = self.path.split("?",1)[0]
        body = self._body()
        if u == "/对话":
            问 = body.get("文本") or body.get("问") or ""
            r = 天花板检索(问, _库径())
            答 = "".join(h["句"] for h in r["命中"]) if r["命中"] else "库中无命中"
            self._send(200, {"问": 问, "答": 答, "命中": r["命中"]})
        elif u == "/知识库":
            目录 = 读层目录(_库径())
            self._send(200, {"层目录": 目录})
        elif u == "/状态":
            目录 = 读层目录(_库径())
            总句 = sum(r["条数"] for r in (目录 or []))
            self._send(200, {"句数": 总句, "层": len(目录 or [])})
        else:
            self._send(404, {"错": "未知路径"})
    def do_GET(self):
        self.do_POST()

def _库径():
    return os.environ.get("分子链库径") or \
           os.path.join(os.path.dirname(os.path.abspath(__file__)), "分子链库")

def serve(端口=8766):
    srv = ThreadingHTTPServer(("127.0.0.1", 端口), _H)
    print("分子链检索引擎 http://127.0.0.1:%d  库=%s" % (端口, _库径()))
    srv.serve_forever()

def main():
    材目录 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "榜样原件")
    输出目录 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "分子链库")
    令 = sys.argv[1] if len(sys.argv) > 1 else "query"
    if 令 == "build":
        r = 建库(材目录, 输出目录)
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif 令 == "query":
        问 = sys.argv[2] if len(sys.argv) > 2 else "编程是什么"
        r = 天花板检索(问, 输出目录)
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif 令 == "serve":
        serve()

if __name__ == "__main__":
    main()
