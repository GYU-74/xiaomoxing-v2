#!/usr/bin/env python3
# expbook.py - 双面经验册 v3（可编辑契约 + 批量导入 + 可配 judge）
# 用途：包住命令执行，自动记录成功/失败，跨域检索同结构历史，按契约做两两比较（只比不选）。
# 设计给小模型当扩展命令调用，所有子命令支持 --json。
import argparse, ast, hashlib, json, math, os, re, sqlite3, subprocess, sys, tempfile, time, zlib

DB = os.environ.get("EXPBOOK_DB", os.path.expanduser("~/.expbook.db"))
JUDGE_CMD = os.environ.get("EXPBOOK_JUDGE", "")
JUDGE_TIMEOUT = int(os.environ.get("EXPBOOK_JUDGE_TIMEOUT", "120"))

# ---------- 语义向量（无模型自动降级为词面相似度） ----------
try:
    from sentence_transformers import SentenceTransformer
    _m = SentenceTransformer(os.environ.get("EXPBOOK_MODEL", "all-MiniLM-L6-v2"))
    def embed(t): return _m.encode(t or " ", normalize_embeddings=True).tolist()
    SEMANTIC = True
except Exception:
    def embed(t): return None
    SEMANTIC = False

def cos(a, b):
    if not a or not b: return 0.0
    d = sum(x*y for x, y in zip(a, b))
    na = sum(x*x for x in a)**.5; nb = sum(y*y for y in b)**.5
    return d/(na*nb) if na and nb else 0.0

# ---------- 同义词表（人工可编辑；没有嵌入模型时的跨措辞兜底，判据 BF） ----------
# 每行「主词 变体1 变体2 …」，# 后为注释。归一只发生在分词前，不改存储、不影响断言。
同义词路径 = os.environ.get("EXPBOOK_SYNONYMS",
                            os.path.join(os.path.dirname(os.path.abspath(__file__)), "同义词表.txt"))
_同义词缓存 = {"键": None, "表": {}}


def 同义词表():
    """读同义词表，返回 变体→主词；按 (路径, mtime, 大小) 缓存，文件改了自动重读。"""
    try:
        st = os.stat(同义词路径)
        键 = (同义词路径, st.st_mtime_ns, st.st_size)
    except OSError:
        键 = (同义词路径, None, None)
    if _同义词缓存["键"] == 键:
        return _同义词缓存["表"]
    表 = {}
    try:
        with open(同义词路径, encoding="utf-8") as f:
            for 行 in f:
                词 = 行.split("#", 1)[0].split()
                if len(词) < 2:
                    continue
                for 变体 in 词[1:]:
                    表[变体.lower()] = 词[0].lower()
    except OSError:
        表 = {}
    _同义词缓存.update({"键": 键, "表": 表})
    return 表


def 归一词(文本):
    """把变体折成主词；长变体优先，避免短变体先吃掉长词里的字。无表时原样（转小写）返回。"""
    s = (文本 or "").lower()
    表 = 同义词表()
    for 变体 in sorted(表, key=len, reverse=True):
        if 变体 in s:
            s = s.replace(变体, 表[变体])
    return s


def tok(t):
    s = 归一词(t)
    en = set(re.findall(r"[a-z_]\w{2,}", s))
    zh = re.findall(r"[\u4e00-\u9fff]", s)
    return en | set("".join(x) for x in zip(zh, zh[1:])) | set(zh)
def lex(a, b):
    ta, tb = tok(a), tok(b)
    return len(ta & tb)/len(ta | tb) if ta and tb else 0.0
def sim(a, b):
    va, vb = embed(a), embed(b)
    return cos(va, vb) if (va and vb) else lex(a, b)

_env_ms = os.environ.get("EXPBOOK_MIN_SCORE", "")
MIN_SCORE = float(_env_ms) if _env_ms else None
# 联想仲裁带宽：与最高字面分之差超过它，联想就不参与排序（强字面直接命中）
仲裁带宽 = 3.0
# 长期记忆衰减时钟（轮次）。由场域在每次组合前设置；独立运行 expbook 时为 0。
衰减时钟 = 0
# 关联边对排序的贡献权重（预注册，未标定）
扩散权重 = 1.0

# ---------- 特点提炼 ----------
def fp(msg):
    s = (msg or "").lower()
    s = re.sub(r"/[\w./-]+", "<path>", s); s = re.sub(r"0x[0-9a-f]+", "<hex>", s)
    s = re.sub(r"\b\d+\b", "<num>", s); s = re.sub(r"\s+", " ", s).strip()
    return hashlib.sha1(s.encode()).hexdigest()[:12]

RULES = [(r"filesz|p_align|program header|对齐", "ELF对齐"),
         (r"undefined reference|ld returned|cannot find -l", "链接"),
         (r"segfault|SIGSEGV|core dump|heap-buffer", "内存越界"),
         (r"timeout|ETIMEDOUT|deadline exceeded", "超时"),
         (r"traceback|exception|assert", "运行时异常"),
         (r"permission denied|403|forbidden", "权限"),
         (r"connection refused|ECONNREFUSED|dial tcp", "连接")]

def feats(msg):
    out = [t for rx, t in RULES if re.search(rx, msg or "", re.I)]
    return ",".join(out + list(dict.fromkeys(re.findall(r"[A-Za-z_]\w{3,}", msg or "")))[:5])
def guess_feature(msg):
    c = [t for rx, t in RULES if re.search(rx, msg or "", re.I)]
    return c[0] if c else "未分类"

# ---------- 存储 ----------
CONTRACT0 = ["更接近根因的更好：解释现象的最小机制，而非表层症状",
             "更可迁移的更好：不依赖具体路径、变量名、环境细节",
             "能挂到教材知识路径上的更好：与既有结构骨架一致",
             "副作用更小的更好：不引入新假设、不掩盖其他问题",
             "证据不足就判平局，禁止强行选出赢家"]

# 验证协议：每条 claim 必须过五道闸，全过才准记「已验证」
PROTOCOL0 = ["G1 可执行：必须有可执行命令；纯文字声明一律判未验证",
             "G2 退出码：命令退出码必须等于期望值（默认 0），否则判失败",
             "G3 断言：至少一条断言（contains/regex/eq/ne/empty/nonempty），无断言判未验证",
             "G4 证据：必须留存输出尾部与 sha256；证据缺失判未验证",
             "G5 拒绝降级：失败或证据不足只能报失败/未验证，禁止改写成推测结论"]

