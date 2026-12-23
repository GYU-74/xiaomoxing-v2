# -*- coding: utf-8 -*-
"""
宿主解释器 · 一式自学习引擎 v4（混自·荒诞·睡窗版）
=====================================================
行为本体 = 01_一式源式主件_v4.txt 之律条；本件只提供通用机：
遍/筛/定/改/增/生/账/清 + 表达式求值 + 痕 + 比权索引 + 增过账 + 混簿。
本件无实验数字、无断言语义——语义全在主件律条里。

v4 新增（通用机层，非行为层）：
  增过账   增= 子句入缓的新断言同步入账（簿记完整性；入账幂等，不重复登）
  混册     合自签名总账——同一合自只混一次（反坍缩；退账不抹签）
  共节/混文/混权/混签/无同签/差   混自·荒诞六内建（代表取件=组内权最高者）

顺手修伤（提案第六节，v3 遗留）：
  题分只读——k 不在 W 即跳过，不再触发 __missing__ 造虚键污染 W
  衰减不重排——脏标记，拍末统一一次（v3 实测 865 次全表排序）
  分子("") 返回 []——空文由主件入流律筛拒，不入流
  回执暴露 机.睡/机.轮——睡窗状态可见（提案边缘建议）

参考实现，只解释本主件用到的子集（汉字对照见 README）。
若将来底座通用机扩域，本主件应交底座机跑，本件退役。

用法：python3 05_宿主解释器_v4.py
"""
import argparse, hashlib, json, random, statistics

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
        self.脏 = False       # 序位脏标记：衰减后置位，拍末统一重排一次
        self.W = W表(self)
        self.S = 0.0
        self.机 = Dot({"拍": 0, "睡": 0, "轮": 0})
        self.账簿 = []
        self.recording = False
        self.deltas = {}
        self.rng = random.Random(seed)
        self._rules = [(n, self.编译(c)) for n, c in env["律"].items()]

    # ---- 内建函数（通用机部分；语义件在主件） ----
    def 造断言(self, 文="", 题="", 极=1, 源="虚", 权=1.0, 生=0, 印证=0, 态="活", 合自="", 判=""):
        return Dot({"文": 文, "题": 题, "极": 1 if 极 >= 0 else -1, "源": 源,
                    "权": float(权), "生": 生, "印证": 印证, "态": 态,
                    "合自": 合自, "判": 判})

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
        """挂起/剪除时退件；幂等（已退者无操作）。项从序/题侧除名，三本账回滚。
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

    # ---- v4 混自·荒诞六内建（代表取件=组内权最高者：高权先说话） ----
    @staticmethod
    def 代表(组):
        return max(组, key=lambda a: a.权)

    def 共节(self, a, b):
        """两条断言（或其组）共享的分子节点集合；空则不可混。"""
        A = self.代表(a) if isinstance(a, list) else a
        B = self.代表(b) if isinstance(b, list) else b
        return sorted(set(self.分子(A.文)) & set(self.分子(B.文)))

    def 混文(self, a, b):
        """按共享节点做字面拼接：两代表之文直接相接（提案默认口径）。"""
        A = self.代表(a) if isinstance(a, list) else a
        B = self.代表(b) if isinstance(b, list) else b
        return A.文 + B.文

    def 混权(self, a, b):
        """混阈 × min(两权)——恒低于任一源。"""
        A = self.代表(a) if isinstance(a, list) else a
        B = self.代表(b) if isinstance(b, list) else b
        return float(self.env.get("供", {}).get("混阈", 0.15)) * min(A.权, B.权)

    def 混签(self, 题):
        """合自签名：两代表 sha16 排序拼接（混册去重键）。"""
        return "|".join(sorted([sha16(self.代表(题.正).文), sha16(self.代表(题.负).文)]))

    def 无同签(self, 题):
        """该题此签未混过 → 可混（混册总账；反坍缩）。"""
        return self.混签(题) not in self.混册

    def 差(self, a):
        """断言与其同题同极最权威锚的权差绝对值（荒诞判据）。
        无真锚 → 无穷大：无参照即最可疑，必判荒诞。"""
        锚 = [b for b in self.缓
              if b.源 == "真" and b.态 == "活" and b.题 == a.题 and b.极 == a.极]
        if not 锚: return float("inf")
        return abs(a.权 - max(x.权 for x in 锚))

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
            # 一式语义内建（汉字对照见 README）
            "分子": self.分子, "对": self.对, "活取": lambda zs: [a for a in zs if a.态 == "活"],
            "张力": self.张力, "题分": self.题分,
            "遍改": self.遍改, "遍挂": self.遍挂, "有锚同": self.有锚同,
            "对权": self.对权, "锚数同": self.锚数同, "衰减": self.衰减,
            "末挂数": lambda: self.末挂数,   # 遍挂快照计数，供账簿记挂起数
            # v4 混自·荒诞内建
            "共节": self.共节, "混文": self.混文, "混权": self.混权,
            "混签": self.混签, "无同签": self.无同签, "差": self.差,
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
            # 题侧注册表直取（不扫全库）；高权题先说话
            out = []
            for 名, d in self.题侧.items():
                if not (d["正"] and d["负"]): continue
                t = Dot({"正": d["正"], "负": d["负"]})
                # 胜极按题分（与仲正/仲负同裁，提案待裁定项 2 的默认口径）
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
                        rec = {"件": head, "拍": self.机.拍}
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

    def 拍(self, 批):
        """一拍 = 一个课程步：批内逐条过入流律，其余律全拍一遍（空批也跑）。"""
        ns = self.名空间()
        ns["S"] = self.S
        self.deltas = {}
        self.机.拍 += 1
        前 = len(self.缓)
        for spec in (批 or []):
            ns["入"] = Dot(spec)
            self.跑律("入流", dict(self._rules)["入流"], ns)
        self.到 = 域(self.缓[前:])   # 到 = 本拍新到
        for a in self.到:            # 新到者登比权索引（幂等：增过账可能已登）
            self.入账(a)
        self.重排()
        for name, compiled in self._rules:
            if name == "入流": continue
            self.跑律(name, compiled, ns)
        if self.脏:                 # 修剪等衰减后置脏，拍末统一重排一次
            self.重排()
        self.S = ns["S"]  # 活值回写（改=S=… 落回宿主）
        uv = statistics.pvariance(self.deltas.values()) if len(self.deltas) > 1 else 0.0
        return uv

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
    uvs = []
    for 批 in 语流(anchor):
        uvs.append(eng.拍(批))
    尾 = uvs[-20:] if len(uvs) >= 20 else uvs
    均 = statistics.mean(尾)
    tau = 1e-4  # 本课程标定值，非普适常数
    return {
        "判定": "活(代谢)" if 均 >= tau else "死(反刍/坍塌)",
        "末段update_var均值": round(均, 8),
        "末段update_var": [round(x, 8) for x in 尾],
        "Reset次数": sum(1 for r in eng.账簿 if r["件"] == "sleep"),
        "晋升数": sum(1 for r in eng.账簿 if r["件"] == "promote"),
        "混合数": sum(1 for r in eng.账簿 if r["件"] == "blend"),
        "荒诞数": sum(1 for r in eng.账簿 if r["件"] == "joke"),
        "挂起UNKNOWN数": len(eng.挂起),
        "W支持数": len(eng.W),
        "末态机": {"拍": eng.机.拍, "睡": eng.机.睡, "轮": eng.机.轮},
        "判定阈值tau": tau,
        "仲裁样例": [r for r in eng.账簿 if r["件"] == "arb"][:3],
        "混自样例": [r for r in eng.账簿 if r["件"] == "blend"][:4],
        "荒诞样例": [r for r in eng.账簿 if r["件"] == "joke"][:5],
        "睡账样例": [r for r in eng.账簿 if r["件"] == "sleep"][:3],
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="01_一式源式主件_v4.txt")
    ap.add_argument("--seed", type=int, default=20261129)
    a = ap.parse_args()

    env = 载主件(a.src)
    print("== 实验组（代谢）：ρ=0.5，锚点在场 ==", flush=True)
    ra = 主课(0.5, True, env)
    print(f"  判定={ra['判定']} Reset={ra['Reset次数']} W支持={ra['W支持数']} "
          f"UNKNOWN={ra['挂起UNKNOWN数']} 晋升={ra['晋升数']} 混合={ra['混合数']} "
          f"荒诞={ra['荒诞数']} uv尾均={ra['末段update_var均值']}", flush=True)
    print("== 对照组（反刍）：ρ=0，无锚点 ==", flush=True)
    rb = 主课(0.0, False, env)
    print(f"  判定={rb['判定']} Reset={rb['Reset次数']} W支持={rb['W支持数']} "
          f"UNKNOWN={rb['挂起UNKNOWN数']} 晋升={rb['晋升数']} 混合={rb['混合数']} "
          f"荒诞={rb['荒诞数']} uv尾均={rb['末段update_var均值']}", flush=True)

    json.dump({"引擎": "一式自学习引擎 v4（混自·荒诞·睡窗）", "生成": "2026-11-29",
               "主件": a.src, "总式": "X_{t+1}=(Reset∘Flow)(X_t)",
               "索引": "比权序：权重=取用申请；高权先取，低权后取；取消全量索引",
               "窗": "混自产生候选，荒诞负责不轻信，睡窗（睡轮=3）给循环留时间",
               "实验组_代谢": ra, "对照组_反刍": rb,
               "备注": "参考宿主机，只解释本主件子集；演示尺度，非数学证明；"
                       "τ=1e-4 为本课程标定值，非普适常数。"},
              open("首跑回执_v4.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("回执已写：首跑回执_v4.json", flush=True)

if __name__ == "__main__":
    main()
