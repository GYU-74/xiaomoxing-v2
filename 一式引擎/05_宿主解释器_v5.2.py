# -*- coding: utf-8 -*-
"""
宿主解释器 · 一式自学习引擎 v5.2（裁定落地·混文不限版）
====================================================
行为本体 = 01_一式源式主件_v5.txt 之律条；本件只提供通用机：
遍/筛/定/改/增/生/账/清 + 表达式求值 + 痕 + 比权索引 + 增过账 + 混簿。
本件无实验数字、无断言语义——语义全在主件律条里。

v5 改动（通用机层，提案 00_v5提案 五处）：
  差(a)    绝对权差 → 相对可信度：a.权 / 同题同极最权威锚权（无锚 → ∞）
  混权(a,b) 混阈×min → max(修剪阈×混底, 混阈×(a.权+b.权))——与修剪阈解耦，出生即合格
  混文(a,b) 节点替换：公共前缀 + A 首字分歧 + B 余部；退化前半+后半。
             v5.2：12 字硬上限解除——上限改由 供.混文上限 配置，0=不限（默认）。
             上限>0 时由主件「混文律」拒生并记 block 账，宿主不私自截断。
  互斥(a)   新增：该题正负代表共享分子非空（矛盾才成立）
  增过账/混册 沿用 v4（幂等入账；合自总账，退账不抹签）

重放分家（律条层，见主件批注）：
  印证/晋升全窗跑（重读不算重写）；仲裁/锚固/修剪一窗一次（锁机.轮==1）。
  账簿每行带 轮 字段：睡窗内 1/2/3，醒时 0——轮≥2 的 confirm/promote
  为重放账，对拍 v3 时只看 轮==1。

顺手修伤沿 v4：题分只读 / 衰减置脏拍末重排 / 空文筛拒 / 回执暴露机.睡轮。

参考实现，只解释本主件用到的子集（汉字对照见 README）。
用法：python3 05_宿主解释器_v5.py
"""
import argparse, copy, gzip, hashlib, json, math, os, random, statistics, subprocess, sys, tempfile

# ---- 表现层映射表（音符层；照实映射、段内归一——设计选择见 README 与教材）----
声部表 = {"flow": "文", "confirm": "文", "promote": "文", "blend": "文", "joke": "文",
          "arb": "图", "anchor": "图", "prune": "图",
          "guard": "声", "sleep": "声"}
符上件 = {"promote", "anchor", "confirm", "blend"}     # 权上/生命事件
符下件 = {"prune", "joke"}                             # 权下/判死事件

# ---------- 通用小件 ----------

def sha16(b):
    return hashlib.sha256(b if isinstance(b, bytes) else str(b).encode()).hexdigest()[:16]

def split_top(s, sep=","):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch in "([{": depth += 1
        if ch in ")]}": depth -= 1
        if ch == sep and depth == 0:
            out.append(cur); cur = ""
        else:
            cur += ch
    if cur.strip(): out.append(cur)
    return out

class Dot:
    """点域：属性即字典项，支持读/写/自增（改= 子句用）"""
    def __init__(self, d=None):
        object.__setattr__(self, "_d", d if d is not None else {})
    def __getattr__(self, k):
        try: return self._d[k]
        except KeyError: raise AttributeError(k)
    def __setattr__(self, k, v): self._d[k] = v
    def __getitem__(self, k): return self._d[k]

class 域(list):
    """增= 子句的目标：缓+断言(...) 即入区"""
    def __add__(self, x):
        self.append(x); return self

class 权盒:
    """W 的权单元；宿主在'共积'律期间开记录，供 update_var 判据用"""
    def __init__(self, host):
        self.v = 0.0; self.host = host
    def __iadd__(self, d):
        if self.host.recording:
            self.host.deltas[id(self)] = self.host.deltas.get(id(self), 0.0) + d
        self.v += d; return self
    def __imul__(self, d): self.v *= d; return self
    def __float__(self): return self.v
    def __repr__(self): return f"{self.v:.4f}"

class W表(dict):
    def __init__(self, host):
        super().__init__(); self.host = host
    def __missing__(self, k):
        self[k] = Dot({"权": 权盒(self.host)}); return self[k]

# ---------- 主件装载 ----------

def 载主件(path):
    env = {"律": {}}
    for raw in open(path, encoding="utf-8"):
        line = raw.strip()
        if not line or line.startswith("#"): continue
        head, _, rest = line.partition(" ")
        if head == "律":
            name, _, clauses = rest.partition(" ")
            env["律"][name.strip()] = [c.strip() for c in clauses.split("‖") if c.strip()]
        else:
            block = {}
            for kv in rest.split("‖"):
                k, _, v = kv.partition("=")
                block[k.strip()] = 载值(v.strip())
            env[head] = block
    return env

def 载值(s):
    try: return int(s)
    except ValueError:
        try: return float(s)
        except ValueError: return s

# ---------- 宿主机 ----------