def db():
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS exp(id TEXT PRIMARY KEY,feature TEXT,kind TEXT,fp TEXT,"
              "feats TEXT,raw TEXT,note TEXT,step TEXT,vec BLOB,seen INTEGER,last INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS contract(idx INTEGER PRIMARY KEY,text TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS cmp(id TEXT PRIMARY KEY,feature TEXT,a TEXT,b TEXT,"
              "verdict TEXT,margin TEXT,method TEXT,at INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS links(src TEXT,dst TEXT,n INTEGER,PRIMARY KEY(src,dst))")
    c.execute("CREATE TABLE IF NOT EXISTS book(id TEXT PRIMARY KEY,path TEXT,content TEXT,tags TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS protocol(idx INTEGER PRIMARY KEY,text TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS codepolicy(idx INTEGER PRIMARY KEY,text TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS verify(id TEXT PRIMARY KEY,feature TEXT,claim TEXT,"
              "cmd TEXT,code INTEGER,verdict TEXT,gates TEXT,evidence TEXT,sha TEXT,at INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS frag(id TEXT PRIMARY KEY,feature TEXT,name TEXT,need TEXT,"
              "fin TEXT,fout TEXT,source TEXT,code TEXT,sha TEXT,probed INTEGER,at INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS compose(id TEXT PRIMARY KEY,feature TEXT,need TEXT,"
              "chain TEXT,verdict TEXT,path TEXT,at INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS assoc(id TEXT PRIMARY KEY,need TEXT,fid TEXT,"
              "why TEXT,at INTEGER)")
    try:  # 长期记忆衰减的时间刻度：旧库自动补列，旧行 tick=0
        c.execute("ALTER TABLE assoc ADD COLUMN tick INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    c.execute("CREATE TABLE IF NOT EXISTS assoc_diff("
              "id TEXT PRIMARY KEY,期待 REAL,次数 INTEGER,α REAL,初始期待 REAL,"
              "初始期待来源 TEXT,扣形 TEXT,得到 REAL,差 REAL,扣 REAL,暂时得数 REAL,"
              "新期待 REAL,tick INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS assoc_diff_log("
              "id TEXT,tick INTEGER,期待 REAL,次数 INTEGER,α REAL,初始期待 REAL,"
              "初始期待来源 TEXT,扣形 TEXT,得到 REAL,差 REAL,扣 REAL,暂时得数 REAL,"
              "新期待 REAL,PRIMARY KEY(id,tick))")
    c.execute("CREATE TABLE IF NOT EXISTS edge(a TEXT,b TEXT,w REAL,PRIMARY KEY(a,b))")
    if c.execute("SELECT COUNT(*) FROM contract").fetchone()[0] == 0:
        c.executemany("INSERT INTO contract VALUES(?,?)", list(enumerate(CONTRACT0)))
    if c.execute("SELECT COUNT(*) FROM protocol").fetchone()[0] == 0:
        c.executemany("INSERT INTO protocol VALUES(?,?)", list(enumerate(PROTOCOL0)))
    if c.execute("SELECT COUNT(*) FROM codepolicy").fetchone()[0] == 0:
        c.executemany("INSERT INTO codepolicy VALUES(?,?)", list(enumerate(CODEPOLICY0)))
    c.commit(); return c

def record(feature, kind, msg, note=None, step=None):
    c, f = db(), fp(msg)
    if c.execute("SELECT seen FROM exp WHERE id=?", (f,)).fetchone():
        c.execute("UPDATE exp SET seen=seen+1,last=?,note=COALESCE(?,note),step=COALESCE(?,step) "
                  "WHERE id=?", (int(time.time()), note, step, f))
        c.commit(); c.close(); return f
    v = embed(msg)
    c.execute("INSERT INTO exp VALUES(?,?,?,?,?,?,?,?,?,?,?)",
              (f, feature, kind, f, feats(msg), (msg or "")[:4000], note, step,
               json.dumps(v) if v else None, 1, int(time.time())))
    c.commit(); c.close(); return f

def link(src, dst):
    if not src or not dst or src == dst: return
    c = db(); c.execute("INSERT INTO links VALUES(?,?,1) ON CONFLICT(src,dst) DO UPDATE SET n=n+1",
                        (src, dst)); c.commit(); c.close()

# ---------- 跨域检索（feature 是标签，不是墙） ----------
def match(feature, msg, min_score=None):
    thr = min_score if min_score is not None else (
        MIN_SCORE if MIN_SCORE is not None else (0.55 if SEMANTIC else 0.16))
    c, v, best, bs, f = db(), embed(msg), None, 0.0, fp(msg)
    for (i, ft, k, p_, raw, note, vec, seen) in c.execute(
            "SELECT id,feature,kind,fp,raw,note,vec,seen FROM exp").fetchall():
        s = cos(v, json.loads(vec)) if (v and vec) else sim(msg, raw)
        if p_ == f: s = max(s, 0.85)
        if s > bs: bs, best = s, dict(id=i, feature=ft, kind=k, note=note, seen=seen, raw=raw[:200])
    for (i, path, content, tags) in c.execute("SELECT id,path,content,tags FROM book").fetchall():
        s = sim(msg, path + " " + content)
        if s > bs: bs, best = s, dict(id=i, feature=path, kind="textbook",
                                      note=content[:200], seen=0, raw=content[:200])
    c.close()
    if best and bs >= thr:
        link(feature, best["feature"])
        best.update(score=round(bs, 3), cross_domain=best["feature"] != feature)
        return best
    return None

# ---------- 契约（完全可编辑） ----------
def contract():
    c = db(); r = [t for (t,) in c.execute("SELECT text FROM contract ORDER BY idx")]; c.close()
    return r
def contract_add(text):
    c = db(); n = c.execute("SELECT COALESCE(MAX(idx),-1)+1 FROM contract").fetchone()[0]
    c.execute("INSERT INTO contract VALUES(?,?)", (n, text)); c.commit(); c.close(); return n
def contract_del(idx):
    c = db()
    if not c.execute("SELECT 1 FROM contract WHERE idx=?", (idx,)).fetchone():
        c.close(); return False
    c.execute("DELETE FROM contract WHERE idx=?", (idx,))
    for i, (t,) in enumerate(c.execute("SELECT text FROM contract ORDER BY idx").fetchall()):
        c.execute("UPDATE contract SET idx=?,text=? WHERE idx=?", (i, t, i))
    c.commit(); c.close(); return True
def contract_set(idx, text):
    c = db()
    if not c.execute("SELECT 1 FROM contract WHERE idx=?", (idx,)).fetchone():
        c.close(); return False
    c.execute("UPDATE contract SET text=? WHERE idx=?", (text, idx)); c.commit(); c.close(); return True
def contract_reset():
    c = db(); c.execute("DELETE FROM contract")
    c.executemany("INSERT INTO contract VALUES(?,?)", list(enumerate(CONTRACT0)))
    c.commit(); c.close()
def contract_import(path):
    lines = [l.strip() for l in open(path, encoding="utf-8") if l.strip() and not l.startswith("#")]
    c = db(); have = {t for (t,) in c.execute("SELECT text FROM contract").fetchall()}
    n = c.execute("SELECT COALESCE(MAX(idx),-1)+1 FROM contract").fetchone()[0]; add = 0
    for t in lines:
        if t in have: continue
        have.add(t); c.execute("INSERT INTO contract VALUES(?,?)", (n+add, t)); add += 1
    c.commit(); c.close(); return add

# ---------- 验证协议（可编辑；verify 每跑一次实时读取） ----------
def protocol():
    c = db(); r = [t for (t,) in c.execute("SELECT text FROM protocol ORDER BY idx")]; c.close()
    return r
def protocol_add(text):
    c = db(); n = c.execute("SELECT COALESCE(MAX(idx),-1)+1 FROM protocol").fetchone()[0]
    c.execute("INSERT INTO protocol VALUES(?,?)", (n, text)); c.commit(); c.close(); return n
def protocol_del(idx):
    c = db()
    if not c.execute("SELECT 1 FROM protocol WHERE idx=?", (idx,)).fetchone():
        c.close(); return False
    c.execute("DELETE FROM protocol WHERE idx=?", (idx,))
    for i, (t,) in enumerate(c.execute("SELECT text FROM protocol ORDER BY idx").fetchall()):
        c.execute("UPDATE protocol SET idx=?,text=? WHERE idx=?", (i, t, i))
    c.commit(); c.close(); return True
def protocol_set(idx, text):
    c = db()
    if not c.execute("SELECT 1 FROM protocol WHERE idx=?", (idx,)).fetchone():
        c.close(); return False
    c.execute("UPDATE protocol SET text=? WHERE idx=?", (text, idx)); c.commit(); c.close(); return True
def protocol_reset():
    c = db(); c.execute("DELETE FROM protocol")
    c.executemany("INSERT INTO protocol VALUES(?,?)", list(enumerate(PROTOCOL0)))
    c.commit(); c.close()
def protocol_import(path):
    lines = [l.strip() for l in open(path, encoding="utf-8") if l.strip() and not l.startswith("#")]
    c = db(); have = {t for (t,) in c.execute("SELECT text FROM protocol").fetchall()}
    n = c.execute("SELECT COALESCE(MAX(idx),-1)+1 FROM protocol").fetchone()[0]; add = 0
    for t in lines:
        if t in have: continue
        have.add(t); c.execute("INSERT INTO protocol VALUES(?,?)", (n+add, t)); add += 1
    c.commit(); c.close(); return add

# ---------- 验证执行：五道闸，全过才准叫「已验证」 ----------
ASSERT_RE = re.compile(r"^(contains|regex|eq|ne|empty|nonempty):(.*)$", re.S)

def _断言(spec, code, text):
    m = ASSERT_RE.match(spec)
    kind, val = (m.group(1), m.group(2)) if m else ("contains", spec)
    if kind == "contains": return (val in text, f"contains -> 输出含「{val}」")
    if kind == "regex": return (bool(re.search(val, text, re.S)), f"regex -> 匹配 /{val}/")
    if kind == "eq": return (str(code) == val.strip(), f"eq -> 退出码={val.strip()}")
    if kind == "ne": return (str(code) != val.strip(), f"ne -> 退出码≠{val.strip()}")
    if kind == "empty": return (not text.strip(), "empty -> 输出为空")
    if kind == "nonempty": return (bool(text.strip()), "nonempty -> 输出非空")
    return (False, f"未知断言类型：{kind}")

def verify_run(feature, claim, cmd, asserts, expect=0, reps=1, timeout=60, as_json=False):
    """跑验证协议。返回 verdict = verified / failed / unverified。"""
    gates = []   # [(闸名, 过, 说明)]
    out_all, code = "", None
    reps = max(1, int(reps or 1))

    # G1 可执行
    if not cmd:
        gates.append(("G1", False, "没有命令：纯文字声明不得记为已验证"))
        verdict = "unverified"
    else:
        gates.append(("G1", True, "有可执行命令"))

    if cmd:
        codes, outs = [], []
        for _ in range(reps):
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
                o = (p.stdout or "") + (p.stderr or "")
                out_all += o
                outs.append(o)
                codes.append(p.returncode)
            except subprocess.TimeoutExpired:
                gates.append(("G2", False, f"超时 {timeout}s"))
                codes.append("timeout")
                outs.append("")
            except Exception as e:
                gates.append(("G2", False, f"无法执行：{e}"))
                codes.append("error")
                outs.append("")
        code = codes[0]
        # G2 退出码（reps>1 时要求每次都等于期望）
        ok2 = all(str(c) == str(expect) for c in codes)
        gates.append(("G2", ok2, f"退出码={codes} 期望={expect}"))
        # G5 可复算（多次跑必须同码）
        if reps > 1:
            same = len(set(str(c) for c in codes)) == 1
            gates.append(("G5", same, f"重复 {reps} 次退出码一致" if same else "重复跑结果不一致"))

        # G3 断言（多次跑时逐次校验，全部通过才算过）
        if not asserts:
            gates.append(("G3", False, "没有断言：不得记为已验证"))
        else:
            for spec in asserts:
                rs = [_断言(spec, c, o) for c, o in zip(codes, outs)]
                ok = bool(rs) and all(r[0] for r in rs)
                hit = sum(1 for r in rs if r[0])
                msg = rs[0][1] if len(rs) == 1 else f"{rs[0][1]}（{hit}/{len(rs)} 次命中）"
                gates.append(("G3", ok, msg))

        # G4 证据
        tail = out_all[-2000:]
        sha = hashlib.sha256(out_all.encode("utf-8", "replace")).hexdigest()[:16]
        ok4 = bool(out_all.strip())
        gates.append(("G4", ok4, f"证据 sha={sha} 字节={len(out_all)}"))

        # 裁决：退出码/断言不符/重复不一致 -> failed；缺命令/缺断言/缺证据 -> unverified；全过 -> verified
        no_assert = not asserts
        failed = [g for g in gates if g[0] in ("G2", "G5") and not g[1]]
        if asserts:
            failed += [g for g in gates if g[0] == "G3" and not g[1]]
        missing = [g for g in gates if g[0] == "G4" and not g[1]]
        if no_assert:
            missing += [g for g in gates if g[0] == "G3"]
        verdict = "failed" if failed else ("unverified" if missing else "verified")
        evidence = tail
    else:
        sha, evidence = "", ""

    # G5 拒绝降级：判定语只允许三种，不生成推测
    if verdict == "verified":
        reason = "全部闸通过"
    elif verdict == "failed":
        reason = "；".join(g[2] for g in gates if not g[1])[:500]
    else:
        reason = "证据/断言不足，按协议不得记为已验证：" + "；".join(
            g[2] for g in gates if not g[1])[:500]

    vid = hashlib.sha1((feature + claim + " ".join(cmd or []) + str(time.time())).encode()).hexdigest()[:12]
    c = db()
    c.execute("INSERT INTO verify VALUES(?,?,?,?,?,?,?,?,?,?)",
              (vid, feature, (claim or "")[:1000], " ".join(cmd or [])[:1000],
               code if isinstance(code, int) else -1, verdict,
               json.dumps([{"gate": g, "ok": ok, "why": why} for g, ok, why in gates],
                          ensure_ascii=False),
               evidence, sha, int(time.time())))
    c.commit(); c.close()

    res = dict(id=vid, feature=feature, claim=claim, verdict=verdict, reason=reason,
               returncode=code, evidence_sha=sha, gates=[
                   dict(gate=g, ok=ok, why=why) for g, ok, why in gates],
               protocol=protocol())
    if as_json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        for g, ok, why in gates:
            print(f"[{g} {'通过' if ok else '未过'}] {why}")
        print("裁决：" + {"verified": "已验证", "failed": "失败", "unverified": "未验证"}[verdict]
              + f"（{reason}）")
        print("协议：" + " | ".join(p.split("：")[0] for p in res["protocol"]))
    return 0 if verdict == "verified" else 1

def verify_show(feature=None, as_json=False):
    c = db()
    q = "SELECT id,feature,claim,verdict,code,sha,at FROM verify"
    rows = c.execute(q + (" WHERE feature=? ORDER BY at DESC LIMIT 50" if feature
                          else " ORDER BY at DESC LIMIT 50"),
                     ((feature,) if feature else ())).fetchall()
    c.close()
    out = [dict(id=i, feature=f, claim=cl, verdict=v, code=co, sha=s, at=t)
           for i, f, cl, v, co, s, t in rows]
    if as_json: print(json.dumps({"rows": out}, ensure_ascii=False)); return
    if not out: print("（还没有验证记录）"); return
    for r in out:
        print(f"[{r['verdict']:<10}] {r['feature']:<14} id={r['id']} 码={r['code']} "
              f"证据={r['sha'] or '-'}  {r['claim'][:50]}")

# ---------- 代码验证：静态禁令 + 语法 + 运行 + 断言 ----------
CODEPOLICY0 = ["禁止：eval", "禁止：exec", "禁止：compile", "禁止：__import__",
               "禁止：os.system", "禁止：os.popen", "禁止：shutil.rmtree"]

def codepolicy():
    c = db(); r = [t for (t,) in c.execute("SELECT text FROM codepolicy ORDER BY idx")]; c.close()
    return r
def codepolicy_add(text):
    c = db(); n = c.execute("SELECT COALESCE(MAX(idx),-1)+1 FROM codepolicy").fetchone()[0]
    c.execute("INSERT INTO codepolicy VALUES(?,?)", (n, text)); c.commit(); c.close(); return n
def codepolicy_reset():
    c = db(); c.execute("DELETE FROM codepolicy")
    c.executemany("INSERT INTO codepolicy VALUES(?,?)", list(enumerate(CODEPOLICY0)))
    c.commit(); c.close()
def codepolicy_import(path):
    lines = [l.strip() for l in open(path, encoding="utf-8") if l.strip() and not l.startswith("#")]
    c = db(); have = {t for (t,) in c.execute("SELECT text FROM codepolicy").fetchall()}
    n = c.execute("SELECT COALESCE(MAX(idx),-1)+1 FROM codepolicy").fetchone()[0]; add = 0
    for t in lines:
        if t in have: continue
        have.add(t); c.execute("INSERT INTO codepolicy VALUES(?,?)", (n+add, t)); add += 1
    c.commit(); c.close(); return add

def _禁令集():
    out = set()
    for line in codepolicy():
        if line.startswith("禁止："):
            out.add(line.split("：", 1)[1].strip())
    return out

def _静态扫描(src, 禁令):
    """返回 (语法错误, 命中禁令列表)。只做 AST 级判定，不执行代码。"""
    import ast
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return f"第{e.lineno}行：{e.msg}", []
    hits = []
    def 名(expr):
        if isinstance(expr, ast.Name): return expr.id
        if isinstance(expr, ast.Attribute):
            base = 名(expr.value)
            return f"{base}.{expr.attr}" if base else expr.attr
        return ""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            n = 名(node.func)
            if n and n in 禁令:
                hits.append(f"{n}() 第{getattr(node, 'lineno', '?')}行")
            for kw in node.keywords:
                if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    hits.append(f"shell=True 第{getattr(node, 'lineno', '?')}行")
    return "", hits

def verify_code(feature, claim, path, asserts, expect=0, reps=1, timeout=60,
                run_cmd=None, as_json=False, quiet=False, mutates=None):
    """代码成品闸：不过静态/语法/运行/断言，就不得当成品输出。"""
    from pathlib import Path
    gates, outs, codes = [], [], []
    源, sha = "", ""
    语法错, hits = "", []
    p = Path(path)
    ok1 = p.is_file() and p.suffix.lower() == ".py"
    gates.append(("G1", ok1, f"文件存在且为 .py：{path}"))
    if ok1:
        源 = p.read_text(encoding="utf-8", errors="replace")
        sha = hashlib.sha256(源.encode()).hexdigest()[:16]
        语法错, hits = _静态扫描(源, _禁令集())
        gates.append(("G2", not 语法错, "语法通过" if not 语法错 else 语法错))
        if 语法错:
            gates.append(("G3", False, "语法未过，未做禁令扫描（fail-closed）"))
        else:
            gates.append(("G3", not hits, "未命中禁令" if not hits else "命中禁令：" + "，".join(hits)))
    else:
        gates.append(("G2", False, "无源码，无法做语法检查"))
        gates.append(("G3", False, "无源码，无法做禁令扫描"))
        语法错 = "无源码"

    可运行 = ok1 and not 语法错 and not hits
    if not 可运行:
        gates.append(("G4", False, "静态闸未过，拒绝执行（fail-closed）"))
        gates.append(("G5", False, "未执行，断言无从谈起"))
        输出 = ""
    else:
        cmd = run_cmd or [sys.executable, str(p)]
        for _ in range(max(1, int(reps or 1))):
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
                o = (r.stdout or "") + (r.stderr or "")
                outs.append(o); codes.append(r.returncode)
            except subprocess.TimeoutExpired:
                outs.append(""); codes.append("timeout")
            except Exception as e:
                outs.append(""); codes.append("error"); gates.append(("G4", False, f"无法执行：{e}"))
        输出 = "".join(outs)
        ok4 = all(str(c) == str(expect) for c in codes) and len(codes) == len(outs)
        gates.append(("G4", ok4, f"运行退出码={codes} 期望={expect}"))
        if not asserts:
            gates.append(("G5", False, "没有断言：不得当成品输出"))
        else:
            for spec in asserts:
                rs = [_断言(spec, c, o) for c, o in zip(codes, outs)]
                ok = all(r[0] for r in rs)
                gates.append(("G5", ok, rs[0][1] if len(rs) == 1
                              else f"{rs[0][1]}（{sum(1 for r in rs if r[0])}/{len(rs)} 次）"))
        gates.append(("G6", bool(输出.strip()), f"证据 sha={sha} 字节={len(输出)}"))

    # G7 红态：拆掉保护必须坏。变异后仍然通过 = 假绿，断言没覆盖真实行为。
    if mutates:
        try:
            变异源 = 源
            命中 = []
            for spec in mutates:
                if "=>" not in spec:
                    raise ValueError("变异写法应为 旧=>新")
                old, new = spec.split("=>", 1)
                if old not in 变异源:
                    raise ValueError("变异点未命中：" + old)
                变异源 = 变异源.replace(old, new)
                命中.append(old)
            with tempfile.TemporaryDirectory() as td:
                mp = os.path.join(td, "mut_" + os.path.basename(str(p)))
                with open(mp, "w", encoding="utf-8") as fh:
                    fh.write(变异源)
                基 = list(run_cmd or [sys.executable, str(p)])
                mcmd = [mp if str(x) == str(p) else x for x in 基]
                mr = subprocess.run(mcmd, capture_output=True, text=True, timeout=timeout)
                mo = (mr.stdout or "") + (mr.stderr or "")
                仍通过 = (str(mr.returncode) == str(expect)
                          and all(_断言(s, mr.returncode, mo)[0] for s in asserts))
            gates.append(("G7", not 仍通过,
                          "红态成立：变异后未通过" if not 仍通过
                          else "假绿：变异后仍通过，断言未覆盖 " + "；".join(命中)))
        except Exception as e:
            gates.append(("G7", False, f"红态无法执行：{e}"))

    failed = [g for g in gates if g[0] in ("G2", "G3", "G4", "G7") and not g[1]]
    if asserts and any(g[0] == "G5" and not g[1] for g in gates):
        failed += [g for g in gates if g[0] == "G5" and not g[1]]
    missing = [g for g in gates if g[0] in ("G1", "G5", "G6") and not g[1]]
    verdict = "failed" if failed else ("unverified" if missing else "verified")
    reason = ("全部闸通过" if verdict == "verified" else
              "；".join(g[2] for g in (failed or missing))[:500])

    vid = hashlib.sha1((feature + claim + path + str(time.time())).encode()).hexdigest()[:12]
    c = db()
    c.execute("INSERT INTO verify VALUES(?,?,?,?,?,?,?,?,?,?)",
              (vid, feature, (claim or "")[:1000], path[:1000],
               codes[0] if codes and isinstance(codes[0], int) else -1, verdict,
               json.dumps([{"gate": g, "ok": ok, "why": why} for g, ok, why in gates],
                          ensure_ascii=False),
               输出[-2000:], sha, int(time.time())))
    c.commit(); c.close()
    # 接双面经验册：失败进错题，成功进成功路径
    if verdict == "failed":
        record(feature, "error", reason, claim, "verify-code")
    elif verdict == "verified":
        record(feature, "success", claim or "代码通过验证", claim, "verify-code")

    res = dict(id=vid, feature=feature, claim=claim, path=path, verdict=verdict,
               reason=reason, returncode=codes[0] if codes else None, sha=sha,
               gates=[dict(gate=g, ok=ok, why=why) for g, ok, why in gates])
    if quiet:
        return res
    if as_json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        for g, ok, why in gates:
            print(f"[{g} {'通过' if ok else '未过'}] {why}")
        print("裁决：" + {"verified": "已验证", "failed": "失败", "unverified": "未验证"}[verdict]
              + f"（{reason}）")
        print("提示：只有「已验证」才可当成品输出；失败/未验证必须丢弃或修改后重验。")
    return 0 if verdict == "verified" else 1


# ---------- 组策略箱：片段库 + 约束组合（产物仍须过 verify_code） ----------
def frag(含码=True):
    """列片段。含码=False 只给框架层（code 置空），权重低的读取不必带渲染层。"""
    c = db()
    if 含码:
        rows = c.execute("SELECT id,feature,name,need,fin,fout,source,code,sha,probed "
                         "FROM frag ORDER BY feature,name").fetchall()
        keys = "id feature name need fin fout source code sha probed".split()
        out = [dict(zip(keys, r)) for r in rows]
    else:
        # 框架层：只取类型轮廓，不读 code（CAD 式 LOD，权重低了不拿渲染层）
        rows = c.execute("SELECT id,feature,name,need,fin,fout,source,sha,probed "
                         "FROM frag ORDER BY feature,name").fetchall()
        keys = "id feature name need fin fout source sha probed".split()
        out = []
        for r in rows:
            d = dict(zip(keys, r))
            d["code"] = ""
            out.append(d)
    c.close()
    return out


def frag_码(ids):
    """渲染层：按 id 取完整 code。ids 为空返回 {}，未上链的片段不必调用。"""
    ids = [i for i in (ids or []) if i]
    if not ids:
        return {}
    c = db()
    占位 = ",".join("?" * len(ids))
    rows = c.execute("SELECT id,code FROM frag WHERE id IN (%s)" % 占位, ids).fetchall()
    c.close()
    return {i: code for i, code in rows}


def _frag_tree(code):
    try:
        return ast.parse(code)
    except SyntaxError as e:
        raise ValueError(f"片段语法错：第 {e.lineno} 行 {e.msg}")


def _frag_func(code):
    names = [n.name for n in _frag_tree(code).body if isinstance(n, ast.FunctionDef)]
    if len(names) != 1:
        raise ValueError(f"片段必须正好一个函数，实际 {len(names)} 个")
    return names[0]


def _frag_imports(code):
    out = []
    for node in _frag_tree(code).body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            seg = ast.get_source_segment(code, node)
            if seg:
                out.append(seg.strip())
    return out


def _证据表(c):
    c.execute("CREATE TABLE IF NOT EXISTS 证据边(id TEXT PRIMARY KEY,结论 TEXT NOT NULL,"
              "碎片 TEXT NOT NULL,权重 REAL NOT NULL,区结论 TEXT NOT NULL,"
              "区碎片 TEXT NOT NULL,来源 TEXT DEFAULT '',时间 INTEGER DEFAULT 0,"
              "证据态 TEXT DEFAULT 'UNRESOLVED',锚 TEXT DEFAULT '',"
              "权限 TEXT DEFAULT 'LOCAL')")
    # 增量迁移靠反连接问「这条源行是否已有一条一致的边」，没索引就退化成全表扫
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_证据_键 ON 证据边(结论,碎片)")
    c.execute("CREATE INDEX IF NOT EXISTS ix_证据_结论 ON 证据边(结论)")
    for 列, 定义 in (("证据态", "TEXT DEFAULT 'UNRESOLVED'"), ("锚", "TEXT DEFAULT ''"),
                     ("权限", "TEXT DEFAULT 'LOCAL'")):
        try:  # 旧库补列：家档三轴后加，旧行一律视为未核/未锚/本地
            c.execute("ALTER TABLE 证据边 ADD COLUMN %s %s" % (列, 定义))
        except sqlite3.OperationalError:
            pass


# 家档证据态：只启用真能判的四档，权威计数只认后两档
证据态权威 = ("FILED", "FULL_RECONCILED")
证据态全集 = ("UNRESOLVED", "REPORTED", "FILED", "FULL_RECONCILED")
权限集 = ("LOCAL", "INTERNAL", "REDACTED")


def _证据id(结论, 碎片):
    return hashlib.sha1(("%s|%s" % (结论, 碎片)).encode()).hexdigest()[:12]


# ---------- 判定链：只追加的审计账（与权重账分表，见判据 AR） ----------
def _判定链表(c):
    c.execute("CREATE TABLE IF NOT EXISTS 判定链(seq INTEGER PRIMARY KEY AUTOINCREMENT,"
              "结论 TEXT NOT NULL,碎片 TEXT NOT NULL,权重前 REAL,权重后 REAL NOT NULL,"
              "证据态 TEXT DEFAULT '',来源 TEXT DEFAULT '',区碎片 TEXT DEFAULT '',"
              "动作 TEXT DEFAULT '',prev_hash TEXT NOT NULL,rec_hash TEXT NOT NULL,"
              "时间 INTEGER DEFAULT 0)")


def _链哈希(环):
    """照家档口径：除 rec_hash 外全部字段，sort_keys + 紧凑分隔 + 不转义中文。"""
    obj = {k: v for k, v in 环.items() if k != "rec_hash"}
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def _链追加(c, 结论, 碎片, 权重前, 权重后, 证据态, 来源, 区碎片, 动作, 时间):
    """在既有连接上追加一环；只 INSERT，不 UPDATE、不 DELETE。"""
    _判定链表(c)
    row = c.execute("SELECT rec_hash FROM 判定链 ORDER BY seq DESC LIMIT 1").fetchone()
    环 = {"序号": None, "结论": str(结论), "碎片": str(碎片),
          "权重前": None if 权重前 is None else round(float(权重前), 6),
          "权重后": round(float(权重后), 6), "证据态": str(证据态), "来源": str(来源),
          "区碎片": str(区碎片), "动作": str(动作),
          "prev_hash": row[0] if row else "GENESIS", "时间": int(时间)}
    环["序号"] = int(c.execute("SELECT COALESCE(MAX(seq),0)+1 FROM 判定链").fetchone()[0])
    环["rec_hash"] = _链哈希(环)
    c.execute("INSERT INTO 判定链(seq,结论,碎片,权重前,权重后,证据态,来源,区碎片,动作,"
              "prev_hash,rec_hash,时间) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
              (环["序号"], 环["结论"], 环["碎片"], 环["权重前"], 环["权重后"], 环["证据态"],
               环["来源"], 环["区碎片"], 环["动作"], 环["prev_hash"], 环["rec_hash"],
               环["时间"]))
    return 环


def 判定链_列表(上限=200, 升序=True):
    """只读：审计账明细。没有任何写接口暴露，写入只由 证据_add/证据_批量 触发。"""
    c = db()
    _判定链表(c)
    序 = "seq ASC" if 升序 else "seq DESC"
    rows = c.execute("SELECT seq,结论,碎片,权重前,权重后,证据态,来源,区碎片,动作,"
                     "prev_hash,rec_hash,时间 FROM 判定链 ORDER BY %s LIMIT ?" % 序,
                     (int(上限),)).fetchall()
    c.close()
    keys = "seq 结论 碎片 权重前 权重后 证据态 来源 区碎片 动作 prev_hash rec_hash 时间".split()
    return [dict(zip(keys, r)) for r in rows]


def 判定链_校验():
    """逐环复算 rec_hash 与 prev_hash，返回 (ok, 问题列表, 环数)。"""
    c = db()
    _判定链表(c)
    rows = c.execute("SELECT seq,结论,碎片,权重前,权重后,证据态,来源,区碎片,动作,"
                     "prev_hash,rec_hash,时间 FROM 判定链 ORDER BY seq ASC").fetchall()
    c.close()
    keys = "序号 结论 碎片 权重前 权重后 证据态 来源 区碎片 动作 prev_hash rec_hash 时间".split()
    前, 问题 = "GENESIS", []
    for r in rows:
        环 = dict(zip(keys, r))  # 键名必须与写入时完全一致，否则哈希对不上
        if 环["prev_hash"] != 前:
            问题.append((环["序号"], "prev_hash 断链"))
        if _链哈希(环) != 环["rec_hash"]:
            问题.append((环["序号"], "rec_hash 不符"))
        前 = 环["rec_hash"]
    return (not 问题), 问题, len(rows)


def 证据_add(结论, 碎片, 权重, 区结论="知识", 区碎片="记忆", 来源="", 时间=None,
             证据态="REPORTED", 锚="", 权限="LOCAL"):
    """统一证据边：一条「结论 ← 碎片×权重」，跨三区可回溯。

    同 结论+碎片 只保留一条（覆盖），不做累加；累加由调用方先算好再写。
    证据态默认 `REPORTED`（自报），**不计权威**；只有 `FILED`/`FULL_RECONCILED` 才进聚合权。
    """
    c = db()
    _证据表(c)
    aid = _证据id(结论, 碎片)
    刻 = int(时间 if 时间 is not None else time.time())
    旧 = c.execute("SELECT 权重 FROM 证据边 WHERE id=?", (aid,)).fetchone()
    c.execute("INSERT OR REPLACE INTO 证据边 VALUES(?,?,?,?,?,?,?,?,?,?,?)",
              (aid, str(结论), str(碎片), float(权重), str(区结论),
               str(区碎片), str(来源), 刻,
               str(证据态), str(锚 or ""), str(权限)))
    if 旧 is None:
        动作 = "新增"
    elif abs(float(旧[0]) - float(权重)) > 1e-9:
        动作 = "覆盖"
    else:
        动作 = "未变"
    if 动作 != "未变":  # 值没动就不必污染审计账；改动一律留痕
        _链追加(c, 结论, 碎片, None if 旧 is None else float(旧[0]), float(权重),
                证据态, 来源, 区碎片, 动作, 刻)
    c.commit()
    c.close()
    return aid


def 证据_批量(行):
    """一次连接写多行证据边。

    行 = (结论, 碎片, 权重[, 区结论, 区碎片, 来源, 时间, 证据态, 锚, 权限])
    与 证据_add 逐字段等价（同 id 规则、同覆盖语义），只为省掉每行一次 connect。
    """
    行 = list(行 or [])
    if not 行:
        return 0
    现在 = int(time.time())
    c = db()
    _证据表(c)
    规范 = [(_证据id(r[0], r[1]), str(r[0]), str(r[1]), float(r[2]),
             str(r[3]) if len(r) > 3 else "知识",
             str(r[4]) if len(r) > 4 else "记忆",
             str(r[5]) if len(r) > 5 else "",
             int(r[6]) if len(r) > 6 and r[6] is not None else 现在,
             str(r[7]) if len(r) > 7 else "REPORTED",
             str(r[8]) if len(r) > 8 else "",
             str(r[9]) if len(r) > 9 else "LOCAL") for r in 行]
    旧表 = {}
    ids = [项[0] for 项 in 规范]
    for i in range(0, len(ids), 400):  # 分批问旧值，避免大数据量时全表读
        批 = ids[i:i + 400]
        旧表.update(dict(c.execute("SELECT id,权重 FROM 证据边 WHERE id IN (%s)"
                                   % ",".join("?" * len(批)), 批).fetchall()))
    c.executemany("INSERT OR REPLACE INTO 证据边 VALUES(?,?,?,?,?,?,?,?,?,?,?)", 规范)
    for 项 in 规范:  # 逐行留痕，口径与 证据_add 一致
        旧 = 旧表.get(项[0])
        动作 = "新增" if 旧 is None else ("覆盖" if abs(float(旧) - 项[3]) > 1e-9 else "未变")
        if 动作 != "未变":
            _链追加(c, 项[1], 项[2], None if 旧 is None else float(旧), 项[3],
                    项[8], 项[5], 项[4], 动作, 项[7])
    c.commit()
    c.close()
    return len(规范)



def 证据_列表(结论=None, 上限=200, 区=None, 权限=None, 证据态=None):
    """读证据边，支持分层分权过滤；全部过滤参数可选，缺省全量（行为与旧版一致）。

    区：按 区碎片 分层（知识/记忆/工作）；权限：LOCAL/INTERNAL/REDACTED；
    证据态：UNRESOLVED/REPORTED/FILED/FULL_RECONCILED。三者可叠加。
    """
    c = db()
    _证据表(c)
    列 = "结论,碎片,权重,区结论,区碎片,来源,时间,证据态,锚,权限"
    where, 参 = [], []
    if 结论:
        where.append("结论=?")
        参.append(结论)
    if 区:
        where.append("区碎片=?")
        参.append(区)
    if 权限:
        where.append("权限=?")
        参.append(权限)
    if 证据态:
        where.append("证据态=?")
        参.append(证据态)
    sql = "SELECT %s FROM 证据边" % 列
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY abs(权重) DESC" if 结论 else " ORDER BY 时间 DESC"
    rows = c.execute(sql, 参).fetchall()
    c.close()
    return [dict(结论=r[0], 碎片=r[1], 权重=r[2], 区结论=r[3], 区碎片=r[4],
                 来源=r[5], 时间=r[6], 证据态=r[7], 锚=r[8], 权限=r[9])
            for r in rows][:上限]


def 证据_外发(结论=None, 上限=200):
    """外发视图：只放行 REDACTED 边。REDACTED 不是更高权限，是唯一允许外发的标记。"""
    return 证据_列表(结论, 上限, 权限="REDACTED")


def 证据_未锚数():
    c = db()
    _证据表(c)
    n = c.execute("SELECT COUNT(*) FROM 证据边 WHERE COALESCE(锚,'')=''").fetchone()[0]
    c.close()
    return int(n)



def 证据_数():
    c = db()
    _证据表(c)
    n = c.execute("SELECT COUNT(*) FROM 证据边").fetchone()[0]
    c.close()
    return int(n)


# ---------- 证据锚：四段可复算链（判据 AL/AM） ----------
def _锚档表(c):
    c.execute("CREATE TABLE IF NOT EXISTS 锚档(锚 TEXT PRIMARY KEY,证据态 TEXT NOT NULL,"
              "明细 TEXT DEFAULT '',时间 INTEGER DEFAULT 0)")


def 锚_解析(串):
    """v1|源=名字:sha12|工具=名字:sha12|中=名字:sha12|产物=名字:sha12|行为=类:值"""
    if not str(串).startswith("v1|"):
        return {}
    出 = {}
    for 段 in str(串).split("|")[1:]:
        键, _, 值 = 段.partition("=")
        名, _, 码 = 值.partition(":")
        出[键.strip()] = (名.strip(), 码.strip())
    return 出


def _行为_复算(mzp2路径):
    """解各层像素并算 Adler-32，按层序拼成行为值；非 MZP2 抛异常。"""
    with open(mzp2路径, "rb") as f:
        b = f.read()
    if b[:4] != b"MZP2":
        raise ValueError("MAGIC 不符")
    i, adler, 像素 = 4, [], []
    while i < len(b) and b[i] in (0, 1):     # 层号只可能是 0/1，尾账以 '{' 开头
        zl = int.from_bytes(b[i + 25:i + 29], "little")
        raw = zlib.decompress(b[i + 29:i + 29 + zl])
        像素.append(list(raw))
        adler.append("%08x" % zlib.adler32(raw))
        i += 29 + zl
    return "+".join(adler), 像素


def 锚_复算(锚, 目录):
    """只拿 源+工具 两件重跑全链，返回 (证据态, 明细)。目录由调用方给，锚里不存路径。"""
    明 = {}
    if not all(k in 锚 and 锚[k][0] for k in ("源", "工具", "产物", "行为")):
        return "REPORTED", {"原因": "缺必填段", "有": sorted(锚)}
    for 键 in ("源", "工具"):
        路径 = os.path.join(目录, 锚[键][0])
        if not os.path.isfile(路径):
            return "UNRESOLVED", {"原因": "%s 不存在" % 键, "名": 锚[键][0]}
        if _sha12(路径) != 锚[键][1]:
            return "UNRESOLVED", {"原因": "%s sha 不符" % 键, "实算": _sha12(路径)}
    中 = 锚.get("中", ("", ""))
    with tempfile.TemporaryDirectory() as td:
        for 键 in ("源", "工具"):
            with open(os.path.join(目录, 锚[键][0]), "rb") as f:
                data = f.read()
            with open(os.path.join(td, 锚[键][0]), "wb") as f:
                f.write(data)
        工具路径 = os.path.join(td, 锚["工具"][0])
        os.chmod(工具路径, 0o755)
        r = subprocess.run([工具路径, 锚["源"][0]], cwd=td, capture_output=True, timeout=120)
        if r.returncode != 0:
            return "UNRESOLVED", {"原因": "编码器退出码", "码": r.returncode}
        中路径 = os.path.join(td, 中[0] or "产物.elf")
        if not os.path.isfile(中路径):
            return "UNRESOLVED", {"原因": "中间产物未生成", "找": 中[0] or "产物.elf"}
        if 中[1] and _sha12(中路径) != 中[1]:
            return "UNRESOLVED", {"原因": "中间产物 sha 不符", "实算": _sha12(中路径)}
        明["中"] = _sha12(中路径)
        os.chmod(中路径, 0o755)
        r2 = subprocess.run([中路径], cwd=td, capture_output=True, timeout=120)
        产物路径 = os.path.join(td, 锚["产物"][0])
        with open(产物路径, "wb") as f:
            f.write(r2.stdout)
        if _sha12(产物路径) != 锚["产物"][1]:
            return "UNRESOLVED", {"原因": "产物 sha 不符", "实算": _sha12(产物路径),
                                 "字节": len(r2.stdout)}
        明["产物"] = _sha12(产物路径)
        行为值, 像素 = _行为_复算(产物路径)
        明["行为"] = 行为值
        if 锚["行为"][1] != 行为值:
            return "UNRESOLVED", {"原因": "行为值不符", "声明": 锚["行为"][1], "实算": 行为值}
    return "FILED", 明


def 锚_定档(锚串):
    """只读缓存：返回 FILED/UNRESOLVED/REPORTED，未登记过返回 None。绝不触发复算。"""
    if not 锚串:
        return None
    c = db()
    _锚档表(c)
    row = c.execute("SELECT 证据态 FROM 锚档 WHERE 锚=?", (str(锚串),)).fetchone()
    c.close()
    return row[0] if row else None


def 锚_登记(锚串, 目录):
    """复算并追加锚档；同锚同结果幂等返回，同锚冲突拒绝覆盖原件。

    源变化会自然进入新锚串；同一锚串不能借复算名义改写既有证据状态、明细或时间。
    """
    态, 明细 = 锚_复算(锚_解析(锚串), 目录)
    文明 = json.dumps(明细, ensure_ascii=False)
    c = db()
    try:
        _锚档表(c)
        row = c.execute("SELECT 证据态,明细,时间 FROM 锚档 WHERE 锚=?", (str(锚串),)).fetchone()
        if row is not None:
            if str(row[0]) == str(态) and str(row[1]) == 文明:
                return str(row[0]), json.loads(row[1] or "{}")
            raise ValueError("同一锚串复算结果冲突，拒绝覆盖原锚档：%s" % str(锚串))
        c.execute("INSERT INTO 锚档 VALUES(?,?,?,?)",
                  (str(锚串), str(态), 文明, int(time.time())))
        c.commit()
        return 态, 明细
    finally:
        c.close()


def 证据_登记锚(结论, 碎片, 锚串, 目录):
    """给一条证据边上锚：复算 → 写缓存 → 回写该边的 锚 与 证据态。"""
    态, 明细 = 锚_登记(锚串, 目录)
    c = db()
    _证据表(c)
    c.execute("UPDATE 证据边 SET 锚=?,证据态=? WHERE id=?",
              (str(锚串), str(态), _证据id(结论, 碎片)))
    c.commit()
    c.close()
    return 态, 明细


def _sha12(路径):
    with open(路径, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:12]


def 证据_待迁_联想(上限=2000):
    """联想增量：只回传与 assoc 当前行还不一致的边（库内反连接）。"""
    c = db()
    _证据表(c)
    rows = c.execute(
        "SELECT need,fid,why FROM assoc WHERE NOT EXISTS (SELECT 1 FROM 证据边 e "
        "WHERE e.结论='片段:'||assoc.fid AND e.碎片='需求:'||substr(assoc.need,1,200) "
        "AND e.来源='迁移:assoc:'||substr(COALESCE(assoc.why,''),1,20) "
        "AND e.证据态='REPORTED' "
        "AND abs(e.权重-(CASE WHEN (COALESCE(assoc.why,'') LIKE '%失败%' "
        "OR COALESCE(assoc.why,'') LIKE '%负%') THEN -1.0 ELSE 1.0 END))<1e-9) "
        "LIMIT ?", (int(上限),)).fetchall()
    c.close()
    return [(str(need), str(fid), str(why or "")) for need, fid, why in rows]


def 证据_迁移_联想(上限=2000):
    """联想账 → 证据边（增量）：成功 +1、失败 −1，碎片为需求原文（记忆区）。"""
    行 = []
    for need, fid, why in 证据_待迁_联想(上限):
        权 = -1.0 if ("失败" in why or "负" in why) else 1.0
        行.append(("片段:%s" % fid, "需求:%s" % need[:200], 权,
                   "知识", "记忆", "迁移:assoc:%s" % why[:20], None, "REPORTED"))
    return 证据_批量(行)


def 证据_待迁_共现(上限=2000):
    """共现增量：只回传与 edge 当前权重还不一致的边（库内反连接）。"""
    c = db()
    _证据表(c)
    rows = c.execute(
        "SELECT a,b,w FROM edge WHERE NOT EXISTS (SELECT 1 FROM 证据边 e "
        "WHERE e.结论='片段:'||edge.a AND e.碎片='片段:'||edge.b "
        "AND e.证据态='REPORTED' "
        "AND abs(e.权重-edge.w)<1e-9) LIMIT ?", (int(上限),)).fetchall()
    c.close()
    return [(str(a), str(b), float(w)) for a, b, w in rows]


def 证据_迁移_共现(上限=2000):
    """共现边 → 证据边（增量）：片段→片段，同属知识区；共现只是线索，记 REPORTED。"""
    return 证据_批量([("片段:%s" % a, "片段:%s" % b, w, "知识", "知识", "迁移:共现",
                     None, "REPORTED")
                     for a, b, w in 证据_待迁_共现(上限)])



def frag_add(feature, name, need, fin, fout, code, source="", probe=""):
    """登记片段：一个函数 + 声明输入/输出类型；--probe 可自检。"""
    code = (code or "").strip() + "\n"
    func = _frag_func(code)
    if not (need or "").strip():
        raise ValueError("--need 不能为空：它决定需求怎么命中该片段")
    fid = hashlib.sha1(code.encode()).hexdigest()[:12]
    probed, note = 0, ""
    if (probe or "").strip():
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "frag.py")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(code + f"\nprint({func}({probe}))\n")
            try:
                r = subprocess.run([sys.executable, p], capture_output=True, text=True, timeout=30)
                ok = r.returncode == 0 and bool((r.stdout or "").strip())
                probed = 1 if ok else 2
                note = ((r.stdout or "") + (r.stderr or "")).strip()[:200]
            except subprocess.TimeoutExpired:
                probed, note = 2, "自检超时"
    c = db()
    c.execute("INSERT OR REPLACE INTO frag VALUES(?,?,?,?,?,?,?,?,?,?,?)",
              (fid, feature, name, need, fin, fout, source or "", code, fid, probed, int(time.time())))
    c.commit(); c.close()
    return dict(id=fid, func=func, probed=probed, note=note)


