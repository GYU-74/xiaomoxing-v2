#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分子链编程语言 · V2.0（解释器·内建十三字·一式学习引擎入列）
=====================================================================
法（拟制，待总司令落槌——器不造口径，下列全是提案）：
  【根本】程序=链：程序文本铸成句链，句=链，字=单体=指令。
          汉字为根本；部首=指令族（见指令表「族」列）。
  【执行】栈式解释器，逐单体执行：数入栈，算符弹栈，句末跳下链。
  【口岸制·绿卡制度】V1.1 立（总司令裁定 2026-11-30：运行第一，综审签发）：
          外来单体过口岸三态——
          白名单＝绿卡：总司令综审签发，归化后上台同权；
          试运行目录＝考察期：先跑后批，旗标落回执，等总司令首肯；
          其余一律口岸拒入，报错不猜。
          签发纪律：首肯→迁入白名单，迁移留径（版本志记一笔）；
          器不自动签发——口岸自己不给自己发绿卡。
  【C 系签发令·V1.2】总司令令 2026-11-30：++/-- 化作 增/损 入指令与白名单。
  【内建十三字·V2.0】总司令令 2026-11-30「有用就用」：一式学习引擎要账簿，
          器出通用机层（汉字内建，教材第六章式）——
          挂(账名)立空账；入(账,键,量)加等；置(账,键,量)赋值；
          查(账,键)取值；有(账,键)判1/0；钥(账)取键串(逗号接)；
          切(文)拆分子(逗号接)；对(文)取邻对(逗号接)；摘(串,数)零基取项；
          数(串)逗号项数(无逗号则字数)；同(a,b)判等；接(a,b)作串拼接；
          夹(v,下,上) clamp。皆弹栈取参，参序=自栈底先推者先取。
          口径：账键不得含 ，；= 「」（钥摘以逗号为轨，串符为界）；
          挂旧账重建；查无键报错不猜；有遇无账作 0；数只收串。
  【绿卡批量·V2.0】随内建十三字签发 16 张（总数 34）：
          say/ask/book/put/lay/peek/keys/pairs/pick/count/same/cat/clamp/has/bump/drop/chars
          → 说/问/挂/入/置/查/钥/对/摘/数/同/接/夹/有/增/损。
          锚点以《一式学习引擎_主件_外来》用字为准——器就法，不是法就器。
  【引擎·V2.0】总司令令「用新教材写一式学习引擎，外来语有用就用」：
          法在《一式学习引擎_主件_汉语／外来》两链（法器分家，器不内嵌法）。
          引擎律条：喂断言（入权账，邻对各+200 毫）→ 全体衰变（×9÷10，
          夹 50..4000）→ bye 收兵 → 考题召回（评分只计考题对∩权账已有的，
          取分最高句）。演示进料：断言「猫不会飞」「猫爱吃鱼」，考题「不会」
          → 应忆「猫不会飞‖分=162」（手演：162×9÷10=145.8→夹后……
          两循环后权=162/180，考题对「不会」只命中首句 → 162）。
  【控制】标/往（goto）、若/否则（链内条件跳，V2.0 仍不嵌套若——
          引擎用「有 若 标X 否则 往Y」扁平闸）、终（停机）。
  【诚实】栈亏、裸名、未定义名、标缺失、口岸拒入、账键全无——一律报错
          带链号位，不猜。
  【护航】归化跳过「」串内——串内字符不过口岸，照原样上台。
  【口径】JS 外场器（口岸器_JS外场_V1_0.js）未同步内建十三字——
          外场另版待签，对跑以 V1_1 口径为准，不夸大。
一行跑：
  python3 分子链编程语言_V2_0.py            # 九个演示程序+自检+回执
  python3 分子链编程语言_V2_0.py --程 文件 --外来 --进料 进料.txt --前缀 输出/x