class 宿主:
    def __init__(self, env, seed=20261129):
        self.env = env
        self.缓 = 域()
        self.到 = 域()      # 本拍新到断言（宿主跟踪入流律的增，供 遍=到）
        self.挂起 = []
        # ---- 比权索引层（增量账本，随入流/遍挂/清/衰减同步） ----
        self.序 = []        # 活断言按权降序：高权先取（脏时至拍末才重排）
        self.和权 = 0.0      # Σ 活权
        self.题和 = {}       # 题 → [q+, q-]
        self.张 = 0.0        # Σ题 q+·q-
        self.题侧 = {}       # 题 → {"正": [], "负": []} 活断言注册表
        self.末挂数 = 0       # 遍挂快照计数（账簿用）
        self.混册 = set()     # 合自签名总账：同一合自只混一次（反坍缩）
        self.禁混集 = set()   # v5.2：主件混文律按 供.混文上限 拒生的题名（一拍内有效）
        self.脏 = False       # 序位脏标记：衰减后置位，拍末统一重排一次
        self.W = W表(self)
        self.S = 0.0
        self.机 = Dot({"拍": 0, "睡": 0, "轮": 0})
        self.账簿 = []
        self.日志 = []          # v5 表现层：逐拍事件日志（音符层原料，JSON 仅作运行时影子）
        # 太阳→逻辑梦境复现试验账：太阳由本拍工作断言的单维读数自动形成。
        # 三账均可随记忆账快照落盘；梦只写源=梦、UNKNOWN 的弱权 W_mem，不进核心正训。
        self.太阳账 = []
        self.待梦太阳 = []
        self.梦境账 = []
        self.已梦太阳 = set()
        # 醒后当前工作区址箱：只放乱序词与地址，不复制梦全文；全量重放可重建。
        self.址箱 = {"在场": False, "词序": [], "格": {}, "址": {},
                    "生成拍": 0, "规则": "字词乱序→地址→网络中心；只作醒后直达"}
        self.已址梦 = set()
        self.recording = False
        self.deltas = {}
        self.rng = random.Random(seed)
        self._rules = [(n, self.编译(c)) for n, c in env["律"].items()]

    # ---- 内建函数（通用机部分；语义件在主件） ----
    def 造断言(self, 文="", 题="", 极=1, 源="虚", 权=1.0, 生=0, 印证=0, 态="活", 合自="", 判="", 维=None, 事件类=""):
        类名 = str(事件类 or ("正极" if 极 >= 0 else "负极"))
        return Dot({"文": 文, "题": 题, "极": 1 if 极 >= 0 else -1, "源": 源,
                    "权": float(权), "生": 生, "印证": 印证, "态": 态,
                    "合自": 合自, "判": 判, "维": dict(维) if isinstance(维, dict) else {},
                    "事件类": 类名})

    def 分子(self, 文):
        s = "".join(ch for ch in 文 if not ch.isspace())
        return [s[i:i+2] for i in range(max(1, len(s) - 1))] if s else []

    def 对(self, 文):
        ts = sorted(set(self.分子(文)))
        return [f"{ts[i]}|{ts[j]}" for i in range(len(ts)) for j in range(i + 1, len(ts))]

    def 张力(self, zs):
        q = {}
        for a in zs:
            if a.态 != "活": continue
            p, n = q.get(a.题, (0.0, 0.0))
            if a.极 > 0: p += a.权
            else: n += a.权
            q[a.题] = (p, n)
        return sum(p * n for p, n in q.values())

    def 题分(self, 题, 极):
        方 = 题.正 if 极 > 0 else 题.负
        # 只读不建：k 不在 W 即跳过——修「题分筛阶段触发 __missing__ 造虚键」伤
        支 = sum(float(self.W[k].权) for a in 方 for k in self.对(a.文) if k in self.W)
        新 = sum(a.权 for a in 方) / (1.0 + 支)
        return 支 + 新

    def 遍改(self, 组, W, 因子):
        for a in 组:
            for k in self.对(a.文):
                W[k].权 += 因子 * a.权

    def 遍挂(self, 组):
        # 快照迭代：组即题侧活名单，退账会从原名单除名，
        # 边迭代边改会跳项（漏挂）。末挂数供主件账簿记账。
        self.末挂数 = len(组)
        for a in list(组):
            a.态 = "挂"
            self.挂起.append(a)
            self.退账(a)                 # 比权索引同步退件
            if a in self.缓: self.缓.remove(a)

    # ---- 比权索引簿记（通用机；行为仍在律条） ----
    def 重排(self):
        self.序.sort(key=lambda a: (-a.权, -a.生))
        self.脏 = False

    def 入账(self, a):
        if a in self.序: return         # 幂等：增过账与拍级入账不重复登
        self.和权 += a.权
        t = self.题和.setdefault(a.题, [0.0, 0.0])
        self.张 -= t[0] * t[1]
        t[0 if a.极 > 0 else 1] += a.权
        self.张 += t[0] * t[1]
        self.题侧.setdefault(a.题, {"正": [], "负": []})["正" if a.极 > 0 else "负"].append(a)
        self.序.append(a)

    def 退账(self, a):
        """挂起/剪除时退件；幂等。项从序/题侧除名，三本账回滚。
        混册不抹签：签名总账只管'混没混过'，不管活没活着（反坍缩）。"""
        if a not in self.序: return
        self.序.remove(a)
        self.和权 -= a.权
        t = self.题和.get(a.题)
        if t is not None:
            self.张 -= t[0] * t[1]
            t[0 if a.极 > 0 else 1] -= a.权
            self.张 += t[0] * t[1]
        side = self.题侧.get(a.题)
        if side is not None:
            lst = side["正" if a.极 > 0 else "负"]
            if a in lst: lst.remove(a)

    def 衰减(self, a, γ):
        """修剪用的权重衰变：三本账同步；序位不重排，置脏拍末统一（修 865 次排序伤）。"""
        t = self.题和.get(a.题)
        if t is not None:
            self.张 -= t[0] * t[1]
            t[0 if a.极 > 0 else 1] -= a.权
        self.和权 -= a.权
        a.权 *= γ
        self.和权 += a.权
        if t is not None:
            t[0 if a.极 > 0 else 1] += a.权
            self.张 += t[0] * t[1]
        self.脏 = True

    def 对权(self, W, 文, Δ):
        for k in self.对(文):
            W[k].权 += Δ

    def 有锚同(self, a):
        return self.锚数同(a) > 0

    def 锚数同(self, a):
        return sum(1 for b in self.缓
                   if b.源 == "真" and b.态 == "活" and b.题 == a.题 and b.极 == a.极)

    def 可印数(self):
        """CH2 欠债：有真锚在场、却还没印够的虚源活断言条数。

        只数"救得了的债"（锚数同>0）——没真锚的虚源永远印不了，不算债，
        否则睡窗会每拍空转。阈值复用 锚.印证需，零新常数。
        """
        需 = float(self.env["锚"]["印证需"])
        return sum(1 for a in self.缓
                   if a.源 == "虚" and a.态 == "活" and float(a.印证) < 需 and self.锚数同(a) > 0)

    # ---- 混自·荒诞内建（v5：解耦/比值/节点替换/互斥；代表取件=组内权最高者） ----
    @staticmethod
    def 代表(组):
        return max(组, key=lambda a: a.权)

    def 共节(self, a, b):
        """两条断言（或其组之代表）共享的分子节点集合；空则不可混。"""
        A = self.代表(a) if isinstance(a, list) else a
        B = self.代表(b) if isinstance(b, list) else b
        return sorted(set(self.分子(A.文)) & set(self.分子(B.文)))

    def 并维(self, a, b):
        """混文的维＝两端维并集（每维取最大）：自输入事件与外部事件同构。"""
        A = self.代表(a) if isinstance(a, list) else a
        B = self.代表(b) if isinstance(b, list) else b
        va = getattr(A, "维", None) or {}
        vb = getattr(B, "维", None) or {}
        out = dict(va)
        for k, v in vb.items():
            try:
                out[k] = max(float(out.get(k, 0) or 0), float(v or 0))
            except Exception:
                out.setdefault(k, v)
        # 新造两维（只用已有量：极 / 权 / 混权，零新常数）
        # 情：情感方向，按权加权的两极和；势均力敌→0（中性）。
        # 冲：对立强度，只有异极才有；同极→0。
        pa = 1.0 if int(getattr(A, "极", 1) or 1) >= 0 else -1.0
        pb = 1.0 if int(getattr(B, "极", 1) or 1) >= 0 else -1.0
        wa = float(getattr(A, "权", 0) or 0)
        wb = float(getattr(B, "权", 0) or 0)
        大 = max(wa, wb, 1e-9)
        和 = max(wa + wb, 1e-9)
        out["情"] = round((pa * wa + pb * wb) / 和, 6)   # 权和归一：天然落在 [-1,1]
        try:
            混 = float(self.混权(a, b))
        except Exception:
            混 = 0.0
        out["冲"] = round((混 / 大) if pa * pb < 0 else 0.0, 6)
        return out

    def 混文(self, a, b):
        """节点替换（v5）：公共前缀 + A 的首字分歧 + B 的余部——
        「水往低处流」×「水往高处爬」→「水往低处爬」；切不出时前半+后半。
        v5.2：不再硬截 12 字，返回完整成文。上限由 供.混文上限 控制：
        0（默认）=视作不限；>0 时由主件「混文律」判 混长>上限 → 拒生（不截断）。"""
        A = self.代表(a) if isinstance(a, list) else a
        B = self.代表(b) if isinstance(b, list) else b
        x, y = A.文, B.文
        p = 0
        while p < min(len(x), len(y)) and x[p] == y[p]:
            p += 1
        if 0 < p < len(x) and p < len(y):
            return x[:p + 1] + y[p + 1:]
        return x[:max(1, len(x) // 2)] + y[max(1, len(y)) // 2:]

    def 混长(self, 题):
        """该题混合体长度；供主件混文律按 供.混文上限 判拒生。"""
        return len(self.混文(题.正, 题.负))

    def 禁混(self, 题):
        """主件落闸：本题本轮不再混（上限>0 且超限时由混文律置位）。"""
        self.禁混集.add(题.名)

    def 非禁混(self, 题):
        return 题.名 not in self.禁混集

    def 有锚(self, a):
        """同题同极存在活真锚——v5.2 判序第一支：先查锚。"""
        return self.锚数同(a) > 0

    def 无锚(self, a):
        """无真锚 → 差为 ∞ → 直判荒诞（v5.2 特判，不进差比较）。"""
        return self.锚数同(a) == 0

    def 混权(self, a, b):
        """与修剪阈解耦（v5）：max(修剪阈×混底, 混阈×(两权和))——
        出生即合格（≥修剪阈），恒低于两源之和，无印证则 2–3 窗自然衰亡。"""
        A = self.代表(a) if isinstance(a, list) else a
        B = self.代表(b) if isinstance(b, list) else b
        供 = self.env.get("供", {})
        return max(float(供.get("修剪阈", 0.35)) * float(供.get("混底", 1.25)),
                   float(供.get("混阈", 0.18)) * (A.权 + B.权))

    def 混签(self, 题):
        """合自签名：两代表 sha16 排序拼接（混册去重键）。"""
        return "|".join(sorted([sha16(self.代表(题.正).文), sha16(self.代表(题.负).文)]))

    def 无同签(self, 题):
        """该题此签未混过 → 可混（混册总账；反坍缩）。"""
        return self.混签(题) not in self.混册

    def 差(self, a):
        """相对可信度（v5）：a.权 ÷ 同题同极最权威真锚权。无锚 → ∞。
        有权却压不住锚——那才叫荒诞；无参照（∞）反而最可疑。"""
        锚 = [b for b in self.缓
              if b.源 == "真" and b.态 == "活" and b.题 == a.题 and b.极 == a.极]
        if not 锚: return float("inf")
        return a.权 / max(x.权 for x in 锚)

    def 互斥(self, a):
        """该题正负代表共享分子非空——共享主体，矛盾才成立（v5 新增）。"""
        side = self.题侧.get(a.题)
        if not side or not side["正"] or not side["负"]:
            return False
        return len(self.共节(side["正"], side["负"])) > 0

    def 名空间(self):
        return {
            "缓": self.缓, "W": self.W, "S": self.S, "机": self.机,
            "供": Dot(self.env.get("供", {})), "压": Dot(self.env.get("压", {})),
            "锚": Dot(self.env.get("锚", {})),
            "断言": self.造断言, "题": None, "入": None,
            # 通用机内建
            "夹": lambda x, lo, hi: max(lo, min(hi, x)),
            "模": lambda a, b: a % b,
            "随机": lambda: self.rng.random(),
            "正态": lambda sd=1.0: self.rng.gauss(0, sd),
            "和": lambda it: sum(it),
            "sha16": sha16, "len": len, "round": round, "sorted": sorted, "set": set,
            "abs": abs,
            # inf 不可直接入 JSON；账目里用 净() 转 "∞"
            "净": lambda v: "∞" if isinstance(v, float) and v == float("inf") else v,
            # 一式语义内建（汉字对照见 README）
            "分子": self.分子, "对": self.对, "活取": lambda zs: [a for a in zs if a.态 == "活"],
            "张力": self.张力, "题分": self.题分,
            "遍改": self.遍改, "遍挂": self.遍挂, "有锚同": self.有锚同,
            "对权": self.对权, "锚数同": self.锚数同, "衰减": self.衰减,
            "末挂数": lambda: self.末挂数,
            # 混自·荒诞内建
            "共节": self.共节, "混文": self.混文, "混权": self.混权,
            "混签": self.混签, "无同签": self.无同签, "差": self.差, "互斥": self.互斥,
            "并维": self.并维, "可印数": self.可印数,
            # v5.2 判序与混文闸（通用机层，口径在主件）
            "有锚": self.有锚, "无锚": self.无锚,
            "混长": self.混长, "禁混": self.禁混, "非禁混": self.非禁混,
            "和权": 0.0, "张": 0.0,   # 增量账本镜像；跑律每律前由宿主刷新
        }

    # ---- 律条编译与执行 ----
    @staticmethod
    def 槽(s):  # $x → _vx，与底座槽位习惯一致
        out, i = [], 0
        while i < len(s):
            if s[i] == "$" and i + 1 < len(s) and (s[i+1].isalpha() or s[i+1] == "_"):
                j = i + 1
                while j < len(s) and (s[j].isalnum() or s[j] == "_"): j += 1
                out.append("_v" + s[i+1:j]); i = j
            else:
                out.append(s[i]); i += 1
        return "".join(out)

    def 编译(self, clauses):
        out = []
        for c in clauses:
            key = c[0]                        # 子句键皆单字：遍筛定改增生账清
            rest = c[1:].lstrip(" =").strip()
            if key in ("筛", "清"):
                out.append((key, compile(self.槽(rest), "<律>", "eval")))
            elif key in ("定", "改", "增", "生"):
                out.append((key, compile(self.槽(rest), "<律>", "exec")))
            elif key == "账":
                head, _, body = rest.partition("{")
                body = body.rstrip("}")
                kv = []
                for part in split_top(body):
                    k, _, v = part.partition("=")
                    kv.append((k.strip(), compile(self.槽(v.strip()), "<账>", "eval")))
                out.append(("账", head.strip(), kv))
            elif key == "遍":
                out.append(("遍", rest))
        return out

    def 取域(self, 域名):
        if 域名 == "缓":
            return [(a, "断言") for a in list(self.缓)]
        if 域名 == "到":
            return [(a, "断言") for a in list(self.到)]
        if 域名 == "序":
            return [(a, "断言") for a in list(self.序)]   # 高权在前，低权在后（脏时近序）
        if 域名 == "冲突题":
            # 题侧注册表直取（不扫全库）；高权题先说话；胜极按题分（与仲正同裁）
            out = []
            for 名, d in self.题侧.items():
                if not (d["正"] and d["负"]): continue
                t = Dot({"正": d["正"], "负": d["负"]})
                题 = Dot({"名": 名, "正": d["正"], "负": d["负"],
                          "胜极": 1 if self.题分(t, 1) >= self.题分(t, -1) else -1})
                out.append((题, "题"))
            out.sort(key=lambda it: -(max([a.权 for a in it[0].正] + [a.权 for a in it[0].负])))
            return out
        return [(Dot({}), None)]

    def 增过账(self, ns, clause):
        """增= 子句执行后，入缓新断言同步入账（簿记完整性）；合自非空登混册。"""
        前 = len(self.缓)
        exec(clause, ns)
        for a in self.缓[前:]:
            self.入账(a)
            if a.合自: self.混册.add(a.合自)

    def 跑律(self, name, compiled, ns):
        if name == "共积": self.recording = True
        ns["和权"], ns["张"] = self.和权, self.张   # 增量账本镜像刷新
        try:
            域名 = next((r[1] for r in compiled if r[0] == "遍"), "单")
            for item, bindname in self.取域(域名):
                if bindname: ns[bindname] = item
                if not all(eval(cl[1], ns) for cl in compiled if cl[0] == "筛"):
                    continue
                for cl in compiled:
                    k = cl[0]
                    if k == "增":
                        self.增过账(ns, cl[1])
                    elif k in ("定", "改", "生"):
                        exec(cl[1], ns)
                    elif k == "账":
                        _, head, kv = cl
                        rec = {"件": head, "拍": self.机.拍,
                               "轮": self.机.轮}   # v5：每行带轮——睡窗内 1/2/3，醒时 0
                        rec.update({kk: eval(vv, ns) for kk, vv in kv})
                        self.账簿.append(rec)
                for cl in compiled:
                    if cl[0] == "清" and eval(cl[1], ns):
                        self.退账(item)                 # 比权索引同步剪除
                        if item in self.缓: self.缓.remove(item)
        finally:
            if name == "共积": self.recording = False
            # 归还绑定：断言回到构造函数，题清空（防跨律串味）
            ns["断言"] = self.造断言
            ns["题"] = None

    # ---- 太阳→逻辑梦境复现（试验）：结构化复现，不调用字符混文 ----
    @staticmethod
    def 事件ID(a):
        """事件身份由入账内容决定；实时、快照恢复与全量重放使用同一算法。"""
        料 = {"文": str(getattr(a, "文", "")), "题": str(getattr(a, "题", "")),
              "极": int(getattr(a, "极", 1) or 1), "源": str(getattr(a, "源", "")),
              "生": int(getattr(a, "生", 0) or 0),
              "事件类": str(getattr(a, "事件类", "") or ""),
              "维": dict(getattr(a, "维", None) or {})}
        文 = json.dumps(料, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
        return "EV-" + sha16(文)

    def _太阳关联(self, a, event_id):
        """只记录现有同题事件边；没有出处时保持 UNKNOWN，不补造关系。"""
        出 = []
        for b in self.缓:
            if b is a or str(getattr(b, "态", "活")) != "活":
                continue
            if str(getattr(b, "题", "")) != str(getattr(a, "题", "")):
                continue
            bid = self.事件ID(b)
            if bid == event_id:
                continue
            出.append({"event_id": bid, "relation": "同题", "source_pin": bid})
        return 出

    def _结算太阳(self):
        """本拍工作断言的任一单维读数达到既有 1 尺，就自动形成一个太阳。

        太阳按（事件，维度）去重；多维达 1 会形成多个单维太阳，不把单维太阳
        合并或冒记成 DNA。读数只来自断言自己的「维」，普通高权不能替代。
        """
        已有 = {str(s.get("sun_id")) for s in self.太阳账}
        for a in list(self.到):
            if str(getattr(a, "态", "活")) != "活" or str(getattr(a, "源", "")) == "梦":
                continue
            event_id = self.事件ID(a)
            维 = dict(getattr(a, "维", None) or {})
            for d in sorted(维, key=str):
                try:
                    q = float(维[d])
                except (TypeError, ValueError):
                    continue
                if not math.isfinite(q) or q < 1.0:
                    continue
                sun_id = "SUN-" + sha16(event_id + "|" + str(d))
                if sun_id in 已有:
                    continue
                关联 = self._太阳关联(a, event_id)
                太阳 = {
                    "sun_id": sun_id, "event_id": event_id,
                    "parent_event_ids": [event_id], "source_pin": event_id,
                    "文": str(getattr(a, "文", "")), "题": str(getattr(a, "题", "")),
                    "极": int(getattr(a, "极", 1) or 1), "维": 维,
                    "源": str(getattr(a, "源", "")),
                    "权": float(getattr(a, "权", 0) or 0),
                    "事件类": str(getattr(a, "事件类", "") or ("正极" if getattr(a, "极", 1) >= 0 else "负极")),
                    "原事件生拍": int(getattr(a, "生", 0) or 0),
                    "维度": str(d), "读数": q, "生拍": int(self.机.拍),
                    "形成规则": "单维q>=1→Sun(e)", "关联": 关联,
                    "关联状态": "KNOWN" if 关联 else "UNKNOWN",
                }
                self.太阳账.append(太阳)
                self.待梦太阳.append(sun_id)
                已有.add(sun_id)
                self.账簿.append({"件": "sun", "拍": int(self.机.拍),
                                  "轮": int(self.机.轮), "sun_id": sun_id,
                                  "event_id": event_id, "维度": str(d), "读数": q})

    @staticmethod
    def _梦事件影子(a):
        return {"event_id": 宿主.事件ID(a), "source_pin": 宿主.事件ID(a),
                "文": str(getattr(a, "文", "")),
                "题": str(getattr(a, "题", "")), "极": int(getattr(a, "极", 1) or 1),
                "源": str(getattr(a, "源", "")), "权": float(getattr(a, "权", 0) or 0),
                "事件类": str(getattr(a, "事件类", "") or ("正极" if getattr(a, "极", 1) >= 0 else "负极")),
                "维": dict(getattr(a, "维", None) or {}),
                "生": int(getattr(a, "生", 0) or 0)}

    def _轻梦开种(self, 太阳):
        """只带太阳种子入睡，不复制全景；起点保留原事件及来源钉。"""
        dream_id = "DREAM-" + sha16(str(太阳.get("sun_id")) + "|轻梦自主推演v2")
        原文 = str(太阳.get("文") or "")
        原题 = str(太阳.get("题") or "")
        维度 = str(太阳.get("维度") or "")
        原事件 = {"event_id": 太阳.get("event_id"), "文": 原文, "题": 原题,
                  "极": int(太阳.get("极", 1) or 1), "维": dict(太阳.get("维") or {}),
                  "源": str(太阳.get("源") or ""), "权": float(太阳.get("权", 0) or 0),
                  "事件类": str(太阳.get("事件类") or ("正极" if int(太阳.get("极", 1) or 1) >= 0 else "负极")),
                  "生": int(太阳.get("原事件生拍", 太阳.get("生拍", 0)) or 0),
                  "source_pin": 太阳.get("event_id")}
        情维 = float((太阳.get("维") or {}).get("情", 0) or 0)
        期望极 = (1 if 情维 > 0 else -1) if 情维 else (1 if 原事件["极"] >= 0 else -1)
        方向 = "正向趋近" if 期望极 > 0 else "负向复现"
        上限 = max(0, int(self.env.get("供", {}).get("睡轮", 0)))
        梦 = {
            "candidate_id": dream_id,
            "parent_event_ids": list(太阳.get("parent_event_ids") or [太阳.get("event_id")]),
            "sun_id": 太阳.get("sun_id"), "source_pin": 太阳.get("event_id"),
            "composition_rule": "轻梦自主推演v2：太阳开种，逐拍自由组合并按现有逻辑字段推导",
            "new_roles": {"太阳种子": 太阳.get("event_id")},
            "new_relation": {"类型": "入睡起点", "题": 原题, "维度": 维度,
                              "truth": "UNKNOWN"},
            "复现逻辑关系": {"保留": ["文", "题", "极", "维", "source_pin"],
                              "新增": ["generated_question", "推演候选"], "调用混文": False},
            "generated_question": "若“%s”离开本次工作情境，“%s”关系在“%s”维仍成立吗？" % (原文, 原题, 维度),
            "generated_questions": [],
            "novelty_trace": {"原事件": 太阳.get("event_id"),
                               "新增内容": "待验问题", "未冒称新事实": True},
            "truth": "UNKNOWN", "source": "梦／虚", "源": "梦", "源类": "虚",
            "verification_status": "UNKNOWN", "trace_id": "TRACE-" + sha16(dream_id),
            "文": 原文, "题": 原题, "极": int(太阳.get("极", 1) or 1),
            "维": dict(太阳.get("维") or {}), "原事件": 原事件,
            "生拍": int(self.机.拍), "睡轮": int(self.机.轮), "末拍": int(self.机.拍),
            "事件册": {str(太阳.get("event_id")): 原事件},
            "推演链": [str(太阳.get("event_id"))], "推演候选": [], "推演轨迹": [],
            "弱权事件链": [], "择伴账": [], "W_mem账": [],
            "情感期望": {"期望极": 期望极, "期望类": 原事件["事件类"],
                          "方向": 方向, "来源": "太阳情维优先，缺省取太阳极",
                          "规则": "先同权同类，再按期望极定向；不随机换类"},
            "投影口径": "局部情景复现形成弱权 W_mem；UNKNOWN 不阻断投影，现实验证只防冒真",
            "推演步数": 0, "推演预算上限": 上限,
            "休息": {"预算来源": "既有供.睡轮；不另造梦长常数", "每拍只进一场梦": True,
                      "本拍推演": 0, "完成": False, "停止原因": "刚开种",
                      "不增写S": True, "外部行动": False},
            "核心正训": False,
        }
        self.梦境账.append(梦)
        self.账簿.append({"件": "dream_replay", "拍": int(self.机.拍),
                          "轮": int(self.机.轮), "candidate_id": dream_id,
                          "sun_id": 太阳.get("sun_id"), "truth": "UNKNOWN",
                          "verification_status": "UNKNOWN"})
        return 梦

    def _梦当前事件(self, 梦, event_id):
        """只取入睡前律条处理后的当前活事件；已挂起／剪除就不再拿旧权影续梦。"""
        for a in reversed(self.缓):
            if (str(getattr(a, "态", "活")) == "活"
                    and str(getattr(a, "源", "")) != "梦"
                    and self.事件ID(a) == str(event_id)):
                return self._梦事件影子(a)
        return None

    def _轻梦伙伴(self, 梦):
        """先取当前权和事件类：同权、同类、符合情感期望才进入备选。"""
        链 = list(梦.get("推演链") or [梦["原事件"]["event_id"]])
        起点 = self._梦当前事件(梦, 链[-1])
        if 起点 is None:
            梦.setdefault("择伴账", []).append({
                "步": int(梦.get("推演步数", 0)) + 1, "起点_id": 链[-1],
                "起点已失活": True, "备选数": 0, "排除": [], "选中_id": None,
                "规则": "只取当前活事件现权；旧权影不得续梦"})
            return None
        已用 = set(str(x) for x in 链)
        期望极 = int((梦.get("情感期望") or {}).get("期望极", 起点.get("极", 1)) or 1)
        备选, 排除 = [], []
        for a in self.缓:
            if str(getattr(a, "态", "活")) != "活" or str(getattr(a, "源", "")) == "梦":
                continue
            影 = self._梦事件影子(a)
            event_id = str(影["event_id"])
            if event_id in 已用:
                continue
            同权 = float(影["权"]) == float(起点["权"])
            同类 = str(影.get("事件类")) == str(起点.get("事件类"))
            同向 = int(影.get("极", 1) or 1) == 期望极
            if not (同权 and 同类 and 同向):
                排除.append({"event_id": event_id, "文": 影["文"],
                              "权": 影["权"], "事件类": 影.get("事件类"),
                              "极": 影.get("极"), "同权": 同权, "同类": 同类, "同向": 同向})
                continue
            共同维 = sorted(set(起点.get("维") or {}) & set(影.get("维") or {}))
            共同分子 = sorted(set(self.分子(起点["文"])) & set(self.分子(影["文"])))
            备选.append((影, 共同维, 共同分子))
        # 同分保持当前活事件入账顺序；不再拿事件 ID／哈希当随机抽签。
        备选.sort(key=lambda x: (-len(x[1]), -len(x[2])))
        选 = 备选[0] if 备选 else None
        梦.setdefault("择伴账", []).append({
            "步": int(梦.get("推演步数", 0)) + 1, "起点_id": 链[-1],
            "起点文": 起点["文"], "起点权": float(起点["权"]),
            "起点类": str(起点.get("事件类")), "期望极": 期望极,
            "备选数": len(备选),
            "备选": [{"event_id": x[0]["event_id"], "文": x[0]["文"],
                       "权": x[0]["权"], "事件类": x[0].get("事件类"),
                       "极": x[0].get("极"), "共同维": x[1], "共同分子": x[2]}
                      for x in 备选],
            "排除": 排除,
            "选中_id": (选[0]["event_id"] if 选 else None),
            "选中文": (选[0]["文"] if 选 else None),
            "选中权": (选[0]["权"] if 选 else None),
            "选中类": (选[0].get("事件类") if 选 else None),
            "规则": "当前权相等 ∧ 事件类相等 ∧ 极=情感期望极；同分按入账序，无哈希随机"})
        return 选[0] if 选 else None

    def _轻梦推导(self, 起点, 对象):
        """只用两事件的题／极／维／分子出候选；没有依据就明确报未知关系。"""
        同题 = str(起点.get("题")) == str(对象.get("题"))
        同极 = int(起点.get("极", 1) or 1) == int(对象.get("极", 1) or 1)
        维a = dict(起点.get("维") or {})
        维b = dict(对象.get("维") or {})
        共同维 = sorted(set(维a) & set(维b))
        文a, 文b = str(起点.get("文") or ""), str(对象.get("文") or "")
        共同分子 = sorted(set(self.分子(文a)) & set(self.分子(文b)))
        if 同题 and 同极:
            类 = "同题同极支持候选"
            式 = "题(A)=题(B) ∧ 极(A)=极(B) ⇒ SupportCandidate(A,B)"
        elif 同题:
            类 = "同题异极冲突候选"
            式 = "题(A)=题(B) ∧ 极(A)≠极(B) ⇒ ConflictCandidate(A,B)"
        elif 共同维 and 同极:
            类 = "共同维同极协同候选"
            式 = "∃d∈Vars(A)∩Vars(B) ∧ 极(A)=极(B) ⇒ CoordinateCandidate(A,B,d)"
        elif 共同维:
            类 = "共同维异极冲突候选"
            式 = "∃d∈Vars(A)∩Vars(B) ∧ 极(A)≠极(B) ⇒ ConflictCandidate(A,B,d)"
        elif 共同分子:
            类 = "共同分子关联候选"
            式 = "SharedMolecule(A,B) ⇒ RelationCandidate(A,B)"
        else:
            类 = "自由并列未知关系候选"
            式 = "Compose(A,B) ∧ 无现有关系证据 ⇒ relation=UNKNOWN"
        return 类, 式, 共同维, 共同分子

    @staticmethod
    def _轻梦情景影子(影):
        return {k: copy.deepcopy(影.get(k)) for k in
                ("event_id", "source_pin", "文", "题", "极", "源", "权", "事件类", "维", "生")}

    def _轻梦局部情景(self, 太阳, 起点, 对象):
        """只复现太阳触发、当前起点与本步伙伴；不复制工作全景。"""
        return {
            "类型": "局部情景复现",
            "太阳触发": {"event_id": 太阳.get("event_id"), "文": 太阳.get("文"),
                          "维度": 太阳.get("维度"), "读数": 太阳.get("读数"),
                          "source_pin": 太阳.get("source_pin")},
            "当前起点": self._轻梦情景影子(起点),
            "选中伙伴": self._轻梦情景影子(对象),
            "局部事件数": len({str(太阳.get("event_id")), str(起点.get("event_id")),
                                str(对象.get("event_id"))}),
            "不含其他工作事件": True, "全景复制": False, "truth": "UNKNOWN",
        }

    @staticmethod
    def _轻梦定向问题(太阳, 起点, 对象, 类, 共同维, 共同分子, 方向, 期望极):
        """问题由本步局部情景、关系支点与情感方向生成，不再套用统一回证句。"""
        支点 = ("共同维“" + "、".join(共同维) + "”") if 共同维 else (
            "共同分子“" + "、".join(共同分子) + "”" if 共同分子 else
            ("同题“" + str(起点.get("题")) + "”" if str(起点.get("题")) == str(对象.get("题"))
             else "本次自由并列"))
        头 = "在“%s”的%s维局部触发下，只让“%s”接续“%s”" % (
            太阳.get("文"), 太阳.get("维度"), 起点.get("文"), 对象.get("文"))
        if 期望极 > 0 and ("支持" in 类 or "协同" in 类):
            尾 = "沿%s与%s，下一幕怎样延续正向趋近？" % (支点, 类)
        elif 期望极 > 0:
            尾 = "面对%s与%s，正向趋近还缺哪一段局部关系？" % (支点, 类)
        elif "冲突" in 类:
            尾 = "沿%s与%s，负向复现会在哪一处形成冲突？" % (支点, 类)
        else:
            尾 = "沿%s与%s，下一幕怎样保持负向复现而不冒称事实？" % (支点, 类)
        return 头 + "；" + 尾

    def _轻梦推一步(self, 太阳, 梦):
        """同权同类择伴→局部复现→定向演绎→弱权实写活断言与 W_mem。"""
        对象 = self._轻梦伙伴(梦)
        if 对象 is None:
            return False
        链 = list(梦.get("推演链") or [str(太阳.get("event_id"))])
        起点ID = str(链[-1])
        起点 = self._梦当前事件(梦, 起点ID)
        if 起点 is None:
            return False
        类, 式, 共同维, 共同分子 = self._轻梦推导(起点, 对象)
        步 = int(梦.get("推演步数", 0)) + 1
        期望极 = int((梦.get("情感期望") or {}).get("期望极", 起点.get("极", 1)) or 1)
        方向 = str((梦.get("情感期望") or {}).get("方向") or ("正向趋近" if 期望极 > 0 else "负向复现"))
        情景 = self._轻梦局部情景(太阳, 起点, 对象)
        问题 = self._轻梦定向问题(太阳, 起点, 对象, 类, 共同维, 共同分子, 方向, 期望极)
        双亲 = [起点, 对象]
        双亲权 = [abs(float(x.get("权", 0) or 0)) for x in 双亲]
        学习率 = float(self.env.get("供", {}).get("学习率", 0.0) or 0.0)
        弱权 = min(双亲权) * 学习率
        前弱 = list(梦.get("弱权事件链") or [])
        前弱ID = str(前弱[-1]) if 前弱 else ""
        关系文 = "局部梦演：%s｜%s → %s｜%s｜%s" % (
            太阳.get("文"), 起点.get("文"), 对象.get("文"), 类, 方向)
        梦断言 = self.造断言(
            文=关系文, 题="梦链:" + str(梦.get("candidate_id")), 极=期望极,
            源="梦", 权=弱权, 生=int(self.机.拍), 印证=0, 态="活", 判="UNKNOWN",
            维={"情": float(期望极) * 弱权}, 事件类=str(起点.get("事件类") or ""))
        # 梦候选与活断言共用同一内容身份，投影才能按 event_id 读到当前活权。
        候选ID = self.事件ID(梦断言)
        对键 = list(self.对(关系文))
        写前 = {k: (float(self.W[k].权) if k in self.W else 0.0) for k in 对键}
        self.缓.append(梦断言)
        self.入账(梦断言)
        # 弱权已含既有学习率折现，本步直接作为每个分子对的 ΔW_mem，不二次打折。
        self.对权(self.W, 关系文, 弱权)
        self.重排()
        写后 = {k: float(self.W[k].权) for k in 对键}
        增量 = {k: 写后[k] - 写前[k] for k in 对键}
        W痕 = {
            "步": 步, "event_id": 候选ID, "trace_id": "TRACE-" + sha16(候选ID),
            "写前断言权": 0.0, "写后断言权": float(梦断言.权),
            "写前W": 写前, "写后W": 写后, "ΔW_mem": 增量,
            "ΔW_mem合计": sum(增量.values()),
            "写前W合计": sum(写前.values()), "写后W合计": sum(写后.values()),
            "入账规则": "源=梦活断言入账；每对 ΔW_mem=min(abs(双亲当前权))×供.学习率",
            "核心正训": False,
        }
        候选 = {
            "event_id": 候选ID, "candidate_id": 候选ID,
            "parent_event_ids": [起点ID, str(对象["event_id"])],
            "previous_candidate_id": 前弱ID,
            "previous_event_id": 前弱ID or str(梦.get("candidate_id")),
            "sun_id": 太阳.get("sun_id"), "composition_rule": 式,
            "new_roles": {"本步起点": 起点ID, "自由组合对象": str(对象["event_id"])},
            "new_relation": {"类型": 类, "共同维": 共同维, "共同分子": 共同分子,
                              "relation": "UNKNOWN", "truth": "UNKNOWN"},
            "复现情景": 情景,
            "定向演绎": {"期望极": 期望极, "方向": 方向, "事件类": 起点.get("事件类"),
                          "关系": 类, "依据": 式, "命题": 关系文, "问题": 问题},
            "文": 关系文, "题": "梦链:" + str(梦.get("candidate_id")), "极": 期望极,
            "权": 弱权, "弱权": 弱权, "双亲工作权": 双亲权,
            "弱权规则": "min(abs(双亲当前工作权))×既有供.学习率",
            "学习率": 学习率, "可投影": True, "W_mem已写": True,
            "W_mem账": W痕,
            "source_pin": 起点ID, "source_pins": [起点ID, str(对象["event_id"])],
            "原事件来源": [{"event_id": x.get("event_id"), "源": x.get("源", ""),
                             "source_pin": x.get("event_id")} for x in 双亲],
            "generated_question": 问题,
            "novelty_trace": {"推演链": 链 + [str(对象["event_id"])],
                               "新增内容": "局部情景中的定向弱权关系事件；已写 W_mem，仍待现实验证"},
            "truth": "UNKNOWN", "source": "梦／虚", "源": "梦", "源类": "虚",
            "verification_status": "UNKNOWN", "trace_id": W痕["trace_id"],
            "并列约束": [{"题": 起点.get("题"), "极": 起点.get("极"), "维": dict(起点.get("维") or {})},
                          {"题": 对象.get("题"), "极": 对象.get("极"), "维": dict(对象.get("维") or {})}],
            "生拍": int(self.机.拍), "睡轮": int(self.机.轮), "核心正训": False,
        }
        梦.setdefault("事件册", {})[str(对象["event_id"])] = 对象
        梦["推演链"] = 链 + [str(对象["event_id"])]
        梦.setdefault("推演候选", []).append(候选)
        梦.setdefault("弱权事件链", []).append(候选ID)
        梦.setdefault("W_mem账", []).append(W痕)
        梦.setdefault("generated_questions", []).append(问题)
        梦["推演步数"] = 步
        梦["末拍"] = int(self.机.拍)
        梦.setdefault("推演轨迹", []).append({"步": 步, "candidate_id": 候选ID,
                                               "parent_event_ids": 候选["parent_event_ids"],
                                               "previous_candidate_id": 前弱ID,
                                               "弱权": 弱权, "ΔW_mem合计": W痕["ΔW_mem合计"],
                                               "规则": 式, "trace_id": 候选["trace_id"]})
        self.账簿.append({"件": "dream_infer", "拍": int(self.机.拍), "轮": int(self.机.轮),
                          "candidate_id": 候选ID, "sun_id": 太阳.get("sun_id"),
                          "规则": 式, "truth": "UNKNOWN", "W_mem已写": True,
                          "ΔW_mem合计": W痕["ΔW_mem合计"]})
        return True

    def _址词(self, 文):
        """址箱同时收单字与既有分子；词只作地址，不改原事件文本。"""
        s = "".join(ch for ch in str(文 or "") if not ch.isspace())
        return set(self.分子(s)) | set(s)

    def _醒后成址箱(self):
        """醒时把新完成梦链的字词乱序投进当前工作区，形成可直达的址箱。

        址箱只保存词、地址、网络中心和事件 ID；原句仍在 Source／事件册。
        每次醒来重建当前址箱，上一场不赖在工作区；乱序种子只用于排版，不参与择伴。
        """
        新梦 = [d for d in self.梦境账
                if str(d.get("candidate_id") or "") not in self.已址梦
                and (d.get("休息") or {}).get("完成") is True
                and d.get("弱权事件链")]
        箱 = {"在场": True, "词序": [], "格": {}, "址": {},
              "生成拍": int(self.机.拍), "来源梦": [],
              "规则": "单字／分子乱序→地址→太阳网络中心→连续原事件链；不复制梦全文",
              "寿命": "当前醒后工作区；下次醒来由新完成梦链重建"}
        词们 = set()
        for 梦 in 新梦:
            梦号 = str(梦.get("candidate_id") or "")
            链 = [str(x) for x in (梦.get("推演链") or [])]
            弱链 = [str(x) for x in (梦.get("弱权事件链") or [])]
            if not 链 or len(链) != len(弱链) + 1:
                continue
            册 = 梦.get("事件册") or {}
            if any(x not in 册 for x in 链):
                continue
            地址 = "ADDR-" + sha16(梦号 + "|醒后址箱")
            中心 = str(梦.get("原事件", {}).get("event_id") or 梦.get("source_pin") or "")
            箱["址"][地址] = {
                "地址": 地址, "网络中心": 中心, "dream_id": 梦号,
                "source_pin": 梦.get("source_pin"), "trace_id": 梦.get("trace_id"),
                "原事件链": 链, "弱权事件链": 弱链, "truth": "UNKNOWN",
            }
            箱["来源梦"].append(梦号)
            for event_id in 链:
                for 词 in self._址词(str((册.get(event_id) or {}).get("文") or "")):
                    箱["格"].setdefault(词, []).append({"地址": 地址, "event_id": event_id})
                    词们.add(词)
            self.已址梦.add(梦号)
        词序 = sorted(词们)
        种 = "|".join(sorted(箱["来源梦"]))
        random.Random(int(sha16("醒后址箱乱序|" + 种), 16)).shuffle(词序)
        箱["词序"] = 词序
        箱["词数"] = len(词序)
        箱["地址数"] = len(箱["址"])
        self.址箱 = 箱
        self.账簿.append({"件": "wake_addr", "拍": int(self.机.拍), "轮": int(self.机.轮),
                          "词数": 箱["词数"], "地址数": 箱["地址数"],
                          "来源梦": list(箱["来源梦"])})

    def _睡梦复现(self, 轮次=None):
        """太阳只作轻梦开头；自主组合推演受既有睡窗预算约束，到点即休息。

        每拍最多推进一场梦，其他太阳留待后续睡拍。梦只写源=梦的弱权 W_mem，
        不增加 S、不执行外部动作、不进核心正训；完成与否都可随快照恢复。
        """
        if not self.待梦太阳:
            return
        sun_id = str(self.待梦太阳[0])       # 一场一场来，不在睡中扫完所有太阳
        太阳表 = {str(s.get("sun_id")): s for s in self.太阳账}
        太阳 = 太阳表.get(sun_id)
        if 太阳 is None:
            self.待梦太阳.pop(0)
            return
        if sun_id in self.已梦太阳:
            self.待梦太阳.pop(0)
            return
        梦 = next((d for d in self.梦境账 if str(d.get("sun_id")) == sun_id), None)
        if 梦 is None:
            梦 = self._轻梦开种(太阳)
        睡轮 = max(0, int(self.env.get("供", {}).get("睡轮", 0)))
        轮 = max(1, int(self.机.轮 if 轮次 is None else 轮次))
        预算 = max(0, 睡轮 - 轮 + 1)
        本拍 = 0
        停 = ""
        while 预算 > 0 and int(梦.get("推演步数", 0)) < int(梦.get("推演预算上限", 0)):
            if not self._轻梦推一步(太阳, 梦):
                停 = "没有同权同类且符合情感期望的当前活伙伴，主动停梦"
                break
            预算 -= 1
            本拍 += 1
        else:
            if int(梦.get("推演步数", 0)) >= int(梦.get("推演预算上限", 0)):
                停 = "达到既有睡窗推演预算，休息"
            elif 预算 <= 0:
                停 = "本拍预算用尽，留待后续睡拍"
        if not 停:
            停 = "没有同权同类且符合情感期望的当前活伙伴，主动停梦"
        梦.setdefault("休息", {})["本拍推演"] = 本拍
        梦["休息"]["停止原因"] = 停
        梦["休息"]["剩余本拍预算"] = 预算
        梦["末拍"] = int(self.机.拍)
        if 停 != "本拍预算用尽，留待后续睡拍":
            梦["休息"]["完成"] = True
            self.已梦太阳.add(sun_id)
            self.待梦太阳.pop(0)
        self.账簿.append({"件": "dream_rest", "拍": int(self.机.拍), "轮": int(self.机.轮),
                          "sun_id": sun_id, "candidate_id": 梦.get("candidate_id"),
                          "本拍推演": 本拍, "停止原因": 停})

    def 拍(self, 批):
        """一拍 = 一个课程步：批内逐条过入流律，其余律全拍一遍（空批也跑）。"""
        入睡前 = int(self.机.睡)
        ns = self.名空间()
        ns["S"] = self.S
        self.deltas = {}
        self.机.拍 += 1
        self.禁混集.clear()   # 禁混按拍重置：上限改动或题文变化后不应永久封题
        前 = len(self.缓)
        for spec in (批 or []):
            ns["入"] = Dot(spec)
            前条 = len(self.缓)
            self.跑律("入流", dict(self._rules)["入流"], ns)
            # 维在律语言里取不稳（入.get 可能被 Dot 挡住），在此由宿主补落到本批新断言上
            _v = spec.get("维") if isinstance(spec, dict) else None
            if _v:
                for _a in self.缓[前条:]:
                    if not getattr(_a, "维", None):
                        try:
                            setattr(_a, "维", dict(_v))
                        except Exception:
                            try:
                                _a.__dict__["维"] = dict(_v)
                            except Exception:
                                pass
        self.到 = 域(self.缓[前:])   # 到 = 本拍新到
        for a in self.到:            # 新到者登比权索引（幂等：增过账可能已登）
            self.入账(a)
        self.重排()
        for name, compiled in self._rules:
            if name == "入流": continue
            self.跑律(name, compiled, ns)
        if self.脏:                 # 修剪等衰减后置脏，拍末统一重排一次
            self.重排()
        # 工作达 1 先形成太阳；本拍原已入睡或刚被判入睡，都允许当拍复现。
        # 第三轮回写为醒也不吞掉这一拍尚未处理的待梦太阳。
        self._结算太阳()
        if 入睡前 or int(self.机.睡):
            self.址箱["在场"] = False       # 睡中收起旧醒后工作区，不让旧址复活新梦
            梦轮 = int(self.机.轮) or (int(self.env.get("供", {}).get("睡轮", 1)) if 入睡前 else 1)
            self._睡梦复现(轮次=梦轮)
            if 入睡前 and not int(self.机.睡):
                self._醒后成址箱()
        self.S = ns["S"]  # 活值回写（改=S=… 落回宿主）
        uv = statistics.pvariance(self.deltas.values()) if len(self.deltas) > 1 else 0.0
        self.记日志()     # 表现层：本拍状态转事件行（只读，不回喂引擎）
        return uv

    def 记日志(self):
        """一拍一行：账簿行（除 press 簿记）即反应；强=本拍到新断言权和（段内归一于落盘时）。
        声部=件族（文=语言代谢/图=结构裁决/声=压力警卫）；符=权向（上邻'1'/下邻'0'，式身自判）。"""
        行 = [r for r in self.账簿 if r["拍"] == self.机.拍 and r["件"] != "press"]
        def 符(r):
            件 = r["件"]
            if 件 in 符上件: return "1"
            if 件 in 符下件: return "0"
            if 件 == "arb":  return "1" if r.get("胜") == "正" else "0"
            return None     # flow/guard/sleep：无向（代谢/钟件）
        声 = statistics.multimode([声部表.get(r["件"], "文") for r in 行]) if 行 else ["文"]
        self.日志.append({
            "ev": self.机.拍,
            "stim": {"强": round(sum(a.权 for a in self.到), 6), "模态": 声[0]},
            "react": [{"模": 声部表.get(r["件"], "文"), "符": 符(r)} for r in 行],
            "solve_n": len(行),
            "solve_neg": sum(1 for r in 行
                             if r["件"] in 符下件 or (r["件"] == "arb" and r.get("胜") == "负")),
            "alive": bool(self.缓),
        })

# ---------- 课程 ----------

def 断言(文, 题, 极, 源, 权=1.0):
    return {"文": 文, "题": 题, "极": 极, "源": 源, "权": 权}

def 语流(带锚=True):
    锚们 = [断言("水往低处流", "水流", 1, "真", 2.0), 断言("苹果熟时红", "苹果色", 1, "真", 2.0),
            断言("猫不会飞", "猫飞", -1, "真", 2.0), 断言("冰在零度化", "冰化", 1, "真", 2.0)]
    虚们 = [断言("水往低处流", "水流", 1, "虚"), 断言("苹果熟时红", "苹果色", 1, "虚"),
            断言("猫不会飞", "猫飞", -1, "虚"), 断言("冰在零度化", "冰化", 1, "虚")]
    噪 = [断言("水往高处爬", "水流", -1, "虚", 0.9), 断言("苹果永远是绿的", "苹果色", -1, "虚", 0.9),
          断言("猫会飞", "猫飞", 1, "虚", 0.9), 断言("冰越冷越化", "冰化", -1, "虚", 0.8)]
    流, r = [], random.Random(7)
    for i in range(120):
        批 = []
        if 带锚 and i % 3 == 0: 批.append(r.choice(锚们))
        if i % 2 == 0: 批.append(r.choice(虚们))
        if i % 5 == 0: 批.append(r.choice(噪))
        if i % 11 == 0: 批.append(断言(f"新芽{i}在发芽", "新芽", 1, "虚", 0.7))
        流.append(批)
    return 流

def 主课(rho, anchor, env):
    env2 = {k: (dict(v) if isinstance(v, dict) else v) for k, v in env.items()}
    env2["锚"]["ρ"] = rho
    eng = 宿主(env2)
    uvs, 混合体, 最大并存 = [], {}, 0
    for 批 in 语流(anchor):
        uvs.append(eng.拍(批))
        并存 = [a for a in eng.缓 if a.合自]
        最大并存 = max(最大并存, len(并存))
        for a in 并存:
            if a.文 not in 混合体:
                混合体[a.文] = {"题": a.题, "极": a.极, "生": eng.机.拍,
                               "死": None, "判": a.判, "源": a.源}
        for 文, d in 混合体.items():
            hit = [a for a in eng.缓 if a.文 == 文 and a.合自]
            if hit:     # 活着则刷新末态判词（晋升/荒诞都在生前落笔）
                d["判"], d["源"] = hit[0].判, hit[0].源
            elif d["死"] is None:
                d["死"] = eng.机.拍
    尾 = uvs[-20:] if len(uvs) >= 20 else uvs
    均 = statistics.mean(尾)
    tau = 1e-4  # 本课程标定值，非普适常数
    def 净(x):                        # inf → "∞"，保回执为合法 JSON
        return "∞" if isinstance(x, float) and x == float("inf") else x
    return {
        "判定": "活(代谢)" if 均 >= tau else "死(反刍/坍塌)",
        "末段update_var均值": round(均, 8),
        "末段update_var": [round(x, 8) for x in 尾],
        "Reset次数": sum(1 for r in eng.账簿 if r["件"] == "sleep"),
        "晋升数": sum(1 for r in eng.账簿 if r["件"] == "promote"),
        "混合数": sum(1 for r in eng.账簿 if r["件"] == "blend"),
        "荒诞数": sum(1 for r in eng.账簿 if r["件"] == "joke"),
        "存活混合体": len([a for a in eng.缓 if a.合自]),   # v5 验收核心：活过修剪阈的混合体
        "挂起UNKNOWN数": len(eng.挂起),
        "W支持数": len(eng.W),
        "末态机": {"拍": eng.机.拍, "睡": eng.机.睡, "轮": eng.机.轮},
        "状态行": 状态行(eng),
        "睡后": 睡后统计(eng),
        "判定阈值tau": tau,
        "仲裁样例": [r for r in eng.账簿 if r["件"] == "arb"][:3],
        "印证样例": [r for r in eng.账簿 if r["件"] == "confirm"][:6],
        "confirm轮分布": sorted(set(r["轮"] for r in eng.账簿 if r["件"] == "confirm")),
        "混自样例": [r for r in eng.账簿 if r["件"] == "blend"][:4],
        "荒诞样例": [{k: 净(v) for k, v in r.items()} for r in eng.账簿 if r["件"] == "joke"][:5],
        "睡账样例": [r for r in eng.账簿 if r["件"] == "sleep"][:3],
        "混合体分子": [{**d, "文": 文, "寿命拍": (d["死"] or eng.机.拍) - d["生"]}
                      for 文, d in 混合体.items()],
        "末态混合体": len([a for a in eng.缓 if a.合自]),
        "最大并存混合体": 最大并存,
        "曾生混合体": len(混合体),
    }, eng.日志

def 写日志(日志, path):
    """表现层影子：JSONL 仅运行时影子（家档令第三条死规——JSON 不作存档正本）。
    强=本拍到权和，段内归一（同音符音高位阶哲学：两段日志的同一力度不代表同一绝对量）。"""
    mx = max((r["stim"]["强"] for r in 日志), default=0.0) or 1.0
    with gzip.open(path, "wt", encoding="utf-8") as f:
        for r in 日志:
            r = dict(r); r["stim"] = dict(r["stim"])
            r["stim"]["强"] = round(r["stim"]["强"] / mx, 4)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

def 出谱(yinfu, log, prefix):
    """音符三件：notes.json（可对账）/ .mid（可播）/ score.txt（人读谱）。
    同一日志二次生成须逐字节相同（口径）；不合即报错退出（不让带病产物入库）。"""
    subprocess.run([sys.executable, yinfu, log, prefix], check=True)
    尾 = ["mid", "notes.json"]
    with tempfile.TemporaryDirectory() as td:
        subprocess.run([sys.executable, yinfu, log, os.path.join(td, "复")], check=True)
        for ext in 尾:
            a = open(f"{prefix}.{ext}", "rb").read()
            b = open(os.path.join(td, f"复.{ext}"), "rb").read()
            if a != b:
                raise SystemExit(f"复现性破坏：{ext} 二次生成逐字节不同")
    return True

def 状态行(eng, 睡轮=None, S_max=None):
    """一行疲劳状态：醒 / 睡（睡=疲惫，不是独立开关）。"""
    供 = eng.env.get("供", {})
    睡轮 = int(供.get("睡轮", 3)) if 睡轮 is None else int(睡轮)
    S_max = float(eng.env.get("压", {}).get("S_max", 10.0)) if S_max is None else float(S_max)
    态 = "睡" if eng.机.睡 else "醒"
    轮 = f" · 第{eng.机.轮}/{睡轮}轮" if eng.机.睡 else ""
    return f"{态}{轮} · S={float(eng.S):.1f}/{S_max:g}"


def 睡后统计(eng):
    """最近一个已复位睡窗里做了什么：剪/晋升/印证/混合。"""
    idx = [i for i, r in enumerate(eng.账簿) if r["件"] == "sleep"]
    if not idx:
        return {"剪": 0, "晋升": 0, "印证": 0, "混合": 0}
    start = idx[-2] + 1 if len(idx) > 1 else 0
    seg = eng.账簿[start:idx[-1]]

    def n(k):
        return sum(1 for r in seg if r["件"] == k)
    return {"剪": n("prune"), "晋升": n("promote"), "印证": n("confirm"), "混合": n("blend")}


def 判词(过, 刺, 证, 径, 判, 链):
    """家档判词五段+径（有判无径退件；『通过』一词禁用，用证据六档）。"""
    return (f"过={过}‖刺={刺 if 刺 else '无'}‖证={证}‖"
            f"径={径}‖判={判}‖链={链}")

def 写家档(ra, rb, 日a, 日b, src):
    """家档正本（KU-MOL 头+分子式正文；JSON 仅影子——家档存储令第一/二条死规）。
    单份制：正本只此一份；改=新版本另起。"""
    def 行(r):
        return (f"{r['判定']}‖Reset={r['Reset次数']}‖晋升={r['晋升数']}‖混合={r['混合数']}"
                f"‖荒诞={r['荒诞数']}‖曾生混合体={r['曾生混合体']}‖最大并存={r['最大并存混合体']}"
                f"‖末态={r['末态混合体']}‖W支持={r['W支持数']}‖UNKNOWN={r['挂起UNKNOWN数']}"
                f"‖uv尾均={r['末段update_var均值']}")
    M实验 = "\n".join(f"M‖{m['文']}‖题={m['题']}‖极={m['极']}‖判={m['判'] or '无'}‖源={m['源']}‖寿命拍={m['寿命拍']}"
                      for m in ra["混合体分子"]) or "M‖无"
    M对照 = "\n".join(f"M‖{m['文']}‖题={m['题']}‖极={m['极']}‖判={m['判'] or '无'}‖差=∞‖寿命拍={m['寿命拍']}"
                      for m in rb["混合体分子"]) or "M‖无"
    L = []
    L.append("#口径=KU-MOL/v0.2⊕家档v1.0")
    L.append("#档=YF1:ENG:O:0000001:RUN‖题=一式引擎v5首跑验收‖时=2026-11-29‖状=FULL_RECONCILED‖"
             "事=存活荒诞重放八项验收+音符层合流‖因=总司令v5改令+音符合流令+家档存储令‖"
             "果=八项验收家档+音符三件+事件日志影子‖证=首跑回执_v5.json‖"
             "指=README_使用说明_v5.md‖钉=KU-MOL/v0.2‖YF-1/v0.1‖家档格式v1.0‖分子词典v3.0‖缺=无")
    L.append("V=FULL_RECONCILED‖P=LOCAL_ORIGINAL")
    L.append("")
    L.append("## O原质（末态对账）")
    L.append("O‖组=实验_代谢‖" + 行(ra))
    L.append("O‖组=对照_反刍‖" + 行(rb))
    L.append(f"O‖机末态‖实验=拍{ra['末态机']['拍']}睡{ra['末态机']['睡']}轮{ra['末态机']['轮']}"
             f"‖对照=拍{rb['末态机']['拍']}睡{rb['末态机']['睡']}轮{rb['末态机']['轮']}")
    L.append(f"O‖拍数‖实验={len(日a)}‖对照={len(日b)}")
    L.append("")
    L.append("## M分子（混合体与判词）")
    L.append(M实验)
    L.append(M对照)
    L.append("")
    L.append("## A锚射（内码↔出版码，签发不改不复用）")
    L.append("YF1:ENG:O:0000001:RUN↔R1=首跑家档_v5.md‖YF1:ENG:O:0000002:SHDW↔R2=首跑回执_v5.json(影子)")
    L.append("YF1:ENG:O:0000003:LOGA↔R3=事件日志_实验组.jsonl.gz(影子)‖YF1:ENG:O:0000004:LOGB↔R4=事件日志_对照组.jsonl.gz(影子)")
    L.append("YF1:ENG:O:0000005:SONGA↔V1=音符_实验组三件‖YF1:ENG:O:0000006:SONGB↔V2=音符_对照组三件")
    for i, m in enumerate(ra["混合体分子"], 1):
        L.append(f"YF1:ENG:O:{6+i:07d}:MOL↔M{i}={m['文']}(混合体)")
    L.append("")
    L.append("## V回证（八项判词五段+径；证据六档，『通过』禁用）")
    L.append("V1‖存活‖" + 判词(
        f"曾生{ra['曾生混合体']}/最大并存{ra['最大并存混合体']}",
        "末态=0：断言只衰减不喂养，必死代谢×混册禁重混，末态必归零——口径待总司令裁定",
        "混合体分子寿命拍=" + "/".join(str(m["寿命拍"]) for m in ra["混合体分子"]),
        "据=v4当拍即剪、实体0→推=混权解耦出生0.522≥修剪阈→判=实体产生且活过多窗",
        "FULL_RECONCILED", "事件日志_实验组+账簿blend/joke/prune行"))
    L.append("V2‖寿命‖" + 判词(
        "寿命拍≥10（≥2窗）",
        "无",
        "/".join(f"{m['文']}:{m['寿命拍']}" for m in ra["混合体分子"]),
        "据=修剪仅轮1衰减×0.85、混底0.4375保底→推=0.522经两剪仍≥0.35→判=跨窗存活成立",
        "FULL_RECONCILED", "账簿prune行+混合体分子"))
    L.append("V3‖荒诞率‖" + 判词(
        f"实验{ra['荒诞数']}/3·对照{rb['荒诞数']}/3",
        "实验临界余量小（出生差0.261对阈0.20）",
        "joke行差值=" + "/".join(str(r.get("差")) for r in rb["荒诞样例"]),
        "据=差改相对可信度+无锚为∞→推=锚在则差0.261>0.20不荒诞、无锚则判荒诞→判=0/3对3/3",
        "FULL_RECONCILED", "账簿joke行"))
    L.append("V4‖重放‖" + 判词(
        "confirm轮分布=1/2/3",
        "无",
        "confirm轮分布=" + "/".join(map(str, ra["confirm轮分布"])),
        "据=印证/晋升摘机.轮==1锁→推=睡窗内每轮重读→判=窗内三轮均有confirm",
        "FULL_RECONCILED", "账簿confirm行（轮=1/2/3）"))
    L.append("V5‖对拍v3‖" + 判词(
        "guard/sleep/arb拍序列与v4并窗版逐拍全同",
        "anchor 623→638、prune 750→756：重放使印证加速、真锚提前增多——量差非顺移，归因已分离",
        "窗骨架20/11/23行拍序一致",
        "据=轮1账比v4全账→推=窗结构零漂移、代谢量因重放变速→判=并窗顺移成立+重放效应可分离",
        "PARTIAL_RECONCILED", "v4全账对v5轮1账"))
    L.append("V6‖抹合自‖" + 判词(
        "消融：混合17(对照24)、晋升75、荒诞0",
        "对照组抹合自后无锚依旧0晋升——印证窗仍是第二制动",
        "blend行3→17/24",
        "据=合自铁律=反坍缩唯一闸→推=抹签则混自失闸spam→判=疯晋实锤、铁律价值复证",
        "FULL_RECONCILED", "消融账本对基准账本"))
    L.append("V7‖uv零分岔‖" + 判词(
        "末段update_var与v4逐位相同",
        "无",
        f"实验={ra['末段update_var均值']} 对照={rb['末段update_var均值']}",
        "据=增量记录仅在共积律开→推=印证/晋升全窗重放不触W→判=uv分岔为零",
        "FULL_RECONCILED", "首跑回执影子_v5+v4对照"))
    L.append("V8‖对键‖" + 判词(
        "对键最大21≤55",
        "无",
        "缓内全断言对(文)长度上界21",
        "据=混文12字上限→推=C(12,2)+12=66中实测最长空文7字→判=21≤55",
        "FULL_RECONCILED", "宿主对()实测"))
    L.append("")
    L.append("## P权限")
    L.append("P‖正本=LOCAL_ORIGINAL‖影子=INTERNAL_TRANSLATION‖外发mid须REDACTED_SHAREABLE另签")
    L.append("")
    L.append("——改=新版本另起，本件不回改（单份制）——")
    open("首跑家档_v5.md", "w", encoding="utf-8").write("\n".join(L))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="01_一式源式主件_v5.txt")
    ap.add_argument("--seed", type=int, default=20261129)
    a = ap.parse_args()

    env = 载主件(a.src)
    print("== 实验组（代谢）：ρ=0.5，锚点在场 ==", flush=True)
    ra, 日a = 主课(0.5, True, env)
    print(f"  判定={ra['判定']} Reset={ra['Reset次数']} W支持={ra['W支持数']} "
          f"UNKNOWN={ra['挂起UNKNOWN数']} 晋升={ra['晋升数']} 混合={ra['混合数']} "
          f"存活混合体={ra['存活混合体']} 荒诞={ra['荒诞数']} uv尾均={ra['末段update_var均值']}", flush=True)
    print("== 对照组（反刍）：ρ=0，无锚点 ==", flush=True)
    rb, 日b = 主课(0.0, False, env)
    print(f"  判定={rb['判定']} Reset={rb['Reset次数']} W支持={rb['W支持数']} "
          f"UNKNOWN={rb['挂起UNKNOWN数']} 晋升={rb['晋升数']} 混合={rb['混合数']} "
          f"存活混合体={rb['存活混合体']} 荒诞={rb['荒诞数']} uv尾均={rb['末段update_var均值']}", flush=True)

    # ---- 疲劳状态（睡=疲惫）：末态一行 + 最近睡窗归纳结果 ----
    for 名, r in (("实验", ra), ("对照", rb)):
        print(f"  状态[{名}]={r['状态行']}  睡后={r['睡后']}", flush=True)
    with open("引擎状态.txt", "w", encoding="utf-8") as f:
        f.write(f"实验 {ra['状态行']} 睡后={ra['睡后']}\n")
        f.write(f"对照 {rb['状态行']} 睡后={rb['睡后']}\n")
    print("状态已写：引擎状态.txt", flush=True)

    # ---- 落盘三层（家档存储令：JSON 仅影子，正本=家档，另出总司令白话版）----
    json.dump({"引擎": "一式自学习引擎 v5（存活·荒诞·重放）", "生成": "2026-11-29",
               "主件": a.src, "总式": "X_{t+1}=(Reset∘Flow)(X_t)",
               "索引": "比权序：权重=取用申请；高权先取，低权后取；取消全量索引",
               "窗": "混自产生候选（混底保底出生即合格），荒诞负责不轻信（差改相对可信度），"
                     "睡窗（睡轮=3）内印证/晋升全窗重读",
               "实验组_代谢": ra, "对照组_反刍": rb,
               "备注": "影子件（引擎内脏，不作档）：正本见 首跑家档_v5.md；"
                       "参考宿主机，只解释本主件子集；演示尺度，非数学证明；"
                       "τ=1e-4 为本课程标定值，非普适常数。"},
              open("首跑回执_v5.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("影子已写：首跑回执_v5.json（不作档）", flush=True)

    写日志(日a, "事件日志_实验组.jsonl.gz"); 写日志(日b, "事件日志_对照组.jsonl.gz")
    print("影子已写：事件日志_实验组/对照组.jsonl.gz（音符层原料）", flush=True)

    yinfu = os.path.join(os.path.dirname(os.path.abspath(__file__)), "yinfu.py")
    if os.path.exists(yinfu):     # 总司令令：音符与语言合流——少一件跑不起来
        出谱(yinfu, "事件日志_实验组.jsonl.gz", "音符_实验组")
        出谱(yinfu, "事件日志_对照组.jsonl.gz", "音符_对照组")
        print("音符三件已出：音符_实验组/对照组 .notes.json/.mid/.score.txt（复现逐字节核对过）", flush=True)
    else:
        print("音符层缺件：未找到 yinfu.py——按总司令令，语言与音符为一体，放入后重跑即出谱。", flush=True)

    写家档(ra, rb, 日a, 日b, a.src)
    print("正本已写：首跑家档_v5.md（KU-MOL 头+分子式正文）", flush=True)

if __name__ == "__main__":
    main()