def frag_del(fid):
    c = db(); n = c.execute("DELETE FROM frag WHERE id=?", (fid,)).rowcount
    c.commit(); c.close(); return n


def frag_reset():
    c = db(); c.execute("DELETE FROM frag"); c.commit(); c.close()


def frag_mark(fid, probed):
    """改自检态：0 未自检 / 1 自检通过 / 2 自检失败。用于候选片段经验证后转正。"""
    probed = int(probed)
    if probed not in (0, 1, 2):
        raise ValueError("probed 只能是 0/1/2")
    c = db(); n = c.execute("UPDATE frag SET probed=? WHERE id=?", (probed, fid)).rowcount
    c.commit(); c.close(); return n


def frag_import(path):
    data = json.loads(open(path, encoding="utf-8").read())
    if not isinstance(data, list):
        raise ValueError("清单必须是数组")
    ids = []
    base = os.path.dirname(os.path.abspath(path))
    for row in data:
        code = row.get("code") or ""
        if not code and row.get("file"):
            code = open(os.path.join(base, row["file"]), encoding="utf-8").read()
        ids.append(frag_add(row.get("feature", "代码"), row.get("name", ""), row.get("need", ""),
                            row.get("fin", ""), row.get("fout", ""), code,
                            row.get("source", ""), row.get("probe", ""))["id"])
    return ids