产物：.输出.txt / .回执.json（自检+口岸记录+钉）
"""
import os, re, sys, json, argparse, hashlib

数表 = {"〇": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
        "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "百": 100}
算符 = {"加", "减", "乘", "除"}  # 比单独一支——它曾混进这里变成除法，循环永不出口（V1.0 留痕）
单字指令 = ({"说", "问", "若", "终", "比", "增", "损"}
            | 算符
            | {"挂", "入", "置", "查", "有", "钥", "切", "对", "摘", "数", "同", "接", "夹"})  # V2.0 内建十三字
带名指令 = {"记", "取", "往", "标"}
白名单 = {"print": "说", "input": "问", "add": "加", "sub": "减", "mul": "乘",
          "div": "除", "lt": "比", "get": "取", "set": "记", "if": "若",
          "else": "否则", "goto": "往", "label": "标", "halt": "终",
          "inc": "增", "dec": "损",
          # V2.0 批量签发（锚点=一式学习引擎_主件_外来 用字）
          "say": "说", "ask": "问", "book": "挂", "put": "入", "lay": "置",
          "peek": "查", "keys": "钥", "pairs": "对", "pick": "摘", "count": "数",
          "same": "同", "cat": "接", "clamp": "夹", "has": "有", "bump": "增", "drop": "损",
          "chars": "切"}
考察表 = {"out": "说"}  # 试运行目录：考察期，先跑后批，待总司令首肯迁入白名单
# 指令族（部首归族；未定族如实标 ?，等全量部首库）
族 = {"说": "讠·信", "问": "门·信", "记": "讠·信", "取": "又·执",
      "加": "力·作动", "减": "冫·析", "乘": "丿·积", "除": "阝·析", "比": "比·判",
      "若": "艹·感", "否": "口·判", "往": "彳·运", "标": "木·指", "终": "纟·止",
      "增": "土·作动", "损": "扌·析", "数": "攵·量",
      # V2.0 内建十三字归族（? = 未定，等全量部首库）
      "挂": "扌·执", "入": "入·运", "置": "罒·定", "查": "木·审", "有": "月·判",
      "钥": "钅·执", "切": "刀·析", "对": "?·判", "摘": "扌·执", "同": "冂·同",
      "接": "扌·运", "夹": "大·合"}

class 链错(Exception):
    pass

def 归化(源码):
    """口岸：外来语 → 汉字指令。白名单即转；考察表转入+旗标；其余拒入。
    「」串内不过境——串是货箱，不是旅客。"""
    out, 口岸 = [], {"白": [], "考察": [], "拒": 0}
    i, n = 0, len(源码)
    while i < n:
        ch = 源码[i]
        if ch == "「":  # 串内护航：原样复制到 」
            j = 源码.find("」", i + 1)
            if j < 0: raise 链错("「 未闭合")
            out.append(源码[i:j + 1]); i = j + 1; continue
        if ch.isascii() and (ch.isalpha() or ch == "_"):
            j = i
            while j < n and (源码[j].isascii() and (源码[j].isalpha() or 源码[j] == "_")):
                j += 1
            w = 源码[i:j].lower()
            if w in 白名单:
                口岸["白"].append(w); out.append(白名单[w])
            elif w in 考察表:
                口岸["考察"].append(w); out.append(考察表[w])
            else:
                口岸["拒"] += 1
                raise 链错("口岸拒入：「%s」既不在白名单、也不在试运行目录" % w)
            i = j
        else:
            out.append(ch); i += 1
    return "".join(out), 口岸

def 切句(源码):
    """断句：。！？；\\n 为界——「」串内不断（V2.0 留痕：引擎横幅串内分号曾劈裂此器）。"""
    句们, buf, i, n = [], [], 0, len(源码)
    while i < n:
        ch = 源码[i]
        if ch == "「":
            j = 源码.find("」", i + 1)
            if j < 0: raise 链错("「 未闭合")
            buf.append(源码[i:j + 1]); i = j + 1; continue
        if ch in "。！？；\n":
            s = "".join(buf).strip()
            if s: 句们.append(s)
            buf = []; i += 1; continue
        buf.append(ch); i += 1
    s = "".join(buf).strip()
    if s: 句们.append(s)
    return 句们

def 铸链(源码):
    句们 = 切句(源码)
    assert 句们, "程序为空"
    链们 = []
    for s in 句们:
        toks, i, n = [], 0, len(s)
        while i < n:
            ch = s[i]
            if ch in "，、,. \t。！？；": i += 1; continue
            if ch == "「":
                j = s.find("」", i + 1)
                if j < 0: raise 链错("「 未闭合")
                toks.append(("str", s[i + 1:j])); i = j + 1
            elif ch in 数表:
                toks.append(("num", 数表[ch])); i += 1
            elif ch.isascii() and ch.isdigit():
                j = i
                while j < n and s[j].isascii() and s[j].isdigit(): j += 1
                toks.append(("num", int(s[i:j]))); i = j
            elif ch in 单字指令:
                toks.append(("op", ch)); i += 1
            elif ch in 带名指令:
                j = i + 1
                while j < n and s[j] in " \t": j += 1
                if j >= n or not re.match(r"[一-鿿]", s[j]):
                    raise 链错("指令 %s 后须跟名字（汉字）" % ch)
                toks.append(("op", ch)); toks.append(("name", s[j])); i = j + 1
            elif ch == "否" and i + 1 < n and s[i + 1] == "则":
                toks.append(("op", "否则")); i += 2
            else:
                raise 链错("裸名单体「%s」——未定义的字（名字只能跟在 记/取/往/标 后）" % ch)
        if toks: 链们.append(toks)
    return 链们

class 解释器:
    def __init__(self, 源码, 外来=False, 进料=None):
        self.外来 = 外来
        self.口岸 = {"白": [], "考察": [], "拒": 0}
        self.源码 = 源码
        if 外来:
            self.源码, self.口岸 = 归化(源码)
        self.链们 = 铸链(self.源码)
        self.标 = {}
        for k, toks in enumerate(self.链们):
            if len(toks) >= 2 and toks[0] == ("op", "标"):
                self.标[toks[1][1]] = k
        self.栈, self.名, self.账 = [], {}, {}
        self.进料 = list(进料 or [])
        self.出, self.步数 = [], 0

    def 弹(self, k, 位):
        if len(self.栈) < k:
            raise 链错("栈亏：%s 要 %d 个操作数" % (位, k))
        return [self.栈.pop() for _ in range(k)][::-1]

    def 取账(self, 名, 位):
        if 名 not in self.账:
            raise 链错("无此账「%s」@%s（先 挂 后入账）" % (名, 位))
        return self.账[名]

    @staticmethod
    def 只串(v, 位, 谁):
        if not isinstance(v, str):
            raise 链错("%s@%s 只收串，实得 %r" % (谁, 位, v))
        return v

    def 跑(self):
        k, i = 0, 0
        while k < len(self.链们):
            while i < len(self.链们[k]):   # 每次现取——往 跳转后不能拿旧链的 toks
                t, v = self.链们[k][i]
                位 = "链%d·位%d" % (k, i)
                self.步数 += 1
                if self.步数 > 100000: raise 链错(
                    "步数超 10 万——死循环护栏触发 k%d i%d tok=%s%s 名丙=%s 栈深=%d" %
                    (k, i, t, v, self.名.get("丙"), len(self.栈)))
                if t == "num" or t == "str": self.栈.append(v); i += 1
                elif t == "name":
                    raise 链错("裸名单体「%s」@%s" % (v, 位))
                elif v == "终": return self
                elif v in 算符:
                    a, b = self.弹(2, 位)
                    if v == "加": r = a + b
                    elif v == "减": r = a - b
                    elif v == "乘": r = a * b
                    else:
                        if b == 0: raise 链错("除零@%s" % 位)
                        r = a / b
                    if isinstance(r, float) and r.is_integer(): r = int(r)
                    self.栈.append(r); i += 1
                elif v == "比":
                    a, b = self.弹(2, 位); self.栈.append(1 if a < b else 0); i += 1
                elif v == "增":  # C 系 ++：栈顶自增一（单字指令，只动栈顶）
                    self.栈.append(self.弹(1, 位)[0] + 1); i += 1
                elif v == "损":  # C 系 --：栈顶自减一
                    self.栈.append(self.弹(1, 位)[0] - 1); i += 1
                elif v == "挂":  # V2.0：挂(账名) 立空账（旧账重建）
                    self.账[str(self.弹(1, 位)[0])] = {}; i += 1
                elif v == "入":  # 入(账,键,量)：账[键]+=量（弹序 账,键,量=栈底先推先取）
                    账名, 键, 量 = self.弹(3, 位)
                    b = self.取账(str(账名), 位); k2 = str(键)
                    if k2 in b:
                        try: b[k2] = b[k2] + 量
                        except TypeError: raise 链错("入账量须为数@%s" % 位)
                    else: b[k2] = 量
                    i += 1
                elif v == "置":  # 置(账,键,量)：账[键]=量
                    账名, 键, 量 = self.弹(3, 位)
                    self.取账(str(账名), 位)[str(键)] = 量; i += 1
                elif v == "查":  # 查(账,键)：取值；无键报错不猜
                    账名, 键 = self.弹(2, 位)
                    b = self.取账(str(账名), 位); k2 = str(键)
                    if k2 not in b: raise 链错("账「%s」无键「%s」@%s" % (账名, 键, 位))
                    self.栈.append(b[k2]); i += 1
                elif v == "有":  # 有(账,键)：1/0；无账作 0
                    账名, 键 = self.弹(2, 位)
                    b = self.账.get(str(账名))
                    self.栈.append(1 if (b is not None and str(键) in b) else 0); i += 1
                elif v == "钥":  # 钥(账)：键逗号串
                    账名 = str(self.弹(1, 位)[0])
                    self.栈.append("，".join(self.取账(账名, 位).keys())); i += 1
                elif v == "切":  # 切(文)：分子逗号串
                    s = self.只串(self.弹(1, 位)[0], 位, "切")
                    self.栈.append("，".join(s)); i += 1
                elif v == "对":  # 对(文)：邻对逗号串（猫不会飞→猫不，不会，会飞）
                    s = self.只串(self.弹(1, 位)[0], 位, "对")
                    self.栈.append("，".join(s[m] + s[m + 1] for m in range(len(s) - 1))); i += 1
                elif v == "摘":  # 摘(串,数)：零基取项（逗号为轨，无逗号即一项——V2.0 留痕：
                    # 对("不会")="不会" 曾被字数兜底劈成 不/会，砌段全 miss、召回空）
                    串, 数 = self.弹(2, 位)
                    s = self.只串(串, 位, "摘"); n = 数 if isinstance(数, int) else None
                    if n is None: raise 链错("摘索引须为数@%s" % 位)
                    项 = s.split("，")
                    if not (0 <= n < len(项)): raise 链错(
                        "摘越界@%s：%d／共%d项" % (位, n, len(项)))
                    self.栈.append(项[n]); i += 1
                elif v == "数":  # 数(串)：逗号项数（无逗号=1 项；要数字数先 切）
                    s = self.只串(self.弹(1, 位)[0], 位, "数")
                    self.栈.append(s.count("，") + 1); i += 1
                elif v == "同":  # 同(a,b)：判等 1/0
                    a, b = self.弹(2, 位); self.栈.append(1 if a == b else 0); i += 1
                elif v == "接":  # 接(a,b)：作串拼接
                    a, b = self.弹(2, 位); self.栈.append(str(a) + str(b)); i += 1
                elif v == "夹":  # 夹(v,下,上)：clamp（弹序 v,下,上）
                    x, 下, 上 = self.弹(3, 位)
                    self.栈.append(max(下, min(x, 上))); i += 1
                elif v == "说":
                    self.出.append(str(self.弹(1, 位)[0])); i += 1
                elif v == "问":
                    if not self.进料: raise 链错("问@%s 无进料" % 位)
                    行 = self.进料.pop(0)
                    try: self.栈.append(int(float(行)))
                    except ValueError: self.栈.append(行)
                    i += 1
                elif v == "记":
                    self.名[self.链们[k][i + 1][1]] = self.弹(1, 位)[0]; i += 2
                elif v == "取":
                    nm = self.链们[k][i + 1][1]
                    if nm not in self.名: raise 链错("未定义名「%s」@%s" % (nm, 位))
                    self.栈.append(self.名[nm]); i += 2
                elif v == "标": i += 2
                elif v == "往":
                    nm = self.链们[k][i + 1][1]
                    if nm not in self.标: raise 链错("标缺失「%s」" % nm)
                    k, i = self.标[nm], 0
                elif v == "若":
                    if self.弹(1, 位)[0]:
                        i += 1
                    else:
                        j = next((m for m in range(i + 1, len(self.链们[k]))
                                  if self.链们[k][m] == ("op", "否则")), None)
                        i = len(self.链们[k]) if j is None else j + 1
                elif v == "否则": i += 1  # 若-真路径走到这，跳过
                else: raise 链错("未知指令「%s」@%s" % (v, 位))
            k += 1; i = 0
        return self

演示 = [
    ("汉语·见面", """「总司令好，这是分子链编程语言」说。