def _frag_score(need, f):
    # 池里可能有外部资料拼出来的候选：字段不全不能让整轮崩（判据 BM）。
    text = "%s %s" % (f.get("name") or "", f.get("need") or "")
    base = sim(need, text) if SEMANTIC else float(len(tok(need) & tok(text)))
    # 判据 BX：多维权 `_work` 只作不等式门（词面>0 或 激发>0 才准入），不合成总分。
    if isinstance(f.get("_work"), dict):
        w = f["_work"]
        gate = 1.0 if (float(w.get("词面", 0.0)) > 0.0 or int(w.get("激发", 0)) > 0) else 0.0
        return base * gate
    # 不能用 `f.get("_weight") or 1.0`：那会把 0.0 一并吞成 1.0，压权到零就失效了。
    w = f.get("_weight", 1.0)
    w = 1.0 if w is None else float(w)
    return base * max(0.0, w)


def _工作层(pool):
    """多维工作权 → 并列层序号（不等式占优分层，不合成加权总分）。

    只对带 `_work` 的候选生效；同层同分时由 `_chain` 既有次键决定。
    """
    rows = [f for f in pool if isinstance(f.get("_work"), dict)]
    if not rows:
        return {}
    def 向(f):
        w = f["_work"]
        return tuple(float(w.get(k, 0.0)) for k in sorted(w))
    向表 = {id(f): 向(f) for f in rows}
    def 占优(a, b):
        return all(x >= y for x, y in zip(a, b)) and any(x > y for x, y in zip(a, b))
    层, 剩, 出 = 0, list(rows), {}
    while 剩:
        顶 = [f for f in 剩 if not any(o is not f and 占优(向表[id(o)], 向表[id(f)])
                                      for o in 剩)]
        for f in 顶:
            出[f["id"]] = 层
        顶们 = {id(f) for f in 顶}
        剩 = [f for f in 剩 if id(f) not in 顶们]
        层 += 1
    return 出


def _frag_sig(f):
    return f"{f['fin']}->{f['fout']}"


def _chain(pool, need, start, goal, max_len=None, 联想池=None, 预算=None, 时钟=None, *, 联想差分尺):
    """按 fin/fout 类型链搜索；走不通就返回 None，绝不硬拼。

    max_len=None 表示**不设深度上限**：并列的候选同时探索，深链不该被段数截断。
    防爆炸不靠限深，靠两件事——`used` 防环、`预算` 限总探索步数。
    预算耗尽会明说「预算耗尽」，与「缺中间片段」区分开：前者是搜索被打断，后者是真缺件。

    联想：读 assoc 中 why 以「事件」开头的行，按历史需求与本次需求的词面相似度
    给片段加减分。成功事件抬高排序并可准入，失败事件压低排序但不封禁；
    零字面交集不加分也不准入（不凭空猜）。
    """
    if 联想池 is None:
        联想池 = _联想池()
    边池 = _边池()
    硬上限 = None if not max_len else max(1, int(max_len))
    预算 = int(预算) if 预算 else max(64, len(pool) * 8)
    计步 = [0]

    def 基分(f):
        return _frag_score(need, f)

    def 联分(f):
        return _联想分(need, f["id"], 联想池, 时钟, 差分尺=联想差分尺)

    def 扩分(f):
        """邻域强度：按基分量级归一，邻/(1+邻) 饱和，避免共现无限压过字面。"""
        邻 = float(边池.get(f["id"], 0.0))
        if 邻 <= 0.0:
            return 0.0
        return 扩散权重 * 平均基 * 邻 / (1.0 + 邻)

    基表 = {f["id"]: 基分(f) for f in pool}
    最高基 = max(基表.values()) if 基表 else 0.0
    正基 = [v for v in 基表.values() if v > 0]
    平均基 = (sum(正基) / len(正基)) if 正基 else 1.0

    def 总(f):
        """联想与扩散只在字面接近时仲裁：与最高字面分差超过带宽就不参与。"""
        b = 基表[f["id"]]
        if b <= 0:
            return 0.0
        if 最高基 - b > 仲裁带宽:
            return b
        return b + 联分(f) + 扩分(f)

    def usable(f):
        return 基表[f["id"]] > 0

    类型 = lambda t: " ".join(str(t or "").split())   # 类型名归一：首尾空白去掉、连续空白压一个
    工层 = _工作层(pool)
    entries = [f for f in pool if (f["source"] or "").strip()
               and (start == "any" or 类型(f["fin"]) == 类型(start))]
    if not entries:
        return None, f"没有可作起点的片段（需要带 source 表达式；start={start}）"
    entries.sort(key=lambda f: (-总(f), 工层.get(f["id"], 0),
                               -float((f.get("_work") or {}).get("词面", 0.0))
                               if isinstance(f.get("_work"), dict) else 0.0))
    完链 = []
    目标 = 类型(goal)
    # 判据 BU：结构距离——从各类型反向 BFS 到目标类型要走几步（只认类型边）。
    # 同分排序时优先「离目标更近」的片段，不再靠库序/哈希撞运气。
    前驱 = {}
    for f in pool:
        前驱.setdefault(类型(f["fout"]), set()).add(类型(f["fin"]))
    距离 = {目标: 0}
    队 = [目标]
    _qi = 0
    while _qi < len(队):
        _t = 队[_qi]; _qi += 1
        for _a in 前驱.get(_t, ()):
            if _a not in 距离:
                距离[_a] = 距离[_t] + 1
                队.append(_a)

    def 净基(f):
        """二字以上词元的基分：单字噪声太大——「求和」能白捡查询里「空行和重复行」的「和」。

        只用于路径计分；候选准入与仲裁带宽仍用原 `基表`（含单字），
        否则「按逗号拆列」这类结构段会因二字零交集被筛掉，统计任务直接断链。
        """
        文本 = "%s %s" % (f.get("name") or "", f.get("need") or "")
        if SEMANTIC:
            return sim(need, 文本)   # 语义模式下同样不含权重：加权交给 权差，避免 L 含权、H 双计
        词 = lambda s: {t for t in tok(s) if len(t) > 1}
        return float(len(词(need) & 词(文本)))   # 不含片段权：权重是经验信号，归 H，不许改结构

    def 权差(f):
        """权重调制对净基分的增减，与联想/扩散同属经验分 H。"""
        return 净基(f) * (max(0.0, float(f.get("_weight", 1.0))) - 1.0)

    def 贡献(f):
        """判据 BU：结构贡献分——只认换类型的段，自环片（同类型）记 0。

        旧口径 L=Σ净基 把自环片当覆盖：每挂一片清洗/加项 +1，挂 44 片就赢。
        类型环由 DFS 剪掉（不许绕回已走过的中间类型）；自环分记 0 后，
        「该不该挂」交给断言快筛与回退：真需要的清洗由回退插入，不靠字面刷分。
        """
        if 类型(f["fin"]) == 类型(f["fout"]):
            return 0.0
        return 净基(f)

    def dfs(path, cur, used):
        计步[0] += 1
        if 计步[0] > 预算:   # 预算截断：已见过的最优完整链照样交付，没找到才报没走完
            return
        if 类型(cur) == 目标:
            L = sum(贡献(f) for f in path)          # 判据 BU：结构贡献分（不再按相关度累加）
            H = sum(总(f) - 基表[f["id"]] + 权差(f) for f in path)  # 经验分：联想 + 扩散 + 权重
            完链.append((list(path), L, H))
            return
        if 硬上限 and len(path) >= 硬上限:
            return
        cands = [f for f in pool if 类型(f["fin"]) == 类型(cur) and f["id"] not in used]
        if not cands:
            return
        # 结构缺口：该槽位只有唯一填充者时，不因字面零交集而判死（元片段必需）
        唯一 = len(cands) == 1
        cands = [f for f in cands if 唯一 or usable(f)]
        # 判据 BU：同分按「离目标类型的结构距离 → 名称/需求更短 → id」排序，
        # 不再让库插入序决定谁先被选（旧：同分稳定排序保留库序）。
        cands.sort(key=lambda f: (-总(f), 工层.get(f["id"], 0),
                                  距离.get(类型(f["fout"]), 1 << 20),
                                  len(f.get("name") or ""), len(f.get("need") or ""), f["id"]))
        # 判据 BU：结构剪枝——中间类型不许绕回已走过的（挡住 A→B→A 刷分环），
        # 自环（fin/fout 同类型，如清洗片）最多连挂 2 片（够叠清洗，挡 44 段长链）。
        已走类型 = {类型(x["fin"]) for x in path} | {类型(x["fout"]) for x in path}
        自环数 = sum(1 for x in path if 类型(x["fin"]) == 类型(x["fout"]))
        for f in cands:
            if f["id"] in used:
                continue
            _fin, _fout = 类型(f["fin"]), 类型(f["fout"])
            if _fin == _fout:
                if 自环数 >= 2:
                    continue
            elif _fout != 目标 and _fout in 已走类型:
                continue
            used.add(f["id"]); path.append(f)
            dfs(path, f["fout"], used)
            path.pop(); used.discard(f["id"])

    for e in entries:
        dfs([e], e["fout"], {e["id"]})
    if 完链:
        # 判据 BG：首条命中奖励短路、学习分无差别求和奖励绕路，两者都被真实任务抓到过。
        # 取舍分三步：1) 字面覆盖最高；2) 同覆盖取最短——长链没带来语义增益就不该绕；
        # 3) 学习分（联想/扩散）只仲裁「同长、近义」的候选链（X3/AA4/BA3 的同槽替代），
        #    不允许它给多绕的段加分——否则历史共现会把清洗任务也拉回「输出 JSON」老路。
        Lmax = max(L for _, L, _ in 完链)
        最短 = min(len(p) for p, L, _ in 完链 if abs(L - Lmax) < 1e-9)
        # 判据 BU：L 现在是结构贡献分，尺度仍与旧字面分同阶；带宽保持 2（X3 口径不变）
        竞争 = [(p, L, H) for p, L, H in 完链 if len(p) == 最短 and L >= Lmax - 2]
        竞争.sort(key=lambda x: -(x[1] + x[2]))
        return 竞争[0][0], ""
    if 计步[0] > 预算:
        return None, (f"场域集合在预算内没走完（{计步[0]} 步 > {预算}）：不是分叉多，"
                      f"是这一轮没收敛；所有候选都指向目标，放宽预算可继续")
    return None, f"没有从 {start} 到 {goal} 的类型链：缺中间片段，拒绝拼凑"


def _最长前缀(pool, need, start, goal, max_len=None):
    """从起点贪心走最长可行前缀，作为「方案框架」；走不到目标也照给。

    与 `_chain` 的分工：`_chain` 要一条完整通路，没有就返回 None；
    这里要的是「能定到哪一步」，所以只要还能接就继续，接不动就停下并报出断点类型。
    用于「先拿方案框架、再问对方行不行」——不给完整方案也要给半成品。
    """
    类型 = lambda t: " ".join(str(t or "").split())
    ents = [f for f in pool if (f["source"] or "").strip()
            and (start == "any" or 类型(f["fin"]) == 类型(start))]
    if not ents:
        return [], start
    序 = lambda f: -_frag_score(need, f)
    路径, used = [], set()
    首 = sorted(ents, key=序)[0]
    路径.append(首)
    used.add(首["id"])
    cur = 首["fout"]
    上限 = max_len if max_len else len(pool) + 1
    while 类型(cur) != 类型(goal) and len(路径) < 上限:
        cands = [f for f in pool if 类型(f["fin"]) == 类型(cur) and f["id"] not in used]
        if not cands:
            break
        下 = sorted(cands, key=序)[0]
        路径.append(下)
        used.add(下["id"])
        cur = 下["fout"]
    return 路径, cur


def _联想池():
    """联想事件及各自的新差分状态；不读取或重放历史 EMA 系数。"""
    c = db()
    rows = c.execute(
        "SELECT a.id,a.need,a.fid,a.why,a.tick,d.期待,d.次数,d.初始期待,"
        "d.初始期待来源,d.扣形,d.得到,d.差,d.扣,d.暂时得数,d.新期待,d.tick "
        "FROM assoc a LEFT JOIN assoc_diff d ON d.id=a.id WHERE a.why LIKE '事件%'").fetchall()
    c.close()
    池 = {}
    for row in rows:
        aid, need, fid, why, tick = row[:5]
        差分 = None
        if row[5] is not None:
            差分 = {"id": aid, "期待": float(row[5]), "次数": int(row[6]),
                    "初始期待": float(row[7]), "初始期待来源": str(row[8] or ""),
                    "扣形": str(row[9] or ""), "得到": float(row[10]), "差": float(row[11]),
                    "扣": float(row[12]), "暂时得数": float(row[13]),
                    "新期待": float(row[14]), "tick": int(row[15] or 0)}
        池.setdefault(fid, []).append({"id": aid, "need": need or "", "why": why or "",
                                      "tick": int(tick or 0), "差分": 差分})
    return 池