三 五 加 说。七 六 乘 说。
「graduate」 切 数 说。""", False, None),
    ("汉语·斐波那契", """〇记甲。一记乙。〇记丙。
标环。
取甲 取乙 加 记丁。
取乙记甲。取丁记乙。
取丙 一 加 记丙。
取丙 十 比 若 往环 否则。
取甲说。""", False, None),
    ("外来语·同程斐波那契", """0 set 甲。1 set 乙。0 set 丙。
label 环。
get 甲 get 乙 add set 丁。
get 乙 set 甲。get 丁 set 乙。
get 丙 1 add set 丙。get 丙 10 lt if goto 环 else。
get 甲 print。""", True, None),
    ("外来语·考察期", """「考察旗：out 在考察期，先跑后批」out。""", True, None),
    ("外来语·拒入", """xyz 说。""", True, None),
    ("汉语·自增自减", """〇记甲。取甲 增 记甲。取甲 说。
取甲 损 说。""", False, None),
    ("外来语·C系斐波那契", """0 set 甲。1 set 乙。0 set 丙。
label 环。
get 甲 get 乙 add set 丁。
get 乙 set 甲。get 丁 set 乙。
get 丙 inc set 丙。get 丙 10 lt if goto 环 else。
get 甲 print。""", True, None),
]

引擎进料 = ["猫不会飞", "猫爱吃鱼", "bye", "不会"]
引擎应出 = ["小式听令：喂断言，bye 收兵；考题直说", "忆得：猫不会飞‖分=162"]

def 载主件(哪版):
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "一式学习引擎_主件_%s.txt" % 哪版)
    try:
        with open(p, encoding="utf-8") as f: return f.read()
    except OSError: return None

def 跑演示(进料=None):
    演示全书 = list(演示)
    for 哪版, 外 in (("汉语", False), ("外来", True)):
        源 = 载主件(哪版)
        演示全书.append(("一式学习引擎·主件%s" % 哪版, 源, 外, 引擎进料))
    果 = []
    for 名, 源, 外, 料 in 演示全书:
        if 源 is None:
            果.append({"名": 名, "外来": 外, "出": [], "步数": 0, "栈空": False,
                       "口岸": {"白": [], "考察": [], "拒": 0},
                       "错": "主件文件缺失（法器分家：器不内嵌法）"})
            continue
        try:
            it = 解释器(源, 外来=外, 进料=料).跑()
            果.append({"名": 名, "外来": 外, "出": it.出, "步数": it.步数,
                       "栈空": len(it.栈) == 0, "口岸": it.口岸, "错": None})
        except 链错 as e:
            果.append({"名": 名, "外来": 外, "出": [], "步数": 0, "栈空": False,
                       "口岸": {"白": [], "考察": [], "拒": 0}, "错": str(e)})
    return 果

def 串外零拉丁(源):
    """「」串外不得有 ASCII 字母（法=主件，汉字零拉丁口径）。"""
    净, i, n = [], 0, len(源)
    while i < n:
        if 源[i] == "「":
            j = 源.find("」", i + 1)
            if j < 0: return False
            i = j + 1; continue
        净.append(源[i]); i += 1
    return not any(c.isascii() and c.isalpha() for c in "".join(净))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--程", default=None, help="程序文件路径；不给=跑九个内置演示")
    ap.add_argument("--外来", action="store_true", help="程序按外来语（英/PY/C 系关键字）过口岸归化")
    ap.add_argument("--进料", default=None, help="问 指令的进料文件（每行一条）")
    ap.add_argument("--前缀", default="输出/分子链语言")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.前缀) or ".", exist_ok=True)
    进料 = open(a.进料, encoding="utf-8").read().splitlines() if a.进料 else None
    if a.程:
        源 = open(a.程, encoding="utf-8").read()
        it = 解释器(源, 外来=a.外来, 进料=进料).跑()
        open(a.前缀 + ".输出.txt", "w", encoding="utf-8").write(
            "归化后源码:\n" + it.源码 + "\n口岸: " + json.dumps(it.口岸, ensure_ascii=False) +
            "\n\n输出:\n" + "\n".join(map(str, it.出)) + "\n")
        print("\n".join(map(str, it.出)))
        return
    果 = 跑演示(进料)
    预期 = {0: ["总司令好，这是分子链编程语言", "8", "42", "8"],
            1: ["55"], 2: ["55"],
            3: ["考察旗：out 在考察期，先跑后批"], 4: [],
            5: ["1", "0"], 6: ["55"], 7: 引擎应出, 8: 引擎应出}
    自检 = []
    for idx, r in enumerate(果):
        想 = 预期.get(idx, [])
        过 = (r["出"] == 想) and (("口岸拒入" in (r["错"] or "")) if idx == 4 else r["错"] is None)
        自检.append({"条": "演示「%s」出=%s%s" % (r["名"], 想, "（预期拒入）" if idx == 4 else ""), "过": 过,
                     "据": "实出=%s 错=%s" % (r["出"], r["错"])})
    自检.append({"条": "外来语版与汉语版同程同果（绿卡归化后同权）",
                 "过": 果[1]["错"] is None and 果[1]["出"] == 果[2]["出"] and 果[2]["错"] is None,
                 "据": "%s vs %s" % (果[1]["出"], 果[2]["出"])})
    自检.append({"条": "C 系版与汉语版同程同果（inc/dec 绿卡同权）",
                 "过": 果[1]["错"] is None and 果[1]["出"] == 果[6]["出"] and 果[6]["错"] is None,
                 "据": "%s vs %s（V1.2 签发令：++/-- 入白名单）" % (果[1]["出"], 果[6]["出"])})
    自检.append({"条": "自增自减：增/损各动栈顶一（C 系 ++/-- 汉字化）",
                 "过": 果[5]["错"] is None and 果[5]["出"] == ["1", "0"],
                 "据": "实出=%s" % 果[5]["出"]})
    自检.append({"条": "增/损不在算符集（单字指令不弹两数——V1.0「比」的覆辙留痕）",
                 "过": not ({"增", "损"} & 算符),
                 "据": "算符=%s" % sorted(算符)})
    自检.append({"条": "跑起来的演示栈皆空（不留残渣；拒入未跑不计）",
                 "过": all(r["栈空"] for r in 果 if r["错"] is None),
                 "据": "; ".join("%s栈空=%s" % (r["名"], r["栈空"]) for r in 果 if r["错"] is None)})
    自检.append({"条": "考察期：out 过口岸走考察表，旗标落回执，程序照跑",
                 "过": 果[3]["错"] is None and 果[3]["出"] == 预期[3] and 果[3]["口岸"]["考察"] == ["out"],
                 "据": "口岸=%s" % 果[3]["口岸"]})
    自检.append({"条": "拒入：非白名单非考察，口岸当场拦下报错",
                 "过": 果[4]["错"] is not None and "口岸拒入" in 果[4]["错"],
                 "据": "错=%s" % 果[4]["错"]})
    自检.append({"条": "串内护航：「」里的外语不过口岸",
                 "过": (lambda it: it.出 == ["hello world"] and it.口岸 == {"白": [], "考察": [], "拒": 0})(
                     解释器("「hello world」说。", 外来=True).跑()),
                 "据": "「hello world」原样出，口岸零记录"})
    自检.append({"条": "白名单∩考察表＝∅（绿卡与考察不撞号）",
                 "过": not (set(白名单) & set(考察表)),
                 "据": "白=%d 考=%d" % (len(白名单), len(考察表))})
    自检.append({"条": "考察表锚点皆合法指令（考察不发假证）",
                 "过": all(v in 单字指令 or v in 带名指令 or v == "否则" for v in 考察表.values()),
                 "据": "%s" % 考察表})
    自检.append({"条": "内建十三字全在指令集（挂入置查有钥切对摘数同接夹）",
                 "过": {"挂", "入", "置", "查", "有", "钥", "切", "对", "摘", "数", "同", "接", "夹"} <= 单字指令,
                 "据": "单字指令=%d 个" % len(单字指令)})
    自检.append({"条": "内建十三字绿卡锚点齐（每个汉字至少一张外来绿卡）",
                 "过": {"挂", "入", "置", "查", "有", "钥", "切", "对", "摘", "数", "同", "接", "夹"} <= set(白名单.values()),
                 "据": "锚点=%s" % sorted(set(白名单.values()))})
    自检.append({"条": "引擎·汉语主件召回「猫不会飞‖分=162」（喂两断言，考题不会）",
                 "过": 果[7]["错"] is None and 果[7]["出"] == 引擎应出,
                 "据": "实出=%s 步数=%s" % (果[7]["出"], 果[7]["步数"])})
    自检.append({"条": "引擎·外来主件同果（绿卡归化后同权：say/ask/book/put…全过口岸）",
                 "过": 果[8]["错"] is None and 果[8]["出"] == 引擎应出 and len(果[8]["口岸"]["白"]) > 0,
                 "据": "实出=%s 口岸白=%s" % (果[8]["出"], 果[8]["口岸"]["白"])})
    自检.append({"条": "引擎汉外同程同果（两主件一法两译，果必须一致）",
                 "过": 果[7]["错"] is None and 果[8]["错"] is None and 果[7]["出"] == 果[8]["出"]
                       and 果[7]["步数"] == 果[8]["步数"],
                 "据": "汉%s/%s步 vs 外%s/%s步" % (果[7]["出"], 果[7]["步数"], 果[8]["出"], 果[8]["步数"])})
    for 哪版, idx in (("汉语", 7), ("外来", 8)):
        源 = 载主件(哪版)
        净 = (lambda x: 串外零拉丁(x[0]))(归化(源)) if 哪版 == "外来" and 源 is not None else None
        自检.append({"条": 哪版 == "汉语" and "主件汉语「」串外零拉丁（法=汉字，cargo 在串内）"
                     or "主件外来归化后零拉丁（口岸全绿，上岸皆汉字）",
                     "过": (源 is not None and 串外零拉丁(源)) if 哪版 == "汉语" else (净 is True),
                     "据": 源 is None and "主件缺失" or (
                         哪版 == "汉语" and "串外拉丁字母=0" or "归化后串外拉丁字母=0")})
    rec = {"件": "分子链编程语言·V2.0", "指令族": 族, "白名单": 白名单, "试运行目录": 考察表,
           "演示": 果, "自检": 自检,
           "自检未过": sum(1 for x in 自检 if not x["过"]),
           "法": {"根本": "程序=链，字=指令单体，部首=指令族",
                  "口岸制": "白名单=绿卡（综审签发）／试运行目录=考察期（先跑后批，首肯转正）／其余拒入；器不自动签发",
                  "内建十三字": "V2.0 通用机层：挂入置查有钥切对摘数同接夹；账键禁 ，；=「」；查无键报错，有遇无账作0",
                  "绿卡批量": "V2.0 签 say/ask/book/put/lay/peek/keys/pairs/pick/count/same/cat/clamp/has/bump/drop/chars/chars（共35）",
                  "引擎": "一式学习引擎=两主件链（汉语/外来同构）；学习200毫/对，衰×9÷10夹50..4000，召回只计考题对∩权账",
                  "控制": "标/往·若/否则（扁平不嵌套）·终",
                  "诚实": "栈亏/裸名/未定义/标缺失/除零/口岸拒入/无账无键/摘越界/死循环护栏，全报错不猜"}}
    正文 = json.dumps(rec, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    rec["钉"] = hashlib.sha256(正文.encode()).hexdigest()[:16]
    json.dump(rec, open(a.前缀 + ".回执.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    lines = []
    for r in 果:
        lines.append("== %s%s ==" % (r["名"], "（过口岸）" if r["外来"] else ""))
        if r["错"] is not None:
            lines.append("错: " + r["错"])
        else:
            if r["口岸"]["考察"]:
                lines.append("口岸提示：考察期单体 %s（试运行，待总司令首肯）" % "/".join(r["口岸"]["考察"]))
            lines.extend(r["出"])
    open(a.前缀 + ".输出.txt", "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(json.dumps({"演示": [{"名": r["名"], "出": r["出"], "错": r["错"]} for r in 果],
                      "自检未过": rec["自检未过"], "钉": rec["钉"]},
                     ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()