def _联想分(need, fid, 池, 时钟=None, *, 差分尺):
    """联想边只有新差分读数；缺尺、缺状态或口径不符一律 UNKNOWN。"""
    from 记忆账 import 差分控制
    时钟 = 衰减时钟 if 时钟 is None else 时钟
    if 差分尺 is None or 差分尺 is False or not isinstance(差分尺, dict):
        raise ValueError("旧无尺／False固定折旧入口已删除；联想边必须显式给新差分尺")
    控制 = 差分控制(差分尺)
    if 控制["期待口径"] != "上一回暂时得数":
        raise ValueError("联想边期待口径UNKNOWN：只接受上一回暂时得数")
    if str(差分尺.get("扣形") or "") != "线性实验":
        raise ValueError("联想边扣形UNKNOWN：只接受显式线性实验")
    加 = 减 = None
    for 记录 in 池.get(fid, ()):
        if not isinstance(记录, dict):
            raise ValueError("旧元组联想记录入口已删除；只接受带差分状态的事件记录")
        旧需求, why, 态 = (记录.get("need") or "", 记录.get("why") or "", 记录.get("差分"))
        s = lex(need, 旧需求)
        if s <= 0.0:
            continue
        失败 = "失败" in why
        半衰 = 20.0 if 失败 else 50.0
        if not 态:
            raise ValueError("联想边缺少新差分状态：UNKNOWN，不读当前权或固定折旧")
        过 = max(0, int(时钟) - int(态["tick"]))
        厚 = s * float(态["暂时得数"])
        if 过 > 0:
            # 只有本轮之后没再踩到，才沿原成功/失败半衰衰减。
            厚 *= 0.5 ** (过 / 半衰)
        if 失败:
            值 = -厚
            减 = 值 if 减 is None else max(减, 值)
        else:
            加 = 厚 if 加 is None else max(加, 厚)
    return (0.0 if 加 is None else 加) - (0.0 if 减 is None else 减)


def _边池():
    """关联边按片段聚合：{fid: Σ边权}。"""
    c = db()
    rows = c.execute("SELECT a,b,w FROM edge").fetchall()
    c.close()
    池 = {}
    for a, b, w in rows:
        池[a] = 池.get(a, 0.0) + float(w)
        池[b] = 池.get(b, 0.0) + float(w)
    return 池


def edge_add(a, b, delta):
    """共现边权累加；不低于 0。失败不封禁，只削弱。"""
    if not a or not b or a == b:
        return 0
    c = db()
    c.execute("INSERT OR IGNORE INTO edge VALUES(?,?,0)", (a, b))
    c.execute("UPDATE edge SET w=max(0, w+?) WHERE a=? AND b=?", (float(delta), a, b))
    c.commit(); c.close(); return 1


def edge_of(fid):
    c = db()
    n = c.execute("SELECT COUNT(*) FROM edge WHERE a=? OR b=?", (fid, fid)).fetchone()[0]
    c.close(); return int(n)


def _macro_code(chain):
    """把一条已验证的链固化成「单顶层函数」片段：子函数内联为内部 def。

    _frag_func 要求片段正好一个顶层函数，所以子函数必须放进函数体内。
    """
    imports, seen = [], set()
    for f in chain:
        for line in _frag_imports(f["code"]):
            key = " ".join(line.split())
            if key not in seen:
                seen.add(key); imports.append(line)
    names = [_frag_func(f["code"]) for f in chain]
    宏名 = "宏_" + hashlib.sha1("|".join(f["id"] for f in chain).encode()).hexdigest()[:8]
    lines = []
    if imports:
        lines.append("\n".join(imports))
        lines.append("")
    lines.append("def %s(v):" % 宏名)
    for f in chain:
        body = _frag_body(f["code"])
        lines.append("\n".join("    " + ln if ln.strip() else "" for ln in body.splitlines()))
    expr = "v"
    for n in names:
        expr = "%s(%s)" % (n, expr)
    lines.append("    return " + expr)
    return "\n".join(lines) + "\n", 宏名


def assoc_id(need, fid, why):
    return hashlib.sha1(f"{need}|{fid}|{why}".encode("utf-8")).hexdigest()[:16]


def assoc_diff_state(aid):
    """读取一条联想边的当前新差分状态；没有状态返回 None。"""
    c = db()
    row = c.execute("SELECT 期待,次数,初始期待,初始期待来源,扣形,得到,差,扣,暂时得数,新期待,tick "
                    "FROM assoc_diff WHERE id=?", (str(aid),)).fetchone()
    c.close()
    if row is None:
        return None
    return {"id": str(aid), "期待": float(row[0]), "次数": int(row[1]),
            "初始期待": float(row[2]), "初始期待来源": str(row[3] or ""), "扣形": str(row[4] or ""),
            "得到": float(row[5]), "差": float(row[6]), "扣": float(row[7]),
            "暂时得数": float(row[8]), "新期待": float(row[9]), "tick": int(row[10] or 0)}


def assoc_note(need, fid, why, tick=0, *, 差分尺):
    """写联想原件并逐边更新新差分；得到必须显式给，同轮幂等，历史日志不覆盖。"""
    from 记忆账 import 差分控制, 线性重复扣
    key = assoc_id(need, fid, why)
    if 差分尺 is None or 差分尺 is False or not isinstance(差分尺, dict):
        raise ValueError("旧无尺／False联想写入口已删除；必须显式给新差分尺")
    控制 = 差分控制(差分尺)
    if 控制["期待口径"] != "上一回暂时得数":
        raise ValueError("联想边期待口径UNKNOWN：只接受上一回暂时得数")
    if str(差分尺.get("扣形") or "") != "线性实验":
        raise ValueError("联想差分扣形为空槽；只有显式线性实验可运行")
    失败 = "失败" in str(why)
    得到键 = "失败得到" if 失败 else "成功得到"
    if 差分尺.get(得到键) is None:
        raise ValueError("联想边%s必须显式给；UNKNOWN，不采用固定演示值" % 得到键)
    得到 = float(差分尺[得到键])
    if not math.isfinite(得到):
        raise ValueError("联想边得到必须为有限数")
    c = db()
    try:
        old = c.execute("SELECT 期待,次数,初始期待,初始期待来源,tick FROM assoc_diff WHERE id=?",
                        (key,)).fetchone()
        本轮 = int(tick)
        if old is not None and 本轮 < int(old[4] or 0):
            raise ValueError("联想差分时钟倒退：拒绝覆盖新状态")
        if old is not None and 本轮 == int(old[4] or 0):
            return 0
        if old is None:
            if 差分尺.get("初始期待") is None or not str(差分尺.get("初始期待来源") or ""):
                raise ValueError("联想边初始期待及独立来源必须显式给")
            初始来源 = str(差分尺["初始期待来源"])
            if 初始来源 == "LEGACY_WEIGHT":
                raise ValueError("初始期待不得来自当前断言权")
            期待 = 初始期待 = float(差分尺["初始期待"])
            if not math.isfinite(期待):
                raise ValueError("联想边初始期待必须为有限数")
            次数 = 1
        else:
            期待, 初始期待, 初始来源 = float(old[0]), float(old[2]), str(old[3] or "")
            次数 = int(old[1]) + 1
        n = c.execute("INSERT OR IGNORE INTO assoc VALUES(?,?,?,?,?,?)",
                      (key, str(need)[:500], fid, str(why)[:200], int(time.time()), 本轮)).rowcount
        c.execute("UPDATE assoc SET tick=? WHERE id=?", (本轮, key))
        差 = 得到 - 期待
        扣 = 线性重复扣(次数, True, "线性实验", 控制["扣上界"])
        暂时 = 差 + 扣
        新期待 = 暂时
        # 数据库列暂留只为原库原地升级；新链不读、不算、不写 EMA 系数。
        values = (key, 本轮, 期待, 次数, None, 初始期待, 初始来源, "线性实验",
                  得到, 差, 扣, 暂时, 新期待)
        c.execute("INSERT INTO assoc_diff_log VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", values)
        c.execute("INSERT OR REPLACE INTO assoc_diff VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (key, 新期待, 次数, None, 初始期待, 初始来源, "线性实验",
                   得到, 差, 扣, 暂时, 新期待, 本轮))
        c.commit()
        return n
    finally:
        c.close()


def assoc_count(prefix=""):
    c = db()
    if prefix:
        n = c.execute("SELECT COUNT(*) FROM assoc WHERE why LIKE ?", (prefix + "%",)).fetchone()[0]
    else:
        n = c.execute("SELECT COUNT(*) FROM assoc").fetchone()[0]
    c.close(); return int(n)


def _frag_body(code):
    """取出函数体，去掉顶层 import（import 统一提到文件头）。"""
    tree = _frag_tree(code)
    drop = set()
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            drop.update(range(node.lineno, (node.end_lineno or node.lineno) + 1))
    lines = code.splitlines()
    return "\n".join(l for i, l in enumerate(lines, 1) if i not in drop).strip()


def _assemble(chain):
    imports, seen, body, names = [], set(), [], []
    for f in chain:
        for line in _frag_imports(f["code"]):
            key = " ".join(line.split())
            if key not in seen:
                seen.add(key); imports.append(line)
        body.append(_frag_body(f["code"]))
        names.append(_frag_func(f["code"]))
    lines = ["# 由 expbook compose 生成｜片段链：" + " -> ".join(f["name"] for f in chain),
             "# 函数体来自片段库；编排为新生代码，必须过 verify-code 才可用"]
    if imports:
        lines.append("\n".join(imports))
        lines.append("")
    lines.append("\n\n".join(body))
    lines.append("")
    lines.append("def main():")
    lines.append("    v = " + chain[0]["source"].strip())
    for n in names:
        lines.append(f"    v = {n}(v)")
    lines.append("    print(v)")
    lines += ["", 'if __name__ == "__main__":', "    main()"]
    return "\n".join(lines) + "\n", names


def _选池(feature="", allow_unprobed=False, weights=None, 含码=True):
    """compose 与四诊预演共用的选池：同一批片段、同一套过滤、同一套权重。

    预演与实际分属两条代码路径，各写一套筛选就会漂移（真实任务已抓到过一次）。
    两边都调这里：自检失败的排除、feature 过滤、调制展开，一处定义。
    """
    allf = [f for f in frag(含码=含码) if allow_unprobed or f["probed"] != 2]
    if weights:
        out = []
        for f in allf:
            w = weights.get(f["id"], 1.0)
            if isinstance(w, dict):   # 判据 BX：多维权并列，不压成标量
                out.append({**f, "_work": dict(w), "_weight": 1.0})
            else:
                out.append({**f, "_weight": float(w)})
        allf = out
    pool = [f for f in allf if not feature or feature in (f["feature"] or "")]
    return pool, allf


def 步级校验(chain, 输入="", 上限=8, 返回产出=False):
    """逐段独立执行，定位到第几段断掉——不是等整链跑完才判。

    单模型自我反思有天花板（复旦 Two-Player 那篇：审问者与被审者同分布），
    所以这里不靠模型自评，靠真跑：首段用 source 表达式 + 输入文件，后续段吃上一段产出。
    取不到可调用函数（纯顶层语句的片段）标「跳过」，不当失败；一旦某段抛错即停并报段号。

    `返回产出=True` 时返回 `(记录, 末值)`，供多链合并取各子链结果（判据 BO）。
    末值只在「整链跑完且未失败」时有意义；中途断了或末段跳过则给 None，不拿半截冒充结果。
    """
    import ast as _ast
    出, v = [], None
    for i, f in enumerate(chain[:max(1, int(上限))], 1):
        rec = {"段": i, "名称": f.get("name"), "fin": f.get("fin"), "fout": f.get("fout")}
        ns = {}
        code = f.get("code") or ""
        try:
            exec(code, ns)
        except Exception as e:
            rec.update({"通过": False, "错误": "登记代码无法载入：%s: %s" % (type(e).__name__, e)})
            出.append(rec)
            break
        函数 = None
        try:
            名s = [n.name for n in _ast.parse(code).body if isinstance(n, _ast.FunctionDef)]
            if 名s:
                函数 = ns.get(名s[-1])
        except Exception:
            函数 = None
        if not callable(函数):
            rec.update({"通过": None, "跳过": "无可调用函数（顶层语句片段）"})
            出.append(rec)
            continue
        try:
            if i == 1:
                src = (f.get("source") or "").strip()
                if not src:
                    rec.update({"通过": None, "跳过": "首段无 source 表达式"})
                    出.append(rec)
                    continue
                旧 = sys.argv[:]
                sys.argv = [sys.argv[0]] + ([输入] if 输入 else [])
                try:
                    v = eval(src, ns)
                finally:
                    sys.argv = 旧
            elif v is None:
                rec.update({"通过": None, "跳过": "上游无产出，无法续接"})
                出.append(rec)
                continue
            v = 函数(v)
            rec.update({"通过": True, "输出类型": type(v).__name__, "摘要": str(v)[:80]})
        except Exception as e:
            rec.update({"通过": False, "错误": "%s: %s" % (type(e).__name__, e)})
            出.append(rec)
            break
        出.append(rec)
    if not 返回产出:
        return 出
    # 只有整链没断、且末段真跑过，末值才算数
    断过 = any(r.get("通过") is False for r in 出)
    末段跑过 = bool(出) and 出[-1].get("通过") is not False and not 出[-1].get("跳过")
    return 出, (v if (末段跑过 and not 断过) else None)


def 重规划(chain, pool, need="", 输入="", 上限=3):
    """步级断了就换同槽候选再试，返回 (最终链, 尝试记录)——判据 BH。

    只换「预跑真抛错」的段：跳过（无可调用函数）不算失败（判据 BE3），不换。
    同槽 = fin 与 fout 都相同（换完上游接得上、下游不被扯断），且不在当前链上。
    候选按 `_frag_score` 排序、id 兜底，保证两处调用（预演与 compose）选同一个。
    全试完仍断就原样返回最后一条——是否放行由断言决定，重规划不冒充成功。
    """
    尝试 = []
    if not chain:
        return chain, 尝试
    类型 = lambda t: " ".join(str(t or "").split())
    当前 = list(chain)
    for 轮 in range(1, max(1, int(上限)) + 1):
        码 = frag_码([f["id"] for f in 当前 if not (f.get("code") or "").strip()])
        结果 = 步级校验([{**f, "code": (f.get("code") or "").strip() or 码.get(f["id"], "")}
                        for f in 当前], 输入)
        坏 = [x for x in 结果 if x.get("通过") is False]
        if not 坏:
            return 当前, 尝试
        段, 名, 错 = 坏[0].get("段"), 坏[0].get("名称"), 坏[0].get("错误")
        if not isinstance(段, int) or not (1 <= 段 <= len(当前)):
            break
        原 = 当前[段 - 1]
        占 = {f["id"] for f in 当前}
        同槽 = [f for f in pool
                if 类型(f["fin"]) == 类型(原.get("fin"))
                and 类型(f["fout"]) == 类型(原.get("fout"))
                and f["id"] not in 占]
        同槽.sort(key=lambda f: (-_frag_score(need, {**f, "need": f.get("need") or ""}), f["id"]))
        尝试.append({"轮": 轮, "段": 段, "失败片段": 名, "错误": str(错)[:120],
                     "候选数": len(同槽), "换成": 同槽[0]["name"] if 同槽 else None})
        if not 同槽:
            break
        新 = list(当前)
        新[段 - 1] = 同槽[0]
        当前 = 新
    return 当前, 尝试


def compose(feature, need, goal="str", start="any", max_len=None, allow_unprobed=False,
            asserts=(), expect=0, reps=1, timeout=60, as_json=False, inp="", assoc=True,
            weights=None, 时钟=None, 固定链=None, 重试=3, *, 联想差分尺):
    """需求 → 片段 → 约束组合 → verify-code。不过闸就不输出代码。"""
    if not (need or "").strip():
        print("compose 需要 --need（一句话说清要干什么）"); return 2
    if not asserts:
        print("compose 需要至少一条 --assert：没有断言的组合只能算未验证，不得输出"); return 2
    pool, allf = _选池(feature, allow_unprobed, weights)
    bad = [f for f in frag() if f["probed"] == 2] if not allow_unprobed else []
    if not pool:
        print("片段库为空（或自检失败的片段已被排除）：先用 frag add 登记"); return 1
    chain, why = _chain(pool, need, start, goal, max_len, None, None, 时钟,
                        联想差分尺=联想差分尺)
    via = {}
    if 固定链:   # 判据 BH：四诊重规划已定好链，compose 照它执行，不许另找（AZ/BA 的教训）
        按id = {f["id"]: f for f in allf}
        补 = frag_码([f["id"] for f in 固定链 if not (f.get("code") or "").strip()])
        chain = []
        for f in 固定链:
            g = dict(按id.get(f["id"], f))
            if not (g.get("code") or "").strip():
                g["code"] = 补.get(f["id"], "")
            chain.append(g)
        why = ""
    if not chain and assoc and not 固定链:
        # 联想：跨域放宽，放开 feature 限制全库按需求找
        chain, why2 = _chain(allf, need, start, goal, max_len, None, None, 时钟,
                             联想差分尺=联想差分尺)
        if chain:
            for f in chain:
                if feature and feature not in (f["feature"] or ""):
                    via[f["name"]] = f"跨域：{f['feature']}"
            cc = db()
            ids = {f["name"]: f["id"] for f in chain}
            for name, reason in via.items():
                aid = hashlib.sha1((need + name + reason).encode()).hexdigest()[:12]
                cc.execute("INSERT OR REPLACE INTO assoc VALUES(?,?,?,?,?,?)",
                           (aid, need, ids.get(name, ""), reason, int(time.time()),
                            衰减时钟))
            cc.commit(); cc.close()
        else:
            why = why + "；联想扩展后：" + why2
    if not chain:
        拒绝 = dict(ok=False, reason=why, need=need, goal=goal,
                    available=sorted({_frag_sig(f) for f in pool}))
        if as_json:
            print(json.dumps(拒绝, ensure_ascii=False))
        else:
            print("拒绝组合：" + why)
            print("可用类型链：" + "，".join(拒绝["available"]))
            print("提示：缺件时登记新片段，不要用生成模型猜一段补上。")
        return 1
    # 判据 BH：预跑断了就换同槽候选，再断才让断言判——重规划不改判定口径
    重试记 = []
    if 重试 and not 固定链:   # 固定链已在四诊重规划过，这里不再换（避免两条路径各换一套）
        chain, 重试记 = 重规划(chain, allf, need, inp, 重试)
    code, names = _assemble(chain)
    cid = hashlib.sha1((need + code).encode()).hexdigest()[:12]
    keep_dir = os.path.join(os.path.dirname(os.path.abspath(DB)), "compose_out")
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, f"compose_{cid}.py")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(code)
        run_cmd = [sys.executable, p] + ([inp] if inp else [])
        res = verify_code(feature or "代码/组合", "组合：" + need, p, list(asserts),
                          expect, reps, timeout, run_cmd, False, True)
    saved = ""
    if res["verdict"] == "verified":
        os.makedirs(keep_dir, exist_ok=True)
        saved = os.path.join(keep_dir, f"compose_{cid}.py")
        with open(saved, "w", encoding="utf-8") as fh:
            fh.write(code)
    c = db()
    c.execute("INSERT OR REPLACE INTO compose VALUES(?,?,?,?,?,?,?)",
              (cid, feature, need, json.dumps(names, ensure_ascii=False),
               res["verdict"], saved, int(time.time())))
    c.commit(); c.close()
    out = dict(id=cid, need=need, chain=names, verdict=res["verdict"],
               reason=res["reason"], code=code, path=saved, gates=res["gates"],
               fragments=[{"id": f["id"], "name": f["name"], "feature": f["feature"],
                           "fin": f["fin"], "fout": f["fout"]} for f in chain],
               assoc=via, excluded=[f["id"] for f in bad], 重规划=重试记)
    if as_json:
        print(json.dumps(out, ensure_ascii=False))
    else:
        print("片段链：" + " -> ".join(names))
        for name, reason in via.items():
            print(f"联想引入：{name}（{reason}）")
        for g in res["gates"]:
            print(f"[{g['gate']} {'通过' if g['ok'] else '未过'}] {g['why']}")
        print("裁决：" + {"verified": "已验证", "failed": "失败",
                          "unverified": "未验证"}[res["verdict"]] + f"（{res['reason']}）")
        if res["verdict"] == "verified":
            print("\n" + code)
        else:
            print("\n未通过验证，按协议不输出代码。修片段或补断言后重跑。")
    return 0 if res["verdict"] == "verified" else 1


# ---------- 契约比较（只比不选 + 双向消偏） ----------
def judge_once(cmd, pr, a, b):
    prompt = ("你是评审。只依据下列准则判断，不要打分，只回答 A / B / tie。\n准则：\n"
              + "\n".join(f"{i+1}. {p}" for i, p in enumerate(pr))
              + f"\n\nA:\n{a}\n\nB:\n{b}\n\n答案：")
    try:
        p = subprocess.run(cmd, shell=True, input=prompt, capture_output=True, text=True,
                           timeout=JUDGE_TIMEOUT)
        o = (p.stdout or "").strip().upper()
        for t in ("A", "B", "TIE"):
            if t in o: return t.lower() if t != "TIE" else "tie"
    except Exception:
        pass
    return None

def compare(feature, a, b, judge_cmd=None):
    pr, method, verdict = contract(), "heuristic", None
    jc = judge_cmd or JUDGE_CMD
    if jc and pr:
        m1 = judge_once(jc, pr, a, b)
        m2 = judge_once(jc, pr, b, a)
        m2 = {"a": "b", "b": "a", "tie": "tie", None: None}[m2]
        if m1 and m2:
            method, verdict = "judge", (m1 if m1 == m2 else "tie")
    if verdict is None:
        if pr:
            sa = sum(sim(a, p) for p in pr)/len(pr); sb = sum(sim(b, p) for p in pr)/len(pr)
            gap = abs(sa-sb)
            verdict = "a" if sa > sb else ("b" if sb > sa else "tie")
            margin = ("明显" if gap > 0.15 else "轻微") if verdict != "tie" else "无"
        else:
            verdict, margin = "tie", "无（契约为空）"
    else:
        margin = "未知"
    i = hashlib.sha1((feature+a+b+str(time.time())).encode()).hexdigest()[:12]
    c = db(); c.execute("INSERT INTO cmp VALUES(?,?,?,?,?,?,?,?)",
                        (i, feature, a[:2000], b[:2000], verdict, margin, method, int(time.time())))
    c.commit(); c.close()
    return dict(id=i, verdict=verdict, margin=margin, method=method, principles=pr)

# ---------- 批量导入 ----------
def import_file(path, feature=None, auto=False, dry=False, as_json=False):
    items = []
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line.strip(): continue
        if line.lstrip().startswith("{"):
            try:
                d = json.loads(line)
                items.append(dict(msg=d.get("msg") or d.get("raw") or "",
                                  note=d.get("note"), feature=d.get("feature")))
                continue
            except Exception: pass
        if "|||" in line:
            m, n = line.split("|||", 1)
            items.append(dict(msg=m.strip(), note=n.strip(), feature=None))
        else:
            items.append(dict(msg=line.strip(), note=None, feature=None))
    for it in items:
        it["feature"] = it["feature"] or feature or (guess_feature(it["msg"]) if auto else (feature or "未分类"))
    if dry:
        out = dict(total=len(items), sample=items[:5])
        print(json.dumps(out, ensure_ascii=False) if as_json else
              f"将导入 {len(items)} 条（前5条预览）：\n" + "\n".join(
                  f"  [{it['feature']}] {it['msg'][:80]}" for it in items[:5]))
        return len(items)
    added = 0
    for it in items:
        before = db().execute("SELECT COUNT(*) FROM exp").fetchone()[0]
        record(it["feature"], "error", it["msg"], it.get("note"), "import")
        after = db().execute("SELECT COUNT(*) FROM exp").fetchone()[0]
        if after > before: added += 1
    out = dict(total=len(items), added=added, duplicated=len(items)-added)
    print(json.dumps(out, ensure_ascii=False) if as_json else
          f"导入完成：新增 {added} 条，重复跳过 {len(items)-added} 条")
    return len(items)

# ---------- 自动捕获 ----------
ERR = re.compile(r"error|fail|exception|traceback|undefined|assert|denied|refused", re.I)
def parse_error(out):
    c = [l.strip() for l in (out or "").splitlines() if ERR.search(l)]
    return c[-1][:500] if c else ""

def run_cmd(feature, step, note, record_success, cmd, as_json=False):
    if not cmd:
        print("run 需要命令：run --feature X -- <命令>"); return 2
    p = subprocess.run(cmd, capture_output=True, text=True)
    err = parse_error((p.stdout or "") + (p.stderr or ""))
    res = dict(returncode=p.returncode, feature=feature, step=step)
    if err:
        h = match(feature, err)
        if h:
            link(feature, h["feature"]); res["hit"] = h
            if not as_json:
                tag = {"error": "错题", "success": "成功", "textbook": "教材"}[h["kind"]]
                ar = "<-> 跨域联想 " if h.get("cross_domain") else ""
                print(f"[{ar}{tag} 命中 {h['id']} 见{h['seen']}次 相似度{h['score']}]\n"
                      f"   来源域={h['feature']}  说明={h['note'] or '（无备注）'}")
        rid = record(feature, "error", err, note, step); res["recorded"] = "error"
        if not as_json and not h:
            print("[已入册] id=" + rid + " 域=" + feature + "（无相似历史，新区域）")
    elif record_success and p.returncode == 0:
        record(feature, "success", note or " ".join(cmd), note, step); res["recorded"] = "success"
    if as_json: print(json.dumps(res, ensure_ascii=False))
    elif not err: print("[通过]" + ("  成功路径已入册" if res.get("recorded") else ""))
    return p.returncode

# ---------- 导出 / 统计 / 势能 ----------
def export(fmt, out=None):
    c, lines = db(), []
    if fmt == "qa":
        for (i, ft, k, raw, note) in c.execute(
                "SELECT id,feature,kind,raw,note FROM exp WHERE kind='error'").fetchall():
            lines.append(json.dumps({"id": i, "feature": ft,
                "instruction": f"现象：{raw}\n请分析根因并给出可迁移的修复路径。",
                "output": f"反思：{note or '待补充'}\n正确路径：待补充"}, ensure_ascii=False))
    else:
        for (i, ft, a, b, v, mg) in c.execute(
                "SELECT id,feature,a,b,verdict,margin FROM cmp").fetchall():
            if v == "tie": continue
            ch, rj = (a, b) if v == "a" else (b, a)
            lines.append(json.dumps({"id": i, "feature": ft, "margin": mg,
                "chosen": ch, "rejected": rj}, ensure_ascii=False))
    c.close()
    text = "\n".join(lines) + ("\n" if lines else "")
    if out:
        open(out, "w", encoding="utf-8").write(text); print(f"已导出 {len(lines)} 条 -> {out}")
    else:
        print(text or "（无可导出记录）")
    return len(lines)

def degrees():
    c = db(); ls = c.execute("SELECT src,dst,n FROM links").fetchall(); c.close()
    d = {}
    for s, t, n in ls:
        d[s] = d.get(s, 0)+n; d[t] = d.get(t, 0)+n
    return d, ls

def stats(as_json=False):
    c = db()
    rows = c.execute("SELECT feature,SUM(kind='error'),SUM(kind='success'),SUM(kind='textbook') "
                     "FROM exp GROUP BY feature").fetchall(); c.close()
    d, ls = degrees()
    out = dict(features=[], isolated=[], links=len(ls))
    for ft, ne, ns, nt in rows:
        out["features"].append(dict(feature=ft, error=ne, success=ns, textbook=nt, cross_hits=d.get(ft, 0)))
        if d.get(ft, 0) == 0: out["isolated"].append(ft)
    if as_json: print(json.dumps(out, ensure_ascii=False)); return
    print(f"{'功能标识':<18}{'错':>4}{'成':>4}{'教':>4}{'跨域命中':>8}")
    for f in out["features"]:
        print(f"{f['feature']:<18}{f['error']:>4}{f['success']:>4}{f['textbook']:>4}{f['cross_hits']:>8}")
    if out["isolated"]: print(" 孤立域（无跨域命中，联想未建立）：" + ", ".join(out["isolated"]))

def drive(as_json=False):
    c = db()
    rows = c.execute("SELECT feature,SUM(kind='error'),SUM(kind='success') FROM exp GROUP BY feature").fetchall()
    c.close(); d, _ = degrees(); gaps = []
    for ft, ne, ns in rows:
        if ne and not ns: gaps.append(f"错误悬空：{ft} 有 {ne} 条错、0 条成功，缺可迁移解法")
        if ne and d.get(ft, 0) == 0: gaps.append(f"结构孤岛：{ft} 未与任何其他域产生跨域命中")
    if not gaps: gaps.append("暂无明显缺口；可注入异质领域样本提高关系多样性")
    if as_json: print(json.dumps({"gaps": gaps}, ensure_ascii=False))
    else:
        print("当前结构缺口（不构成指令，仅供选择）：")
        for g in gaps: print("  - " + g)

def doctor(as_json=False):
    c = db()
    info = dict(db=DB, semantic=SEMANTIC, exp=c.execute("SELECT COUNT(*) FROM exp").fetchone()[0],
                book=c.execute("SELECT COUNT(*) FROM book").fetchone()[0],
                cmp=c.execute("SELECT COUNT(*) FROM cmp").fetchone()[0], contract=len(contract()),
                protocol=len(protocol()), codepolicy=len(codepolicy()),
                verify=c.execute("SELECT COUNT(*) FROM verify").fetchone()[0],
                verified=c.execute("SELECT COUNT(*) FROM verify WHERE verdict='verified'").fetchone()[0],
                frag=c.execute("SELECT COUNT(*) FROM frag").fetchone()[0],
                compose=c.execute("SELECT COUNT(*) FROM compose").fetchone()[0],
                composed_ok=c.execute("SELECT COUNT(*) FROM compose WHERE verdict='verified'").fetchone()[0],
                assoc=c.execute("SELECT COUNT(*) FROM assoc").fetchone()[0])
    c.close()
    if as_json: print(json.dumps(info, ensure_ascii=False))
    else:
        for k, v in info.items(): print(f"{k}: {v}")
        if not SEMANTIC: print("提示：未装 sentence-transformers，已退回词面相似度")

# ---------- CLI ----------
def main():
    ap = argparse.ArgumentParser(prog="expbook")
    ap.add_argument("--json", action="store_true")
    sub = ap.add_subparsers(dest="t", required=True)

    r = sub.add_parser("run"); r.add_argument("--feature", required=True); r.add_argument("--step", default="")
    r.add_argument("--note"); r.add_argument("--record-success", action="store_true")
    r.add_argument("cmd", nargs=argparse.REMAINDER)

    m = sub.add_parser("match"); m.add_argument("--feature", required=True); m.add_argument("text")

    cmp_ = sub.add_parser("compare"); cmp_.add_argument("--feature", required=True); cmp_.add_argument("--judge")
    cmp_.add_argument("a"); cmp_.add_argument("b")

    k = sub.add_parser("contract")
    k.add_argument("op", nargs="?", default="show",
                   choices=["show", "add", "del", "set", "reset", "import"])
    k.add_argument("arg1", nargs="?"); k.add_argument("arg2", nargs="?")

    b = sub.add_parser("book"); b.add_argument("op", choices=["add", "show"]); b.add_argument("--path", default="")
    b.add_argument("--content", default=""); b.add_argument("--tags", default="")

    imp = sub.add_parser("import"); imp.add_argument("path")
    imp.add_argument("--feature"); imp.add_argument("--auto-feature", action="store_true")
    imp.add_argument("--dry-run", action="store_true")

    sub.add_parser("stats"); sub.add_parser("drive"); sub.add_parser("doctor")
    e = sub.add_parser("export"); e.add_argument("format", choices=["qa", "pair"]); e.add_argument("--out")

    v = sub.add_parser("verify"); v.add_argument("--feature", default=""); v.add_argument("--claim", default="")
    v.add_argument("--assert", dest="asserts", action="append", default=[])
    v.add_argument("--expect", type=int, default=0); v.add_argument("--reps", type=int, default=1)
    v.add_argument("--timeout", type=int, default=60); v.add_argument("--note")
    v.add_argument("--show", action="store_true")
    v.add_argument("cmd", nargs=argparse.REMAINDER)

    pr = sub.add_parser("protocol")
    pr.add_argument("op", nargs="?", default="show",
                    choices=["show", "add", "del", "set", "reset", "import"])
    pr.add_argument("arg1", nargs="?"); pr.add_argument("arg2", nargs="?")

    vc = sub.add_parser("verify-code")
    vc.add_argument("--feature", required=True); vc.add_argument("--claim", default="")
    vc.add_argument("--file", required=True)
    vc.add_argument("--assert", dest="asserts", action="append", default=[])
    vc.add_argument("--expect", type=int, default=0); vc.add_argument("--reps", type=int, default=1)
    vc.add_argument("--timeout", type=int, default=60)
    vc.add_argument("--mutate", dest="mutates", action="append", default=[])
    vc.add_argument("cmd", nargs=argparse.REMAINDER)

    cp = sub.add_parser("codepolicy")
    cp.add_argument("op", nargs="?", default="show", choices=["show", "reset", "import"])
    cp.add_argument("arg1", nargs="?")

    fg = sub.add_parser("frag")
    fg.add_argument("op", nargs="?", default="show", choices=["show", "add", "del", "reset", "import"])
    fg.add_argument("arg1", nargs="?")
    fg.add_argument("--feature", default=""); fg.add_argument("--name", default="")
    fg.add_argument("--need", default=""); fg.add_argument("--fin", default="")
    fg.add_argument("--fout", default=""); fg.add_argument("--source", default="")
    fg.add_argument("--code", default=""); fg.add_argument("--probe", default="")

    cps = sub.add_parser("compose")
    cps.add_argument("--feature", default=""); cps.add_argument("--need", required=True)
    cps.add_argument("--goal", default="str"); cps.add_argument("--start", default="any")
    cps.add_argument("--max-len", type=int, default=None,
                     help="链深上限；不传表示不设上限（靠防环与探索预算兜底）")
    cps.add_argument("--allow-unprobed", action="store_true")
    cps.add_argument("--assert", dest="asserts", action="append", default=[])
    cps.add_argument("--expect", type=int, default=0); cps.add_argument("--reps", type=int, default=1)
    cps.add_argument("--timeout", type=int, default=60); cps.add_argument("--input", default="")
    cps.add_argument("--no-assoc", dest="assoc", action="store_false", default=True)
    cps.add_argument("--联想差分尺", required=True,
                     help="显式新差分尺 JSON 对象或 JSON 文件路径；不提供无尺旧对照")
    for sp in sub.choices.values():
        if not any("--json" in o.option_strings for o in sp._actions):
            sp.add_argument("--json", dest="jflag", action="store_true")
    a = ap.parse_args()
    a.json = bool(a.json) or bool(getattr(a, "jflag", False))
    if getattr(a, "cmd", None): a.cmd = [x for x in a.cmd if x != "--"]

    if a.t == "run": sys.exit(run_cmd(a.feature, a.step, a.note, a.record_success, a.cmd, a.json))
    if a.t == "verify":
        a.cmd = [x for x in a.cmd if x != "--"]
        if a.show:
            verify_show(a.feature or None, a.json); return
        if not a.feature:
            print("verify 需要 --feature（功能标识）"); sys.exit(2)
        sys.exit(verify_run(a.feature, a.claim, a.cmd, a.asserts, a.expect,
                            a.reps, a.timeout, a.json))
    if a.t == "protocol":
        if a.op == "reset": protocol_reset()
        elif a.op == "add": protocol_add(a.arg1 or "")
        elif a.op == "del": print("已删除" if protocol_del(int(a.arg1)) else "索引不存在")
        elif a.op == "set": print("已更新" if protocol_set(int(a.arg1), a.arg2 or "") else "索引不存在")
        elif a.op == "import": print(f"已导入 {protocol_import(a.arg1)} 条协议（重复行自动跳过）")
        for i, t in enumerate(protocol()): print(f"{i+1}. {t}")
        return
    if a.t == "verify-code":
        a.cmd = [x for x in a.cmd if x != "--"]
        sys.exit(verify_code(a.feature, a.claim, a.file, a.asserts, a.expect,
                             a.reps, a.timeout, a.cmd or None, a.json, False, a.mutates))
    if a.t == "codepolicy":
        if a.op == "reset": codepolicy_reset()
        elif a.op == "import": print(f"已导入 {codepolicy_import(a.arg1)} 条禁令（重复行自动跳过）")
        for i, t in enumerate(codepolicy()): print(f"{i+1}. {t}")
        return
    if a.t == "frag":
        if a.op == "reset":
            frag_reset(); print("片段库已清空")
        elif a.op == "del":
            print("已删除" if frag_del(a.arg1 or "") else "片段 ID 不存在")
        elif a.op == "add":
            code = a.code
            if not code and a.arg1:
                code = open(a.arg1, encoding="utf-8").read()
            try:
                r = frag_add(a.feature, a.name or (a.arg1 or "片段"), a.need, a.fin, a.fout,
                             code, a.source, a.probe)
            except (ValueError, OSError) as e:
                print("登记失败：" + str(e)); sys.exit(1)
            tag = {0: "未自检", 1: "自检通过", 2: "自检失败"}[r["probed"]]
            print(f"已登记 {r['id']} 函数={r['func']} 状态={tag}"
                  + (f" 输出={r['note']}" if r["note"] else ""))
        elif a.op == "import":
            print(f"已导入 {len(frag_import(a.arg1))} 个片段")
        for f in frag():
            print(f"{f['id']} [{f['feature']}] {f['name']}  {f['fin'] or '∅'}->{f['fout']}"
                  f"  {'自检✓' if f['probed'] == 1 else ('自检✗' if f['probed'] == 2 else '未自检')}"
                  f"  need={f['need']}")
        return
    if a.t == "compose":
        try:
            raw尺 = a.联想差分尺
            if os.path.isfile(raw尺):
                with open(raw尺, encoding="utf-8") as f:
                    联想尺 = json.load(f)
            else:
                联想尺 = json.loads(raw尺)
            if not isinstance(联想尺, dict):
                raise ValueError("差分尺必须是 JSON 对象")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print("联想差分尺读取失败：%s" % exc, file=sys.stderr)
            sys.exit(2)
        sys.exit(compose(a.feature, a.need, a.goal, a.start, a.max_len, a.allow_unprobed,
                         a.asserts, a.expect, a.reps, a.timeout, a.json, a.input, a.assoc,
                         联想差分尺=联想尺))
    if a.t == "match":
        h = match(a.feature, a.text)
        if a.json: print(json.dumps(h or {"hit": None}, ensure_ascii=False))
        elif h:
            ar = "<-> 跨域联想 " if h.get("cross_domain") else ""
            print(f"{ar}命中 {h['id']} [{h['kind']}] 来源域={h['feature']} 相似度={h['score']}")
            print('说明：' + (h['note'] or '（无备注）'))
        else: print("无命中（新区域，留意）")
        return
    if a.t == "compare":
        res = compare(a.feature, a.a, a.b, a.judge)
        if a.json: print(json.dumps(res, ensure_ascii=False))
        else:
            print("裁决：" + {"a": "A 更好", "b": "B 更好", "tie": "平局"}[res["verdict"]]
                  + f"（差距={res['margin']}，方法={res['method']}）")
            print("准则：" + " | ".join(res["principles"]))
        return
    if a.t == "contract":
        if a.op == "reset": contract_reset()
        elif a.op == "add": contract_add(a.arg1 or "")
        elif a.op == "del": print("已删除" if contract_del(int(a.arg1)) else "索引不存在")
        elif a.op == "set": print("已更新" if contract_set(int(a.arg1), a.arg2 or "") else "索引不存在")
        elif a.op == "import": print(f"已导入 {contract_import(a.arg1)} 条准则（与现有重复的行自动跳过）")
        for i, t in enumerate(contract()): print(f"{i+1}. {t}")
        return
    if a.t == "book":
        if a.op == "add":
            i = hashlib.sha1((a.path+a.content).encode()).hexdigest()[:12]
            cc = db(); cc.execute("INSERT OR REPLACE INTO book VALUES(?,?,?,?)", (i, a.path, a.content, a.tags))
            cc.commit(); cc.close(); print(f"教材条目已登记：{i} {a.path}")
        else:
            cc = db()
            for (i, path, content, tags) in cc.execute("SELECT id,path,content,tags FROM book").fetchall():
                print(f"[{i}] {path} ({tags})\n    {content}")
            cc.close()
        return
    if a.t == "import":
        import_file(a.path, a.feature, a.auto_feature, a.dry_run, a.json); return
    if a.t == "stats": stats(a.json); return
    if a.t == "drive": drive(a.json); return
    if a.t == "doctor": doctor(a.json); return
    if a.t == "export": export(a.format, a.out)

if __name__ == "__main__":
    main()
